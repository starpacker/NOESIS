import unittest
from experiments.phase05a import tasks, stats


class Validation(unittest.TestCase):
    def test_reference(self):
        self.assertEqual(tasks.validate(5101)['checked'],400)

    def test_split(self):
        data=tasks.pools(5101)
        self.assertEqual(len({t['id'] for g in data.values() for t in g}),60)
        self.assertEqual(data,tasks.pools(5101))
        self.assertEqual([sum(len(v) for k,v in data.items() if k[0]==p) for p in 'EPH'],[24,24,12])

    def test_bad(self):
        t=tasks.make(1,'units',1)
        self.assertIsNone(tasks.score(t,None))
        for s in ('nan','-inf','1 2',''):
            self.assertEqual(tasks.score(t,s),0)
        self.assertEqual(tasks.score(t,str(tasks.reduce_network(t))),1)

    def test_separate_evaluator(self):
        t=tasks.pools(5101)['H1'][0]
        self.assertEqual(tasks.heldout(5101,[(t['id'],None)]),[None])

    def test_missing(self):
        self.assertEqual(stats.paired([(None,1),(0,None)])['bounds'],[0,1])
        self.assertIsNone(stats.paired([])['mean'])
