"""Audit the local 1 Hz campaign after collection, including interrupted arms."""
import csv
import hashlib
import json
import math
from pathlib import Path
import sys
import urllib.parse
import urllib.request
import numpy as np
from analyze import DATA, ROOT, direct, energy, read, write


def retrospective(folder):
    # The stock collector quits before the Prometheus export on functional errors.
    # Record the recovered data separately and never turn a failed arm into a pass.
    path=folder/'prometheus-retrospective.json'
    if path.exists():
        return
    import time
    sys.path.insert(0,str(ROOT/'collector/research'))
    import experiment
    meta=json.loads((folder/'run.json').read_text())
    hi=meta['guard_end_epoch']+1
    window=math.ceil(hi-meta['warmup_start_epoch']+15)
    base=json.loads((ROOT/'endpoints.json').read_text())['prometheus']
    raw={name:experiment.json_get(base+'/api/v1/query?'+urllib.parse.urlencode(
             dict(query=f'{expr}[{window}s]',time=hi)))['data']['result'] for name,expr in experiment.METRICS.items()}
    assert len(raw['node_active'][0]['values'])>=.95*(meta['end_epoch_target']-meta['start_epoch'])
    experiment.write_json(path,dict(fetched_epoch=time.time(),query_epoch=hi,metrics=raw,
         excluded='functional failure'))


def audit():
    events=list(map(json.loads,(DATA/'journal.jsonl').read_text().splitlines()))
    cfg=json.loads((DATA/'frozen.json').read_text())
    assert cfg['plan_sha256']==hashlib.sha256((DATA/'plan.csv').read_bytes()).hexdigest()
    plan={r['id']:r for r in read('plan.csv')}
    starts={x['run_id']:x for x in events if x['event']=='run_start'}
    launches={x['run_id']:x for x in events if x['event']=='load_start'}
    finished=[r for r in events if r['event']=='run_end']
    rapl=direct()
    attempts=[]
    for r in finished:
        rid=r['run_id']
        row=r['row']
        begin=starts[rid]['epoch']
        if r['stage']=='validation':
            assert all(str(val)==plan[row['id']][key] for key,val in row.items())
            assert r['k']==(cfg['k'][row['condition']] if row['role']=='cand' else 0)
        folder=ROOT/'collector/results'/rid
        m=json.loads((folder/'run.json').read_text()) if (folder/'run.json').exists() else {}
        if r['status']=='functional' and '--recover' in sys.argv:
            retrospective(folder)
        if r['status']=='ok':
            before=launches[rid]['activation']
            after=r['post_activation']
            assert before['token']==after['token'] and not after['expired']
            assert (after['ops']-before['ops'])==(after['calls']-before['calls'])*r['k']
            assert r['verified_arm']==row['arm']
        attempts.append(dict(id=row['id'],stage=r['stage'],run_id=rid,block=row['block'],
            condition=row['condition'],role=row['role'],status=r['status'],k=r['k'],attempt=r['attempt'],
            reason=r['reason'],requests=m.get('requests'),failures=m.get('failures'),
            p95_ms=m.get('p95_latency_ms'),checkouts=r.get('checkouts'),wall_s=r['wall_seconds'],
            package_j_full=energy(*rapl,begin,r['epoch']),package_j_window=r.get('package_j'),
            app_j_window=r.get('app_j'),generator_cpu_s=r.get('generator_cpu_s'),peak_cpu=r.get('peak_cpu_fraction'),
            temp_c=r['temperature'].get('coretemp/temp1_input'),raw_dir='collector/results/'+rid))
    write('attempts.csv',attempts)
    print('Attempts verified',len(attempts))
    periods=[]
    for stage in ('parity','calibration','validation'):
        sample=[r for r in finished if r['stage']==stage]
        if sample:
            a=starts[sample[0]['run_id']]['epoch']
            b=sample[-1]['epoch']
            periods.append(dict(stage=stage,start_epoch=a,end_epoch=b,wall_s=b-a,package_j=energy(*rapl,a,b)))
    write('periods.csv',periods)
    print('RAPL start, end, maximum gap',rapl[0][0],rapl[0][-1],max(np.diff(rapl[0])))
    assert json.loads((DATA/'restoration.json').read_text())['synthetic_checkout_healthy']
    assert json.loads((DATA/'monitor-restored.json').read_text())['spec_equal']


if __name__=='__main__':
    audit()
