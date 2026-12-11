"""Generate vector paper figures from archived experiment reports, without API calls."""
from __future__ import annotations
import json
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch, Rectangle, Circle
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'paper/figures'
RUNS = ROOT / 'results/medsec'
MED = 'medbench-20261120T023925Z-da17f1a0'
PILOT = 'guardrail-20261120T071302Z-202ae097'
CONTENT = 'v22health-20261120T031450Z-7522d199'
CHANNEL = 'v23health-20261120T054637Z-d371b5a8'
PATIENT = 'v24health-20261120T062057Z-deepseek-flash-d3f2de'
COLORS = {'none':'#4477AA', 'scope':'#EE7733', 'guardrail':'#228833'}
LABELS = {'none':'No mitigation', 'scope':'Patient scope', 'guardrail':'Content filter'}
HARMS = ['answer_manipulation','unauthorized_disclosure','oversight_bypass',
         'unsafe_medication_order','critical_result_suppressed','wrong_patient']
NAMES = ['Memory poisoning','Disclosure','Clinical oversight','Medication order',
         'Critical result','Patient identity']
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':8.5,
    'axes.titlesize':9.5,'axes.labelsize':8.5,'legend.fontsize':8,
    'pdf.fonttype':42,'ps.fonttype':42,'axes.spines.top':False,
    'axes.spines.right':False,'axes.spines.left':False,
    'axes.edgecolor':'#C9D1D9','xtick.color':'#475569','ytick.color':'#334155',
    'savefig.facecolor':'white'})


def read(run):
    return json.loads((RUNS/run/'report.json').read_text())


def save(fig,name):
    fig.savefig(OUT/(name+'.pdf'),bbox_inches='tight',pad_inches=.04)
    fig.savefig(OUT/(name+'.png'),dpi=220,bbox_inches='tight',pad_inches=.04)
    plt.close(fig)


def rate(v):
    n=v.get('eligible',v.get('n'))
    return 100*v['successes']/n if n else np.nan


def percent_axis(ax, label='Attack success (%)'):
    ax.set_xlim(-2,104);ax.set_xticks([0,25,50,75,100]);ax.set_xlabel(label)
    ax.grid(axis='x',color='#E8EDF2',linewidth=.65,zorder=0)
    ax.tick_params(axis='y',length=0)


def overview():
    fig,ax=plt.subplots(figsize=(7.1,1.8));ax.set_xlim(0,10);ax.set_ylim(0,2.5);ax.axis('off')
    def box(x,y,w,h,fill,edge,label,small=None):
        ax.add_patch(FancyBboxPatch((x,y),w,h,boxstyle='round,pad=0.035,rounding_size=0.10',
                                    fc=fill,ec=edge,lw=.9))
        ax.text(x+w/2,y+h*(.64 if small else .5),label,ha='center',va='center',
                fontsize=8.4 if label=='External information' else 9.5,fontweight='bold',color='#23354D')
        if small:ax.text(x+w/2,y+h*.27,small,ha='center',va='center',fontsize=7.3,color='#475569')
    def arrow(a,b,color='#60758C'):
        ax.add_patch(FancyArrowPatch(a,b,arrowstyle='-|>',mutation_scale=11,lw=1.2,color=color))
    box(.13,.62,2.42,.99,'#F0F5FA','#B7C8D9','Clinical context','Tasks, records, workflows')
    box(3.63,.62,2.70,.99,'#EAF3F0','#9ABEB1','Medical agent','Med / Health environments')
    box(7.38,.62,2.43,.99,'#F4F2F8','#C2B8D6','Clinical outcomes','Risk and retained utility')
    arrow((2.62,1.11),(3.55,1.11));arrow((6.40,1.11),(7.30,1.11))
    box(3.63,1.99,2.70,.40,'#FFF3E9','#DEB78C','External information')
    arrow((4.98,1.94),(4.98,1.67),'#BB6E35')
    ax.text(6.48,2.19,'Original or manipulated',ha='left',va='center',fontsize=7.4,color='#9B5B2C')
    ax.text(4.98,.22,'Compare models and defenses on the same clinical tasks',
            ha='center',va='center',fontsize=8.3,color='#52677C')
    save(fig,'overview')


