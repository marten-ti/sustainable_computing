"""Offline design and scoring. Run from a fresh study directory."""
import csv, math, statistics as st, random, sys, json, hashlib
from pathlib import Path
from collections import defaultdict
D=[15,30,60,120,300]
def read(path):
    with open(path,newline='') as f: return list(csv.DictReader(f))
def write(path,rows):
    with open(path,'x',newline='') as f:
        out=csv.DictWriter(f,fieldnames=list(rows[0]))
        out.writeheader()
        out.writerows(rows)
def positive(v):
    x=float(v)
    if not math.isfinite(x) or x<=0: raise ValueError(v)
    return x
def energy(r):
    return positive(r['package_j'])/positive(int(r['checkouts']))
def baseline():
    rng=random.Random(20261214)
    return [dict(id=f'b{b:02}-{t}',block=b,seconds=t,arm='A',seed=20261119)
            for b in range(1,17) for t in rng.sample(D,5)]
def select():
    path='baseline-results.csv'
    rows=read(path)
    by={r['id']:r for r in rows}
    if len(by)!=len(rows) or set(by)!={r['id'] for r in baseline()}: raise ValueError('Check baseline IDs')
    good=[b for b in range(1,17) if all(by[f'b{b:02}-{t}']['status']=='ok' for t in D)]
    if len(good)<12: raise ValueError('Insufficient complete blocks')
    stats={}
    sim=[]
    for t in D:
        rs=[by[f'b{b:02}-{t}'] for b in good]
        x=list(map(energy,rs))
        cv=st.stdev(x)/st.mean(x)
        wall=st.mean(positive(r['wall_s']) for r in rs)
        stats[t]=dict(wall_s=wall,cv=cv,efficiency=wall*cv**2)
        for k in (1,2):
            for pct in (0.5,1,2,5):
                rng=random.Random(20261215)
                hits=0
                for _ in range(10000):
                    a=rng.sample(x,2*k)
                    delta=sum(math.log(a[i+k]/a[i]) for i in range(k))/k
                    hits+=delta+math.log1p(pct/100)>math.log1p(.01)
                sim.append(dict(seconds=t,pairs=k,shift_pct=pct,modeled_rate=hits/10000))
    rank=lambda key:sorted(D,key=lambda t:(stats[t][key],t))
    winners={key:rank(key)[0] for key in ('wall_s','cv','efficiency')}
    picks=list(dict.fromkeys((t,1) for t in winners.values()))
    if len(picks)<3: picks.append((winners['wall_s'],2))
    if len(picks)<3: picks.append((rank('efficiency')[1],1))
    result=dict(baseline_sha256=hashlib.sha256(Path(path).read_bytes()).hexdigest(),
                complete_blocks=good,metrics=stats,winners=winners,policies=picks)
    with open('selection.json','x') as f: json.dump(result,f,indent=2)
    write('simulation.csv',sim)
    rng=random.Random(20261216)
    directions={}
    rows=[]
    for b in range(1,25):
        groups=[(t,k,c) for t,k in picks for c in ('AA','AB')]
        rng.shuffle(groups)
        for t,k,c in groups:
            key=t,k,c
            directions[key]=rng.randrange(2) if b%2 else 1-directions[key]
            for j in range(k):
                for i in range(2):
                    ix=i^j^directions[key]
                    rows.append(dict(id=f't{len(rows)+1:04}',block=b,seconds=t,pairs=k,
                                comparison=c,pair=j+1,role=('ref','cand')[ix],arm=c[ix],seed=20261119))
    write('test-plan.csv',rows)
    print(json.dumps(result,indent=2))
def interval(k,n):
    # Two-sided exact binomial limits by inversion.
    def lower(x):
        if x==0: return 0.
        a,b=0.,1.
        for _ in range(55):
            p=(a+b)/2
            tail=sum(math.comb(n,i)*p**i*(1-p)**(n-i) for i in range(x,n+1))
            if tail<.025: a=p
            else: b=p
        return (a+b)/2
    return lower(k),1-lower(n-k)

def score():
    plan=read('test-plan.csv')
    data=read('test-results.csv')
    by={r['id']:r for r in data}
    if len(by)!=len(data) or not set(by)<={r['id'] for r in plan}: raise ValueError('Check test IDs')
    groups=defaultdict(list)
    for r in plan:
        groups[r['seconds'],r['pairs'],r['comparison'],r['block']].append(r)
    scores=defaultdict(list)
    for (t,k,c,b),rs in groups.items():
        vals={}
        for r in rs:
            y=by.get(r['id'])
            if not y or y['status']!='ok': continue
            if y['verified_arm']!=r['arm']: raise ValueError('Arm mismatch '+r['id'])
            vals[r['pair'],r['role']]=energy(y)
        if len(vals)==2*int(k):
            scores[t,k,c].append(st.mean(math.log(vals[str(i),'cand']/vals[str(i),'ref']) for i in range(1,int(k)+1)))
    for key,s in sorted(scores.items()):
        n=len(s)
        a=sum(x>math.log1p(.01) for x in s)
        lo,hi=interval(a,n)
        print(f'{key}: {a}/{n} alerts, exact 95% CI [{lo:.1%}, {hi:.1%}], geometric change {math.expm1(st.mean(s)):+.3%}')
if __name__=='__main__':
    {'baseline':lambda:write('baseline-plan.csv',baseline()),'select':select,'score':score}[sys.argv[1]]()
