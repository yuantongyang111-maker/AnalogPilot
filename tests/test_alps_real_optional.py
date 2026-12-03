"""Future commercial test entrypoint, intentionally not a claimed ALPS run."""
import os
import pytest
from analogpilot.simulator import AlpsBackend,SimulationRequest


@pytest.mark.integration
def test_real_alps_requires_an_explicitly_verified_future_implementation():
    if os.getenv('ANALOGPILOT_ALPS_REAL_TEST')!='1':
        pytest.skip('ALPS interface reservation only; licensed software/official driver not installed')
    backend=AlpsBackend()
    assert backend.detect_availability().execution_enabled,'Explicit ALPS real test requested, but no verified licensed driver exists'
    result=backend.simulate(SimulationRequest(),use_cache=False)
    assert result.simulator_name=='alps' and backend.validate_result(result).valid
