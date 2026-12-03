"""Explicit opt-in only. Configure a user-authorized compatible model endpoint first."""
import argparse
import json
from analogpilot.agent.llm import run_agent

ap=argparse.ArgumentParser()
ap.add_argument('request')
ap.add_argument('--mode',choices=['plain','rag','rag_history'],default='rag_history')
ap.add_argument('--budget',type=int,default=16)
args=ap.parse_args()
print(json.dumps(run_agent(args.request,mode=args.mode,budget=args.budget),indent=2,ensure_ascii=False))
