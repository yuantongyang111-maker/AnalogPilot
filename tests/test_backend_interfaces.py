"""Interface contracts and explicit refusal; no fake commercial output fixtures."""
from dataclasses import asdict,replace
import json
from pathlib import Path
import sys
from unittest.mock import patch
import pytest
from analogpilot.circuits.registry import PROJECT_ROOT
from analogpilot.simulator import (SimulatorBackend,NgspiceBackend,AlpsBackend,SimulationRequest,
    BackendUnavailableError,Conditions,create_backend,preflight_cross_validation)


def test_backend_contract_is_abstract():
    with pytest.raises(TypeError):SimulatorBackend()


def test_alps_does_not_invoke_an_executable_even_if_a_file_exists():
    backend=AlpsBackend(executable=sys.executable)
    with patch('subprocess.run') as process:
        status=backend.detect_availability()
        assert status.executable_detected and not status.execution_enabled and not status.interface_verified
        assert backend.get_version() is None
        with pytest.raises(BackendUnavailableError):backend.simulate(SimulationRequest())
        with pytest.raises(BackendUnavailableError):backend.parse_result({'ngspice':'unit-only sentinel'})
        assert not process.called


def test_alps_prepare_refuses_without_writing_files(tmp_path):
    path=tmp_path/'commercial'
    with pytest.raises(BackendUnavailableError):AlpsBackend().prepare_netlist(SimulationRequest(),path)
    assert not path.exists()
    assert not AlpsBackend().validate_netlist('unknown').valid


def test_vendor_declared_capabilities_are_not_marked_verified():
    cap=AlpsBackend().get_capabilities()
    assert 'ac' in cap.vendor_declared_analyses and not cap.verified_analyses and not cap.pvt_supported


def test_backend_factory_has_no_implicit_fallback():
    assert isinstance(create_backend('alps'),AlpsBackend)
    with pytest.raises(ValueError):create_backend('not-a-backend')


def test_cross_preflight_never_starts_either_simulator():
    with patch.object(NgspiceBackend,'simulate') as ng,patch.object(AlpsBackend,'simulate') as alps:
        result=preflight_cross_validation()
        assert result['status']=='BLOCKED' and result['paired_metrics'] is None
        assert result['real_simulations_executed']==0 and not ng.called and not alps.called


def test_cache_namespaces_include_backend_and_version():
    ng=NgspiceBackend();alps=AlpsBackend()
    ng_state=replace(alps.detect_availability(),simulator_name='ngspice')
    with patch.object(ng,'get_version',return_value='ngspice-test-A'),patch.object(ng,'detect_availability',return_value=ng_state):
        # Unit-only namespace input: changing the version must change the key.
        first=ng.cache_identity({'unit_only':1})
    with patch.object(ng,'get_version',return_value='ngspice-test-B'),patch.object(ng,'detect_availability',return_value=ng_state):
        second=ng.cache_identity({'unit_only':1})
    assert first!=second
    with patch.object(ng,'get_version',return_value=None),patch.object(ng,'detect_availability',return_value=ng_state):
        assert ng.cache_identity({'unit_only':1})!=alps.cache_identity({'unit_only':1})


def test_real_saved_ngspice_record_normalizes_without_a_new_simulation(tmp_path):
    source=json.loads((PROJECT_ROOT/'datasets/v1_0/base_training.json').read_text(encoding='utf-8'))[0]
    import shutil
    fixture=PROJECT_ROOT/'evidence/package_default_training'
    for path in fixture.iterdir():
        if path.is_file():shutil.copyfile(path,tmp_path/path.name)
    relocated=json.loads((tmp_path/'result.json').read_text(encoding='utf-8'))
    relocated['run_dir']=str(tmp_path)
    (tmp_path/'result.json').write_text(json.dumps(relocated),encoding='utf-8')
    backend=NgspiceBackend();result=backend.parse_result(tmp_path/'result.json')
    assert result.simulator_name=='ngspice' and result.metric_units['power']=='mW' and result.pdk_version is None
    assert result.gain==source['metrics']['gain_db'] and result.ugf==source['metrics']['ugbw_hz']
    assert backend.validate_result(result).valid
    assert not backend.validate_result(replace(result,simulator_name='alps')).valid
    assert not backend.validate_result(replace(result,power=result.power+1)).valid
    # Cache lookup annotation must not fabricate a second execution.
    result.verification_evidence['cache_hit']=True
    assert backend.validate_result(result).valid


def test_pvt_unavailable_backend_preflights_before_execution():
    with patch.object(AlpsBackend,'simulate') as run:
        with pytest.raises(BackendUnavailableError):
            AlpsBackend().simulate_pvt(SimulationRequest(),[Conditions(),Conditions(voltage=1.62)],max_real_calls=2)
        assert not run.called


def test_pvt_budget_and_conditions_validated_before_first_run():
    backend=NgspiceBackend()
    with patch.object(backend,'simulate') as run:
        with pytest.raises(ValueError,match='Budget'):
            backend.simulate_pvt(SimulationRequest(),[Conditions(),Conditions(voltage=1.62)],max_real_calls=1)
        with pytest.raises(ValueError):
            backend.simulate_pvt(SimulationRequest(),[Conditions(),Conditions(voltage=5)],max_real_calls=2)
        assert not run.called
