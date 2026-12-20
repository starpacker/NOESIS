"""Single live campaign. Persist dispatch intent before I/O. No fake provider."""
import fcntl
from datetime import datetime
import hashlib
import json
import math
import os
from pathlib import Path
import time
import urllib.request
import urllib.error

URL = "https://api.gpugeek.com/v1/chat/completions"
ROOT = Path("results/phase05a/live")
LIMITS = dict(requests=120, tokens=300000, usd=5, seconds=5400)
MAX_OUTPUT = 512
MAX_INPUT = 1536
RETRYABLE = {404, 429, 500, 502, 503, 504}
KEY_FILE = Path(os.getenv('NOESIS_KEY_FILE', '/data/yjh/.noesis_key'))


def amended(c):
    return (c.get('window') in ('owner-2h-v1', 'owner-autonomous-v2', 'owner-autonomous-v3')
            and c.get('accounting') == 'tokens')


def secret():
    """Read the local credential without logging or echoing it."""
    if not KEY_FILE.is_file():
        raise RuntimeError('local credential file unavailable')
    if KEY_FILE.stat().st_mode & 0o077:
        raise RuntimeError('credential file permissions too broad')
    value = KEY_FILE.read_text().strip()
    if not value or any(ch.isspace() for ch in value):
        raise RuntimeError('invalid local credential')
    return value


def carry(c):
    if not amended(c):
        return 0
    return prior(time.time())['requests']


def prior(now):
    records = load(Path('results/phase05a/audit-20261220/network.json'))
    dates = [datetime.fromisoformat(r['response_date_utc'].replace('Z', '+00:00')).timestamp()
             for r in records if 'response_date_utc' in r]
    elapsed = int(now-min(dates))
    return dict(requests=len(records), failed=sum(r['http'] >= 400 for r in records),
                elapsed_lower_bound_s=elapsed, expired=elapsed >= LIMITS['seconds'],
                tokens=None, usd=None, evidence=digest(records))


def require_budget(now, tokens_only=False):
    history = prior(now)
    if history['expired']:
        raise RuntimeError('cross-run collection window exhausted')
    if history['tokens'] is None or (not tokens_only and history['usd'] is None):
        raise RuntimeError('unreconciled historical diagnostics')


def encode(obj):
    return json.dumps(obj, sort_keys=True, separators=(',', ':'), allow_nan=False)


def digest(obj):
    return hashlib.sha256(encode(obj).encode()).hexdigest()


def save(path, obj):
    with path.open('x') as file:
        file.write(encode(obj))
        file.flush()
        os.fsync(file.fileno())


def load(path):
    return json.loads(path.read_text())


AMENDED_LIMITS = dict(requests=400, tokens=4000000, usd=None, seconds=43200)


def check_config(config):
    tokens_only = config.get('accounting') == 'tokens'
    ceiling = AMENDED_LIMITS if config.get('window') in ('owner-autonomous-v2', 'owner-autonomous-v3') else LIMITS
    for k, v in ceiling.items():
        if k == 'seconds' and amended(config):
            v = 7200 if config.get('window') == 'owner-2h-v1' else v
        if tokens_only and k == 'usd':
            continue
        if not 0 < config[k] <= v:
            raise ValueError("invalid cap " + k)
    if tokens_only:
        if config['usd'] is not None or not config['model'] or not config['served']:
            raise ValueError('invalid token accounting configuration')
        return
    for k in ('usd_per_million_input', 'usd_per_million_output'):
        if not config.get(k) or not math.isfinite(config[k]) or config[k] <= 0:
            raise ValueError("Missing audited rate: " + k)
    if not config.get('tariff_evidence') or not config['served'] or not config['model']:
        raise ValueError("No version or tariff evidence")


def fee(c, i, o):
    if c.get('accounting') == 'tokens':
        return None
    return (i*c['usd_per_million_input'] + o*c['usd_per_million_output']) / 1e6


