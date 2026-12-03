import argparse
import json
from analogpilot.agent import run_workflow

ap=argparse.ArgumentParser()
ap.add_argument('--request',default='寻找增益至少80 dB、带宽至少1 MHz、相位裕度至少60度且功耗低的放大器')
ap.add_argument('--budget',type=int,default=16)
ap.add_argument('--seed',type=int,default=42)
ap.add_argument('--no-history',action='store_true')
args=ap.parse_args()
print(json.dumps(run_workflow(args.request,args.budget,args.seed,not args.no_history),indent=2,ensure_ascii=False))
