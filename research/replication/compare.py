"""Exploratory accounting identity for the same three-shopper doses across sessions."""
from pathlib import Path
import math
import statistics as st
import sys
import csv
from schedule import DOSE
from inference import pct

OLD=Path(__file__).resolve().parents[1]/'validity/study-2026-12-17/study'


def read(path):
    with path.open() as f:
        return list(csv.DictReader(f))


def comparison(new):
    rows=[]
    for d in (OLD,new):
        samples=[r for r in read(d/'arms.csv') if r['stage']=='calibration' and r.get('users','3')=='3']
        rows.append(samples)
    data=[]
    for k in DOSE:
        parts=[]
        for samples in rows:
            vals={}
            for role in ('ref','cand'):
                a=[r for r in samples if r.get('kind',r['condition'])==k and r['role']==role]
                assert len(a)==(24 if k in ('lower','upper') else 12)
                for col in ('j_per_checkout','package_w','throughput'):
                    vals[role+'_'+col]=st.mean(math.log(float(r[col])) for r in a)
            parts.append(vals)
        x,y=parts
        out=dict(condition=k,k=DOSE[k])
        for z in x:
            out['night_'+z]=math.exp(x[z])
            out['day_'+z]=math.exp(y[z])
            out['shift_'+z+'_pct']=pct(y[z]-x[z])
        a,b=[r['cand_j_per_checkout']-r['ref_j_per_checkout'] for r in parts]
        out.update(night_change_pct=pct(a),day_change_pct=pct(b),change_pp=pct(b)-pct(a),
                 numerator_log_pp=100*(y['cand_j_per_checkout']-x['cand_j_per_checkout']),
                 denominator_log_pp=100*(x['ref_j_per_checkout']-y['ref_j_per_checkout']),
                 change_log_pp=100*(b-a))
        assert math.isclose(out['numerator_log_pp']+out['denominator_log_pp'],out['change_log_pp'],abs_tol=1e-10)
        data.append(out)
    with (new/'session-comparison.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,list(data[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(data)
    for r in data:
        print(r['condition'],*(round(r[k],5) for k in ('night_ref_j_per_checkout','day_ref_j_per_checkout',
            'night_cand_j_per_checkout','day_cand_j_per_checkout','numerator_log_pp','denominator_log_pp','change_log_pp')))


if __name__=='__main__':
    comparison(Path(sys.argv[1])/'study')
