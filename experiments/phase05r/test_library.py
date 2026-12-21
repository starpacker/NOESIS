import json
import tempfile
import unittest
from pathlib import Path

from experiments.phase05r import library, live, protocol


class GeneratorAndParserTests(unittest.TestCase):
    def test_public_parser_reads_question_only(self):
        for seed in library.WORLD_SEEDS:
            doc = library.make_world_tasks(seed)
            for t in doc['selection'] + doc['verification']:
                parsed = library._public_parse(t['text'])
                self.assertEqual(parsed['family'], t['family'])
                self.assertEqual(parsed['modifier'], t['modifier'])
                self.assertEqual(parsed['required'], t['required'])
                # Parser must not require hidden fields.
                self.assertEqual(parsed, library._public_parse(t['text']))

    def test_public_parser_rejects_non_string(self):
        with self.assertRaises(AttributeError):
            library._public_parse({'text': 'series'})

    def test_task_splits_disjoint_and_balanced(self):
        for seed in library.WORLD_SEEDS:
            doc = library.make_world_tasks(seed)
            sel = doc['selection']
            ver = doc['verification']
            self.assertEqual(len(sel), 16)
            self.assertEqual(len(ver), 32)
            a = {' '.join(t['text'].lower().split()) for t in sel}
            b = {' '.join(t['text'].lower().split()) for t in ver}
            self.assertFalse(a & b)
            self.assertEqual(len(a | b), 48)
            from collections import Counter
            cells = Counter((t['family'], t['modifier']) for t in sel + ver)
            self.assertEqual(len(cells), 16)
            self.assertTrue(all(v == 3 for v in cells.values()))
            self.assertEqual(sum(1 for t in sel if t['hard']), 8)
            self.assertEqual(sum(1 for t in ver if t['hard']), 16)

    def test_numeric_validator(self):
        out = library.validate_generator()
        self.assertEqual(out['parse_mismatches'], 0)
        self.assertEqual(out['checked'], 96)
        self.assertTrue(all(c['disagreements'] == 0
                            for c in out['numeric_checks']))


class RoutingAndPromptTests(unittest.TestCase):
    def test_fixed_z_and_sublibrary_never_exceed_caps(self):
        seed = library.WORLD_SEEDS[0]
        t = library.make_world_tasks(seed)['verification'][0]
        for k in library.K_GRID:
            lib = list(library.UNITS[:k])
            chosen, info = library.route(t['text'], lib, library.FIXED_Z)
            self.assertLessEqual(len(chosen), library.FIXED_Z)
            self.assertLessEqual(len(chosen), len(lib))
            self.assertTrue(set(chosen) <= set(lib))
            # Missing necessary atoms may include atoms outside the retired
            # library; that is exactly what the study reports.
            self.assertTrue(set(info['missing_required']) <=
                            set(info['required_atoms']))
        for z in library.Z_GRID:
            chosen, _ = library.route(t['text'], list(library.UNITS), z)
            self.assertEqual(len(chosen), z)

    def test_route_ignores_hidden_required_and_answers(self):
        text = 'some question with no keywords'
        a = library.route(text, list(library.UNITS), 2)
        b = library.route(text, list(library.UNITS), 2)
        self.assertEqual(a, b)
        # A task dict with different hidden labels must not change routing.
        seed = library.WORLD_SEEDS[0]
        doc = library.make_world_tasks(seed)['verification'][0]
        chosen, info = library.route(doc['text'], list(library.UNITS), 3)
        self.assertTrue(all(isinstance(x, str) for x in chosen))
        self.assertEqual(info['required_atoms'], doc['required'])

    def test_proxy_router_uses_text_only(self):
        seed = library.WORLD_SEEDS[0]
        t = library.make_world_tasks(seed)['verification'][0]
        chosen, info = library.route(t['text'], list(library.UNITS), 2,
                                     rule='proxy')
        self.assertEqual(info['route_rule'], 'proxy')
        self.assertLessEqual(len(chosen), 2)
        self.assertEqual(info['parsed_family'], library._public_parse(t['text'])['family'])

    def test_prompt_cap_and_equal_length_padding(self):
        seed = library.WORLD_SEEDS[0]
        t = library.make_world_tasks(seed)['verification'][0]
        chosen, _ = library.route(t['text'], list(library.UNITS), 2)
        p, base, filler = library.prompt_for(t['text'], chosen)
        self.assertEqual(len(p.encode()), base)
        self.assertEqual(filler, 0)
        p2, base2, filler2 = library.prompt_for(t['text'], chosen,
                                                pad_to=base + 50)
        self.assertEqual(len(p2.encode()), base + 50)
        self.assertEqual(base2, base)
        self.assertEqual(filler2, 50)
        self.assertEqual(len(p2.encode()), len(p2))
        with self.assertRaises(ValueError):
            library.prompt_for(t['text'], chosen,
                               pad_to=library.MAX_PROMPT_BYTES + 1)

    def test_predictor_features_only_public_and_deterministic(self):
        seed = library.WORLD_SEEDS[0]
        t = library.make_world_tasks(seed)['verification'][0]
        chosen, info = library.route(t['text'], list(library.UNITS), 2)
        p1 = library.predict_probability(t['text'], chosen)
        p2 = library.predict_probability(t['text'], chosen)
        self.assertEqual(p1, p2)
        feats = library.predictor_features(
            {'required': info['required_atoms']}, chosen)
        self.assertEqual(len(feats), len(library.PREDICTOR_COEF))
        self.assertGreaterEqual(p1, 0.0)
        self.assertLessEqual(p1, 1.0)


class PlanPredictionIsolationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.old_pub = protocol.PUBLIC_ROOT
        self.old_priv = protocol.PRIVATE_ROOT
        protocol.PUBLIC_ROOT = root / 'public'
        protocol.PRIVATE_ROOT = root / 'private'
        self.run_id = 'lib-unit-01'

    def tearDown(self):
        protocol.PUBLIC_ROOT = self.old_pub
        protocol.PRIVATE_ROOT = self.old_priv
        self.tmp.cleanup()

    def test_plan_seals_predictions_and_public_has_no_hidden_truth(self):
        rc = library.plan(self.run_id, study='library')
        self.assertEqual(rc, 0)
        folder = protocol.public_run_dir(self.run_id)
        for name in ('protocol.json', 'predictions_public.json',
                     'tasks_public.json', 'plan.json'):
            self.assertTrue((folder / name).exists(), name)
        tasks = protocol.read_json(folder / 'tasks_public.json')
        blob = json.dumps(tasks)
        for bad in ('answer', 'required', 'vals', 'extra'):
            self.assertNotIn(bad, blob)
        proto = protocol.read_json(folder / 'protocol.json')
        pred = protocol.read_json(folder / 'predictions_public.json')
        self.assertEqual(proto['study'], 'library')
        self.assertEqual(pred['run_id'], self.run_id)
        self.assertEqual(proto['fixed_z'], 2)
        self.assertEqual(proto['k_grid'], list(range(9)))
        self.assertEqual(proto['z_grid'], list(range(9)))
        self.assertIn('primary_peak', pred['aggregate']['selection'])
        # Private worlds exist only outside public root.
        priv = protocol.private_run_dir('library', self.run_id)
        self.assertTrue((priv / 'worlds_private.json').exists())
        self.assertFalse((folder / 'worlds_private.json').exists())
        # Any modified protocol field for an existing run_id must drift abort.
        bad = protocol.read_json(folder / 'protocol.json')
        bad['fixed_z'] = 3
        protocol.write_json(folder / 'protocol.json', bad)
        with self.assertRaises(RuntimeError):
            library.plan(self.run_id, study='library')

    def test_plan_predictions_reproducible_and_route_isolated(self):
        library.plan(self.run_id, study='library')
        folder = protocol.public_run_dir(self.run_id)
        proto = protocol.read_json(folder / 'protocol.json')
        pred = protocol.read_json(folder / 'predictions_public.json')
        priv = protocol.private_run_dir('library', self.run_id)
        worlds = protocol.read_json(priv / 'worlds_private.json')['worlds']
        inst = library._make_instances(proto, worlds)
        self.assertEqual(len(inst), proto['planned_labels'])
        self.assertEqual(len({x['label'] for x in inst}), len(inst))
        # Public task text matches private task text; hidden fields do not.
        pub = {t['id']: t for t in protocol.read_json(folder / 'tasks_public.json')}
        for wid, w in worlds.items():
            for split in ('selection', 'verification'):
                for t in w[split]:
                    self.assertEqual(pub[t['id']]['text'], t['text'])
                    self.assertNotIn('answer', pub[t['id']])
        self.assertEqual(pred, library.build_predictions(proto, inst))


if __name__ == '__main__':
    unittest.main()
