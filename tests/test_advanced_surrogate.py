import json
import pickle
import numpy as np
import pytest
from analogpilot.circuits.registry import PROJECT_ROOT
from analogpilot.surrogate.advanced import StructuredSurrogate
from analogpilot.surrogate import TARGETS
from analogpilot.surrogate.targetwise import TargetwiseSurrogate


def test_log_feature_endpoints_and_illegal_inputs():
    model=StructuredSurrogate('log_rbf')
    assert np.allclose(model._features(np.zeros((1,5))),0)
    assert np.allclose(model._features(np.ones((1,5))),1)
    with pytest.raises(ValueError):model._features([[0,0,0,float('nan'),0]])
    with pytest.raises(ValueError):model._features([[0,0,0,1.1,0]])


def test_point_model_calibration_preserves_mean_and_serialization():
    # Real saved rows are fixtures only, never presented as a new SPICE experiment.
    rows=json.loads((PROJECT_ROOT/'datasets/v1_0/base_training.json').read_text(encoding='utf-8'))[:12]
    names=['W_M8','M_M11','M_M23','I_Ib','M_C0'];low=np.array([.5,16,8,5e-6,1]);high=np.array([3,48,24,60e-6,8])
    x=(np.array([[r['params'][t] for t in names] for r in rows])-low)/(high-low)
    y=np.array([[r['metrics'][t] for t in TARGETS] for r in rows])
    model=StructuredSurrogate('svr').fit(x,y);point=model.predict(x)
    with pytest.raises(ValueError):model.predict(x,True)
    model.interval_radius=np.ones(5)*.01
    restored=pickle.loads(pickle.dumps(model));mean,lo,hi=restored.predict(x,True)
    assert np.array_equal(mean,point) and np.allclose(hi-lo,.02)
    assert np.isfinite(point).all() and (point[:,[1,3]]>0).all()


def test_targetwise_composition_uses_frozen_target_columns_and_intervals():
    class UnitOnlyMember:
        def __init__(self,value):self.value=value
        def predict(self,x,return_interval=False,**kwargs):
            mean=np.ones((len(x),5))*self.value
            return (mean,mean-1,mean+1) if return_interval else mean
    model=TargetwiseSurrogate(['matern','rbf','rbf','matern','matern'],members={'matern':UnitOnlyMember(2),'rbf':UnitOnlyMember(7)})
    mean,lo,hi=model.predict([[0]*5],True)
    assert np.array_equal(mean,[[2,7,7,2,2]]) and np.array_equal(hi-lo,np.ones((1,5))*2)
    with pytest.raises(ValueError):TargetwiseSurrogate(['matern'])


def test_evolutionary_constraint_penalty_and_nonfinite_predictions():
    from analogpilot.optimization.evolution import penalized_prediction
    from analogpilot.verification import DesignSpecification
    # Unit-only vectors exercise score guards, never count as circuit evidence.
    y=np.array([[100,2e6,90,.2,0],[10,2e6,90,.1,0],[100,2e6,90,np.nan,0]])
    score=penalized_prediction(y,DesignSpecification(),np.array([10,1e6,10,.1,.01]))
    assert score[0]<score[1] and score[2]==1e12


def test_profile_rejects_unsupported_pvt_before_loading():
    from analogpilot.surrogate.profiles import predict_profile
    with pytest.raises(ValueError,match='limited to TT'):
        predict_profile(conditions={'process':'ss','voltage':1.8,'temperature_c':27})


def test_approved_profile_predicts_without_claiming_real_verification():
    from analogpilot.surrogate.profiles import predict_profile
    result=predict_profile({'I_Ib':3e-5})
    assert result['profile']=='targetwise_v2' and result['requires_spice']
    assert not result['verified_by_spice'] and not result['measurement_validity_known']
    assert len(result['metrics'])==5 and result['metrics']['power_mw']>0
