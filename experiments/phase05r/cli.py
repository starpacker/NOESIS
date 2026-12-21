"""Command line interface for Phase 05R independent audits and studies.

Supported commands:
  audit  --source results/phase05b/evidence
  plan   --study composition|measurement|drift|library --run-id RUN [--seed N]
  collect --mode live|replay --run-id RUN [--resume]
  verify --run-id RUN
  report --run-id RUN
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from experiments.phase05r import audit, protocol


def _study(args):
    if getattr(args, 'study', None):
        return args.study
    p = protocol.public_run_dir(args.run_id) / 'protocol.json'
    if not p.is_file():
        return None
    return protocol.read_json(p).get('study')


def cmd_audit(args):
    out = audit.run_audit(args.source)
    # Deterministic path keyed by source label; never touch the old baseline
    # audit_973b08e.json file in this repository.
    name = 'audit_phase05b.json' if 'phase05b' in str(args.source) else 'audit.json'
    path = protocol.PUBLIC_ROOT / name
    protocol.write_json(path, out)
    print(json.dumps({
        'r0_status': out['r0']['status'],
        'max_numeric_delta': out['max_numeric_delta'],
        'errors': out['errors'],
        'output': str(path),
    }, sort_keys=True))
    return 0 if out['r0']['status'] == 'PASS' else 1


def _module(study):
    if study == 'measurement':
        from experiments.phase05r import measurement
        return measurement
    if study == 'composition':
        from experiments.phase05r import studies
        return studies
    if study == 'drift':
        from experiments.phase05r import drift
        return drift
    if study == 'library':
        from experiments.phase05r import library
        return library
    raise ValueError('unknown study: ' + str(study))


def cmd_plan(args):
    return _module(args.study).plan(args.run_id, seed=args.seed,
                                    study=args.study)


def cmd_collect(args):
    return _module(_study(args)).collect(args.run_id, mode=args.mode,
                                         resume=args.resume,
                                         study=_study(args))


def cmd_verify(args):
    return _module(_study(args)).verify(args.run_id, study=_study(args))


def cmd_report(args):
    return _module(_study(args)).report(args.run_id, study=_study(args))


def build_parser():
    p = argparse.ArgumentParser(prog='python3 -m experiments.phase05r.cli')
    sub = p.add_subparsers(dest='command', required=True)
    a = sub.add_parser('audit')
    a.add_argument('--source', default='results/phase05b/evidence')
    a.set_defaults(func=cmd_audit)

    pl = sub.add_parser('plan')
    pl.add_argument('--study', required=True,
                    choices=['composition', 'measurement', 'drift', 'library'])
    pl.add_argument('--run-id', required=True)
    pl.add_argument('--seed', type=int, default=None)
    pl.add_argument('--replan', action='store_true')
    pl.set_defaults(func=cmd_plan)

    c = sub.add_parser('collect')
    c.add_argument('--study', default=None,
                   choices=['composition', 'measurement', 'drift', 'library'])
    c.add_argument('--mode', required=True, choices=['live', 'replay'])
    c.add_argument('--run-id', required=True)
    c.add_argument('--resume', action='store_true')
    c.set_defaults(func=cmd_collect)

    v = sub.add_parser('verify')
    v.add_argument('--study', default=None,
                   choices=['composition', 'measurement', 'drift', 'library'])
    v.add_argument('--run-id', required=True)
    v.set_defaults(func=cmd_verify)

    r = sub.add_parser('report')
    r.add_argument('--study', default=None,
                   choices=['composition', 'measurement', 'drift', 'library'])
    r.add_argument('--run-id', required=True)
    r.set_defaults(func=cmd_report)
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == '__main__':
    sys.exit(main())
