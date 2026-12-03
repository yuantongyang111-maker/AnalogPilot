"""Mathematical fixtures; no fitted ML model or SPICE is used in these checks."""
import numpy as np
import pytest

from analogpilot.surrogate.calibration import JointConformalGP, posterior_z
from analogpilot.surrogate.models import PerformanceSurrogate


class ConstantPosterior:
    def __init__(self, mean=0., std=1.):
        self.mean, self.std = mean, std

    def predict(self, x, return_std=False):
        mean = np.full(len(x), self.mean)
        return (mean, np.full(len(x), self.std)) if return_std else mean


@pytest.fixture
def base():
    model = PerformanceSurrogate('gp')
    model.y_mean = np.zeros(5)
    model.y_std = np.ones(5)
    model.models = [ConstantPosterior() for _ in range(5)]
    return model


def calibration_data(base, n):
    z = np.zeros((n, 5))
    # Each row has a distinct largest score, located in the final output.
    z[:, 4] = np.arange(1, n + 1)
    return np.zeros((n, 2)), base._inverse(z)


def test_eight_points_cannot_give_finite_95_percent_interval(base):
    wrapper = JointConformalGP(base).calibrate(*calibration_data(base, 8))
    assert wrapper.n_calibration_ == 8 and wrapper.rank_ == 9
    assert np.isinf(wrapper.q_)
    point, lo, hi = wrapper.predict([0., 0.], return_interval=True)
    assert point.shape == lo.shape == hi.shape == (1, 5)
    assert np.isneginf(lo[0, [0, 2, 4]]).all()
    assert (lo[0, [1, 3]] == 0.).all()
    assert np.isposinf(hi).all()


def test_nineteen_points_use_largest_joint_score(base):
    x, y = calibration_data(base, 19)
    wrapper = JointConformalGP(base).calibrate(x, y)
    assert wrapper.rank_ == 19 and wrapper.q_ == 19.
    assert np.array_equal(wrapper.calibration_scores_, np.arange(1, 20))
    _, lo, hi = wrapper.predict(x, return_interval=True)
    assert ((lo <= y) & (y <= hi)).all()
    assert np.allclose(lo[:, [1, 3]], 10.**-19)
    assert np.allclose(hi[:, [1, 3]], 10.**19)


def test_calibration_preserves_point_predictions_and_base(base):
    x, y = calibration_data(base, 19)
    before = base.predict(x)
    ids = [id(m) for m in base.models]
    wrapper = JointConformalGP(base).calibrate(x, y)
    assert np.array_equal(wrapper.predict(x), before)
    assert np.array_equal(wrapper.predict(x, return_interval=True)[0], before)
    assert [id(m) for m in base.models] == ids


def test_max_score_uses_every_output_and_respects_standardization(base):
    base.y_mean = np.array([3., 6., 4., -1., .01])
    base.y_std = np.array([2., .2, 4., .1, .001])
    x = np.zeros((19, 2))
    z = np.zeros((19, 5))
    for j in range(5):
        z[j, j] = j + 1
    y = base._inverse(z)
    wrapper = JointConformalGP(base).calibrate(x, y)
    assert np.allclose(wrapper.calibration_scores_[:5], np.arange(1, 6))
    assert wrapper.q_ == pytest.approx(5.)
    _, lo, hi = wrapper.predict(x, return_interval=True)
    assert np.all(lo <= y + 1e-12) and np.all(y <= hi + 1e-12)


def test_zero_std_uses_fixed_floor_without_dividing_by_zero(base):
    base.models = [ConstantPosterior(std=0.) for _ in range(5)]
    x, y = calibration_data(base, 19)
    wrapper = JointConformalGP(base, std_floor=.5).calibrate(x, y)
    assert wrapper.q_ == 38.
    _, lo, hi = wrapper.predict(x, return_interval=True)
    assert np.isfinite(lo).all() and np.isfinite(hi).all()


@pytest.mark.parametrize('alpha', [0., 1., -.1, np.nan, np.inf, True])
def test_reject_invalid_alpha(base, alpha):
    with pytest.raises(ValueError): JointConformalGP(base, alpha=alpha)


@pytest.mark.parametrize('floor', [0., -1., np.nan, np.inf, True])
def test_reject_invalid_std_floor(base, floor):
    with pytest.raises(ValueError): JointConformalGP(base, std_floor=floor)


@pytest.mark.parametrize('x', [[], np.empty((0, 2)), [[np.nan, 0.]], np.zeros((1, 1, 2))])
def test_reject_invalid_features(base, x):
    with pytest.raises(ValueError): posterior_z(base, x)


@pytest.mark.parametrize('change', ['rows', 'columns', 'nan', 'zero_bandwidth', 'negative_power'])
def test_reject_invalid_observations(base, change):
    x, y = calibration_data(base, 19)
    if change == 'rows': y = y[:-1]
    elif change == 'columns': y = y[:, :-1]
    elif change == 'nan': y[0, 0] = np.nan
    elif change == 'zero_bandwidth': y[0, 1] = 0.
    elif change == 'negative_power': y[0, 3] = -1.
    with pytest.raises(ValueError): JointConformalGP(base).calibrate(x, y)


@pytest.mark.parametrize('change', ['missing_models', 'target_scale', 'nan_mean', 'negative_std'])
def test_reject_invalid_base_posterior(base, change):
    if change == 'missing_models': base.models = []
    elif change == 'target_scale': base.y_std[0] = 0.
    elif change == 'nan_mean': base.models[0] = ConstantPosterior(mean=np.nan)
    elif change == 'negative_std': base.models[0] = ConstantPosterior(std=-.1)
    with pytest.raises(ValueError): posterior_z(base, [[0., 0.]])


def test_intervals_require_calibration_but_point_prediction_does_not(base):
    wrapper = JointConformalGP(base)
    assert np.array_equal(wrapper.predict([0., 0.]), base.predict([[0., 0.]]))
    with pytest.raises(ValueError): wrapper.predict([0., 0.], return_interval=True)
