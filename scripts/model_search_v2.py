"""Prospective model selection: train/CV/dev only; fresh SPICE test after freeze."""
import argparse
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import pickle
import subprocess
import time
import numpy as np
from scipy.stats import qmc
from sklearn.model_selection import KFold
from sklearn.metrics import r2_score
import yaml
from analogpilot.circuits.registry import PROJECT_ROOT as ROOT
from analogpilot.optimization.search import SizingDomain
from analogpilot.datasets.curation import parameter_signature
from analogpilot.simulator import NgspiceSimulator,Conditions
from analogpilot.simulator.reliability import assess_evidence
from analogpilot.surrogate import TARGETS
from analogpilot.surrogate.advanced import StructuredSurrogate
from analogpilot.verification import DesignSpecification

P=ROOT/'experiments/model_search_v2';D=ROOT/'datasets/model_search_v2'
def load(p):return json.loads(Path(p).read_text(encoding='utf-8'))
def save(p,x):Path(p).write_text(json.dumps(x,indent=2,ensure_ascii=False,allow_nan=False),encoding='utf-8')
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def cfg():return yaml.safe_load((ROOT/'configs/model_search_v2_frozen.yaml').read_text(encoding='utf-8'))
def git(*args):return subprocess.check_output(['git','-c',f'safe.directory={ROOT.as_posix()}',*args],cwd=ROOT)
def xy(rr,domain):return np.array([domain.encode(r['params']) for r in rr]),np.array([[r['metrics'][t] for t in TARGETS] for r in rr])
def scale():return np.maximum(np.std([[r['metrics'][t] for t in TARGETS] for r in load(ROOT/'datasets/v1_0/base_training.json')],axis=0),1e-8)
def scores(y,p):
    delta=np.abs(y-p);rmse=np.sqrt(np.mean((y-p)**2,axis=0))
    return {'mean_nrmse':float(np.mean(rmse/scale())),
      'targets':{t:{'mae':float(delta[:,j].mean()),'rmse':float(rmse[j]),'r2':float(r2_score(y[:,j],p[:,j])),
         'q95_absolute_error':float(np.quantile(delta[:,j],.95))} for j,t in enumerate(TARGETS)}}
def check():
    f=load(P/'freeze.json')
    for p,h in f['input_sha256'].items():assert sha(ROOT/p)==h,p
    return f


def prepare():
    assert not P.exists() and not D.exists()
    P.mkdir();D.mkdir()
    configuration=cfg();prior=load(ROOT/configuration['training'])
    ambiguous=[json.loads(s) for s in (ROOT/'datasets/v1_0/training/records.jsonl').read_text(encoding='utf-8').splitlines() if json.loads(s)['status']!='ok']
    assert len(prior)==256 and len(ambiguous)==39
    save(P/'prior.json',prior+ambiguous)
    paths=git('ls-files','-z','*.jsonl','*result.json','*verification.json').decode().split('\x00')
    signatures=set();input_hashes={}
    for path in paths:
        if not path or not (ROOT/path).exists():continue
        try:
            data=[json.loads(s) for s in (ROOT/path).read_text(encoding='utf-8').splitlines()] if path.endswith('.jsonl') else [load(ROOT/path)]
        except (ValueError,UnicodeError):continue
        for r in data:
            if isinstance(r,dict) and isinstance(r.get('params'),dict):signatures.add(parameter_signature(r['params']))
    domain=SizingDomain();engine=qmc.Sobol(5,scramble=True,seed=configuration['new_test']['seed'])
    unique={}
    for u in engine.random_base2(12):
        params=domain.decode(u);s=parameter_signature(params)
        if s not in signatures and s not in unique:unique[s]=params
    pool=list(unique.values());iid=pool[:42];remaining=pool[42:]
    # Unlabeled boundary selection uses the frozen GP256, not a new candidate.
    artifact=ROOT/'experiments/v1_0/surrogate/gp_n256_seed0/model.pkl'
    with artifact.open('rb') as stream:reference=pickle.load(stream)['model']
    pred=reference.predict(np.array([domain.encode(p) for p in remaining]));spec=DesignSpecification()
    distance=np.full(len(remaining),np.inf)
    for t,b in spec.config['constraints'].items():
        j=TARGETS.index(t)
        for value in b.values():distance=np.minimum(distance,np.abs(pred[:,j]-value)/scale()[j])
    boundary=[remaining[i] for i in np.argsort(distance,kind='stable')[:14]]
    assignment=[{'index':i,'stratum':'iid' if i<42 else 'predicted_boundary','params':params} for i,params in enumerate(iid+boundary)]
    assert len({parameter_signature(r['params']) for r in assignment})==56
    save(D/'assignments.json',assignment)
    for path in ['configs/model_search_v2_frozen.yaml',configuration['training'],configuration['development_validation'],configuration['calibration'],
       'datasets/v1_0/base_training.json','src/analogpilot/surrogate/advanced.py','src/analogpilot/surrogate/models.py','scripts/model_search_v2.py']:
        input_hashes[path]=sha(ROOT/path)
    input_hashes['datasets/model_search_v2/assignments.json']=sha(D/'assignments.json')
    input_hashes['experiments/model_search_v2/prior.json']=sha(P/'prior.json')
    save(P/'freeze.json',{'source_git_sha':git('rev-parse','HEAD').decode().strip(),'created_utc':datetime.now(timezone.utc).isoformat(),
      'input_sha256':input_hashes,'excluded_historical_unique_designs':len(signatures),'old_test_read_for_selection':False,
      'dedup_only_old_design_parameters_read':True,'boundary_reference_sha256':sha(artifact),'no_new_labels_exist':True})
    save(P/'baseline.json',{'started_utc':datetime.now(timezone.utc).isoformat(),'source_commit':git('rev-parse','HEAD').decode().strip(),
      'max_attempts':131,'reserved_final_attempts':61,'max_wall_seconds':7200,'baseline_known_spice_processes':4355,
      'parent_campaign':'experiments/v1_0','parent_attempts':1869,'combined_authorized_limit':2000})
    print('Prepared56 new designs; original2000 budget has131 remaining, no enlargement',flush=True)


