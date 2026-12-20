import csv
import json
import tempfile
import unittest
from pathlib import Path

from experiments.phase04r import stats


def fixture():
    rows = []
    for m in range(3):
        for g, cats in zip('P1 P2 P3 A1 A2 A3'.split(), ['CP', 'CP', 'PE', 'CP', 'CE', 'PE']):
            for d in range(1, 5):
                for i in ([0, 4, 3, 2, 1] if m else range(5)):
                    task = f'{g}-{d}-{i}'
                    b = int(i <= m)
                    for k, cat in enumerate(cats):
                        match = i % 2 == k
                        rows.append(dict(run_id='x', model_version=str(m), generator=g,
                                         difficulty=d, task_id=task, seed=i, block_id=str(m)+task,
                                         skill_id=g+'S'+str(k+1), category=cat, matched=match,
                                         private='E' in cats and i < 2, B=b, S=1-b,
                                         L=b if match else None, Bp=1-b if not i else None,
                                         B_status='ok', S_status='ok', L_status='ok' if match else None,
                                         Bp_status='ok' if not i else None, missing=False,
                                         delta=1-2*b, transition=f'{b}{1-b}'))
    return rows


def read(path):
    with path.open() as f:
        return list(csv.DictReader(f))


class Statistics(unittest.TestCase):
    def test_counts_bounds_and_na(self):
        result = stats.paired([0, 0, 1, 1, None, 1, None], [0, 1, 0, 1, 1, None, None])
        for t in ('00', '01', '10', '11'):
            self.assertEqual(result['n'+t], 1)
        self.assertEqual([result[k] for k in ('p', 'R', 'D', 'h', 'r', 'd', 'non_tie')],
                         [.5, .25, .25, 0, .5, .5, .5])
        self.assertEqual((result['lower'], result['upper']), (-2/7, 2/7))
        for value, key in [(0, 'd'), (1, 'r')]:
            ties = stats.paired([value]*20, [value]*20)
            self.assertIsNone(ties[key])
            self.assertTrue(ties[key+'_reason'])
            self.assertAlmostEqual(ties['non_tie_zero_upper95'], 1-.05**.05)
        self.assertIsNone(stats.paired([None], [0])['h'])

    def test_reject_duplicate_and_inconsistent_shared_control(self):
        for change in ('duplicate', 'control'):
            rows = fixture()
            if change == 'duplicate':
                rows[-1] = rows[0]
            else:
                rows[1]['B'] = 0
            with tempfile.TemporaryDirectory() as tmp, self.assertRaises(ValueError):
                stats.report(rows, Path(tmp), 9, 'mock')

    def test_mock_replay(self):
        rows = fixture()
        rows[0]['S_status'] = 'format'
        rows[1]['S_status'] = 'unknown'
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            report = stats.report(rows, out, 42, 'mock')
            json.dumps(report, allow_nan=False)
            self.assertTrue(report['range_ok'])
            self.assertAlmostEqual(report['range_observed']['max_gap'], .4)
            self.assertEqual(len(list(out.glob('*.png'))), 4)
            effects = read(out/'effects.csv')
            cells = [r for r in effects if r['scope']=='model_skill' and r['analysis']=='primary']
            self.assertEqual(len(cells), 36)
            c = next(r for r in cells if r['model_version']=='0' and r['skill_id']=='P1S1')
            self.assertEqual((c['n'], c['h'], c['S_format'], c['S_L_n']), ('20', '0.6', '1', '12'))
            self.assertEqual(c['h_reps'], '5000')
            self.assertEqual(c['non_tie_ci_status'], 'degenerate')
            self.assertEqual(c['non_tie_lo'], '')
            total = next(r for r in effects if r['scope']=='overall' and r['analysis']=='primary')
            self.assertEqual((total['Bp_B_n'], total['B_planned'], total['S_unknown']), ('72','360','1'))
            self.assertEqual(len({r['omitted'] for r in effects if r['omitted']}), 6)
            sensitive = next(r for r in effects if r['scope']=='overall' and r['analysis']=='format_missing')
            self.assertEqual(sensitive['n'], '719')
            power = read(out/'power.csv')
            self.assertTrue(any(float(r['rho_shared']) > .99 for r in power if r['rho_shared']))
            before = {p.name:p.read_bytes() for p in out.iterdir()}
            self.assertEqual(report, stats.report(rows[::-1], out, 42, 'mock'))
            self.assertEqual(before, {p.name:p.read_bytes() for p in out.iterdir()})

    def test_common_support_and_synchronous_intervals(self):
        rows = fixture()
        for r in rows:
            r['B'] = int(r['seed']==0) if r['seed'] != int(r['model_version'])+1 else None
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            result = stats.report(rows, out, 1, 'live')
            self.assertFalse(result['range_ok'])
            gaps = [r for r in read(out/'range.csv') if r['scope']=='gap' and r['analysis']=='primary']
            self.assertEqual(len(gaps), 3)
            for gap in gaps:
                self.assertEqual((gap['n'], float(gap['gap']), gap['gap_ci_status']), (str(72), 0, 'degenerate'))

    def test_blocked_scenarios(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            result = stats.report([], out, 42, 'blocked')
            self.assertFalse(result['range_ok'])
            self.assertEqual([p.name for p in out.glob('*.png')], ['power.png'])
            for name in ('range', 'effects'):
                self.assertEqual(read(out/(name+'.csv'))[0]['status'], 'unavailable')
            power = read(out/'power.csv')
            self.assertEqual({float(r['h']) for r in power}, {i/20 for i in range(-4, 5)})
            for r in power:
                self.assertGreaterEqual(float(r['non_tie']), abs(float(r['h'])))
                self.assertIn('hypothetical', r['cost_basis'])
                if abs(float(r['h'])) <= .1:
                    self.assertFalse(r['n80_margin'])
            self.assertTrue(any(r['n80_margin'] for r in power))
            self.assertTrue(any(r['n80_zero'] for r in power))