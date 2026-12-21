"""Historical Phase 05A/05B accounting reconciliation (Phase 05R Block A).

This module only reads historical evidence trees and the private API ledger;
it never dispatches provider calls and never writes raw receipt/provider IDs
into public output.  It produces two separate accounting views:

* canonical: clean/confirmatory live rows as published in the historical
  reports (05A-01 live, 05A-02 three clean streams, 05B b1/b2/b3/b4 clean);
* lifecycle: every disclosed real call including 05A-02 aborted/superseded
  development streams, 05B development rows and the deleted buggy B4 batch
  (the latter is disclosed but its raw data were removed by the original
  authors, so it cannot be independently re-joined).

The join is performed by provider unique ID (receipt/id).  Rows without an
ID are counted as uncertain/unknown rather than matched by heuristics.  A
public reconciliation is written under results/phase05r/historical-reconciliation
and a private full join (with provider IDs) stays outside the repository.
"""
from __future__ import annotations

import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

from experiments.phase05r import protocol

DEFAULT_HISTORY = Path('/data/yjh/NOESIS-live/results')
DEFAULT_LEDGER = Path('/data/yjh/noesis_private/api_ledger.jsonl')
PUBLIC_SUBDIR = 'historical-reconciliation'


def _read_jsonl(path: Path):
    rows = []
    if not path.is_file():
        return rows
    for line in path.read_text().splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows


def _read_json(path: Path):
    return json.loads(path.read_text())


def _norm_attempt(row, batch, category, stage_dir):
    return dict(
        batch=batch,
        category=category,
        stage_dir=stage_dir,
        receipt=row.get('receipt'),
        request=row.get('request'),
        model=row.get('model') or row.get('requested'),
        requested=row.get('requested'),
        served=row.get('model'),
        input=int(row.get('input') or 0),
        output=int(row.get('output') or 0),
        http=row.get('http'),
        finish=row.get('finish'),
        cached=row.get('cached'),
        reasoning=row.get('reasoning'),
        startMs=row.get('startMs'),
        endMs=row.get('endMs'),
        status='ok' if row.get('http') == 200 else 'failed',
    )


def collect_historical_attempts(history_root: Path):
    """Collect all disclosed real attempt rows with batch classification."""
    history_root = Path(history_root)
    rows = []
    # 05A-01 live.
    a01 = history_root / 'phase05a/live/gpt5101a/attempts.jsonl'
    for r in _read_jsonl(a01):
        rows.append(_norm_attempt(r, '05A-01', 'canonical',
                                  'phase05a/live/gpt5101a'))
    # 05A-02 live (canonical), aborted/superseded (lifecycle dev).
    base02 = history_root / 'phase05a02'
    for sub, category in (('live', 'canonical'), ('aborted', 'dev'),
                          ('superseded', 'dev')):
        folder = base02 / sub
        if not folder.is_dir():
            continue
        for d in sorted(folder.glob('gpt*')):
            p = d / 'attempts.jsonl'
            if p.is_file():
                for r in _read_jsonl(p):
                    rows.append(_norm_attempt(
                        r, '05A-02', category,
                        f'phase05a02/{sub}/{d.name}'))
    # 05B sanitized attempts contain both confirm and dev stage dirs.
    bpath = history_root / 'phase05b/evidence/attempts_sanitized.jsonl'
    for r in _read_jsonl(bpath):
        stage = r.get('stage_dir') or ''
        first = stage.split('/')[0] if stage else ''
        category = 'canonical' if first in ('b1', 'b2', 'b3', 'b4') else 'dev'
        rows.append(_norm_attempt(r, '05B', category,
                                  'phase05b/' + stage if stage else 'phase05b'))
    # Deleted buggy B4 batch: disclosure only, no raw rows/IDs recoverable.
    old_b4 = history_root / 'phase05b/evidence/discarded_old_b4.json'
    deleted = _read_json(old_b4) if old_b4.is_file() else None
    return rows, deleted


