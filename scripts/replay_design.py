import argparse
import json
from pathlib import Path
from analogpilot.circuits import CircuitSpec
from analogpilot.simulator import NgspiceSimulator,Conditions

ap=argparse.ArgumentParser()
ap.add_argument('record',help='A saved result.json from evidence or a run')
ap.add_argument('--ppd',type=int)
ap.add_argument('--output',default='experiments/replay/runs')
args=ap.parse_args()
record=json.loads(Path(args.record).read_text(encoding='utf-8'))
ppd=args.ppd if args.ppd is not None else record.get('ac_points_per_decade',400)
simulator=NgspiceSimulator(CircuitSpec(record['circuit']),output_root=args.output,ac_points_per_decade=ppd)
result=simulator.simulate(record['params'],Conditions(**record['conditions']),use_cache=False)
print(json.dumps(result,indent=2))
