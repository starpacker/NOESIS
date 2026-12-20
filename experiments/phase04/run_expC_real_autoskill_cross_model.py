"""Audit identifiability, not cross-model differences as treatment effects."""
import json
from pathlib import Path
import numpy as np

root = Path('/data/yjh/AutoSkill_work/rebuttal_results')
out = Path(__file__).resolve().parents[2] / 'results/phase04'
out.mkdir(parents=True, exist_ok=True)
rows = json.loads((root / 'rebuttal_data/arm_aligned_comparison.json').read_text())['pairs']
treated = json.loads((root / 'multimodel/claude/transfer_rewards.json').read_text())
control = json.loads((root / 'multimodel/gpt-sol/transfer_noskill_rewards.json').read_text())
baselines = json.loads(Path('/data/yjh/skill-transfer-eval/results_index.json').read_text())['baselines']


def key(row):
    return row['source'], row['target']


def reference(row):
    value = baselines[row['target']]
    return (value['gemini'] if isinstance(value, dict) else value) / 100


keys = set(map(key, rows))
claude_keys = set(map(key, treated['pairs']))
b = np.array(list(map(reference, rows)))
delta = np.array([r['full'] for r in rows]) - b
report = {
    'n_pairs': len(rows), 'unique_pairs': len(keys), 'matched_keys': len(keys & claude_keys),
    'unique_targets': len(set(r['target'] for r in rows)),
    'treated_model': treated['model_id'], 'control_model': control['model_id'],
    'control_unkeyed_scores': len(control['rewards']),
    'paired_frontier_effect_identifiable': False, 'reversal_count': None,
    'reason': 'Different models and unkeyed control scores. Reference solver provenance not verified.',
    'descriptive_only': {
        'reference_mean': float(b.mean()), 'full_minus_reference_mean': float(delta.mean()),
        'corr_reference_vs_difference': float(np.corrcoef(b, delta)[0, 1]),
        'warning': 'Shared subtraction and bounded rewards induce negative correlation.'
    }
}
(out / 'expC_real_autoskill_cross_model.json').write_text(json.dumps(report, indent=2))
print(report)