def reserve(c, rows, count, elapsed, failures=0):
    held = carry(c)+failures
    total = sum(r['input']+r['output'] for r in rows)+held*(MAX_INPUT+MAX_OUTPUT)
    priced = c.get('accounting') != 'tokens'
    if (held+len(rows)+count > c['requests'] or elapsed+60*count > c['seconds']
            or total+count*(MAX_INPUT+MAX_OUTPUT) > c['tokens']
            or (priced and sum(r['usd'] for r in rows)+count*fee(c,MAX_INPUT,MAX_OUTPUT) > c['usd'])):
        raise RuntimeError("budget reservation refused")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def parse(obj, c):
    if obj.get('model') != c['served'] or not isinstance(obj.get('id'), str) or not obj['id']:
        raise ValueError('identity or receipt missing')
    usage = obj['usage']
    i, o = usage.get('prompt_tokens'), usage.get('completion_tokens')
    # Provider sometimes omits cache/reasoning detail. Record unknown as None
    # rather than inventing zero; total is validated strictly against i+o.
    cached = (usage.get('prompt_tokens_details') or {}).get('cached_tokens')
    reasoning = (usage.get('completion_tokens_details') or {}).get('reasoning_tokens')
    if (not all(type(x) is int for x in (i, o)) or not 0 < i <= MAX_INPUT
            or not 0 <= o <= MAX_OUTPUT or usage.get('total_tokens') != i + o
            or (cached is not None and (type(cached) is not int or not 0 <= cached <= i))
            or (reasoning is not None and (type(reasoning) is not int or reasoning < 0))):
        raise ValueError('unknown or out of range usage')
    if not isinstance(obj.get('choices'), list) or len(obj['choices']) != 1:
        raise ValueError('malformed choices')
    choice = obj['choices'][0]
    answer = (choice.get('message') or {}).get('content')
    if choice['finish_reason'] != 'stop' or not isinstance(answer, str):
        answer = None
    return dict(receipt=obj['id'], model=obj['model'], input=i, output=o, cached=cached,
                reasoning=reasoning, fingerprint=obj.get('system_fingerprint'),
                usd=fee(c,i,o), finish=choice['finish_reason'], answer=answer)


