import numpy as np
from analogpilot.optimization.search import constrained_log_ei
from analogpilot.verification import DesignSpecification
from analogpilot.active_learning import acceptance_probability


def test_prediction_does_not_count_as_verified_feasible():
    spec=DesignSpecification()
    metrics={'gain_db':100,'ugbw_hz':2e6,'phase_margin_deg':85,'offset_v':0,'power_mw':.2}
    assert all(spec.check_metrics(metrics).values())
    assert not spec.is_feasible({'status':'ambiguous','metrics':metrics})
    assert not spec.is_feasible({'status':'predicted','metrics':metrics})
    assert spec.is_feasible({'status':'ok','metrics':metrics})


def test_cei_prefers_feasible_probability_when_no_incumbent():
    class FakeGP:
        def __init__(self,means): self.means=means
        def predict(self,x,return_std=False): return np.array(self.means),np.ones(2)*.01
    class Model:
        y_mean=np.zeros(5)
        y_std=np.ones(5)
        models=[FakeGP([90,70]),FakeGP([7,7]),FakeGP([85,85]),FakeGP([-1,-1]),FakeGP([0,0])]
    scores=constrained_log_ei(Model(),np.zeros((2,5)),DesignSpecification(),None)
    assert np.isfinite(scores).all()
    assert scores[0]>scores[1]


def test_local_status_memory_uses_rejected_points_and_retains_exploration():
    observed=np.array([[0.,0.],[1.,1.]])
    probability=acceptance_probability(observed,observed,[True,False])
    assert 0<probability[1]<probability[0]<1
    assert np.allclose(acceptance_probability(observed,[],[]),.5)
