"""Staged frozen study: prepare -> fit/select -> calibrate -> blind audit.

The blind simulations do not even run until all fitted models and calibration
thresholds are saved. No old-test prediction, no data top-ups, no hyperparameter search.
"""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import pickle
import subprocess
import time
import numpy as np
import yaml
from threadpoolctl import threadpool_limits
from analogpilot.circuits import CircuitSpec
from analogpilot.circuits.registry import PROJECT_ROOT as ROOT
from analogpilot.optimization.search import SizingDomain
from analogpilot.simulator import Conditions,NgspiceSimulator
from analogpilot.surrogate import PerformanceSurrogate,TARGETS
from analogpilot.surrogate.experimental import LinearMaternSurrogate
from analogpilot.surrogate.calibration import JointConformalGP
from analogpilot.verification import DesignSpecification

OUT=ROOT/'experiments/model_refinement_v1'
CONFIG=ROOT/'configs/model_refinement_frozen.yaml'


def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def load(path): return json.loads(Path(path).read_text(encoding='utf-8'))
def save(path,obj): Path(path).write_text(json.dumps(obj,indent=2,ensure_ascii=False,allow_nan=False),encoding='utf-8')
def rows(path): return [json.loads(s) for s in Path(path).read_text(encoding='utf-8').splitlines()]
def git(): return subprocess.check_output(['git','-c',f'safe.directory={ROOT.as_posix()}','-C',str(ROOT),'rev-parse','HEAD'],text=True).strip()
def signature(params): return tuple((k,round(float(v),12)) for k,v in sorted(params.items()))
def valid(r): return (r.get('status')=='ok' and r.get('unity_crossing_count')==1 and
                     all(np.isfinite(r['metrics'].get(k,np.nan)) for k in TARGETS))


def inputs():
    cfg=yaml.safe_load(CONFIG.read_text(encoding='utf-8'))
    domain=SizingDomain(path=ROOT/cfg['domain'])
    base=rows(ROOT/cfg['base_dataset']/'records.jsonl')
    qa=load(ROOT/cfg['base_dataset']/'qa.json')
    assert qa['training_allowed'] and qa['failed_logs_retained'] and not qa['design_split_overlap']
    assert all(r['adapter']==cfg['protocol'] and r['conditions']==cfg['conditions'] and len(r['params'])==23 for r in base)
    assert len(cfg['candidate_models'])*len(cfg['seeds'])<=cfg['max_fit_calls']
    assert cfg['new_data']['calibration_attempts']+cfg['new_data']['blind_attempts']<=cfg['new_data']['maximum_real_calls']
    splits=load(ROOT/cfg['base_dataset']/'splits.json')
    train=[r for r in base if valid(r) and r['design_id'] in splits['train']]
    validation=[r for r in base if valid(r) and r['design_id'] in splits['validation']]
    assert len(train)==35 and len(validation)==8
    return cfg,domain,base,splits,train,validation


def arrays(records,domain):
    return (np.array([domain.encode(r['params']) for r in records]),
            np.array([[r['metrics'][k] for k in TARGETS] for r in records]))


