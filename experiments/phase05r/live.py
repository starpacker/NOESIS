"""Live scheduler for Phase 05R counterfactual studies.

One request per job, strict provider identity and usage checks, one safe retry
for transient HTTP failures, append-only private attempts/receipts, and
deterministic resume by (label, request_digest).  Raw answers and receipts
stay outside the repository; public artifacts contain only sanitized rows.
"""
from __future__ import annotations

import concurrent.futures
import hashlib
import json
import os
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

from experiments.phase05r import protocol as base_protocol

URL = 'https://api.gpugeek.com/v1/chat/completions'
KEY_FILE = Path(os.getenv('NOESIS_KEY_FILE', '/data/yjh/.noesis_key'))
MAX_INPUT = 2048
MAX_OUTPUT = 512
RETRYABLE = {429, 500, 502, 503, 504}
SECRET = Path('/data/yjh/.noesis_key')


def _secret():
    path = Path(os.getenv('NOESIS_KEY_FILE', str(SECRET)))
    if not path.is_file():
        raise RuntimeError('local credential file unavailable')
    if path.stat().st_mode & 0o077:
        raise RuntimeError('credential file permissions too broad')
    value = path.read_text().strip()
    if not value or any(ch.isspace() for ch in value):
        raise RuntimeError('invalid local credential')
    return value


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def payload_for(prompt: str, model_cfg: dict) -> dict:
    return dict(model=model_cfg['model'], temperature=0,
                max_tokens=model_cfg.get('max_output', MAX_OUTPUT),
                messages=[dict(role='user', content=prompt)])


def request_digest(prompt: str, model_cfg: dict) -> str:
    return base_protocol.digest(payload_for(prompt, model_cfg))


def parse_response(obj, model_cfg):
    if obj.get('model') != model_cfg['served']:
        raise ValueError('served model mismatch')
    if not isinstance(obj.get('id'), str) or not obj['id']:
        raise ValueError('receipt identity missing')
    usage = obj.get('usage') or {}
    i = usage.get('prompt_tokens')
    o = usage.get('completion_tokens')
    cached = (usage.get('prompt_tokens_details') or {}).get('cached_tokens')
    reasoning = (usage.get('completion_tokens_details') or {}).get('reasoning_tokens')
    if (type(i) is not int or type(o) is not int or not (0 < i <= MAX_INPUT)
            or not (0 <= o <= MAX_OUTPUT)
            or usage.get('total_tokens') != i + o
            or (cached is not None and (type(cached) is not int or not 0 <= cached <= i))
            or (reasoning is not None and (type(reasoning) is not int or reasoning < 0))):
        raise ValueError('unknown or out of range usage')
    choices = obj.get('choices')
    if not isinstance(choices, list) or len(choices) != 1:
        raise ValueError('malformed choices')
    choice = choices[0]
    content = (choice.get('message') or {}).get('content')
    finish = choice.get('finish_reason')
    answer = content if (finish == 'stop' and isinstance(content, str)) else None
    return dict(
        receipt=obj['id'], model=obj['model'], input=i, output=o,
        cached=cached, reasoning=reasoning,
        fingerprint=obj.get('system_fingerprint'), finish=finish,
        answer=answer, http=200, usd=None,
    )


