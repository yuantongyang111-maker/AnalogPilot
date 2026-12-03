import pytest
from analogpilot.datasets.curation import assert_disjoint_roles,parameter_signature


def test_group_isolation_rejects_same_design_under_another_pvt():
    first={'params':{'I_Ib':3e-5,'M_C0':2},'conditions':{'voltage':1.8}}
    second={**first,'conditions':{'voltage':1.62}}
    with pytest.raises(ValueError,match='leakage'):assert_disjoint_roles({'train':[first],'test':[second]})


def test_identity_matches_float_roundoff_and_rejects_nonfinite():
    assert parameter_signature({'W':2.8000000000000003})==parameter_signature({'W':2.8})
    with pytest.raises(ValueError):parameter_signature({'I':float('nan')})