def prepare():
    cfg,domain,base,splits,train,validation=inputs()
    OUT.mkdir(exist_ok=False)
    # Exclude every previous design, including independent final/test executions.
    known=set()
    for pattern in ('datasets/**/records.jsonl','experiments/**/records.jsonl','experiments/**/result.json'):
        for p in ROOT.glob(pattern):
            if OUT in p.parents: continue
            for r in (rows(p) if p.suffix=='.jsonl' else [load(p)]):
                if len(r.get('params',{}))==23: known.add(signature(r['params']))
    all_known=set(known)
    candidates=[]
    for role in ('calibration','blind'):
        rng=np.random.default_rng(cfg['new_data']['iid_seeds'][role])
        count=cfg['new_data'][role+'_attempts']
        while sum(c['role']==role for c in candidates)<count:
            params=domain.decode(rng.random(len(domain.names)))
            sig=signature(params)
            if sig in known: continue
            known.add(sig)
            candidates.append({'role':role,'index':sum(c['role']==role for c in candidates),
                               'seed':cfg['new_data']['iid_seeds'][role],'params':params})
    exclude=set(splits['validation']+splits['test'])
    eligible={}
    source_hashes={}
    for source in cfg['history_sources']:
        for p in sorted((ROOT/source).glob('*/records.jsonl')):
            source_hashes[p.relative_to(ROOT).as_posix()]=sha(p)
            for r in rows(p):
                if not valid(r) or r.get('adapter')!=cfg['protocol'] or r.get('conditions')!=cfg['conditions']: continue
                if r['design_id'] in exclude or signature(r['params']) in {signature(t['params']) for t in base}: continue
                if r.get('pdk_hash')!=base[0]['pdk_hash'] or r.get('circuit_hash')!=base[0]['circuit_hash']: continue
                if any(r['params'][k]!=v for k,v in domain.initial.items() if k not in domain.names): continue
                if any(not lo<=r['params'][k]<=hi for k,(lo,hi) in domain.bounds.items()): continue
                eligible.setdefault(signature(r['params']),r)
    pool=sorted(eligible.values(),key=lambda r:r['design_id'])
    chosen=[]
    px=np.array([domain.encode(r['params']) for r in pool])
    tx,_=arrays(train,domain)
    distance=np.min(np.sum((px[:,None,:]-tx[None,:,:])**2,axis=2),axis=1)
    for _ in range(min(cfg['historical_extra_cap'],len(pool))):
        idx=int(np.argmax(distance))
        chosen.append(pool[idx])
        distance=np.minimum(distance,np.sum((px-px[idx])**2,axis=1))
        distance[[i for i,r in enumerate(pool) if r in chosen]]=-1
    save(OUT/'candidates.json',candidates)
    save(OUT/'historical_training_rows.json',chosen)
    sources=['src/analogpilot/surrogate/models.py','src/analogpilot/surrogate/experimental.py',
             'src/analogpilot/surrogate/calibration.py','scripts/refine_surrogate.py',
             'src/analogpilot/simulator/ngspice.py',cfg['domain'],cfg['base_dataset']+'/records.jsonl',
             cfg['base_dataset']+'/splits.json']
    save(OUT/'protocol.json',{'created_utc':datetime.now(timezone.utc).isoformat(),'source_git_sha':git(),
       'config':cfg,'config_sha256':sha(CONFIG),'input_sha256':{p:sha(ROOT/p) for p in sources},
       'history_sources_sha256':source_hashes,'candidates_sha256':sha(OUT/'candidates.json'),
       'historical_rows_sha256':sha(OUT/'historical_training_rows.json'),
       'historical_extra_n':len(chosen),'historical_eligible_n':len(pool),
       'previous_design_signatures_excluded':len(all_known),
       'historical_search_calls':sum(len(rows(ROOT/p)) for p in source_hashes),
       'historical_final_verification_calls':sum((ROOT/p).parent.joinpath('final_verification.json').exists() for p in source_hashes),
       'history_acquisition_calls':sum(len(rows(ROOT/p)) for p in source_hashes)+sum((ROOT/p).parent.joinpath('final_verification.json').exists() for p in source_hashes),
       'base_pilot_acquisition_calls':64,'history_cost_scope':'625 cold calls +64 shared pilot; earlier iterations additionally retained in project ledger; historical rows are not free or a kernel-only improvement',
       'old_test_policy':'No old test predictions or selection; IDs read only for exclusion',
       'seed_scope':'Five optimizer initializations, same training/validation/calibration/blind sets; not independent test cohorts'})
    print('Prepared64 unseen design assignments and history subset; no labels generated.')


def check():
    protocol=load(OUT/'protocol.json')
    assert sha(CONFIG)==protocol['config_sha256']
    assert all(sha(ROOT/p)==h for p,h in protocol['input_sha256'].items())
    assert all(sha(ROOT/p)==h for p,h in protocol['history_sources_sha256'].items())
    assert sha(OUT/'candidates.json')==protocol['candidates_sha256']
    assert sha(OUT/'historical_training_rows.json')==protocol['historical_rows_sha256']
    return protocol


