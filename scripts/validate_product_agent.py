"""Two fixed real local-LLM smoke tasks, not a replacement for the80-task study."""
import hashlib
import argparse
import json
from pathlib import Path
import time
from analogpilot.circuits.registry import PROJECT_ROOT as ROOT
from analogpilot.agent.local import LocalChatClient
from analogpilot.agent.llm import run_agent
from analogpilot.agent.schemas import DesignIntent


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--output',default='experiments/final_product_v1/real_agent')
    args=parser.parse_args()
    out=(ROOT/args.output).resolve()
    if not out.is_relative_to(ROOT): raise ValueError('Output must remain in project')
    out.mkdir(exist_ok=False)
    query='寻找增益至少80 dB、带宽至少1 MHz、相位裕度至少60度且功耗尽可能低的放大器'
    sources=[p.relative_to(ROOT).as_posix() for p in sorted((ROOT/'src/analogpilot').rglob('*.py'))]
    freeze={'tasks':['plain','rag_history'],'request':query,'budget_per_task':10,'search_per_task':8,
            'model':'pinned7B_NF4','no_prompt_retuning_or_restarts':True,
            'source_sha256':{p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in sources}}
    from analogpilot.rag import KnowledgeIndex
    index=KnowledgeIndex()
    freeze['corpus_sha256']=index.corpus_sha256
    (out/'corpus_snapshot.json').write_text(json.dumps(index.chunks,ensure_ascii=False,indent=2),encoding='utf-8')
    (out/'freeze.json').write_text(json.dumps(freeze,indent=2,ensure_ascii=False),encoding='utf-8')
    start=time.perf_counter(); results=[]
    with LocalChatClient(r'F:\anaconda3\envs\new2\python.exe',out/'runtime',model_size='7B') as client:
        for mode in freeze['tasks']:
            result=run_agent(query,client,mode=mode,budget=8,seed=840,output=out/mode,
               completion_reminders=1,prefetch_rag=True,intent=DesignIntent(budget=8,max_real_calls=10,seed=840))
            results.append({'mode':mode,'status':result['status'],'real_calls':result['real_calls'],
                    'real_llm_used':result['real_llm_used'],'responses':result['provider_responses'],
                    'stop_reason':result['stop_reason'],'usage':result['usage'],'report':result['report']})
            (out/'summary.json').write_text(json.dumps({'results':results,'elapsed_s':time.perf_counter()-start,
                 'model_runtime':client.metadata,'real_calls':sum(r['real_calls'] for r in results)},indent=2),encoding='utf-8')
            print(mode,result['status'],result['real_calls'],flush=True)
    assert any(r['status']=='verified_feasible' and r['real_llm_used'] for r in results)


if __name__=='__main__': main()
