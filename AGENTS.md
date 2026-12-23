# AGENTS.md — NOESIS repository contract (Phase 06+)

Phase 06 is governed by `GOAL_06.md` in this branch. The verified baseline is
`feat/phase05r-01` commit `cb873119b9e9212f1cb60be9ba86a4cf5a6f62ac`; all
Phase 05R artifacts and historical reports are preserved and remain part of the
record. Phase 05B/05R worlds and labels are development evidence only and must
not be reused as Phase 06 confirmation.

## Scientific integrity rules

- Keep Evaluator (answers, hidden state, sufficient sets), Development/calibration
  (permitted prior tasks and intervention outcomes), and Deployment (public task,
  public knowledge, frozen model identity, permitted observable features) strictly
  separate. Deployment functions receive no answers, labels, oracle routing, or
  target-task outcomes.
- Never weaken a gate, threshold, or claim after observing confirmation outcomes.
  Gates may be PASS, FAIL, INCONCLUSIVE, BLOCKED, or NOT_RUN; only an explicit
  preregistered criterion supports PASS. Report negative results and failed
  hypotheses, and preserve every failed run under a unique run ID.
- Preserve raw inference provenance privately (raw receipts are mode 600 outside
  the repository). Public artifacts contain only sanitized rows, hashes, and
  reconstructible summaries. Do not silently repair sealed results.
- Phase 06 monetary costs, tariffs, invoices, and external billing reconciliation
  are out of scope prospectively. Missing USD values remain null. Do not estimate
  prices, seek invoices, or block experiments on monetary accounting. Do not
  retrospectively mark historical cost-dependent gates PASS. Do not bypass
  provider authorization, credential protection, or owner-imposed usage limits;
  do not recharge or purchase services without authorization.
- Keep call/response provenance, token counts when returned, failure records,
  model/config identity, and operational safety limits (context/output limits,
  request/token budgets, credential permissions, retry limits).
- Do not reuse prior development worlds as Phase 06 confirmation. Never fabricate
  simulated evidence when a material blocker prevents a valid experiment; finish
  feasible work and report the blocker.
- Do not automatically start Phase 07.

## Operational conventions

- Use the existing Phase 05R protocol and live-scheduler conventions as the
  reference for credential handling, strict served-model/usage checks, private
  raw receipts, retries, and deterministic resume.
- Phase 06 code lives in `experiments/phase06/`; public results live under
  `results/phase06/`; private receipts and evaluator keys live under
  `/data/yjh/noesis_private/phase06/`.  The separate preregistered round-2
  retry lives in `experiments/phase06_v2/`, `results/phase06_v2/`, and
  `/data/yjh/noesis_private/phase06_v2/`; round-1 artifacts remain untouched.
- Run the test suite before commits. Freeze and hash the confirmation protocol
  and predictions before any confirmation inference; verify the remote commit
  SHA after pushing.

## Phase 06 execution record (2026-12-22)

- Development run: `dev-02` (12 worlds: routing/arithmetic fit, graph withheld;
  1,340 public rows). Confirmation run: `conf-01` (48 independent worlds, 16 per
  family, 2 frozen model identities; 7,624 public rows; 7,624 raw receipts
  independently reconstructed with zero verification problems).
- Frozen lock: `results/phase06/conf-01/lock.json` (hash-verified). Frozen
  thresholds, theory/feature definitions, calibration, policy, and
  preregistered comparators/baselines were not changed after confirmation.
- Honest gate statuses: G0 PASS, G4 PASS, G1 FAIL, G2 FAIL, G3 FAIL, G5 FAIL,
  G6 FAIL. Report: `PHASE06_REPORT.md`; plan/novelty review:
  `PHASE06_PLAN.md`. Unseen-task demo `demo-01` is descriptive and excluded
  from G0-G6.
- USD remains `null`; request and token counts are retained as integrity and
  fairness provenance. Phase 07 is not started automatically.

## Phase 06 Round-2 execution record (2026-12-23)

- Separate package `experiments/phase06_v2/`, public results
  `results/phase06_v2/`, private receipts `/data/yjh/noesis_private/phase06_v2/`.
  Round-1 artifacts remain untouched and preserved under their original run IDs.
- Development `dev-03` (12 fresh worlds, 1,296 observations); confirmation
  `conf-02` (48 fresh worlds, 2 frozen model identities, 7,584 public rows,
  7,584 raw receipts independently reconstructed). Lock
  `results/phase06_v2/conf-02/lock.json` (hash-verified); 16,000-byte prompt cap;
  fit families routing/arithmetic/conversion, withheld family
  chain_conversion (G5), diagnostic graph; thresholds unchanged from round 1.
- Honest gate statuses: G0 PASS, G4 PASS, G1 FAIL, G2 FAIL, G3 FAIL, G5 FAIL,
  G6 FAIL. Report: `PHASE06_RETRY_REPORT.md`; preregistered plan and disclosed
  exploratory pilots `pilot-v2-01..19`: `PHASE06_RETRY_PLAN.md`. Unseen-task
  demo `demo-02` is descriptive and excluded from G0-G6.
- USD remains `null`; Phase 07 is not started automatically.