def fit():
    check();assert not (D/'records.jsonl').exists()
    domain=SizingDomain();c=cfg();rr=load(ROOT/c['training']);x,y=xy(rr,domain);vx,vy=xy(load(ROOT/c['development_validation']),domain)
    folds=list(KFold(4,shuffle=True,random_state=92001).split(x));all_results=[]
    for variant in c['variants']:
        out=P/variant;out.mkdir(exist_ok=False);oof=np.empty_like(y);folds_report=[]
        for index,(tr,va) in enumerate(folds):
            m=StructuredSurrogate(variant,0).fit(x[tr],y[tr]);oof[va]=m.predict(x[va])
            folds_report.append({'fold':index,'fit_s':m.fit_s,'warnings':m.fit_warnings,'scores':scores(y[va],oof[va])})
            print(variant,'fold',index+1,'/4',flush=True)
        model=StructuredSurrogate(variant,0).fit(x,y);validation=model.predict(vx)
        start=time.perf_counter()
        for _ in range(100):model.predict(vx[:1])
        latency=(time.perf_counter()-start)/100
        with (out/'model.pkl').open('wb') as f:pickle.dump({'model':model,'features':domain.names,'domain':domain.bounds,
           'measurement_protocol':'single_condition_v3_400ppd','train_n':256,'variant':variant},f)
        result={'variant':variant,'cv':scores(y,oof),'validation':scores(vy,validation),'folds':folds_report,
          'fit_s':model.fit_s,'single_prediction_s':latency,'warnings':model.fit_warnings,'artifact_sha256':sha(out/'model.pkl'),
          'oof_prediction':oof.tolist(),'validation_prediction':validation.tolist(),'test_labels_seen':False}
        save(out/'development.json',result);all_results.append(result)
        print(variant,'CV',result['cv']['mean_nrmse'],'DEV',result['validation']['mean_nrmse'],flush=True)
    save(P/'development.json',{'results':all_results,'folds':'Same4 design folds, seed92001; no old or new test labels selected models'})


