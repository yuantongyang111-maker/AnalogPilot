"""Re-simulate the exact pilot designs on the corrected grid; no new sampling."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import shutil
import time
from analogpilot.circuits.registry import PROJECT_ROOT
from analogpilot.simulator import NgspiceSimulator


def main():
    source=PROJECT_ROOT/'datasets/pilot64_mvp'
    out=PROJECT_ROOT/'datasets/pilot64_mvp_v3'
    out.mkdir(exist_ok=False)
    old=[json.loads(s) for s in (source/'records.jsonl').read_text( encoding='utf-8').splitlines()]
    simulator=NgspiceSimulator(output_root=out/'runs')
    start=time.perf_counter()
    def execute(record):
        result=simulator.simulate(record['params'],seed=record['seed'],use_cache=False)
        for field in ('sampler','dataset_seed','local_fraction','active_variables','domain_config'):
            result[field]=record[field]
        result['revalidation_of']={'dataset':'datasets/pilot64_mvp','run_id':record['run_id'],
                                   'previous_status':record['status'],'protocol':record['adapter']}
        return result
    with ThreadPoolExecutor(max_workers=4) as pool:
        records=list(pool.map(execute,old))
    (out/'records.jsonl').write_text(''.join(json.dumps(r,allow_nan=False)+'\n' for r in records), encoding='utf-8')
    shutil.copy2(source/'splits.json',out/'splits.json')
    summary={'designs':len(records),'new_design_points':0,'real_calls':len(records),
             'status_counts':{status:sum(r['status']==status for r in records) for status in ('ok','ambiguous','failed','timeout')},
             'changed_status_count':sum(a['status']!=b['status'] for a,b in zip(old,records)),
             'wall_s':time.perf_counter()-start,'simulation_sum_s':sum(r['elapsed_s'] for r in records),
             'records_sha256':hashlib.sha256((out/'records.jsonl').read_bytes()).hexdigest(),
             'protocol':records[0]['adapter'],'ac_points_per_decade':400}
    (out/'summary.json').write_text(json.dumps(summary,indent=2), encoding='utf-8')
    print(json.dumps(summary,indent=2))


if __name__=='__main__': main()
