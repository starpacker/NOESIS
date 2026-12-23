"""Versioned round-2 protocol paths and encoding (preserves phase06/conf-01)."""
from __future__ import annotations

import os
from pathlib import Path

from experiments.phase06 import protocol as base

encode = base.encode
digest = base.digest
sha256_files = base.sha256_files
utc_now = base.utc_now
write_json = base.write_json
read_json = base.read_json
lock_file = base.lock_file
lock_json = base.lock_json
verify_lock = base.verify_lock

ROOT = Path(__file__).resolve().parents[2]
PUBLIC_ROOT = ROOT / 'results' / 'phase06_v2'
PRIVATE_ROOT = Path(os.environ.get('NOESIS_PRIVATE_ROOT_V2',
                                   '/data/yjh/noesis_private/phase06_v2'))


def public_run_dir(run_id: str) -> Path:
    if not run_id or '/' in run_id or '..' in run_id:
        raise ValueError('invalid run_id')
    return PUBLIC_ROOT / run_id


def private_run_dir(run_id: str) -> Path:
    if not run_id or '/' in run_id or '..' in run_id:
        raise ValueError('invalid run_id')
    path = PRIVATE_ROOT / run_id
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    return path