def fit():
    check()
    cfg,domain,base,splits,train,validation=inputs()
    if (OUT/'selection.json').exists(): raise FileExistsError('Model selection already frozen')
    history=load(OUT/'historical_training_rows.json')
    x,y=arrays(train,domain)
    vx,vy=arrays(validation,domain)
    scale=np.maximum(y.std(axis=0),1e-8)
    start=time.perf_counter()
    results=[]
    with threadpool_limits(limits=1):
        for name in cfg['candidate_models']:
            tx,ty=arrays(train+history if name=='history_gp' else train,domain)
            for seed in cfg['seeds']:
                if time.perf_counter()-start>cfg['max_fit_wall_seconds']: raise TimeoutError('Fit budget exhausted')
                folder=OUT/f'{name}_seed{seed}'
                folder.mkdir(exist_ok=False)
                model=(LinearMaternSurrogate(seed) if name=='linear_matern_gp' else PerformanceSurrogate('gp',seed)).fit(tx,ty)
                pred=model.predict(vx)
                rmse=np.sqrt(np.mean((pred-vy)**2,axis=0))
                report={'candidate':name,'seed':seed,'train_n':len(tx),'validation_n':len(vx),
                  'fit_s':model.fit_s,'validation_mean_nrmse':float(np.mean(rmse/scale)),
                  'validation_rmse':dict(zip(TARGETS,rmse.tolist())),
                  'validation_ids':[r['design_id'] for r in validation],
                  'validation_true':vy.tolist(),'validation_predicted':pred.tolist(),
                  'train_ids':[r['design_id'] for r in (train+history if name=='history_gp' else train)],
                  'fit_warnings':model.fit_warnings}
                artifact={'model':model,'features':domain.names,'domain':domain.bounds,
                          'measurement_protocol':cfg['protocol'],'candidate':name,'seed':seed}
                with (folder/'model.pkl').open('wb') as stream: pickle.dump(artifact,stream)
                save(folder/'report.json',report)
                results.append(report)
                print(name,seed,report['validation_mean_nrmse'],flush=True)
    aggregate={n:{'mean_nrmse':float(np.mean([r['validation_mean_nrmse'] for r in results if r['candidate']==n])),
                 'rmse':{k:float(np.mean([r['validation_rmse'][k] for r in results if r['candidate']==n])) for k in TARGETS}}
               for n in cfg['candidate_models']}
    b=aggregate['baseline_gp']
    eligible=[n for n in cfg['candidate_models'][1:] if aggregate[n]['mean_nrmse']<=b['mean_nrmse']*.95
              and all(aggregate[n]['rmse'][k]<=1.1*b['rmse'][k] for k in cfg['selection']['constraint_targets'])]
    selected=min(eligible,key=lambda n:aggregate[n]['mean_nrmse']) if eligible else 'baseline_gp'
    save(OUT/'selection.json',{'source_git_sha':git(),'selected_before_new_labels':selected,
      'aggregate_validation':aggregate,'fit_count':len(results),'fit_s_sum':sum(r['fit_s'] for r in results),
      'wall_s':time.perf_counter()-start,'old_test_predictions_made':False,
      'artifact_sha256':{p.relative_to(OUT).as_posix():sha(p) for p in OUT.glob('*/model.pkl')}})


def simulate(role):
    check()
    cfg,domain,base,*_=inputs()
    if role=='calibration': assert (OUT/'selection.json').exists()
    if role=='blind': assert (OUT/'calibration.json').exists()
    out=OUT/role
    out.mkdir(exist_ok=False)
    candidates=[r for r in load(OUT/'candidates.json') if r['role']==role]
    sim=NgspiceSimulator(CircuitSpec(),output_root=out/'runs')
    start=time.perf_counter()
    def run(c):
        result=sim.simulate(c['params'],Conditions(**cfg['conditions']),seed=c['seed'],use_cache=False)
        result.update(study_role=role,candidate_index=c['index'],sampler='iid_uniform_quantized_5D')
        return result
    with ThreadPoolExecutor(max_workers=cfg['new_data']['workers']) as pool,(out/'records.jsonl').open('w',encoding='utf-8') as stream:
        records=[]
        for start_index in range(0,len(candidates),cfg['new_data']['workers']):
            if time.perf_counter()-start>cfg['new_data']['max_wall_seconds_per_role']:
                save(out/'budget_stop.json',{'status':'stopped_before_next_batch','completed':len(records)})
                raise TimeoutError('No more submissions; partial labels retained, do not top up')
            for r in pool.map(run,candidates[start_index:start_index+cfg['new_data']['workers']]):
                records.append(r)
                stream.write(json.dumps(r,allow_nan=False)+'\n'); stream.flush()
                print(role,len(records),r['status'],flush=True)
    assert all(r['adapter']==cfg['protocol'] and r['pdk_hash']==base[0]['pdk_hash'] and r['circuit_hash']==base[0]['circuit_hash'] for r in records)
    assert len(records)==32 and len({r['design_id'] for r in records})==32
    assert all(Path(r['run_dir'],'ngspice.log').exists() for r in records)
    summary={'attempts':len(records),'status_counts':dict(Counter(r['status'] for r in records)),
      'ok':sum(valid(r) for r in records),'wall_s':time.perf_counter()-start,
      'sum_simulation_s':sum(r['elapsed_s'] for r in records),'records_sha256':sha(out/'records.jsonl'),
      'selection_sha256':sha(OUT/'selection.json'),
      'calibration_freeze_sha256':sha(OUT/'calibration.json') if role=='blind' else None,
      'all_records_match_assets_and_protocol':True,'failed_logs_retained':True}
    save(out/'summary.json',summary)
    if summary['wall_s']>cfg['new_data']['max_wall_seconds_per_role']: raise TimeoutError('Role exceeded wall cap; do not top up')


