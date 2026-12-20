import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from experiments.phase04r import pilot as p


class Pilot(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name)/'mock'
        self.c = p.example()
        self.plan = p.init(self.out, self.c, 4101, 'mock')

    def test_design(self):
        self.assertEqual(len(self.plan), 360)
        self.assertEqual(sum(len(b['arms']) for b in self.plan), 1512)
        self.assertEqual(len({b['task_id'] for b in self.plan}), 120)
        self.assertTrue(all(abs(b['deviation'])<=.1 for b in self.plan))
        self.assertNotIn('answer', (self.out/'manifest.jsonl').read_text())
        with self.assertRaises(FileExistsError):
            p.init(self.out,self.c,4101,'mock')
        (self.out/'skills.json').write_text('[]')
        with self.assertRaises(ValueError):
            p.check(self.out)

    def test_transport(self):
        for code in (429,404,401,500):
            self.assertEqual(p.decode(code,{},'v')[0],str(code))
        for error in ('timeout','network'):
            self.assertEqual(p.decode(error,{},'v')[0],error)
        obj = dict(model='v',choices=[dict(finish_reason='length')])
        self.assertEqual(p.decode(200,obj,'v')[0],'truncated')
        self.assertEqual(p.decode(200,obj,'new')[0],'drift')
        self.assertIsNone(p.usage({},self.c)[0])
        self.assertTrue(p.blockers(self.c))

    @patch('requests.post',side_effect=AssertionError('network'))
    def test_resume(self,post):
        p.collect(self.out,'range')
        p.collect(self.out,'range')
        events = p.readlog(self.out)
        self.assertEqual(len(events),360)
        pairs=p.pair(self.plan,events)
        self.assertEqual(sum(not r['missing'] for r in pairs),144)
        no_b=p.pair(self.plan,[e for e in events if e['arm']!='B'])
        self.assertTrue(all(r['missing'] for r in no_b))
        with self.assertRaises(ValueError):
            p.pair(self.plan,events+events[:1])
        post.assert_not_called()

    def test_budget(self):
        self.c['caps']['requests']=4
        self.assertFalse(p.fits(self.c,[],5))
        self.assertFalse(p.fits(self.c,[dict(input=None)],1))

    def test_load_balance_and_retries_and_cli_reject(self):
        from experiments.phase04r import cli
        counts={}
        for b in self.plan:
            if b['model_version']==self.c['models'][0]['version']:
                counts[b['generator'],b['match']]=counts.get((b['generator'],b['match']),0)+1
        for g in ('P1','P2','P3','A1','A2','A3'):
            self.assertEqual((counts[g,'S1'],counts[g,'S2']),(10,10))
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/'blocked'
            p.init(out,self.c,4101,'blocked')
            with self.assertRaises(ValueError):
                p.collect(out,'range')
            p.write(out/'checks.json',dict(freeze=True,node=True,python=True))
            cli.replay(out,out)
            gate=p.load(out/'gate.json')
            self.assertEqual(gate['software_status'],'PASS')
            self.assertEqual(gate['live_status'],'BLOCKED')
            self.assertEqual(gate['next_action'],'BLOCKED')
            self.assertFalse(gate['eligible_for_review_02'])
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/'partial'
            c=p.example()
            c['caps']['requests']=25
            p.init(out,c,4101,'mock')
            msg=p.collect(out,'range')
            self.assertIn('INCOMPLETE',msg)
            self.assertLessEqual(len(p.readlog(out)),25)
            p.write(out/'checks.json',dict(freeze=True,node=True,python=True))
            cli.replay(out,out)
            cli.verify(out)
            self.assertEqual(p.load(out/'costs.json')['requests'],len(p.readlog(out)))
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/'retry'
            plan=p.init(out,self.c,4101,'mock')
            b=plan[0]
            a=b['arms'][0]
            base_id=b['block_id']+':'+a
            e1=dict(run_id=b['run_id'],block_id=b['block_id'],task_id=b['task_id'],generator=b['generator'],
                    difficulty=b['difficulty'],model_version=b['model_version'],family=b['family'],alias=b['alias'],
                    mode='mock',attempt_id=base_id,parent_id=None,retry=0,order=0,arm=a,seed=b['repeat_seed' if a=='Bp' else 'seed'],
                    skill_id=b['generator']+a if a in ('S1','S2') else None,prompt_hash=b['hashes'][a],
                    response_hash='x',served=None,status='429',parsed=None,score=None,missing_reason='429',
                    finish_reason=None,input=0,cached=0,output=0,reasoning=None,microUSD=0,startMs=1,endMs=2,cpuMs=1)
            e2=dict(e1,attempt_id=base_id+':r1',parent_id=base_id,retry=1,served=b['model_version'],status='complete',
                    parsed='ok',score=1,missing_reason=None,finish_reason='stop',input=10,output=2,microUSD=32,startMs=3,endMs=4)
            rows=p.pair(plan,[e1,e2])
            self.assertTrue(any(r['block_id']==b['block_id'] and (r['B']==1 if a=='B' else True) for r in rows))
            with self.assertRaises(ValueError):
                p.pair(plan,[e2])
            with self.assertRaises(ValueError):
                p.safe(self.c,[dict(e1,status='404')])
            with self.assertRaises(ValueError):
                p.safe(self.c,[dict(e1,input=None,output=None,microUSD=None)])
            with self.assertRaises(ValueError):
                p.safe(self.c,[e1,dict(e1,attempt_id='2'),dict(e1,attempt_id='3')])
            # Also verify estimate / dry-run does zero network calls and rejects live without blockers cleared
            est=cli.estimate(self.c)
            self.assertEqual(est['authorized_blocks'],0)
            self.assertTrue(est['missing'])
            with self.assertRaises(ValueError):
                p.init(Path(tmp)/'live_fail',self.c,4101,'live')