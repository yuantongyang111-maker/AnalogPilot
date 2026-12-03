import argparse
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from analogpilot.optimization import OptimizationRunner


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--method',choices=['random','sobol','ga','bo','bo_status'],default='bo')
    ap.add_argument('--seed',type=int,default=0)
    ap.add_argument('--budget',type=int,default=16)
    ap.add_argument('--output')
    args=ap.parse_args()
    result=OptimizationRunner(args.method,args.seed,args.budget,output=args.output).run()
    print(json.dumps(result,indent=2))


if __name__=='__main__':
    main()
