"""Dry run only. No cluster, real counters or activation settings are accessed."""
import json
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'duration'))


def check_controller(t, archive=None):
    (t/'study').mkdir()
    (t/'collector/results').mkdir(parents=True)
    (t/'endpoints.json').write_text('{}')
    (t/'clock.json').write_text('{"deadline_monotonic": 1000000000000000}')
    with patch.object(sys,'argv',['test',str(t)]):
        import validity as w
        from campaign import Campaign
    (t/'study/PROTOCOL.md').write_bytes((w.BASE/'PROTOCOL.md').read_bytes())
    candidates=[dict(users=u,failures=0,peak_node_cpu_fraction=.4,p95_latency_ms=10) for u in (1,3,5)]
    (t/'collector/results/smoke_gate.json').write_text(json.dumps(dict(candidates=candidates,users_selected=5)))

    class Mock(Campaign):
        def __init__(self,args):
            self.stage='parity'
            self.collector=t/'collector'
            self.data=w.DATA
            self.attempt_elapsed={}
            self.export_all=None
            self.halt=None

        def pin_state(self):
            pass

        def attempt(self,row,attempt,group,k):
            rid=f"night1-{self.stage}-b{row['block']:03d}-{row['id']}-attempt1"
            p=t/'collector/results'/rid
            p.mkdir()
            (p/'run.json').write_text(json.dumps(dict(users=row['users'],requested_duration_s=row['seconds'])))
            assert k==(w.DOSE[row['condition']] if row['role']=='cand' else 0)
            self.event('run_end',status='ok',failures=0,peak_cpu_fraction=.2,p95_latency_ms=10)
            return dict(id=row['id'],status='ok',verified_arm=row['arm'],checkouts=100,package_j=50,wall_s=80)

    with patch.object(w,'DurationCampaign',Mock),patch.object(w.deployment,'install'), \
         patch.object(w.deployment,'ArmControl'),patch.object(w,'target',return_value={'scrapeInterval':'1s'}), \
         patch('time.sleep',lambda _:None):
        w.conduct()
    rows=w.study.read(w.DATA/'plan.csv')
    assert len(rows)==len(w.study.read(w.DATA/'calibration-results.csv'))==288
    assert len(list((t/'collector/results').glob('night1-*')))==290
    for u in (1,3):
        for kind in ('lower','upper','sham','anchor'):
            sample=[x for x in rows if int(x['users'])==u and x['kind']==kind]
            n=4 if kind in ('lower','upper') else 2
            assert len(sample)==n*12 and sum(x['role']=='ref' for x in sample[::n])==6
            for b in range(1,13):
                g=[r for r in sample if int(r['block'])==b]
                assert len(g)==n and ''.join(x['role'][0] for x in g) in ('rccr','crrc','rc','cr')
                assert all(x['seconds']=='60' for x in g)
    if archive is not None:
        for f in ('plan.csv','PROTOCOL.md'):
            assert (w.DATA/f).read_bytes()==(archive/'study'/f).read_bytes()
    print((w.DATA/'progress.md').read_text())


def test_controller(tmp_path):
    check_controller(tmp_path)


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as tmp:
        check_controller(Path(tmp),Path(sys.argv[1]) if len(sys.argv)>1 else None)
