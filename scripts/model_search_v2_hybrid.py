"""Development-driven second hypothesis; selection still precedes all56 labels."""
import argparse
from collections import Counter
from datetime import datetime,timezone
import json
import pickle
from pathlib import Path
import sys
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
import model_search_v2 as study
from analogpilot.surrogate import TARGETS
from analogpilot.surrogate.targetwise import TargetwiseSurrogate
from analogpilot.optimization.search import SizingDomain
from analogpilot.simulator import NgspiceSimulator,Conditions
from analogpilot.verification import DesignSpecification

P,D,ROOT=study.P,study.D,study.ROOT
load,save,sha=study.load,study.save,study.sha


def select():
    study.check();assert not (D/'records.jsonl').exists() and not (P/'hybrid_selection.json').exists()
    results=load(P/'development.json')['results'];base=results[0];choices=[];reasons=[]
    for t in TARGETS:
        eligible=[r for r in results if r['cv']['targets'][t]['rmse']<=base['cv']['targets'][t]['rmse']*.95
          and r['validation']['targets'][t]['rmse']<=base['validation']['targets'][t]['rmse']*.95]
        winner=min(eligible,key=lambda r:(r['validation']['targets'][t]['rmse'],r['cv']['targets'][t]['rmse'],study.cfg()['variants'].index(r['variant']))) if eligible else base
        choices.append(winner['variant']);reasons.append({'target':t,'chosen':winner['variant'],'eligible':[r['variant'] for r in eligible]})
    members={}
    for v in dict.fromkeys(choices):
        with (P/v/'model.pkl').open('rb') as f:members[v]=pickle.load(f)['model']
    model=TargetwiseSurrogate(choices,0,members);model.x_train_unit_=next(iter(members.values())).x_train_unit_
    rr=load(ROOT/study.cfg()['training']);val=load(ROOT/study.cfg()['development_validation']);domain=SizingDomain()
    _,y=study.xy(rr,domain);vx,vy=study.xy(val,domain)
    by_variant={r['variant']:r for r in results}
    oof=np.column_stack([np.array(by_variant[v]['oof_prediction'])[:,j] for j,v in enumerate(choices)])
    cv=study.scores(y,oof);validation=study.scores(vy,model.predict(vx))
    gates={'cv':cv['mean_nrmse']<=base['cv']['mean_nrmse']*.95,'validation':validation['mean_nrmse']<=base['validation']['mean_nrmse']*.95,
      'constraint_rmse':all(validation['targets'][t]['rmse']<=base['validation']['targets'][t]['rmse']*1.1 for t in study.cfg()['selection']['constraints'])}
    selection={'round':2,'selected':'targetwise' if all(gates.values()) else 'matern','target_variants':choices if all(gates.values()) else ['matern']*5,
      'gates':gates,'gates_passed':all(gates.values()),'choices':reasons,'cv':cv,'validation':validation,
      'first_round_negative_selection_sha256':sha(P/'selection.json'),'development_sha256':sha(P/'development.json'),
      'selected_utc':datetime.now(timezone.utc).isoformat(),'test_labels_exist':False,'composition_new_training_fits':0,
      'source_git_sha':study.git('rev-parse','HEAD').decode().strip(),
      'source_sha256':{path:sha(ROOT/path) for path in ['scripts/model_search_v2_hybrid.py','src/analogpilot/surrogate/targetwise.py','configs/model_search_v2_hybrid_frozen.yaml']}}
    if not all(gates.values()):
        with (P/'matern/model.pkl').open('rb') as f:baseline=pickle.load(f)['model']
        model=TargetwiseSurrogate(['matern']*5,0,{'matern':baseline});model.x_train_unit_=baseline.x_train_unit_
    cx,cy=study.xy(load(ROOT/study.cfg()['calibration']),domain);error=np.max(np.abs(cy-model.predict(cx))/study.scale(),axis=1)
    rank=int(np.ceil((len(error)+1)*.95));q=float(np.sort(error)[rank-1]);model.interval_radius=q*study.scale()
    artifact={'model':model,'features':domain.names,'domain':domain.bounds,'measurement_protocol':'single_condition_v3_400ppd','train_n':256,'variant':'targetwise','target_variants':selection['target_variants']}
    with (P/'hybrid_selected.pkl').open('wb') as f:pickle.dump(artifact,f)
    selection.update(artifact_sha256=sha(P/'hybrid_selected.pkl'),calibration={'n':32,'rank':rank,'q':q,'radius':model.interval_radius.tolist(),'scope':'Reused public v1 calibration only; fresh mixed test remains untouched, no unconditional coverage claim'})
    save(P/'hybrid_selection.json',selection)
    print(json.dumps({k:selection[k] for k in ['selected','target_variants','gates','cv','validation']},indent=2))


