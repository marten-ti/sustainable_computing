"""Audit the sealed schedule from raw measurements. Use the original measurement clock."""
import csv
from collections import Counter
from datetime import datetime
import hashlib
import json
import math
from pathlib import Path
import statistics as st
import sys
import numpy as np
from scipy.stats import spearmanr, pearsonr
from schedule import DOSE, plans, gate, requires_repeat
from inference import interval, pct, estimate, adjacent

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'duration'))
from analyze import DATA, ROOT, extract, read, write, direct, energy


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path):
    return json.loads(path.read_text())


def store(name,obj):
    (DATA/name).write_text(json.dumps(obj,indent=2,allow_nan=False)+'\n')


def check_records():
    cfg=load(DATA/'frozen.json')
    assert cfg['protocol_sha256']==sha(HERE/'PROTOCOL.md')==sha(DATA/'PROTOCOL.md')
    assert cfg['inference_sha256']==sha(HERE.parent/'validity/inference.py')
    assert cfg['k']==DOSE
    plan=plans()
    for name,value in cfg['hashes'].items():
        assert value==sha(HERE/name)==sha(DATA/name)
    log=[json.loads(line) for line in (DATA/'journal.jsonl').read_text().splitlines()]
    assert all(a['monotonic']<b['monotonic'] for a,b in zip(log,log[1:]))
    starts={e['run_id']:e for e in log if e['event']=='run_start'}
    ends=[e for e in log if e['event']=='run_end']
    assert list(starts)==[e['run_id'] for e in ends]
    assert set(starts)=={p.name for p in (ROOT/'collector/results').glob('night1-*')}
    assert all(e['attempt']==1 and starts[e['run_id']]['row']==e['row'] for e in ends)
    assert cfg['frozen_epoch']<min(e['epoch'] for e in starts.values())
    results={}
    for stage,rows in plan.items():
        assert read(stage+'-plan.csv')==[{k:str(v) for k,v in x.items()} for x in rows]
        results[stage]={r['id']:r for r in read(stage+'-results.csv')}
        assert list(results[stage])==[r['id'] for r in rows]
        observed=[e for e in ends if e['stage']==stage]
        taken={e['row']['id'] for e in observed}
        assert [e['row'] for e in observed]==[r for r in rows if r['id'] in taken]
        for e in observed:
            r=e['row']
            rec=results[stage][r['id']]
            assert rec['status']==e['status'] and e['k']==(DOSE[r['condition']] if r['role']=='cand' else 0)
            if e['status']=='ok':
                assert float(rec['package_j'])==e['package_j'] and int(rec['checkouts'])==e['checkouts']
        assert all(r['status']=='not_run' for key,r in results[stage].items() if key not in taken)
    completed={s:[e['block'] for e in log if e['event']=='complete_block' and e['stage']==s]
               for s in ('calibration','validation')}
    frozen=load(DATA/'gate.json')
    [entry]=[e for e in log if e['event']=='gate_final']
    assert sha(DATA/'gate.json')==entry['sha256']
    assert frozen['input_sha256']==sha(DATA/'calibration-results.csv')
    assert frozen['completed']==completed['calibration']
    recalculated=gate(plan['calibration'],results['calibration'],completed['calibration'])
    assert json.loads(json.dumps(recalculated['controls']))==frozen['controls']
    assert recalculated['passed']==frozen['passed']==entry['passed']
    assert all(e['epoch']<entry['epoch'] for e in ends if e['stage']=='calibration')
    assert all(entry['passed'] and e['epoch']>entry['epoch'] for e in starts.values() if e['stage']=='validation')
    choices={e['group']:e for e in log if e['event']=='repeat_choice'}
    vs=plan['validation']
    for i in range(0,len(vs),4):
        g=vs[i:i+4]
        if g[0]['group'] in choices:
            repeat=requires_repeat(g[:2],results['validation'])
            choice=choices[g[0]['group']]
            assert repeat==choice['required'] and bool(g[0]['audit'])==choice['audit']
            assert all((results['validation'][r['id']]['status']!='not_run')==(repeat or choice['audit']) for r in g[2:])
        else:
            assert all(results['validation'][r['id']]['status']=='not_run' for r in g)
    return log,plan,completed,frozen,results


def maintenance():
    episodes=[]
    for r in read('prometheus-events.csv'):
        ts=datetime.fromisoformat(r['utc']).timestamp()
        if r['message']=='write block started':
            episodes.append(dict(start=ts,stop=ts,compactions=0))
        if episodes and 0<=ts-episodes[-1]['start']<60:
            episodes[-1]['stop']=ts
            episodes[-1]['compactions']+=int(r['message']=='compact blocks')
    return episodes


