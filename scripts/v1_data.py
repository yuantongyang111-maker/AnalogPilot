"""Prospective ordered sampling, raw-evidence QA and protected holdout labels."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
import hashlib
import json
import os
from pathlib import Path
import pickle
import subprocess
import time

import numpy as np
from scipy.stats import qmc
import yaml
from analogpilot.circuits.registry import PROJECT_ROOT as ROOT
from analogpilot.datasets.curation import parameter_signature as sig,assert_disjoint_roles
from analogpilot.optimization.search import SizingDomain
from analogpilot.simulator import NgspiceSimulator,Conditions
from analogpilot.simulator.reliability import assess_evidence
from analogpilot.verification import DesignSpecification

P=ROOT/'experiments/v1_0'
D=ROOT/'datasets/v1_0'


def load(p): return json.loads(Path(p).read_text(encoding='utf-8'))
def rows(p): return [json.loads(s) for s in Path(p).read_text(encoding='utf-8').splitlines()]
def save(p,value): Path(p).write_text(json.dumps(value,indent=2,allow_nan=False),encoding='utf-8')
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def config(): return yaml.safe_load((ROOT/'configs/v1_0_study_frozen.yaml').read_text(encoding='utf-8'))


def prepare():
    D.mkdir(exist_ok=False)
    cfg=config();domain=SizingDomain();base=ROOT/cfg['data']['base_dataset']
    split=load(base/'splits.json')
    baseline=[r for r in rows(base/'records.jsonl') if r['status']=='ok' and r['design_id'] in split['train']]
    assert len(baseline)==35
    assert all(assess_evidence(r)['measurement_valid'] for r in baseline)
    old=set();sources={}
    for path in sorted(ROOT.rglob('records.jsonl')):
        if D in path.parents: continue
        sources[path.relative_to(ROOT).as_posix()]=sha(path)
        for r in rows(path):
            if 'params' in r: old.add(sig(r['params']))
    for path in ROOT.rglob('result.json'):
        if 'evidence' in path.relative_to(ROOT).parts: continue
        r=load(path)
        if 'params' in r: old.add(sig(r['params']))
    used=set(old)
    assignment={}
    def collect(role,vectors,count,stratum):
        output=assignment.setdefault(role,[])
        added=0
        for vector in vectors:
            params=domain.decode(vector);key=sig(params)
            if key in used: continue
            used.add(key)
            output.append({'draw_index':len(output),'role':role,'stratum':stratum,'params':params,
                           'seed':cfg['data']['seeds'][role]})
            added+=1
            if added==count: return
        raise RuntimeError(f'Insufficient unique candidate vectors for {role}')
    for role,cap in [('training',cfg['data']['training_attempt_cap']),('validation',cfg['data']['validation_attempt_cap']),('calibration',cfg['data']['calibration_attempt_cap'])]:
        seed=cfg['data']['seeds'][role]
        vectors=qmc.Sobol(5,scramble=True,seed=seed).random_base2(10) if role=='training' else np.random.default_rng(seed).random((1024,5))
        collect(role,vectors,cap,'sobol' if role=='training' else 'iid')
    seed=cfg['data']['seeds']['test'];rng=np.random.default_rng(seed)
    collect('test',rng.random((2048,5)),50,'iid')
    # Only the already-frozen old GP and old C labels define prospective stress
    # strata. No fresh label or later selected model is consulted here.
    artifact=ROOT/'experiments/surrogate_v3/gp_seed0/model.pkl'
    assert sha(artifact)==load(ROOT/'configs/model_manifest_v1.json')['default_gp_sha256']
    with artifact.open('rb') as f: gp=pickle.load(f)['model']
    pool=rng.random((8192,5));pred=gp.predict(pool)
    std=np.std([[r['metrics'][k] for k in ['gain_db','ugbw_hz','phase_margin_deg','power_mw','offset_v']] for r in baseline],axis=0)
    distance=np.minimum(abs(pred[:,0]-80)/std[0],abs(pred[:,1]-1e6)/std[1])
    collect('test',pool[np.argsort(distance,kind='stable')],20,'predicted_constraint_boundary')
    historical=[]
    for path in sorted((ROOT/'experiments/optimization/cold_v3').glob('*/records.jsonl')):
        historical.extend(r for r in rows(path) if r['status']=='ambiguous')
    vectors=[]
    for _ in range(1024):
        center=domain.encode(historical[int(rng.integers(len(historical)))]['params'])
        vectors.append(np.clip(center+rng.normal(0,.015,5),0,1))
    collect('test',vectors,10,'near_historical_ambiguity')
    assert_disjoint_roles({'base_training':baseline,**assignment})
    save(D/'base_training.json',baseline);save(D/'assignments.json',assignment)
    revision=subprocess.check_output(['git','-c',f'safe.directory={ROOT.as_posix()}','rev-parse','HEAD']).decode().strip()
    freeze={'source_git_sha':revision,'config_sha256':sha(ROOT/'configs/v1_0_study_frozen.yaml'),
      'assignments_sha256':sha(D/'assignments.json'),'base_training_sha256':sha(D/'base_training.json'),
      'preexisting_unique_signatures':len(old),'historical_sources_sha256':sources,
      'roles':{k:len(v) for k,v in assignment.items()},'boundary_selection':'old frozen GP input-only ranking, no new labels',
      'ambiguity_stratum':'new perturbed designs near existing cold-C; stress stratum, not IID claim',
      'source_sha256':{p.relative_to(ROOT).as_posix():sha(p) for p in [Path(__file__),ROOT/'src/analogpilot/datasets/curation.py',ROOT/'src/analogpilot/simulator/ngspice.py',ROOT/'src/analogpilot/simulator/reliability.py']}}
    save(D/'freeze.json',freeze)
    print(json.dumps({k:freeze[k] for k in ['roles','preexisting_unique_signatures','source_git_sha']},indent=2))


def check_freeze():
    f=load(D/'freeze.json')
    assert sha(D/'assignments.json')==f['assignments_sha256']
    assert sha(D/'base_training.json')==f['base_training_sha256']
    assert sha(ROOT/'configs/v1_0_study_frozen.yaml')==f['config_sha256']
    for p,h in f['source_sha256'].items(): assert sha(ROOT/p)==h,(p,'Frozen data-generation implementation changed')
    return f


def simulate(role):
    check_freeze();cfg=config();assignment=load(D/'assignments.json')[role]
    if role=='test':
        selection=load(P/'surrogate/selection.json');cal=load(P/'surrogate/calibration.json')
        assert selection['selection_frozen_before_test'] and cal['frozen_before_test']
        assert not (P/'surrogate/test_evaluation.json').exists()
    folder=D/role;folder.mkdir(exist_ok=True)
    path=folder/'records.jsonl';indexed=rows(path) if path.exists() else []
    candidates={sig(c['params']):c for c in assignment}
    raw=[load(p) for p in (folder/'runs').glob('*/result.json')]
    partial={p.parent for p in (folder/'runs').glob('*/testbench.cir')}
    completed={Path(r['run_dir']) for r in raw}
    if partial-completed: raise ValueError('Incomplete real attempt exists; inspect live process/evidence before retry')
    by_sig={}
    for r in raw:
        key=sig(r['params'])
        if key in by_sig: raise ValueError('Duplicate real attempt for frozen dataset design; inspect rather than silently discard')
        if key not in candidates: raise ValueError('Unassigned raw design')
        by_sig[key]=r
    # Recover completed raw evidence after a process interruption, no resimulation.
    indexed_keys={sig(r['params']) for r in indexed}
    recovered=[]
    for key,r in by_sig.items():
        if key not in indexed_keys: recovered.append({**r,**{k:v for k,v in candidates[key].items() if k!='params'}})
    if recovered:
        with path.open('a',encoding='utf-8') as f:
            for r in sorted(recovered,key=lambda r:r['draw_index']): f.write(json.dumps(r,allow_nan=False)+'\n')
        indexed+=recovered
    assert len({r['draw_index'] for r in indexed})==len(indexed)
    if any(not ((folder/'runs'/r['run_id']/'result.json').exists()) for r in indexed): raise ValueError('Missing raw evidence')
    target={'training':cfg['data']['new_training_ok_target'],'validation':cfg['data']['validation_ok_target'],'calibration':cfg['data']['calibration_ok_target']}.get(role,len(assignment))
    simulator=NgspiceSimulator(output_root=folder/'runs')
    start=time.perf_counter();old_count=len(indexed)
    def valid(r): return r['status']=='ok' and r.get('reliability',{}).get('measurement_valid',False)
    def accepted_count(): return len(indexed) if role=='test' else sum(valid(r) for r in indexed)
    def run(c):
        record=simulator.simulate(c['params'],Conditions(),seed=c['seed'],use_cache=False)
        return {**record,**{k:v for k,v in c.items() if k!='params'}}
    with ThreadPoolExecutor(max_workers=cfg['workers']) as executor:
        done={r['draw_index'] for r in indexed}
        remaining=[c for c in assignment if c['draw_index'] not in done]
        while remaining and accepted_count()<target:
            size=min(cfg['workers'],target-accepted_count(),len(remaining))
            batch=remaining[:size];remaining=remaining[size:]
            results=list(executor.map(run,batch))
            with path.open('a',encoding='utf-8') as stream:
                for r in results:
                    stream.write(json.dumps(r,allow_nan=False)+'\n');stream.flush();os.fsync(stream.fileno());indexed.append(r)
            print(role,'attempts',len(indexed),'usable',accepted_count(),'target',target,flush=True)
    ordered=sorted(indexed,key=lambda r:r['draw_index'])
    accepted=ordered if role=='test' else [r for r in ordered if valid(r)][:target]
    save(folder/'selected.json',accepted)
    assessment=DesignSpecification()
    categories=Counter(assess_evidence(r,assessment)['category'] for r in ordered)
    summary={'role':role,'attempts':len(indexed),'target':target,'selected_n':len(accepted),
      'status_counts':dict(Counter(r['status'] for r in ordered)),'category_counts':dict(categories),
      'new_calls_this_invocation':len(indexed)-old_count,'wall_s_this_invocation':time.perf_counter()-start,
      'simulation_elapsed_sum_s':sum(r['elapsed_s'] for r in ordered),'records_sha256':sha(path),
      'selected_sha256':sha(folder/'selected.json'),'target_met':len(accepted)==target,
      'frozen_selection_sha256':sha(P/'surrogate/selection.json') if role=='test' else None,
      'frozen_calibration_sha256':sha(P/'surrogate/calibration.json') if role=='test' else None}
    save(folder/'summary.json',summary)
    print(json.dumps(summary,indent=2))
    if len(accepted)!=target: raise RuntimeError('Frozen role cap exhausted; report incomplete, do not fabricate missing accepted samples')


def qa():
    freeze=check_freeze();groups={'base_training':load(D/'base_training.json')}
    stats={}
    for role in ['training','validation','calibration','test']:
        if not (D/role/'records.jsonl').exists(): continue
        rr=rows(D/role/'records.jsonl');groups[role]=rr
        summary=load(D/role/'summary.json')
        assert summary['records_sha256']==sha(D/role/'records.jsonl')
        for r in rr:
            actual=load(Path(r['run_dir'])/'result.json')
            assert sig(r['params'])==sig(actual['params']) and r['metrics']==actual['metrics']
            if r['status']=='ok': assert assess_evidence(r)['measurement_valid']
        stats[role]=summary
    counts=assert_disjoint_roles(groups)
    report={'counts':counts,'roles':stats,'training_allowed':all(stats.get(r,{}).get('target_met',False) for r in ['training','validation']),
       'raw_evidence_checked':sum(len(v) for k,v in groups.items() if k!='base_training'),
       'distinct_roles':True,'old_holdouts_used_for_tuning':False,'freeze_sha256':sha(D/'freeze.json')}
    save(D/('qa_final.json' if 'test' in groups else 'qa_training.json'),report)
    if report['training_allowed']:
        train=groups['base_training']+load(D/'training/selected.json')
        assert len(train)==256
        save(D/'training_256.json',train)
    print(json.dumps({k:v for k,v in report.items() if k!='roles'},indent=2))


if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('stage',choices=['prepare','training','validation','calibration','test','qa']);a=ap.parse_args()
    if a.stage=='prepare':prepare()
    elif a.stage=='qa':qa()
    else:simulate(a.stage)
