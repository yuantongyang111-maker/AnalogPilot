"""Read raw existing simulations; add sidecar classifications, never rewrite history."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import time
from analogpilot.circuits.registry import PROJECT_ROOT as ROOT
from analogpilot.simulator.reliability import assess_evidence
from analogpilot.verification import DesignSpecification


def main():
    out=ROOT/'experiments/final_product_v1/reliability_audit_v2'
    out.mkdir(exist_ok=False)
    specification=DesignSpecification()
    records=[]
    source_hashes={}
    for p in sorted((ROOT/'experiments/optimization/cold_v3').glob('*/records.jsonl')):
        source_hashes[p.relative_to(ROOT).as_posix()]=hashlib.sha256(p.read_bytes()).hexdigest()
        records.extend(json.loads(s) for s in p.read_text(encoding='utf-8').splitlines())
    examples=[]
    for p in (ROOT/'evidence').glob('*/result.json'):
        r=json.loads(p.read_text(encoding='utf-8'))
        r['run_dir']=str(p.parent)
        examples.append(r)
    start=time.perf_counter()
    results=[]
    with (out/'classified.jsonl').open('w',encoding='utf-8') as stream:
        for r in records+examples:
            assessment=assess_evidence(r,specification)
            row={'run_id':r['run_id'],'design_id':r['design_id'],'source_dir':r['run_dir'],
                 'legacy_status':r['status'],'reliability':assessment,'params':r['params'],
                 'conditions':r['conditions'],'metrics':r['metrics']}
            stream.write(json.dumps(row,allow_nan=False)+'\n')
            results.append(row)
    summary={'records':len(records),'shareable_examples':len(examples),
      'category_counts':dict(Counter(r['reliability']['category'] for r in results)),
      'reason_counts':dict(Counter(reason for r in results for reason in r['reliability']['reasons'])),
      'legacy_ok_now_rejected':sum(r['legacy_status']=='ok' and not r['reliability']['measurement_valid'] for r in results),
      'wall_s':time.perf_counter()-start,'source_sha256':source_hashes,
      'guard_source_sha256':hashlib.sha256((ROOT/'src/analogpilot/simulator/reliability.py').read_bytes()).hexdigest(),
      'new_spice_calls':0,'history_mutated':False}
    (out/'summary.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in summary.items() if k!='source_sha256'},indent=2))


if __name__=='__main__': main()
