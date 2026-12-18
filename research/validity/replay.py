"""Audit one holdout from raw measured-window records, before estimating any effects."""
import csv
import hashlib
import itertools
import json
import math
from pathlib import Path
import statistics as st
import sys
import numpy as np
from scipy.stats import spearmanr
from inference import KINDS, TARGETS, contrast, summarize

HERE = Path(__file__).resolve().parent
TRANSFER = HERE.parent/'transfer/study-2026-12-16/study'
sys.path.insert(0,str(HERE.parent/'duration'))
from analyze import DATA, ROOT, direct, energy, extract, read, write
from audit import audit


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_json(path):
    return json.loads(path.read_text())


def measured():
    audit()
    cfg = load_json(DATA/'frozen.json')
    for key, name in [('protocol_sha256','PROTOCOL.md'), ('plan_sha256','plan.csv')]:
        assert cfg[key]==sha(DATA/name)==sha(HERE/name)
    assert cfg['development_sha256']==sha(TRANSFER/'calibration-estimates.csv')
    plan = read('plan.csv')
    results = {r['id']:r for r in read('calibration-results.csv')}
    assert set(results)=={r['id'] for r in plan}
    events = [json.loads(line) for line in (DATA/'journal.jsonl').read_text().splitlines()]
    completed = {e['block'] for e in events if e['event']=='complete_block'}
    starts = {e['group']:e for e in events if e['event']=='group_start'}
    ends = {e['group']:e for e in events if e['event']=='group_end'}
    loads = {e['run_id']:e for e in events if e['event']=='load_start'}
    runs = [e for e in events if e['event']=='run_end']
    planned = [e for e in runs if e['stage']=='calibration']
    assert [r['id'] for r in plan[:len(planned)]]==[e['row']['id'] for e in planned]
    assert all(results[r['id']]['status']=='not_run' for r in plan[len(planned):])
    assert len({e['run_id'] for e in runs})==len(runs)
    assert all(e['attempt']==1 for e in runs)
    for r,e in zip(plan,planned):
        assert r=={k:str(v) for k,v in e['row'].items()}
        assert e['k']==(cfg['k'][r['condition']] if r['role']=='cand' else 0)
        assert e['status']==results[r['id']]['status']
        if e['status']=='ok':
            assert math.isclose(e['package_j'],float(results[r['id']]['package_j']))
            assert e['checkouts']==int(results[r['id']]['checkouts'])
    # No overlaps, and no energy interpolated beyond a measured bracket.
    assert all(a['monotonic']<b['monotonic'] for a,b in zip(events,events[1:]))
    rapl = direct()
    arms = []
    for e in runs:
        if e['status']!='ok':
            continue
        r = e['row']
        rid = e['run_id']
        folder = ROOT/'collector/results'/rid
        meta = load_json(folder/'summary.json')
        original = load_json(folder/'run.json')
        assert all(meta[k]==v for k,v in original.items())
        assert (r['users'],r['seconds'],15,20261119)==(meta['users'],meta['requested_duration_s'],
            meta['warmup_seconds'],meta['seed'])
        assert meta['locust_exit_code']==meta['failures']==0
        assert meta['guard_end_epoch']>=meta['end_epoch_target']+10.9
        assert abs(meta['actual_duration_s']-r['seconds'])<.5
        a,b = loads[rid]['activation'],e['post_activation']
        assert a['pid']==b['pid'] and a['k']==b['k']==e['k']
        assert a['sampled_ns']<=meta['start_epoch']*1e9<meta['guard_end_epoch']*1e9<=b['sampled_ns']<a['expires_ns']
        assert a['expires_ns']==b['expires_ns'] and b['calls']-a['calls']>=e['checkouts']
        assert a['digest']!=b['digest']
        with (folder/'measured_stats.csv').open() as f:
            counts = {x['operation']:int(x['requests']) for x in csv.DictReader(f)}
        total = counts.pop('Aggregated')
        assert set(counts)=={'home','product','add_to_cart','cart','checkout'}
        assert sum(counts.values())==total==e['requests']
        assert counts['checkout']==e['checkouts']
        raw = extract(e,rapl)[-1]
        assert raw['seconds']==r['seconds']
        raw.update(users=r['users'], kind=r.get('kind','parity'), group=r['group'],
            p95_ms=e['p95_latency_ms'], generator_cpu_s=e['generator_cpu_s'],
            temp_c=e['temperature']['coretemp/temp1_input'], peak_cpu=e['peak_cpu_fraction'],
            requests=e['requests'], mix_range=max(counts.values())-min(counts.values()),
            journey_delta=meta['completed_journeys']-raw['checkouts'],
            direct_delta_pct=100*(raw['direct_j']/raw['package_j']-1))
        arms.append(raw)
    write('arms.csv',arms)
    observations = {a['id']:a for a in arms}
    pairs = []
    for r,s in zip(plan[::2],plan[1::2],strict=True):
        group = r['group']
        assert group==s['group'] and {r['role'],s['role']}=={'ref','cand'}
        ref = observations.get(group+'-ref')
        cand = observations.get(group+'-cand')
        valid = ref is not None and cand is not None
        row = dict(group=group, block=int(r['block']), users=int(r['users']), kind=r['kind'],
            k=cfg['k'][r['condition']], pair_no=int(r['pair_no']), first=r['role'], valid=int(valid),
            complete_block=int(int(r['block']) in completed), attempted=int(group in starts),
            wall_s=None, package_j=None)
        if group in ends:
            a,b = starts[group],ends[group]
            assert a['ids']==[r['id'],s['id']]
            assert abs((b['monotonic']-a['monotonic'])-(b['epoch']-a['epoch']))<.5
            row.update(wall_s=b['monotonic']-a['monotonic'],package_j=energy(*rapl,a['epoch'],b['epoch']))
        for key,metric in [('log_ratio','j_per_checkout'),('log_direct','direct_j_per_checkout'),
                           ('log_w','package_w'),('log_rate','throughput')]:
            row[key] = math.log(cand[metric]/ref[metric]) if valid else None
        if valid:
            assert ref['k']==0 and cand['k']==row['k']
            assert math.isclose(row['log_ratio'],row['log_w']-row['log_rate'],abs_tol=1e-10)
        pairs.append(row)
    write('pairs.csv',pairs)
    groups = []
    for (block,u,kind), rows in itertools.groupby(pairs,key=lambda p:(p['block'],p['users'],p['kind'])):
        group = list(rows)
        assert len(group)==(2 if kind in TARGETS else 1)
        if len(group)==2:
            assert group[0]['first']!=group[1]['first']
        ok = all(p['valid'] for p in group)
        out = dict(block=block, users=u, kind=kind, k=group[0]['k'], first=group[0]['first'],
                   pairs=len(group), attempted=sum(p['attempted'] for p in group),
                   valid=sum(p['valid'] for p in group), eligible=int(ok and block in completed))
        for key in ('log_ratio','log_direct','log_w','log_rate'):
            out[key] = st.mean(p[key] for p in group) if ok else None
        groups.append(out)
    assert len({(g['block'],g['kind'],g['users']) for g in groups})==len(groups)==96
    write('groups.csv',groups)
    return arms, groups, pairs, rapl, completed


