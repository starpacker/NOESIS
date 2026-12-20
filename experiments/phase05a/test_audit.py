import unittest
from datetime import datetime
from experiments.phase05a import service, pilot, stats, tasks
from src.evolution import controller


class Audit(unittest.TestCase):
	def test_elapsed(self):
		from pathlib import Path
		cfg = service.load(Path('experiments/phase05a/pilot.tokens.json'))
		service.check_config(cfg)
		self.assertEqual(cfg['seconds'],7200)
		self.assertTrue({404,503} <= service.RETRYABLE)
		self.assertFalse({401,403} & service.RETRYABLE)
		service.reserve(cfg,[],105,0,10)
		with self.assertRaises(RuntimeError):
			service.reserve(cfg,[],105,0,11)
		with self.assertRaises(RuntimeError):
			service.reserve(cfg,[],1,7141)
		self.assertIsNone(service.fee(cfg,10,20))
		service.reserve(cfg,[dict(input=10,output=20,usd=None)],1,0)
		with self.assertRaises(RuntimeError):
			service.reserve(cfg,[dict(input=299999,output=1,usd=None)],1,0)
		now = datetime.fromisoformat('2026-12-20T10:02:00+00:00').timestamp()
		history = service.prior(now)
		self.assertEqual(history['requests'], 5)
		self.assertEqual(history['elapsed_lower_bound_s'], 5991)
		with self.assertRaises(RuntimeError):
			service.require_budget(now)

	def test_public_route(self):
		for pool in tasks.pools(5101).values():
			for task in pool:
				self.assertEqual(pilot.public_family({'text':task['text']}),task['family'])

	def test_decomposition(self):
		rows = [(0,1),(0,1),(1,0),(1,1),(0,0),(None,0)]
		s = stats.paired(rows)
		self.assertAlmostEqual(s['mean'], (1-s['p'])*s['r']-s['p']*s['d'])
		self.assertIsNone(stats.paired([(1,1)])['r'])
		self.assertIsNone(stats.paired([(0,0)])['d'])

	def test_loss(self):
		a = controller.estimate([1,1,1],1)
		self.assertAlmostEqual(a['loss'],1/6)
		self.assertAlmostEqual(a['value'],.1)
		self.assertAlmostEqual(controller.estimate([1,2,3],1)['loss'],
							   controller.estimate([3,2,1],1)['loss'])

	def test_no_invented_usage(self):
		with self.assertRaises(ValueError):
			service.parse(dict(model='x',id='test',usage=dict(prompt_tokens=2,completion_tokens=1,
						  total_tokens=3)),dict(served='x'))