def calibrate():
    check()
    cfg,domain,*_=inputs()
    assert (OUT/'calibration/summary.json').exists()
    if (OUT/'calibration.json').exists(): raise FileExistsError('Already calibrated')
    good=[r for r in rows(OUT/'calibration/records.jsonl') if valid(r)]
    x,y=arrays(good,domain)
    results=[]
    selection=load(OUT/'selection.json')
    for name in cfg['candidate_models']:
        for seed in cfg['seeds']:
            folder=OUT/f'{name}_seed{seed}'
            assert sha(folder/'model.pkl')==selection['artifact_sha256'][(folder/'model.pkl').relative_to(OUT).as_posix()]
            with (folder/'model.pkl').open('rb') as stream: artifact=pickle.load(stream)
            model=JointConformalGP(artifact['model'],alpha=cfg['calibration']['alpha'],std_floor=cfg['calibration']['std_floor']).calibrate(x,y)
            artifact['model']=model
            artifact['calibration_scope']=cfg['calibration']['scope']
            with (folder/'calibrated.pkl').open('wb') as stream: pickle.dump(artifact,stream)
            results.append({'candidate':name,'seed':seed,'calibration_n':len(good),
                            'rank':model.rank_,'q':model.q_ if np.isfinite(model.q_) else None,
                            'finite':bool(np.isfinite(model.q_)),
                            'scores':model.calibration_scores_.tolist(),
                            'artifact_sha256':sha(folder/'calibrated.pkl')})
    save(OUT/'calibration.json',{'status':'frozen_before_blind_simulations','selection_sha256':sha(OUT/'selection.json'),
         'calibration_records_sha256':sha(OUT/'calibration/records.jsonl'),'results':results})


