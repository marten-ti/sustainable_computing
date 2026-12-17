"""Paper figures from the aggregate CSV files."""
import csv
from pathlib import Path
import math
import sys
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter

root=Path(sys.argv[1])
figdir=root/'figures'
figdir.mkdir(exist_ok=True)
navy,sea,rust,grey='#214C73','#007969','#B6482E','#566673'
plt.rcParams.update({'axes.spines.top':False,'axes.spines.right':False,'axes.spines.left':False,
        'axes.edgecolor':'#A0ADBA','axes.labelcolor':'#2C4052','text.color':'#193348',
        'axes.titleweight':'bold','axes.titlepad':12,'axes.titlesize':12,'font.size':10,
        'legend.frameon':False,'axes.axisbelow':True,'ytick.major.size':0})


def read(name):
    with (root/name).open() as f:
        return list(csv.DictReader(f))


def get(rows,**filters):
    x,=[r for r in rows if all(r[k]==str(v) for k,v in filters.items())]
    return x


def save(fig,name):
    fig.savefig(figdir/(name+'.png'),dpi=165,bbox_inches='tight',facecolor='white')
    plt.close(fig)


def transfer():
    fig,axes=plt.subplots(1,2,figsize=(11,4.0),layout='constrained')
    calibration=read('calibration-estimates.csv')
    primary=read('decisions.csv')
    for ax,condition,title in zip(axes,('low','high'),('139 extra hashes per order','176 extra hashes per order')):
        ax.axvline(5,ls='--',color=rust,lw=1.5)
        for u,y,color in [(1,3,navy),(3,0,sea)]:
            r=get(calibration,users=u,condition=condition)
            ax.plot([float(r['lo_pct']),float(r['hi_pct'])],[y+2]*2,color=color,lw=2)
            ax.scatter([float(r['change_pct'])],[y+2],color=color,s=64,zorder=4)
            for d,dy in [(30,1),(45,0)]:
                values=[100*math.expm1(float(k['log_effect'])) for k in primary
                        if k['policy']=='always' and k['users']==str(u) and k['seconds']==str(d)
                        and k['condition']==condition and k['valid']=='1']
                ax.scatter(values,[y+dy+(i%3-1)*.10 for i in range(len(values))],s=24,color=color,alpha=.58,lw=0)
                if values:
                    mean=100*math.expm1(sum(math.log1p(a/100) for a in values)/len(values))
                    ax.scatter([mean],[y+dy],s=70,color=color,marker='D',edgecolor='white',zorder=4)
        ax.axhline(2.5,lw=.9,color='#c4d2da')
        ax.set(title=title,yticks=range(6),yticklabels=['45 s','30 s','3 users · 60 s','45 s','30 s','1 user · 60 s'],
               xlabel='Change in package J per checkout',ylim=(-.5,5.55))
        ax.xaxis.set_major_formatter(PercentFormatter(100,1))
        ax.grid(axis='x',color='#e0e8ed')
    limits=[ax.get_xlim() for ax in axes]
    for ax in axes:
        ax.set_xlim(min(x[0] for x in limits),max(x[1] for x in limits))
    save(fig,'transfer')


def outcomes():
    table=read('policy-summary.csv')
    fig,axes=plt.subplots(1,3,figsize=(12,4),layout='constrained')
    cells=[(1,30),(1,45),(3,30),(3,45)]
    for ax,level,title in zip(axes,('sham','low','high'),('Sham','K = 139','K = 176')):
        for i,(u,d) in enumerate(cells):
            color=navy if u==1 else sea
            r=get(table,condition=level,users=u,seconds=d,policy='conditional')
            m,l,h=(100*float(r[k]) for k in ('rate','lo','hi'))
            ax.plot([l,h],[i,i],color=color,lw=2)
            ax.scatter([m],[i],color=color,s=58,zorder=3)
            ax.annotate(f"{r['alerts']}/{r['valid']}",(m,i),xytext=(0,10),textcoords='offset points',
                        ha='center',color=color,weight='bold')
        ax.set(yticks=range(4),yticklabels=[f'{u} user{"s" if u>1 else ""} · {d} s' for u,d in cells] if ax==axes[0] else [],
               xlim=(-7,107),ylim=(3.55,-.75),title=title,xticks=[0,25,50,75,100],xlabel='Alert probability')
        ax.xaxis.set_major_formatter(PercentFormatter(100,0))
        ax.grid(axis='x',color='#e0e8ed')
        ax.axhline(1.5,color='#c4d2da',lw=.8)
    save(fig,'alerts')


def costs():
    table=read('policy-summary.csv')
    fig,axes=plt.subplots(1,2,figsize=(11.5,4.2),layout='constrained')
    cells=[(1,30),(1,45),(3,30),(3,45)]
    for ax,key,title,scale in zip(axes,('mean_j','mean_wall_s'),('Package energy per attempt (kJ)','Wall time per attempt (s)'),(1000,1)):
        for idx,(p,c,label) in enumerate([('single',navy,'Single'),('conditional',sea,'Conditional'),('always','#9AADC0','Always repeat')]):
            values=[float(get(table,users=u,seconds=d,condition='mix',policy=p)[key])/scale for u,d in cells]
            ax.barh([i+(idx-1)*.23 for i in range(4)],values,height=.2,color=c,label=label)
        ax.set(title=title,yticks=range(4),yticklabels=[f'{u} user{"s" if u>1 else ""} · {d} s' for u,d in cells],
               ylim=(3.55,-.55))
        ax.grid(axis='x',color='#e0e8ed')
        ax.legend(loc='upper center',bbox_to_anchor=(.5,-.06),ncol=3,fontsize=9)
    save(fig,'costs')


def economics():
    table=read('break-even.csv')
    fig,ax=plt.subplots(figsize=(9.6,3.8),layout='constrained')
    for i,(d,p,label) in enumerate([(30,'single','30 s · Single'),(30,'conditional','30 s · Conditional'),
                 (30,'always','30 s · Always'),(45,'single','45 s · Single'),
                 (45,'conditional','45 s · Conditional'),(45,'always','45 s · Always')]):
        r=get(table,users=3,seconds=d,policy=p,prevalence=.01,fix=.5,near=0)
        if not r['operations']:
            plt.close(fig)
            return
        color=navy if d==30 else sea
        m,l,h=[float(r[k])/1e6 for k in ('operations','favorable_q','adverse_q')]
        ax.plot([l,h],[i,i],color=color,lw=2,alpha=.72)
        ax.scatter([m],[i],color=color,s=52,zorder=3)
        ax.annotate(f'{m:.1f} M',(m,i),xytext=(8,5),textcoords='offset points',color=color,fontsize=9)
    ax.set_xscale('log')
    ax.set(yticks=range(6),yticklabels=[f'{d} s · {label}' for d in [30,45] for label in ('Single','Conditional','Always repeat')],
           xticks=[40,100,300,1000,3000,10000],xticklabels=['40 M','100 M','300 M','1 B','3 B','10 B'],
           xlabel='Affected checkouts per regression to recover test energy (log scale)',ylim=(5.7,-.7))
    ax.minorticks_off()
    ax.grid(axis='x',color='#dfe6ec')
    ax.axhline(2.5,color='#c4d2da',lw=.8)
    save(fig,'payback')


if __name__=='__main__':
    transfer()
    outcomes()
    costs()
    economics()