def check():
    study.check();s=load(P/'hybrid_selection.json')
    for p,h in s['source_sha256'].items():assert sha(ROOT/p)==h
    assert sha(P/'hybrid_selected.pkl')==s['artifact_sha256']
    return s


def test():
    selection=check();assert not (D/'records.jsonl').exists()
    selected_sha=sha(P/'hybrid_selection.json');sim=NgspiceSimulator(output_root=D/'runs');rr=[];domain=SizingDomain()
    for a in load(D/'assignments.json'):
        r=sim.simulate(a['params'],Conditions(),seed=92002,use_cache=False);r.update(test_index=a['index'],stratum=a['stratum']);rr.append(r)
        with (D/'records.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps(r,ensure_ascii=False)+'\n')
        print('newholdout',len(rr),'/56',r['status'],flush=True)
    good=[r for r in rr if r['status']=='ok'];x,y=study.xy(good,domain)
    # Failed runs have no target vector. Encode parameters independently, retaining
    # every failure in all-population feasibility counts. Clip roundoff only.
    allx=np.array([domain.encode(r['params']) for r in rr])
    assert np.all(allx>=-1e-10) and np.all(allx<=1+1e-10)
    x=np.clip(x,0,1);allx=np.clip(allx,0,1);spec=DesignSpecification();results={}
    paths={'gp35':ROOT/'experiments/surrogate_v3/gp_seed0/model.pkl','gp256':ROOT/'experiments/v1_0/surrogate/gp_n256_seed0/model.pkl','selected':P/'hybrid_selected.pkl'}
    for name,path in paths.items():
        with path.open('rb') as f:model=pickle.load(f)['model']
        predicted=model.predict(allx);validpred=model.predict(x);pass_=np.array([all(spec.check_metrics(dict(zip(TARGETS,p))).values()) for p in predicted]);truth=np.array([spec.is_feasible(r) for r in rr]);valid=np.array([r['status']=='ok' for r in rr])
        result=study.scores(y,validpred);result.update(artifact_sha256=sha(path),total_n=56,valid_n=len(good),
          false_pass_valid=int(np.sum(pass_&~truth&valid)),false_pass_all=int(np.sum(pass_&~truth)),predicted_pass_n=int(pass_.sum()),prediction_all=predicted.tolist(),valid_test_ids=[r['design_id'] for r in good])
        if name=='selected':
            _,lo,hi=model.predict(x,True);result.update(calibrated_joint_covered=int(np.all((y>=lo)&(y<=hi),axis=1).sum()),interval_width_mean=(hi-lo).mean(axis=0).tolist())
        result['strata']={}
        for stratum in ['iid','predicted_boundary']:
            mask=np.array([r['stratum']==stratum for r in good]);result['strata'][stratum]={'n':int(mask.sum()),'scores':study.scores(y[mask],validpred[mask]) if mask.sum()>1 else None}
        results[name]=result
    new,base=results['selected'],results['gp256']
    gates={'development':selection['gates_passed'],'mean':new['mean_nrmse']<=base['mean_nrmse']*.95,
      'constraints':all(new['targets'][t]['rmse']<=base['targets'][t]['rmse']*1.1 for t in study.cfg()['selection']['constraints']),
      'valid_false_pass':new['false_pass_valid']==0,'all_false_pass':new['false_pass_all']<=base['false_pass_all']}
    assert sha(P/'hybrid_selection.json')==selected_sha
    save(P/'test_evaluation.json',{'results':results,'gates':gates,'promotion_eligible':all(gates.values()),'selection_sha256':selected_sha,
      'records_sha256':sha(D/'records.jsonl'),'statuses':dict(Counter(r['status'] for r in rr)),
      'no_old_test_for_selection':True,'round1_retained_development_negative':True,'no_reselection_after_fresh_test':True})
    print(json.dumps({'statuses':dict(Counter(r['status'] for r in rr)),'gates':gates,'mean_nrmse':{k:r['mean_nrmse'] for k,r in results.items()}},indent=2))


if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('stage',choices=['select','test']);args=ap.parse_args();globals()[args.stage]()
