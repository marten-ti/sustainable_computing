"""Prespecified 1 Hz duration study. Reuse the earlier controller's quality checks."""
import csv
import hashlib
import json
import math
from pathlib import Path
import random
import statistics
import time
from types import SimpleNamespace
import numpy as np

from control import DATA, RUN, URLS, HERE, CLOCK, deployment, save_json, target
from campaign import Campaign, Halt, atomic
import study


class DurationCampaign(Campaign):
    def counter_identity(self, raw):
        keys = super().counter_identity(raw)
        a,b = [np.array(raw[name][0]['values'],dtype=float) for name in ('node_active','node_idle')]
        if not np.array_equal(a[:,0],b[:,0]):
            raise RuntimeError('Unsynchronized active and idle series')
        steps=np.diff(a[:,0])
        if (len(steps)<10 or max(steps)>2.1 or np.median(steps)<.99 or np.median(steps)>1.01
                or len(steps)<.95*(a[-1,0]-a[0,0])):
            raise RuntimeError('Insufficient native 1 Hz coverage')
        if np.any(np.diff(a[:,1]+b[:,1])<=0):
            raise RuntimeError('Stale or nonmonotone native package data')
        return keys

    def attempt(self,row,attempt,group,k=0):
        result=super().attempt(row,attempt,group,k)
        if result['status']!='ok':
            self.verify_state()
            if result['status']=='functional':
                if self.stage!='validation':
                    raise Halt('Functional failure outside validation')
                deployment.verify_shopping(self.args.host)
                self.event('functional_review',failed=row['id'],health_check='passed',replay=False)
        return result


def pair(name,block,condition,seconds,reverse):
    roles=['ref','cand']
    if reverse:
        roles.reverse()
    return [dict(id=name+'-'+role,block=block,condition=condition,role=role,
                 arm='A' if role=='ref' or condition=='sham' else 'B',seconds=seconds,group=name)
            for role in roles]


def plan():
    rng=random.Random(20261215)
    rows=[]
    for block in range(1,13):
        combo=[(level,j%2) for level,n in [('low',6),('high',4)] for j in range(n)]
        combo.extend([('sham',block%2),('mid',1-block%2)])
        rng.shuffle(combo)
        for i,(condition,reverse) in enumerate(combo,1):
            rows.extend(pair(f'b{block:02}-p{i:02}',block,condition,100,reverse))
    assert len({r['id'] for r in rows})==288
    return rows


def calibrate(c):
    rng=random.Random(20261216)
    c.stage='calibration'
    history=[]
    params={}
    def measure(label,k,count):
        directions=[0,1]*(count//2)
        rng.shuffle(directions)
        effects=[]
        for i,d in enumerate(directions,1):
            group=label+str(i)
            rows=pair(group,0,label,60,d)
            results=c.run_group(rows,group,k)
            if any(r['status']!='ok' for r in results.values()):
                raise Halt('Calibration pair failed after monitoring recovery')
            energies={r['role']:study.energy(results[r['id']]) for r in rows}
            effects.append(math.log(energies['cand']/energies['ref']))
        shift=math.expm1(statistics.mean(effects))
        history.append(dict(label=label,k=k,pair_effects=list(map(math.expm1,effects)),effect=shift))
        save_json(DATA/'calibration.json',history)
        c.event('calibration_step',**history[-1])
        return shift

    for level,goal,k in [('low',.04,150),('high',.06,225)]:
        options=[]
        for trial in range(1,4):
            observed=measure(f'{level}-tune{trial}-',k,2)
            options.append((abs(observed-goal),k))
            if abs(observed-goal)<=.0035:
                break
            ratio=goal/observed if observed>0 else 2
            k=min(4096,max(1,round(k*min(2,max(.5,ratio)))))
        params[level]=min(options)[1]
    confirmed={level:measure(level+'-confirm-',params[level],4) for level in ('low','high')}
    if not (0<confirmed['low']<.05<confirmed['high'] and params['low']<params['high']):
        raise Halt('Confirmed shifts do not straddle +5%')
    params.update(sham=0,mid=round((params['low']+params['high'])/2))
    save_json(DATA/'frozen.json',dict(k=params,confirmed=confirmed,threshold=.05,
              plan_sha256=hashlib.sha256((DATA/'plan.csv').read_bytes()).hexdigest(),epoch=time.time()))
    return params


def conduct():
    c=DurationCampaign(SimpleNamespace(run=RUN,stage='parity',**URLS))
    c.gate()
    c.pin_state()
    schedule=plan()
    resume=(RUN/'continue.json').exists()
    if resume:
        freeze=json.loads((DATA/'frozen.json').read_text())
        assert hashlib.sha256((DATA/'plan.csv').read_bytes()).hexdigest()==freeze['plan_sha256']
        assert study.read(DATA/'plan.csv')==[{k:str(v) for k,v in x.items()} for x in schedule]
        start=json.loads((RUN/'continue.json').read_text())['start_block']
    else:
        study.write(DATA/'plan.csv',schedule)
        start=1
    c.event('frozen_design',protocol_hash=hashlib.sha256((HERE/'PROTOCOL.md').read_bytes()).hexdigest())
    deployment.install(RUN)
    c.arm_control=deployment.ArmControl(RUN/'variant')
    time.sleep(40)
    c.expected_config=None
    c.pin_state()
    spot=dict(id='parity',block=0,condition='sham',role='ref',arm='A',seconds=20,group='parity')
    result=c.run_group([spot],'parity')['parity']
    assert result['status']=='ok'
    smoke=next(r for r in reversed([json.loads(s) for s in (DATA/'journal.jsonl').read_text().splitlines()])
               if r['event']=='run_end')
    assert smoke['failures']==0 and smoke['peak_cpu_fraction']<=.75 and smoke['p95_latency_ms']<100
    params=freeze['k'] if resume else calibrate(c)
    c.stage='validation'
    results={}
    c.export_all=results
    c.event('validation_started',k=params)
    try:
        for block in range(start,13):
            rows=[r for r in schedule if r['block']==block]
            if not c.fits(rows):
                c.event('deadline_stop',next_block=block)
                break
            assert target()['scrapeInterval']=='1s'
            for i in range(0,len(rows),2):
                first=rows[i]
                c.run_group(rows[i:i+2],first['group'],params[first['condition']],remaining=rows[i+2:])
                c.export('validation',schedule,results)
            c.event('complete_block',block=block)
            atomic(DATA/'progress.md',f'# Fixed 1 Hz duration study\n\n{block} blocks complete. '
                   f'{len(results)} of {len(schedule)} scheduled arms processed.\n')
    finally:
        c.export('validation',schedule,results)
        c.event('validation_finished',processed=len(results))
