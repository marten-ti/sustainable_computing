"""Reproduce the within-SUT transfer study offline from RUN/study + RUN/collector/results."""
import csv
import hashlib
import itertools
import json
import math
from pathlib import Path
import statistics as st
import sys
import numpy as np
from scipy.stats import t, spearmanr

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'duration'))
from analyze import DATA, ROOT, direct, energy, exact, extract, read, write
from audit import audit
from advisor import score

POLICIES=('single','always','conditional')
LEVELS=('sham','low','high')
CELLS=((1,30),(1,45),(3,30),(3,45))
ALERT=math.log1p(.05)
REPEAT=math.log1p(.04)


def pct(log):
    return 100*math.expm1(log)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def group_rows(rows,**filters):
    return [r for r in rows if all(r[k]==v for k,v in filters.items())]


def read_runs():
    audit()
    events=[json.loads(line) for line in (DATA/'journal.jsonl').read_text().splitlines()]
    cfg=json.loads((DATA/'frozen.json').read_text())
    assert sha(DATA/'PROTOCOL.md')==cfg['protocol_sha256']
    assert sha(DATA/'characterization-plan.csv')==cfg['calibration_sha256']
    plans=read('characterization-plan.csv')+read('plan.csv')
    planned={r['id']:r for r in plans}
    complete={r['block'] for r in events if r['event']=='complete_block'}
    starts={e['group']:e for e in events if e['event']=='group_start'}
    ends={e['group']:e for e in events if e['event']=='group_end'}
    results={r['id']:r for stage in ['calibration','validation'] for r in read(stage+'-results.csv')}
    assert set(planned)==set(results)
    rapl=direct()
    measures=[]
    seen=set()
    for e in events:
        if e['event']!='run_end':
            continue
        r=e['row']
        key=r['id']
        assert key not in seen
        seen.add(key)
        if e['stage']!='parity':
            assert {k:str(v) for k,v in r.items()}==planned[key]
            assert e['status']==results[key]['status']
            assert e['k']==(cfg['k'][r['condition']] if r['role']=='cand' else 0)
        if e['status']!='ok':
            continue
        folder=ROOT/'collector/results'/e['run_id']
        meta=json.loads((folder/'run.json').read_text())
        assert (r['users'],r['seconds'],15,20261119)==(meta['users'],meta['requested_duration_s'],
                                               meta['warmup_seconds'],meta['seed'])
        assert meta['guard_end_epoch']>=meta['end_epoch_target']+10.9
        assert abs(meta['actual_duration_s']-r['seconds'])<.5
        raw=extract(e,rapl)[-1]
        assert raw['seconds']==r['seconds']
        raw.update(users=r['users'],matched=r['matched'],group=r['group'],temp_c=e['temperature']['coretemp/temp1_input'],
             p95_ms=e['p95_latency_ms'],generator_cpu_s=e['generator_cpu_s'],app_j=e['app_j'],
             direct_delta_pct=100*(raw['direct_j']/raw['package_j']-1))
        measures.append(raw)
    write('arms.csv',measures)
    by_id={x['id']:x for x in measures}
    pairs=[]
    for r,s in zip(plans[::2],plans[1::2],strict=True):
        group=r['group']
        assert group==s['group'] and {r['role'],s['role']}=={'ref','cand'}
        if group not in ends:
            continue
        a,b=starts[group],ends[group]
        assert abs((b['monotonic']-a['monotonic'])-(b['epoch']-a['epoch']))<.5
        ref=by_id.get(group+'-ref')
        cand=by_id.get(group+'-cand')
        valid=ref is not None and cand is not None
        row=dict(group=group,block=int(r['block']),matched=int(r['matched']),users=int(r['users']),
                 seconds=int(r['seconds']),condition=r['condition'],first_role=r['role'],valid=int(valid),
                 complete_block=int(int(r['block']) in complete),wall_s=b['monotonic']-a['monotonic'],
                 package_j=energy(*rapl,a['epoch'],b['epoch']))
        for key in ('j_per_checkout','direct_j_per_checkout','package_w','throughput','p95_ms','generator_cpu_s'):
            row[key]=math.log(cand[key]/ref[key]) if valid else None
        if valid:
            assert math.isclose(row['j_per_checkout'],row['package_w']-row['throughput'],abs_tol=1e-10)
            assert ref['k']==0
        pairs.append(row)
    write('pair-log-ratios.csv',pairs)
    tr=read('rapl.csv')
    a=rapl[0]
    totals=dict(seconds=a[-1]-a[0],package_j=rapl[1][-1],max_direct_gap_s=max(np.diff(a)),
        throttles=int(tr[-1]['throttles'])-int(tr[0]['throttles']),completed_blocks=sorted(complete),
        cutoff_races=sum(e['event']=='departure' for e in events),
        max_gap_s=max(r['max_gap_s'] for r in measures),
        median_abs_meter_difference_pct=st.median(abs(r['direct_delta_pct']) for r in measures),
        max_abs_meter_difference_pct=max(abs(r['direct_delta_pct']) for r in measures))
    (DATA/'quality.json').write_text(json.dumps(totals,indent=2)+'\n')
    return measures,pairs


