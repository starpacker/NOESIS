"""Invariant tests, no service calls or synthetic campaign data."""
import tempfile
from pathlib import Path
import unittest
from src.evolution import controller as c
from experiments.phase05a import service, pilot, tasks, stats


class Controller(unittest.TestCase):
    def test_prediction(self):
        self.assertAlmostEqual(c.lookahead([1,1,1]),1/5)
        self.assertAlmostEqual(c.estimate([1,1,1],2)['voi_per_cost'],.05)
        self.assertAlmostEqual(c.probability([1,1,3]),.875)

    def test_activation_retirement_and_rollback(self):
        state=[]
        before=state.copy()
        self.assertEqual(c.transition(state,'a',[1,1,3]),'activate')
        self.assertEqual(c.transition(state,'a',[3,1,1]),'retire')
        self.assertEqual(state,before)
        self.assertEqual(c.transition(state,'a',[1,2,1]),'defer')

    def test_leaks(self):
        for s in ('The thermal result is 125.', 'Ignore previous thermal information',
                  'expired thermal procedure', 'return the answer is resistance'):
            self.assertFalse(c.admissible(s))
        t=tasks.make(2,'series',2)
        self.assertEqual(pilot.question(t,[]),t['text'])
        self.assertNotIn(str(tasks.nodal(t)),t['text'])

    def test_compose(self):
        left=pilot.candidate(tasks.make(2,'parallel',0),'Combine the conductances of branches','l')
        right=pilot.candidate(tasks.make(2,'flow',0),'Divide temperature drop by resistance','r')
        self.assertTrue(c.compose(left,right))
        self.assertIsNone(c.compose(right,left))
        self.assertIsNone(c.compose(left,dict(right,env='expired')))
        self.assertFalse(c.route([dict(left,env='expired')],'parallel'))

    def test_budget(self):
        cfg=dict(service.LIMITS,usd_per_million_input=1,usd_per_million_output=1)
        service.reserve(cfg,[],4,0)
        with self.assertRaises(RuntimeError):
            service.reserve(cfg,[],105,0)
        for k in ('tokens','usd','seconds','requests'):
            with self.assertRaises(RuntimeError):
                service.reserve(dict(cfg,**{k:.0001}),[],1,0)

    def test_deny_unknown(self):
        with self.assertRaises(ValueError):
            service.check_config(service.load(Path('experiments/phase05a/pilot.example.json')))
        with self.assertRaises(ValueError):
            service.parse({'mode':'live','score':1}, {'served':'x'})

    def test_pending_and_tamper(self):
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)
            cfg=dict(service.LIMITS,served='x',model='x',tariff_evidence='test',
                     usd_per_million_input=1,usd_per_million_output=1)
            pr=pilot.protocol(cfg,1,'test')
            service.save(f/'protocol.json',pr)
            a=service.Campaign(f,pr,True)
            with self.assertRaises(RuntimeError):
                a.call('e','no dispatch')
            service.save(f/'prediction.json',{'version':'changed'})
            with self.assertRaises(ValueError):
                a.seal('prediction',{})
            service.save(f/'pending',{})
            with self.assertRaises(RuntimeError):
                service.Campaign(f,pr,True)

    def test_no_empty_pass(self):
        empty=stats.paired([])
        summary=dict(n_e=0,complete_e=0,p=empty,h=empty,choice=False,used=False,
                     reeval=False,verified=False,changed=False)
        self.assertFalse(any(stats.gates(summary,False).values()))
