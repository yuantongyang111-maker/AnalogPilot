"""Fixed-model data-scaling study; validation selection precedes protected tests."""
import argparse
from datetime import datetime,timezone
import hashlib
import json
import os
from pathlib import Path
import pickle
import platform
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
for key in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS']: os.environ.setdefault(key,'1')
import numpy as np
import sklearn
from sklearn.metrics import mean_absolute_error,mean_squared_error,r2_score
from threadpoolctl import threadpool_limits
import yaml
from analogpilot.optimization.search import SizingDomain
from analogpilot.surrogate import PerformanceSurrogate,TARGETS
from analogpilot.surrogate.calibration import JointConformalGP
from analogpilot.verification import DesignSpecification

P=ROOT/'experiments/v1_0/surrogate';D=ROOT/'datasets/v1_0'


def load(p):return json.loads(Path(p).read_text(encoding='utf-8'))
def save(p,d):Path(p).write_text(json.dumps(d,indent=2,allow_nan=False),encoding='utf-8')
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def cfg():return yaml.safe_load((ROOT/'configs/v1_0_study_frozen.yaml').read_text(encoding='utf-8'))
def xy(records):
    domain=SizingDomain()
    return np.array([domain.encode(r['params']) for r in records]),np.array([[r['metrics'][t] for t in TARGETS] for r in records])


def prepare():
    assert load(D/'qa_training.json')['training_allowed']
    assert not (D/'test/records.jsonl').exists()
    P.mkdir(exist_ok=False)
    inputs=['configs/v1_0_study_frozen.yaml','configs/spec_v1.yaml','configs/smc_mvp_space.yaml',
            'datasets/v1_0/training_256.json','datasets/v1_0/validation/selected.json',
            'src/analogpilot/surrogate/models.py','src/analogpilot/surrogate/calibration.py','scripts/v1_surrogate.py']
    base_hashes={}
    for kind in cfg()['models']['kinds']:
        for seed in cfg()['models']['seeds']:
            p=ROOT/f'experiments/surrogate_v3/{kind}_seed{seed}/model.pkl'
            base_hashes[p.relative_to(ROOT).as_posix()]=sha(p)
    freeze={'input_sha256':{p:sha(ROOT/p) for p in inputs},'old_fitted_baselines_sha256':base_hashes,
      'source_git_sha':subprocess.check_output(['git','-c',f'safe.directory={ROOT.as_posix()}','rev-parse','HEAD']).decode().strip(),
      'old_holdouts_used':False,'test_labels_exist':False,'sizes':cfg()['data']['training_sizes'],
      'models':cfg()['models']['kinds'],'seeds':cfg()['models']['seeds'],'new_fit_cap':45,'reused_baseline_fits':15}
    save(P/'protocol.json',freeze);print(json.dumps({k:v for k,v in freeze.items() if 'sha256' not in k},indent=2))


def check():
    protocol=load(P/'protocol.json')
    assert all(sha(ROOT/p)==h for p,h in protocol['input_sha256'].items())
    return protocol


def scores(truth,prediction,scale):
    result={}
    for j,t in enumerate(TARGETS):
        err=abs(truth[:,j]-prediction[:,j])
        result[t]={'mae':float(err.mean()),'rmse':float(np.sqrt(np.mean(err**2))),'r2':float(r2_score(truth[:,j],prediction[:,j])),
          'median_absolute_error':float(np.median(err)),'q90_absolute_error':float(np.quantile(err,.9)),
          'q95_absolute_error':float(np.quantile(err,.95)),'normalized_rmse':float(np.sqrt(np.mean(err**2))/scale[j])}
    return result


