import json
import math
import unittest
from unittest.mock import patch

if __package__:
    from . import tasks
else:
    import tasks


class TaskTests(unittest.TestCase):
    def test_pilot(self):
        self.assertEqual(tasks.GENS, 'P1 P2 P3 A1 A2 A3'.split())
        seen = set()
        for g, cats in zip(tasks.GENS, ('CP', 'CP', 'PE', 'CP', 'CE', 'PE')):
            rules = set()
            counts = []
            for d in range(1, 5):
                hidden = 0
                for j in range(5):
                    t = tasks.make(g, d, j, 4101)
                    self.assertEqual(json.loads(json.dumps(t, allow_nan=False)),
                                     tasks.make(g, d, j, 4101))
                    view = t['solver_view']
                    self.assertIn('UNKNOWN', view)
                    seen.add(view)
                    self.assertIs(type(t['private']), bool)
                    hidden += t['private']
                    self.assertEqual(len(t['skills']), 2)
                    for i, skill in enumerate(t['skills']):
                        self.assertEqual(skill['id'], f'{g}S{i+1}')
                        self.assertEqual(skill['category'], cats[i])
                        self.assertEqual(skill['length'], len(skill['text']))
                        for key in ('trigger', 'sigma', 'version', 'check', 'text'):
                            self.assertTrue(skill[key])
                        if cats[i] == 'E':
                            rules.add(skill['text'])
                            self.assertEqual(skill['text'] in view, not t['private'])
                    r = t['evaluator_record']
                    self.assertTrue(math.isfinite(r['answer']))
                    self.assertEqual(tasks.score(t, str(r['answer'])), (1, 'ok'))
                    self.assertEqual(tasks.score(t, str(r['answer']+1)), (0, 'ok'))
                    if 'E' in cats:
                        self.assertNotEqual(r['alternative'], r['answer'])
                        self.assertEqual(tasks.score(t, str(r['alternative']))[0], 0)
                counts.append(hidden)
            self.assertEqual(len(rules), int('E' in cats))
            self.assertEqual(sorted(counts), [2, 2, 3, 3] if rules else [0]*4)
        self.assertEqual(len(seen), 120)

    def test_inputs(self):
        for args in [('X', 1, 0), ('A1', 0, 0), ('P2', 5, 0), ('A2', 2, -1),
                     ('P1', 1, 5), ('P3', 2, 99), ('A3', True, 1)]:
            with self.assertRaises(ValueError):
                tasks.make(*args, 1)
        for g in tasks.GENS:
            self.assertNotEqual(tasks.make(g, 1, 100, 1), tasks.make(g, 1, 100, 2))

    def test_strict_output(self):
        json.dumps(tasks.SCORING, allow_nan=False)
        for g in tasks.GENS:
            t = tasks.make(g, 2, 0, 10)
            self.assertEqual(tasks.score(t, ' UNKNOWN\n'), (0, 'unknown'))
            for bad in (None, 2, '', 'nan', '+Inf', '-Infinity', '1e999', '2 2',
                        '2\n3', 'unknown', '{"a":2,"a":2}', '1_0', '２',
                        '1+2', '2 W', '```2```', '0'*5000):
                self.assertEqual(tasks.score(t, bad), (0, 'format'))
        self.assertEqual(tasks.score(t, '2.0'), (0, 'format'))
        self.assertEqual(tasks.score(t, '9007199254740993'), (0, 'ok'))

    def test_tolerance(self):
        t = tasks.make('P1', 1, 0, 8)
        for a in (0, -10):
            t['evaluator_record']['answer'] = a
            eps = tasks.SCORING['atol'] + abs(a)*tasks.SCORING['rtol']
            for scale, expected in ((0.99, 1), (1.01, 0)):
                self.assertEqual(tasks.score(t, f' {a + scale*eps:+.15e}\n'), (expected, 'ok'))

    def test_known_cases(self):
        self.assertAlmostEqual(tasks._integral(1, 1, 1),
                               (1 + (math.sin(1)-math.cos(1))/math.e)/2, places=14)
        self.assertAlmostEqual(tasks._relax(0, 2, [[2, 1], [2, 0]]),
                               (1-1/math.e)/math.e, places=14)
        self.assertAlmostEqual(tasks._heat(12, [2, 4, 4]), 3)
        self.assertEqual(tasks._shortest([[[1, 2]], [[9], [-4]]]), -2)
        jobs = [[0, 1, 5], [1, 3, 6], [0, 3, 9]]
        self.assertEqual(tasks._schedule(jobs, True), 11)
        self.assertEqual(tasks._schedule(jobs, False), 9)
        self.assertEqual(tasks._simulate(0, 'AB', {'A': [1, 0], 'B': [0, 0]}), 0)

    def test_validation_detects_bad_reference(self):
        with patch.object(tasks, '_reference', return_value=1e8):
            result = tasks.validate(4101)
        self.assertEqual(result['checked'], 2400)
        self.assertEqual(result['disagreements'], 2400)
        json.dumps(result, allow_nan=False)


if __name__ == '__main__':
    unittest.main()