"""Observed standalone checks, randomized audit pairs and conditional energy scenarios."""
from fractions import Fraction
from itertools import product
import math
import statistics as st
from analyze import write, exact
from inference import pct


def ratio(group,results):
    def unit(role):
        r=results[group+'-'+role]
        return Fraction(str(r['package_j']))/int(r['checkouts'])
    return unit('cand')/unit('ref')


def classify(first,second,results):
    x=ratio(first['group'],results) if first['valid'] else None
    y=ratio(second['group'],results) if second['valid'] else None
    repeat=x is not None and x*100>104
    assert bool(second['attempted'])==(repeat or bool(first['audit']))
    valid=x is not None and (not repeat or y is not None)
    full=int(x*y*10000>105**2) if x is not None and y is not None else None
    alert=(full if repeat else 0) if valid else None
    direct_repeat=bool(first['valid'] and first['meter']>math.log(1.04))
    direct_alert=None
    if first['valid']:
        if not direct_repeat:
            direct_alert=0
        elif second['valid']:
            direct_alert=int((first['meter']+second['meter'])/2>math.log(1.05))
    row={k:first[k] for k in ('block','matched','condition','seconds','first','complete','audit')}
    row.update(valid=int(valid),required=int(repeat),second_run=second['attempted'],alert=alert,
        single_alert=int(x*100>105) if x is not None else None,full_alert=full,
        direct_repeat=int(direct_repeat) if first['valid'] else None,direct_alert=direct_alert,
        first_log=first['effect'],second_log=second['effect'],first_power=first['power'],first_rate=first['rate'])
    for k in ('package_j','wall_s'):
        row[k]=first[k]+(second[k] if repeat else 0)
        row['observed_'+k]=first[k]+(second[k] or 0)
    return row


def evaluate(pairs,results,frozen,costs,refs):
    assert frozen['passed']
    raw=[x for x in pairs if x['stage']=='validation']
    decisions=[classify(a,b,results) for a,b in zip(raw[::2],raw[1::2],strict=True) if a['attempted']]
    write('decisions.csv',decisions)
    summaries=[]
    for d,k in product((30,45),('sham','lower','upper','mix')):
        sample=[r for r in decisions if r['seconds']==d and (r['condition']==k or k=='mix')]
        if not sample:
            continue
        valid=[x for x in sample if x['valid']]
        hits=sum(x['alert'] for x in valid)
        n=len(valid)
        attempts=len(sample)
        lo,hi=exact(hits,n)
        alt=[x for x in valid if x['direct_alert'] is not None]
        audit=[x for x in valid if x['audit'] and not x['required'] and x['full_alert'] is not None]
        rec=dict(seconds=d,condition=k,attempts=attempts,valid=n,alerts=hits,rate=hits/n if n else None,
             lo=lo,hi=hi,worst_low=(hits+attempts-n)/attempts,worst_high=hits/attempts,
             required=sum(x['required'] for x in sample),actual=sum(x['second_run'] for x in sample),
             direct_available=len(alt),direct_disagree=sum(x['direct_alert']!=x['alert'] for x in alt),
             audit_stops=len(audit),audit_disagree=sum(x['full_alert']!=x['alert'] for x in audit))
        for field in ('package_j','wall_s','observed_package_j','observed_wall_s'):
            rec[field]=st.mean(x[field] for x in sample)
        for field in ('first_log','first_power','first_rate'):
            data=[x[field] for x in sample if x[field] is not None]
            rec[field+'_pct']=pct(st.mean(data)) if data else None
        summaries.append(rec)
    write('policy.csv',summaries)
    contrasts=[]
    for k in ('sham','lower','upper'):
        data={(x['matched'],x['seconds']):x for x in decisions if x['complete'] and x['condition']==k}
        matched=[(a,data[i,45]) for (i,d),a in data.items() if d==30 and (i,45) in data]
        good=[(a,b) for a,b in matched if a['valid'] and b['valid']]
        if not good:
            continue
        contrasts.append(dict(condition=k,sets=len(matched),both_valid=len(good),
            only_30=sum(a['alert']>b['alert'] for a,b in good),only_45=sum(a['alert']<b['alert'] for a,b in good),
            both=sum(a['alert']*b['alert'] for a,b in good),neither=sum(1-max(a['alert'],b['alert']) for a,b in good),
            delta_alert_pp=100*st.mean(b['alert']-a['alert'] for a,b in good),
            delta_cost_j=st.mean(b['package_j']-a['package_j'] for a,b in matched),
            delta_wall_s=st.mean(b['wall_s']-a['wall_s'] for a,b in matched)))
    write('matched.csv',contrasts)
    scenarios=[]
    calibration=next(r['package_j'] for r in costs if r['scope']=='calibration')
    e=next(r['j_unit'] for r in refs if r['stage']=='calibration')
    r=frozen['controls']['upper']['change_pct']/100
    for d in (30,45):
        rows={x['condition']:x for x in summaries if x['seconds']==d}
        if not {'upper','sham','lower'}<=set(rows):
            continue
        high=rows['upper']
        q=high['worst_high']
        qlo,qhi=exact(high['alerts'],high['attempts'])
        for p,f,negative,h in product((.001,.01,.05),(.5,1.),('sham','lower'),(0,100,1000,10000)):
            c=high['package_j']*p+rows[negative]['package_j']*(1-p)
            total=c+(calibration/h if h else 0)
            def volume(rate):
                return total/(p*rate*f*e*r) if rate else math.inf
            scenarios.append(dict(seconds=d,prevalence=p,fix=f,negative=negative,horizon=h,base_j=c,
                calibration_j=calibration,charged_j=total,proxy_j=e,change=r,q=q,qlo=qlo,qhi=qhi,
                operations=volume(q),favorable_q=volume(qhi),adverse_q=volume(qlo)))
    write('break-even.csv',scenarios)
