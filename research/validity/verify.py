"""Integrity checks for the reported dataset and the numerical claims in the paper."""
import hashlib
import json
import math
from pathlib import Path
from statistics import median
import sys
from secondary import read, OLD
from inference import pct

HERE=Path(__file__).resolve().parent
REPO=HERE.parents[1]


def verify(root):
    d=root/'study'
    manifest=json.loads((root/'manifest.json').read_text())
    for name,value in manifest['hashes'].items():
        assert hashlib.sha256((REPO/name).read_bytes()).hexdigest()==value, name
    frozen=json.loads((d/'frozen.json').read_text())
    events=[json.loads(line) for line in (d/'journal.jsonl').read_text().splitlines()]
    assert frozen['frozen_epoch']<min(e['epoch'] for e in events if e['event']=='run_start')
    budgets=[e for e in events if e['event']=='block_budget']
    assert len(budgets)==12 and all(e['seconds']+3600<e['remaining'] for e in budgets)
    assert [r['block'] for r in events if r['event']=='complete_block']==list(range(1,13))
    assert json.loads((d/'monitor-study.json').read_text())['target']['scrapeInterval']=='1s'
    state=json.loads((d/'restoration.json').read_text())
    orig=json.loads((d/'original-pods.json').read_text())
    assert state['synthetic_checkout_healthy'] and not state['injected_work_present'] and state['spec_equal']
    assert set(orig)==set(state['pods']) and len(orig)==11
    for name,p in orig.items():
        assert [x['imageID'] for x in p['containers']]==[x['imageID'] for x in state['pods'][name]['containers']]
    monitor=json.loads((d/'monitor-restored.json').read_text())
    assert monitor['spec_equal'] and monitor['target']['health']=='up' and monitor['target']['scrapeInterval']=='5s'
    assert monitor['epoch']<json.loads((root/'clock.json').read_text())['deadline_epoch']
    arms=[r for r in read(d/'attempts.csv') if r['stage']=='calibration']
    assert len(arms)==288 and all(r['status']=='ok' and int(r['failures'])==0 for r in arms)
    assert sum(int(r['requests']) for r in arms)==3791082
    assert sum(int(r['checkouts']) for r in arms)==758235
    estimates=read(d/'estimates.csv')
    targets={148:3.910,219:5.376,136:4.051,203:6.114}
    for path,passed in [('primary',{148,136,203}),('direct',{148,136,203}),('adjacent',{148,136})]:
        rows=[r for r in estimates if r['analysis']==path]
        assert len(rows)==4 and all(int(r['side']) for r in rows)
        assert {int(r['k']) for r in rows if int(r['qualified'])}==passed
        if path=='primary':
            for r in rows:
                assert round(float(r['change_pct']),3)==targets[int(r['k'])]
    groups=read(d/'groups.csv')
    assert len(groups)==96 and all(int(r['eligible']) for r in groups)
    for k,n in [(148,0),(219,9),(136,0),(203,12),(0,0)]:
        assert sum(pct(float(g['log_ratio']))>5 for g in groups if int(g['k'])==k)==n
    data=read(d/'exploratory-windows.csv')
    assert len(data)==1329
    assert len(set((x['session'],x['run_id']) for x in data))==len(data)
    compact=[x for x in data if x['episode']=='compaction']
    assert len(compact)==5 and all(int(r['j_unit_rank'])==int(r['direct_unit_rank'])==1 for r in compact)
    assert round(median(float(r['j_unit_vs_median_pct']) for r in compact),2)==3.84
    active=[x for x in data if x['episode']!='none']
    assert len(active)==13 and all(x['users']=='3' for x in active)
    high45={r['decision'] for r in read(OLD/'decisions.csv')
            if r['condition']=='high' and r['users']=='3' and r['seconds']=='45'}
    assert len(high45)==9
    assert not any(x['session']=='T' and x['id'].rsplit('-p',1)[0] in high45 for x in active)
    power=read(d/'exploratory-monitor-power.csv')
    assert len(power)==len(data)
    assert min(float(r['prometheus_w']) for r in power if r['episode']!='none')>max(
               float(r['prometheus_w']) for r in power if r['episode']=='none')
    shifted=[x for x in data if x['shifted']!='none']
    assert len(shifted)==14 and all(int(x['j_unit_rank'])>3 for x in shifted)
    c=next(r for r in read(d/'historical-matched.csv') if r['users']=='3' and r['condition']=='high')
    assert [int(c[k]) for k in ('neither','only_30','only_45','both')]==[3,1,3,2]
    assert math.isclose(float(c['exact_p']),.625)
    assert round(sum(float(r['package_j']) for r in read(d/'costs.csv') if r['scope']=='trace')/1000,1)==942.3
    assert [round(float(r['operations'])/1e6,1) for r in read(d/'amortization.csv')
            if r['scope']=='three_user_pairs' and r['seconds']=='45']==[115.7,67.3,62.5]
    print('Verified source hashes, restoration, 288 holdout arms, 96 groups, 1,329 full windows and manuscript checks.')


if __name__=='__main__':
    verify(Path(sys.argv[1]))
