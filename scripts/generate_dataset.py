"""Generate a real-SPICE pilot after the Phase 1 gate, retaining every failure."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'src'))
import numpy as np
from analogpilot.circuits import CircuitSpec
from analogpilot.datasets import sample_designs
from analogpilot.simulator import NgspiceSimulator


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--count', type=int, default=64)
    ap.add_argument('--seed', type=int, default=42)
    ap.add_argument('--workers', type=int, default=4)
    ap.add_argument('--output', default='datasets/pilot64')
    ap.add_argument('--local-fraction', type=float, default=1.)
    ap.add_argument('--space', help='YAML with a declared active-variable subspace')
    args = ap.parse_args()
    if args.count > 100:
        raise ValueError('Initial pilot cap is 100. Review QA before expanding.')
    if not 1 <= args.workers <= 8:
        raise ValueError('workers must lie in [1,8]')
    gate = json.loads((ROOT/'experiments/phase1/gate.json').read_text( encoding='utf-8'))
    if not gate['passed']:
        raise RuntimeError('Real simulation gate is not passed')
    out = (ROOT/args.output).resolve()
    if out.exists():
        raise RuntimeError('Refusing to overwrite an existing dataset')
    out.mkdir(parents=True)
    spec = CircuitSpec()
    if gate['pdk_hash'] != spec.pdk_hash or gate['circuit_hash'] != spec.circuit_hash:
        raise RuntimeError('Assets changed since Phase 1 validation')
    simulator = NgspiceSimulator(spec, output_root=out/'runs')
    active_names = spec.names
    domain = None
    if args.space:
        import yaml
        domain = yaml.safe_load((ROOT/args.space).read_text( encoding='utf-8'))
        active_names = list(domain['active_variables'])
        unknown = set(active_names)-set(spec.names)
        if unknown:
            raise ValueError(f'Unknown active variables {unknown}')
    tasks = []
    for i, method in enumerate(('random','sobol','lhs')):
        count = args.count//3 + (1 if i < args.count%3 else 0)
        seed = args.seed+i
        points = sample_designs(spec,count,method,seed,args.local_fraction)
        if domain:
            base = spec.validate(domain.get('fixed_overrides',{}))
            scoped = []
            for point in points:
                candidate = dict(base)
                for name,bounds in domain['active_variables'].items():
                    original = spec.variables[name]
                    if not original['low']<=bounds[0]<bounds[1]<=original['high']:
                        raise ValueError(f'Illegal subspace for {name}')
                    u = (point[name]-original['low'])/(original['high']-original['low'])
                    value = float(bounds[0])+u*(float(bounds[1])-float(bounds[0]))
                    if original['step']:
                        value = original['low']+round((value-original['low'])/original['step'])*original['step']
                    candidate[name]=value
                scoped.append(spec.validate(candidate))
            points = scoped
        tasks.extend((method,seed,p) for p in points)
    start = time.perf_counter()
    def run(task):
        method, seed, params = task
        result = simulator.simulate(params, seed=seed, use_cache=False)
        result.update(sampler=method, dataset_seed=args.seed, local_fraction=args.local_fraction)
        result.update(active_variables=active_names, domain_config=domain)
        return result
    records = []
    with ThreadPoolExecutor(max_workers=args.workers) as pool, (out/'records.jsonl').open('w') as stream:
        for i, record in enumerate(pool.map(run, tasks)):
            records.append(record)
            stream.write(json.dumps(record,allow_nan=False)+'\n')
            stream.flush()
            print(f'{i+1}/{args.count} {record["sampler"]} {record["status"]}', flush=True)
    # Split design IDs, not individual PVT rows. Failed records also keep split membership.
    ids = sorted({r['design_id'] for r in records})
    np.random.default_rng(args.seed).shuffle(ids)
    n_train, n_valid = int(.7*len(ids)), int(.15*len(ids))
    split = {'train':ids[:n_train], 'validation':ids[n_train:n_train+n_valid],
             'test':ids[n_train+n_valid:]}
    (out/'splits.json').write_text(json.dumps(split,indent=2), encoding='utf-8')
    success = [r for r in records if r['status']=='ok']
    diagnostic = lambda r: (r['metrics']['gain_db']>=80 and r['metrics']['ugbw_hz']>=1e6
                            and 60<=r['metrics']['phase_margin_deg']<=120)
    summary = {'count':len(records), 'status_counts':dict(Counter(r['status'] for r in records)),
               'failure_reasons':dict(Counter(r.get('error') for r in records if r['status']!='ok')),
               'wall_s':time.perf_counter()-start, 'simulation_sum_s':sum(r['elapsed_s'] for r in records),
               'workers':args.workers, 'seed':args.seed, 'successful_designs':len(success),
               'active_variables':active_names, 'domain_config':domain,
               'unique_designs':len(ids), 'diagnostic_feasible_count':sum(diagnostic(r) for r in success),
               'diagnostic_only_specs':{'gain_db_min':80,'ugbw_hz_min':1e6,'pm_deg_range':[60,120]},
               'metric_ranges':{k:{'min':min(r['metrics'][k] for r in success),
                                    'max':max(r['metrics'][k] for r in success)}
                                for k in ('gain_db','ugbw_hz','phase_margin_deg','power_mw')} if success else {},
               'pdk_hash':spec.pdk_hash, 'circuit_hash':spec.circuit_hash,
               'records_sha256':hashlib.sha256((out/'records.jsonl').read_bytes()).hexdigest(),
               'gate':'QA pending; no automatic training authorization'}
    (out/'summary.json').write_text(json.dumps(summary,indent=2), encoding='utf-8')
    print(json.dumps(summary,indent=2))


if __name__ == '__main__':
    main()