class Campaign:
    def __init__(self, folder, protocol, readonly=False, root=None):
        self.path, self.protocol, self.readonly = folder, protocol, readonly
        self.c = protocol['config']
        check_config(self.c)
        base = Path(root) if root is not None else ROOT
        if not readonly:
            if not amended(self.c):
                require_budget(time.time(), self.c.get('accounting') == 'tokens')
            self.token = secret()
            base.mkdir(parents=True, exist_ok=True, mode=0o700)
            self.lock = (base/'.lock').open('a')
            fcntl.flock(self.lock, fcntl.LOCK_EX|fcntl.LOCK_NB)
            # Fail closed: one campaign across run IDs, including restarts.
            if not (base/'campaign.json').exists():
                save(base/'campaign.json', dict(run=folder.name, start=time.time(), runs={folder.name: time.time()}))
            meta = load(base/'campaign.json')
            if self.c.get('window') == 'owner-autonomous-v3':
                # Independent development streams share one lock and audit root.
                runs = meta.setdefault('runs', {meta['run']: meta['start']})
                # Streams are sequential: unresolved pending in this folder
                # blocks below; other archived streams are excluded by root.
                if folder.name not in runs:
                    runs[folder.name] = time.time()
                    (base/'campaign.json').write_text(encode(meta))
                self.start = runs[folder.name]
            else:
                if meta['run'] != folder.name:
                    raise RuntimeError('another campaign exists')
                self.start = meta['start']
            folder.mkdir(exist_ok=True, mode=0o700)
            if not (folder/'protocol.json').exists():
                save(folder/'protocol.json', protocol)
        if load(folder/'protocol.json') != protocol or (folder/'pending').exists():
            raise RuntimeError("protocol drift or unresolved request, reconcile before continuing")
        self.history = [json.loads(s) for s in (folder/'attempts.jsonl').read_text().splitlines()] if (
            folder/'attempts.jsonl').exists() else []
        self.used = []
        self.receipts = set()
        self.failures = []

    def seal(self, name, value):
        path = self.path / (name + '.json')
        if not path.exists() and not self.readonly:
            save(path, value)
        if load(path) != value:
            raise ValueError("replay mismatch: " + name)

    def call(self, label, prompt, block=1):
        if len(prompt.encode())+256 > MAX_INPUT:
            raise ValueError('prompt exceeds locked limit')
        payload = dict(model=self.c['model'], temperature=0, max_tokens=MAX_OUTPUT,
                       messages=[dict(role='user', content=prompt)])
        index = len(self.used)
        planned = dict(id=label, mode='live', run=self.path.name, requested=self.c['model'],
                   retry_parent=None, request=digest(payload),
                       previous=digest(self.used[-1] if self.used else self.protocol))
        raw = self.path / f'receipt-{index:03}.json'
        failed = self.path / f'failed-{index:03}.json'
        if failed.exists():
            error = load(failed)
            if (not amended(self.c) or error['attempt'] != planned or error['http'] not in RETRYABLE
                    or error['endMs'] < error['startMs'] or carry(self.c)+len(self.failures)>=15):
                raise RuntimeError('invalid retry history')
            self.failures.append(error)
            planned.update(id=label+':retry1',retry_parent=label,previous=digest(error))
        if index < len(self.history):
            row = self.history[index]
            obj = load(raw)
            if (any(row[k]!=v for k,v in planned.items()) or digest(obj)!=row['response']
                    or any(row[k]!=v for k,v in parse(obj,self.c).items())):
                raise ValueError('receipt mismatch')
        else:
            if self.readonly:
                raise RuntimeError('missing attempt')
            reserve(self.c, self.used, block, time.time()-self.start,len(self.failures))
            pending = self.path/'pending'
            save(pending, planned)
            start = time.time_ns()//10**6
            req = urllib.request.Request(URL, data=encode(payload).encode(),
                   headers={'Authorization':'Bearer '+self.token, 'Content-Type':'application/json'})
            try:
                with urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect()).open(req, timeout=60) as response:
                    status = response.status
                    data = response.read()
                if self.token.encode() in data:
                    raise ValueError("credential in response")
                obj = json.loads(data)
            except Exception as exc:
                if (amended(self.c) and isinstance(exc,urllib.error.HTTPError) and exc.code in RETRYABLE
                        and not failed.exists() and carry(self.c)+len(self.failures)<15):
                    save(failed,dict(attempt=planned,http=exc.code,startMs=start,
                                     endMs=time.time_ns()//10**6,usage=None))
                    exc.close()
                    pending.unlink()
                    time.sleep(2)
                    return self.call(label,prompt,block)
                save(self.path/'interrupted.json',dict(id=label, status=getattr(exc,'code','unknown'),
                     startMs=start,endMs=time.time_ns()//10**6,usage=None))
                raise RuntimeError("unreconciled service failure; no automatic retry") from None
            save(raw, obj)
            row = dict(**planned, **parse(obj,self.c), http=status, response=digest(obj), startMs=start,
                       endMs=time.time_ns()//10**6)
            with (self.path/'attempts.jsonl').open('a') as file:
                file.write(encode(row)+'\n')
                file.flush()
                os.fsync(file.fileno())
            pending.unlink()
        if (row['http'] != 200 or row['receipt'] in self.receipts or row['endMs'] < row['startMs']
            or self.used and (row['startMs'] < self.used[-1]['endMs'] or
                      row['fingerprint'] != self.used[0]['fingerprint'])):
            raise ValueError('duplicate or invalid receipt')
        self.receipts.add(row['receipt'])
        self.used.append(row)
        if not self.readonly:
            reserve(self.c,self.used,0,time.time()-self.start,len(self.failures))
        return row['answer']
