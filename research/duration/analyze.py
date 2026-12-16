"""Recompute all prefixes from the timed raw requests and the native package counters."""
import csv
from collections import defaultdict, Counter
import json
from pathlib import Path
import math
import sys
import statistics
import numpy as np
from scipy.stats import beta, spearmanr
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

WINDOWS = (10,15,20,30,45,60,70,80,90,100)
LEVELS = ('sham','low','mid','high')
LABELS = {'sham':'Sham','low':'Below threshold','mid':'Midpoint','high':'Above threshold'}
ROOT = Path(sys.argv[1]).resolve()
DATA = ROOT/'study'


def read(name):
    with (DATA/name).open() as f:
        return list(csv.DictReader(f))


def write(name,rows):
    if not rows:
        return
    with (DATA/name).open('w',newline='') as f:
        out=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        out.writeheader()
        out.writerows(rows)


def exact(k,n):
    if not n:
        return (math.nan,math.nan)
    return (beta.ppf(.025,k,n-k+1) if k else 0.,beta.ppf(.975,k+1,n-k) if k<n else 1.)


def energy(t,v,a,b):
    if a<t[0] or b>t[-1]:
        raise ValueError('Unbracketed counter interval')
    return float(np.interp(b,t,v)-np.interp(a,t,v))


def direct():
    raw=read('rapl.csv')
    epochs=np.array([float(r['epoch']) for r in raw])
    micro=np.array([int(r['energy_uj']) for r in raw])
    steps=np.diff(micro)
    steps[steps<0]+=int(raw[0]['range_uj'])
    assert np.all(np.diff(epochs)>0)
    return epochs,np.r_[0,np.cumsum(steps)]/1e6


def extract(row,rapl):
    folder=ROOT/'collector'/'results'/row['run_id']
    summary=json.loads((folder/'summary.json').read_text())
    raw=json.loads((folder/'prometheus_raw.json').read_text())['metrics']
    a,i=[np.array(raw[name][0]['values'],dtype=float) for name in ('node_active','node_idle')]
    assert np.array_equal(a[:,0],i[:,0])
    t=a[:,0]
    v=a[:,1]+i[:,1]
    begin=summary['start_epoch']
    stop=summary['end_epoch_target']
    with (folder/'requests.csv').open() as f:
        ts=np.array([float(x['completed_epoch']) for x in csv.DictReader(f)
                     if x['operation']=='checkout' and x['failed']=='0'])
    assert np.all((ts>=begin)&(ts<stop)) and len(ts)==row['checkouts']
    assert math.isclose(energy(t,v,begin,stop),row['package_j'],abs_tol=.00001)
    assert np.all(np.diff(v)>0) and max(np.diff(t))<=2.1
    stats=[]
    for seconds in WINDOWS:
        if seconds>int(row['row']['seconds']):
            continue
        endpoint=begin+seconds
        checkouts=int(sum(ts<endpoint))
        joules=energy(t,v,begin,endpoint)
        direct_j=energy(*rapl,begin,endpoint)
        stats.append(dict(id=row['row']['id'],run_id=row['run_id'],stage=row['stage'],arm=row['row']['arm'],
            role=row['row']['role'],block=row['row']['block'],condition=row['row']['condition'],k=row['k'],
            seconds=seconds,package_j=joules,direct_j=direct_j,checkouts=checkouts,
            j_per_checkout=joules/checkouts,direct_j_per_checkout=direct_j/checkouts,
            throughput=checkouts/seconds,package_w=joules/seconds,
            native_samples=int(np.sum((t>=begin)&(t<endpoint))),max_gap_s=float(max(np.diff(t))),
            phase_s=begin-t[t<=begin][-1],start_epoch=begin))
    return stats


