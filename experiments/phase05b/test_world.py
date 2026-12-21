import unittest

from experiments.phase05b import world


class WorldTests(unittest.TestCase):
    def test_validate(self):
        result = world.validate(7101)
        self.assertEqual(result['checked'], 1600)
        self.assertEqual(result['disagreements'], 0)
        self.assertEqual(result['cells'], 16)

    def test_required_and_answers(self):
        for fam in world.FAMILIES:
            for mod in world.MODIFIERS:
                t = world.make(7101, fam, mod, 0)
                self.assertEqual(t['modifier'], mod)
                self.assertEqual(t['required'][0],
                                 {'series': 'A', 'parallel': 'B',
                                  'flow': 'C', 'units': 'D'}[fam])
                self.assertEqual('E' in t['required'], mod in ('offset', 'both'))
                self.assertEqual('F' in t['required'], mod in ('round', 'both'))
                self.assertEqual(world.score(t, str(int(t['answer']))), 1)
                self.assertEqual(world.score(t, str(int(t['answer']) + 1)), 0)
                self.assertIsNone(world.score(t, None))
                self.assertEqual(world.score(t, 'nan'), 0)

    def test_determinism_and_unique(self):
        a = world.make(7101, 'flow', 'both', 7)
        b = world.make(7101, 'flow', 'both', 7)
        self.assertEqual(a, b)
        seen = set()
        first = world.unique(7101, 'series', 'none', 0, seen)
        second = world.unique(7101, 'series', 'none', 0, seen)
        self.assertNotEqual(first['text'], second['text'])
        self.assertEqual(len(world.pool(7101)), 16)

    def test_prompt_and_heldout_isolation(self):
        t = world.make(7101, 'series', 'offset', 0)
        p = world.prompt(t, ['A', 'E'])
        self.assertIn('House-v3 offset rule', p)
        self.assertIn(t['text'], p)
        items = [(t, None), (t, str(int(t['answer']))),
                 (t, str(int(t['answer']) + 10))]
        self.assertEqual(world.heldout_score(7101, items), [None, 1, 0])


if __name__ == '__main__':
    unittest.main()
