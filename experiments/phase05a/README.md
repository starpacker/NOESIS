# NOESIS 05A-01 | Live-only development trial

Latest amendment (supersedes the earlier time and retry rules only for `pilot.tokens.json`): one 7200-second campaign, persisted across resumes. HTTP 404/429/500/502/503/504 may retry once after two seconds. Five prior diagnostics count toward 120 requests and the 15 diagnostic/retry allowance. Reserve 2304 tokens per unmetered attempt, not an actual usage claim. Reconciliation remains required for integrity. Use the same token config for plan, run and verify.

Owner amendment: use `--config experiments/phase05a/pilot.tokens.json` for token-only accounting. Input plus output is the cost proxy; cached and reasoning tokens are subsets. USD is unknown, not zero. This does not restart the collection window or certify the original USD gate.

**Server recheck: dispatch suspended.** The five archived diagnostics count toward the same goal. The first timestamped response is already more than 5400 seconds before the recheck; billing is not independently reconciled. Neither a new run ID nor a new worktree creates a new budget. The live commands below are documentation, not authorization to restart. Budget review and a separately approved protocol amendment are required. Missing cache/reasoning detail stops collection rather than substituting zero.

For offline replay set `NOESIS_FREEZE_ROOT` to the trusted original checkout with matching benchmark files and run `python3 -m experiments.phase05a.server_audit`. This checks the archived timestamp, network evidence and current regressions, not any live stream.

Run at the repository root with Python 3.10+ on Linux and Node 22+. No third-party Python dependency. Read [the protocol](../../GOAL_05A_01.md). The former prototype's copied answers and constant skill have been removed. No mock campaign mode is supported.

## Offline checks

    python3 -m experiments.phase05a.cli validate --seed 5101
    python3 -m experiments.phase05a.cli offline
    python3 -m experiments.phase05a.cli plan --config experiments/phase05a/pilot.example.json

The original freeze audit requires the private evaluator installation. Never regenerate that seed. Run the freeze check in the trusted environment. The CLI skips an absent private seed and marks software acceptance blocked.

## Live procedure

Use the execution environment's secret manager to set NOESIS_API_KEY. Copy pilot.example.json to pilot.local.json. Enter documented per-million USD rates and a non-secret tariff_evidence reference. Require a linear single-tier tariff, output inclusive of reasoning, and identical cached/uncached input pricing or a documented conservative full input rate. In the latter case cost is an upper bound. Reconcile billing separately. Set served to the independently confirmed model ID. No silent model fallback. Keep preflight and other calls within the one campaign limit. Do not reset the campaign directory to bypass a stop.

    python3 -m experiments.phase05a.cli plan --config experiments/phase05a/pilot.local.json
    python3 -m experiments.phase05a.cli run --mode live --config experiments/phase05a/pilot.local.json --seed 5101 --run-id dev5101
    python3 -m experiments.phase05a.cli verify --mode live --config experiments/phase05a/pilot.local.json --seed 5101 --run-id dev5101

Run encompasses preflight, collection, checkpoint lock, H and read-only replay. Rerun the identical run command after a clean interruption. A pending request blocks all dispatch until independently reconciled. No automatic retries. All response bodies, checkpoints and manifests stay in the ignored live folder. Keep that directory private. Verify consumes saved responses only. Independently reconcile sampled response bodies, provider IDs, all usage and cost against service records. Place review.json next to gate.json with checked_digest equal to the verified review_digest, receipts_checked (number), and provider_audit_reference pointing to the independent record. Never self-certify from local hashes. Re-run verify. No secret or raw service body belongs in a public report.

## Interpretation

Only structured family predicates route references. The pilot checks text shape, source, version, type and context, then requires paired behavioral evidence. Text filtering cannot prove semantic correctness. A used skill means injected into a later request, not verified causal adherence. P measures insertion against the current eligible background using independent prompts. Each family provides one two-pair block per segment. First exposure is exploratory. Later evidence accumulates only for a matching unit and background. The action prior and exact two-step discrete expected loss replace the earlier Gaussian approximation. Cost ranking uses UTF-8 length plus a fixed completion allowance as a proxy. Accounting uses actual receipt usage. H feedback is computed in a separate process only after all snapshots. It is development data, not an inaccessible security boundary or a generalization benchmark.

Timing and costs in the ledger are server usage and client elapsed time. Provider device times are unavailable. A blocked run has no live result. Never infer success from the existence of artifacts.


## Amendment: owner-autonomous-v2 (2026-12-20)

The owner canceled the earlier 120-request / 300,000-token / 5-USD caps and the
90-minute window for this autonomous session while requiring complete accounting,
no auto-recharge and duplicate/retry protection. The token-only config
`pilot.gpt.json` uses `window=owner-autonomous-v2`, `model=served=GPT-5.4`,
`requests=200`, `tokens=1000000`, `seconds=21600`, `usd=null`. The legacy
`pilot.tokens.json` and `pilot.example.json` behavior is unchanged. Credentials
are read from the local mode-600 file `/data/yjh/.noesis_key` (or
`NOESIS_KEY_FILE`); no credential is written to the repo, logs or reports. The
live run `gpt5101a` and sanitized evidence are described in
`PHASE05A_01_REPORT.md`; `experiments/phase05a/replay.py` independently replays
a sealed folder from raw receipts without trusting `gate.json`.