def select():
    check();assert not (D/'records.jsonl').exists();assert not (P/'selection.json').exists()
    results=load(P/'development.json')['results'];base=results[0];policy=cfg()['selection'];eligible=[]
    for r in results:
        r['selection_gates']={'cv':r['cv']['mean_nrmse']<=base['cv']['mean_nrmse']*.95,
          'validation':r['validation']['mean_nrmse']<=base['validation']['mean_nrmse']*.95,
          'constraint_rmse':all(r['validation']['targets'][t]['rmse']<=base['validation']['targets'][t]['rmse']*1.1 for t in policy['constraints'])}
        if all(r['selection_gates'].values()):eligible.append(r)
    selected=min(eligible,key=lambda r:(r['validation']['mean_nrmse'],r['cv']['mean_nrmse'],cfg()['variants'].index(r['variant']))) if eligible else base
    with (P/selected['variant']/'model.pkl').open('rb') as f:artifact=pickle.load(f)
    model=artifact['model'];domain=SizingDomain();cx,cy=xy(load(ROOT/cfg()['calibration']),domain)
    error=np.max(np.abs(cy-model.predict(cx))/scale(),axis=1);rank=int(np.ceil((len(error)+1)*.95));assert rank<=len(error)
    q=float(np.sort(error)[rank-1]);model.interval_radius=q*scale()
    with (P/'calibrated_selected.pkl').open('wb') as f:pickle.dump(artifact,f)
    selection={'selected':selected['variant'],'gates_passed':bool(eligible),'results':results,
      'selection_utc':datetime.now(timezone.utc).isoformat(),'test_labels_seen':False,'test_may_veto_never_reselect':True,
      'mean_artifact_sha256':selected['artifact_sha256'],'calibrated_artifact_sha256':sha(P/'calibrated_selected.pkl'),
      'calibration':{'n':len(error),'rank':rank,'q':q,'radius':model.interval_radius.tolist(),
        'scope':'Previously public v1 calibration reused for intervals only after mean selection; fresh mixed holdout coverage descriptive, not unconditional guarantee'}}
    save(P/'selection.json',selection)
    print(json.dumps({'selected':selected['variant'],'gates_passed':bool(eligible),'calibration_q':q},indent=2))


def test():
    check();selection=load(P/'selection.json');assert not (D/'records.jsonl').exists()
    assert sha(P/'calibrated_selected.pkl')==selection['calibrated_artifact_sha256']
    simulator=NgspiceSimulator(output_root=D/'runs');records=[];domain=SizingDomain()
    selection_hash=sha(P/'selection.json')
    for a in load(D/'assignments.json'):
        r=simulator.simulate(a['params'],Conditions(),seed=92002,use_cache=False);r.update(test_index=a['index'],stratum=a['stratum'])
        records.append(r)
        with (D/'records.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps(r,ensure_ascii=False)+'\n')
        print('newholdout',len(records),'/56',r['status'],flush=True)
    good=[r for r in records if r['status']=='ok'];x,y=xy(good,domain);allx,_=xy(records,domain);spec=DesignSpecification()
    results={}
    for name,path in [('gp35',ROOT/'experiments/surrogate_v3/gp_seed0/model.pkl'),('gp256',ROOT/'experiments/v1_0/surrogate/gp_n256_seed0/model.pkl'),
       ('selected',P/'calibrated_selected.pkl')]:
        with path.open('rb') as f:model=pickle.load(f)['model']
        prediction=model.predict(x);allpred=model.predict(allx)
        passed=[all(spec.check_metrics(dict(zip(TARGETS,v))).values()) for v in allpred]
        result=scores(y,prediction);result.update(artifact_sha256=sha(path),valid_n=len(good),total_n=len(records),
          false_pass_valid=sum(p and r['status']=='ok' and not spec.is_feasible(r) for p,r in zip(passed,records)),
          false_pass_all=sum(p and not spec.is_feasible(r) for p,r in zip(passed,records)),prediction_all=allpred.tolist())
        if name=='selected':
            _,lo,hi=model.predict(x,True);result['calibrated_joint_covered']=int(np.all((y>=lo)&(y<=hi),axis=1).sum());result['interval_width_mean']=(hi-lo).mean(axis=0).tolist()
        results[name]=result
    new=results['selected'];base=results['gp256']
    gates={'development':selection['gates_passed'],'mean':new['mean_nrmse']<=base['mean_nrmse']*.95,
      'constraints':all(new['targets'][t]['rmse']<=base['targets'][t]['rmse']*1.1 for t in cfg()['selection']['constraints']),
      'valid_false_pass':new['false_pass_valid']==0,'all_false_pass':new['false_pass_all']<=base['false_pass_all']}
    assert selection_hash==sha(P/'selection.json')
    save(P/'test_evaluation.json',{'results':results,'selection_sha256':selection_hash,'records_sha256':sha(D/'records.jsonl'),
      'gates':gates,'promotion_eligible':all(gates.values()),'statuses':dict(__import__('collections').Counter(r['status'] for r in records)),
      'old_test_rerun':False,'new_labels_only_after_frozen_selection':True,'no_candidate_reselection':True})
    print(json.dumps({'test_n':56,'valid_n':len(good),'selected':selection['selected'],'gates':gates},indent=2))


if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('stage',choices=['prepare','fit','select','test']);a=ap.parse_args()
    globals()[a.stage]()
