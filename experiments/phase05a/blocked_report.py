"""Render this workspace's dated offline audit. Never certifies a live trial."""
from pathlib import Path
from .cli import software
from .service import load, save


def main():
    root=Path('results/phase05a/audit-20261220')
    checks=software(5101)
    network=load(root/'network.json')
    if (root.parent/'live').exists() or checks['freeze']!='BLOCKED' or any(
            r['http']!=503 for r in network):
        raise RuntimeError("audit conditions changed")
    output=dict(status='BLOCKED',seed=5101,software=checks,
                gates={k:'BLOCKED' for k in 'SLKPI'},model_requests=0,
                network_diagnostics=len(network),observed_pairs=0,skill_effect=None,
                billing='No authenticated calls in this audit')
    save(root/'gate.json',output)
    report=f"""# GOAL 05A-01 | BLOCKED · 2026-12-20

Source reviewed: [c8b956d](https://github.com/starpacker/NOESIS/commit/c8b956d0d99b96283b89d2574bf5cc15fdfc2f05).
The former report of eight live calls and all gates passing is withdrawn. Its [implementation](https://github.com/starpacker/NOESIS/blob/c8b956d0d99b96283b89d2574bf5cc15fdfc2f05/experiments/phase05a/pilot.py) returned the reference answer locally and a fixed skill. No independent evidence for those claims was available.

| Gate | Status | Evidence |
|---|---|---|
| S | BLOCKED | {checks['checked']} thermal cases, maximum relative discrepancy {checks['max_relative_error']:.3g}. Node regression success {checks['node']['ok']}, Python test success {checks['python']['ok']}. Original evaluator seed absent. No replacement split created. |
| L | BLOCKED | {len(network)} unauthenticated connectivity diagnostics returned HTTP 503. No verified service rate or usable endpoint. Zero authenticated inference requests. |
| K | BLOCKED | No verified experience, inferred skill or subsequent use. |
| P | BLOCKED | Zero measured pairs. Effects and ranks unavailable. |
| I | BLOCKED | No service receipts or paired run to reconcile and replay. |

The execution environment did not receive a runtime secret. No key was sent during the failed network checks. The new live-only CLI refused the unpriced configuration before dispatch. No simulated trial was run. The service path remains untested end to end. Phase 05A-02 is not authorized by this result.

See [machine audit](results/phase05a/audit-20261220/gate.json), [diagnostics](results/phase05a/audit-20261220/network.json) and [resume procedure](experiments/phase05a/README.md). The three legacy regression files now resolve the same artifacts from the repository root. Their assertions have not been relaxed.
"""
    Path('PHASE05A_01_REPORT.md').write_text(report)


if __name__=='__main__':
    main()
