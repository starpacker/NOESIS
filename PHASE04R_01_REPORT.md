# Phase 04R-01 Report: Offline Validation, Mock Diagnostics and Blocked Live Status

**Date:** 2026-12-21  
**Branch:** `feat/phase04r-01`  
**Base commit:** `16c420aea913200d5c265cae73d4e45aa97e529c`  
**Code commit:** `949ee24f68d2ab94d91d5a0c77e8bc892d0a9145`  
**Scope:** Reproducible offline validation and synthetic mock diagnostics only. No live development pilot was authorized or executed.

## 1. Conclusion

The 04R-01 software and offline analysis pipeline passes its **G0 software gate**, but the real development pilot is **not completed**. No authorized live roster, approved live config hash, API key, live budget or trusted endpoint is available in this repository. Therefore:

- **G0 (software): PASS** — 2,400 generated tasks checked with 0 evaluator disagreements; Python regressions, Node tests and the frozen-split check all passed.
- **G1–G5 (live design/measurement): BLOCKED** — no live attempts, no live cost, no live paired estimate, and `eligible_for_review_02` is false.
- The fresh mock diagnostic (`mock4101`) exercises the full 360-block/1,512-arm design, paired analysis, missing-data bounds, ledger and replay, but is **not** evidence of live model performance. Its G1–G5 gates remain BLOCKED by the harness.
- The fresh blocked run (`goal01-blocked-v2`) records the honest zero-attempt state and the exact missing prerequisites.
- Phase 04R-02 should not begin on the basis of this report. A real development pilot requires explicit authorization and live configuration first.

The previous version of this report overstated the evidence as passing G0–G5. That claim was withdrawn; G0–G5 are not all passing, and mock diagnostics never equal a live measurement.

## 2. Commands Run and Reproducibility

Run from the repository root in `/data/yjh/NOESIS-04r`:

```bash
# Dependency environment used: Python with numpy 2.2.6, scipy 1.15.2, matplotlib 3.10.8, requests 2.32.5
python3 -m unittest discover -s experiments/phase04r -p 'test_*.py' -v
NOESIS_FREEZE_ROOT=/data/yjh/NOESIS node --test phase00.test.mjs experiments/phase*/*.test.mjs

NOESIS_FREEZE_ROOT=/data/yjh/NOESIS \
  python3 -m experiments.phase04r.cli validate --seed 4101
NOESIS_FREEZE_ROOT=/data/yjh/NOESIS \
  python3 -m experiments.phase04r.cli plan \
  --config experiments/phase04r/pilot.example.json --seed 4101

NOESIS_FREEZE_ROOT=/data/yjh/NOESIS \
  python3 -m experiments.phase04r.cli run --mode mock --seed 4101 --run-id mock4101
NOESIS_FREEZE_ROOT=/data/yjh/NOESIS \
  python3 -m experiments.phase04r.cli verify --mode mock --run-id mock4101

NOESIS_FREEZE_ROOT=/data/yjh/NOESIS \
  python3 -m experiments.phase04r.cli run --mode blocked --seed 4101 \
  --run-id goal01-blocked-v2
NOESIS_FREEZE_ROOT=/data/yjh/NOESIS \
  python3 -m experiments.phase04r.cli verify --mode blocked \
  --run-id goal01-blocked-v2
```

Observed results:

- `validate --seed 4101`: `checked=2400`, `disagreements=0`, `excluded=0`.
- `plan`: 360 scheduled blocks (range 360, remaining 1,152), 1,512 maximum attempts including up to 9 preflights, 3 model slots, 6 generators, 12 skills, 4 difficulty levels, 120 unique tasks, `authorized_blocks=0`, missing prerequisites listed below.
- Python unit tests: **19 tests passed** (16 original plus 3 new gate/replay/freeze tests).
- Node tests: **37 tests passed**.
- `mock4101`: generated, sealed, and verified twice; independent replay matched all non-PNG files byte-for-byte.
- `goal01-blocked-v2`: generated, sealed, and verified twice; zero attempts and zero live cost.

`NOESIS_FREEZE_ROOT=/data/yjh/NOESIS` points the freeze check at a trusted repository root containing the frozen split. The harness verifies matching `benchmark.mjs`, `benchmark.lock.json` and `freeze.mjs` and runs `node freeze.mjs` there; it never reads or prints `.evaluation/seed`.

