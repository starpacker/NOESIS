"""Phase 06 protocol utilities: canonical encoding, provenance, paths, locks."""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PUBLIC_ROOT = ROOT / 'results' / 'phase06'
PRIVATE_ROOT = Path(os.environ.get('NOESIS_PRIVATE_ROOT', '/data/yjh/noesis_private/phase06'))


def encode(value) -> str:
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False)


def digest(value) -> str:
    return hashlib.sha256(encode(value).encode()).hexdigest()


def sha256_files(paths) -> str:
    h = hashlib.sha256()
    for path in sorted(Path(p) for p in paths):
        h.update(str(path.name).encode())
        h.update(b'\0')
        h.update(path.read_bytes())
    return h.hexdigest()


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace('+00:00', 'Z')


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + '\n')
    tmp.replace(path)
    return path


def read_json(path):
    return json.loads(Path(path).read_text())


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


def lock_file(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = encode(value) + '\n'
    if path.exists() and path.read_text() != payload:
        raise RuntimeError('locked file drift: ' + str(path))
    with open(path, 'x') as handle:
        handle.write(payload)
    os.chmod(path, 0o444)
    return digest(value)


def lock_json(path, value):
    path = Path(path)
    if path.exists():
        existing = read_json(path)
        if existing != value:
            raise RuntimeError('locked protocol drift: ' + str(path))
        return existing
    write_json(path, value)
    os.chmod(path, 0o444)
    lock_path = path.with_suffix(path.suffix + '.sha256')
    lock_path.write_text(digest(value) + '\n')
    os.chmod(lock_path, 0o444)
    return value


def verify_lock(path, value=None):
    path = Path(path)
    lock_path = path.with_suffix(path.suffix + '.sha256')
    if not path.exists() or not lock_path.exists():
        return False
    existing = read_json(path)
    if value is not None and existing != value:
        return False
    return lock_path.read_text().strip() == digest(existing)
