"""Frozen assignment generator and deterministic primary gate, independent of live state."""
from datetime import datetime, timezone
from pathlib import Path
import csv
import math
from fractions import Fraction
import random
from statistics import mean
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'validity'))
from inference import estimate

SEED = 2026121802
DOSE = dict(lower=136,upper=203,anchor=176,sham=0)
SLOTS = [int(datetime(2026,12,18,h,tzinfo=timezone.utc).timestamp()) for h in (9,11,13,15)]


def pair(name,block,kind,d,reverse,j=1,matched=0,audit=0,slot=0,position=0):
    group = f'{name}-p{j}'
    return [dict(id=group+'-'+role,group=group,block=block,condition=kind,role=role,
                 arm='B' if role=='cand' and DOSE[kind] else 'A',seconds=d,users=3,
                 pair_no=j,matched=matched,audit=audit,slot=slot,position=position)
            for role in (('cand','ref') if reverse else ('ref','cand'))]


def plans():
    rng = random.Random(SEED)
    cal,probes,val = [],[],[]
    order={k:[0,1]*6 for k in DOSE}
    for x in order.values():
        rng.shuffle(x)
    for b in range(1,13):
        for k in rng.sample(list(DOSE),4):
            side=order[k].pop()
            for j in range(1+int(k in ('lower','upper'))):
                cal.extend(pair(f'c{b:02}-{k}',b,k,60,side^j,j+1))
    orientations=[(pos,rev) for pos in (1,2) for rev in (0,1)]
    rng.shuffle(orientations)
    for b,(t,(pos,rev)) in enumerate(zip(SLOTS,orientations),1):
        for j,offset in enumerate((-240,0,240),1):
            probes.extend(pair(f'e{b}-s{j}',b,'sham',60,rev,matched=j,slot=t+offset,position=pos))
    audits=['lower','upper','sham']*2
    rng.shuffle(audits)
    orders={k:[0,1]*(3 if k=='sham' else 6) for k in ('lower','upper','sham')}
    for x in orders.values():
        rng.shuffle(x)
    for b in range(1,7):
        kinds=['lower','upper','lower','upper','sham']
        rng.shuffle(kinds)
        chosen=rng.choice([i for i,k in enumerate(kinds) if k==audits[b-1]])
        for i,k in enumerate(kinds):
            side=orders[k].pop()
            matched=(b-1)*5+i+1
            for d in rng.sample([30,45],2):
                for j in (0,1):
                    val.extend(pair(f'd{b}-m{matched:02}-s{d}',b,k,d,side^j,j+1,matched,int(i==chosen)))
    assert len({r['id'] for r in cal+probes+val})==408
    return dict(calibration=cal,probe=probes,validation=val)


def write(path,rows):
    with path.open('x',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(rows[0]),lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def log_pair(rows,results):
    if any(results.get(r['id'],{}).get('status')!='ok' for r in rows):
        return None
    values={}
    for r in rows:
        result=results[r['id']]
        assert result['verified_arm']==r['arm']
        value=float(result['package_j'])/int(result['checkouts'])
        if not math.isfinite(value) or value<=0:
            raise ValueError('Invalid energy per checkout')
        values[r['role']]=value
    assert len(rows)==2 and len(values)==2
    return math.log(values['cand']/values['ref'])


def requires_repeat(rows,results):
    """Compare the recorded decimal energies exactly at the strict 4% boundary."""
    if log_pair(rows,results) is None:
        return False
    x={r['role']:Fraction(str(results[r['id']]['package_j']))/int(results[r['id']]['checkouts'])
       for r in rows}
    return x['cand']*100 > x['ref']*104


def gate(rows,results,blocks):
    record={}
    for k in ('lower','upper'):
        data={}
        for b in blocks:
            g=[r for r in rows if r['condition']==k and r['block']==b]
            assert len(g)==4 and g[0]['role']!=g[2]['role']
            x,y=log_pair(g[:2],results),log_pair(g[2:],results)
            if x is not None and y is not None:
                data[b]=mean([x,y])
        summary=estimate(data,k,10)
        record[k]=dict(block_logs=data,**{key:(num if math.isfinite(num) else None)
                                           for key,num in summary.items()})
    return dict(controls=record,passed=all(bool(x['qualified']) for x in record.values()))


if __name__=='__main__':
    for stage,rows in plans().items():
        write(HERE/(stage+'-plan.csv'),rows)