def evaluate():
    check()
    cfg,domain,base,splits,train,_=inputs()
    if (OUT/'evaluation.json').exists(): raise FileExistsError('Blind evaluation already completed')
    blind=rows(OUT/'blind/records.jsonl')
    assert sha(OUT/'calibration.json')==load(OUT/'blind/summary.json')['calibration_freeze_sha256']
    assert sha(OUT/'selection.json')==load(OUT/'calibration.json')['selection_sha256']==load(OUT/'blind/summary.json')['selection_sha256']
    good=[r for r in blind if valid(r)]
    x,y=arrays(good,domain)
    _,ty=arrays(train,domain)
    scale=np.maximum(ty.std(axis=0),1e-8)
    spec=DesignSpecification()
    truth=np.array([spec.is_feasible(r) for r in good])
    results=[]
    for c in load(OUT/'calibration.json')['results']:
        folder=OUT/f"{c['candidate']}_seed{c['seed']}"
        assert sha(folder/'calibrated.pkl')==c['artifact_sha256']
        with (folder/'calibrated.pkl').open('rb') as stream: calibrated=pickle.load(stream)['model']
        mean,lo,hi=calibrated.predict(x,return_interval=True)
        all_x,_=arrays(blind,domain)
        all_pred=calibrated.predict(all_x)
        all_pass=np.array([all(spec.check_metrics(dict(zip(TARGETS,r))).values()) for r in all_pred])
        all_truth=np.array([spec.is_feasible(r) for r in blind])
        _,rawlo,rawhi=calibrated.base.predict(x,return_interval=True)
        rmse=np.sqrt(np.mean((mean-y)**2,axis=0))
        predpass=np.array([all(spec.check_metrics(dict(zip(TARGETS,r))).values()) for r in mean])
        interval={}
        for label,left,right in [('raw',rawlo,rawhi),('joint_conformal',lo,hi)]:
            covered=(y>=left)&(y<=right)
            finite=np.isfinite(left).all() and np.isfinite(right).all()
            width=right-left
            score=width+40*np.maximum(left-y,0)+40*np.maximum(y-right,0)
            conservative=np.ones(len(good),dtype=bool)
            for k,bounds in spec.config['constraints'].items():
                j=TARGETS.index(k)
                conservative &= (left[:,j]>=bounds.get('min',-np.inf))&(right[:,j]<=bounds.get('max',np.inf))
            interval[label]={'marginal_covered_n':dict(zip(TARGETS,covered.sum(axis=0).tolist())),
               'joint_covered_n':int(covered.all(axis=1).sum()),'denominator':len(good),
               'mean_width':dict(zip(TARGETS,np.mean(width,axis=0).tolist())) if finite else None,
               'mean_normalized_width':float(np.mean(width/scale)) if finite else None,
               'mean_normalized_interval_score':float(np.mean(score/scale)) if finite else None,
               'conservative_numeric_pass_n':int(conservative.sum()),
               'conservative_false_pass_n':int((conservative&~truth).sum())}
        results.append({'candidate':c['candidate'],'seed':c['seed'],'blind_ok_n':len(good),
          'scores':{k:{'mae':float(np.mean(np.abs(mean-y),axis=0)[j]),'rmse':float(rmse[j])} for j,k in enumerate(TARGETS)},
          'mean_nrmse':float(np.mean(rmse/scale)),'point_predicted_pass_n':int(predpass.sum()),
          'point_false_pass_n':int((predpass&~truth).sum()),'true_feasible_n':int(truth.sum()),
          'numeric_predicted_pass_n_all_attempts':int(all_pass.sum()),
          'non_ok_predicted_numeric_pass_n':int((all_pass&np.array([not valid(r) for r in blind])).sum()),
          'full_population_numeric_false_pass_n':int((all_pass&~all_truth).sum()),
          'prediction_release_scope':'numeric-only predictions never release a design; full-population failures include ambiguous/failed simulations',
          'intervals':interval,'blind_ids':[r['design_id'] for r in good],
          'true':y.tolist(),'predicted':mean.tolist()})
    selected=load(OUT/'selection.json')['selected_before_new_labels']
    primary={r['candidate']:r for r in results if r['seed']==cfg['primary_seed']}
    b,p=primary['baseline_gp'],primary[selected]
    i=p['intervals']['joint_conformal']
    checks={'new_candidate_selected':selected!='baseline_gp',
       'enough_calibration':load(OUT/'calibration/summary.json')['ok']>=19,'enough_blind':len(good)>=20,
       'blind_point_error_improves':p['mean_nrmse']<=.95*b['mean_nrmse'],
       'constraints_not_degraded':all(p['scores'][k]['rmse']<=1.1*b['scores'][k]['rmse'] for k in cfg['selection']['constraint_targets']),
       'joint_coverage_at_least_90pct':i['joint_covered_n']/len(good)>=.9,
       'width_not_vacuous':i['mean_normalized_width'] is not None and i['mean_normalized_width']<=10,
       'point_false_pass_guard_ok_subgroup':p['point_false_pass_n']==0 and p['point_false_pass_n']<=b['point_false_pass_n'],
       'full_population_false_pass_not_worse':p['full_population_numeric_false_pass_n']<=b['full_population_numeric_false_pass_n']}
    save(OUT/'evaluation.json',{'status':'complete_once_only','selected_before_new_labels':selected,
       'results':results,'promotion_checks':checks,'passes_research_promotion_gate':bool(all(checks.values())),
       'promote_default':False,'production_policy':cfg['promotion']['production_policy'],
       'input_hashes_verified':True,'blind_records_sha256':sha(OUT/'blind/records.jsonl'),
       'scope':'Conditional ok-subgroup IID evaluation; no adaptive-design coverage or universal optimization speed claim'})
    print(json.dumps({'selected':selected,'promote_default':all(checks.values()),'checks':checks,
                     'primary_mean_nrmse':{k:v['mean_nrmse'] for k,v in primary.items()}},indent=2))


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('stage',choices=['prepare','fit','simulate_calibration','calibrate','simulate_blind','evaluate'])
    args=p.parse_args()
    {'prepare':prepare,'fit':fit,'simulate_calibration':lambda:simulate('calibration'),
     'calibrate':calibrate,'simulate_blind':lambda:simulate('blind'),'evaluate':evaluate}[args.stage]()