def measurements(log,rapl):
    loads={e['run_id']:e for e in log if e['event']=='load_start'}
    starts={e['run_id']:e for e in log if e['event']=='run_start'}
    arms=[]
    attempts=[]
    episodes=maintenance()
    for e in (x for x in log if x['event']=='run_end'):
        rid=e['run_id']
        r=e['row']
        folder=ROOT/'collector/results'/rid
        run=load(folder/'run.json') if (folder/'run.json').exists() else {}
        attempts.append(dict(id=r['id'],run_id=rid,stage=e['stage'],status=e['status'],reason=e['reason'],
                requests=run.get('requests'),failures=run.get('failures'),wall_s=e['wall_seconds'],
                package_j=energy(*rapl,starts[rid]['epoch'],e['epoch'])))
        if e['status']!='ok':
            continue
        meta=load(folder/'summary.json')
        assert all(meta[k]==v for k,v in run.items())
        assert (r['users'],r['seconds'],15,20261119)==(meta['users'],meta['requested_duration_s'],
            meta['warmup_seconds'],meta['seed'])
        assert meta['locust_exit_code']==meta['failures']==0
        assert meta['guard_end_epoch']>=meta['end_epoch_target']+10.9
        assert abs(meta['actual_duration_s']-r['seconds'])<.5
        a,b=loads[rid]['activation'],e['post_activation']
        assert a['pid']==b['pid'] and a['k']==b['k']==e['k']
        assert a['token']==b['token'] and not b['expired'] and r['arm']==e['verified_arm']
        assert a['sampled_ns']<=meta['start_epoch']*1e9<meta['guard_end_epoch']*1e9<=b['sampled_ns']<a['expires_ns']
        assert a['expires_ns']==b['expires_ns'] and b['calls']-a['calls']>=e['checkouts']
        assert b['ops']-a['ops']==(b['calls']-a['calls'])*e['k'] and a['digest']!=b['digest']
        with (folder/'measured_stats.csv').open() as f:
            counts={x['operation']:int(x['requests']) for x in csv.DictReader(f)}
        total=counts.pop('Aggregated')
        assert set(counts)=={'home','product','add_to_cart','cart','checkout'}
        assert sum(counts.values())==total==e['requests'] and counts['checkout']==e['checkouts']
        raw=extract(e,rapl)[-1]
        assert raw['seconds']==r['seconds']
        start=raw['start_epoch']
        stop=start+raw['seconds']
        metrics=load(folder/'prometheus_raw.json')['metrics']
        [pod]=[x for x in metrics['namespace_power']
               if x['metric'].get('pod_name')=='prometheus-prometheus-kube-prometheus-prometheus-0']
        watts=[float(v) for t,v in pod['values'] if start<=t<stop]
        overlap=[(max(0,min(stop,x['stop'])-max(start,x['start'])),x) for x in episodes]
        raw.update(group=r['group'],p95_ms=e['p95_latency_ms'],generator_cpu_s=e['generator_cpu_s'],
            temp_c=e['temperature']['coretemp/temp1_input'],peak_cpu=e['peak_cpu_fraction'],
            requests=e['requests'],mix_range=max(counts.values())-min(counts.values()),
            journey_delta=meta['completed_journeys']-raw['checkouts'],
            direct_delta_pct=100*(raw['direct_j']/raw['package_j']-1),
            monitor_w=st.mean(watts),overlap_s=sum(t for t,x in overlap),
            compactions=sum(x['compactions'] for t,x in overlap if t>0))
        arms.append(raw)
    write('arms.csv',arms)
    write('attempts.csv',attempts)
    return {r['id']:r for r in arms}


METRICS={'effect':'j_per_checkout','meter':'direct_j_per_checkout','power':'package_w','rate':'throughput'}


def pair_data(log,plan,completed,arms,rapl):
    starts={e['group']:e for e in log if e['event']=='group_start'}
    ends={e['group']:e for e in log if e['event']=='group_end'}
    assert set(starts)==set(ends)
    pairs=[]
    for stage,rows in plan.items():
        for r,s in zip(rows[::2],rows[1::2],strict=True):
            group=r['group']
            assert group==s['group'] and {r['role'],s['role']}=={'ref','cand'}
            ok=r['id'] in arms and s['id'] in arms
            record={k:r[k] for k in ('group','block','condition','seconds','matched','audit','pair_no','slot','position')}
            record.update(stage=stage,first=r['role'],attempted=int(group in starts),valid=int(ok),
                complete=int(r['block'] in completed.get(stage,[])),wall_s=None,package_j=None)
            if group in starts:
                a,b=starts[group],ends[group]
                assert a['ids']==[r['id'],s['id']]
                assert abs((b['monotonic']-a['monotonic'])-(b['epoch']-a['epoch']))<.5
                record.update(wall_s=b['monotonic']-a['monotonic'],package_j=energy(*rapl,a['epoch'],b['epoch']))
            for name,col in METRICS.items():
                record[name]=math.log(arms[group+'-cand'][col]/arms[group+'-ref'][col]) if ok else None
            if ok:
                assert math.isclose(record['effect'],record['power']-record['rate'],abs_tol=1e-10)
            pairs.append(record)
    write('pairs.csv',pairs)
    return pairs

