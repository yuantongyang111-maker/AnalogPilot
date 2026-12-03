"""Frozen real-simulation budget comparison, with per-run append-only traces."""
from concurrent.futures import ThreadPoolExecutor
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
os.environ.setdefault('OMP_NUM_THREADS','1')
os.environ.setdefault('OPENBLAS_NUM_THREADS','1')
import yaml
from threadpoolctl import threadpool_limits
from analogpilot.optimization import OptimizationRunner
from analogpilot.simulator.ngspice import ADAPTER_VERSION


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--config',default='configs/optimization_v3_frozen.yaml')
    args=ap.parse_args()
    path=ROOT/args.config
    config=yaml.safe_load(path.read_text( encoding='utf-8'))
    out=ROOT/'experiments/optimization'/config['experiment']
    out.mkdir(exist_ok=True)
    tasks=[(method,seed) for seed in config['seeds'] for method in config['methods']]
    started=time.perf_counter()
    def execute(task):
        method,seed=task
        target=out/f'{method}_seed{seed}'
        if (target/'summary.json').exists():
            return json.loads((target/'summary.json').read_text( encoding='utf-8'))
        if time.perf_counter()-started>60*config['maximum_wall_minutes']:
            return {'method':method,'seed':seed,'status':'skipped_wall_budget'}
        runner=OptimizationRunner(method,seed,config['search_budget'],
                    config['shared_initial_points'],output=target,
                    prior_dataset=ROOT/config['prior_dataset'] if config.get('prior_dataset') else None)
        if config.get('measurement_protocol')!=ADAPTER_VERSION:
            raise RuntimeError('Frozen measurement protocol differs from active adapter')
        return runner.run()
    with threadpool_limits(limits=1),ThreadPoolExecutor(max_workers=config['parallel_runs']) as pool:
        summaries=list(pool.map(execute,tasks))
    report={'config':config,'config_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),
            'wall_s':time.perf_counter()-started,'runs':summaries,
            'actual_real_calls':sum(r.get('real_simulation_calls',0) for r in summaries)}
    (out/'benchmark.json').write_text(json.dumps(report,indent=2), encoding='utf-8')
    print(json.dumps({k:report[k] for k in ('wall_s','actual_real_calls')},indent=2))


if __name__=='__main__':
    main()
