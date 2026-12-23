# Phase 06 Round-2 Retry Plan (versioned protocol)

**Status:** preregistered before any round-2 confirmation inference.
**Baseline:** `feat/phase05r-01`, commit `cb873119b9e9212f1cb60be9ba86a4cf5a6f62ac`.
**Worktree:** `/data/yjh/NOESIS-06`, branch `feat/phase06`.
**Round-1 artifacts (preserved, untouched):** `experiments/phase06/`,
`results/phase06/conf-01`, `results/phase06/dev-02`, `results/phase06/demo-01`,
`PHASE06_PLAN.md`, `PHASE06_REPORT.md`.

## 1. Why a retry

Round-1 sealed confirmation `conf-01` produced honest statuses:
G0 PASS, G4 PASS, G1 FAIL, G2 FAIL, G3 FAIL, G5 FAIL, G6 FAIL (see
`PHASE06_REPORT.md`).  The retry does not overwrite or repair those results.
It uses a fresh versioned package `experiments/phase06_v2/`, fresh protocol,
fresh seeds and fresh public result dirs.  The round-1 gates and thresholds
were not weakened after observing confirmation data; round-2 is a separate
preregistered protocol with corrected controls and design.

## 2. Round-1 design defects identified (diagnostic, development-only)

1. **Length/token confound.** Near/far/neutral controls were character-matched
   but not token-matched (e.g. routing near 15.7 tokens, far 16.0, neutral
   12.4).  Round-2 `worlds.py` enforces exact whitespace-token count AND exact
   character length on every near/far/neutral triple, checked by
   `validate_world`.
2. **Very low / ceiling difficulty in several families.** Round-1 graph was
   100% for both models; Claude was near ceiling on routing/arithmetic.  A
   ceiling family cannot identify interference or transfer.  Round-2 adds two
   independently sourced public BIG-bench `novel_systems` conversion families
   and uses larger controlled cores for synthetic families.
3. **Prompt-budget mismatch.** Round-1 full-library prompts were close to or
   above the live adapter limit for some configurations.  Round-2 locks a
   16,000-byte per-call cap and sizes every world/config to fit it (verified
   before lock).
4. **Stale protocol text / duplicated power field / hard-coded withheld family
   in `finalize.py`.**  Round-2 derives the withheld family from the lock and
   removes duplicate text.

## 3. Exploratory development pilots (disclosed, private, not confirmation)

The following exploratory pilots were run under `/data/yjh/noesis_private/phase06/`
while selecting the round-2 design.  They are development-only, were not
preregistered, and are NOT used as confirmation evidence.  Their raw receipts
remain private and are preserved.

- `pilot-v2-01`..`pilot-v2-12`: early generator probes, prompt-size probes,
  public dataset candidates (`operators`, SQuAD, BIG-bench tasks).
- `pilot-v2-13`..`pilot-v2-17`: load/difficulty and full-condition integration
  probes on synthetic/public worlds.
- `pilot-v2-18`: 8-item raw BIG-bench `logical_deduction_seven_objects` probe
  (not adopted as a family: no clean near/far/neutral knowledge structure).
- `pilot-v2-19`: high-load core probe showing Claude-5-opus at ceiling on
  synthetic routing/arithmetic cores up to a64/r32, and GPT-5.4 interior.

Disclosed lessons:
- Claude-5-opus is at or near ceiling on synthetic routing/arithmetic cores in
  the feasible prompt budget; GPT-5.4 is interior at larger loads.  This
  ceiling limitation is reported honestly and is expected to limit G1/G3/G5
  power for Claude; gates are not relaxed to hide it.
- Public BIG-bench `novel_systems` conversion and chain conversion are natural
  knowledge-activation families with exact integer answers; both models are at
  ceiling on their cores at feasible loads, so withheld-family transfer (G5)
  may be ceiling-limited and/or inconclusive.  Report honestly.
- SQuAD sentence/span tasks were evaluated and rejected: exact token+character
  matched near/far/neutral libraries cannot be constructed at the required
  scale (span-boundary artifacts dominate exact match), so the constructed
  task would be an artifact rather than a clean activation family.

## 4. Round-2 worlds and family roles

Five task families exist in `experiments/phase06_v2/worlds.py`:

| Family | Source | Role | Core size | Control pairs |
|---|---|---|---|---|
| routing | synthetic control | fit | 12 records | 32 exact token+char triples |
| arithmetic | synthetic control | fit | 32 rules | 32 exact token+char triples |
| conversion | public BIG-bench `novel_systems` (checked-in fixture, SHA-256 recorded) | fit | 1 rule | 32 exact token+char triples |
| chain_conversion | public BIG-bench `novel_systems` fixture, 5 ordered steps | **withheld** | 5 rules | 32 exact token+char triples |
| graph | synthetic weighted directed shortest path | diagnostic (not used in v2 fit) | 8 edges | 32 exact token+char triples |