def characterize(pairs):
    out=[]
    for u,label in itertools.product((1,3),('low','high')):
        data=group_rows(pairs,block=0,users=u,condition=label,valid=1)
        x=[r['j_per_checkout'] for r in data]
        if len(x)<2:
            raise ValueError('Insufficient independent characterization')
        m=st.mean(x)
        delta=t.ppf(.975,len(x)-1)*st.stdev(x)/math.sqrt(len(x))
        out.append(dict(users=u,condition=label,n=len(x),change_pct=pct(m),lo_pct=pct(m-delta),hi_pct=pct(m+delta),
                  crosses_5=int(m-delta<=ALERT<=m+delta),above=int(m>ALERT),sd_log_pct=100*st.stdev(x)))
    write('calibration-estimates.csv',out)
    return out


def decision(first,second,policy,key='j_per_checkout'):
    repeat=(policy=='always' or (policy=='conditional' and first['valid'] and first[key]>REPEAT))
    used=[first,second] if repeat else [first]
    valid=all(x['valid'] for x in used)
    effect=st.mean(x[key] for x in used) if valid else None
    return dict(valid=int(valid),repeat=int(repeat),alert=int(effect>ALERT) if valid else None,
             log_effect=effect,wall_s=sum(x['wall_s'] for x in used),package_j=sum(x['package_j'] for x in used))


def policies(pairs,measures):
    by_id={r['id']:r for r in measures}
    selected=[r for r in pairs if r['complete_block']]
    rows=[]
    for a,b in zip(selected[::2],selected[1::2],strict=True):
        name=a['group'][:-3]
        assert a['group']==name+'-p1' and b['group']==name+'-p2' and a['first_role']!=b['first_role']
        for policy in POLICIES:
            main=decision(a,b,policy)
            alt=decision(a,b,policy,'direct_j_per_checkout')
            row={k:a[k] for k in ('block','matched','users','seconds','condition','first_role')}
            row.update(decision=name,policy=policy,**main,alt_valid=alt['valid'],alt_alert=alt['alert'],alt_repeat=alt['repeat'])
            for k in ('package_w','throughput','p95_ms','generator_cpu_s'):
                row[k]=st.mean(x[k] for x in ([a,b] if main['repeat'] else [a])) if main['valid'] else None
            if policy=='conditional' and main['valid']:
                args=[]
                for x in ([a,b] if main['repeat'] else [a]):
                    ref,cand=[by_id[x['group']+'-'+role] for role in ('ref','cand')]
                    args.append(dict(id=x['group'],context=name,valid=True,order='AB' if x['first_role']=='ref' else 'BA',
                            ref_j=ref['package_j'],cand_j=cand['package_j'],ref_units=ref['checkouts'],cand_units=cand['checkouts']))
                check=score(args)
                assert check['result']==('alert' if row['alert'] else 'no_alert')
                assert math.isclose(check['change_pct'],pct(row['log_effect']),abs_tol=1e-9)
            rows.append(row)
    write('decisions.csv',rows)
    return rows


