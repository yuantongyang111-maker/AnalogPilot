import json
from pathlib import Path
import shutil
import pytest
from analogpilot.circuits.registry import PROJECT_ROOT
from analogpilot.simulator.reliability import assess_evidence
from analogpilot.verification import DesignSpecification


def evidence(name):
    path=PROJECT_ROOT/'evidence'/name
    r=json.loads((path/'result.json').read_text(encoding='utf-8'))
    r['run_dir']=str(path)
    return r


def test_true_feasible_and_performance_infeasible_are_both_measurement_valid():
    r=evidence('bo_status_best_400ppd')
    assessment=assess_evidence(r,DesignSpecification())
    assert assessment['category']=='A' and assessment['measurement_valid']
    json.dumps(assessment,allow_nan=False)
    class HardSpec:
        def check_metrics(self,metrics): return {'gain':metrics['gain_db']>=199}
    hard=assess_evidence(r,HardSpec())
    assert hard['category']=='B' and hard['measurement_valid']


def test_successful_process_without_unity_crossing_is_not_execution_failure():
    r=evidence('failed_no_unity_crossing')
    assert r['returncode']==0
    a=assess_evidence(r,DesignSpecification())
    assert a['category']=='C' and 'no_unity_gain_crossing_in_swept_range' in a['reasons']


def test_multi_crossing_and_timeout_separate():
    r=evidence('withdrawn_v2_best_200ppd')
    assert assess_evidence(r)['category']=='C'
    r['status']='timeout'
    assert assess_evidence(r)['category']=='D'


def test_wrong_temperature_and_out_of_rail_op_are_not_valid_measurements(monkeypatch):
    r=evidence('bo_status_best_400ppd')
    r['conditions']=dict(r['conditions'],temperature_c=85)
    assert assess_evidence(r)['reasons']==['logged_temperature_differs_from_requested_condition']
    r=evidence('bo_status_best_400ppd')
    from analogpilot.simulator import reliability
    original=reliability.read_operating_point(Path(r['run_dir'])/'operating_point.raw')
    original['v(vout6)']=5.
    monkeypatch.setattr(reliability,'read_operating_point',lambda path:original)
    assert assess_evidence(r)['category']=='E'


def test_corrupt_scalar_cannot_pass_raw_crosscheck():
    r=evidence('bo_status_best_400ppd')
    r['metrics']['power_mw']*=10
    assert assess_evidence(r)['category']=='C'


def test_nonfinite_or_missing_curve_is_rejected(tmp_path):
    r=evidence('bo_status_best_400ppd')
    for name in ('ngspice.log','operating_point.raw'):
        shutil.copy2(Path(r['run_dir'])/name,tmp_path/name)
    r['run_dir']=str(tmp_path)
    assert assess_evidence(r)['category']=='C'
    (tmp_path/'ac_curve.dat').write_text('freq gain phase\n1 nan 90\n2 1 90\n3 -1 90\n')
    assert assess_evidence(r)['category']=='C'


def test_budget_reserves_and_protects_final_allocation(tmp_path,monkeypatch):
    from datetime import datetime,timezone
    from analogpilot.simulator.budget import reserve_attempt,BudgetExhausted
    (tmp_path/'baseline.json').write_text(json.dumps({'started_utc':datetime.now(timezone.utc).isoformat(),
      'max_attempts':3,'reserved_final_attempts':1,'max_wall_seconds':1000}))
    monkeypatch.setenv('ANALOGPILOT_CAMPAIGN_DIR',str(tmp_path))
    monkeypatch.delenv('ANALOGPILOT_FINAL_EVALUATION',raising=False)
    reserve_attempt('one',tmp_path)
    reserve_attempt('two',tmp_path)
    with pytest.raises(BudgetExhausted): reserve_attempt('three',tmp_path)
    monkeypatch.setenv('ANALOGPILOT_FINAL_EVALUATION','1')
    reserve_attempt('three',tmp_path)
    with pytest.raises(BudgetExhausted): reserve_attempt('four',tmp_path)