def fit(kind):
    protocol=check();data=load(D/'training_256.json');validation=load(D/'validation/selected.json')
    vx,vy=xy(validation);scale=xy(data[:35])[1].std(axis=0)
    for size in protocol['sizes']:
        tx,ty=xy(data[:size])
        for seed in protocol['seeds']:
            out=P/f'{kind}_n{size}_seed{seed}'
            if out.exists():
                if (out/'validation.json').exists() and (out/'model.pkl').exists():
                    assert load(out/'validation.json')['artifact_sha256']==sha(out/'model.pkl')
                    print('reuse completed checkpoint',out.name,flush=True);continue
                raise RuntimeError('Incomplete fit checkpoint; inspect before restarting')
            out.mkdir()
            if size==35:
                source=ROOT/f'experiments/surrogate_v3/{kind}_seed{seed}/model.pkl'
                assert sha(source)==protocol['old_fitted_baselines_sha256'][source.relative_to(ROOT).as_posix()]
                with source.open('rb') as f: artifact=pickle.load(f)
                model=artifact['model'];fit_s=0.;reused=True
            else:
                start=time.perf_counter()
                model=PerformanceSurrogate(kind,seed).fit(tx,ty,vx,vy)
                fit_s=time.perf_counter()-start;reused=False
                artifact={'model':model,'features':SizingDomain().names,'domain':SizingDomain().bounds,
                          'runtime':sys.version,'measurement_protocol':'single_condition_v3_400ppd','sklearn':sklearn.__version__}
            with (out/'model.pkl').open('wb') as f:pickle.dump(artifact,f)
            pred=model.predict(vx);metric=scores(vy,pred,scale)
            model.predict(vx[:1]);n=100
            start=time.perf_counter()
            for _ in range(n):model.predict(vx[:1])
            single=(time.perf_counter()-start)/n
            start=time.perf_counter()
            for _ in range(20):model.predict(vx)
            batch=(time.perf_counter()-start)/20
            report={'kind':kind,'train_n':size,'seed':seed,'scores':metric,
              'mean_nrmse':float(np.mean([v['normalized_rmse'] for v in metric.values()])),
              'validation_ids':[r['design_id'] for r in validation],'validation_prediction':pred.tolist(),
              'fit_s':fit_s,'reused_historical_fit':reused,'historical_fit_s_not_charged_twice':model.fit_s if reused else None,
              'single_prediction_s':single,'batch_prediction_s':batch,'batch_n':len(vx),
              'fit_warnings':model.fit_warnings,'python':sys.version,'sklearn':sklearn.__version__,
              'platform':platform.platform(),'artifact_sha256':sha(out/'model.pkl'),'test_predictions_made':False,
              'training_ids':[r['design_id'] for r in data[:size]]}
            save(out/'validation.json',report)
            print(kind,size,seed,'NRMSE',report['mean_nrmse'],'fit_s',fit_s,flush=True)


def select():
    check();assert not (D/'test/records.jsonl').exists()
    config=cfg()['models'];all_reports=[]
    for kind in cfg()['models']['kinds']:
        for n in cfg()['data']['training_sizes']:
            for s in cfg()['models']['seeds']:all_reports.append(load(P/f'{kind}_n{n}_seed{s}/validation.json'))
    means={}
    for n in cfg()['data']['training_sizes']:
        rr=[r for r in all_reports if r['kind']=='gp' and r['train_n']==n]
        means[n]={'mean_nrmse':float(np.mean([r['mean_nrmse'] for r in rr])),
          'rmse':{t:float(np.mean([r['scores'][t]['rmse'] for r in rr])) for t in TARGETS}}
    base=means[35];eligible=[]
    for n,m in means.items():
        if n==35:continue
        improvement=1-m['mean_nrmse']/base['mean_nrmse']
        per_target=all(m['rmse'][t]<=base['rmse'][t]*config['max_constraint_validation_rmse_ratio'] for t in config['constraint_targets'])
        if improvement>=config['minimum_relative_validation_improvement'] and per_target:eligible.append(n)
        m.update(relative_improvement=improvement,constraint_gate=per_target)
    chosen=min(eligible,key=lambda n:(means[n]['mean_nrmse'],n)) if eligible else 35
    selection={'selected_train_n':chosen,'selected_kind':'gp','selected_seed':0,'selection_frozen_before_test':True,
      'selection_utc':datetime.now(timezone.utc).isoformat(),'gp_validation_aggregates':means,
      'validation_gate_passed':chosen!=35,'test_can_only_veto_not_reselect':True,
      'mean_artifact_sha256':sha(P/f'gp_n{chosen}_seed0/model.pkl'),
      'all_validation_reports_sha256':{p.relative_to(ROOT).as_posix():sha(p) for p in P.glob('*/validation.json')},
      'new_fit_count':sum(not r['reused_historical_fit'] for r in all_reports),'new_fit_sum_s':sum(r['fit_s'] for r in all_reports),
      'all_60_candidates_frozen_for_final_reporting':True}
    if (P/'selection.json').exists():raise FileExistsError('Selection already frozen')
    save(P/'selection.json',selection);print(json.dumps(selection['gp_validation_aggregates'],indent=2));print('Preselected',chosen)


