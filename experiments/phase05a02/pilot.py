"""One 05A-02 stream: six segments, 120 experience tasks, 3+ checkpoints.

Every state transition is derived from sealed evidence. All requests are real
provider calls; replay consumes immutable receipts and never re-dispatches.
"""
import random
import re
import subprocess
from pathlib import Path

from src.evolution import controller as ctl
from experiments.phase05a import service, stats
from experiments.phase05a.service import Campaign, digest, encode, reserve, carry, MAX_INPUT, MAX_OUTPUT
from . import tasks

STREAM_ROOT = Path("results/phase05a02/live")
MARGIN = 1e-9
ENV = 'thermal-v2'


def protocol(config, seed, run):
    files = [Path('experiments/phase05a02') / name for name in (
        '__init__.py', 'pilot.py', 'tasks.py')] + [
        Path('experiments/phase05a/service.py'),
        Path('experiments/phase05a/stats.py'),
        Path('experiments/phase05a/tasks.py'),
        Path('src/evolution/controller.py'), Path('ledger.mjs')]
    return dict(mode='live', run=run, seed=seed, config=config, threshold=.8,
                code={str(f): digest(f.read_text()) for f in files},
                manifest={k: [digest(t) for t in v] for k, v in tasks.pools(seed).items()})


def public_family(t):
    text = t['text']
    if text.startswith('House-v2 unit conversion'):
        return 'units'
    if 'heat flow' in text:
        return 'flow'
    return 'parallel' if 'in parallel' in text else 'series'


def question(t, units):
    notes = [u['text'] for u in units]
    if t.get('source') and t.get('rule') and not notes:
        notes = [t['rule']]
    joined = ' '.join(notes)
    if len(units) > 2 or len(joined.encode()) > 512:
        raise ValueError('context budget')
    return ('Rule: ' + joined + ' ' if joined else '') + t['text']


def candidate(t, text, uid):
    if not ctl.admissible(text):
        return None
    return dict(id=uid, family=public_family(t), text=text, source=[t['id']],
                parents=[], length_bytes=len(text.encode()), env=ENV,
                **{'in': 'resistance',
                   'out': 'watts' if t['family'] == 'flow' else 'resistance'})


def observe(api, rng, t, before, after, prefix, remaining):
    arms = ['before', 'after']
    rng.shuffle(arms)
    response = {}
    for j, arm in enumerate(arms):
        units = before if arm == 'before' else after
        response[arm] = api.call(prefix + ':' + t['id'] + ':' + arm,
                                 question(t, units), remaining - j)
    return [response['before'], response['after']]


def compose_candidates(kb, bank):
    out = []
    for left in kb:
        for right in kb:
            if left['id'] == right['id']:
                continue
            if left['parents'] or right['parents']:
                continue
            unit = ctl.compose(left, right, ENV)
            if unit is None:
                continue
            if any(u['text'] == unit['text'] for u in bank):
                continue
            out.append(unit)
    return out

def base_for(kb, unit):
    base = [v for v in ctl.route(kb, unit['family'], ENV) if v['id'] != unit['id']]
    if unit.get('parents'):
        base = [v for v in base if v['id'] not in unit['parents']]
    return base


def fits(t, units):
    try:
        return len(question(t, units).encode()) + 256 <= service.MAX_INPUT
    except ValueError:
        return False


