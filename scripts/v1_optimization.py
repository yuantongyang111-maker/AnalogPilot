"""Three frozen specifications, fair seeds and explicit offline/online costs."""
import argparse
from concurrent.futures import ThreadPoolExecutor,as_completed
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time

for key in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS']:os.environ.setdefault(key,'1')
import numpy as np
from threadpoolctl import threadpool_limits
import yaml
from analogpilot.circuits.registry import PROJECT_ROOT as ROOT
from analogpilot.datasets.curation import parameter_signature
from analogpilot.optimization import OptimizationRunner
from analogpilot.simulator.reliability import assess_evidence
from analogpilot.verification import DesignSpecification

P=ROOT/'experiments/v1_0/optimization'


def load(p):return json.loads(Path(p).read_text(encoding='utf-8'))
def rows(p):return [json.loads(s) for s in Path(p).read_text(encoding='utf-8').splitlines()]
def save(p,d):Path(p).write_text(json.dumps(d,indent=2,allow_nan=False),encoding='utf-8')
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def prepare():
    P.mkdir(exist_ok=False)
    base=yaml.safe_load((ROOT/'configs/spec_v1.yaml').read_text(encoding='utf-8'))
    specs={'easy':{'path':'configs/spec_v1.yaml','target_power_mw':.14}}
    definitions=[('medium',100.,1.5e6,.6,.18),('hard',110.,2e6,.35,.25)]
    historical={r['design_id']:r for p in (ROOT/'experiments/optimization/cold_v3').glob('*/records.jsonl') for r in rows(p)}
    feasibility={}
    for name,gain,bw,power,target in definitions:
        path=ROOT/f'configs/spec_v1_{name}_frozen.yaml'
        if path.exists():raise FileExistsError(path)
        config=json.loads(json.dumps(base));config['id']='v1_'+name
        config['constraints'].update(gain_db={'min':gain},ugbw_hz={'min':bw},power_mw={'max':power})
        path.write_text(yaml.safe_dump(config,sort_keys=False),encoding='utf-8')
        specification=DesignSpecification(path)
        feasible=[r for r in historical.values() if specification.is_feasible(r)]
        assert feasible
        feasibility[name]={'historical_unique_n':len(historical),'historical_feasible_n':len(feasible),
          'historical_best_power_mw':min(r['metrics']['power_mw'] for r in feasible),'labels_from':'old cold_v3 only; not new test'}
        specs[name]={'path':path.relative_to(ROOT).as_posix(),'target_power_mw':target}
    prior=rows(ROOT/'datasets/v1_0/training/records.jsonl')[:64]
    assert len(prior)==64
    with (P/'prior64.jsonl').open('w',encoding='utf-8') as f:
        for r in prior:f.write(json.dumps(r,allow_nan=False)+'\n')
    jobs=[]
    for name in specs:
        for method in ['random','sobol','bo','bo_status']:
            for seed in range(100,105):
                reused=name=='easy'
                folder=ROOT/f'experiments/optimization/cold_v3/{method}_seed{seed}' if reused else P/'cold'/name/f'{method}_seed{seed}'
                jobs.append({'scene':'cold','spec':name,'method':method,'seed':seed,'reused':reused,'path':str(folder)})
    for method in ['bo','bo_status']:
        for seed in range(100,105):jobs.append({'scene':'warm','spec':'medium','method':method,'seed':seed,'reused':False,'path':str(P/'warm/medium'/f'{method}_seed{seed}')})
    freeze={'specs':specs,'historical_feasibility':feasibility,'jobs':jobs,'search_budget':24,'initial_points':8,
      'max_new_spice_attempts':1250,'prior64_sha256':sha(P/'prior64.jsonl'),'prior_acquisition_direct_calls':64,
      'full_new_training_pool_acquisition_calls':load(ROOT/'datasets/v1_0/training/summary.json')['attempts'],
      'history_cost_note':'Prior is first64 new Sobol attempts, including C; both warm variants share identical rows. Shared dataset cost is counted once globally, not free.',
      'spec_sha256':{k:sha(ROOT/v['path']) for k,v in specs.items()},
      'source_sha256':{s:sha(ROOT/s) for s in ['src/analogpilot/optimization/search.py','src/analogpilot/active_learning/status_memory.py','src/analogpilot/surrogate/models.py','src/analogpilot/simulator/ngspice.py','src/analogpilot/simulator/reliability.py','scripts/v1_optimization.py']},
      'source_git_sha':subprocess.check_output(['git','-c',f'safe.directory={ROOT.as_posix()}','rev-parse','HEAD']).decode().strip(),
      'old_easy_reuse_scope':'Four predeclared methods, all5seeds24+1. ExistingGA preserved separately, no GRPO superiority claim.',
      'risk_model_used':False,'state_memory_h':.3,'state_memory_exponent':2,'no_posthoc_spec_changes':True}
    save(P/'freeze.json',freeze)
    print(json.dumps({'specs':specs,'history':feasibility,'total_jobs':len(jobs),'reused_jobs':20,'new_attempt_cap':1250},indent=2))


