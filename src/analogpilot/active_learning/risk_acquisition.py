"""Soft measurement-validity weighting with a deterministic exploration floor.

This combines standard cEI with a separately learned risk score; neither cEI nor
feasibility-weighting is new theory. The model cannot suppress a candidate forever.
"""
import numpy as np


def risk_adjusted_scores(log_cei,invalid_risk,adaptive_index):
    score=np.asarray(log_cei,dtype=float)
    risk=np.asarray(invalid_risk,dtype=float)
    if score.shape!=risk.shape or not np.isfinite(score).all() or not np.isfinite(risk).all():
        raise ValueError('Risk/cEI arrays must be finite and equally shaped')
    if (risk<0).any() or (risk>1).any() or adaptive_index<1:
        raise ValueError('Invalid score range or adaptive step')
    if adaptive_index%5==0: return score.copy()
    return score+np.log(np.maximum(.05,1-risk))
