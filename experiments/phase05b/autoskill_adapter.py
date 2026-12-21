"""Adapter to the local AutoSkill repository for a faithful external baseline.

No AutoSkill code is vendored.  The adapter imports the local checkout from
AUTOSKILL_ROOT (default /data/yjh/AutoSkill_work), records its git HEAD and
whether a LICENSE file exists, and uses only its public pruning/generalization
entry points.  The deterministic fallback of generalize_skill is used because
no separate LLM budget is allocated to the baseline; this is documented in the
B3 report as a conservative adaptation.
"""
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(os.getenv('AUTOSKILL_ROOT', '/data/yjh/AutoSkill_work'))


def provenance():
    info = dict(root=str(ROOT), exists=ROOT.exists())
    if ROOT.exists():
        try:
            info['git_head'] = subprocess.check_output(
                ['git', '-C', str(ROOT), 'rev-parse', 'HEAD'], text=True,
                stderr=subprocess.DEVNULL).strip()
        except Exception:
            info['git_head'] = None
        info['license_files'] = sorted(str(p.relative_to(ROOT))
                                       for p in ROOT.glob('LICEN*')) + \
            sorted(str(p.relative_to(ROOT)) for p in ROOT.glob('COPYING*'))
        for rel in ('autoskill/prune.py', 'autoskill/generalize.py'):
            p = ROOT / rel
            info[rel] = hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else None
    return info


def _load():
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from autoskill.prune import prune_skill  # type: ignore
    from autoskill.generalize import generalize_skill  # type: ignore
    return prune_skill, generalize_skill


def render_skill(atoms):
    """Render atoms as an AutoSkill-style bundle with ORACLE_OP blocks."""
    parts = ['# Thermal convention skill', '']
    for atom in atoms:
        parts.append(f'<!-- ORACLE_OP_START op_{atom} -->')
        parts.append(f'## op_{atom}')
        parts.append(atoms[atom])
        parts.append(f'<!-- ORACLE_OP_END op_{atom} -->')
        parts.append('')
    return '\n'.join(parts)


def autoskill_rules(atoms, budget_bytes, order):
    """Return (rule_text, dropped_ids, provenance_info)."""
    prune_skill, generalize_skill = _load()
    text = render_skill(atoms)
    # Faithful AutoSkill generalization (deterministic fallback without key).
    text = generalize_skill(text, 'thermal network convention task')
    # AutoSkill's prune_skill removes operation blocks by id; choose drops in
    # reverse canonical order until the rendered rule fits the same byte cap.
    dropped = []
    keep = list(order)
    while True:
        candidate = prune_skill(text, drop_operation_ids=dropped) if dropped else prune_skill(text)
        # Strip markdown headings/boilerplate to obtain the prompt rule body;
        # keep only lines that carry rule content (conservative adaptation).
        lines = []
        for line in candidate.splitlines():
            s = line.strip()
            if not s or s.startswith('#'):
                continue
            if s.startswith('Apply the following') or s.startswith('task-specific') \
                    or s.startswith('from the target input') or s.startswith('Use the following'):
                continue
            lines.append(s)
        rule = ' '.join(lines).strip()
        if len(rule.encode()) <= budget_bytes:
            return rule, dropped, provenance()
        if not keep:
            return rule[:budget_bytes], dropped, provenance()
        dropped.append(f'op_{keep.pop()}')