def check():
    cfg=load(P/'freeze.json')
    for p,h in cfg['source_sha256'].items():assert sha(ROOT/p)==h,(p,'Frozen optimizer implementation changed')
    assert sha(P/'prior64.jsonl')==cfg['prior64_sha256']
    assert all(sha(ROOT/cfg['specs'][k]['path'])==h for k,h in cfg['spec_sha256'].items())
    return cfg


def validate_job(job,cfg):
    folder=Path(job['path']);summary=load(folder/'summary.json');records=rows(folder/'records.jsonl')
    spec=DesignSpecification(ROOT/cfg['specs'][job['spec']]['path'])
    assert summary['budget']==24 and summary['initial_points']==8 and len(records)==24
    assert summary['spec_sha256']==cfg['spec_sha256'][job['spec']]
    assert len({parameter_signature(r['params']) for r in records})==24
    valid=True
    for r in records:
        a=assess_evidence(r,spec)
        if r['status']=='ok':assert a['measurement_valid']
    if summary['verified_feasible']:
        r=load(folder/'final_verification.json')
        assert assess_evidence(r,spec)['category']=='A'
        assert r['metrics']['power_mw']==summary['best_power_mw']
    else:valid=False
    target=cfg['specs'][job['spec']]['target_power_mw']
    first=next((i+1 for i,r in enumerate(records) if spec.is_feasible(r) and r['metrics']['power_mw']<=target),None)
    return {**job,**summary,'target_power_mw':target,'target_hit_search_call':first if valid else None,
      'target_censored_at_search_budget':first is None or not valid,'fresh_final_validated':valid,
      'reliability_categories':dict(__import__('collections').Counter(assess_evidence(r,spec)['category'] for r in records))}


def run(scene):
    cfg=check();jobs=[j for j in cfg['jobs'] if j['scene']==scene]
    pending=[];done=[]
    for j in jobs:
        if (Path(j['path'])/'summary.json').exists():done.append(validate_job(j,cfg))
        else:pending.append(j)
    started=time.perf_counter()
    def execute(j):
        folder=Path(j['path'])
        runner=OptimizationRunner(j['method'],j['seed'],24,8,folder,
          specification_path=ROOT/cfg['specs'][j['spec']]['path'],
          prior_dataset=P/'prior64.jsonl' if scene=='warm' else None,resume=folder.exists())
        runner.run();return validate_job(j,cfg)
    with threadpool_limits(limits=1),ThreadPoolExecutor(max_workers=4) as executor:
        futures={executor.submit(execute,j):j for j in pending}
        for future in as_completed(futures):
            done.append(future.result());save(P/f'{scene}_progress.json',{'completed':done,'wall_s_this_invocation':time.perf_counter()-started})
            print('FINISHED',futures[future]['spec'],futures[future]['method'],futures[future]['seed'],flush=True)
    save(P/f'{scene}_runs.json',{'jobs':done,'wall_s_this_invocation':time.perf_counter()-started,'all_raw_rechecked':True})


def confidence(values,seed=91050):
    if not values:return None
    a=np.array(values,dtype=float);rng=np.random.default_rng(seed)
    means=a[rng.integers(0,len(a),(5000,len(a)))].mean(axis=1)
    return {'n':len(a),'mean':float(a.mean()),'std':float(a.std(ddof=1)) if len(a)>1 else 0.,
      'bootstrap_mean_95pct_ci':list(map(float,np.quantile(means,[.025,.975]))),
      'scope':'Across independent optimizer seeds; only feasible runs for conditional power'}