def pairwise(events,rapl):
    starts={e['group']:e for e in events if e['event']=='group_start'}
    ends={e['group']:e for e in events if e['event']=='group_end'}
    runs=[e for e in events if e['event']=='run_end']
    by_id={e['row']['id']:e for e in runs}
    completed={e['block'] for e in events if e['event']=='complete_block'}
    prefixes=[]
    for e in runs:
        if e['status']=='ok':
            prefixes.extend(extract(e,rapl))
    write('prefixes.csv',prefixes)
    by_key={(r['run_id'],r['seconds']):r for r in prefixes}
    schedule=read('plan.csv')
    # A failed final arm can be absent from an interrupted controller's CSV.
    # Only the append-only run_end record determines the actual attempt state.
    tried={r['row']['id']:r for r in runs if r['stage']=='validation'}
    for block in {r['block'] for r in schedule}:
        if all(r['id'] in tried for r in schedule if r['block']==block):
            completed.add(int(block))
    results={r['id']:r for r in read('validation-results.csv')}
    assert set(results)=={r['id'] for r in schedule}
    for key,record in tried.items():
        if results[key]['status']=='not_run':
            assert record['status']!='ok'
            results[key]['status']=record['status']
            results[key]['verified_arm']=record['verified_arm']
    write('reconciled-results.csv',list(results.values()))
    decisions=[]
    summary=[]
    for r,s in zip(schedule[::2],schedule[1::2]):
        group=r['group']
        assert s['group']==group and {r['role'],s['role']}=={'ref','cand'}
        status='not_run'
        seconds_cost=energy_cost=None
        if group in starts and group in ends:
            a,b=starts[group],ends[group]
            seconds_cost=b['monotonic']-a['monotonic']
            energy_cost=energy(*rapl,a['epoch'],b['epoch'])
            assert abs(seconds_cost-(b['epoch']-a['epoch']))<.5
            status='partial_block' if int(r['block']) not in completed else 'valid'
            if any(results[x['id']]['status']!='ok' for x in [r,s]):
                status='invalid'
        summary.append(dict(group=group,block=r['block'],condition=r['condition'],status=status,
                            full_wall_s=seconds_cost,full_rapl_j=energy_cost,first_role=r['role']))
        if status!='valid':
            continue
        for d in WINDOWS:
            if d>int(r['seconds']):
                continue
            members={x['role']:by_key[by_id[x['id']]['run_id'],d] for x in (r,s)}
            ref,cand=members['ref'],members['cand']
            assert ref['k']==0
            log_effect=math.log(cand['j_per_checkout']/ref['j_per_checkout'])
            alt=math.log(cand['direct_j_per_checkout']/ref['direct_j_per_checkout'])
            assert abs(log_effect+math.log(ref['j_per_checkout']/cand['j_per_checkout']))<1e-10
            decisions.append(dict(group=group,block=int(r['block']),condition=r['condition'],
                seconds=d,first_role=r['role'],log_effect=log_effect,effect_pct=math.expm1(log_effect)*100,
                alert=int(log_effect>math.log1p(.05)),direct_effect_pct=math.expm1(alt)*100,
                direct_alert=int(alt>math.log1p(.05)),wall_s_projected=seconds_cost-2*(int(r['seconds'])-d),
                package_j_projected=energy_cost-sum(energy(*rapl,x['start_epoch']+d,x['start_epoch']+int(r['seconds']))
                                                    for x in (ref,cand))))
    write('comparison-status.csv',summary)
    write('decisions.csv',decisions)
    return decisions,summary


def stability(summary):
    groups={r['group'] for r in summary if r['status']=='valid'}
    refs=[r for r in read('prefixes.csv') if r['stage']=='validation' and r['role']=='ref'
          and r['id'].rsplit('-',1)[0] in groups]
    if not refs:
        return
    assert all(int(r['k'])==0 for r in refs)
    blocks=sorted({int(r['block']) for r in refs})
    rng=np.random.default_rng(20261215)
    draws=rng.integers(0,len(blocks),size=(20000,len(blocks)))
    rows=[]
    for d in WINDOWS:
        sample=[r for r in refs if int(r['seconds'])==d]
        assert len(sample)==len(groups)
        for key in ('j_per_checkout','package_j','throughput','direct_j_per_checkout'):
            values=np.array([float(r[key]) for r in sample])
            parts=[np.array([float(r[key]) for r in sample if int(r['block'])==b]) for b in blocks]
            sizes=np.array([len(x) for x in parts])[draws].sum(axis=1)
            totals=np.array([sum(x) for x in parts])[draws].sum(axis=1)
            squares=np.array([sum(x*x) for x in parts])[draws].sum(axis=1)
            sd=np.sqrt(np.maximum(0,(squares-totals**2/sizes)/(sizes-1)))
            lo,hi=np.percentile(sd*sizes/totals*100,[2.5,97.5])
            rows.append(dict(seconds=d,measure=key,n=len(values),mean=values.mean(),
                        sample_sd=values.std(ddof=1),cv_pct=100*values.std(ddof=1)/values.mean(),
                        block_low_pct=lo,block_high_pct=hi))
    write('reference-cv.csv',rows)


