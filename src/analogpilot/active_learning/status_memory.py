"""Local Beta-smoothed simulator acceptance memory.

A lightweight empirical adaptation of feasibility modeling, not a claim of a
new Bayesian optimization acquisition principle. Status means measurement
admissibility (including unity-crossing checks), not all numerical specs.
"""
import numpy as np


def acceptance_probability(candidates, observed_x, accepted, bandwidth=.3):
    candidates=np.atleast_2d(candidates)
    if len(observed_x)==0:
        return np.full(len(candidates),.5)
    observed_x=np.atleast_2d(observed_x)
    accepted=np.asarray(accepted,dtype=float)
    if len(observed_x)!=len(accepted) or bandwidth<=0:
        raise ValueError('Invalid status memory')
    distances=((candidates[:,None,:]-observed_x[None,:,:])**2).sum(axis=2)
    weights=np.exp(-distances/(2*bandwidth**2))
    return (1+weights@accepted)/(2+weights.sum(axis=1))
