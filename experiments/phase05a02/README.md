# Phase 05A-02 — multi-stream sustained knowledge evolution

Three pre-locked independent development streams (seeds 5301/5302/5303) on
`GPT-5.4` over the House-v2 six-segment thermal-resistance world. Each stream
runs 120 experience tasks, 4 extraction calls, 96 probe calls and 48 held-out
calls (270 real requests), seals six prediction checkpoints before any held-out
feedback, and is verified by two independent replays.

## Commands

```bash
# Offline validation (400 thermal cases + Node/Python regressions + freeze)
NOESIS_FREEZE_ROOT=/data/yjh/NOESIS python3 -m experiments.phase05a02.cli offline --seed 5301

# Run one stream (live; requires local key file, token-only accounting config)
python3 -m experiments.phase05a02.cli run --seed 5301 --run-id gpt5301 \
  --config experiments/phase05a02/pilot.gpt.json

# Verify a sealed stream (readonly pilot replay + independent receipt replay)
python3 -m experiments.phase05a02.cli verify --seed 5301 --run-id gpt5301 \
  --config experiments/phase05a02/pilot.gpt.json

# Independent receipt-only replay
python3 -m experiments.phase05a02.replay \
  --folder results/phase05a02/live/gpt5301 --seed 5301 \
  --config experiments/phase05a02/pilot.gpt.json

# Aggregate A1-A5 gates over the locked streams
NOESIS_FREEZE_ROOT=/data/yjh/NOESIS python3 -m experiments.phase05a02.cli status

# Build a sanitized public evidence bundle from a private live folder
python3 -m experiments.phase05a02.bundle \
  --live results/phase05a02/live/gpt5301 \
  --out results/phase05a02/evidence/gpt5301 --seed 5301

# Fault fixtures and task tests
python3 -m unittest discover -s experiments/phase05a02 -p 'test_*.py'
```

## Files

- `tasks.py` — House-v2 task generator, pools, dual-solver validation, isolated
  held-out scoring (`python -I`, empty environment).
- `pilot.py` — sealed protocol, extraction, measurement, prediction checkpoints,
  held-out pairs, ledger and audit.
- `replay.py` — independent read-only verifier; reads only raw receipts,
  attempts, protocol and task pools.
- `cli.py` — validate/plan/run/verify/offline/status commands.
- `bundle.py` — sanitized public bundle builder with credential/raw-receipt
  leak scan.
- `test_tasks.py`, `test_faults.py` — 3 task tests and 6 isolated fault fixtures
  (expired/injected rules, wrong interface/env, answer copy/duplicate,
  cross-set isolation, corrupt snapshot/pending, protocol drift).
- `pilot.gpt.json`, `pilot.v3.json`, `locked_seeds.json` — token-only budget
  config and pre-locked seed/run mapping.

Private live directories `results/phase05a02/live/`, `aborted/`, `superseded/`
are git-ignored. Public bundles live under `results/phase05a02/evidence/`.
See `PHASE05A_02_REPORT.md` for gates, costs, failures and limitations.