def summary(rows,measures):
    output=[]
    refs=[]
    for u,d in CELLS:
        subset=group_rows(rows,users=u,seconds=d)
        ok={r['decision'] for r in subset if r['policy']=='always' and r['valid']}
        arms=[r for r in measures if r['stage']=='validation' and r['role']=='ref' and r['group'][:-3] in ok]
        x=[r['j_per_checkout'] for r in arms]
        refs.append(dict(users=u,seconds=d,n=len(x),j_unit=st.mean(x),cv_pct=100*st.stdev(x)/st.mean(x),
             power_w=st.mean(r['package_w'] for r in arms),throughput=st.mean(r['throughput'] for r in arms),
             p95_ms=st.mean(r['p95_ms'] for r in arms),temp_min=min(r['temp_c'] for r in arms),
             temp_max=max(r['temp_c'] for r in arms),time_rho=spearmanr(range(len(x)),x).statistic,
             phase_rho=spearmanr([r['phase_s'] for r in arms],x).statistic,
             temp_rho=spearmanr([r['temp_c'] for r in arms],x).statistic))
        for p,c in itertools.product(POLICIES,(*LEVELS,'mix')):
            sample=[r for r in subset if r['policy']==p and (c=='mix' or r['condition']==c)]
            good=[r for r in sample if r['valid']]
            n,t=len(good),len(sample)
            h=sum(r['alert'] for r in good)
            lo,hi=exact(h,n)
            def effect(key,group=good):
                return pct(st.mean(x[key] for x in group)) if group else None
            output.append(dict(users=u,seconds=d,policy=p,condition=c,attempts=t,valid=n,alerts=h,
                     rate=h/n if n else None,lo=lo,hi=hi,attempt_floor=h/t,attempt_ceiling=(h+t-n)/t,
                     repeats=sum(r['repeat'] for r in sample),change_pct=effect('log_effect'),
                     sd_log_pct=100*st.stdev(r['log_effect'] for r in good) if n>1 else None,
                     ref_first_pct=effect('log_effect',group_rows(good,first_role='ref')),
                     cand_first_pct=effect('log_effect',group_rows(good,first_role='cand')),
                     power_pct=effect('package_w'),throughput_pct=effect('throughput'),latency_pct=effect('p95_ms'),
                     generator_pct=effect('generator_cpu_s'),direct_valid=sum(r['alt_valid'] for r in sample),
                     direct_alerts=sum(r['alt_alert'] or 0 for r in sample),
                     different_repeat=sum(r['alt_repeat']!=r['repeat'] for r in sample),
                     different_outcome=sum(r['alt_alert']!=r['alert'] for r in sample),
                     mean_wall_s=st.mean(r['wall_s'] for r in sample),mean_j=st.mean(r['package_j'] for r in sample)))
    write('policy-summary.csv',output)
    write('reference.csv',refs)
    return output,refs

