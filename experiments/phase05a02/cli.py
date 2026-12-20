"""CLI for GOAL 05A-02 multi-stream sustained evolution."""
import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

from experiments.phase05a import service
from experiments.phase05a.service import check_config, digest, encode, load, save
from . import pilot, replay, tasks
from experiments.phase05a import stats


def software(seed):
    checks = tasks.validate(seed)
    for name, cmd in [('node', ['node', '--test', 'phase00.test.mjs',
                                *map(str, sorted(Path('experiments').glob('phase*/*.test.mjs')))]),
                      ('python', [sys.executable, '-m', 'unittest', 'discover', '-s',
                                  'experiments/phase05a', '-p', 'test_*.py']),
                      ('python02', [sys.executable, '-m', 'unittest', 'discover', '-s',
                                    'experiments/phase05a02', '-p', 'test_*.py'])]:
        r = subprocess.run(cmd, capture_output=True, text=True)
        checks[name] = dict(ok=r.returncode == 0,
                            summary=(r.stdout if name == 'node' else r.stderr).splitlines()[-8:])
    checks['freeze'] = 'BLOCKED'
    trusted = Path(os.getenv('NOESIS_FREEZE_ROOT', '.'))
    files = ('benchmark.lock.json', 'benchmark.mjs', 'freeze.mjs')
    if (trusted / '.evaluation/seed').is_file() and all(
            (trusted / f).is_file() and (trusted / f).read_bytes() == Path(f).read_bytes()
            for f in files):
        run = subprocess.run(['node', 'freeze.mjs'], cwd=trusted, capture_output=True,
                             env={'PATH': os.environ['PATH']})
        checks['freeze'] = 'PASS' if run.returncode == 0 else 'FAIL'
        checks['freeze_digest'] = digest(run.stdout.decode())
    return checks


def security_scan(folder, audit):
    """Local A4 checks that do not disclose credential bytes."""
    folder = Path(folder)
    files = sorted(p for p in folder.iterdir() if p.is_file())
    if (folder / 'pending').exists() or (folder / 'interrupted.json').exists():
        return False
    if len(list(folder.glob('receipt-*.json'))) != len(
            (folder / 'attempts.jsonl').read_text().splitlines()):
        return False
    try:
        token = service.secret().encode()
    except RuntimeError:
        return False
    for p in files:
        if token in p.read_bytes():
            return False
    rows = [json.loads(line) for line in
            (folder / 'attempts.jsonl').read_text().splitlines()]
    if len({r['receipt'] for r in rows}) != len(rows):
        return False
    if audit.get('complete_e') != audit.get('n_e'):
        return False
    return bool(audit.get('a4'))


def run_status(audits, checks, replays=None):
    s = (checks['freeze'] == 'PASS' and checks['checked'] >= 400 and
         checks['per_family'] >= 100 and checks['max_relative_error'] <= 1e-10 and
         all(checks[k]['ok'] for k in ('node', 'python', 'python02')))
    streams = []
    for i, audit in enumerate(audits):
        rep = replays[i] if replays else None
        stream = dict(seed=audit['seed'], run=audit['run'],
                      A1=(audit['complete_e'] >= 114 and audit['n_e'] == 120 and
                          audit['used'] and audit.get('traced', False)),
                      A2=(audit['choice'] and audit['reeval'] and audit['decisions'] >= 6 and
                          audit.get('composition', {}).get('legal', False) and
                          audit.get('composition', {}).get('probes', 0) >= 1),
                      A3=(audit['checkpoints_ok'] and audit['h']['planned'] == 24 and
                          audit['h']['complete'] >= 23),
                      A4=bool(audit.get('a4')),
                      A5=bool(rep and rep.get('a5_local')) if rep is not None else None,
                      metrics=dict(complete_e=audit['complete_e'], n_e=audit['n_e'],
                                   decisions=audit['decisions'],
                                   composed=audit['composed'],
                                   composition=audit.get('composition'),
                                   p=audit['p']['mean'], p_complete=audit['p']['complete'],
                                   h=audit['h']['mean'], h_complete=audit['h']['complete'],
                                   changed=audit['changed'],
                                   costs=audit['costs']))
        streams.append(stream)
    gates = dict(A1=all(x['A1'] for x in streams),
                 A2=all(x['A2'] for x in streams),
                 A3=all(x['A3'] for x in streams),
                 A4=all(x['A4'] for x in streams),
                 A5=all(bool(x['A5']) for x in streams))
    status = ('PASS' if s and all(gates.values()) else
              'BLOCKED' if not s else 'INCOMPLETE' if not gates['A1'] or not gates['A3']
              else 'FAIL')
    return dict(status=status, gates=gates, streams=streams, software=checks)


