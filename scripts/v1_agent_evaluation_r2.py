"""New untouched task set after withdrawing an observed budget-protocol defect.

Same model, prompts, decoding, rubric and controller as R1; only the server's
frozen subbudget is now enforced. All five exposed design requests are replaced.
The other25requests had no model execution in the withdrawn run.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import v1_agent_evaluation as study

study.P=study.ROOT/'experiments/v1_0/agent_evaluation_r2'
study.TASKS=study.ROOT/'configs/v1_0_agent_tasks_r2_frozen.json'


def main():
    ap=argparse.ArgumentParser();ap.add_argument('stage',choices=['prepare','run','analyze']);args=ap.parse_args()
    if args.stage=='prepare':
        study.prepare()
        path=study.P/'freeze.json';freeze=study.load(path)
        freeze.update(withdrawn_prior_run='experiments/v1_0/agent_evaluation',
          withdrawal_reason='R1 executor accepted9 search calls while immutable intent was8; source-correctness bug, no model/prompt tuning',
          replacement_scope='Five exposed design requests replaced by different numeric specifications. Other25 never executed inR1.',
          wrapper_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
        study.save(path,freeze)
    elif args.stage=='run':study.run()
    else:study.analyze()


if __name__=='__main__':main()