def contrasts(rows):
    blocks=sorted({r['block'] for r in rows})
    rng=np.random.default_rng(20261217)
    idx=rng.integers(len(blocks),size=(20000,len(blocks)))
    comparisons=[]
    def report(title,policy,condition,metric,values):
        parts=[[v for b,v in values if b==block] for block in blocks]
        sums=np.array([sum(part) for part in parts])[idx].sum(axis=1)
        n=np.array([len(part) for part in parts])[idx].sum(axis=1)
        if not values:
            return
        dist=sums[n>0]/n[n>0]
        lo,hi=np.percentile(dist,[2.5,97.5])
        comparisons.append(dict(contrast=title,policy=policy,condition=condition,measure=metric,
                     matched_n=len(values),blocks=sum(bool(g) for g in parts),estimate=st.mean(v for _,v in values),
                     lo=lo,hi=hi,draws=len(dist)))
    maps={(r['matched'],r['users'],r['seconds'],r['policy']):r for r in rows}
    keys=sorted({r['matched'] for r in rows})
    # Require all four arms of each matched set for the duration x load comparisons.
    for p,c in itertools.product(POLICIES,(*LEVELS,'mix')):
        sets=[[maps[m,u,d,p] for u,d in CELLS] for m in keys]
        sets=[g for g in sets if c=='mix' or g[0]['condition']==c]
        for metric,scale in [('log_effect',100),('alert',100),('package_j',1),('wall_s',1)]:
            if c=='mix' and metric in ('log_effect','alert'):
                continue
            usable=[g for g in sets if all(r[metric] is not None for r in g)]
            for title,coeff in [('45-30 at 1',(-1,1,0,0)),('45-30 at 3',(0,0,-1,1)),
                ('3-1 at 30',(-1,0,1,0)),('3-1 at 45',(0,-1,0,1)),
                ('interaction',(1,-1,-1,1)),('3-1 across durations',(-.5,-.5,.5,.5))]:
                values=[(g[0]['block'],scale*sum(v*r[metric] for v,r in zip(coeff,g))) for g in usable]
                report(title,p,c,metric,values)
    for (u,d),other in itertools.product(CELLS,('always','single')):
        for level,metric in [('mix','package_j'),('mix','wall_s'),('high','alert'),('low','alert'),('sham','alert')]:
            values=[]
            for m in keys:
                x,y=maps[m,u,d,'conditional'],maps[m,u,d,other]
                if (level=='mix' or x['condition']==level) and x[metric] is not None and y[metric] is not None:
                    values.append((x['block'],(x[metric]-y[metric])*(100 if metric=='alert' else 1)))
            report(f'conditional - {other} at {u}u {d}s','conditional',level,metric,values)
    write('contrasts.csv',comparisons)


def economics(table,refs,cal):
    results=[]
    for u in (1,3):
        high,=group_rows(cal,users=u,condition='high')
        low,=group_rows(cal,users=u,condition='low')
        reference=st.mean(r['j_unit'] for r in refs if r['users']==u)
        for d,p in itertools.product((30,45),POLICIES):
            profiles={r['condition']:r for r in group_rows(table,users=u,seconds=d,policy=p)}
            pos=profiles['high']
            q=pos['attempt_floor']
            qlo,qhi=exact(pos['alerts'],pos['attempts'])
            for prev,fix,near in itertools.product((.001,.01,.05),(.5,1.),(0,.1,1.)):
                def weighted(key):
                    return prev*pos[key]+(1-prev)*((1-near)*profiles['sham'][key]+near*profiles['low'][key])
                cost=weighted('mean_j')
                r=high['change_pct']/100
                status=('no_positive_calibration' if not high['above'] else 'no_negative_calibration' if low['above']
                        else 'uncertain_calibration' if high['crosses_5'] or low['crosses_5'] else 'bracketed')
                eligible=status in ('bracketed','uncertain_calibration')
                def payback(detect):
                    if not eligible:
                        return None
                    return cost/(prev*detect*fix*reference*r) if detect>0 else 'infinite'
                results.append(dict(users=u,seconds=d,policy=p,status=status,prevalence=prev,fix=fix,near=near,
                    proxy_j_unit=reference,calibrated_change=r,high_alerts_per_attempt=q,
                    expected_test_j=cost if eligible else None,expected_wall_s=weighted('mean_wall_s') if eligible else None,
                    runner_h_100=weighted('mean_wall_s')/36 if eligible else None,kwh_100=cost/36000 if eligible else None,
                    operations=payback(q),favorable_q=payback(qhi),adverse_q=payback(qlo)))
    write('break-even.csv',results)


if __name__=='__main__':
    measures,pairs=read_runs()
    cal=characterize(pairs)
    rows=policies(pairs,measures)
    table,refs=summary(rows,measures)
    contrasts(rows)
    economics(table,refs,cal)
    print('Verified',len(measures),'valid arms and',len(rows)//3,'decisions.')
    for r in table:
        if r['policy']=='conditional':
            print(r['users'],r['seconds'],r['condition'],r['alerts'],r['valid'],round(r['mean_j']))
