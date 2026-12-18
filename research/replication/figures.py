"""Plot registered estimates and event-level contrasts, retaining all observations."""
from datetime import datetime, timezone
from pathlib import Path
import sys
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from compare import read, OLD
from inference import pct

INK='#14374d'
BLUE='#116b9f'
TEAL='#087869'
ORANGE='#b44721'
PALE='#d5e0e5'
plt.rcParams.update({'font.size':10.5,'text.color':INK,'font.family':'DejaVu Sans',
    'axes.labelcolor':INK,'xtick.color':INK,'ytick.color':INK,'axes.spines.top':False,
    'axes.spines.right':False,'axes.edgecolor':'#becfd7','axes.titleweight':'bold',
    'axes.titlelocation':'left','axes.axisbelow':True})
ROOT=Path(sys.argv[1])/'study'
DEST=ROOT/'figures'
DEST.mkdir(exist_ok=True)


def save(fig,name):
    fig.savefig(DEST/(name+'.png'),dpi=240,bbox_inches='tight',pad_inches=.1,facecolor='white')
    plt.close(fig)


def calibration():
    fig,axes=plt.subplots(1,2,figsize=(9.5,3.55),sharey=True)
    for i,(k,target) in enumerate(((136,4),(203,6))):
        ax=axes[i]
        ax.axvspan(target-.5,target+.5,color='#e7f2ef')
        ax.axvline(target,color='#89b6a9',ls=':',lw=1)
        ax.axvline(5,color=ORANGE,ls='--',lw=1.5)
        for j,(d,c,mark) in enumerate([(OLD,'#6a7e8a','o'),(ROOT,BLUE,'D')]):
            row,=[r for r in read(d/'estimates.csv') if int(r['k'])==k and r.get('method',r.get('analysis'))=='primary']
            data=[pct(float(r.get('effect',r.get('log_ratio'))))
                  for r in read(d/('groups.csv' if d==OLD else 'calibration-blocks.csv'))
                  if int(r['k'])==k and int(r['eligible'])]
            y=1-j
            z=float(row['change_pct'])
            ax.scatter(data,[y+.23+.06*(b%3) for b in range(len(data))],c=c,alpha=.72,s=19,
                       edgecolor='white',linewidth=.4)
            ax.plot([float(row['lo_pct']),float(row['hi_pct'])],[y,y],color=c,lw=2.2)
            ax.plot(z,y,marker=mark,color=c,ms=7)
            ax.text(z,y-.16,f'{z:.3f}%',ha='center',va='top',color=c,fontsize=10,weight='bold')
        ax.set_ylim(-.48,1.58)
        ax.set_yticks([0,1],['Daytime','Overnight'])
        ax.set_xlabel('Change in package J/order (%)')
        ax.set_title(f'Target +{target}%   ·   K = {k}',fontsize=12,pad=8)
        ax.grid(axis='x',color=PALE,alpha=.65)
    axes[0].set_xlim(2.94,5.55)
    axes[0].set_xticks([3,3.5,4,4.5,5,5.5])
    axes[1].set_xlim(4.85,8.85)
    axes[1].set_xticks([5,5.5,6,6.5,7,7.5,8,8.5])
    fig.subplots_adjust(wspace=.12)
    save(fig,'replication')


def monitoring():
    rows=read(ROOT/'probe-contrasts.csv')
    fig,(a,b)=plt.subplots(1,2,figsize=(9.6,3.55),gridspec_kw={'width_ratios':[1.4,1]})
    probes=read(ROOT/'probe-pairs.csv')
    for ax in (a,b):
        ax.axhline(0,color='#899ba7',lw=.8)
        ax.grid(axis='y',color=PALE,alpha=.7)
    for i,r in enumerate(rows):
        sub=[x for x in probes if x['event']==r['event']]
        c=ORANGE if int(r['compactions']) else BLUE
        for j,x in enumerate(sub):
            a.scatter(i+(j-1)*.21,pct(float(x['effect'])),c=c if j==1 else '#899ba7',
                      marker='D' if j==1 else 'o',s=48 if j==1 else 28,zorder=3)
        a.plot([i-.21,i+.21],[float(r['flanks_pct'])]*2,lw=1,color='#899ba7',ls=':')
        b.bar(i,float(r['effect_pct']),width=.54,color=c)
        b.plot(i,float(r['meter_pct']),marker='_',ms=12,mew=2.2,color=INK)
        b.annotate(f"{float(r['effect_pct']):+.2f}",(i,float(r['effect_pct'])),xytext=(0,6),
                   textcoords='offset points',ha='center',color=INK,fontsize=9.5)
    labels=[datetime.fromtimestamp(float(r['scheduled']),timezone.utc).strftime('%H:%M') for r in rows]
    for ax in (a,b):
        ax.set_xticks(range(len(labels)),labels)
        ax.set_xlabel('Scheduled event (UTC)')
        ax.set_xlim(-.55,len(labels)-.45)
        ax.margins(y=.23)
    a.set_title('A   Target vs. partner',fontsize=12,pad=8)
    a.set_ylabel('Change in package J/order (%)')
    b.set_title('B   Adjusted for both flanks',fontsize=12,pad=8)
    b.set_ylabel('Event contrast (%)')
    fig.subplots_adjust(wspace=.28)
    items = [Line2D([],[],marker=m,ls='none',color=c,label=l,ms=ms,mew=w) for m,c,l,ms,w in [
        ('o','#899ba7','Four minutes before / after',5,1),('D',BLUE,'Scheduled write',6,1),
        ('D',ORANGE,'Write with compaction',6,1),('_',INK,'Direct reader in B',11,2)]]
    fig.legend(handles=items,loc='upper center',bbox_to_anchor=(.5,-.06),frameon=False,
               ncol=4,fontsize=9.5,columnspacing=1.6,handletextpad=.2)
    save(fig,'scheduled')


if __name__=='__main__':
    calibration()
    if (ROOT/'probe-contrasts.csv').exists():
        monitoring()