def collect_private_ledger(path: Path):
    rows = _read_jsonl(Path(path))
    by_id = {}
    missing_id = []
    dup_ids = []
    schemas = Counter()
    for r in rows:
        if 'id' in r and r.get('id'):
            if r['id'] in by_id:
                dup_ids.append(r['id'])
            else:
                by_id[r['id']] = r
        else:
            missing_id.append(r)
        if 'usage' in r:
            schemas['usage'] += 1
        elif 'usaged' in r:
            schemas['usaged'] += 1
        else:
            schemas['missing'] += 1
    known_rows = []
    unknown_rows = []
    for r in rows:
        usage = r.get('usage') if 'usage' in r else r.get('usaged')
        if usage is None:
            unknown_rows.append(r)
            continue
        known_rows.append(dict(
            id=r.get('id'),
            purpose=r.get('purpose'),
            model=r.get('model') or r.get('requested'),
            served=r.get('served'),
            input=int(usage.get('prompt_tokens') or 0),
            output=int(usage.get('completion_tokens') or 0),
            schema='usage' if 'usage' in r else 'usaged',
        ))
    return dict(
        total_rows=len(rows),
        unique_ids=len(by_id),
        missing_id_rows=len(missing_id),
        duplicate_id_rows=len(dup_ids),
        schemas=dict(schemas),
        known_rows=known_rows,
        unknown_rows=unknown_rows,
        by_id=by_id,
    )


def _stats(rows):
    return dict(
        requests=len(rows),
        unique_receipts=len({r['receipt'] for r in rows if r.get('receipt')}),
        missing_receipt_rows=sum(1 for r in rows if not r.get('receipt')),
        input=sum(r.get('input', 0) for r in rows),
        output=sum(r.get('output', 0) for r in rows),
        tokens=sum(r.get('input', 0) + r.get('output', 0) for r in rows),
        failed=sum(1 for r in rows if r.get('status') != 'ok'),
    )


def _stage_summary(rows):
    grouped = defaultdict(list)
    for r in rows:
        grouped[r['batch'] + '/' + r['category']].append(r)
    return {k: _stats(v) for k, v in sorted(grouped.items())}


