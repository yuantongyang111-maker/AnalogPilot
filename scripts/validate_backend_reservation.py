"""Two real ngspice runs plus cache and ALPS refusal; no commercial execution."""
from dataclasses import asdict
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import sqlite3
from analogpilot.circuits.registry import PROJECT_ROOT as ROOT
from analogpilot.simulator import NgspiceBackend,AlpsBackend,SimulationRequest,BackendUnavailableError,preflight_cross_validation

P=ROOT/'experiments/domestic_eda'


def main():
    out=P/'ngspice_regression';out.mkdir(exist_ok=False)
    ng=NgspiceBackend(output_root=out/'runs')
    request=SimulationRequest(design_parameters={'I_Ib':3e-5},seed=93001)
    prepared=ng.prepare_netlist(request,out/'prepared')
    first=ng.simulate(request,use_cache=False);cached=ng.simulate(request,use_cache=True)
    second=ng.simulate(SimulationRequest(design_parameters={'I_Ib':4e-5},seed=93001),use_cache=False)
    validation=[asdict(ng.validate_result(r)) for r in [first,cached,second]]
    assert all(v['valid'] for v in validation)
    assert first.simulation_status==second.simulation_status=='OK'
    assert cached.verification_evidence['cache_hit'] and cached.verification_evidence['run_id']==first.verification_evidence['run_id']
    assert first.cache_identity==cached.cache_identity and first.cache_identity!=second.cache_identity
    assert second.power>first.power and first.design_parameters['I_Ib']!=second.design_parameters['I_Ib']
    alps=AlpsBackend();blocked=False
    try:alps.simulate(request)
    except BackendUnavailableError:blocked=True
    assert blocked and not alps.detect_availability().execution_enabled
    cross=preflight_cross_validation();assert cross['real_simulations_executed']==0 and cross['paired_metrics'] is None
    report={'scope':'Interface reservation only, real ngspice regression, no ALPS execution',
      'prepared':asdict(prepared),'results':[r.to_dict() for r in [first,cached,second]],'validation':validation,
      'new_real_spice_attempts':2,'cache_reused_without_new_attempt':True,'alps_explicitly_blocked':True,'cross_preflight':cross,
      'legacy_adapter_sha256':hashlib.sha256((ROOT/'src/analogpilot/simulator/ngspice.py').read_bytes()).hexdigest()}
    (out/'report.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps({'real_calls':2,'power_mw':[first.power,second.power],'alps_execution':False},indent=2))


if __name__=='__main__':main()
