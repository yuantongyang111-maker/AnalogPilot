import json
import numpy as np
import pytest
import os
from analogpilot.agent.schemas import DesignIntent
from analogpilot.agent.workflow import run_design
from analogpilot.agent.tools import ToolExecutor
from analogpilot.active_learning.risk_acquisition import risk_adjusted_scores


def test_power_cap_is_explicit_and_total_budget_is_distinct():
    intent=DesignIntent(power_mw_max=.2,max_real_calls=10)
    assert intent.specification()['constraints']['power_mw']=={'max':.2}
    assert intent.budget==16 and intent.max_real_calls==10
    for args in ({'power_mw_max':-1},{'objective':'maximize_magic'},{'max_real_calls':0}):
        with pytest.raises(ValueError): DesignIntent(**args)


def test_insufficient_budget_never_silently_simulates(tmp_path):
    result=run_design(DesignIntent(max_real_calls=1),output=tmp_path/'tiny',reuse_history=False)
    assert result['result_state']=='BUDGET_EXHAUSTED' and result['real_calls']==0


def test_risk_score_soft_weight_and_exploration_floor():
    adjusted=risk_adjusted_scores([0.,0.],[0.,1.],1)
    assert adjusted[0]>adjusted[1] and np.isfinite(adjusted).all()
    assert np.array_equal(risk_adjusted_scores([1.,2.],[1.,0.],5),[1.,2.])
    assert np.array_equal(risk_adjusted_scores([1.,2.],[0.,0.],1),[1.,2.])


def test_required_pvt_cannot_be_skipped_and_handle_cannot_be_invented(tmp_path):
    executor=ToolExecutor(DesignIntent(pvt_conditions=[{'process':'ss'}]),tmp_path/'pvt')
    # Inject only a server-side protocol fixture; no fake SPICE metric is generated.
    executor.verifications['fixture']={'params':{},'conditions':{'process':'tt','voltage':1.8,'temperature_c':27}}
    report=executor.execute('generate_report',{'verification_id':'fixture'})
    assert report['status']=='error' and 'Incomplete' in report['error']
    assert executor.real_calls==0


def test_new_tools_are_typed_and_prediction_failure_has_safe_fallback(tmp_path):
    executor=ToolExecutor(DesignIntent(voltage=1.62),tmp_path/'tools')
    assert {'assess_simulation_risk','retrieve_historical_designs'}<={t['function']['name'] for t in executor.schemas()}
    result=executor.execute('predict_performance',{})
    assert result['status']=='error' and result['prediction_state']=='OUT_OF_MODEL_SCOPE'
    assert executor.real_calls==0


@pytest.mark.integration
@pytest.mark.skipif(os.getenv('ANALOGPILOT_REAL_TEST')!='1',reason='Set ANALOGPILOT_REAL_TEST=1')
def test_real_checkpoint_resume_does_not_repeat_completed_calls(tmp_path):
    from analogpilot.optimization import OptimizationRunner
    out=tmp_path/'resume'
    def stop(event,trace):
        if event['evaluation']==2: raise InterruptedError('Controlled interruption at persisted checkpoint')
    with pytest.raises(InterruptedError):
        OptimizationRunner('bo',seed=860,budget=4,initial_points=4,output=out,progress_callback=stop).run()
    before=[json.loads(line)['run_id'] for line in (out/'records.jsonl').read_text().splitlines()]
    summary=OptimizationRunner('bo',seed=860,budget=4,initial_points=4,output=out,resume=True).run()
    after=[json.loads(line)['run_id'] for line in (out/'records.jsonl').read_text().splitlines()]
    assert before==after[:2] and len(after)==len(set(after))==4
    assert summary['resumed'] and summary['real_simulation_calls']<=5


def test_intent_is_frozen_before_tools_and_duplicate_corners_are_not_overclaimed(tmp_path):
    intent=DesignIntent(pvt_conditions=[{'process':'ss'},{'process':'ss'}])
    executor=ToolExecutor(intent,tmp_path/'intent')
    intent.pvt_conditions.clear()
    assert len(executor.required_conditions())==2
    assert json.loads((executor.out/'intent.json').read_text())['pvt_conditions']


def test_corrupted_default_model_is_rejected_before_unpickling(tmp_path,monkeypatch):
    from analogpilot.circuits.registry import PROJECT_ROOT
    from analogpilot.agent import tools
    (tmp_path/'configs').mkdir()
    (tmp_path/'configs/model_manifest_v1.json').write_bytes((PROJECT_ROOT/'configs/model_manifest_v1.json').read_bytes())
    model_path=tmp_path/'experiments/surrogate_v3/gp_seed0/model.pkl'
    model_path.parent.mkdir(parents=True)
    model_path.write_bytes(b'not a pickle; integrity must fail before deserialization')
    executor=ToolExecutor(DesignIntent(),tmp_path/'request')
    monkeypatch.setattr(tools,'PROJECT_ROOT',tmp_path)
    result=executor.execute('predict_performance',{})
    assert result['status']=='error' and result['prediction_state']=='MODEL_UNAVAILABLE'
    assert 'integrity' in result['error'] and executor.real_calls==0


def test_missing_simulator_is_not_mislabelled_as_budget_exhaustion(tmp_path,monkeypatch):
    def unavailable(self,name,arguments):
        if name=='optimize_design': return {'status':'error','error_type':'FileNotFoundError','error':'ngspice executable missing'}
        return {'status':'ok','verified_history':[]}
    monkeypatch.setattr(ToolExecutor,'execute',unavailable)
    result=run_design(DesignIntent(),tmp_path/'missing',reuse_history=False)
    assert result['result_state']=='SIMULATION_FAILED' and result['real_calls']==0


def test_pvt_aggregate_cannot_show_pass_when_one_corner_is_ambiguous(tmp_path):
    # Protocol fixture reconstructed from an actual shipped six-corner report;
    # no SPICE call or invented circuit performance in this unit test.
    from analogpilot.circuits.registry import PROJECT_ROOT
    fixture=json.loads((PROJECT_ROOT/'experiments/final_product_v1/system_validation/pvt_all_required/design_report.json').read_text(encoding='utf-8'))
    corners=fixture['pvt_verifications']
    intent=DesignIntent(pvt_conditions=[r['conditions'] for r in corners[1:]])
    executor=ToolExecutor(intent,tmp_path/'aggregate')
    for row in corners:
        executor.verifications[row['verification_id']]={
            'run_id':row['verification_id'],'params':fixture['params'],'conditions':row['conditions'],
            'metrics':row['metrics'],'circuit':fixture['circuit'],
            'status':'ambiguous' if row['result_state']=='INVALID_OR_AMBIGUOUS' else 'ok',
            'reliability':{'measurement_valid':row['result_state']!='INVALID_OR_AMBIGUOUS'},
            'adapter':fixture['measurement_protocol'],'ac_points_per_decade':fixture['ac_points_per_decade'],
            'created_utc':fixture['verified_utc'],'upstream_sha':fixture['upstream_sha'],'pdk_hash':fixture['pdk_hash']}
    report=executor.execute('generate_report',{'verification_id':corners[0]['verification_id'],
                     'verification_ids':[r['verification_id'] for r in corners[1:]]})
    assert report['result_state']=='INVALID_OR_AMBIGUOUS'
    body=json.loads((executor.out/'design_report.json').read_text(encoding='utf-8'))
    assert all(body['nominal_constraint_checks'].values())
    assert not any(body['constraint_checks'].values())
    assert set(body['constraint_status'].values())=={'UNVERIFIABLE'}
