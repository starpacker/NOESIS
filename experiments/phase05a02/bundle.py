"""Build a sanitized public evidence bundle from a private live stream folder.

The private live directory keeps raw provider responses and attempt answers.
This bundle keeps sealed decisions, predictions, pairs, ledger, costs, gate,
replay output and SHA-256 digests of raw receipts, never raw completions or
credentials. It verifies that no credential bytes and no raw answer text leak
into the bundle before writing checksums.
"""
import argparse
import json
from pathlib import Path

from experiments.phase05a import service
from experiments.phase05a.service import digest, encode, load
from . import replay

SKIP = {'attempts.jsonl', 'checksums.json', 'review.json'}


def build(live, out, seed, config_path):
    live, out = Path(live), Path(out)
    out.mkdir(parents=True, exist_ok=True)
    rows = [json.loads(line) for line in
            (live / 'attempts.jsonl').read_text().splitlines()]
    sanitized = [{k: v for k, v in r.items() if k != 'answer'} for r in rows]
    (out / 'attempts_sanitized.jsonl').write_text(
        '\n'.join(encode(r) for r in sanitized) + '\n')
    receipt_hashes = {}
    for p in sorted(live.glob('receipt-*.json')):
        receipt_hashes[p.name] = digest(load(p))
    (out / 'raw_receipt_hashes.json').write_text(json.dumps(receipt_hashes,
                                                              indent=2, sort_keys=True) + '\n')
    copied = []
    for p in sorted(live.iterdir()):
        if not p.is_file() or p.name in SKIP or p.name.startswith('receipt-'):
            continue
        if p.name.startswith('failed-') or p.name.startswith('pending'):
            continue
        if p.suffix in ('.json', '.md', '.svg'):
            (out / p.name).write_bytes(p.read_bytes())
            copied.append(p.name)
    rep = replay.replay(live, seed, config_path)
    (out / 'replay.json').write_text(json.dumps(rep, indent=2) + '\n')
    readme = (
        f'# Sanitized replay evidence: 05A-02 live stream {live.name}\n\n'
        'Raw provider responses and attempt answers remain in the private ignored '
        'live directory. This bundle contains the sealed protocol, manifest, budget, '
        'lock, decisions, predictions, experience, pairs, ledger, costs, summary, '
        'gate, independent replay output, and SHA-256 hashes of response bodies and '
        'raw receipts. It contains no credential and no raw model completion body.\n')
    (out / 'README.md').write_text(readme)
    # Leak scan: credential bytes must not appear, raw receipt files must not be
    # copied, and sanitized attempts must not carry an answer field. Extracted
    # rule texts are public sealed units and are intentionally included.
    try:
        token = service.secret().encode()
    except RuntimeError:
        token = None
    for p in out.iterdir():
        if not p.is_file() or p.name == 'checksums.json':
            continue
        data = p.read_bytes()
        if token is not None and token in data:
            raise ValueError('credential bytes in bundle: ' + p.name)
        if p.name.startswith('receipt-'):
            raise ValueError('raw receipt copied into bundle: ' + p.name)
    if any('answer' in json.loads(line) for line in
           (out / 'attempts_sanitized.jsonl').read_text().splitlines()):
        raise ValueError('answer field retained in sanitized attempts')
    files = {p.name: digest(p.read_text()) for p in sorted(out.iterdir())
             if p.is_file() and p.name != 'checksums.json'}
    (out / 'checksums.json').write_text(json.dumps(files, indent=2, sort_keys=True) + '\n')
    return dict(out=str(out), files=len(files), attempts=len(rows),
                receipts=len(receipt_hashes), copied=len(copied),
                gate=load(out / 'gate.json')['status'])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--live', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--seed', type=int, required=True)
    ap.add_argument('--config', default='experiments/phase05a02/pilot.gpt.json')
    args = ap.parse_args()
    print(json.dumps(build(args.live, args.out, args.seed, args.config), indent=2))


if __name__ == '__main__':
    main()
