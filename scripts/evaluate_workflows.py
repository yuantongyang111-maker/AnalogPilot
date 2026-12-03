"""Offline functional workflow cases and a scripted protocol test; no LLM scores."""
from concurrent.futures import ThreadPoolExecutor
import json
from analogpilot.agent import run_workflow
from analogpilot.agent.llm import run_agent
from analogpilot.circuits.registry import PROJECT_ROOT

CASES=[
 '寻找增益至少80 dB、带宽至少1 MHz、相位裕度至少60度且功耗低的放大器',
 '寻找增益至少100 dB、带宽至少2 MHz、相位裕度至少60度且功耗低的放大器',
 '寻找增益至少90 dB、带宽至少1.5 MHz、相位裕度至少65度且功耗低的放大器',
 '寻找增益至少110 dB、带宽至少1 MHz、相位裕度至少70度且功耗低的放大器']


class ScriptedProtocolClient:
    """Test fixture, not an LLM. Uses actual tool outputs for subsequent calls."""
    def __init__(self): self.step=0
    def complete(self,messages,tools):
        if self.step==0:
            name,args='retrieve_design_knowledge',{'query':CASES[0],'include_history':True}
        elif self.step==1:
            previous=json.loads(messages[-1]['content'])
            name,args='verify_design',{'params':previous['verified_history'][0]['params']}
        else:
            previous=json.loads(messages[-1]['content'])
            name,args='generate_report',{'verification_id':previous['verification_id']}
        self.step+=1
        return {'role':'assistant','content':None,'tool_calls':[{'id':f'test_{self.step}',
                   'type':'function','function':{'name':name,'arguments':json.dumps(args)}}]},None


def main():
    out=PROJECT_ROOT/'experiments/workflow_evaluation_v3'
    out.mkdir(exist_ok=True)
    if (out/'evaluation.json').exists(): raise RuntimeError('Completed evaluation already exists')
    tasks=[(i,reuse) for i in range(len(CASES)) for reuse in (False,True)]
    def evaluate(task):
        index,reuse=task
        existing=out/f'case{index}_history{int(reuse)}'/'workflow_result.json'
        if existing.exists():
            return {'case':index,'reuse_history':reuse,**json.loads(existing.read_text(encoding='utf-8'))}
        result=run_workflow(CASES[index],budget=12,seed=300+index,reuse_history=reuse,
                            output=out/f'case{index}_history{int(reuse)}')
        return {'case':index,'reuse_history':reuse,**result}
    with ThreadPoolExecutor(max_workers=2) as pool:
        results=list(pool.map(evaluate,tasks))
    existing_protocol=out/'scripted_protocol/agent_result.json'
    if existing_protocol.exists():
        protocol=json.loads(existing_protocol.read_text(encoding='utf-8'))
        protocol['recovered_after_utf8_write_error']=True
    else:
        protocol=run_agent(CASES[0],ScriptedProtocolClient(),output=out/'scripted_protocol')
    report={'evaluation_type':'authored offline functional workflow comparison, not LLM evaluation',
            'results':results,'scripted_protocol':protocol,
            'real_calls':sum(r['real_calls'] for r in results)+protocol['real_calls'],
            'historical_data_cost':'Only v3/400ppd records eligible: 64 pilot revalidation and 625 formal calls; history acquisition is not free',
            'real_llm_modes':{'plain':'not_run_no_provider','rag':'not_run_no_provider','rag_history':'not_run_no_provider'},
            'tokens':None}
    (out/'evaluation.json').write_text(json.dumps(report,indent=2,ensure_ascii=False), encoding='utf-8')
    print(json.dumps({'cases':[(r['case'],r['reuse_history'],r['status'],r['real_calls']) for r in results],
                      'scripted_protocol_status':protocol['status'],'real_llm_used':protocol['real_llm_used'],
                      'real_calls':report['real_calls']},indent=2))


if __name__=='__main__': main()