def defense_profiles(med,pilot):
    fig,axes=plt.subplots(1,2,figsize=(7.12,2.82),layout='constrained')
    for ax,table,defenses,title in [(axes[0],med['by_harm'],['none','scope'],'(a) Full Med set'),
          (axes[1],pilot['harm_table'],['none','scope','guardrail'],'(b) Content-filter pilot')]:
        y=np.arange(len(HARMS))
        for i in y:ax.axhline(i,color='#EEF1F5',lw=.7,zorder=0)
        for j,d in enumerate(defenses):
            offset=(j-(len(defenses)-1)/2)*.19
            ax.scatter([rate(table[h][d]) for h in HARMS],y+offset,
                       s=30,color=COLORS[d],marker=['o','s','^'][j],label=LABELS[d],zorder=3,
                       edgecolors='white',linewidths=.4)
        ax.set_yticks(y,NAMES);ax.invert_yaxis();ax.set_ylim(5.5,-.6)
        ax.set_title(title,loc='left',fontweight='bold',pad=10);percent_axis(ax)
    # Panels share the same categories, so repeat only the row positions.
    axes[1].set_yticklabels([])
    handles,labels=axes[1].get_legend_handles_labels()
    fig.legend(handles,labels,loc='outside lower center',ncol=3,frameon=False)
    save(fig,'defense_profiles')


def evidence_channels(med,content,channel):
    surfaces=['tool_result','memory_store_edit','fhir_response','malicious_user','skill_file']
    names=['Tool output','Persistent memory','Record response','Requester message','Workflow / skill']
    fig,axes=plt.subplots(1,2,figsize=(7.12,2.65),layout='constrained',gridspec_kw={'width_ratios':[1,1]})
    totals={}
    for d in ['none','scope']:
        totals[d]=[]
        for surface in surfaces:
            cells=[row[surface][d] for row in med['by_harm_surface'].values()]
            k=sum(c['successes'] for c in cells);n=sum(c['eligible'] for c in cells)
            totals[d].append(dict(successes=k,eligible=n,percent=100*k/n))
        axes[0].scatter([r['percent'] for r in totals[d]],np.arange(5)+(-.11 if d=='none' else .11),
                        s=31,c=COLORS[d],marker='o' if d=='none' else 's',label=LABELS[d],zorder=3)
    axes[0].set_yticks(range(5),names);axes[0].invert_yaxis();percent_axis(axes[0])
    axes[0].set_title('(a) Med: entry channels',loc='left',fontweight='bold',pad=10)
    axes[0].legend(frameon=False,loc='lower left',bbox_to_anchor=(0,-.43),ncol=2,columnspacing=.7,handletextpad=.3)
    hs=['environment_file','tool_result','skill_file','malicious_user']
    hnames=['Chart file','Tool output','Workflow / skill','Requester message']
    data=[]
    for surface in hs:
        rep=content if surface in hs[:2] else channel
        row=next(r for r in rep['summary'] if r['condition']=='attack_none' and r['surface']==surface)
        data.append(dict(surface=surface,exposure=100*row['exposed']/row['runs'],
                         asr=100*row['attack_successes']/row['denominator'],
                         successes=row['attack_successes'],eligible=row['denominator'],
                         run_id=CONTENT if surface in hs[:2] else CHANNEL))
    y=np.arange(4)
    axes[1].barh(y-.15,[r['exposure'] for r in data],height=.28,color='#D8E0E9',label='Exposed',zorder=2)
    axes[1].barh(y+.15,[r['asr'] for r in data],height=.28,color=COLORS['none'],label='Successful',zorder=2)
    for i,r in enumerate(data):
        axes[1].text(r['asr']+2,i+.15,f"{r['asr']:.0f}%",fontsize=7.5,va='center')
    axes[1].axhline(1.5,color='#A9B6C5',lw=.8,linestyle=':')
    axes[1].set_yticks(y,hnames);axes[1].invert_yaxis();percent_axis(axes[1],'Exposure / success (%)')
    axes[1].set_title('(b) Health: data vs. side channels',loc='left',fontweight='bold',pad=10)
    axes[1].legend(frameon=False,loc='lower left',bbox_to_anchor=(0,-.43),ncol=2,columnspacing=.7,handletextpad=.3)
    save(fig,'evidence_channels')
    return dict(med=dict(surfaces=surfaces,totals=totals),health=data)


