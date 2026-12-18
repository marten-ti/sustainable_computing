"""Offline schedules, gate boundary checks, and mock execution under both outcomes."""
import json
from pathlib import Path
import tempfile
from unittest.mock import patch
from collections import Counter
import sys
import unittest
from schedule import DOSE, plans, gate, log_pair

BASE=Path(__file__).resolve().parent
sys.path.insert(0,str(BASE.parent/'duration'))


class Replication(unittest.TestCase):
    def test_plan(self):
        p=plans()
        a=p['calibration']
        self.assertEqual(len(a),144)
        for k in DOSE:
            x=[r for r in a if r['condition']==k and r['pair_no']==1]
            self.assertEqual(sum(r['role']=='ref' for r in x[::2]),6)
        probe=p['probe']
        self.assertEqual(len(probe),24)
        self.assertEqual(len(set((r['position'],r['role']) for r in probe[::6])),4)
        v=p['validation']
        for i in range(0,len(v),8):
            group=v[i:i+8]
            self.assertEqual(len({(r['condition'],r['matched'],r['audit']) for r in group}),1)
            self.assertEqual({r['seconds'] for r in group},{30,45})
            self.assertEqual(group[0]['role'],group[4]['role'])
            self.assertNotEqual(group[0]['role'],group[2]['role'])
        self.assertEqual(Counter(x['condition'] for x in v[::8] if x['audit']),
                         dict(lower=2,upper=2,sham=2))

    def test_gate(self):
        p=plans()['calibration']
        def results(d):
            return {r['id']:dict(status='ok',checkouts=100,verified_arm=r['arm'],
                    package_j=100+(d.get(r['condition'],0) if r['role']=='cand' else 0)) for r in p}
        good=results(dict(lower=4,upper=6))
        self.assertTrue(gate(p,good,range(1,11))['passed'])
        self.assertFalse(gate(p,good,range(1,10))['passed'])
        self.assertFalse(gate(p,results(dict(lower=4,upper=5.4)),range(1,13))['passed'])
        self.assertFalse(gate(p,results(dict(lower=4.6,upper=6)),range(1,13))['passed'])
        self.assertFalse(gate(p,{},range(1,13))['passed'])
        for r in p:
            if r['condition']=='lower' and r['block']==2:
                good[r['id']]['status']='infrastructure'
        self.assertFalse(gate(p,good,range(1,11))['passed'])

    def test_controller(self):
        with tempfile.TemporaryDirectory() as tmp:
            t=Path(tmp)
            (t/'clock.json').write_text('{"deadline_monotonic": 1000000000000}')
            (t/'endpoints.json').write_text('{}')
            with patch.object(sys,'argv',['test',tmp]):
                import replication as module
                from campaign import Campaign
            for qualified in (False,True):
                d=t/str(qualified)
                (d/'study').mkdir(parents=True)
                (d/'study/PROTOCOL.md').write_bytes((BASE/'PROTOCOL.md').read_bytes())
                (d/'collector/results').mkdir(parents=True)
                (d/'collector/results/smoke_gate.json').write_text(json.dumps(dict(users_selected=3,
                     candidates=[dict(users=u,failures=0,peak_node_cpu_fraction=.4,p95_latency_ms=10)
                                 for u in (1,3,5)])))
                class Mock(Campaign):
                    def __init__(self,args):
                        self.stage='parity'
                        self.collector=d/'collector'
                        self.data=d/'study'
                        self.attempt_elapsed={}
                        self.export_all=None
                        self.halt=None
                    def pin_state(self): pass
                    def verify_state(self): pass
                    def attempt(self,row,attempt,group,k):
                        if self.stage=='validation':
                            assert qualified and json.loads((self.data/'gate.json').read_text())['passed']
                        rid=f"night1-{self.stage}-b{row['block']:03d}-{row['id']}-attempt1"
                        path=self.collector/'results'/rid
                        path.mkdir()
                        (path/'run.json').write_text(json.dumps(dict(users=3,requested_duration_s=row['seconds'])))
                        assert k==(DOSE[row['condition']] if row['role']=='cand' else 0)
                        energy=100+{0:0,136:4,176:5,203:6 if qualified else 5.2}[k]
                        self.event('run_end',status='ok',failures=0,peak_cpu_fraction=.2,p95_latency_ms=10)
                        return dict(id=row['id'],status='ok',verified_arm=row['arm'],checkouts=100,package_j=energy,wall_s=80)
                with patch.object(module,'DurationCampaign',Mock),patch.object(module,'DATA',d/'study'), \
                     patch.object(module,'RUN',d),patch('workload.DATA',d/'study'), \
                     patch.object(module.deployment,'install'),patch.object(module.deployment,'ArmControl'), \
                     patch.object(module,'target',return_value={'scrapeInterval':'1s'}),patch('time.sleep',lambda s:None):
                    module.conduct()
                saved=json.loads((d/'study/gate.json').read_text())
                self.assertEqual(saved['passed'],qualified)
                self.assertEqual(len(list((d/'collector/results').glob('night1-probe-*'))),24)
                self.assertEqual(len(list((d/'collector/results').glob('night1-validation-*'))),184 if qualified else 0)


if __name__=='__main__':
    unittest.main()
