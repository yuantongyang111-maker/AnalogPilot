"""Independently audit frozen refinement inputs without model fitting or SPICE.

Default execution only prints a report. --output saves a new report inside the
project, refusing to overwrite any existing evidence. Refinement-study outputs
are excluded from the previous-design search because they did not predate it.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path

import numpy as np
from analogpilot.optimization.search import SizingDomain

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'experiments/model_refinement_v1'


def load(path): return json.loads(Path(path).read_text(encoding='utf-8'))
def rows(path): return [json.loads(s) for s in Path(path).read_text(encoding='utf-8').splitlines()]
def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def signature(params): return tuple((k,round(float(v),12)) for k,v in sorted(params.items()))


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--output',help='Optional new JSON report inside project; existing path refused')
    args=parser.parse_args()
    target=(ROOT/args.output).resolve() if args.output else None
    if target is not None:
        if not target.is_relative_to(ROOT): raise ValueError('Audit output must stay in project')
        if target.exists(): raise FileExistsError('Refusing to overwrite audit evidence')

    protocol=load(OUT/'protocol.json')
    cfg=protocol['config']
    assert cfg['history_sources']==['experiments/optimization/cold_v3']
    domain=SizingDomain(path=ROOT/cfg['domain'])
    base=rows(ROOT/cfg['base_dataset']/'records.jsonl')
    splits=load(ROOT/cfg['base_dataset']/'splits.json')
    new=load(OUT/'candidates.json')
    history=load(OUT/'historical_training_rows.json')
    roles=Counter(r['role'] for r in new)
    assert len(new)==64 and roles=={'calibration':32,'blind':32}
    new_signatures={signature(r['params']) for r in new}
    assert len(new_signatures)==64
    for role in ('calibration','blind'):
        subset=[r for r in new if r['role']==role]
        assert [r['index'] for r in subset]==list(range(32))
        assert all(r['seed']==cfg['new_data']['iid_seeds'][role] for r in subset)

    known=set()
    known_files=0
    for pattern in ('datasets/**/records.jsonl','experiments/**/records.jsonl','experiments/**/result.json'):
        for path in ROOT.glob(pattern):
            if OUT in path.parents: continue
            known_files+=1
            for record in (rows(path) if path.suffix=='.jsonl' else [load(path)]):
                if len(record.get('params',{}))==23:
                    known.add(signature(record['params']))
    assert not new_signatures&known
    for record in new:
        params=record['params']
        domain.spec.validate(params)
        assert len(params)==23
        assert all(params[k]==v for k,v in domain.initial.items() if k not in domain.names)
        assert all(lo<=params[k]<=hi for k,(lo,hi) in domain.bounds.items())

    history_signatures={signature(r['params']) for r in history}
    assert len(history)==len(history_signatures)==128
    base_signatures={signature(r['params']) for r in base}
    excluded=set(splits['validation']+splits['test'])
    assert not history_signatures&base_signatures
    assert not {r['design_id'] for r in history}&excluded
    assert not new_signatures&history_signatures

    source=[]
    for path in sorted((ROOT/'experiments/optimization/cold_v3').glob('*/records.jsonl')):
        source+=rows(path)
    source_ids={r['run_id'] for r in source}
    metrics=('gain_db','ugbw_hz','phase_margin_deg','power_mw','offset_v')
    def valid(record):
        return (record.get('status')=='ok' and record.get('unity_crossing_count')==1
                and all(math.isfinite(record['metrics'].get(k,float('nan'))) for k in metrics))
    for record in history:
        assert record['run_id'] in source_ids and valid(record)
        assert record['adapter']==cfg['protocol'] and record['ac_points_per_decade']==400
        assert record['conditions']==cfg['conditions'] and record['circuit']=='amp_smc'
        assert record['pdk_hash']==domain.spec.pdk_hash
        assert record['circuit_hash']==domain.spec.circuit_hash
        domain.spec.validate(record['params'])
        assert all(record['params'][k]==v for k,v in domain.initial.items() if k not in domain.names)
        assert all(lo<=record['params'][k]<=hi for k,(lo,hi) in domain.bounds.items())
        original=next(r for r in source if r['run_id']==record['run_id'])
        assert record==original

    assert sha(ROOT/'configs/model_refinement_frozen.yaml')==protocol['config_sha256']
    assert sha(OUT/'candidates.json')==protocol['candidates_sha256']
    assert sha(OUT/'historical_training_rows.json')==protocol['historical_rows_sha256']
    assert all(sha(ROOT/p)==digest for p,digest in protocol['input_sha256'].items())
    assert all(sha(ROOT/p)==digest for p,digest in protocol['history_sources_sha256'].items())

    # Independent reconstruction uses only legal inputs/status metadata, never
    # fits or predictions. Input distance, rather than metric values, ranks rows.
    eligible={}
    for record in source:
        if not valid(record) or record.get('adapter')!=cfg['protocol'] or record.get('conditions')!=cfg['conditions']:
            continue
        if record['design_id'] in excluded or signature(record['params']) in base_signatures: continue
        if record.get('pdk_hash')!=base[0]['pdk_hash'] or record.get('circuit_hash')!=base[0]['circuit_hash']:
            continue
        if any(record['params'][k]!=v for k,v in domain.initial.items() if k not in domain.names): continue
        if any(not lo<=record['params'][k]<=hi for k,(lo,hi) in domain.bounds.items()): continue
        eligible.setdefault(signature(record['params']),record)
    pool=sorted(eligible.values(),key=lambda r:r['design_id'])
    px=np.array([domain.encode(r['params']) for r in pool])
    tx=np.array([domain.encode(r['params']) for r in base if valid(r) and r['design_id'] in splits['train']])
    distance=np.min(((px[:,None,:]-tx[None,:,:])**2).sum(axis=2),axis=1)
    chosen=[]
    for _ in range(128):
        idx=int(np.argmax(distance))
        chosen.append(pool[idx]['run_id'])
        distance=np.minimum(distance,((px-px[idx])**2).sum(axis=1))
        distance[[i for i,r in enumerate(pool) if r['run_id'] in chosen]]=-1
    assert chosen==[r['run_id'] for r in history]
    finals=list((ROOT/'experiments/optimization/cold_v3').glob('*/final_verification.json'))
    assert len(source)==600 and len(finals)==25
    assert protocol['historical_search_calls']==600
    assert protocol['historical_final_verification_calls']==25
    assert protocol['history_acquisition_calls']==625
    assert protocol['base_pilot_acquisition_calls']==64
    assert protocol['historical_eligible_n']==len(pool)==272

    report={
        'status':'passed','created_utc':datetime.now(timezone.utc).isoformat(),
        'audit_type':'Independent input provenance and mathematical reconstruction; no fitting or SPICE',
        'fit_calls':0,'spice_calls':0,'model_predictions':0,
        'new_designs':len(new),'roles':dict(roles),'new_unique_full_parameter_signatures':len(new_signatures),
        'old_signatures_checked':len(known),'old_record_files_scanned':known_files,
        'new_overlap_old':0,'new_overlap_history':0,'new_full_params_legal':True,
        'role_indices_and_iid_seeds_match_frozen_protocol':True,
        'historical_rows':len(history),'historical_unique_parameter_signatures':len(history_signatures),
        'history_overlap_all64_base':0,'history_overlap_val_test_ids':0,
        'history_all_from_cold_only':True,'historical_rows_equal_original_source_records':True,
        'history_protocol_assets_fixed_variables_ok':True,
        'maximin_recomputed_exact_order_match':True,'historical_eligible_pool':len(pool),
        'all_protocol_hashes_match':True,'historical_search_calls':len(source),
        'historical_final_calls':len(finals),'historical_acquisition_calls':625,
        'base_pilot_acquisition_calls_separate':64,
        'hashes':{'protocol_sha256':sha(OUT/'protocol.json'),
                  'config_sha256':sha(ROOT/'configs/model_refinement_frozen.yaml'),
                  'candidates_sha256':sha(OUT/'candidates.json'),
                  'historical_rows_sha256':sha(OUT/'historical_training_rows.json'),
                  'auditor_script_sha256':sha(Path(__file__)),
                  'frozen_source_and_data_sha256':protocol['input_sha256'],
                  'historical_source_sha256':protocol['history_sources_sha256']},
        'rules':['Compare complete23-parameter signatures rounded to12 decimal places, not filenames alone',
                 'Reject overlap with previous datasets, optimizer trajectories and independent final-run records',
                 'New role assignments fixed before labels; refinement-study outputs excluded from prior search',
                 'History must be original cold_v3 records, ok, single unity crossing,400ppd,matching PDK/circuit/PVT',
                 'All18 fixed variables and five active bounds checked using audited CircuitSpec',
                 'Reconstruct maximin from272 eligible rows against35 accepted training inputs, without metric ranking',
                 'Verify frozen hashes before accepting input integrity'],
        'limitations':['History gain uses625 existing acquisition calls plus64 shared pilot calls; not a kernel-only gain',
                       'Earlier withdrawn/revalidation pipeline costs remain additional in the full project ledger',
                       'Five fit seeds share one calibration/blind cohort; not five independent test sets',
                       'IID ok-subgroup interval coverage cannot be transferred to adaptively selected BO designs',
                       'This audit proves input integrity and selection reproduction, not accuracy, calibration quality or deployment readiness',
                       'Prior search is replayed against current files outside this study; later unrelated datasets can change counts or expose overlaps']}
    if target is not None:
        target.write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf-8')
    print(json.dumps(report,indent=2,ensure_ascii=False))


if __name__=='__main__': main()