- `conversion` fixture provenance: `public_conversion_fixture.json`
  (1,959 instances, 8 units), source URL
  `https://raw.githubusercontent.com/google/BIG-bench/main/bigbench/benchmark_tasks/novel_systems/task.json`,
  source SHA-256 recorded in the fixture and copied to world provenance.
- The withheld family `chain_conversion` is never used to fit theory
  parameters, select predictors, tune the policy, or fit comparison baselines.
  It is used only for transfer evaluation (G5) and disclosed diagnostics.
- `graph` is generated and unit-tested but excluded from round-2 development
  and confirmation pools to keep confirmation size/power focused; its role is
  diagnostic only.

## 5. Fresh seed / split discipline

All round-2 development and confirmation seeds/instance indices are disjoint
from each other and from every round-1, pilot, and demo seed.  Exact seed
manifest is written into the lock (`worlds[].world_id`, public digests).
Development worlds use routing 12001-12003, arithmetic 12201-12203, conversion
fixture indices 700/750/800, chain conversion 12501-12503.  Confirmation worlds
use routing 13001-13012, arithmetic 13201-13212, conversion fixture indices
1100-1111, chain conversion 13501-13512 (48 fresh worlds: 12 per family).
The exact number of confirmation worlds is confirmed by the preregistered power
analysis in the lock; 48 is the plan (>=12 worlds, 4 families, 2 models).

## 6. Locked prompt budget and conditions

- Locked max prompt bytes: **16,000** per call (checked in development and
  confirmation job construction; violations raise, never truncate).
- Intervention grid: core; near/far/neutral at k in {4,8,16,24,32} (k=48 only
  where the pool supports 48 exact triples); competing at {4,8}; incorrect_1.
- Activation curves: `design.CURVE_SIZES = [0,2,4,8,12,16,24,32,48]` using the
  deterministic public ranking; activation orders `core_first` and `reverse`
  (except empty/trivial).
- All near/far/neutral triples are exact token-count and character-length
  matched; evaluator labels (`answer`, `core_ids`, `sufficient_sets`) are
  stripped by `worlds.public_world` and never reach features/policies.

## 7. Preregistered estimands and thresholds (fixed before confirmation)

Thresholds are the round-1 preregistered values, retained unchanged:
G1 meaningful effect 0.05; G2 relative Brier improvement 0.10; G3 meaningful
effect 0.02; G4 exact-success advantage 0.03; G5 noninferiority margin 0.02;
G6 regret upper bound 0.02.  Multiplicity: Holm within each primary family;
bootstrap 10,000 world-level resamples.

- **G1 causal identification:** primary contrast `far_16 - neutral_16`
  (harmful direction negative). Pass requires mean <= -0.05, 95% CI upper
  bound < 0, Holm p <= 0.05 in >= 2 independent families; all matched counts
  reported with Holm.  Primary G1-G4 and G6 estimation uses the three fit
  families only; the withheld family is reserved for G5 and disclosed
  diagnostics.
- **G2 predictive theory:** theory vs strongest eligible frozen comparator
  selected on development Brier before lock; relative Brier improvement
  mean >= 0.10, adjusted lower bound > 0, Holm p <= 0.05; zero-denominator
  worlds excluded and reported.
- **G3 mechanism discrimination:** `near_16 - far_16` positive (applicability
  confusion) vs pure length/count rival; requires adjusted interval excluding
  zero and >= 0.02 by family and pooled.
- **G4 autonomous utility:** frozen theory policy vs frozen strongest baseline
  (`learned_reranker`) >= 0.03, adjusted lower bound > 0, Holm p <= 0.05; all
  frozen baselines and matched-cardinality controls reported.
- **G5 transfer:** G2 and G4 separately in the lock-designated withheld family
  (`chain_conversion`) for both frozen model identities, with noninferiority
  margin 0.02.  Ceiling-limited or non-significant cells are reported as FAIL
  or INCONCLUSIVE, not relabeled.
- **G6 shape/boundary:** theory curve MAE beats saturation and length/count
  comparators (Holm, low > 0, p <= 0.05); regret upper bound <= 0.02 vs
  diagnostic best tested activation size; shapes plateau/nonmonotone/
  ambiguous reported wherever present.

## 8. Honest-scope statement

If the data reject any hypothesis, the gate is FAIL/INCONCLUSIVE/BLOCKED and
the negative result is preserved.  No thresholds, family roles, or contrasts
will be changed after confirmation.  Monetary USD values remain `null`; no
pricing/invoice claims.  Raw provider receipts remain outside the repository
(mode 600).  Phase 07 is not started.  The round-1 protocol/code/results are
never modified.
