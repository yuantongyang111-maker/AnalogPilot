"""Scientific figures from saved real data only; no fits or simulator calls."""
import json
from pathlib import Path
import warnings
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT=Path(__file__).resolve().parents[1]
P=ROOT/'experiments/v1_0';FIG=ROOT/'docs/figures/v1_0'


def load(p):return json.loads(Path(p).read_text(encoding='utf-8'))
def save(fig,name):fig.tight_layout();fig.savefig(FIG/name,dpi=170);plt.close(fig)


def main():
    FIG.mkdir(exist_ok=True)
    study=P/'surrogate';evaluation=load(study/'test_evaluation.json')
    fig,axes=plt.subplots(1,2,figsize=(11,4))
    for kind in ['gp','xgboost','mlp']:
        means=[];stds=[];times=[]
        for n in [35,64,128,256]:
            rr=[load(study/f'{kind}_n{n}_seed{s}/validation.json') for s in range(5)]
            means.append(np.mean([r['mean_nrmse'] for r in rr]));stds.append(np.std([r['mean_nrmse'] for r in rr],ddof=1))
            times.append(np.mean([r['historical_fit_s_not_charged_twice'] if r['reused_historical_fit'] else r['fit_s'] for r in rr]))
        axes[0].errorbar([35,64,128,256],means,yerr=stds,marker='o',label=kind)
        axes[1].plot([35,64,128,256],times,marker='o',label=kind)
    axes[0].set_ylabel('Validation mean NRMSE (same 32 accepted designs)');axes[0].set_yscale('log')
    axes[1].set_ylabel('Observed fit seconds (CPU; historical 35-fit reused)');axes[1].set_yscale('log')
    for ax in axes:ax.set_xlabel('Effective training designs');ax.grid(alpha=.2);ax.legend()
    fig.suptitle('Fixed hyperparameters, five initializations; 35-MLP retains original early-stop validation',fontsize=10)
    save(fig,'learning_curve.png')
    fig,axes=plt.subplots(1,5,figsize=(16,3.5))
    targets=list(evaluation['preselected']['scores'])
    for ax,target in zip(axes,targets):
        j=targets.index(target);base=evaluation['baseline'];new=evaluation['preselected']
        y=np.array(new['truth_valid'])[:,j]
        # All-prediction arrays include invalid designs; match explicit valid IDs.
        indexes=[new['test_ids'].index(i) for i in new['valid_test_ids']]
        for r,label in [(base,'GP35'),(new,'Research GP256')]:
            yp=np.array(r['prediction_all'])[indexes,j]
            ax.scatter(y,yp,s=12,alpha=.65,label=label)
        low,high=y.min(),y.max();ax.plot([low,high],[low,high],'k--',lw=1)
        ax.set_title(target,fontsize=9);ax.set_xlabel('Real SPICE');ax.ticklabel_format(style='sci',scilimits=(-3,4),axis='both')
    axes[0].set_ylabel('Predicted');axes[-1].legend(fontsize=7)
    fig.suptitle('63 valid new test designs; 17 ambiguous retained separately. GP256 promotion vetoed.',fontsize=11)
    save(fig,'surrogate_parity.png')
    ints=evaluation['interval_evaluation'];fig,axes=plt.subplots(1,2,figsize=(11,4))
    names=targets+['joint'];x=np.arange(6)
    for offset,mode,label in [(-.18,'raw','Raw GP256'),(.18,'joint_conformal','Experimental joint calibration')]:
        rr=ints[mode];v=[rr['marginal_covered_n'][t]/rr['valid_n'] for t in targets]+[rr['joint_covered_n']/rr['valid_n']]
        axes[0].bar(x+offset,v,width=.36,label=label)
    axes[0].set_xticks(x,names,rotation=25,ha='right');axes[0].set_ylim(0,1.08);axes[0].set_ylabel('Empirical coverage, valid n=63');axes[0].legend(fontsize=8)
    width=[ints['joint_conformal']['mean_width'][t]/ints['raw']['mean_width'][t] for t in targets]
    axes[1].bar(np.arange(5),width);axes[1].set_xticks(np.arange(5),targets,rotation=25,ha='right');axes[1].set_ylabel('Calibrated/raw average interval width')
    fig.suptitle('Mixed stress-test coverage is descriptive; no per-design or BO-selected guarantee',fontsize=10)
    save(fig,'uncertainty.png')
    opt=load(P/'optimization/analysis.json');methods=['random','sobol','bo','bo_status']
    colors=dict(zip(methods,['#777777','#d28c22','#2774ad','#23915c']))
    fig,axes=plt.subplots(2,3,figsize=(13,7.5))
    targetfig,targetaxes=plt.subplots(1,3,figsize=(13,3.5))
    for col,spec in enumerate(['easy','medium','hard']):
        for method in methods:
            rr=[r for r in opt['per_seed'] if r['scene']=='cold' and r['spec']==spec and r['method']==method]
            traces=[load(Path(r['path'])/'trace.json') for r in rr]
            matrix=np.array([[t['best_power_mw'] if t['best_power_mw'] is not None else np.nan for t in trace] for trace in traces])
            with warnings.catch_warnings():
                warnings.simplefilter('ignore',RuntimeWarning);median=np.nanmedian(matrix,axis=0)
            axes[0,col].plot(range(1,25),median,label=method,color=colors[method])
            axes[1,col].plot(range(1,25),np.isfinite(matrix).mean(axis=0),color=colors[method])
            targetaxes[col].plot(range(1,25),[np.mean([r['target_hit_search_call'] is not None and r['target_hit_search_call']<=b for r in rr]) for b in range(1,25)],label=method,color=colors[method])
        axes[0,col].set_title(spec);axes[0,col].set_ylabel('Conditional median best power [mW]')
        axes[1,col].set_ylabel('Fraction discovering a feasible design');axes[1,col].set_ylim(-.03,1.03)
        targetaxes[col].set_title(spec);targetaxes[col].set_ylim(-.03,1.03);targetaxes[col].set_xlabel('True search simulations')
        for row in range(2):axes[row,col].set_xlabel('True search simulations');axes[row,col].grid(alpha=.2)
        targetaxes[col].grid(alpha=.2)
    axes[0,0].legend(fontsize=8);targetaxes[0].legend(fontsize=8);targetaxes[0].set_ylabel('Fraction reaching frozen target')
    fig.suptitle('Three frozen specifications, five seeds each; missing incumbent is never zero',fontsize=11)
    targetfig.suptitle('Same frozen quality targets; unsuccessful runs remain right-censored at24 calls',fontsize=10)
    save(fig,'optimization_curves.png');save(targetfig,'target_discovery.png')
    fig,axes=plt.subplots(1,2,figsize=(11,4))
    labels=[];power=[];runtime=[]
    for r in opt['groups']:
        if r['spec']=='medium' and r['method'] in ('bo','bo_status'):
            labels.append(r['scene']+'\n'+r['method']);power.append(r['conditional_final_power_mw']['mean']);runtime.append(r['wall_s']['mean'])
    axes[0].bar(labels,power);axes[0].set_ylabel('Mean final feasible power [mW]');axes[1].bar(labels,runtime);axes[1].set_ylabel('Mean run wall seconds')
    fig.suptitle('Medium ablation: memory off/on, cold/warm; prior64 costs64 real calls (shared pool260)',fontsize=10)
    save(fig,'ablation.png')
    pvt=load(P/'final_candidates/summary.json')
    mapping={'VERIFIED_FEASIBLE':1,'VERIFIED_INFEASIBLE':0,'INVALID_OR_AMBIGUOUS':-1,'SIMULATION_FAILED':-2}
    matrix=[[mapping[s] for s in r['condition_states']] for r in pvt['results']]
    fig,ax=plt.subplots(figsize=(10,3));im=ax.imshow(matrix,vmin=-2,vmax=1,cmap='RdYlGn',aspect='auto')
    ax.set_xticks(range(8),['TT','lowV','highV','hot','SS','FF','SS/lowV/hot','FF/highV/cold'],rotation=20,ha='right');ax.set_yticks(range(3),['easy best','medium best','hard best'])
    for i,row in enumerate(matrix):
        for j,value in enumerate(row):ax.text(j,i,{-2:'D',-1:'C',0:'B',1:'A'}[value],ha='center',va='center')
    ax.set_title('8 real corners: A feasible / B performance unmet / C ambiguous; not statistical yield')
    save(fig,'pvt_states.png')
    print('Saved7 real-data figures to',FIG)


if __name__=='__main__':main()
