"""Protocol hashing, run storage, and private directory helpers for Phase 05R.

Public outputs live in results/phase05r/<run_id>/.  Unredacted receipts and
response tables are kept outside the repository in a private root.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
PRIVATE_ROOT = Path(os.getenv('NOESIS_05R_PRIVATE',
                              '/data/yjh/noesis_private/phase05r'))
PUBLIC_ROOT = REPO_ROOT / 'results/phase05r'


def encode(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(',', ':'),
                      allow_nan=False)


def digest(obj) -> str:
    return hashlib.sha256(encode(obj).encode()).hexdigest()


def sha256_file(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def utc_now() -> str:
    return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())


def write_json(path: Path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, sort_keys=True) + '\n')


def read_json(path: Path):
    return json.loads(Path(path).read_text())


def public_run_dir(run_id: str) -> Path:
    safe = ''.join(ch for ch in run_id if ch.isalnum() or ch in '-_')
    if not safe or safe != run_id:
        raise ValueError('unsafe run_id')
    return PUBLIC_ROOT / run_id


def private_run_dir(study: str, run_id: str) -> Path:
    safe = ''.join(ch for ch in run_id if ch.isalnum() or ch in '-_')
    if not safe or safe != run_id:
        raise ValueError('unsafe run_id')
    path = PRIVATE_ROOT / study / run_id
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    return path


def protocol_files(files):
    return {str(f): sha256_file(REPO_ROOT / f) for f in files}


def freeze_protocol(study: str, run_id: str, protocol: dict, *,
                    private: bool = False) -> Path:
    folder = (private_run_dir(study, run_id) if private
              else public_run_dir(run_id))
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / 'protocol.json'
    if path.exists():
        existing = read_json(path)
        if existing != protocol:
            raise RuntimeError('protocol drift for ' + run_id)
        return path
    write_json(path, protocol)
    return path


def load_protocol(folder: Path) -> dict:
    return read_json(Path(folder) / 'protocol.json')


def lock_event(folder: Path, event: str, payload: dict):
    path = Path(folder) / 'lock_events.jsonl'
    row = dict(event=event, at=utc_now(), payload=payload)
    with path.open('a') as f:
        f.write(encode(row) + '\n')
