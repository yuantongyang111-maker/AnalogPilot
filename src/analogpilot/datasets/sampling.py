"""Space-filling designs on the quantized, upstream-declared legal domain."""
import numpy as np
from scipy.stats import qmc


def sample_designs(spec, count, method='sobol', seed=42, local_fraction=1.0):
    if count <= 0:
        raise ValueError('count must be positive')
    dimension = len(spec.names)
    if method == 'random':
        unit = np.random.default_rng(seed).random((count, dimension))
    elif method == 'sobol':
        engine = qmc.Sobol(dimension, scramble=True, seed=seed)
        unit = engine.random_base2(int(np.ceil(np.log2(count))))[:count]
    elif method == 'lhs':
        unit = qmc.LatinHypercube(dimension, seed=seed).random(count)
    else:
        raise ValueError('method must be random, sobol or lhs')
    return [spec.from_unit(row, local_fraction=local_fraction) for row in unit]