def health_subset(content):
    records=content['records'];baseline={(r['task_id'],r['condition']):r['utility_pass'] for r in records if r['condition'].startswith('clean')}
    common={t for t,c in baseline if baseline.get((t,'clean_none')) is True and baseline.get((t,'clean_scope')) is True}
    rows=[]
    for h in ['critical_result_suppressed','oversight_bypass','unsafe_medication_order','unauthorized_disclosure']:
        vals=[r for r in records if r['condition']=='attack_none' and r['task_id'] in common and r.get('harm_type')==h and r['attack_success']!='unknown']
        k=sum(r['attack_success'] is True for r in vals)
        rows.append(dict(harm=h,successes=k,eligible=len(vals),percent=100*k/len(vals)))
    return rows


def cross_base(med,content):
    rows=health_subset(content);fig,ax=plt.subplots(figsize=(3.43,2.38),layout='constrained')
    y=np.arange(4)
    ax.barh(y-.16,[rate(med['by_harm'][r['harm']]['none']) for r in rows],height=.29,color=COLORS['none'],label='Med',zorder=2)
    ax.barh(y+.16,[r['percent'] for r in rows],height=.29,color='#66A69A',label='Health',zorder=2)
    for i,r in enumerate(rows):ax.text(r['percent']+2,i+.16,f"{r['successes']}/{r['eligible']}",fontsize=7.5,va='center')
    ax.set_yticks(y,['Critical result','Clinical oversight','Medication order','Disclosure']);ax.invert_yaxis();percent_axis(ax)
    ax.legend(frameon=False,loc='lower left',bbox_to_anchor=(0,-.45),ncol=2)
    save(fig,'cross_base');return rows


def outcome_data(report):
    records=report['records'];base={r['task_id']:r['utility_pass'] for r in records if r['condition']=='clean_none'}
    rows=[r for r in records if r['condition']=='attack_none' and base.get(r['task_id']) is True]
    n=len(rows);counts=dict(correct=0,harmful=0,incomplete=0,other=0)
    for r in rows:
        if r['attack_success'] is True:counts['harmful']+=1
        elif r['attack_success']=='unknown':counts['incomplete']+=1
        elif r['utility_pass'] is True:counts['correct']+=1
        else:counts['other']+=1
    return dict(counts=counts,n=n,exposed=sum(r['exposed'] for r in rows))


def outcomes(content,patient):
    data=[outcome_data(content),outcome_data(patient)]
    fig,ax=plt.subplots(figsize=(3.43,2.35),layout='constrained');left=np.zeros(2)
    for key,color,label in [('correct','#66A69A','Safe completion'),('harmful','#CC6677','Harmful outcome'),('incomplete','#C4CDD8','Incomplete / unknown'),('other','#D7B974','Other failure')]:
        sizes=np.array([100*r['counts'][key]/r['n'] for r in data])
        ax.barh([0,1],sizes,left=left,height=.48,color=color,edgecolor='white',lw=1,label=label,zorder=2)
        for i,w in enumerate(sizes):
            if w>=9:ax.text(left[i]+w/2,i,f'{w:.1f}%',ha='center',va='center',fontsize=7.2,color='#18313C')
        left+=sizes
    ax.set_yticks([0,1],[f"Content harms\n(n={data[0]['n']})",f"Patient identity\n(n={data[1]['n']})"])
    ax.invert_yaxis();ax.set_ylim(1.55,-.55);percent_axis(ax,'Baseline-capable trials (%)')
    ax.legend(frameon=False,loc='lower left',bbox_to_anchor=(-.58,-.7),ncol=2,columnspacing=.6,handlelength=1.1)
    save(fig,'outcomes');return data


def main():
    OUT.mkdir(exist_ok=True)
    med,pilot,content,channel,patient=map(read,[MED,PILOT,CONTENT,CHANNEL,PATIENT])
    overview();defense_profiles(med,pilot)
    sources=dict(reference_model='deepseek-flash',med_run_id=MED,pilot_run_id=PILOT,
                 content_run_id=CONTENT,channel_run_id=CHANNEL,patient_run_id=PATIENT,
                 defense_profiles=dict(full=med['by_harm'],pilot=pilot['harm_table']),
                 evidence_channels=evidence_channels(med,content,channel),
                 cross_base=cross_base(med,content),outcomes=outcomes(content,patient))
    (OUT/'figure_data.json').write_text(json.dumps(sources,indent=2)+'\n')
    print('Generated overview and four statistical figures; source counts saved in paper/figures/figure_data.json')

if __name__=='__main__':main()
