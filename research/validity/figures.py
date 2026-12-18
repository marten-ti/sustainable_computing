"""Static paper figures, using recorded case and block rows only."""
import sys
import math
import statistics as st
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
import numpy as np
from secondary import read, OLD
from inference import pct

INK='#14374d'
BLUE='#116b9f'
TEAL='#087869'
ORANGE='#b44721'
PALE='#d5e0e5'
plt.rcParams.update({'font.size':10.5,'text.color':INK,'font.family':'DejaVu Sans',
    'axes.labelcolor':INK,'xtick.color':INK,'ytick.color':INK,'axes.spines.top':False,
    'axes.spines.right':False,'axes.edgecolor':'#becfd7','axes.titleweight':'bold',
    'axes.titlelocation':'left','svg.hashsalt':'validity-1hz','axes.axisbelow':True})
ROOT=Path(sys.argv[1])/'study'
DEST=ROOT/'figures'
DEST.mkdir(exist_ok=True)


def save(fig,name):
    fig.savefig(DEST/(name+'.png'),dpi=235,bbox_inches='tight',pad_inches=.09,facecolor='white')
    plt.close(fig)


def key(label,c,m='o'):
    return Line2D([],[],marker=m,linestyle='none',markersize=7,color=c,label=label)


def controls():
    estimates=read(ROOT/'estimates.csv')
    groups=read(ROOT/'groups.csv')
    fig,ax=plt.subplots(figsize=(9.2,3.8))
    ax.axvspan(3.5,4.5,color='#e7f2ef')
    ax.axvspan(5.5,6.5,color='#e7f2ef')
    ax.axvline(5,color=ORANGE,ls='--',lw=1.6)
    labels=[]
    for i,r in enumerate(x for x in estimates if x['analysis']=='primary'):
        u=r['users']
        g=[x for x in groups if x['k']==r['k'] and x['eligible']=='1']
        labels.append(f"{u} shopper{'s' if u=='3' else ''}   ·   K = {r['k']}")
        for z in g:
            x=pct(float(z['log_ratio']))
            ax.plot(x,3-i+.26+.12*((int(z['block'])%5-2)/2),'o',mec='white',mew=.35,ms=5.5,color='#698497')
        for label,y,col,mark in [('primary',3-i,BLUE,'D'),('adjacent',3-i-.23,TEAL,'s')]:
            v,=[x for x in estimates if x['analysis']==label and x['k']==r['k']]
            ax.plot([float(v['lo_pct']),float(v['hi_pct'])],[y,y],color=col,lw=2.3)
            ax.plot(float(v['change_pct']),y,marker=mark,color=col,mec='white',mew=.5,ms=7)
    ax.set_yticks(range(4),labels[::-1])
    ax.set(xlim=(2.9,8.85),ylim=(-.53,3.57),xlabel='Change in package joules per successful checkout (%)')
    ax.set_xticks(np.arange(3,8.6,.5))
    ax.grid(axis='x',color=PALE,alpha=.6)
    ax.axhline(1.51,color=PALE)
    ax.legend(handles=[key('Individual block','#698497'),key('12 blocks',BLUE,'D'),key('6 adjacent pairs of blocks',TEAL,'s')],
              loc='lower center',bbox_to_anchor=(.5,1.005),frameon=False,ncol=3,fontsize=10)
    save(fig,'controls')


def context():
    rows=read(ROOT/'exploratory-monitor-power.csv')
    fig,(ax,bx)=plt.subplots(1,2,figsize=(10,3.65),gridspec_kw={'width_ratios':[1.34,1]})
    for k,color,label,marker in [('none','#96acb8','No overlap','.'),('write',BLUE,'Write and checkpoint','o'),
                                 ('compaction',ORANGE,'Also compaction','D')]:
        sub=[r for r in rows if r['episode']==k]
        ax.scatter([float(r['prometheus_w']) for r in sub],[float(r['direct_unit_vs_median_pct']) for r in sub],
                  color=color,s=15 if k=='none' else 34,alpha=.55 if k=='none' else 1,marker=marker,
                  edgecolor='white' if k!='none' else 'none',linewidth=.45,label=f'{label} ({len(sub):,})')
    ax.set(xlabel='Mean attributed Prometheus power (W)',ylabel='Direct J/order vs. stratum median (%)',
           xlim=(.04,2.4),ylim=(-2.95,5.5))
    ax.axhline(0,color=PALE,lw=.9,zorder=0)
    ax.set_title('A   All valid 1 Hz arms',pad=10,fontsize=12)
    ax.legend(loc='upper left',frameon=False,fontsize=8.6)
    x=read(ROOT/'exploratory-prometheus.csv')
    ids=['v10-u3-upper-p1-cand','v10-u3-upper-p2-cand']
    for i,(ident,c,name) in enumerate(zip(ids,[BLUE,ORANGE],['First candidate','Second candidate'])):
        data=[r for r in x if r['id']==ident]
        bx.bar(np.arange(3)+.36*(i-.5),[float(r['mean_attributed_w']) for r in data],.34,color=c,label=name)
    bx.set_xticks(range(3),['0–20','20–40','40–60'])
    bx.set(xlabel='Seconds from measurement start',ylabel='Attributed Prometheus power (W)',ylim=(0,6))
    bx.grid(axis='y',color=PALE)
    bx.set_title('B   Block 10, K = 203',pad=10,fontsize=12)
    bx.legend(frameon=False,fontsize=8.8)
    fig.subplots_adjust(wspace=.35)
    save(fig,'maintenance')


def matched():
    sample=[r for r in read(OLD/'decisions.csv') if r['policy']=='always' and r['condition']=='high']
    fig,axes=plt.subplots(1,2,figsize=(9.5,3.55),sharey=True)
    for ax,u in zip(axes,('1','3')):
        sub=[r for r in sample if r['users']==u]
        ax.axhline(5,ls='--',color=ORANGE,lw=1.3)
        for i in sorted({int(x['matched']) for x in sub}):
            y=[pct(float(next(x['log_effect'] for x in sub if int(x['matched'])==i and x['seconds']==d)))
               for d in ('30','45')]
            changed=(y[0]>5)!=(y[1]>5)
            ax.plot([0,1],y,'o-',color=BLUE if changed else '#92a7b3',lw=1.6 if changed else 1.1,ms=5,
                    markeredgewidth=.4,markeredgecolor='white')
        ax.set_xticks([0,1],['30 seconds','45 seconds'])
        ax.set_xlim(-.18,1.18)
        ax.set_ylim(3.2,6.35)
        ax.set_title('One shopper' if u=='1' else 'Three shoppers',fontsize=12,pad=8)
        ax.grid(axis='y',color=PALE,lw=.75)
    axes[0].set_ylabel('Two-pair change in J/order (%)')
    fig.subplots_adjust(wspace=.12)
    save(fig,'matched')


if __name__=='__main__':
    controls()
    context()
    matched()
