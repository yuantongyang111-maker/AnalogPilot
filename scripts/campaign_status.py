"""Export actual budget attempts, including failed/unfinished launches; no simulations."""
from datetime import datetime,timezone
import json
import argparse
from pathlib import Path
import sqlite3
from collections import Counter
from analogpilot.circuits.registry import PROJECT_ROOT as ROOT


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--campaign',default='experiments/final_product_v1');args=parser.parse_args()
    out=(ROOT/args.campaign).resolve()
    if not out.is_relative_to(ROOT): raise ValueError('Campaign must be inside project')
    baseline=json.loads((out/'baseline.json').read_text(encoding='utf-8'))
    with sqlite3.connect(out/'attempts.sqlite') as db:
        attempts=[dict(zip(('run_id','run_dir','started_utc','stage','final'),r)) for r in db.execute('SELECT * FROM attempts ORDER BY started_utc')]
    for r in attempts:
        path=Path(r['run_dir'])/'result.json'
        if path.exists():
            record=json.loads(path.read_text(encoding='utf-8'))
            r.update(status=record['status'],elapsed_s=record['elapsed_s'],reliability=record.get('reliability'),record_present=True)
        else: r.update(status='UNFINISHED_OR_NOT_LAUNCHED',record_present=False)
    report={'updated_utc':datetime.now(timezone.utc).isoformat(),'attempts':attempts,'used':len(attempts),
      'limit':baseline['max_attempts'],'stages':dict(Counter(r['stage'] for r in attempts)),
      'remaining':baseline['max_attempts']-len(attempts),'unfinished':sum(not r['record_present'] for r in attempts),
      'development_attempts':sum(not r['final'] for r in attempts),'final_evaluation_attempts':sum(bool(r['final']) for r in attempts),
      'elapsed_wall_s':(datetime.now(timezone.utc)-datetime.fromisoformat(baseline['started_utc'])).total_seconds(),
      'wall_limit_s':baseline['max_wall_seconds'],'simulation_elapsed_sum_s':sum(r.get('elapsed_s',0) for r in attempts),
      'historical_plus_new_known_spice_processes':baseline.get('baseline_known_spice_processes',2280)+len(attempts)}
    (out/'budget_report.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k!='attempts'},indent=2))


if __name__=='__main__': main()
