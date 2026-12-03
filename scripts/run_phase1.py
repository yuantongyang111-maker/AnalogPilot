"""Validate the real-simulation gate; keep compact evidence outside raw run folders."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'src'))
from analogpilot.simulator import Conditions, NgspiceSimulator
from analogpilot.simulator.ngspice import ADAPTER_VERSION


def main():
    simulator = NgspiceSimulator()
    records = [simulator.simulate(), simulator.simulate({'I_Ib': 3e-5})]
    for conditions in (Conditions(voltage=1.62), Conditions(temperature_c=85), Conditions(process='ss')):
        records.append(simulator.simulate({'I_Ib': 3e-5}, conditions))
    output = ROOT/'experiments'/'phase1'
    (output/'adapter_results.json').write_text(json.dumps(records, indent=2), encoding='utf-8')
    official = []
    for label in ('official_default', 'official_ib30', 'official_cfcc'):
        source = output/label
        execution = json.loads((source/'execution.json').read_text( encoding='utf-8'))
        result = json.loads((source/'stdout.txt').read_text( encoding='utf-8'))
        if execution.get('returncode') != 0:
            raise RuntimeError('Official evaluation failed')
        official.append({'label': label, 'execution': execution, 'result': result})
    (output/'official_summary.json').write_text(json.dumps(official, indent=2), encoding='utf-8')
    baseline, changed = records[:2]
    passed = all(r['status']=='ok' for r in records[:2])
    passed = passed and baseline['params']['I_Ib'] != changed['params']['I_Ib']
    if passed:
        passed = abs(baseline['metrics']['power_mw']-changed['metrics']['power_mw']) > 0.1
        passed = passed and abs(baseline['metrics']['gain_db']-changed['metrics']['gain_db']) > 1.0
    passed = passed and official[0]['result']['info']['Power'] > official[1]['result']['info']['Power']
    gate = {'passed': bool(passed), 'adapter': ADAPTER_VERSION,
            'evidence': [r['run_dir'] for r in records[:2]],
            'scope': 'real ngspice, changed bias, nominal amp_smc; not full spec feasibility',
            'pdk_hash': simulator.spec.pdk_hash, 'circuit_hash': simulator.spec.circuit_hash,
            'upstream_sha': records[0]['upstream_sha']}
    (output/'gate.json').write_text(json.dumps(gate, indent=2), encoding='utf-8')
    print(json.dumps({'gate': gate, 'results': [{k:r[k] for k in ('status','metrics','elapsed_s')} for r in records]}, indent=2))
    if not passed:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
