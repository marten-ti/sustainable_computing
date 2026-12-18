"""Exploratory audit after seeing a large block. No intervention or outcome is removed."""
from datetime import datetime, timezone
from pathlib import Path
import math
import csv
import io
from bisect import bisect_right
import statistics as st
import sys
import json
import zipfile
from secondary import read, write, OLD, FIRST

DURATION = FIRST.parents[1]
POD = 'prometheus-prometheus-kube-prometheus-prometheus-0'


def episodes(root):
    events = read(root/'prometheus-events.csv')
    episodes = []
    for r in events:
        t = datetime.fromisoformat(r['utc']).timestamp()
        if r['message']=='write block started':
            episodes.append(dict(start=t, stop=t, compactions=0))
        job=episodes[-1]
        assert 0<=t-job['start']<60
        job['stop']=t
        job['compactions']+=int(r['message']=='compact blocks')
    assert all(abs(y['start']-x['start']-7200)<2 for x,y in zip(episodes,episodes[1:]))
    return episodes


def overlap(a,b,events,offset=0):
    for e in events:
        seconds=min(b,e['stop']+offset)-max(a,e['start']+offset)
        if seconds>0:
            return ('compaction' if e['compactions'] else 'write'),seconds
    return 'none',0.


def all_windows(root):
    sessions = {k:DURATION/k/'study' for k in ('A','B','C')}
    sessions.update(T=OLD,H=root)
    samples=[]
    for tag,study in sessions.items():
        runs={}
        for r in read(study/('prefixes.csv' if tag in 'ABC' else 'arms.csv')):
            key=r['run_id']
            if key not in runs or float(r['seconds'])>float(runs[key]['seconds']):
                runs[key]=r
        attempts=read(study/'attempts.csv')
        assert set(runs)=={r['run_id'] for r in attempts if r['status']=='ok'}
        for r in runs.values():
            assert int(r['seconds'])==({'A':100,'B':100,'C':45}.get(tag,int(r['seconds']))
                   if r['stage']=='validation' else (20 if r['stage']=='parity' else 60))
            samples.append(dict(session=tag,run_id=r['run_id'],id=r['id'],stage=r['stage'],
               users=int(r.get('users',3)), k=int(r['k']), seconds=int(r['seconds']), role=r['role'],
               start=float(r['start_epoch']), j_unit=float(r['j_per_checkout']),
               direct_unit=float(r['direct_j_per_checkout']), watts=float(r['package_w']),
               throughput=float(r['throughput'])))
    return samples


def context(root):
    events=episodes(root)
    samples=all_windows(root)
    key=lambda r:(r['session'],r['stage'],r['users'],r['seconds'],r['k'])
    strata={}
    for r in samples:
        strata.setdefault(key(r),[]).append(r)
    for r in samples:
        x=strata[key(r)]
        r['n']=len(x)
        for metric in ('j_unit','direct_unit','watts','throughput'):
            r[metric+'_vs_median_pct']=100*(r[metric]/st.median(z[metric] for z in x)-1)
        for metric in ('j_unit','direct_unit'):
            r[metric+'_rank']=1+sum(z[metric]>r[metric] for z in x)
        a,b=r['start'],r['start']+r['seconds']
        r['utc']=datetime.fromtimestamp(a,timezone.utc).isoformat()
        r['episode'],r['overlap_s']=overlap(a,b,events)
        r['shifted'],_=overlap(a,b,events,3600)
    write(root/'exploratory-windows.csv',samples)
    write(root/'exploratory-overlap.csv',[r for r in samples if r['episode']!='none'])
    summary=[]
    for timing in ('episode','shifted'):
        for kind in ('none','write','compaction','any'):
            x=[r for r in samples if (r[timing]!='none' if kind=='any' else r[timing]==kind)]
            if not x:
                continue
            summary.append(dict(timing=timing,kind=kind,n=len(x),maxima=sum(r['j_unit_rank']==1 for r in x),
                direct_maxima=sum(r['direct_unit_rank']==1 for r in x),
                top_three=sum(r['j_unit_rank']<=3 for r in x),
                median_delta_pct=st.median(r['j_unit_vs_median_pct'] for r in x),
                median_direct_delta_pct=st.median(r['direct_unit_vs_median_pct'] for r in x)))
    write(root/'exploratory-overlap-summary.csv',summary)
    return samples


