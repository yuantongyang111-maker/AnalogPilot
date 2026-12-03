"""Create shareable scientific figures only from saved real results."""
import json
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT=Path(__file__).resolve().parents[1]


def main():
    out=ROOT/'docs/figures'
    out.mkdir(exist_ok=True)
    plt.rcParams.update({'font.size':10,'axes.spines.top':False,'axes.spines.right':False})
    records=json.loads((ROOT/'experiments/phase1/adapter_results.json').read_text( encoding='utf-8'))
    fig,axes=plt.subplots(1,2,figsize=(10,3.5))
    for record in records[:2]:
        curve=np.loadtxt(Path(record['run_dir'])/'ac_curve.dat',skiprows=1)
        label=f'Ib={record["params"]["I_Ib"]*1e6:.0f} uA'
        axes[0].semilogx(curve[:,0],curve[:,1],label=label)
        axes[1].semilogx(curve[:,0],curve[:,2],label=label)
    axes[0].axhline(0,color='gray',ls='--',lw=.7)
    for ax in axes:
        ax.set_xlabel('Frequency [Hz]'); ax.grid(alpha=.2); ax.legend()
    axes[0].set_ylabel('Gain [dB]'); axes[1].set_ylabel('Injected transfer phase [deg]')
    fig.suptitle('Real SKY130 SMC bias-change verification (TT, 1.8 V, 27 C)')
    fig.tight_layout(); fig.savefig(out/'phase1_ac.png',dpi=170); plt.close(fig)
    data=[json.loads(s) for s in (ROOT/'datasets/pilot64_mvp/records.jsonl').read_text( encoding='utf-8').splitlines()]
    fig,ax=plt.subplots(figsize=(6,4))
    for status,color in [('ok','#2563eb'),('ambiguous','#dc2626')]:
        rows=[r for r in data if r['status']==status]
        ax.scatter([r['metrics']['power_mw'] for r in rows],
                   [r['metrics']['gain_db'] for r in rows],label=status,c=color,s=30,alpha=.75)
    ax.axhline(80,ls='--',lw=.8,c='gray',label='Gain constraint (other checks also required)')
    ax.set(xlabel='Power [mW]',ylabel='Gain [dB]',title='Scoped pilot: multi-crossing records remain visible')
    ax.legend(fontsize=8); ax.grid(alpha=.2); fig.tight_layout(); fig.savefig(out/'pilot_quality.png',dpi=170); plt.close(fig)
    fig,axes=plt.subplots(1,3,figsize=(11,3.5))
    for ax,(index,label,scale) in zip(axes,[(0,'Gain [dB]',1),(1,'UGBW [MHz]',1e6),(3,'Power [mW]',1)]):
        for kind,color in [('gp','#2563eb'),('xgboost','#f59e0b'),('mlp','#10b981')]:
            prediction=json.loads((ROOT/f'experiments/surrogate_v3/{kind}_seed0/predictions.json').read_text( encoding='utf-8'))
            y,p=np.array(prediction['true'])[:,index]/scale,np.array(prediction['predicted'])[:,index]/scale
            ax.scatter(y,p,label=kind,c=color,s=22,alpha=.7)
        low,high=ax.get_xlim(); ax.plot([low,high],[low,high],'--',color='gray',lw=.8)
        ax.set(xlabel='True '+label,ylabel='Predicted '+label); ax.grid(alpha=.2)
    axes[0].legend(); fig.suptitle('Fixed 11-design test split; seed 0; no full-flow speedup claim')
    fig.tight_layout(); fig.savefig(out/'surrogate_parity.png',dpi=170); plt.close(fig)
    benchmark=ROOT/'experiments/optimization/cold_v3'
    if (benchmark/'analysis.json').exists():
        analysis=json.loads((benchmark/'analysis.json').read_text( encoding='utf-8'))
        fig,axes=plt.subplots(1,2,figsize=(11,4))
        colors=['#64748b','#f59e0b','#a855f7','#2563eb','#10b981']
        for method,color in zip(analysis['methods'],colors):
            traces=[json.loads(p.read_text( encoding='utf-8')) for p in benchmark.glob(f'{method["method"]}_seed*/trace.json')]
            values=np.array([[t['best_power_mw'] if t['best_power_mw'] is not None else np.nan for t in trace] for trace in traces])
            # Plot after common initialization: all groups have feasible incumbents then.
            median=np.nanmedian(values[:,7:],axis=0)
            low,high=np.nanpercentile(values[:,7:],[25,75],axis=0)
            x=np.arange(8,25)
            axes[0].plot(x,median,label=method['method'],color=color)
            axes[0].fill_between(x,low,high,color=color,alpha=.12)
        rows=analysis['paired_status_vs_standard']
        x=np.arange(len(rows))
        axes[1].bar(x-.18,[r['bo_power_mw'] for r in rows],.36,label='Standard BO',color='#2563eb')
        axes[1].bar(x+.18,[r['status_power_mw'] for r in rows],.36,label='Status memory',color='#10b981')
        axes[1].set_xticks(x,[r['seed'] for r in rows])
        axes[0].set(xlabel='Real search calls (failures included)',ylabel='Best feasible power [mW]',title='Median and interquartile range, 5 seeds')
        wins=sum(r['relative_power_reduction']>1e-9 for r in rows)
        losses=sum(r['relative_power_reduction']<-1e-9 for r in rows)
        axes[1].set(xlabel='Independent seed',ylabel='Best feasible power [mW]',title=f'Status memory: {wins} wins, {losses} losses')
        for ax in axes: ax.legend(fontsize=8); ax.grid(axis='y',alpha=.2)
        fig.tight_layout(); fig.savefig(out/'optimization_results.png',dpi=170); plt.close(fig)
    print(out)


if __name__=='__main__':
    main()
