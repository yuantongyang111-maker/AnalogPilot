"""Evaluate finite predeclared corners; never turn pass fractions into yield."""
import json
import argparse
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
import yaml
from analogpilot.circuits.registry import PROJECT_ROOT
from analogpilot.simulator import Conditions,NgspiceSimulator
from analogpilot.verification import DesignSpecification


def main():
    root=PROJECT_ROOT
    ap=argparse.ArgumentParser()
    ap.add_argument('--experiment',default='cold_v3')
    ap.add_argument('--output',default='experiments/pvt_v3')
    args=ap.parse_args()
    out=root/args.output
    if out.exists():
        raise RuntimeError('Refusing to overwrite PVT evidence')
    out.mkdir()
    spec=DesignSpecification()
    conditions=yaml.safe_load((root/'configs/pvt_frozen.yaml').read_text( encoding='utf-8'))['conditions']
    designs={'reference_ib30':{'I_Ib':3e-5}}
    for method in ('bo','bo_status'):
        candidates=[]
        for directory in (root/'experiments/optimization'/args.experiment).glob(f'{method}_seed*'):
            path=directory/'final_verification.json'
            if path.exists():
                record=json.loads(path.read_text( encoding='utf-8'))
                if spec.is_feasible(record): candidates.append(record)
        best=min(candidates,key=lambda r:r['metrics']['power_mw'])
        designs[method+'_best']=best['params']
    simulator=NgspiceSimulator(output_root=out/'runs')
    results=[]
    for label,params in designs.items():
        for condition in conditions:
            result=simulator.simulate(params,Conditions(**condition),use_cache=False)
            result.update(design_label=label,feasible=spec.is_feasible(result),
                          constraint_checks=spec.check_metrics(result.get('metrics',{})))
            results.append(result)
            print(label,condition,result['status'],result['feasible'],flush=True)
    (out/'records.jsonl').write_text(''.join(json.dumps(r,allow_nan=False)+'\n' for r in results), encoding='utf-8')
    summary={'conditions':conditions,'designs':{name:{'passed_corners':sum(r['feasible'] for r in results if r['design_label']==name),
                          'tested_corners':len(conditions)} for name in designs},
             'real_calls':len(results),'simulation_elapsed_sum_s':sum(r['elapsed_s'] for r in results),
             'scope':'finite representative corners; NOT statistical yield or full PVT guarantee'}
    (out/'summary.json').write_text(json.dumps(summary,indent=2), encoding='utf-8')
    print(json.dumps(summary,indent=2))


if __name__=='__main__':
    main()