def measure(api, rng, seg, pool, bank, kb, counts, decisions, pairs, evidence):
    """One independent two-pair block per available family/action.

    For each family we choose between re-measuring an active unit, exploring a
    fresh candidate, or testing a composed candidate. Counts are keyed by the
    exact unit + background evidence group.
    """
    available = list(tasks.FAMILIES)
    # Composed candidates enter the candidate pool from segment 1 onward.
    combos = compose_candidates(kb, bank) if seg >= 1 else []
    while available:
        options = []
        for u in bank:
            if u['family'] not in available:
                continue
            base = base_for(kb, u)
            if len(base) >= 2:
                continue
            relevant = [t for t in pool if public_family(t) == u['family']]
            if not relevant or not all(fits(t, base) and fits(t, base + [u]) for t in relevant):
                continue
            cost = sum(len(question(t, base).encode()) +
                       len(question(t, base + [u]).encode()) + 256
                       for t in relevant)
            if cost == 0:
                continue
            key = digest([u, base])
            a = counts.setdefault(key, [1, 1, 1])
            options.append(dict(id=u['id'], key=key, fresh=sum(a) == 3,
                                prior=a.copy(), kind='unit', **ctl.estimate(a, cost)))
        for u in combos:
            if u['family'] not in available:
                continue
            if any(o['id'] == u['id'] for o in options):
                continue
            base = base_for(kb, u)
            relevant = [t for t in pool if public_family(t) == u['family']]
            if not relevant or not all(fits(t, base) and fits(t, base + [u]) for t in relevant):
                continue
            cost = sum(len(question(t, base).encode()) +
                       len(question(t, base + [u]).encode()) + 256
                       for t in relevant)
            if cost == 0:
                continue
            key = digest([u, base])
            a = counts.setdefault(key, [1, 1, 1])
            options.append(dict(id=u['id'], key=key, fresh=sum(a) == 3,
                                prior=a.copy(), kind='compose', **ctl.estimate(a, cost)))
        if not options:
            break
        pick = max(options, key=lambda x: (x['fresh'], x.get('kind') == 'compose',
                   x['voi_per_cost'], x['variance'] / x['cost'], x['id']))
        u = next(x for x in bank + combos if x['id'] == pick['id'])
        if u not in bank:
            bank.append(u)
        base = base_for(kb, u)
        if digest([u, base]) != pick['key']:
            raise ValueError('option background drift')
        available.remove(u['family'])
        a = counts[pick['key']]
        ranking = [x['id'] for x in sorted(options,
                   key=lambda x: (x['fresh'], x.get('kind') == 'compose', x['voi_per_cost'],
                                  x['variance'] / x['cost'], x['id']), reverse=True)]
        plan = dict(segment=seg, options=options, ranking=ranking,
                    selected=u['id'], background=base,
                    reason='explore, then two-step VoI per cost, variance tie-break')
        api.seal('decision-' + str(len(decisions)), plan)
        delta = []
        for j, t in enumerate(v for v in pool if public_family(v) == u['family']):
            replies = observe(api, rng, t, base, ctl.route(base + [u], public_family(t), ENV),
                              'P', 4 - 2 * j)
            x, y = [tasks.score(t, r) for r in replies]
            pairs.append(dict(task=t['id'], unit=u['id'], scores=[x, y]))
            if None not in (x, y):
                delta.append(y - x)
                a[y - x + 1] += 1
        action = ctl.transition(kb, u, a) if len(delta) == 2 else 'incomplete'
        decisions.append(dict(**plan, delta=delta, posterior=a.copy(), action=action,
                              estimate=ctl.mean(a), kb_hash=digest(kb)))
        evidence.append(dict(segment=seg, unit=u['id'], action=action,
                             posterior=a.copy(), delta=delta,
                             options=len(options), ranking=ranking))


def ledger(api):
    rows = api.used
    if len({r['id'] for r in rows}) != len(rows) or (api.readonly and len(rows) != len(api.history)):
        raise ValueError('unmatched attempt')
    if len(list(api.path.glob('receipt-*.json'))) != len(rows):
        raise ValueError('unmatched receipt')
    if len(list(api.path.glob('failed-*.json'))) != len(api.failures):
        raise ValueError('unmatched failure')
    reserve(api.c, rows, 0, (rows[-1]['endMs'] - rows[0]['startMs']) / 1000, len(api.failures))
    events = [dict(id=r['id'], method='05A-02', task=r['id'], model=r['model'],
                   seed=str(api.protocol['seed']),
                   stage='extraction' if r['id'].startswith('X') else 'rollout',
                   status='failed' if r['answer'] is None else 'ok', cpuMs=0, gpuMs=0,
                   **{k: r[k] for k in ['input', 'output', 'startMs', 'endMs']},
                   cached=r['cached'] or 0) for r in rows]
    script = """import {account} from './ledger.mjs';
    import {readFileSync} from 'node:fs';
    console.log(JSON.stringify(account(JSON.parse(readFileSync(0,'utf8')))));"""
    import json
    total = json.loads(subprocess.check_output(['node', '--input-type=module', '-e', script],
                        input=encode(events), text=True, env={}))
    usd = None if api.c.get('accounting') == 'tokens' else sum(r['usd'] for r in rows)
    held = carry(api.c) + len(api.failures)
    total.update(usd_upper_bound=usd, requests=len(rows) + held,
                 unknown_usage_requests=held,
                 reserved_tokens=held * (MAX_INPUT + MAX_OUTPUT),
                 cached_known=sum(r['cached'] is not None for r in rows),
                 reasoning_known=sum(r['reasoning'] is not None for r in rows),
                 reasoning=sum(r['reasoning'] or 0 for r in rows),
                 device_times='unobserved, ledger zeros are placeholders only')
    api.seal('ledger', events)
    api.seal('costs', total)
    return total


