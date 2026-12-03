"""Independent refinement-result audit: raw reads and fixed-artifact inference only.

No model fitting, recalibration, SPICE execution, candidate selection or source
mutation. --output only writes a new audit file, refusing to overwrite evidence.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import pickle
import re
import subprocess
import time

import numpy as np
from threadpoolctl import threadpool_limits
from analogpilot.optimization.search import SizingDomain
from analogpilot.surrogate.models import TARGETS

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'experiments/model_refinement_v1'


def load(path): return json.loads(Path(path).read_text(encoding='utf-8'))
def rows(path): return [json.loads(s) for s in Path(path).read_text(encoding='utf-8').splitlines()]
def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def signature(params): return tuple((k,round(float(v),12)) for k,v in sorted(params.items()))
def close(a,b):
    assert np.allclose(a,b,rtol=1e-8,atol=1e-10,equal_nan=False),(a,b)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--output',help='Optional new audit JSON inside project')
    args=parser.parse_args()
    target=(ROOT/args.output).resolve() if args.output else None
    if target is not None:
        if not target.is_relative_to(ROOT): raise ValueError('Output must stay inside project')
        if target.exists(): raise FileExistsError('Refusing to overwrite audit evidence')
    started=time.perf_counter()
    protocol=load(OUT/'protocol.json')
    cfg=protocol['config']
    domain=SizingDomain(path=ROOT/cfg['domain'])
    candidate_rows=load(OUT/'candidates.json')
    selection=load(OUT/'selection.json')
    calibration=load(OUT/'calibration.json')
    evaluation=load(OUT/'evaluation.json')
    sources={p:sha(ROOT/p) for p in protocol['input_sha256']}
    assert sources==protocol['input_sha256']
    assert sha(ROOT/'configs/model_refinement_frozen.yaml')==protocol['config_sha256']
    assert sha(OUT/'candidates.json')==protocol['candidates_sha256']
    assert sha(OUT/'historical_training_rows.json')==protocol['historical_rows_sha256']
    assert all(sha(ROOT/p)==digest for p,digest in protocol['history_sources_sha256'].items())
    spec_path=ROOT/'configs/spec_v1.yaml'
    import yaml
    specification=yaml.safe_load(spec_path.read_text(encoding='utf-8'))
    # The original study used this project-wide frozen spec without repeating
    # its SHA in protocol.json. Check unchanged Git bytes independently now.
    spec_source_matches={}
    for commit in {protocol['source_git_sha'],selection['source_git_sha']}:
        original=subprocess.check_output(['git','-c',f'safe.directory={ROOT.as_posix()}',
            '-C',str(ROOT),'show',f'{commit}:configs/spec_v1.yaml'])
        spec_source_matches[commit]=hashlib.sha256(original).hexdigest()==sha(spec_path)
    assert all(spec_source_matches.values())
    constraints=specification['constraints']
    def numeric_pass(matrix):
        accepted=np.ones(len(matrix),dtype=bool)
        for name,bounds in constraints.items():
            values=matrix[:,TARGETS.index(name)]
            accepted &= np.isfinite(values)&(values>=bounds.get('min',-np.inf))&(values<=bounds.get('max',np.inf))
        return accepted
    def accepted(record):
        return record['status']=='ok' and record['unity_crossing_count']==1 and all(math.isfinite(record['metrics'][k]) for k in TARGETS)
    def true_feasible(record):
        return accepted(record) and bool(numeric_pass(np.array([[record['metrics'][k] for k in TARGETS]]))[0])

    records_by_role={}
    role_summaries={}
    raw_checks=[]
    executable_hashes={}
    for role,expected in [('calibration',{'ok':28,'ambiguous':4}),('blind',{'ok':23,'ambiguous':9})]:
        folder=OUT/role
        records=rows(folder/'records.jsonl')
        summary=load(folder/'summary.json')
        assert len(records)==32 and len({r['run_id'] for r in records})==32
        assert dict(Counter(r['status'] for r in records))==expected==summary['status_counts']
        assert summary['records_sha256']==sha(folder/'records.jsonl')
        assert summary['selection_sha256']==sha(OUT/'selection.json')
        expected_candidates=[r for r in candidate_rows if r['role']==role]
        assert len(expected_candidates)==32
        for index,(record,candidate) in enumerate(zip(records,expected_candidates)):
            assert record['params']==candidate['params'] and record['candidate_index']==index
            assert record['study_role']==role and record['seed']==candidate['seed']
            assert record['cache_hit'] is False and record['returncode']==0
            assert record['conditions']==cfg['conditions']
            assert record['adapter']==cfg['protocol'] and record['ac_points_per_decade']==400
            assert record['adapter_source_sha256']==protocol['input_sha256']['src/analogpilot/simulator/ngspice.py']
            assert record['pdk_hash']==domain.spec.pdk_hash and record['circuit_hash']==domain.spec.circuit_hash
            assert record['upstream_sha']==domain.spec.upstream_sha and record['circuit']=='amp_smc'
            assert record['sampler']=='iid_uniform_quantized_5D'
            design_payload=json.dumps({'circuit':record['circuit'],'params':record['params']},sort_keys=True).encode()
            assert record['design_id']==hashlib.sha256(design_payload).hexdigest()
            run=Path(record['run_dir'])
            assert run.is_relative_to(folder/'runs')
            raw=load(run/'result.json')
            assert all(record[k]==v for k,v in raw.items())
            param_text=(run/'design.spice').read_text(encoding='utf-8')
            declared={key:float(value) for key,value in re.findall(r'^\.param\s+(\w+)\s*=\s*(\S+)',param_text,re.M|re.I)}
            assert declared==record['params'] and len(declared)==23
            netlist=(run/'testbench.cir').read_text(encoding='utf-8')
            assert hashlib.sha256(netlist.encode()).hexdigest()==record['netlist_sha256']
            assert re.search(r'^\.PARAM supply_voltage\s*=\s*1\.8\s*$',netlist,re.M|re.I)
            assert re.search(r'^\.temp\s+27(?:\.0)?\s*$',netlist,re.M|re.I)
            assert '/corners/tt.spice' in netlist and '/corners/tt/specialized_cells.spice' in netlist
            assert 'ac dec 400 0.1 1G' in netlist
            assert 'let power_mw = -i(VVDDdc) * 1.8 * 1000' in netlist
            log=(run/'ngspice.log').read_text(encoding='utf-8')
            measured={key:float(re.search(r'^\s*'+key+r'\s*=\s*([-+\deE.]+)',log,re.M).group(1))
                      for key in ('gain_db','ugbw_hz','phase_margin_deg')}
            dc=np.loadtxt(run/'metrics_dc.dat',skiprows=1)
            measured.update(power_mw=float(dc[1]),offset_v=float(dc[2]))
            close([measured[k] for k in TARGETS],[record['metrics'][k] for k in TARGETS])
            curve=np.loadtxt(run/'ac_curve.dat',skiprows=1)
            assert np.isfinite(curve).all()
            crossings=int(np.sum((curve[:-1,1]>=0)!=(curve[1:,1]>=0)))
            assert crossings==record['unity_crossing_count']
            assert record['status']==('ok' if crossings==1 else 'ambiguous')
            if record['status']!='ok': assert record.get('error')
            binary=Path(record['command'][0])
            executable_hashes.setdefault(str(binary),sha(binary))
            assert executable_hashes[str(binary)]==record['executable_hash']
            required=['design.spice','testbench.cir','metrics_dc.dat','ac_curve.dat','operating_point.raw',
                      'ngspice.log','stdout.txt','stderr.txt','result.json']
            assert all((run/name).exists() for name in required)
            raw_checks.append({'role':role,'candidate_index':index,'run_id':record['run_id'],
                'design_id':record['design_id'],'status':record['status'],'unity_crossings':crossings,
                'file_sha256':{name:sha(run/name) for name in required}})
        assert sum(accepted(r) for r in records)==summary['ok']
        records_by_role[role]=records
        role_summaries[role]=summary
    all_records=records_by_role['calibration']+records_by_role['blind']
    assert len({r['run_id'] for r in all_records})==len({r['design_id'] for r in all_records})==64
    assert len({signature(r['params']) for r in all_records})==64
    assert sha(OUT/'selection.json')==calibration['selection_sha256']
    assert sha(OUT/'calibration/records.jsonl')==calibration['calibration_records_sha256']
    assert sha(OUT/'calibration.json')==role_summaries['blind']['calibration_freeze_sha256']
    assert sha(OUT/'blind/records.jsonl')==evaluation['blind_records_sha256']
    expected_keys={(name,seed) for name in cfg['candidate_models'] for seed in cfg['seeds']}
    assert len(expected_keys)==15 and selection['fit_count']==15
    assert {(r['candidate'],r['seed']) for r in calibration['results']}==expected_keys
    assert {(r['candidate'],r['seed']) for r in evaluation['results']}==expected_keys
    assert len(calibration['results'])==len(evaluation['results'])==15

    base=rows(ROOT/cfg['base_dataset']/'records.jsonl')
    splits=load(ROOT/cfg['base_dataset']/'splits.json')
    train=[r for r in base if accepted(r) and r['design_id'] in splits['train']]
    validation=[r for r in base if accepted(r) and r['design_id'] in splits['validation']]
    ty=np.array([[r['metrics'][k] for k in TARGETS] for r in train])
    validation_true=np.array([[r['metrics'][k] for k in TARGETS] for r in validation])
    scale=np.maximum(ty.std(axis=0),1e-8)
    reports=[]
    model_hashes={}
    for name,seed in sorted(expected_keys):
        folder=OUT/f'{name}_seed{seed}'
        assert sha(folder/'model.pkl')==selection['artifact_sha256'][(folder/'model.pkl').relative_to(OUT).as_posix()]
        report=load(folder/'report.json')
        assert (report['candidate'],report['seed'])==(name,seed)
        assert report['validation_ids']==[r['design_id'] for r in validation]
        close(report['validation_true'],validation_true)
        vpred=np.asarray(report['validation_predicted'])
        vrmse=np.sqrt(np.mean((vpred-validation_true)**2,axis=0))
        close([report['validation_rmse'][k] for k in TARGETS],vrmse)
        close(report['validation_mean_nrmse'],np.mean(vrmse/scale))
        reports.append(report)
        model_hashes[(name,seed)]={'base_model_sha256':sha(folder/'model.pkl')}
    aggregate={name:{'mean_nrmse':float(np.mean([r['validation_mean_nrmse'] for r in reports if r['candidate']==name])),
                    'rmse':{k:float(np.mean([r['validation_rmse'][k] for r in reports if r['candidate']==name])) for k in TARGETS}}
               for name in cfg['candidate_models']}
    for name,value in aggregate.items():
        close(value['mean_nrmse'],selection['aggregate_validation'][name]['mean_nrmse'])
        close(list(value['rmse'].values()),[selection['aggregate_validation'][name]['rmse'][k] for k in TARGETS])
    baseline=aggregate['baseline_gp']
    eligible=[name for name in cfg['candidate_models'][1:]
              if aggregate[name]['mean_nrmse']<=baseline['mean_nrmse']*(1-cfg['selection']['minimum_relative_improvement'])
              and all(aggregate[name]['rmse'][k]<=cfg['selection']['max_constraint_rmse_ratio']*baseline['rmse'][k]
                      for k in cfg['selection']['constraint_targets'])]
    preselected=min(eligible,key=lambda name:aggregate[name]['mean_nrmse']) if eligible else 'baseline_gp'
    assert preselected==selection['selected_before_new_labels']==evaluation['selected_before_new_labels']=='baseline_gp'

    blind=records_by_role['blind']
    good=[r for r in blind if accepted(r)]
    good_mask=np.array([accepted(r) for r in blind])
    all_x=np.array([domain.encode(r['params']) for r in blind])
    truth=np.array([true_feasible(r) for r in good])
    all_truth=np.array([true_feasible(r) for r in blind])
    y=np.array([[r['metrics'][k] for k in TARGETS] for r in good])
    result_map={(r['candidate'],r['seed']):r for r in evaluation['results']}
    inference_reports=[]
    with threadpool_limits(limits=1):
        for record in calibration['results']:
            key=(record['candidate'],record['seed'])
            folder=OUT/f'{key[0]}_seed{key[1]}'
            assert sha(folder/'calibrated.pkl')==record['artifact_sha256']
            with (folder/'calibrated.pkl').open('rb') as stream: calibrated=pickle.load(stream)['model']
            assert calibrated.n_calibration_==record['calibration_n']==28
            rank=math.ceil((28+1)*(1-cfg['calibration']['alpha']))
            assert rank==calibrated.rank_==record['rank']==28
            scores=np.array(record['scores'])
            close(scores,calibrated.calibration_scores_)
            q=float(np.sort(scores)[rank-1])
            close(q,record['q']);close(q,calibrated.q_)
            model_hashes[key]['calibrated_model_sha256']=sha(folder/'calibrated.pkl')
            # One batch of32 per fixed artifact, each GP posterior once; no
            # wrapper fit/calibrate calls or new selection on audit outcomes.
            posterior=[gp.predict(all_x,return_std=True) for gp in calibrated.base.models]
            z=np.column_stack([p[0] for p in posterior])
            std=np.column_stack([p[1] for p in posterior])
            assert np.isfinite(z).all() and np.isfinite(std).all()
            def inverse(matrix):
                physical=np.asarray(matrix)*calibrated.base.y_std+calibrated.base.y_mean
                physical[:,[1,3]]=10**physical[:,[1,3]]
                return physical
            predicted=inverse(z)
            mean=predicted[good_mask]
            saved=result_map[key]
            assert saved['blind_ids']==[r['design_id'] for r in good] and saved['blind_ok_n']==23
            close(saved['true'],y);close(saved['predicted'],mean)
            rmse=np.sqrt(np.mean((mean-y)**2,axis=0))
            mae=np.mean(np.abs(mean-y),axis=0)
            close([saved['scores'][k]['rmse'] for k in TARGETS],rmse)
            close([saved['scores'][k]['mae'] for k in TARGETS],mae)
            close(saved['mean_nrmse'],np.mean(rmse/scale))
            passes=numeric_pass(mean)
            all_passes=numeric_pass(predicted)
            point_counts={'point_predicted_pass_n':int(passes.sum()),'point_false_pass_n':int((passes&~truth).sum()),
                          'true_feasible_n':int(truth.sum()),'numeric_predicted_pass_n_all_attempts':int(all_passes.sum()),
                          'non_ok_predicted_numeric_pass_n':int((all_passes&~good_mask).sum()),
                          'full_population_numeric_false_pass_n':int((all_passes&~all_truth).sum())}
            assert all(saved[k]==value for k,value in point_counts.items())
            intervals={}
            for label,radius in [('raw',1.96*std),('joint_conformal',q*np.maximum(std,cfg['calibration']['std_floor']))]:
                left=inverse(z-radius)[good_mask];right=inverse(z+radius)[good_mask]
                covered=(y>=left)&(y<=right)
                width=right-left
                score=width+2/cfg['calibration']['alpha']*(np.maximum(left-y,0)+np.maximum(y-right,0))
                conservative=np.ones(len(good),dtype=bool)
                for k,bounds in constraints.items():
                    j=TARGETS.index(k)
                    conservative &= (left[:,j]>=bounds.get('min',-np.inf))&(right[:,j]<=bounds.get('max',np.inf))
                measured={'marginal_covered_n':dict(zip(TARGETS,covered.sum(axis=0).tolist())),
                          'joint_covered_n':int(covered.all(axis=1).sum()),'denominator':len(good),
                          'mean_width':dict(zip(TARGETS,width.mean(axis=0).tolist())),
                          'mean_normalized_width':float(np.mean(width/scale)),
                          'mean_normalized_interval_score':float(np.mean(score/scale)),
                          'conservative_numeric_pass_n':int(conservative.sum()),
                          'conservative_false_pass_n':int((conservative&~truth).sum())}
                expected=saved['intervals'][label]
                for k in ('marginal_covered_n','joint_covered_n','denominator','conservative_numeric_pass_n','conservative_false_pass_n'):
                    assert measured[k]==expected[k]
                close(list(measured['mean_width'].values()),[expected['mean_width'][k] for k in TARGETS])
                for k in ('mean_normalized_width','mean_normalized_interval_score'): close(measured[k],expected[k])
                intervals[label]=measured
            inference_reports.append({'candidate':key[0],'seed':key[1],**model_hashes[key],
                'mae':dict(zip(TARGETS,mae.tolist())),'rmse':dict(zip(TARGETS,rmse.tolist())),
                'mean_nrmse':float(np.mean(rmse/scale)),**point_counts,'intervals':intervals,
                'all32_blind_ids':[r['design_id'] for r in blind],'audit_predictions_all32':predicted.tolist()})
    primary={r['candidate']:r for r in inference_reports if r['seed']==cfg['primary_seed']}
    b,p=primary['baseline_gp'],primary[preselected]
    interval=p['intervals']['joint_conformal']
    checks={'new_candidate_selected':preselected!='baseline_gp',
            'enough_calibration':role_summaries['calibration']['ok']>=cfg['new_data']['minimum_calibration_ok'],
            'enough_blind':len(good)>=cfg['new_data']['minimum_blind_ok'],
            'blind_point_error_improves':p['mean_nrmse']<=cfg['promotion']['max_blind_mean_nrmse_ratio']*b['mean_nrmse'],
            'constraints_not_degraded':all(p['rmse'][k]<=cfg['promotion']['max_blind_constraint_rmse_ratio']*b['rmse'][k]
                                          for k in cfg['selection']['constraint_targets']),
            'joint_coverage_at_least_90pct':interval['joint_covered_n']/len(good)>=cfg['promotion']['min_blind_joint_coverage'],
            'width_not_vacuous':interval['mean_normalized_width']<=cfg['promotion']['max_mean_normalized_interval_width'],
            'point_false_pass_guard_ok_subgroup':p['point_false_pass_n']<=cfg['promotion']['max_point_false_passes']
                                                and p['point_false_pass_n']<=b['point_false_pass_n'],
            'full_population_false_pass_not_worse':p['full_population_numeric_false_pass_n']<=b['full_population_numeric_false_pass_n']}
    assert checks==evaluation['promotion_checks']
    assert evaluation['passes_research_promotion_gate']==all(checks.values())==False
    assert evaluation['promote_default'] is False
    assert evaluation['production_policy']==cfg['promotion']['production_policy']=='opt_in_only_this_round_existing_default_unchanged'
    hashes={'auditor_source_sha256':sha(Path(__file__)),'protocol_sha256':sha(OUT/'protocol.json'),
            'selection_sha256':sha(OUT/'selection.json'),'calibration_sha256':sha(OUT/'calibration.json'),
            'evaluation_sha256':sha(OUT/'evaluation.json'),'specification_sha256':sha(spec_path),
            'candidates_sha256':sha(OUT/'candidates.json'),
            'calibration_records_sha256':sha(OUT/'calibration/records.jsonl'),
            'blind_records_sha256':sha(OUT/'blind/records.jsonl'),
            'frozen_source_and_data_sha256':sources,'executable_sha256':executable_hashes}
    report={'status':'passed','created_utc':datetime.now(timezone.utc).isoformat(),
            'audit_type':'Independent raw-evidence and arithmetic audit with fixed-artifact inference; no refitting or selection',
            'fit_calls':0,'calibration_fit_calls':0,'spice_calls':0,
            'audit_inference_batches_32rows':15,'audit_gp_posterior_batches':75,
            'inference_scope':'Each frozen calibrated artifact inferred on all32 blind inputs once; not a new test-selection opportunity',
            'real_records_audited':64,'cache_hits':0,'unique_run_ids':64,'unique_design_ids':64,
            'calibration_status_counts':dict(Counter(r['status'] for r in records_by_role['calibration'])),
            'blind_status_counts':dict(Counter(r['status'] for r in blind)),
            'raw_parameters_match_candidates_and_netlists':True,'raw_metrics_match_logs_and_dc':True,
            'crossing_counts_independently_recounted':True,'all_required_raw_logs_retained':True,
            'selection_calibration_blind_hash_chain_valid':True,'spec_matches_recorded_git_source_bytes':spec_source_matches,
            'validation_selection_independently_recomputed':preselected,
            'selection_consistent_with_preblind_freeze':True,'all15_blind_id_truth_prediction_pairings_valid':True,
            'point_metrics_and_subgroup_false_passes_recomputed':True,
            'all32_population_counts_recomputed_by_audit_inference':True,
            'interval_coverage_width_score_and_conservative_counts_recomputed':True,
            'calibration_rank_and_quantile_recomputed_from_saved_scores':True,
            'promotion_checks_recomputed':checks,'research_promotion_passed':False,'default_promoted':False,
            'numeric_tolerance':{'rtol':1e-8,'atol':1e-10},'hashes':hashes,
            'raw_run_checks':raw_checks,'inference_and_metric_checks':inference_reports,
            'wall_s':time.perf_counter()-started,
            'limitations':['Audit inference does not provide independent new labels or permit choosing a different candidate',
                           'Hash chains establish consistency of saved freeze artifacts, not external tamper-proof timestamp attestation',
                           'Calibration residual scores were matched to artifacts and ranked, not regenerated by another calibration forward pass',
                           'Conservative interval false-pass counts here are conditional on23 real-ok designs; all32 point false-pass counts include9 ambiguous designs',
                           'Empirical23/23 coverage does not prove population coverage or transfer to adaptive optimizer selections',
                           'The study-wide numerical spec lacked a repeated SHA in protocol.json; this audit separately confirms exact recorded Git-source bytes']}
    # Final immutability check before the only permitted evidence write.
    assert sha(OUT/'evaluation.json')==hashes['evaluation_sha256']
    assert sha(OUT/'selection.json')==hashes['selection_sha256']
    assert sha(OUT/'calibration.json')==hashes['calibration_sha256']
    if target is not None: target.write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf-8')
    print(json.dumps({k:report[k] for k in ('status','real_records_audited','calibration_status_counts',
        'blind_status_counts','fit_calls','spice_calls','audit_inference_batches_32rows',
        'validation_selection_independently_recomputed','promotion_checks_recomputed','default_promoted','wall_s')},indent=2))


if __name__=='__main__': main()
