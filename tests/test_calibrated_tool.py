"""Prediction API boundary tests; no SPICE and no model refitting."""
import json
from pathlib import Path
import pytest
from analogpilot.agent.schemas import DesignIntent,PredictionArguments
from analogpilot.agent.tools import ToolExecutor
from analogpilot.circuits.registry import PROJECT_ROOT


def test_prediction_interval_mode_is_explicit_and_rejects_unknown():
    assert PredictionArguments().interval_mode=='raw'
    with pytest.raises(ValueError): PredictionArguments(interval_mode='guaranteed_safe')


@pytest.mark.skipif(not (PROJECT_ROOT/'experiments/model_refinement_v1/evaluation.json').exists(),reason='Frozen independent audit not present')
def test_calibrated_prediction_stays_unverified_and_cannot_generate_report(tmp_path):
    executor=ToolExecutor(DesignIntent(),tmp_path/'calibrated')
    # Current verified design lies in the nominal surrogate domain; no new simulator call.
    params=json.loads((PROJECT_ROOT/'evidence/bo_status_best_400ppd/result.json').read_text(encoding='utf-8'))['params']
    result=executor.execute('predict_performance',{'params':params,'interval_mode':'joint_conformal'})
    assert result['status']=='predicted' and result['verified_by_spice'] is False
    assert result['calibration']['calibration_n']>=19
    assert not result.get('verification_id') and executor.real_calls==0
    assert all(result['interval95_low'][k]<=v<=result['interval95_high'][k] for k,v in result['metrics'].items())
    report=executor.execute('generate_report',{'verification_id':'invented_from_prediction'})
    assert report['status']=='error'


def test_calibration_rejects_unsupported_pvt_before_loading(tmp_path):
    executor=ToolExecutor(DesignIntent(voltage=1.62),tmp_path/'voltage')
    result=executor.execute('predict_performance',{'interval_mode':'joint_conformal'})
    assert result['status']=='error' and executor.real_calls==0
