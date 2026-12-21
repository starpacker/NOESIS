"""Real provider wrapper for Phase 05B experiments.

Token-only accounting, strict identity checks, append-only attempts and raw
receipts in a private ignored folder. No credential is ever logged or written
outside the request header.
"""
import fcntl
import hashlib
import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path

URL = 'https://api.gpugeek.com/v1/chat/completions'
KEY_FILE = Path(os.getenv('NOESIS_KEY_FILE', '/data/yjh/.noesis_key'))
MAX_INPUT = 2048
MAX_OUTPUT = 512
RETRYABLE = {429, 500, 502, 503, 504}


def encode(obj):
    return json.dumps(obj, sort_keys=True, separators=(',', ':'), allow_nan=False)


def digest(obj):
    return hashlib.sha256(encode(obj).encode()).hexdigest()


def save(path, obj):
    with Path(path).open('x') as f:
        f.write(encode(obj))
        f.flush()
        os.fsync(f.fileno())


def load(path):
    return json.loads(Path(path).read_text())


def secret():
    if not KEY_FILE.is_file():
        raise RuntimeError('local credential file unavailable')
    if KEY_FILE.stat().st_mode & 0o077:
        raise RuntimeError('credential file permissions too broad')
    value = KEY_FILE.read_text().strip()
    if not value or any(ch.isspace() for ch in value):
        raise RuntimeError('invalid local credential')
    return value


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def parse(obj, cfg):
    if obj.get('model') != cfg['served'] or not isinstance(obj.get('id'), str) or not obj['id']:
        raise ValueError('identity or receipt missing')
    usage = obj.get('usage') or {}
    i, o = usage.get('prompt_tokens'), usage.get('completion_tokens')
    cached = (usage.get('prompt_tokens_details') or {}).get('cached_tokens')
    reasoning = (usage.get('completion_tokens_details') or {}).get('reasoning_tokens')
    if (not all(type(x) is int for x in (i, o)) or not 0 < i <= MAX_INPUT
            or not 0 <= o <= MAX_OUTPUT or usage.get('total_tokens') != i + o
            or (cached is not None and (type(cached) is not int or not 0 <= cached <= i))
            or (reasoning is not None and (type(reasoning) is not int or reasoning < 0))):
        raise ValueError('unknown or out of range usage')
    choices = obj.get('choices')
    if not isinstance(choices, list) or len(choices) != 1:
        raise ValueError('malformed choices')
    choice = choices[0]
    answer = (choice.get('message') or {}).get('content')
    if choice.get('finish_reason') != 'stop' or not isinstance(answer, str):
        answer = None
    return dict(receipt=obj['id'], model=obj['model'], input=i, output=o, cached=cached,
                reasoning=reasoning, fingerprint=obj.get('system_fingerprint'),
                usd=None, finish=choice.get('finish_reason'), answer=answer)


