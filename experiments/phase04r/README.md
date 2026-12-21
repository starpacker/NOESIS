# Phase 04R-01 CLI and offline evidence

This directory contains the Phase 04R development-pilot harness, task generators,
paired analysis, cost ledger adapter and tests. It is **not** a claim that a live
development pilot has been run. The repository currently has no authorized live
roster, approved config hash, API key or live budget; therefore the honest status
is: G0 offline software checks can pass, while G1–G5 are **BLOCKED**.

## Environment

Run commands from the repository root. Install the pinned dependencies in the
selected environment:

```bash
python3 -m pip install -r experiments/phase04r/requirements.txt
```

The task generators use NumPy and SciPy; plots use Matplotlib; the live transport
uses Requests. No network call is made at import time. Offline `validate`, `plan`,
`mock` and `blocked` modes never require `NOESIS_API_KEY`.

For the freeze check, point `NOESIS_FREEZE_ROOT` at a trusted repository root
that already contains the frozen split (`.evaluation/seed` and matching
`benchmark.mjs`, `benchmark.lock.json`, `freeze.mjs`). The seed is never read or
printed by this harness. Without that trusted root, G0's freeze component is
false and the run is not eligible for a software pass.

## Offline commands

```bash
# Task-generator and evaluator self-check: 2,400 tasks, zero disagreements
python3 -m experiments.phase04r.cli validate --seed 4101

# Inspect the planned design and blockers without creating a run
python3 -m experiments.phase04r.cli plan \
  --config experiments/phase04r/pilot.example.json --seed 4101

# Synthetic diagnostic run; all G1–G5 gates remain BLOCKED
NOESIS_FREEZE_ROOT=/path/to/trusted/root \
python3 -m experiments.phase04r.cli run --mode mock --seed 4101 --run-id mock4101

# Reproducible blocked run; zero attempts and zero live cost
NOESIS_FREEZE_ROOT=/path/to/trusted/root \
python3 -m experiments.phase04r.cli run --mode blocked --seed 4101 \
  --run-id goal01-blocked-v2

# Read-only replay check and sealed-run verification
NOESIS_FREEZE_ROOT=/path/to/trusted/root \
python3 -m experiments.phase04r.cli verify --mode mock --run-id mock4101
NOESIS_FREEZE_ROOT=/path/to/trusted/root \
python3 -m experiments.phase04r.cli verify --mode blocked --run-id goal01-blocked-v2

# Regression tests and repository freeze tests
python3 -m unittest discover -s experiments/phase04r -p 'test_*.py'
NOESIS_FREEZE_ROOT=/path/to/trusted/root node --test phase00.test.mjs \
  experiments/phase*/*.test.mjs
```

`run` accepts only new run IDs: it refuses to overwrite an existing run or a
sealed directory. Mock output is written under
`results/phase04r/goal01/mock/<run_id>/`; blocked output is written under
`results/phase04r/goal01/<run_id>/`. A live run is additionally gated by
`experiments/phase04r/cli.py` and `pilot.py`.

## Live-run prerequisites (currently absent)

A live run is refused until all of the following exist and are explicitly
authorized:

- a live config (`live: true`) with an explicit HTTPS endpoint and no embedded
  credentials or query string;
- a run-specific approval hash in `NOESIS_APPROVED_SHA256` covering the exact
  serialized config, including the three versioned development models, at least
  two model families, excluded families, token prices and hard caps;
- `NOESIS_API_KEY` in the environment (never committed or logged);
- a versioned development roster and reserved family exclusions;
- a trusted frozen split at `NOESIS_FREEZE_ROOT` if the freeze gate is to pass.

The example config (`experiments/phase04r/pilot.example.json`) uses
`https://example.invalid/...`, `live: false` and mock model aliases. It is only
for offline validation and planning. Never print or commit the API key. Raw
provider responses, if a live run is later authorized, belong only in local
`raw_runs/` and are excluded from public evidence.

## Modes and gate semantics

- `blocked`: initializes locked files and performs offline analysis with zero
  attempts. G0 may pass; G1–G5 are BLOCKED.
- `mock`: generates deterministic synthetic attempts and full paired analysis.
  It exercises replay, checksums, cost accounting and figures, but is explicitly
  **not** a live measurement. G1–G5 remain BLOCKED and
  `eligible_for_review_02` is false.
- `live`: allowed only when all blockers are cleared and a live config is
  approved. No live run is included in this branch.

`analyze` records `checks.json`, performs a read-only replay, verifies the replay
against the source artifacts, and only then seals `checksums.txt`. G4 requires
complete paired algebra, missing-data bounds, 36 cells and bootstrap output. G5
requires all attempts to reconcile with the ledger, no unknown usage, budget
compliance, and a successful independent replay. `verify` recomputes the replay
into a temporary directory and compares all non-PNG artifacts byte-for-byte.

The ledger adapter records every preflight and retry attempt as a billable
request when usage is available; missing usage is marked unknown and blocks G5
rather than being silently dropped.

## Outputs

Each run directory contains locked design inputs (`protocol.json`,
`manifest.jsonl`, `skills.json`, `budget.json`, `lock.json`), `attempts.jsonl`,
`ledger.jsonl`, `pairs.csv`, `missing.csv`, `effects.csv`, `range.csv`,
`power.csv`, `validation.json`, `summary.json`, `costs.json`, `gate.json`,
`checks.json`, `checksums.txt`, and plots where data are available. All evidence
in committed mock/blocked runs is synthetic or zero-attempt; no live provider
responses are committed.