def calibrate():
    check();selection=load(P/'selection.json');assert not (D/'test/records.jsonl').exists()
    n=selection['selected_train_n'];artifact_path=P/f'gp_n{n}_seed0/model.pkl'
    assert sha(artifact_path)==selection['mean_artifact_sha256']
    with artifact_path.open('rb') as f: artifact=pickle.load(f)
    records=load(D/'calibration/selected.json');x,y=xy(records)
    wrapper=JointConformalGP(artifact['model']).calibrate(x,y)
    out=P/'calibrated.pkl'
    if out.exists():raise FileExistsError('Calibration already frozen')
    with out.open('wb') as f:pickle.dump({**artifact,'model':wrapper},f)
    save(P/'calibration.json',{'frozen_before_test':True,'selection_sha256':sha(P/'selection.json'),
       'calibration_records_sha256':sha(D/'calibration/selected.json'),'m':wrapper.n_calibration_,
       'rank':wrapper.rank_,'q':wrapper.q_,'artifact_sha256':sha(out),'mean_artifact_sha256':sha(artifact_path),
       'scope':'IID nominal measurement-valid subgroup; mixed stress strata/adaptive BO not covered by exchangeability guarantee'})
    print('Calibration frozen',wrapper.n_calibration_,wrapper.q_)


def evaluate(kind):
    check();assert load(D/'qa_final.json')['distinct_roles']
    test=load(D/'test/selected.json');good=[r for r in test if r['status']=='ok']
    xall,_=xy(test);x,y=xy(good);scale=xy(load(D/'base_training.json'))[1].std(axis=0)
    spec=DesignSpecification();truth=np.array([spec.is_feasible(r) for r in test])
    limits={'gain_db':1.,'ugbw_hz':1e5,'phase_margin_deg':1.,'offset_v':.001}
    near=np.zeros(len(good),dtype=bool)
    for t,bounds in spec.config['constraints'].items():
        for bound in bounds.values():near|=abs(y[:,TARGETS.index(t)]-bound)<=limits[t]
    result=[]
    for n in cfg()['data']['training_sizes']:
        for seed in cfg()['models']['seeds']:
            folder=P/f'{kind}_n{n}_seed{seed}';metadata=load(folder/'validation.json')
            assert sha(folder/'model.pkl')==metadata['artifact_sha256']
            with (folder/'model.pkl').open('rb') as f:model=pickle.load(f)['model']
            prediction=model.predict(x);all_prediction=model.predict(xall)
            predicted=np.array([all(spec.check_metrics(dict(zip(TARGETS,v))).values()) for v in all_prediction])
            rr={'kind':kind,'train_n':n,'seed':seed,'valid_test_n':len(good),'total_test_n':len(test),'scores':scores(y,prediction,scale),
              'constraint_boundary_n':int(near.sum()),'boundary_scores':scores(y[near],prediction[near],scale) if near.sum()>1 else None,
              'predicted_pass_n_all':int(predicted.sum()),'false_pass_n_all':int((predicted&~truth).sum()),
              'false_pass_rate_among_predicted':float((predicted&~truth).sum()/predicted.sum()) if predicted.any() else None,
              'false_pass_n_valid':int(sum(predicted[i] and not truth[i] for i,r in enumerate(test) if r['status']=='ok')),
              'true_feasible_n':int(truth.sum()),'valid_test_ids':[r['design_id'] for r in good],
              'test_ids':[r['design_id'] for r in test],'prediction_all':all_prediction.tolist(),
              'truth_valid':y.tolist(),'artifact_sha256':sha(folder/'model.pkl'),'mean_nrmse':None}
            rr['mean_nrmse']=float(np.mean([v['normalized_rmse'] for v in rr['scores'].values()]))
            if kind=='gp':
                _,lo,hi=model.predict(x,True)
                rr['raw_intervals']={'marginal_covered_n':dict(zip(TARGETS,map(int,((y>=lo)&(y<=hi)).sum(axis=0)))),
                  'joint_covered_n':int(np.all((y>=lo)&(y<=hi),axis=1).sum()),'denominator':len(y),
                  'mean_width':dict(zip(TARGETS,map(float,(hi-lo).mean(axis=0))))}
            result.append(rr)
    output=P/f'test_{kind}.json'
    if output.exists():raise FileExistsError('Final test evaluation already saved; do not tune and rerun')
    save(output,{'kind':kind,'reports':result,'test_records_sha256':sha(D/'test/records.jsonl'),
                 'selection_sha256':sha(P/'selection.json'),'no_reselection_from_test':True})
    print(kind,'fixed evaluations',len(result),'valid_test_n',len(good))


