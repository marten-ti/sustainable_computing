"""Render figures using aggregate output only. No live queries."""
import csv
from pathlib import Path
import sys
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter, FuncFormatter
import numpy as np

out=Path(sys.argv[1])
figures=out/'figures'
figures.mkdir(exist_ok=True)
plt.rcParams.update({'axes.spines.top':False, 'axes.spines.right':False, 'axes.spines.left':False,
        'axes.edgecolor':'#A0ADBA','axes.labelcolor':'#2C4052','text.color':'#193348',
        'axes.titleweight':'bold','axes.titlepad':11,'axes.titlesize':12,'font.size':10,
        'legend.frameon':False, 'axes.axisbelow':True,'ytick.major.size':0,'xtick.major.size':3})
navy,sea,rust,lilac='#244D70','#007665','#B6452B','#765684'
names=['Single pair','Repeat all','Conditional']
policies=['single','repeat_all','conditional']
colors=[navy,lilac,sea]


def read(path):
    with (out/path).open() as f:
        return list(csv.DictReader(f))


def save(fig,name):
    fig.savefig(figures/(name+'.png'),dpi=180,facecolor='white',bbox_inches='tight')
    plt.close(fig)


def durations():
    data=read('B/study/estimates.csv')
    cv=read('B/study/reference-cv.csv')
    fig,axes=plt.subplots(1,3,figsize=(12.8,4.0),layout='constrained')
    xs=[10,20,30,45,60,80,100]
    for ax in axes:
        ax.grid(axis='y',color='#dfe6ec')
        ax.set(xlabel='Seconds per arm',xticks=xs,xlim=(6,104))
        ax.axvline(80,ls=':',lw=1,color='#75818B')
    def line(ax,rs,est,l,h,color,scale):
        x=[int(r['seconds']) for r in rs]
        ys=[[scale*float(r[k]) for r in rs] for k in (est,l,h)]
        ax.fill_between(x,ys[1],ys[2],color=color,alpha=.13)
        ax.plot(x,ys[0],'o-',color=color,ms=5)
    line(axes[0],[r for r in cv if r['measure']=='j_per_checkout'],'cv_pct','block_low_pct','block_high_pct',navy,1)
    axes[0].set(title='Reference CV',ylim=(0,1.05))
    axes[0].yaxis.set_major_formatter(PercentFormatter(100,1))
    for ax,level,color,title,target,limits in zip(axes[1:],('low','high'),(rust,sea),
              ('Low control alerts','High control detection'),(5,80),((0,42),(45,101))):
        line(ax,[r for r in data if r['condition']==level],'rate','lower','upper',color,100)
        ax.axhline(target,ls='--',lw=1.2,color='#5A646D')
        ax.set(title=title,ylim=limits)
        ax.yaxis.set_major_formatter(PercentFormatter(100,0))
    save(fig,'duration')


def confirmation():
    data=read('C/study/policy-summary.csv')
    fig,axes=plt.subplots(1,3,figsize=(12.5,3.8),layout='constrained',gridspec_kw={'width_ratios':[1.1,1.1,1.25]})
    for ax,level,target,title in zip(axes[:2],['low','high'],[5,80],['Low control alerts','High control detection']):
        ax.axvline(target,color='#677681',linestyle='--',lw=1.3)
        for i,(p,c) in enumerate(zip(policies,colors)):
            r=next(r for r in data if r['policy']==p and r['condition']==level)
            x,l,h=(float(r[k])*100 for k in ('rate','lower','upper'))
            ax.plot([l,h],[i,i],color=c,lw=2.3)
            ax.scatter([x],[i],s=63,color=c,zorder=3)
            ax.annotate(f"{r['alerts']}/{r['valid']}",(x,i),xytext=(0,11),textcoords='offset points',
                        ha='center',color=c,fontweight='bold')
        ax.set(xlim=(-4,104),xticks=[0,25,50,75,100],title=title,xlabel='Alert probability')
        ax.xaxis.set_major_formatter(PercentFormatter(100,0))
        ax.grid(axis='x',color='#e5ebf0')
    ax=axes[2]
    for i,(p,c) in enumerate(zip(policies,colors)):
        r=next(r for r in data if r['policy']==p and r['condition']=='mix')
        v=float(r['mean_package_j'])/1000
        ax.barh(i,v,color=c,height=.38)
        ax.text(.42,i,f"{v:.1f} kJ  /  {float(r['mean_wall_s']):.0f} s",color='white',va='center',fontweight='bold',fontsize=9)
    ax.set(title='Cost in experimental mix',xlabel='Package kJ per attempt')
    for i,ax in enumerate(axes):
        ax.set(yticks=[0,1,2],yticklabels=names if i==0 else [],ylim=(2.55,-.7))
    save(fig,'confirmation')


def payback():
    data=read('break-even.csv')
    fig,axes=plt.subplots(1,2,figsize=(10.5,4.4),layout='constrained')
    for ax,near,title in zip(axes,[0,1],['All other changes are shams','All other changes are near the boundary']):
        for p,c,label in zip(policies,colors,names):
            rs=[r for r in data if r['session']=='C' and r['policy']==p and float(r['near_share_negative'])==near
                    and float(r['fix_fraction'])==.5]
            x=[float(r['prevalence'])*100 for r in rs]
            y=[float(r['operations'])/1e6 for r in rs]
            ax.loglog(x,y,'o-',color=c,label=label,lw=2,ms=6)
        ax.set(title=title,xticks=[.1,1,5],xticklabels=['0.1%','1%','5%'],xlabel='Regression prevalence')
        ax.grid(axis='y',which='both',color='#e5ebf0')
        ax.yaxis.set_major_formatter(FuncFormatter(lambda v,pos:f'{v:g} M'))
        ax.minorticks_off()
    axes[0].set_ylabel('Affected checkouts to recover test energy')
    axes[0].legend(loc='lower left',fontsize=9)
    save(fig,'payback')


if __name__=='__main__':
    durations()
    confirmation()
    payback()