def verify(folder, cfg, seed, config_path):
    folder = Path(folder)
    audit = pilot.execute(folder, cfg, seed, readonly=True)
    rep = replay.replay(folder, seed, config_path)
    for key in ('complete_e', 'n_e', 'used', 'traced', 'choice', 'reeval', 'changed',
                'decisions', 'composed', 'composition', 'checkpoints_ok', 'p', 'h'):
        if audit.get(key) != rep.get(key):
            raise ValueError('replay mismatch on ' + key)
    if audit.get('a4') != rep.get('a4') or not rep.get('a5_local'):
        raise ValueError('replay safety/reproduction gate mismatch')
    files = {p.name: digest(p.read_text()) for p in folder.iterdir()
             if p.name not in ('checksums.json', 'gate.json', 'review.json', 'report.md',
                               'checkpoints.svg')}
    if (folder / 'checksums.json').exists():
        if files != load(folder / 'checksums.json'):
            raise ValueError('file hash mismatch')
    else:
        save(folder / 'checksums.json', files)
    review = load(folder / 'review.json') if (folder / 'review.json').exists() else {}
    reviewed = (review.get('checked_digest') == digest(files) and
                bool(review.get('provider_audit_reference')) and
                review.get('receipts_checked') == audit['costs']['requests'])
    safe = security_scan(folder, audit)
    gates = dict(rep['gates_without_external_review'])
    result = dict(review_digest=digest(files), **{k: v for k, v in audit.items()
                                                 if k not in ('a4', 'a5')},
                  a4=bool(audit['a4'] and safe), a5=bool(rep['a5_local']),
                  verified=reviewed, gates=gates,
                  status=('PASS' if reviewed and all(gates.values()) else
                          'PENDING_EXTERNAL_REVIEW' if all(gates.values()) else 'FAIL'),
                  replay_digest=rep['replay_digest'],
                  gates_without_external_review=gates)
    (folder / 'gate.json').write_text(encode(result))
    lines = ['# 05A-02 / ' + folder.name, '',
             '| Segment | Active | Predicted | Observed | Complete |',
             '|---|---|---|---|---|']
    for i, row in enumerate(audit['checkpoints']):
        v = row['observed']
        lines.append(f"| {i + 1} | {row['size']} | {row['predicted']} | {v['mean']} | {v['complete']} |")
    (folder / 'checkpoints.svg').write_text(stats.chart(audit['checkpoints']))
    (folder / 'report.md').write_text('\n'.join(lines) + '\n\n~~~json\n' +
                                      json.dumps(result, indent=2) + '\n~~~\n')
    return result


def locked_pairs(path='experiments/phase05a02/locked_seeds.json'):
    data = load(Path(path))
    return list(zip(data['seeds'], data['run_ids']))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('cmd', choices=['validate', 'plan', 'run', 'verify', 'offline', 'status'])
    ap.add_argument('--seed', type=int, default=5301)
    ap.add_argument('--seeds', default='')
    ap.add_argument('--run-ids', default='')
    ap.add_argument('--config', default='experiments/phase05a02/pilot.gpt.json')
    ap.add_argument('--mode', choices=['live'], default='live')
    ap.add_argument('--run-id', default='gpt5301')
    args = ap.parse_args()
    if args.cmd == 'validate':
        print(json.dumps(tasks.validate(args.seed)))
        return 0
    cfg = load(Path(args.config))
    if args.cmd == 'plan':
        issues = []
        try:
            check_config(cfg)
        except ValueError as e:
            issues.append(str(e))
        try:
            service.secret()
        except RuntimeError as e:
            issues.append(str(e))
        return dict(config=cfg, issues=issues,
                    core_per_stream=3 + 120 + 6 * 4 + 6 * 16 + 6 * 8,
                    manifest=digest(tasks.pools(args.seed)))
    if args.cmd == 'offline':
        return software(args.seed)
    if args.cmd == 'status':
        if args.seeds:
            seeds = [int(x) for x in args.seeds.split(',')]
            runs = args.run_ids.split(',') if args.run_ids else [f'gpt{s}' for s in seeds]
            pairs = list(zip(seeds, runs))
        else:
            pairs = locked_pairs()
        audits, reps = [], []
        for seed, run in pairs:
            folder = pilot.STREAM_ROOT / run
            audits.append(pilot.execute(folder, cfg, seed, readonly=True))
            reps.append(replay.replay(folder, seed, args.config))
        return run_status(audits, software(pairs[0][0]), reps)
    if not re.fullmatch('[A-Za-z0-9_-]{1,64}', args.run_id):
        ap.error('invalid run id')
    if args.cmd == 'run':
        tasks.validate(args.seed)
        folder = pilot.STREAM_ROOT / args.run_id
        pilot.execute(folder, cfg, args.seed)
        return verify(folder, cfg, args.seed, args.config)
    folder = pilot.STREAM_ROOT / args.run_id
    return verify(folder, cfg, args.seed, args.config)


if __name__ == '__main__':
    os.umask(0o077)
    print(json.dumps(main(), indent=2))