def _hash_file(path: Path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def protocol_hash_inventory(history_root: Path):
    history_root = Path(history_root)
    protocol_files = sorted(history_root.rglob('protocol.json'))
    digest_counts = Counter(_hash_file(p) for p in protocol_files)
    sealed = []
    docs = _read_json(history_root / 'phase05b/evidence/protocol_hashes.json') \
        if (history_root / 'phase05b/evidence/protocol_hashes.json').is_file() \
        else {}
    for p in protocol_files:
        try:
            doc = _read_json(p)
        except Exception:
            continue
        sealed.append(dict(
            rel=str(p.relative_to(history_root)),
            sha256=_hash_file(p),
            stage=doc.get('stage') or doc.get('study') or None,
            run_id=doc.get('run_id') or doc.get('seed'),
            sealed_hashes=doc.get('hashes') or doc.get('code_hashes') or None,
        ))
    return dict(
        protocol_file_count=len(protocol_files),
        unique_protocol_file_digests=len(digest_counts),
        sealed_protocols=sealed,
        phase05b_sealed_code=docs,
    )


def reconcile(history_root: Path = DEFAULT_HISTORY,
              ledger_path: Path = DEFAULT_LEDGER):
    history_root = Path(history_root)
    attempts, deleted_b4 = collect_historical_attempts(history_root)
    ledger = collect_private_ledger(ledger_path)
    # Deduplicate attempts by provider receipt ID.  Missing-ID rows are kept
    # as uncertain and never matched heuristically.
    by_receipt = {}
    dup_receipts = []
    missing_receipt = []
    for r in attempts:
        rc = r.get('receipt')
        if not rc:
            missing_receipt.append(r)
            continue
        if rc in by_receipt:
            dup_receipts.append(rc)
        else:
            by_receipt[rc] = r
    canonical_rows = [r for r in attempts if r['category'] == 'canonical']
    dev_rows = [r for r in attempts if r['category'] != 'canonical']
    canonical_join = dict(
        requests=len(canonical_rows),
        unique_receipts=len({r['receipt'] for r in canonical_rows if r['receipt']}),
        missing_receipt_rows=sum(1 for r in canonical_rows if not r['receipt']),
        input=sum(r['input'] for r in canonical_rows),
        output=sum(r['output'] for r in canonical_rows),
        tokens=sum(r['input'] + r['output'] for r in canonical_rows),
        failed=sum(1 for r in canonical_rows if r['status'] != 'ok'),
    )
    dev_join = _stats(dev_rows)
    # Disclosed deleted B4 lifecycle row (no raw rows, no provider IDs).
    lifecycle = dict(
        requests=canonical_join['requests'] + dev_join['requests'] +
                 (int(deleted_b4.get('requests', 0)) if deleted_b4 else 0),
        tokens=canonical_join['tokens'] + dev_join['tokens'] +
               (int(deleted_b4.get('tokens', 0)) if deleted_b4 else 0),
    )
    # Private ledger join: IDs are compared against attempts receipts.
    ledger_ids = set(ledger['by_id'])
    attempt_ids = set(by_receipt)
    overlap = ledger_ids & attempt_ids
    ledger_known_tokens = sum(r['input'] + r['output']
                              for r in ledger['known_rows'])
    # A-byte duplicate check: rows with the same receipt are the same provider
    # call and must share the same input/output/model.
    conflicts = []
    by_rc_all = defaultdict(list)
    for r in attempts:
        if r.get('receipt'):
            by_rc_all[r['receipt']].append(r)
    for rc, grp in by_rc_all.items():
        if len(grp) > 1:
            sigs = {(r['model'], r['input'], r['output']) for r in grp}
            if len(sigs) > 1:
                conflicts.append(rc)
    out = dict(
        schema='noesis.phase05r.historical_reconciliation.v1',
        history_root=str(history_root),
        ledger_path=str(ledger_path),
        attempts_total_disclosed_rows=len(attempts),
        unique_attempt_receipts=len(by_receipt),
        duplicate_receipt_rows=len(dup_receipts),
        missing_receipt_rows=len(missing_receipt),
        conflicting_receipt_usage_rows=len(conflicts),
        canonical=dict(canonical_join,
                       definition=('05A-01 live 76 + 05A-02 clean streams '
                                   '810 + 05B confirm b1/b2/b3/b4 3,222')),
        development=dict(dev_join,
                         definition=('05A-02 aborted/superseded 1,084 + 05B '
                                     'development 2,770')),
        deleted_historical_b4=deleted_b4,
        lifecycle=dict(
            **lifecycle,
            definition=('canonical + development + disclosed deleted B4; '
                        'original deleted B4 raw records are not recoverable '
                        'and are marked as disclosure-only, not independently '
                        're-verified')),
        private_ledger=dict(
            total_rows=ledger['total_rows'],
            unique_ids=ledger['unique_ids'],
            missing_id_rows=ledger['missing_id_rows'],
            duplicate_id_rows=ledger['duplicate_id_rows'],
            schemas=ledger['schemas'],
            known_rows=len(ledger['known_rows']),
            known_tokens=ledger_known_tokens,
            unknown_rows=len(ledger['unknown_rows']),
            overlap_ids_with_attempts=len(overlap),
            ledger_only_ids=len(ledger_ids - attempt_ids),
            attempts_only_ids=len(attempt_ids - ledger_ids),
            note=('private ledger is separate from per-experiment attempts; '
                  'it is never committed and cannot be called a verified '
                  'total account; 0 overlap with historical attempt receipts '
                  'means these are independent call sets, not a join'),
        ),
        stages_breakdown=_stage_summary(attempts),
        provider_export=dict(
            available=False,
            note=('no provider-side independent export/invoice was found in '
                  'the local workspace; I remains PENDING_EXTERNAL_'
                  'RECONCILIATION; local checksums/replay are not provider '
                  'verification'),
        ),
        hash_inventory=protocol_hash_inventory(history_root),
    )
    # Private join details (never public): receipt-id level mapping.
    private_join = dict(
        schema='noesis.phase05r.historical_reconciliation.private.v1',
        ledger_ids=sorted(ledger_ids),
        attempt_receipts=sorted(attempt_ids),
        overlap_ids=sorted(overlap),
        ledger_by_id={k: dict(id=k, purpose=v.get('purpose'),
                              model=v.get('model'),
                              input=(v.get('usage') or v.get('usaged') or {}).get('prompt_tokens'),
                              output=(v.get('usage') or v.get('usaged') or {}).get('completion_tokens'))
                      for k, v in ledger['by_id'].items()},
        missing_receipt_rows=len(missing_receipt),
        conflicting_receipts=conflicts,
    )
    return out, private_join


def run_reconciliation(history_root: Path = DEFAULT_HISTORY,
                       ledger_path: Path = DEFAULT_LEDGER,
                       run_id: str = 'recon-01'):
    public, private = reconcile(history_root, ledger_path)
    folder = protocol.public_run_dir(run_id)
    folder.mkdir(parents=True, exist_ok=True)
    protocol.write_json(folder / 'reconciliation.json', public)
    # Public ledger table (canonical + lifecycle columns).
    summary = {
        'schema': 'noesis.phase05r.ledger_canonical_lifecycle.v1',
        'run_id': run_id,
        'columns': ['view', 'requests', 'input', 'output', 'tokens',
                    'failed', 'note'],
        'rows': [
            dict(view='canonical', **{k: public['canonical'][k] for k in
                                     ('requests', 'input', 'output', 'tokens',
                                      'failed')},
                 note=public['canonical']['definition']),
            dict(view='development', **{k: public['development'][k] for k in
                                        ('requests', 'input', 'output', 'tokens',
                                         'failed')},
                 note=public['development']['definition']),
            dict(view='deleted_historical_b4_disclosure',
                 requests=public['deleted_historical_b4']['requests'],
                 input=None, output=None,
                 tokens=public['deleted_historical_b4']['tokens'],
                 failed=None,
                 note=('disclosed excluded batch; original records deleted; '
                       'not independently re-verifiable')),
            dict(view='lifecycle_total', **{k: public['lifecycle'][k] for k in
                                           ('requests', 'tokens')},
                 input=None, output=None, failed=None,
                 note=public['lifecycle']['definition']),
            dict(view='private_ledger_known_only',
                 requests=public['private_ledger']['known_rows'],
                 input=None, output=None,
                 tokens=public['private_ledger']['known_tokens'],
                 failed=None,
                 note=('private non-committed ledger; disjoint from attempt '
                       'receipts; not a verified total account')),
        ],
    }
    protocol.write_json(folder / 'ledger_canonical_lifecycle.json', summary)
    differences = {
        'schema': 'noesis.phase05r.protocol_hash_differences.v1',
        'run_id': run_id,
        'protocol_file_count':
            public['hash_inventory']['protocol_file_count'],
        'unique_protocol_file_digests':
            public['hash_inventory']['unique_protocol_file_digests'],
        'phase05b_sealed_code_caveat':
            (public['hash_inventory']['phase05b_sealed_code'] or {}).get(
                'caveat'),
        'phase05b_current_code':
            (public['hash_inventory']['phase05b_sealed_code'] or {}).get(
                'current_code'),
        'phase05b_sealed_stages':
            (public['hash_inventory']['phase05b_sealed_code'] or {}).get(
                'sealed_by_stage'),
        'classification': {
            'pre_dispatch_sealed': ('folders sealed before dispatch; sealed '
                                    'protocol files are the canonical record of '
                                    'what was called; not reopened'),
            'post_collection_analysis_fixes': [
                'B1: read-only recovery from sealed attempts/receipts',
                'B2: post-call analysis repair (analysis.json)',
                'B3: post-crash read-only shard00 recomputation',
                'B4: scoring/reference/sign fixes; buggy run deleted and '
                're-run; 32-call reference-correction run appended',
            ],
            'deleted_or_untraceable': [
                'old buggy B4 batch (405 calls / 38,405 tokens): raw data '
                'deleted by original authors; disclosure only',
            ],
        },
    }
    protocol.write_json(folder / 'protocol_hash_differences.json', differences)
    private_dir = protocol.private_run_dir('reconciliation', run_id)
    protocol.write_json(private_dir / 'join_private.json', private)
    protocol.write_json(private_dir / 'reconciliation_private.json', public)
    touched = [folder / 'reconciliation.json',
               folder / 'ledger_canonical_lifecycle.json',
               folder / 'protocol_hash_differences.json']
    prev = protocol.read_json(folder / 'checksums.json') \
        if (folder / 'checksums.json').exists() else {}
    for p in touched:
        prev[str(p.relative_to(folder))] = protocol.sha256_file(p)
    protocol.write_json(folder / 'checksums.json', prev)
    # Never emit review.json: provider-side verification is absent.
    return public


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(prog='python3 -m experiments.phase05r.reconciliation')
    ap.add_argument('--history-root', default=str(DEFAULT_HISTORY))
    ap.add_argument('--ledger', default=str(DEFAULT_LEDGER))
    ap.add_argument('--run-id', default='recon-01')
    args = ap.parse_args(argv)
    out = run_reconciliation(Path(args.history_root), Path(args.ledger),
                             args.run_id)
    print(json.dumps({
        'canonical': out['canonical'],
        'development': out['development'],
        'lifecycle': out['lifecycle'],
        'private_ledger': out['private_ledger'],
        'attempts_total_disclosed_rows': out['attempts_total_disclosed_rows'],
        'unique_attempt_receipts': out['unique_attempt_receipts'],
        'provider_export': out['provider_export'],
    }, sort_keys=True))
    return 0


if __name__ == '__main__':
    main()