## 3. Gate Status (Final)

| Gate | Status | Observed (denominator) | Meaning |
|---|---|---|---|
| G0 software | **PASS** | checked 2,400; disagreements 0; freeze/node/python all true (2,400) | Offline generator/evaluator, regressions and freeze check pass. |
| G1 design | **BLOCKED** | 3 model slots, 6 generators, 12 skills, 4 levels, 120 instances, lock true (120) | No authorized live development roster or budget; mock diagnostics only. |
| G2 measurement acquisition | **BLOCKED** | 360 scheduled in mock; complete 360; 36 cells with 20 valid pairs each; Bp complete 72; format 0 per arm (360) | Mock synthetic attempts only; no live model outputs. |
| G3 range qualification | **BLOCKED** | mock max model gap 0.158333; all three mock models qualified on all six generators (6) | Mock diagnostic only; not a live range calibration. |
| G4 paired analysis | **BLOCKED** | pairs 720, valid pairs 720, algebra `ok`, missing bounds true, bootstrap 5,000 (720) | Analysis plumbing verified on mock data; no live estimate. |
| G5 cost/replay | **BLOCKED** | 1,512 attempts = 1,512 known ledger events; unknown 0; within caps true; replay true (1,512) | Synthetic cost/replay only; no live provider reconciliation. |

Gate semantics: `software_status: PASS`, `live_status: BLOCKED`, `measurement_status: BLOCKED`, `cost_status: BLOCKED`, `next_action: BLOCKED`, `replay_ok: true`, `eligible_for_review_02: false`.

The blocked run reports G0 PASS and G1–G5 BLOCKED with `No authorized development roster or budget`; its `costs.json` has 0 requests, 0 live requests, 0 live tokens, `totals: null`, `unknown: []`, `withinAll: false`.

## 4. Mock Diagnostic Details (Synthetic, Not Live)

Run: `results/phase04r/goal01/mock/mock4101/`

- Design: 360 blocks across 6 generators × 4 difficulties × 6 instances × 3 models; 1,512 planned arm attempts; 120 unique tasks; 12 skills; public/private balanced.
- Mock outcomes: 360/360 complete blocks in the synthetic data; valid pairs 720; 36 model×skill cells with 20 valid pairs each; arm completeness: B 360, Bp 72, L 360, S1 360, S2 360; unknown/refused/format counts are synthetic (B unknown 146, Bp unknown 31, L unknown 140, S1 unknown 172, S2 unknown 143; format 0).
- Range diagnostic: `range_ok: true`, `max_gap: 0.15833333333333335`; mock-a/b/c each qualified on `A1, A2, A3, P1, P2, P3`.
- Overall synthetic paired summary: `status: ok`, `B_n: 360`, `B_unknown: 146`, `h = -0.03194444444444444`, bounds `[-0.03194444444444444, -0.03194444444444444]`, `R = 0.20277777777777778`, `D = 0.23472222222222222`, `p = 0.5944444444444444`, `r = 0.5`, `d = 0.39485981308411217`. These are mock draws from an arm-blind generator and must not be interpreted as model effects.
- Cost accounting: 1,512 synthetic requests; input 770,682; output 13,563; tokens 784,245; cached 0; failed 0; rollouts 1,512; CPU 1,512 ms; wall 7,840 ms; `knownMicroUSD = 1,622,742` under the example tariff; `liveRequests = 0`; `liveTokens = 0`; `liveMicroUSD = 0`; unknown empty; within caps true; `withinAll: true`.
- Figures produced: `range.png`, `heatmap.png`, `power.png`, `effects.png` (mock only).
- Evidence files: 22 files, 21 checksum entries; `verify` exit 0.
- Protocol commit recorded in `protocol.json`: `949ee24f68d2ab94d91d5a0c77e8bc892d0a9145`.

The mock generator is intentionally arm-blind and independent; it validates software behavior, not scientific claims.

## 5. Blocked Run Details

Run: `results/phase04r/goal01/goal01-blocked-v2/`

