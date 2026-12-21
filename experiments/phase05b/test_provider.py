import tempfile
import unittest
from pathlib import Path

from experiments.phase05b import provider
from experiments.phase05b.provider import Provider, digest, parse, save, load


CFG = dict(model='GPT-5.4', served='GPT-5.4', max_requests=4, max_tokens=3000)


def response(i=20, o=4, served='GPT-5.4', finish='stop', content='12'):
    return dict(id='fixture-receipt', model=served,
                choices=[dict(finish_reason=finish, message=dict(content=content))],
                usage=dict(prompt_tokens=i, completion_tokens=o, total_tokens=i + o,
                           completion_tokens_details=dict(reasoning_tokens=0),
                           prompt_tokens_details=dict(cached_tokens=0)),
                system_fingerprint='fp')


class ProviderFaults(unittest.TestCase):
    def test_parse_rejections(self):
        cfg = CFG
        good = parse(response(), cfg)
        self.assertEqual((good['input'], good['output']), (20, 4))
        for mut in (
            dict(response(), model='Other'),
            dict(response(), id=''),
            dict(response(), usage=dict(prompt_tokens=20, completion_tokens=4,
                                        total_tokens=25)),
            dict(response(served='Other')),
            dict(response(i=3000)),
            dict(response(o=600)),
            dict(response(), choices=[]),
        ):
            with self.assertRaises(ValueError):
                parse(mut, cfg)
        cut = parse(response(finish='length'), cfg)
        self.assertIsNone(cut['answer'])
        self.assertEqual(cut['finish'], 'length')

    def test_budget_refusal_and_prompt_limit(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            pr = dict(mode='live', run='fixture', seed=1, config=CFG)
            save(folder / 'protocol.json', pr)
            api = Provider.__new__(Provider)
            api.path, api.cfg, api.protocol = folder, CFG, pr
            api.readonly, api.history, api.used = False, [], []
            api.receipts, api.failures = set(), []
            api.token = 'not-read'
            with self.assertRaises(RuntimeError):
                api.budget_left(5)
            with self.assertRaises(ValueError):
                api.call('too-long', 'x' * 2100)

    def test_protocol_drift_pending_and_tamper(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            pr = dict(mode='live', run='fixture', seed=1, config=CFG)
            save(folder / 'protocol.json', pr)
            api = Provider(folder, CFG, pr, readonly=True)
            self.assertEqual(api.costs()['requests'], 0)
            save(folder / 'pending', {'id': 'x'})
            with self.assertRaises(RuntimeError):
                Provider(folder, CFG, pr, readonly=True)
            (folder / 'pending').unlink()
            with self.assertRaises(RuntimeError):
                Provider(folder, CFG, dict(pr, seed=2), readonly=True)
            save(folder / 'seal.json', {'v': 1})
            api.readonly = False
            # seal mismatch must fail after a valid enqueue via the readonly flag
            api.seal('seal', {'v': 1})
            (folder / 'seal.json').write_text(provider.encode({'v': 2}))
            with self.assertRaises(ValueError):
                api.seal('seal', {'v': 1})

    def test_receipt_mismatch_fault(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            pr = dict(mode='live', run='fixture', seed=1, config=CFG)
            save(folder / 'protocol.json', pr)
            folder.mkdir(exist_ok=True)
            payload = dict(model=CFG['model'], temperature=0, max_tokens=512,
                           messages=[dict(role='user', content='Return only 12.')])
            planned = dict(id='X', mode='live', run='fixture', requested='GPT-5.4',
                           request=digest(payload), previous=digest(pr))
            save(folder / 'receipt-000.json', response())
            row = dict(**planned, **parse(response(), CFG), http=200,
                       response=digest(response()), startMs=1, endMs=2)
            with (folder / 'attempts.jsonl').open('w') as f:
                f.write(provider.encode(row) + '\n')
            api = Provider.__new__(Provider)
            api.path, api.cfg, api.protocol = folder, CFG, pr
            api.readonly, api.history, api.used = True, [row], []
            api.receipts, api.failures = set(), []
            api.token = None
            with self.assertRaises(ValueError):
                api.call('different-label', 'Return only 12.')


if __name__ == '__main__':
    unittest.main()