def analyze(decisions,summary):
    stability(summary)
    blocks=sorted({x['block'] for x in decisions})
    if not blocks:
        return
    rng=np.random.default_rng(20261215)
    idx=rng.integers(len(blocks),size=(20000,len(blocks)))
    rates={}
    metrics=[]
    for d in WINDOWS:
        for level in LEVELS:
            rows=[r for r in decisions if r['condition']==level and r['seconds']==d]
            n=len(rows)
            if not n:
                continue
            h=sum(r['alert'] for r in rows)
            lo,hi=exact(h,n)
            tried=sum(r['condition']==level and r['status']!='not_run' for r in summary)
            sample=np.array([r['log_effect'] for r in rows])
            first=np.array([r['first_role']=='ref' for r in rows])
            ordered=[np.array([r['log_effect'] for r in rows if r['block']==b]) for b in blocks]
            sizes=np.array([len(x) for x in ordered])[idx].sum(axis=1)
            totals=np.array([x.sum() for x in ordered])[idx].sum(axis=1)
            counts=np.array([sum(x>math.log1p(.05)) for x in ordered])[idx].sum(axis=1)
            valid=sizes>0
            effects=np.expm1(totals[valid]/sizes[valid])*100
            rates[d,level]=np.divide(counts,sizes,out=np.full(len(sizes),np.nan),where=valid)
            lower,upper=np.percentile(effects,[2.5,97.5])
            metrics.append(dict(seconds=d,condition=level,valid=n,attempted=tried,alerts=h,rate=h/n,
                 lower=lo,upper=hi,attempt_floor=h/tried,attempt_ceiling=(h+tried-n)/tried,
                 geometric_pct=math.expm1(sample.mean())*100,block_low_pct=lower,block_high_pct=upper,
                 effect_sd_log_pct=sample.std(ddof=1)*100,
                 ref_first_pct=math.expm1(sample[first].mean())*100 if first.any() else None,
                 cand_first_pct=math.expm1(sample[~first].mean())*100 if (~first).any() else None,
                 time_rho=spearmanr(range(n),sample).statistic if n>2 else None,
                 lag1_rho=spearmanr(sample[:-1],sample[1:]).statistic if n>3 else None,
                 rapl_alerts=sum(r['direct_alert'] for r in rows),
                 disagreements=sum(r['direct_alert']!=r['alert'] for r in rows),
                 mean_wall_s=np.mean([r['wall_s_projected'] for r in rows]),
                 mean_package_j=np.mean([r['package_j_projected'] for r in rows])))
    write('estimates.csv',metrics)
    grouped={(r['seconds'],r['condition']):r for r in metrics}
    if not all((80,level) in grouped for level in ('low','high')):
        return
    qualifies=True
    shortest=None
    boot_valid=np.ones(len(idx),dtype=bool)
    chosen=np.zeros(len(idx),dtype=int)
    for d in reversed(WINDOWS):
        qualifies &= grouped[d,'low']['rate']<=.05 and grouped[d,'high']['rate']>=.8
        boot_valid &= (rates[d,'low']<=.05)&(rates[d,'high']>=.8)
        chosen[boot_valid]=d
        if qualifies:
            shortest=d
    write('duration-bootstrap.csv',[dict(seconds=d if d else 'none',draws=int(sum(chosen==d)),
             fraction=float(np.mean(chosen==d))) for d in (0,*WINDOWS)])
    print('Shortest sustained point estimate',shortest,'complete blocks',len(blocks))
    for level in LEVELS:
        if (80,level) in grouped:
            print(grouped[80,level])
    plot(grouped)


def plot(grouped):
    plt.rcParams.update({'axes.spines.top':False,'axes.spines.right':False,'font.size':10})
    fig,axes=plt.subplots(1,2,figsize=(11,4.4),layout='constrained')
    for ax,level,color,threshold in zip(axes,('low','high'),('#a33c23','#007568'),(5,80)):
        rs=[grouped[d,level] for d in WINDOWS]
        ax.fill_between(WINDOWS,[x['lower']*100 for x in rs],[x['upper']*100 for x in rs],
                        color=color,alpha=.14)
        ax.plot(WINDOWS,[x['rate']*100 for x in rs],'o-',color=color)
        ax.axhline(threshold,color='#545454',ls='--',lw=1,label=f'{threshold}% target')
        ax.axvline(80,color='#555555',ls=':',label='80 s prediction')
        ax.set(xlabel='Window per arm (s)',ylabel='Alert rate (%)',ylim=(-3,103),
               title=LABELS[level]+' control',xticks=[10,20,30,45,60,80,100])
        ax.legend(frameon=False,loc='center right')
    fig.savefig(DATA/'alerts.png',dpi=180)
    plt.close(fig)
    fig,ax=plt.subplots(figsize=(8,4.7),layout='constrained')
    for level,color in zip(LEVELS,('#234d71','#a33c23','#675896','#007568')):
        if (80,level) not in grouped:
            continue
        rs=[grouped[d,level] for d in WINDOWS]
        ax.plot(WINDOWS,[r['geometric_pct'] for r in rs],'o-',label=LABELS[level],color=color)
        ax.fill_between(WINDOWS,[r['block_low_pct'] for r in rs],[r['block_high_pct'] for r in rs],
                        alpha=.13,color=color)
    ax.axhline(5,color='#444444',ls='--',lw=1)
    ax.set(xlabel='Window per arm (s)',ylabel='Package energy per checkout change (%)',
           title='Achieved changes by control and measured duration')
    ax.legend(ncol=2,frameon=False)
    fig.savefig(DATA/'effects.png',dpi=180)
    plt.close(fig)


if __name__=='__main__':
    events=list(map(json.loads,(DATA/'journal.jsonl').read_text().splitlines()))
    analyze(*pairwise(events,direct()))