def analyze():
    cfg=check();runs=[r for s in ['cold','warm'] for r in load(P/f'{s}_runs.json')['jobs']]
    groups=[]
    for scene,spec,method in sorted({(r['scene'],r['spec'],r['method']) for r in runs}):
        rr=sorted([r for r in runs if (r['scene'],r['spec'],r['method'])==(scene,spec,method)],key=lambda r:r['seed'])
        assert len(rr)==5
        for seed in range(100,105):
            peers=[r for r in runs if (r['scene'],r['spec'],r['seed'])==(scene,spec,seed)]
            prefixes=[[parameter_signature(r['params']) for r in rows(Path(p['path'])/'records.jsonl')[:8]] for p in peers]
            assert all(p==prefixes[0] for p in prefixes)
        successes=sum(r['verified_feasible'] for r in rr);z=1.96;n=5;ph=successes/n
        center=(ph+z*z/(2*n))/(1+z*z/n);radius=z*np.sqrt(ph*(1-ph)/n+z*z/(4*n*n))/(1+z*z/n)
        groups.append({'scene':scene,'spec':spec,'method':method,'seeds':5,'successes':successes,'failures':5-successes,
          'success_rate_wilson95':[float(center-radius),float(center+radius)],
          'conditional_final_power_mw':confidence([r['best_power_mw'] for r in rr if r['verified_feasible']]),
          'real_calls':sum(r['real_simulation_calls'] for r in rr),'wall_s':confidence([r['wall_s'] for r in rr]),
          'model_selection_s':confidence([r['model_and_selection_s'] for r in rr]),
          'invalid_calls':confidence([r['failed_or_ambiguous'] for r in rr]),
          'target_successes':sum(r['target_hit_search_call'] is not None for r in rr),
          'target_search_calls_observed':[r['target_hit_search_call'] for r in rr],
          'target_restricted_mean_calls':float(np.mean([r['target_hit_search_call'] or 24 for r in rr])),
          'target_censored_n':sum(r['target_censored_at_search_budget'] for r in rr),
          'target_definition':'Predeclared power with all numerical/measurement constraints; failed/censored runs retained, restricted at24 search calls'})
    paired=[]
    for spec in cfg['specs']:
        for seed in range(100,105):
            a=next(r for r in runs if (r['scene'],r['spec'],r['method'],r['seed'])==('cold',spec,'bo',seed))
            b=next(r for r in runs if (r['scene'],r['spec'],r['method'],r['seed'])==('cold',spec,'bo_status',seed))
            paired.append({'spec':spec,'seed':seed,'bo_success':a['verified_feasible'],'status_success':b['verified_feasible'],
              'bo_power':a['best_power_mw'] if a['verified_feasible'] else None,'status_power':b['best_power_mw'] if b['verified_feasible'] else None,
              'status_wins':bool(b['verified_feasible'] and (not a['verified_feasible'] or b['best_power_mw']<a['best_power_mw']-1e-12)),
              'paired_relative_reduction':(a['best_power_mw']-b['best_power_mw'])/a['best_power_mw'] if a['verified_feasible'] and b['verified_feasible'] else None})
    wins=sum(r['status_wins'] for r in paired)
    no_regression=all(sum(r['status_success'] for r in paired if r['spec']==s)>=sum(r['bo_success'] for r in paired if r['spec']==s) for s in cfg['specs'])
    report={'groups':groups,'per_seed':runs,'paired_status_vs_bo':paired,
       'cold_status_paired_wins':wins,'cold_pairs':15,'status_deployment_gate':wins>=11 and no_regression,
       'default_optimizer':'bo_status' if wins>=11 and no_regression else 'bo',
       'success_rate_no_regression':no_regression,'shared_initialization_verified':True,
       'new_calls':sum(r['real_simulation_calls'] for r in runs if not r['reused']),
       'reused_calls':sum(r['real_simulation_calls'] for r in runs if r['reused']),
       'warm_prior_direct_acquisition_calls':64,'full_shared_data_generation_calls':cfg['full_new_training_pool_acquisition_calls'],
       'ablation':'Remove status-memory =>standardBO; cold/warm medium same24 budget, both warm methods share first64new attempts including invalid measurements.',
       'no_GRPO_superiority_claim':True,'specs_never_relaxed':True}
    save(P/'analysis.json',report)
    print(json.dumps({'groups':groups,'paired_wins':wins,'default':report['default_optimizer'],'new_calls':report['new_calls']},indent=2))


if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('stage',choices=['prepare','cold','warm','analyze']);a=ap.parse_args()
    if a.stage=='prepare':prepare()
    elif a.stage=='analyze':analyze()
    else:run(a.stage)