def calibration(pairs,frozen):
    groups,stats,checks,influence=[],[],[],[]
    for k in DOSE:
        for b in range(1,13):
            sub=[r for r in pairs if r['stage']=='calibration' and r['block']==b and r['condition']==k]
            ok=all(r['valid'] and r['complete'] for r in sub)
            row=dict(block=b,condition=k,k=DOSE[k],first=sub[0]['first'],eligible=int(ok))
            for col in METRICS:
                row[col]=st.mean(r[col] for r in sub) if ok else None
            groups.append(row)
        values=[r for r in groups if r['eligible'] and r['condition']==k]
        x={r['block']:r['effect'] for r in values}
        alt={r['block']:r['meter'] for r in values}
        if k in ('lower','upper'):
            for method,data,minimum in [('primary',x,10),('direct',alt,10),('adjacent',adjacent(x),5)]:
                result=estimate(data,k,minimum)
                if method=='primary':
                    for field,value in result.items():
                        seen=frozen['controls'][k][field]
                        assert (seen is None and not math.isfinite(value)) or math.isclose(value,seen,abs_tol=1e-6)
                stats.append(dict(condition=k,k=DOSE[k],method=method,**result))
        if len(values)<2:
            continue
        def effect(col,group=values):
            return pct(st.mean(r[col] for r in group)) if group else None
        a,b=interval(list(x.values()))
        lag=[(x[i],x[i+1]) for i in x if i+1 in x]
        checks.append(dict(condition=k,n=len(values),change_pct=effect('effect'),lo_pct=pct(a),hi_pct=pct(b),
            power_pct=effect('power'),throughput_pct=effect('rate'),sd_log_pp=100*st.stdev(x.values()),
            above=sum(r['effect']>math.log1p(.05) for r in values),
            ref_first_pct=effect('effect',[r for r in values if r['first']=='ref']),
            cand_first_pct=effect('effect',[r for r in values if r['first']=='cand']),
            lag1=pearsonr(*zip(*lag)).statistic if len(lag)>2 else None,
            time_rho=spearmanr(list(x),list(x.values())).statistic))
        for i in x:
            influence.append(dict(condition=k,omitted=i,change_pct=pct(st.mean(x[j] for j in x if j!=i))))
    write('calibration-blocks.csv',groups)
    write('estimates.csv',stats)
    write('diagnostics.csv',checks)
    write('leave-one-out.csv',influence)


def probes(pairs,arms):
    rows,events,summary=[],[],[]
    for b in range(1,5):
        triple=[r for r in pairs if r['stage']=='probe' and r['block']==b]
        assert [x['matched'] for x in triple]==[1,2,3]
        for p in triple:
            role=p['first'] if p['position']==1 else ('cand' if p['first']=='ref' else 'ref')
            row=dict(event=b,slot=p['matched'],scheduled=p['slot'],target=role,position=p['position'],
                attempted=p['attempted'],valid=p['valid'],offset_s=None,overlap_s=None,compactions=None,
                partner_overlap_s=None,target_w=None,partner_w=None,assigned_change_pct=None,alert=None)
            if p['valid']:
                t=arms[p['group']+'-'+role]
                other=arms[p['group']+('-ref' if role=='cand' else '-cand')]
                row.update(offset_s=t['start_epoch']-p['slot'],overlap_s=t['overlap_s'],compactions=t['compactions'],
                    partner_overlap_s=other['overlap_s'],target_w=t['monitor_w'],partner_w=other['monitor_w'],
                    assigned_change_pct=pct(p['effect']),alert=int(p['effect']>math.log1p(.05)))
            for key in METRICS:
                row[key]=p[key]*(1 if role=='cand' else -1) if p['valid'] else None
            rows.append(row)
        pre,center,post=rows[-3:]
        if all(r['valid'] for r in (pre,center,post)):
            z=dict(event=b,scheduled=center['scheduled'],target=role,overlap_s=center['overlap_s'],
                   compactions=center['compactions'],raw_target_pct=pct(center['effect']),
                   flanks_pct=pct((pre['effect']+post['effect'])/2))
            for key in METRICS:
                z[key]=center[key]-(pre[key]+post[key])/2
                z[key+'_pct']=pct(z[key])
            events.append(z)
    if events:
        for key in METRICS:
            x=[r[key] for r in events]
            lo,hi=interval(x)
            summary.append(dict(metric=key,n=len(x),positive=sum(v>0 for v in x),
                       change_pct=pct(st.mean(x)),lo_pct=pct(lo),hi_pct=pct(hi)))
    write('probe-pairs.csv',rows)
    write('probe-contrasts.csv',events)
    write('probe-summary.csv',summary)


