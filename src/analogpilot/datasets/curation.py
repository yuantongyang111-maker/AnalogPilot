"""Design-level identity and strict role isolation for real simulator datasets."""
import math


def parameter_signature(params):
    if not params or any(not math.isfinite(float(v)) for v in params.values()):
        raise ValueError('Parameters must be nonempty and finite')
    return tuple(sorted((k,round(float(v),12)) for k,v in params.items()))


def assert_disjoint_roles(groups):
    seen={}
    for role,records in groups.items():
        local=set()
        for r in records:
            sig=parameter_signature(r['params'])
            if sig in local: raise ValueError(f'Duplicate design within {role}')
            if sig in seen: raise ValueError(f'Design leakage between {seen[sig]} and {role}')
            local.add(sig);seen[sig]=role
    return {role:len(records) for role,records in groups.items()}