def finalize():
    check();selection=load(P/'selection.json');configuration=cfg()['models']
    all_reports=[r for kind in cfg()['models']['kinds'] for r in load(P/f'test_{kind}.json')['reports']]
    n=selection['selected_train_n']
    baseline=next(r for r in all_reports if r['kind']=='gp' and r['train_n']==35 and r['seed']==0)
    candidate=next(r for r in all_reports if r['kind']=='gp' and r['train_n']==n and r['seed']==0)
    policy=configuration['blind_veto']
    gates={'validation_gate':selection['validation_gate_passed'],
      'blind_mean_nrmse_ratio':candidate['mean_nrmse']<=baseline['mean_nrmse']*policy['max_mean_nrmse_ratio'],
      'blind_constraint_rmse':all(candidate['scores'][t]['rmse']<=baseline['scores'][t]['rmse']*policy['max_constraint_rmse_ratio'] for t in configuration['constraint_targets']),
      'valid_subgroup_false_passes':candidate['false_pass_n_valid']<=policy['max_valid_subgroup_point_false_passes'],
      'full_population_false_passes':candidate['false_pass_n_all']<=baseline['false_pass_n_all']}
    promote=all(gates.values())
    rr=load(D/'test/selected.json');xx,yy=xy(rr);valid=np.array([r['status']=='ok' for r in rr])
    truth=np.array([DesignSpecification().is_feasible(r) for r in rr]);spec=DesignSpecification()
    with (P/'calibrated.pkl').open('rb') as f:calibrated=pickle.load(f)['model']
    model=calibrated.base
    intervals={}
    for name,predictor in [('raw',model),('joint_conformal',calibrated)]:
        point,lo,hi=predictor.predict(xx,True)
        cov=(yy[valid]>=lo[valid])&(yy[valid]<=hi[valid])
        conserv=np.ones(len(rr),dtype=bool);reject=np.zeros(len(rr),dtype=bool)
        for t,b in spec.config['constraints'].items():
            j=TARGETS.index(t)
            conserv&=(lo[:,j]>=b.get('min',-np.inf))&(hi[:,j]<=b.get('max',np.inf))
            reject|=(hi[:,j]<b.get('min',-np.inf))|(lo[:,j]>b.get('max',np.inf))
        widths=(hi-lo)[valid].mean(axis=0)
        strata={}
        for s in sorted({r['stratum'] for r in rr}):
            mask=np.array([r['stratum']==s for r in rr])&valid
            covered=(yy[mask]>=lo[mask])&(yy[mask]<=hi[mask])
            strata[s]={'valid_n':int(mask.sum()),'joint_covered_n':int(np.all(covered,axis=1).sum()),
                       'marginal_covered_n':dict(zip(TARGETS,map(int,covered.sum(axis=0))))}
        intervals[name]={'valid_n':int(valid.sum()),'joint_covered_n':int(np.all(cov,axis=1).sum()),
          'marginal_covered_n':dict(zip(TARGETS,map(int,cov.sum(axis=0)))),
          'mean_width':dict(zip(TARGETS,[float(w) if np.isfinite(w) else None for w in widths])),
          'unbounded_intervals':int((~np.isfinite(lo)|~np.isfinite(hi)).any(axis=1).sum()),
          'conservative_pass_n_all':int(conserv.sum()),'conservative_false_pass_n_all':int((conserv&~truth).sum()),
          'uncertain_n_all':int((~conserv&~reject).sum()),'predicted_infeasible_n_all':int(reject.sum()),
          'strata':strata,'not_a_measurement_validity_classifier':True}
    decision={'status':'final_evaluation_complete_once','selection_sha256':sha(P/'selection.json'),
      'test_records_sha256':sha(D/'test/records.jsonl'),'preselected_train_n':n,'promotion_checks':gates,
      'promote_default':promote,'approved_train_n':n if promote else 35,
      'production_artifact':f'experiments/v1_0/surrogate/gp_n{n}_seed0/model.pkl' if promote else 'experiments/surrogate_v3/gp_seed0/model.pkl',
      'baseline':baseline,'preselected':candidate,'interval_evaluation':intervals,
      'new_fits':selection['new_fit_count'],'new_fit_sum_s':selection['new_fit_sum_s'],
      'all_60_fixed_evaluations':all_reports,'no_candidate_reselection_after_test':True,
      'calibration_production':'opt_in_only; coverage/width/triage reported, no downstream gain inferred',
      'efficiency_scope':'prediction latency is not end-to-end optimization acceleration'}
    if (P/'test_evaluation.json').exists():raise FileExistsError('Final decision already saved')
    save(P/'test_evaluation.json',decision)
    print(json.dumps({'promotion_checks':gates,'promote_default':promote,'approved_train_n':decision['approved_train_n'],
                      'baseline_nrmse':baseline['mean_nrmse'],'candidate_nrmse':candidate['mean_nrmse'],'intervals':intervals},indent=2))


if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('stage',choices=['prepare','fit','select','calibrate','evaluate','finalize']);ap.add_argument('--kind',choices=['gp','xgboost','mlp'],default='gp');args=ap.parse_args()
    with threadpool_limits(limits=1):
        if args.stage=='prepare':prepare()
        elif args.stage=='fit':fit(args.kind)
        elif args.stage=='select':select()
        elif args.stage=='calibrate':calibrate()
        elif args.stage=='evaluate':evaluate(args.kind)
        else:finalize()