def overview(log,arms,pairs,rapl):
    ts,joules=rapl
    assert np.all(np.diff(joules)>=0)
    raw=read('rapl.csv')
    rows=list(arms.values())
    start=[e for e in log if e['event']=='group_start']
    end=[e for e in log if e['event']=='group_end']
    costs=[]
    def add(label,value,duration,n):
        costs.append(dict(scope=label,wall_s=duration,package_j=value,groups=n))
    def section(tag,lo,hi):
        add(tag,energy(*rapl,lo,hi),hi-lo,0)
    section('setup_smoke',ts[0],start[0]['epoch'])
    section('parity',start[0]['epoch'],end[0]['epoch'])
    for stage in ('calibration','probe','validation'):
        sub=[r for r in pairs if r['stage']==stage and r['attempted']]
        add(stage,sum(r['package_j'] for r in sub),sum(r['wall_s'] for r in sub),len(sub))
    waits=[e for e in log if e['event']=='probe_wait']
    add('scheduled_wait',sum(energy(ts,joules,e['epoch'],e['epoch']+e['wait']) for e in waits),
        sum(e['wait'] for e in waits),len(waits))
    section('recovery',end[-1]['epoch'],ts[-1])
    add('other_gaps',joules[-1]-sum(r['package_j'] for r in costs),
        ts[-1]-ts[0]-sum(r['wall_s'] for r in costs),0)
    add('total',joules[-1],ts[-1]-ts[0],len(start))
    write('costs.csv',costs)
    report=dict(max_gap_s=max(x['max_gap_s'] for x in rows),max_rapl_gap_s=max(np.diff(ts)),
        wraps=sum(int(b['energy_uj'])<int(a['energy_uj']) for a,b in zip(raw,raw[1:])),
        throttles=int(raw[-1]['throttles'])-int(raw[0]['throttles']),
        max_temperature_c=max(float(x['temp_c']) for x in raw),
        peak_cpu=max(r['peak_cpu'] for r in rows),valid_arms=len(rows),
        above_smoke_ceiling=sum(r['peak_cpu']>.75 for r in rows),
        journey_mismatches=sum(a['journey_delta']!=0 for a in rows),
        median_abs_delta_pct=st.median(abs(a['direct_delta_pct']) for a in rows),
        max_abs_delta_pct=max(abs(a['direct_delta_pct']) for a in rows))
    store('quality.json',report)
    references=[]
    for stage,d in [('calibration',60),('probe',60),('validation',30),('validation',45)]:
        sub=[r for r in rows if r['stage']==stage and r['seconds']==d]
        ref=[r for r in sub if r['role']=='ref' and (stage!='validation' or r['group'].endswith('-p1'))]
        x=[r['j_per_checkout'] for r in ref]
        if len(x)<2:
            continue
        references.append(dict(stage=stage,seconds=d,n=len(x),j_unit=st.mean(x),cv_pct=100*st.stdev(x)/st.mean(x),
            w=st.mean(a['package_w'] for a in ref),throughput=st.mean(a['throughput'] for a in ref),
            time_rho=spearmanr(range(len(x)),x).statistic,temp_rho=spearmanr([a['temp_c'] for a in ref],x).statistic,
            arms=len(sub),requests=sum(r['requests'] for r in sub),checkouts=sum(r['checkouts'] for r in sub)))
    write('reference.csv',references)
    return costs,references


if __name__=='__main__':
    log,plan,completed,frozen,results=check_records()
    rapl=direct()
    arms=measurements(log,rapl)
    pairs=pair_data(log,plan,completed,arms,rapl)
    calibration(pairs,frozen)
    probes(pairs,arms)
    costs,refs=overview(log,arms,pairs,rapl)
    if frozen['passed'] and any(p['stage']=='validation' and p['attempted'] for p in pairs):
        from reliability import evaluate
        evaluate(pairs,results['validation'],frozen,costs,refs)
    print('Gate and schedule audited',frozen['passed'],completed,Counter(x['stage'] for x in arms.values()))