- 0 attempts; `attempts.jsonl` empty; `ledger.jsonl` empty.
- G0 PASS; G1–G5 BLOCKED (`No authorized development roster or budget`).
- `eligible_for_review_02: false`; `replay_ok: true`; G5 observed `within: false` because no live accounting exists.
- `costs.json`: requests 0, knownMicroUSD 0, liveRequests 0, liveTokens 0, liveMicroUSD 0, unknown [], totals null, within null, `withinAll: false`.
- Evidence files: 19 files, 18 checksum entries; `verify` exit 0.

Missing prerequisites (exact list from `plan`/`estimate`):

1. explicit live HTTPS endpoint;
2. run-specific approval of models, exclusions, prices and caps (`NOESIS_APPROVED_SHA256`);
3. `NOESIS_API_KEY`;
4. versioned development roster and reserved family exclusions.

## 6. Gate Audit and Code Changes

The offline audit found and fixed weaknesses in the original gate logic:

- **G4** previously checked only scheduled blocks and absence of unknown usage; it now requires 360 scheduled blocks, 720 paired rows, 36 model×skill cells, overall paired algebra `status: ok`, non-null `h/lower/upper/R/D/p/r/d`, and bootstrap replicates equal to 5,000.
- **G5** previously checked only `withinAll`; it now also requires a successful independent replay (`replay_ok`), attempt/ledger reconciliation (`attempts == cost.requests`), 360 scheduled blocks, and attempts at least the planned attempt count.
- **Freeze check** now respects `NOESIS_FREEZE_ROOT`, requires a trusted root with a seed file (without reading it), verifies matching benchmark/freeze files, and runs `node freeze.mjs` in that trusted root.
- **Replay verification** now recomputes the replay and compares all non-PNG artifacts byte-for-byte; `mark_replay_ok` recomputes the gate only after a successful replay, and `verify` reproduces with the stored `replay_ok` value.
- **Offline modes** (`mock`, `blocked`) force G1–G5 to `BLOCKED` and never set `eligible_for_review_02` true.
- **Ledger** charges every preflight and retry attempt when usage is present; missing usage is recorded as unknown and blocks G5.
- Added `experiments/phase04r/test_cli.py` covering live/offline gate semantics, G4/G5 failure modes, replay_ok requirement and freeze-check rejection without a trusted seed.
- Added `experiments/phase04r/README.md` with exact offline/live commands, prerequisites, modes, outputs and secret-handling rules.

## 7. Real vs Simulated Boundary

- **Real/observed:** task generation and independent reference evaluation (2,400 tasks, 0 disagreements); Python and Node regression tests; frozen-split verification against the trusted root; deterministic replay and checksum verification; zero-attempt blocked accounting.
- **Simulated:** all attempts, outcomes, paired estimates, range diagnostics and cost totals in `mock4101`. They are synthetic, arm-blind draws using the example tariff and are not provider outputs.
- **Not observed:** any live model call, live token usage, live provider reconciliation, live range calibration, real model×skill effects, or real development roster behavior.
- No live API key, raw response, private ledger or `.evaluation/seed` content is committed.

## 8. Next Steps

1. Obtain explicit authorization for the live development pilot: live HTTPS endpoint, versioned three-model roster across at least two families, exclusions, token prices and hard caps.
2. Record the exact serialized config SHA-256 in `NOESIS_APPROVED_SHA256` and provide `NOESIS_API_KEY` only via environment; never write it to repository files or logs.
3. Run live preflight and collect stages with a new run ID, then analyze, verify, and reconcile every request/token against the provider ledger and caps.
4. Only if all G0–G5 pass in a real live run should Phase 04R-02 be considered. Until then, the honest status remains: G0 offline PASS, G1–G5 BLOCKED.

## 9. Evidence Index

- `experiments/phase04r/cli.py` — CLI, gates, replay, verification, freeze check.
- `experiments/phase04r/pilot.py`, `tasks.py`, `stats.py`, `ledger.mjs` — design, tasks, analysis, ledger adapter.
- `experiments/phase04r/README.md` — usage and security notes.
- `experiments/phase04r/test_cli.py`, `test_pilot.py`, `test_stats.py`, `test_tasks.py` — 19 tests.
- `results/phase04r/goal01/mock/mock4101/` — sealed synthetic diagnostic (22 files).
- `results/phase04r/goal01/goal01-blocked-v2/` — sealed zero-attempt blocked evidence (19 files).
- `PHASE04R_01_REPORT.md` — this report.
