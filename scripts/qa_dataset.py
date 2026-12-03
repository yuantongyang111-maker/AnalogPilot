"""Audit raw records, split leakage and AC crossings before allowing training."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'src'))
import numpy as np


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dataset', default='datasets/pilot64')
    args = ap.parse_args()
    dataset = ROOT/args.dataset
    records = [json.loads(s) for s in (dataset/'records.jsonl').read_text( encoding='utf-8').splitlines()]
    splits = json.loads((dataset/'splits.json').read_text( encoding='utf-8'))
    groups = [set(splits[k]) for k in ('train','validation','test')]
    overlap = any(groups[i]&groups[j] for i in range(3) for j in range(i))
    successful = [r for r in records if r['status']=='ok']
    crossings = Counter()
    multi_ids = []
    for record in successful:
        curve = np.loadtxt(Path(record['run_dir'])/'ac_curve.dat',skiprows=1)
        gain = curve[:,1]
        count = int(np.sum((gain[:-1]>=0)!=(gain[1:]>=0)))
        crossings[count] += 1
        if count != 1:
            multi_ids.append(record['design_id'])
    complete = all(len(r['params'])==23 for r in records)
    finite = all(np.isfinite(list(r['metrics'].values())).all() for r in successful)
    failed_with_logs = all(Path(r['run_dir'],'ngspice.log').exists() for r in records if r['status']!='ok')
    split_success_counts = {k:sum(r['design_id'] in values for r in successful)
                            for k,values in splits.items()}
    qa = {'records':len(records), 'successful':len(successful),
          'failed':len(records)-len(successful), 'failure_rate':1-len(successful)/len(records),
          'complete_parameter_records':complete, 'finite_success_metrics':finite,
          'design_split_overlap':overlap,'successful_rows_per_split':split_success_counts,
          'failed_logs_retained':failed_with_logs, 'unity_crossing_counts':dict(crossings),
          'ambiguous_crossing_design_ids':multi_ids,
          'negative_pm_count':sum(r['metrics']['phase_margin_deg']<0 for r in successful),
          'training_allowed':bool(complete and finite and failed_with_logs and not overlap
                                  and len(successful)>=40 and not multi_ids),
          'scope':'small-data surrogate pilot only; unstable designs remain labeled measurements; no scale expansion approval'}
    (dataset/'qa.json').write_text(json.dumps(qa,indent=2), encoding='utf-8')
    print(json.dumps(qa,indent=2))


if __name__ == '__main__':
    main()