def recheck(z,name,r,raw):
    """Independently verify the full window, with no scientific library or collector calls."""
    folder=name.rsplit('/',1)[0]
    meta=json.loads(z.read(folder+'/run.json'))
    start=meta['start_epoch']
    stop=meta['end_epoch_target']
    assert start==r['start'] and stop-start==r['seconds'] and meta['users']==r['users']
    with z.open(folder+'/requests.csv') as data:
        reader=csv.reader(io.TextIOWrapper(data))
        assert next(reader)==['completed_epoch','operation','response_time_ms','failed']
        n=sum(op=='checkout' and fail=='0' and start<=float(ts)<stop for ts,op,_,fail in reader)
    def counter(metric, at):
        points=raw[metric][0]['values']
        idx=bisect_right([x[0] for x in points],at)
        (left,x),(right,y)=points[idx-1:idx+1]
        assert left<=at<right and right-left<=2.1
        return float(x)+(at-left)/(right-left)*(float(y)-float(x))
    value=sum(counter(k,stop)-counter(k,start) for k in ('node_active','node_idle'))
    assert math.isclose(value/n,r['j_unit'],abs_tol=1e-8)
    assert math.isclose(n/r['seconds'],r['throughput'])


def pod_trace(root,samples):
    """Check all arms for the same Prometheus pod, using archived readings only."""
    archives={tag:list(DURATION.glob(f'raw-{tag}-*.zip')) for tag in ('A','B','C')}
    archives.update(T=list(OLD.parent.glob('raw-main-*.zip')), H=list(root.parent.glob('raw-holdout-*.zip')))
    traces=[]
    for tag in archives:
        wanted={s['run_id']:s for s in samples if s['session']==tag}
        for path in sorted(archives[tag]):
            with zipfile.ZipFile(path) as z:
                for name in z.namelist():
                    rid=Path(name).parent.name
                    if not name.endswith('/prometheus_raw.json') or rid not in wanted:
                        continue
                    s=wanted.pop(rid)
                    a=s['start']
                    t0=a+s['seconds']
                    raw=json.loads(z.read(name))['metrics']
                    recheck(z,name,s,raw)
                    [series]=[x for x in raw['namespace_power'] if x['metric'].get('pod_name')==POD]
                    points=[(t,float(v)) for t,v in series['values'] if a<=t<t0]
                    assert len(points)>=.9*s['seconds']
                    for start in range(0,s['seconds'],20):
                        sample=[v for t,v in points if a+start<=t<a+start+20]
                        traces.append(dict(session=tag,id=s['id'],run_id=rid,elapsed_s=start,
                          window_s=min(20,s['seconds']-start),n=len(sample),
                          mean_attributed_w=st.mean(sample),max_attributed_w=max(sample)))
        assert not wanted, (tag,len(wanted))
    write(root/'exploratory-prometheus.csv',sorted(traces,key=lambda r:(r['session'],r['id'],r['elapsed_s'])))


def compare(root,samples):
    bins={}
    for r in read(root/'exploratory-prometheus.csv'):
        bins.setdefault((r['session'],r['run_id']),[]).append(r)
    table=[]
    for r in samples:
        sub=bins.pop((r['session'],r['run_id']))
        assert sum(int(x['window_s']) for x in sub)==r['seconds']
        value=sum(float(x['mean_attributed_w'])*int(x['n']) for x in sub)/sum(int(x['n']) for x in sub)
        table.append(dict(session=r['session'],id=r['id'],episode=r['episode'],prometheus_w=value,
             j_unit_vs_median_pct=r['j_unit_vs_median_pct'],direct_unit_vs_median_pct=r['direct_unit_vs_median_pct']))
    assert not bins
    write(root/'exploratory-monitor-power.csv',table)


if __name__=='__main__':
    root=Path(sys.argv[1])/'study'
    samples=context(root)
    if '--raw' in sys.argv:
        pod_trace(root,samples)
    compare(root,samples)