def quality(arms, pairs, rapl, completed):
    rows = read('rapl.csv')
    ts, joules = rapl
    assert np.all(np.diff(joules)>=0)
    trace = [a for a in arms if a['stage']=='calibration']
    refs = []
    for u in (1,3):
        data = [a for a in trace if a['role']=='ref' and a['users']==u]
        x = [a['j_per_checkout'] for a in data]
        if len(x)<2:
            continue
        refs.append(dict(users=u, n=len(x), j_unit=st.mean(x), cv_pct=100*st.stdev(x)/st.mean(x),
            w=st.mean(a['package_w'] for a in data), throughput=st.mean(a['throughput'] for a in data),
            rho_time=spearmanr(range(len(x)),x).statistic,
            rho_temp=spearmanr([a['temp_c'] for a in data],x).statistic,
            rho_phase=spearmanr([a['phase_s'] for a in data],x).statistic))
    write('reference.csv',refs)
    report = dict(blocks=sorted(completed), trace_seconds=ts[-1]-ts[0], trace_j=joules[-1],
        max_direct_gap_s=max(np.diff(ts)), wraps=sum(int(b['energy_uj'])<int(a['energy_uj'])
            for a,b in zip(rows,rows[1:])), max_native_gap_s=max(r['max_gap_s'] for r in trace),
        throttles=int(rows[-1]['throttles'])-int(rows[0]['throttles']),
        max_temperature_c=max(float(x['temp_c']) for x in rows),
        peak_cpu=max(r['peak_cpu'] for r in trace), valid_arms=len(trace),
        above_smoke_ceiling=sum(r['peak_cpu']>.75 for r in trace),
        requests=sum(a['requests'] for a in trace), checkouts=sum(a['checkouts'] for a in trace),
        max_mix_range=max(a['mix_range'] for a in trace),
        journey_mismatches=sum(a['journey_delta']!=0 for a in trace),
        median_abs_delta_pct=st.median(abs(a['direct_delta_pct']) for a in trace),
        max_abs_delta_pct=max(abs(a['direct_delta_pct']) for a in trace))
    (DATA/'quality.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
    periods = {r['stage']:r for r in read('periods.csv')}
    segments = [('setup_and_smoke',ts[0],float(periods['parity']['start_epoch'])),
                ('parity_and_gap',float(periods['parity']['start_epoch']),float(periods['calibration']['start_epoch'])),
                ('holdout',float(periods['calibration']['start_epoch']),float(periods['calibration']['end_epoch'])),
                ('recovery_and_tail',float(periods['calibration']['end_epoch']),ts[-1])]
    costs = [dict(scope='trace', section=k, wall_s=b-a, package_j=energy(*rapl,a,b)) for k,a,b in segments]
    assert math.isclose(sum(r['package_j'] for r in costs),joules[-1])
    for u in (1,3):
        for kind in KINDS:
            sub = [p for p in pairs if p['users']==u and p['kind']==kind and p['package_j'] is not None]
            costs.append(dict(scope='pairs',section=f'u{u}_{kind}',
                wall_s=sum(p['wall_s'] for p in sub), package_j=sum(p['package_j'] for p in sub)))
    write('costs.csv',costs)
    return costs


if __name__=='__main__':
    arms, groups, pairs, rapl, completed = measured()
    quality(arms, pairs, rapl, completed)
    primary, diagnostic, influence = summarize(groups)
    write('estimates.csv',primary)
    write('diagnostics.csv',diagnostic)
    write('leave-one-out.csv',influence)
    write('anchor-contrast.csv',[contrast(groups)])