class Provider:
    def __init__(self, folder, cfg, protocol, readonly=False):
        self.path = Path(folder)
        self.cfg = cfg
        self.protocol = protocol
        self.readonly = readonly
        if not readonly:
            self.token = secret()
            self.path.mkdir(parents=True, exist_ok=True, mode=0o700)
            if not (self.path / 'protocol.json').exists():
                save(self.path / 'protocol.json', protocol)
        if load(self.path / 'protocol.json') != protocol:
            raise RuntimeError('protocol drift')
        if (self.path / 'pending').exists():
            raise RuntimeError('unresolved pending request')
        self.history = [json.loads(s) for s in
                        (self.path / 'attempts.jsonl').read_text().splitlines()] if (
            self.path / 'attempts.jsonl').exists() else []
        self.used = []
        self.receipts = set()
        self.failures = []
        if self.path.exists():
            self.failures = [load(p) for p in sorted(self.path.glob('failed-*.json'))]

    def seal(self, name, value):
        path = self.path / (name + '.json')
        if not path.exists() and not self.readonly:
            save(path, value)
        if load(path) != value:
            raise ValueError('seal mismatch: ' + name)

    def budget_left(self, block=1):
        used_tokens = sum(r['input'] + r['output'] for r in self.used)
        if (len(self.used) + block > self.cfg['max_requests'] or
                used_tokens + block * (MAX_INPUT + MAX_OUTPUT) > self.cfg['max_tokens']):
            raise RuntimeError('budget reservation refused')
        return used_tokens

    def call(self, label, prompt):
        if len(prompt.encode()) > MAX_INPUT:
            raise ValueError('prompt exceeds locked limit')
        payload = dict(model=self.cfg['model'], temperature=0,
                       max_tokens=MAX_OUTPUT,
                       messages=[dict(role='user', content=prompt)])
        index = len(self.used)
        planned = dict(id=label, mode='live', run=self.path.name,
                       requested=self.cfg['model'], request=digest(payload),
                       previous=digest(self.used[-1] if self.used else self.protocol))
        raw = self.path / f'receipt-{index:03}.json'
        failed = self.path / f'failed-{index:03}.json'
        if index < len(self.history):
            row = self.history[index]
            obj = load(raw)
            if (any(row.get(k) != v for k, v in planned.items()) or
                    digest(obj) != row['response'] or
                    any(row.get(k) != v for k, v in parse(obj, self.cfg).items())):
                raise ValueError('receipt mismatch')
        else:
            if self.readonly:
                raise RuntimeError('missing attempt')
            self.budget_left()
            pending = self.path / 'pending'
            save(pending, planned)
            start = time.time_ns() // 10**6
            req = urllib.request.Request(URL, data=encode(payload).encode(),
                                         headers={'Authorization': 'Bearer ' + self.token,
                                                  'Content-Type': 'application/json'})
            try:
                with urllib.request.build_opener(
                        urllib.request.ProxyHandler({}), NoRedirect()).open(req, timeout=60) as response:
                    status = response.status
                    data = response.read()
                if self.token.encode() in data:
                    raise ValueError('credential in response')
                obj = json.loads(data)
            except Exception as exc:
                if (isinstance(exc, urllib.error.HTTPError) and exc.code in RETRYABLE
                        and not failed.exists() and len(self.failures) < 15):
                    save(failed, dict(attempt=planned, http=exc.code, startMs=start,
                                      endMs=time.time_ns() // 10**6, usage=None))
                    exc.close()
                    pending.unlink()
                    time.sleep(2)
                    return self.call(label, prompt)
                save(self.path / 'interrupted.json',
                     dict(id=label, status=getattr(exc, 'code', 'unknown'), startMs=start,
                          endMs=time.time_ns() // 10**6, usage=None))
                raise RuntimeError('unreconciled service failure') from None
            save(raw, obj)
            row = dict(**planned, **parse(obj, self.cfg), http=status,
                       response=digest(obj), startMs=start, endMs=time.time_ns() // 10**6)
            with (self.path / 'attempts.jsonl').open('a') as f:
                f.write(encode(row) + '\n')
                f.flush()
                os.fsync(f.fileno())
            pending.unlink()
        if (row['http'] != 200 or row['receipt'] in self.receipts or
                row['endMs'] < row['startMs'] or
                (self.used and (row['startMs'] < self.used[-1]['endMs'] or
                                row['fingerprint'] != self.used[0]['fingerprint']))):
            raise ValueError('duplicate or invalid receipt')
        self.receipts.add(row['receipt'])
        self.used.append(row)
        if not self.readonly:
            self.budget_left(0)
        return row['answer']

    def costs(self):
        rows = self.used
        total_in = sum(r['input'] for r in rows)
        total_out = sum(r['output'] for r in rows)
        return dict(requests=len(rows), input=total_in, output=total_out,
                    tokens=total_in + total_out, failed=len(self.failures),
                    wallMs=(rows[-1]['endMs'] - rows[0]['startMs']) if rows else 0,
                    usd_upper_bound=None, cached_known=sum(r['cached'] is not None for r in rows),
                    reasoning_known=sum(r['reasoning'] is not None for r in rows),
                    reasoning=sum(r['reasoning'] or 0 for r in rows))
