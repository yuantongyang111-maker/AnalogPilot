"""New independent validation/final-test study with no outcome-derived features."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import pickle
import time
import numpy as np
import yaml
from sklearn.metrics import precision_recall_fscore_support,average_precision_score
from analogpilot.circuits.registry import PROJECT_ROOT as ROOT
from analogpilot.optimization.search import SizingDomain
from analogpilot.simulator import Conditions,NgspiceSimulator
from analogpilot.active_learning.risk import MeasurementRisk,RISK_ROOT as OUT
from analogpilot.simulator.reliability import assess_evidence
from analogpilot.verification import DesignSpecification

CFG=ROOT/'configs/final_product_risk_frozen.yaml'
def load(p): return json.loads(Path(p).read_text(encoding='utf-8'))
def rows(p): return [json.loads(s) for s in Path(p).read_text(encoding='utf-8').splitlines()]
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,r): Path(p).write_text(json.dumps(r,indent=2,allow_nan=False),encoding='utf-8')
def sig(p): return tuple((k,round(float(v),12)) for k,v in sorted(p.items()))


def prepare():
    cfg=yaml.safe_load(CFG.read_text(encoding='utf-8'))
    OUT.mkdir(exist_ok=False)
    d=SizingDomain()
    known=set()
    for p in ROOT.rglob('result.json'):
        r=load(p)
        if len(r.get('params',{}))==23: known.add(sig(r['params']))
    raw_lookup={}
    for source in (ROOT/'datasets').glob('*/records.jsonl'):
        for r in rows(source):
            if len(r.get('params',{}))==23: known.add(sig(r['params']))
    for source in (ROOT/'experiments').rglob('records.jsonl'):
        for r in rows(source):
            if len(r.get('params',{}))==23:
                known.add(sig(r['params']))
                raw_lookup[r['run_id']]=r
    training={}
    for r in rows(ROOT/cfg['training_source']):
        if '/cold_v3/' not in r['source_dir'].replace('\\','/'): continue
        if not all(0<=v<=1 for v in d.encode(r['params'])): continue
        training.setdefault(sig(r['params']),r)
    save(OUT/'training.json',list(training.values()))
    # Both optimizers receive the same64 input-space maximin historical rows.
    train_rows=sorted(training.values(),key=lambda r:r['design_id'])
    tx=np.array([d.encode(r['params']) for r in train_rows]); selected=[]
    distance=np.sum((tx-.5)**2,axis=1)
    for _ in range(min(64,len(train_rows))):
        idx=int(np.argmax(distance)); selected.append(idx)
        distance=np.minimum(distance,np.sum((tx-tx[idx])**2,axis=1)); distance[selected]=-1
    with (OUT/'optimization_prior.jsonl').open('w',encoding='utf-8') as stream:
        for idx in selected:
            source_result=Path(train_rows[idx]['source_dir'])/'result.json'
            r=load(source_result) if source_result.exists() else dict(raw_lookup[train_rows[idx]['run_id']])
            r['reliability']=train_rows[idx]['reliability']
            stream.write(json.dumps(r,allow_nan=False)+'\n')
    candidates=[]
    for role,seed in cfg['sampling_seeds'].items():
        rng=np.random.default_rng(seed)
        for i in range(cfg['attempts_per_role']):
            while True:
                p=d.decode(rng.random(5))
                if sig(p) not in known: break
            known.add(sig(p))
            candidates.append({'role':role,'index':i,'params':p,'seed':seed})
    save(OUT/'candidates.json',candidates)
    inputs=['configs/final_product_risk_frozen.yaml','scripts/failure_risk_study.py',
            'src/analogpilot/active_learning/risk.py','src/analogpilot/simulator/reliability.py',
            'src/analogpilot/simulator/ngspice.py',cfg['training_source']]
    save(OUT/'freeze.json',{'input_sha256':{p:sha(ROOT/p) for p in inputs},
       'training_sha256':sha(OUT/'training.json'),'candidate_sha256':sha(OUT/'candidates.json'),
       'optimization_prior_sha256':sha(OUT/'optimization_prior.jsonl'),
       'training_unique_n':len(training),'training_categories':dict(Counter(r['reliability']['category'] for r in training.values())),
       'presimulation_features_only':True,'history_acquisition_calls':625,
       'new_spice_budget':80,'old_model_refinement_blind_used_for_selection':False})
    print('Prepared risk training rows',len(training),'and80 new role-assigned candidates')


def check():
    f=load(OUT/'freeze.json')
    assert all(sha(ROOT/p)==h for p,h in f['input_sha256'].items())
    assert sha(OUT/'training.json')==f['training_sha256'] and sha(OUT/'candidates.json')==f['candidate_sha256']
    assert sha(OUT/'optimization_prior.jsonl')==f['optimization_prior_sha256']
    return yaml.safe_load(CFG.read_text(encoding='utf-8'))


def fit():
    cfg=check(); d=SizingDomain(); r=load(OUT/'training.json')
    x=np.array([d.encode(t['params']) for t in r]); y=np.array([not t['reliability']['measurement_valid'] for t in r])
    for kind in cfg['models']:
        p=OUT/kind; p.mkdir(exist_ok=False)
        start=time.perf_counter(); model=MeasurementRisk(kind).fit(x,y)
        with (p/'model.pkl').open('wb') as stream: pickle.dump(model,stream)
        save(p/'fit.json',{'kind':kind,'fit_s':time.perf_counter()-start,'train_n':len(r),'invalid_n':int(y.sum()),'features':d.names})


def simulate(role):
    cfg=check(); out=OUT/role; out.mkdir(exist_ok=False)
    if role=='test' and not (OUT/'selection.json').exists(): raise RuntimeError('Selection must be frozen before final test')
    candidates=[r for r in load(OUT/'candidates.json') if r['role']==role]
    sim=NgspiceSimulator(output_root=out/'runs')
    start=time.perf_counter()
    def run(c):
        r=sim.simulate(c['params'],Conditions(**cfg['conditions']),seed=c['seed'],use_cache=False)
        r['reliability']=assess_evidence(r,DesignSpecification())
        r.update(role=role,candidate_index=c['index'])
        return r
    with ThreadPoolExecutor(max_workers=cfg['workers']) as pool,(out/'records.jsonl').open('w',encoding='utf-8') as stream:
        data=[]
        for r in pool.map(run,candidates):
            data.append(r); stream.write(json.dumps(r,allow_nan=False)+'\n'); stream.flush()
    save(out/'summary.json',{'count':len(data),'categories':dict(Counter(r['reliability']['category'] for r in data)),
      'wall_s':time.perf_counter()-start,'simulation_sum_s':sum(r['elapsed_s'] for r in data),
      'records_sha256':sha(out/'records.jsonl'),
      'selection_sha256':sha(OUT/'selection.json') if role=='test' else None})
    print(role,load(out/'summary.json'))


def metrics(y,score,threshold):
    pred=score>=threshold
    p,r,f,_=precision_recall_fscore_support(y,pred,average='binary',zero_division=0)
    good=~y
    return {'precision':float(p),'recall':float(r),'f1':float(f),
            'pr_auc_average_precision':float(average_precision_score(y,score)),
            'valid_n':int(good.sum()),'invalid_n':int(y.sum()),'rejected_n':int(pred.sum()),
            'valid_rejected_n':int((pred&good).sum()),'invalid_allowed_n':int((~pred&y).sum()),
            'valid_error_rejection_rate':float((pred&good).sum()/max(1,good.sum())),
            'invalid_error_allow_rate':float((~pred&y).sum()/max(1,y.sum())),
            'allowed_fraction':float((~pred).mean())}


def evaluate(role):
    cfg=check(); d=SizingDomain(); data=rows(OUT/role/'records.jsonl')
    if (OUT/role/'evaluation.json').exists(): raise FileExistsError('Evaluation refuses overwrite')
    x=np.array([d.encode(r['params']) for r in data]); y=np.array([not r['reliability']['measurement_valid'] for r in data])
    evaluations={}; artifacts={}
    for kind in cfg['models']:
        with (OUT/kind/'model.pkl').open('rb') as stream: m=pickle.load(stream)
        scores=m.predict_risk(x)
        evaluations[kind]={'scores':scores.tolist(),'thresholds':{str(t):metrics(y,scores,t) for t in cfg['thresholds']}}
        artifacts[kind]=sha(OUT/kind/'model.pkl')
    save(OUT/role/'evaluation.json',{'role':role,'y_invalid':y.tolist(),'evaluations':evaluations,
         'feature_scope':'parameters only; GP uses frozen predictive uncertainty, no measured validation/test performance',
         'ids':[r['design_id'] for r in data]})
    if role=='validation':
        sufficient=(~y).sum()>=cfg['minimum_validation_valid'] and y.sum()>=cfg['minimum_validation_invalid']
        eligible=[(kind,t,m) for kind,e in evaluations.items() for t,m in e['thresholds'].items()
                  if m['valid_error_rejection_rate']<=cfg['maximum_validation_good_rejection']]
        best=sorted(eligible,key=lambda v:(-v[2]['f1'],v[2]['rejected_n'],cfg['models'].index(v[0])))[0]
        if not sufficient: best=('legal_only','1.01',evaluations['legal_only']['thresholds']['1.01'])
        save(OUT/'selection.json',{'selected':best[0],'threshold':float(best[1]),'validation_metrics':best[2],
           'enough_validation_outcomes':bool(sufficient),'artifact_sha256':artifacts,
           'validation_sha256':sha(OUT/'validation/records.jsonl'),'selection_rule':cfg['selection'],
           'scope':'Risk ranking only, never hard release; observed label pool mostly multicrosover C, no broad D/E generalization'})
        print('Selected',best[0],best[1],best[2])
    else:
        assert sha(OUT/'selection.json')==load(OUT/'test/summary.json')['selection_sha256']
        print('Final test evaluated once; no reselection')


if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('stage',choices=['prepare','fit','validation','select','test','evaluate_test'])
    p.add_argument('--output',default=str(OUT.relative_to(ROOT))); a=p.parse_args()
    OUT=(ROOT/a.output).resolve()
    if not OUT.is_relative_to(ROOT): raise ValueError('Study output must stay in project')
    {'prepare':prepare,'fit':fit,'validation':lambda:simulate('validation'),'select':lambda:evaluate('validation'),
     'test':lambda:simulate('test'),'evaluate_test':lambda:evaluate('test')}[a.stage]()
