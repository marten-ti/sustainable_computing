"""Secondary checks chosen after the primary readout. No extra experimental trials."""
from collections import Counter
import csv
import json
import math
from pathlib import Path
import statistics as st
import sys
import numpy as np
from analysis import decision, group_rows, pct, POLICIES, LEVELS, CELLS, ROOT, DATA, read, write, extract, direct


def prefix_check():
    events=[json.loads(line) for line in (DATA/'journal.jsonl').read_text().splitlines()]
    rapl=direct()
    # Restrict to fully observed comparisons. A 30 s prefix is only a counterfactual here.
    logs={}
    for e in events:
        if e['event']!='run_end' or e['stage']!='validation' or e['status']!='ok':
            continue
        if e['row']['seconds']==45:
            logs[e['row']['id']]=next(x['j_per_checkout'] for x in extract(e,rapl) if x['seconds']==30)
    observed=read('decisions.csv')
    rows=[]
    for r in group_rows(observed,policy='conditional',seconds='45',valid='1'):
        parts=[]
        for j in (1,2):
            key=r['decision']+'-p'+str(j)
            if key+'-cand' not in logs or key+'-ref' not in logs:
                break
            parts.append(dict(valid=1,j_per_checkout=math.log(logs[key+'-cand']/logs[key+'-ref']),wall_s=0,package_j=0))
        if len(parts)!=2:
            continue
        counter=decision(*parts,'conditional')
        actual,=group_rows(observed,matched=r['matched'],users=r['users'],policy='conditional',seconds='30')
        rows.append(dict(users=r['users'],matched=r['matched'],block=r['block'],condition=r['condition'],
                    actual30_pct=pct(float(actual['log_effect'])) if actual['valid']=='1' else None,
                    prefix30_pct=pct(counter['log_effect']),actual45_pct=pct(float(r['log_effect'])),
                    actual30=actual['alert'],prefix30=counter['alert'],actual45=r['alert']))
    write('exploratory-prefix.csv',rows)


def stability():
    table=read('decisions.csv')
    rows=[]
    for label in ('low','high'):
        targets=group_rows(table,condition=label,policy='always',valid='1')
        for omit in ('none','1','2','3','4','5','6'):
            data=[r for r in targets if r['block']!=omit]
            groups=[group_rows(data,users=str(u),seconds=str(d)) for u,d in CELLS]
            changes=[100*st.mean(float(r['log_effect']) for r in g) for g in groups]
            a,b,c,d=changes
            rows.append(dict(condition=label,omitted_block=omit,load_at_30=c-a,load_at_45=d-b,
                     load_overall=(c+d-a-b)/2,interaction=(d-c)-(b-a)))
    write('exploratory-influence.csv',rows)
    concordance=[]
    for u,d in CELLS:
        sample=group_rows(table,users=str(u),seconds=str(d))
        ref={r['decision']:r for r in group_rows(sample,policy='conditional')}
        for p in ('single','always'):
            items=group_rows(sample,policy=p)
            cross=Counter((x['alert'],ref[x['decision']]['alert']) for x in items)
            concordance.append(dict(users=u,seconds=d,compared_to=p,neither=cross['0','0'],
                both=cross['1','1'],only_other=cross['1','0'],only_conditional=cross['0','1'],
                invalid=len(items)-sum(cross[x,y] for x in ('0','1') for y in ('0','1'))))
    write('exploratory-concordance.csv',concordance)


def economics():
    table=read('break-even.csv')
    rows=[]
    for r in group_rows(table,seconds='45',policy='conditional',users='3'):
        other,=group_rows(table,seconds='30',policy='conditional',users='3',prevalence=r['prevalence'],
                          fix=r['fix'],near=r['near'])
        if not r['operations']:
            continue
        delta_q=float(r['high_alerts_per_attempt'])-float(other['high_alerts_per_attempt'])
        delta_j=float(r['expected_test_j'])-float(other['expected_test_j'])
        marginal=delta_j/(delta_q*float(r['prevalence'])*float(r['fix'])*float(r['calibrated_change'])*
                          float(r['proxy_j_unit'])) if delta_q>0 else None
        rows.append(dict(prevalence=r['prevalence'],fix=r['fix'],near=r['near'],extra_j=delta_j,
                    extra_alert_probability=delta_q,incremental_operations=marginal))
    write('exploratory-incremental.csv',rows)


if __name__=='__main__':
    prefix_check()
    stability()
    economics()
