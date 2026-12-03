"""Split-conformal joint intervals for a *fixed* five-output GP surrogate.

Calibration and future audit designs must be exchangeable for the usual marginal
coverage interpretation. Reusing model-selection data or applying the guarantee
to adaptively optimized designs is not justified. This wrapper changes interval
widths only; it does not refit the base GP or alter its point predictions.
"""
from __future__ import annotations

import math
import numpy as np

from .models import TARGETS


def _features(x):
    values = np.asarray(x, dtype=float)
    if values.ndim == 1:
        values = values.reshape(1, -1)
    if values.ndim != 2 or not all(values.shape) or not np.isfinite(values).all():
        raise ValueError('Features must be a nonempty finite matrix or one feature vector')
    return values


def _metadata(base):
    models = getattr(base, 'models', None)
    if models is None or len(models) != len(TARGETS):
        raise ValueError('A fitted five-output GP base is required')
    center = np.asarray(getattr(base, 'y_mean', []), dtype=float)
    scale = np.asarray(getattr(base, 'y_std', []), dtype=float)
    if (center.shape != (len(TARGETS),) or scale.shape != center.shape
            or not np.isfinite(center).all() or not np.isfinite(scale).all()
            or (scale <= 0).any()):
        raise ValueError('Base target normalization is missing or invalid')
    return models


def posterior_z(base, x):
    """Return GP mean/std in the base's standardized, transformed target space."""
    values = _features(x)
    models = _metadata(base)
    means, deviations = [], []
    for model in models:
        mean, std = model.predict(values, return_std=True)
        mean, std = np.asarray(mean, dtype=float), np.asarray(std, dtype=float)
        if (mean.shape != (len(values),) or std.shape != mean.shape
                or not np.isfinite(mean).all() or not np.isfinite(std).all()
                or (std < 0).any()):
            raise ValueError('Base posterior must contain finite means and nonnegative standard deviations')
        means.append(mean)
        deviations.append(std)
    return np.column_stack(means), np.column_stack(deviations)


class JointConformalGP:
    """One max-residual score calibrates simultaneous intervals for all outputs.

The corrected rank is ceil((m + 1) * (1 - alpha)). If it exceeds m, q_ is
infinite: replacing this case with the largest finite score would overstate the
available coverage level. Positive log-transformed outputs then have intervals
[0, infinity], while the other outputs have [-infinity, infinity].
"""

    def __init__(self, base, alpha=.05, std_floor=1e-6):
        if isinstance(alpha, (bool, np.bool_)) or not np.isfinite(alpha) or not 0 < alpha < 1:
            raise ValueError('alpha must be finite and strictly between zero and one')
        if (isinstance(std_floor, (bool, np.bool_)) or not np.isfinite(std_floor)
                or std_floor <= 0):
            raise ValueError('std_floor must be finite and positive')
        self.base = base
        self.alpha = float(alpha)
        self.std_floor = float(std_floor)

    def calibrate(self, x, y):
        values = _features(x)
        observations = np.asarray(y, dtype=float)
        if observations.shape != (len(values), len(TARGETS)) or not np.isfinite(observations).all():
            raise ValueError('Calibration observations must be finite and match rows and all five targets')
        if (observations[:, [1, 3]] <= 0).any():
            raise ValueError('Bandwidth and power observations must be strictly positive')
        mean, std = posterior_z(self.base, values)
        z = (self.base._transform(observations) - self.base.y_mean) / self.base.y_std
        with np.errstate(over='ignore', invalid='ignore', divide='ignore'):
            scores = np.max(np.abs(z - mean) / np.maximum(std, self.std_floor), axis=1)
        if not np.isfinite(scores).all():
            raise ValueError('Calibration scores must be finite')
        n = len(values)
        rank = math.ceil((n + 1) * (1 - self.alpha))
        q = float(np.partition(scores, rank - 1)[rank - 1]) if rank <= n else float('inf')
        self.n_calibration_ = n
        self.rank_ = rank
        self.q_ = q
        self.calibration_scores_ = scores.copy()
        return self

    def predict(self, x, return_interval=False):
        values = _features(x)
        _metadata(self.base)
        point = self.base.predict(values)
        if not return_interval:
            return point
        if not hasattr(self, 'q_'):
            raise ValueError('Calibrate the fixed base model before requesting intervals')
        mean, std = posterior_z(self.base, values)
        radius = self.q_ * np.maximum(std, self.std_floor)
        with np.errstate(over='ignore', under='ignore'):
            lower = self.base._inverse(mean - radius)
            upper = self.base._inverse(mean + radius)
        return point, lower, upper
