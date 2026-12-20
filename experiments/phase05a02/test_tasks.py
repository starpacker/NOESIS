import unittest
from experiments.phase05a02 import tasks, pilot
from experiments.phase05a import service


class Tasks(unittest.TestCase):
    def test_validate_and_pools(self):
        self.assertEqual(tasks.validate(5201)['checked'], 400)
        self.assertEqual(tasks.validate(5201)['disagreements'], 0)
        data = tasks.pools(5201)
        self.assertEqual(len(data['E0']), 20)
        self.assertEqual(sum(len(v) for k, v in data.items() if k[0] == 'E'), 120)
        self.assertEqual(sum(len(v) for k, v in data.items() if k[0] == 'P'), 48)
        self.assertEqual(sum(len(v) for k, v in data.items() if k[0] == 'H'), 24)
        self.assertEqual(len({t['id'] for g in data.values() for t in g}), 192)
        self.assertEqual(data, tasks.pools(5201))
        for pool in data.values():
            for t in pool:
                self.assertEqual(pilot.public_family({'text': t['text']}), t['family'])
                self.assertEqual(tasks.score(t, str(tasks.reduce_network(t))), 1)
                self.assertIsNone(tasks.score(t, None))
                self.assertEqual(tasks.score(t, 'nan'), 0)

    def test_heldout_isolated(self):
        t = tasks.pools(5201)['H2'][0]
        self.assertEqual(tasks.heldout(5201, [(t['id'], None)]), [None])
        self.assertEqual(tasks.heldout(5201, [(t['id'], str(tasks.nodal(t)))]), [1])

    def test_question_budget(self):
        t = tasks.make(5201, 'series', 0)
        u = pilot.candidate(t, 'Add thermal resistances in kelvin per watt and multiply by one thousand.', 'x')
        self.assertIn('Rule: ', pilot.question(t, [u]))
        self.assertEqual(pilot.question(t, []), t['text'])
        with self.assertRaises(ValueError):
            pilot.question(t, [u, u, u])


if __name__ == '__main__':
    unittest.main()
