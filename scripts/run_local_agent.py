"""Bounded real local-model smoke test; no API key or public server required."""
import argparse
import json
import hashlib
import subprocess
from datetime import datetime,timezone
from pathlib import Path
from analogpilot.agent.local import LocalChatClient
from analogpilot.agent.llm import run_agent


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--python',default=r'F:\anaconda3\envs\new2\python.exe')
    ap.add_argument('--output',default='experiments/local_agent_smoke_v1')
    ap.add_argument('--mode',choices=['plain','rag','rag_history'],default='rag_history')
    ap.add_argument('--budget',type=int,default=8)
    ap.add_argument('--completion-reminders',type=int,default=0)
    ap.add_argument('--prefetch-rag',action='store_true')
    ap.add_argument('--model-size',choices=['1.5B','7B'],default='1.5B')
    ap.add_argument('request',nargs='?',default='寻找增益至少80 dB、带宽至少1 MHz、相位裕度至少60度且功耗低的放大器')
    args=ap.parse_args()
    out=Path(args.output)
    out.mkdir(parents=True,exist_ok=False)
    root=Path(__file__).resolve().parents[1]
    invocation={'arguments':vars(args),'created_utc':datetime.now(timezone.utc).isoformat(),
                'source_git_sha':subprocess.check_output(['git','-c',f'safe.directory={root.as_posix()}',
                                    '-C',str(root),'rev-parse','HEAD'],text=True).strip(),
                'source_sha256':{p:hashlib.sha256((root/p).read_bytes()).hexdigest() for p in
                    ['scripts/run_local_agent.py','scripts/local_llm_worker.py','src/analogpilot/agent/llm.py','src/analogpilot/agent/tools.py']}}
    (out/'invocation.json').write_text(json.dumps(invocation,indent=2,ensure_ascii=False),encoding='utf-8')
    with LocalChatClient(args.python,out/'runtime',model_size=args.model_size) as client:
        result=run_agent(args.request,client,mode=args.mode,budget=args.budget,seed=400,output=out/'task',
                         completion_reminders=args.completion_reminders,prefetch_rag=args.prefetch_rag)
    print(json.dumps({k:result[k] for k in ('status','real_llm_used','real_calls','provider_attempts',
                                          'provider_responses','stop_reason','failure')},indent=2))


if __name__=='__main__': main()