class LiveScheduler:
    """Deterministic job runner with optional read-only replay."""

    def __init__(self, private_dir: Path, protocol_obj: dict, model_cfg: dict,
                 max_requests: int, max_tokens: int, *, mode='live',
                 resume=False):
        self.folder = Path(private_dir)
        self.folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        try:
            os.chmod(self.folder, 0o700)
        except OSError:
            pass
        self.protocol_obj = protocol_obj
        self.protocol_digest = base_protocol.digest(protocol_obj)
        self.model_cfg = model_cfg
        self.max_requests = int(max_requests)
        self.max_tokens = int(max_tokens)
        self.mode = mode
        self.resume = resume or mode == 'replay'
        self.lock = threading.Lock()
        self.token = _secret() if mode == 'live' else None
        self.attempts_path = self.folder / 'attempts.jsonl'
        self.receipts_dir = self.folder / 'raw'
        self.receipts_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.protocol_path = self.folder / 'protocol.json'
        if self.protocol_path.exists():
            existing = base_protocol.read_json(self.protocol_path)
            if existing != protocol_obj:
                raise RuntimeError('private protocol drift')
        else:
            base_protocol.write_json(self.protocol_path, protocol_obj)
        self.rows_by_key = {}
        self.rows_by_label = {}
        self.rows_by_request = {}
        self.receipts = set()
        self.failures = []
        self.history = []
        if self.attempts_path.exists():
            for line in self.attempts_path.read_text().splitlines():
                if not line.strip():
                    continue
                row = json.loads(line)
                self.history.append(row)
                key = (row['label'], row['request'])
                prev = self.rows_by_key.get(key)
                if prev is not None and prev.get('status') == 'ok':
                    raise RuntimeError('duplicate successful attempt label/request')
                if prev is None or row.get('status') == 'ok':
                    self.rows_by_key[key] = row
                if row.get('status') != 'ok':
                    self.failures.append(row)
                    self.rows_by_label.setdefault(row['label'], row)
                else:
                    self.rows_by_request[row['request']] = row
                    self.rows_by_label[row['label']] = row
                if row.get('receipt'):
                    if row['receipt'] in self.receipts:
                        raise RuntimeError('duplicate receipt in attempt log')
                    self.receipts.add(row['receipt'])
        self.used_requests = len([r for r in self.rows_by_key.values()
                                  if r.get('status') == 'ok'])
        self.used_tokens = sum((r.get('input') or 0) + (r.get('output') or 0)
                               for r in self.rows_by_key.values()
                               if r.get('status') == 'ok')
        self.live_calls = 0
        self.retries = 0
        self.started = time.time()

    def retry_failed(self, label, prompt, meta=None):
        return self.call(label, prompt, meta, retry_failed=True)

    def _existing(self, label, req, independent=False):
        row = self.rows_by_key.get((label, req))
        if row is not None:
            if row.get('status') != 'ok':
                return row
            raw_path = self.receipts_dir / f'{row["response"]}.json'
            if not raw_path.exists():
                raise RuntimeError('raw receipt missing for replay')
            raw = base_protocol.read_json(raw_path)
            if base_protocol.digest(raw) != row.get('response'):
                raise RuntimeError('raw receipt digest mismatch')
            return row
        # Same request in a different arm shares the common receipt so action
        # differences are isolated from response noise.  Independent noise
        # repeats explicitly bypass this sharing and dispatch a fresh call.
        if not independent:
            shared = self.rows_by_request.get(req)
            if shared is not None and shared.get('status') == 'ok':
                raw_path = self.receipts_dir / f'{shared["response"]}.json'
                if not raw_path.exists():
                    raise RuntimeError('raw receipt missing for shared request')
                if base_protocol.digest(base_protocol.read_json(raw_path)) != shared.get('response'):
                    raise RuntimeError('raw receipt digest mismatch for shared request')
                return shared
        if label in self.rows_by_label:
            raise RuntimeError('same label with different request: ' + label)
        return None

    def _register_alias(self, row, label, meta):
        """Register a same-prompt label sharing an existing receipt.

        No provider call or attempt-log append occurs; the alias keeps action
        evaluation traceable to the same receipt and is marked shared=True so
        cost accounting counts unique calls once.
        """
        if label == row['label']:
            with self.lock:
                self.rows_by_key[(label, row['request'])] = row
                self.rows_by_label[label] = row
                if row.get('status') == 'ok':
                    self.rows_by_request[row['request']] = row
            return row
        alias = dict(row)
        alias['label'] = label
        alias['shared'] = True
        alias['meta'] = meta or {}
        with self.lock:
            self.rows_by_key[(label, row['request'])] = alias
            self.rows_by_label[label] = alias
            if row.get('status') == 'ok':
                self.rows_by_request[row['request']] = row
        return alias

    def _reserve(self):
        with self.lock:
            if self.used_requests + 1 > self.max_requests:
                raise RuntimeError('request budget exhausted')
            if self.used_tokens + MAX_INPUT + MAX_OUTPUT > self.max_tokens:
                raise RuntimeError('token budget exhausted')
            self.used_requests += 1
            # conservative reservation until actual usage is known
            self.used_tokens += MAX_INPUT + MAX_OUTPUT

    def _settle(self, usage_tokens):
        with self.lock:
            self.used_tokens += usage_tokens - (MAX_INPUT + MAX_OUTPUT)

    def call(self, label, prompt, meta=None, retry_failed=False, independent=False):
        if len(prompt.encode()) > MAX_INPUT:
            raise ValueError('prompt exceeds locked limit: ' + label)
        req = request_digest(prompt, self.model_cfg)
        existing = self._existing(label, req, independent=independent)
        if existing is not None:
            if existing.get('status') == 'ok' or not retry_failed:
                return self._register_alias(existing, label, meta)
        if self.mode == 'replay':
            raise RuntimeError('missing attempt in replay: ' + label)
        self._reserve()
        payload = payload_for(prompt, self.model_cfg)
        start = time.time_ns() // 10**6
        raw_obj = None
        err = None
        http_status = None
        for attempt in range(2):
            try:
                request = urllib.request.Request(
                    URL, data=base_protocol.encode(payload).encode(),
                    headers={'Authorization': 'Bearer ' + self.token,
                             'Content-Type': 'application/json'})
                with urllib.request.build_opener(
                        urllib.request.ProxyHandler({}), NoRedirect()).open(
                            request, timeout=120) as resp:
                    http_status = resp.status
                    data = resp.read()
                if self.token.encode() in data:
                    raise ValueError('credential in response')
                raw_obj = json.loads(data)
                err = None
                break
            except Exception as exc:  # noqa: BLE001
                err = exc
                code = getattr(exc, 'code', None)
                if attempt == 0 and code in RETRYABLE:
                    self.retries += 1
                    time.sleep(2)
                    continue
                break
        end = time.time_ns() // 10**6
        with self.lock:
            self.live_calls += 1
        if raw_obj is None:
            row = dict(
                label=label, request=req, status='failed', http=http_status,
                error_type=type(err).__name__, error_code=getattr(err, 'code', None),
                startMs=start, endMs=end, input=None, output=None,
                tokens=None, answer=None, receipt=None, response=None,
                independent=bool(independent), meta=meta or {},
            )
            with self.lock:
                self.failures.append(row)
                self.used_tokens -= (MAX_INPUT + MAX_OUTPUT)
                with self.attempts_path.open('a') as f:
                    f.write(base_protocol.encode(row) + '\n')
                    f.flush()
                self.history.append(row)
                self.rows_by_key[(label, req)] = row
                self.rows_by_label[label] = row
            return row
        try:
            parsed = parse_response(raw_obj, self.model_cfg)
        except Exception as exc:  # noqa: BLE001
            row = dict(
                label=label, request=req, status='invalid_response',
                http=http_status, error_type=type(exc).__name__,
                startMs=start, endMs=end, input=None, output=None,
                answer=None, receipt=raw_obj.get('id'), response=None,
                independent=bool(independent), meta=meta or {},
            )
            with self.lock:
                self.failures.append(row)
                self.used_tokens -= (MAX_INPUT + MAX_OUTPUT)
                with self.attempts_path.open('a') as f:
                    f.write(base_protocol.encode(row) + '\n')
                    f.flush()
                self.history.append(row)
                self.rows_by_key[(label, req)] = row
                self.rows_by_label[label] = row
            return row
        raw_bytes = base_protocol.encode(raw_obj).encode()
        response_digest = hashlib.sha256(raw_bytes).hexdigest()
        raw_path = self.receipts_dir / f'{response_digest}.json'
        if not raw_path.exists():
            with raw_path.open('xb') as f:
                f.write(raw_bytes)
            os.chmod(raw_path, 0o600)
        usage_tokens = parsed['input'] + parsed['output']
        self._settle(usage_tokens)
        row = dict(
            label=label, request=req, status='ok', http=parsed['http'],
            startMs=start, endMs=end, model=parsed['model'],
            receipt=parsed['receipt'], response=response_digest,
            input=parsed['input'], output=parsed['output'],
            cached=parsed['cached'], reasoning=parsed['reasoning'],
            fingerprint=parsed['fingerprint'], finish=parsed['finish'],
            answer=parsed['answer'], usd=None, meta=meta or {},
            independent=bool(independent),
        )
        with self.lock:
            if row['receipt'] in self.receipts:
                raise RuntimeError('duplicate provider receipt: ' + row['receipt'])
            self.receipts.add(row['receipt'])
            with self.attempts_path.open('a') as f:
                f.write(base_protocol.encode(row) + '\n')
                f.flush()
                os.fsync(f.fileno())
            self.history.append(row)
            self.rows_by_key[(label, req)] = row
            self.rows_by_label[label] = row
            self.rows_by_request[req] = row
        return row

    def run_jobs(self, jobs, workers=8):
        """jobs: list of dict(label, prompt, meta). Output in input order.

        Unique request digests are dispatched once; labels sharing a prompt
        reuse the same receipt and are marked shared=True (no duplicate live
        calls, no duplicate budget charge).
        """
        prior = {}
        pending = []
        req_by_label = {}
        for job in jobs:
            req = request_digest(job['prompt'], self.model_cfg)
            req_by_label[job['label']] = req
            ex = self._existing(job['label'], req)
            if ex is not None:
                prior[job['label']] = self._register_alias(ex, job['label'], job.get('meta'))
            else:
                pending.append(job)
        # Group pending jobs by request digest; only the first label dispatches.
        groups = {}
        order = []
        for job in pending:
            req = req_by_label[job['label']]
            if req not in groups:
                groups[req] = []
                order.append(req)
            groups[req].append(job)

        def one(job):
            return self.call(job['label'], job['prompt'], job.get('meta'))

        reps = [groups[req][0] for req in order]
        rep_results = []
        if reps:
            with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as ex:
                rep_results = list(ex.map(one, reps))
        for req, row in zip(order, rep_results):
            group = groups[req]
            head = group[0]
            prior[head['label']] = self._register_alias(row, head['label'], head.get('meta'))
            for job in group[1:]:
                prior[job['label']] = self._register_alias(row, job['label'], job.get('meta'))
        return [prior[j['label']] for j in jobs]

    def costs(self):
        ok_all = [r for r in self.rows_by_label.values()
                  if r.get('status') == 'ok']
        unique = {}
        for r in ok_all:
            key = r.get('receipt') or r.get('request')
            if key not in unique:
                unique[key] = r
        ok = list(unique.values())
        tokens = sum((r.get('input') or 0) + (r.get('output') or 0) for r in ok)
        return dict(
            requests=len(ok),
            provider_calls=len(ok),
            action_evals=len(ok_all),
            shared_evals=sum(1 for r in ok_all if r.get('shared')),
            failed=len(self.failures),
            input=sum(r.get('input') or 0 for r in ok),
            output=sum(r.get('output') or 0 for r in ok),
            tokens=tokens, usd=None,
            live_calls_this_process=self.live_calls,
            retries_this_process=self.retries,
            cached_known=sum(r.get('cached') is not None for r in ok),
            reasoning_known=sum(r.get('reasoning') is not None for r in ok),
            wallMs=int((time.time() - self.started) * 1000),
            model=self.model_cfg['model'],
        )

    def attempts(self):
        return sorted([r for r in self.rows_by_label.values()],
                      key=lambda r: r['label'])

    def attempt_history(self):
        return list(self.history)


def sanitize_row(row, fields=None):
    allowed = fields or ['label', 'status', 'http', 'request', 'response',
                         'receipt', 'input', 'output', 'cached', 'reasoning',
                         'model', 'finish', 'answer_digest', 'tokens']
    out = {}
    for key in allowed:
        if key in row:
            out[key] = row[key]
    if row.get('answer') is not None:
        out['answer_digest'] = hashlib.sha256(
            str(row['answer']).encode()).hexdigest()
    # Never include raw answer text or credentials in public rows.
    out.pop('answer', None)
    return out
