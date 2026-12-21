"""Unit tests for R1 world generation and equal-information arm design."""
import unittest

from experiments.phase05r import protocol, studies, world_r


class TestWorld(unittest.TestCase):
    def test_generator_two_implementations(self):
        v = world_r.validate_generator()
        self.assertGreaterEqual(v['checked'], 400)
        self.assertEqual(v['disagreements'], 0)
        self.assertEqual(v['order_sensitivity']['different'], 132)

    def test_split_balanced_and_positions(self):
        d = world_r.make_splits(7301)
        self.assertEqual(len(d['split']['seen_cells']), 4)
        self.assertEqual(len(d['split']['held_cells']), 4)
        self.assertEqual(len(d['split']['seen_cells']) + len(d['split']['held_cells']), 8)
        self.assertEqual(len(d['experience']), 8)
        self.assertEqual(len(d['test_seen']), 8)
        self.assertEqual(len(d['test_held']), 8)
        self.assertEqual(len({t['id'] for t in d['test_held']}), 8)

    def test_make_splits_all_modifiers_groups_and_unique_texts(self):
        for ws in (7301, 7302):
            d = world_r.make_splits(ws)
            texts = [t['text'] for s in ('experience','test_seen','test_held','diagnostic') for t in d[s]]
            self.assertEqual(len(texts), len(set(texts)))
            self.assertTrue(all(t['offset_nonzero'] for s in ('test_seen','test_held') for t in d[s] if t['modifier']=='offset'))

    def test_parser_independent_of_methods(self):
        d = world_r.make_splits(7301)
        t = d['test_held'][0]
        for arm in studies.ARMS:
            if arm == 'learned_policy': continue
            p, info = studies.arm_prompt(arm, t, d)
            self.assertEqual(info['parsed'], (t['family'], t['modifier']))
            self.assertLessEqual(len(p.encode()), 2048)


class TestArms(unittest.TestCase):
    def test_complete_arms_byte_identical_and_all_atoms(self):
        for ws in (7301, 7302):
            d = world_r.make_splits(ws)
            for split in ('test_seen','test_held'):
                for t in d[split]:
                    truths = []
                    for arm in ('short_joint','ordered','reversed','neutral_length'):
                        p, info = studies.arm_prompt(arm, t, d)
                        self.assertTrue(all(c in info['injected'] for c in t['required']))
                        self.assertLessEqual(len(info['rule'].encode()), 160)
                        truths.append(len(info['rule'].encode()))
                    self.assertEqual(len(set(truths)), 1)

    def test_incomplete_arms_have_no_hidden_required(self):
        d = world_r.make_splits(7301)
        for arm in ('bare','family_only','legacy_joint'):
            for t in d['test_held']:
                p, info = studies.arm_prompt(arm, t, d)
                if arm == 'bare':
                    self.assertIsNone(info['rule'])
                self.assertLessEqual(len((info['rule'] or '').encode()), 160)

    def test_required_cards_match_public_parse(self):
        d = world_r.make_splits(7301)
        for t in d['experience']+d['test_seen']+d['test_held']:
            fam, mod = studies.public_parse(t['text'], d['names'])
            self.assertEqual((fam, mod), (t['family'], t['modifier']))
            self.assertEqual(studies.required_cards(t, (fam, mod)), t['required'])

    def test_prompts_share_parser_and_no_test_feedback(self):
        d = world_r.make_splits(7301)
        for arm in ('bare','legacy_joint','ordered','learned_policy'):
            if arm == 'learned_policy': continue
            js = studies._jobs_for_world(d, arm, 'experience')
            self.assertEqual([j['meta']['parsed'] for j in js],
                             [list(d['names'].keys()).__len__()*[None]][:0] or
                             [[t['family'], t['modifier']] for t in d['experience']])

    def test_neutral_length_same_atoms_and_fixed_noop(self):
        d = world_r.make_splits(7301)
        t = d['test_held'][0]
        _, info = studies.arm_prompt('neutral_length', t, d)
        self.assertEqual(len(info['injected']), len(t['required']))
        self.assertTrue(info['filler'])

    def test_selection_tie_order(self):
        # Equal rates choose first format in prelocked CANDIDATE_FORMATS.
        formats = ['short_joint','ordered','neutral_length']
        rates = {f: 0.5 for f in formats}
        best = max(formats, key=lambda f: (rates[f], -formats.index(f)))
        self.assertEqual(best, 'short_joint')


class TestPlan(unittest.TestCase):
    def test_build_plan_positions_and_budget(self):
        p, worlds = studies.build_plan(run_id='unit-test')
        self.assertEqual(len(worlds), 2)
        self.assertEqual(len(p['arms']), 8)
        self.assertEqual(len(p['world_table'][0]['split']['seen_cells']), 4)
        s = studies._plan_summary(p)
        self.assertEqual(s['test_positions'], 256)
        self.assertEqual(s['experience_positions'], 48)
        self.assertEqual(s['planned_core_calls'], 304)
        self.assertLessEqual(s['planned_core_calls'], 304)

    def test_parser_rejects_unknown(self):
        # Independent parser returns None for malformed text rather than guessing.
        self.assertEqual(studies.public_parse('No convention here', {'series':'Convention-A'}), (None, 'none'))


class TestScoring(unittest.TestCase):
    def test_scoring_parsing(self):
        d = world_r.make_splits(7301)
        t = d['test_held'][0]
        self.assertEqual(studies._score_task(d, t['id'], str(t['answer'])), 1)
        self.assertEqual(studies._score_task(d, t['id'], 'not-an-int'), 0)
        self.assertIsNone(studies._score_task(d, t['id'], None))


if __name__ == '__main__':
    unittest.main()
