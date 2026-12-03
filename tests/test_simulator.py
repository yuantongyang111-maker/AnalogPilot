import os
from pathlib import Path

import pytest
from analogpilot.circuits import CircuitSpec
from analogpilot.simulator import Conditions, NgspiceSimulator
from analogpilot.simulator.ngspice import parse_measurements


@pytest.fixture
def spec():
    try:
        return CircuitSpec()
    except FileNotFoundError:
        pytest.skip('Upstream assets not installed')


def test_reject_unknown_and_illegal_values(spec):
    for params in ({'fake': 1}, {'I_Ib': -1}, {'I_Ib': float('nan')},
                   {'M_C0': 1.5}, {'W_M0': 0.55}):
        with pytest.raises(ValueError):
            spec.validate(params)


def test_quantized_space_and_shared_parameters(spec):
    assert len(spec.names) == 23
    assert spec.validate()['M_M0'] == 16
    for value in (0., .0001, .5, .9999, 1.):
        spec.validate(spec.from_unit([value]*len(spec.names)))


def test_conditions_reject_invalid():
    for condition in (Conditions(process='fake'), Conditions(voltage=9),Conditions(voltage=1.98),
                      Conditions(temperature_c=float('nan'))):
        with pytest.raises(ValueError):
            condition.validate()


def test_parser_refuses_missing_or_nonphysical(tmp_path):
    path = tmp_path/'dc.dat'
    path.write_text('scale power_mw offset_v\n1 -1 0\n')
    with pytest.raises(ValueError):
        parse_measurements('', path)
    log = 'gain_db = 80\nugbw_hz = 1e6\nphase_margin_deg = 60\n'
    with pytest.raises(ValueError):
        parse_measurements(log, path)
    path.write_text('scale power_mw offset_v\n1 0.5 0.001\n')
    assert parse_measurements(log, path)['power_mw'] == 0.5


@pytest.mark.integration
@pytest.mark.skipif(os.getenv('ANALOGPILOT_REAL_TEST') != '1', reason='Set ANALOGPILOT_REAL_TEST=1')
def test_real_bias_change_and_cache(spec, tmp_path):
    simulator = NgspiceSimulator(spec, output_root=tmp_path)
    first = simulator.simulate()
    second = simulator.simulate({'I_Ib': 3e-5})
    assert first['status'] == second['status'] == 'ok'
    assert first['metrics']['power_mw'] > second['metrics']['power_mw']
    assert abs(first['metrics']['gain_db']-second['metrics']['gain_db']) > 1
    cached = simulator.simulate()
    assert cached['cache_hit']
    assert cached['run_id'] == first['run_id']
    # Corrupt only the disposable cache copy, never the real simulation evidence.
    import json
    cache_path=tmp_path/'cache'/f'{first["cache_key"]}.json'
    broken=json.loads(cache_path.read_text(encoding='utf-8'))
    broken['metrics']['power_mw']*=2
    cache_path.write_text(json.dumps(broken),encoding='utf-8')
    recovered=simulator.simulate()
    assert recovered['cache_hit'] is False and recovered['run_id']!=first['run_id']
    assert recovered['cache_note'] and abs(recovered['metrics']['power_mw']-first['metrics']['power_mw'])<1e-6
    assert simulator.simulate()['cache_hit']
    netlist = Path(second['run_dir'], 'design.spice').read_text()
    assert '.param I_Ib=3e-05' in netlist