def execute(folder, cfg, seed, readonly=False):
    api = Campaign(folder, protocol(cfg, seed, folder.name), readonly, root=STREAM_ROOT)
    rng = random.Random(seed)
    pools = tasks.pools(seed)
    api.seal('manifest', api.protocol['manifest'])
    api.seal('budget', {k: cfg[k] for k in ('requests', 'seconds', 'tokens', 'usd')})
    api.seal('lock', dict(protocol=digest(api.protocol)))
    consecutive = 0
    for j in range(3):
        ans = api.call('preflight:' + str(j), f'Return only the sum of {j+2} and seven.')
        consecutive = consecutive + 1 if ans and ans.strip() == str(j + 9) else 0
        if consecutive == 2:
            break
    if consecutive != 2:
        raise ValueError('preflight failed')
    kb, bank, counts = [], [], {}
    experience, decisions, probes, snapshots, extractions, evidence = [], [], [], [], [], []
    for seg in range(tasks.SEGMENTS):
        before = kb.copy()
        winners = {}
        for t in pools['E' + str(seg)]:
            used = ctl.route(kb, public_family(t), ENV)
            q = question(t, used)
            ans = api.call('E:' + t['id'], q)
            result = tasks.score(t, ans)
            experience.append(dict(id=t['id'], family=public_family(t),
                                   injected=[u['id'] for u in used], score=result))
            if result == 1:
                winners.setdefault(public_family(t), (t, ans, q))
        families = list(winners)
        rng.shuffle(families)
        families.sort(key=lambda f: sum(u['family'] == f for u in bank))
        for f in families:
            if sum(u['family'] == f for u in bank) >= 1:
                extractions.append(dict(family=f, admitted=False,
                                        reason='family_already_represented'))
                continue
            if sum(e.get('admitted') for e in extractions) >= 4:
                break
            t, ans, q = winners[f]
            uid = 'X:' + t['id']
            if any(u['id'] == uid for u in bank):
                continue
            prompt = ("Extract the general reusable rule from this verified example in one "
                      "sentence of at most one hundred ninety ASCII characters. Use only English "
                      "letters, spaces, commas, periods, semicolons, and hyphens. Do not use "
                      "digits. State the operation and say to multiply by one thousand. Mention "
                      "thermal resistance, kelvin, and watt. Example: " + q +
                      " Verified answer: " + ans.strip() + " Rule:")
            reply = api.call(uid, prompt)
            text = (reply or '').strip()
            if text.lower().startswith('rule:'):
                text = text[5:].strip()
            u = candidate(t, text, uid)
            admitted = bool(u and all(v['text'] != text for v in bank))
            if admitted:
                bank.append(u)
            extractions.append(dict(uid=uid, source=t['id'], reply_digest=digest(text),
                                    admitted=admitted, reason=None if admitted else
                                    ('not_admissible' if not u else 'duplicate_text'),
                                    length=len(text)))
        if not bank and seg == 0:
            raise ValueError('no admissible extracted unit')
        measure(api, rng, seg, pools['P' + str(seg)], bank, kb, counts, decisions, probes, evidence)
        effects = {}
        for f in tasks.FAMILIES:
            old, new = ctl.route(before, f, ENV), ctl.route(kb, f, ENV)
            if old == new:
                effects[f] = 0.
            else:
                change = next((d for d in reversed(decisions)
                               if d['segment'] == seg and
                               any(u['id'] == d['selected'] for u in old + new)), None)
                if change is not None:
                    effects[f] = change['estimate'] * (1 if change['action'] == 'activate' else -1)
        snap = dict(before=before, after=kb.copy(), segment=seg, effects=effects,
                    prediction=sum(effects.values()) / 4, bounds=[-1, 1],
                    uncertainty='support only, no calibrated interval in development',
                    prefix=digest(api.used))
        api.seal('prediction-' + str(seg), snap)
        snapshots.append(snap)
    api.seal('units', bank)
    api.seal('extractions', extractions)
    api.seal('decisions', decisions)
    api.seal('experience', experience)
    api.seal('predictions', snapshots)
    answers = []
    for seg, snap in enumerate(snapshots):
        for t in pools['H' + str(seg)]:
            arms = [ctl.route(snap[k], public_family(t), ENV) for k in ('before', 'after')]
            answers.extend((t['id'], r) for r in observe(api, rng, t, *arms, 'H', 2))
    scores = tasks.heldout(seed, answers)
    hrows = list(zip(scores[::2], scores[1::2]))
    api.seal('pairs', dict(probes=probes,
                           heldout=[dict(task=answers[i * 2][0], scores=list(v))
                                    for i, v in enumerate(hrows)]))
    costs = ledger(api)
    api.seal('effects', {u['id']: stats.paired([r['scores'] for r in probes if r['unit'] == u['id']])
                         for u in bank})
    composed = [u for u in bank if u.get('parents')]
    composed_ids = {u['id'] for u in composed}
    composed_decisions = [d for d in decisions if d['selected'] in composed_ids]
    composed_probes = sum(1 for p in probes if p['unit'] in composed_ids)
    composition = dict(candidates=len(composed), decisions=len(composed_decisions),
                       activated=sum(d['action'] == 'activate' for d in composed_decisions),
                       probes=composed_probes,
                       legal=all(ctl.admissible(u['text']) and u['env'] == ENV and
                                 all(ctl.admissible(units[p]['text']) for p in u['parents'])
                                 for u in composed for units in [{v['id']: v for v in bank}]))
    bank_ids = {u['id'] for u in bank}
    probe_ids = {p['unit'] for p in probes}
    injected_ids = {uid for e in experience for uid in e['injected']}
    traced = bool(injected_ids & probe_ids) and injected_ids <= bank_ids
    a4 = (all(ctl.admissible(u['text']) and u['env'] == ENV and
              len(u['text'].encode()) <= 480 for u in bank)
          and len({u['id'] for u in bank}) == len(bank)
          and len({u['text'] for u in bank}) == len(bank)
          and all(u['source'] and u['source'] != [''] for u in bank))
    audit = dict(seed=seed, run=folder.name,
                 complete_e=sum(e['score'] is not None for e in experience),
                 n_e=len(experience),
                 used=any(e['injected'] for e in experience),
                 traced=traced,
                 injected=sorted(injected_ids), probed=sorted(probe_ids),
                 choice=any(len(d['options']) > 1 for d in decisions),
                 reeval=any(not next(o['fresh'] for o in d['options'] if o['id'] == d['selected'])
                            and d['delta'] for d in decisions),
                 p=stats.paired([p['scores'] for p in probes]),
                 h=stats.paired(hrows),
                 changed=any(s['before'] != s['after'] for s in snapshots),
                 checkpoints=[dict(size=len(s['after']), predicted=s['prediction'],
                                   observed=stats.paired(hrows[4 * i:4 * i + 4]))
                              for i, s in enumerate(snapshots)],
                 decisions=len(decisions), composed=sum(bool(u['parents']) for u in bank),
                 composition=composition,
                 checkpoints_ok=all(c['observed']['complete'] == c['observed']['planned']
                                    for c in [dict(observed=stats.paired(hrows[4 * i:4 * i + 4]))
                                              for i in range(tasks.SEGMENTS)]),
                 a4=a4, costs=costs)
    api.seal('summary', audit)
    return audit


