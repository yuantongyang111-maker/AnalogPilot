"""Local-model requirement extraction followed by the existing trusted workflow.

This is an explicitly separate orchestration mode, not a renamed free tool agent
or a claim that three demo tasks establish a benchmark completion rate.
"""
import json
from pathlib import Path
import uuid
from .local import LocalChatClient
from .llm import CompatibleChatClient
from .schemas import DesignIntent
from .spec_extraction import extract_intent
from .workflow import run_design
from analogpilot.circuits.registry import PROJECT_ROOT


def run_llm_workflow(request,client,budget=16,seed=42,output=None,reuse_history=True,execution_overrides=None,progress_callback=None,runtime=None):
    out=Path(output or PROJECT_ROOT/'experiments/llm_workflows'/uuid.uuid4().hex);out.mkdir(parents=True,exist_ok=False)
    parsed=extract_intent(request,client,budget,seed,semantic_guard=True)
    (out/'extraction.json').write_text(json.dumps(parsed,indent=2,ensure_ascii=False),encoding='utf-8')
    if parsed['status']!='parsed':
        result={'status':parsed['status'],'result_state':'NEEDS_CLARIFICATION' if parsed['status']=='needs_clarification' else 'INVALID_REQUEST',
                'reason':parsed.get('reason',parsed.get('error')),'real_calls':0,'output_dir':str(out)}
    else:
        values=json.loads(json.dumps(parsed['intent']));overrides=dict(execution_overrides or {})
        if set(overrides)-{'max_real_calls','power_mw_max','optimization_method','pvt_conditions'}:raise ValueError('Unknown execution control')
        for key in ['max_real_calls','power_mw_max']:
            if overrides.get(key) is not None:values[key]=min(values[key],overrides[key]) if values.get(key) is not None else overrides[key]
        if 'optimization_method' in overrides:values['optimization_method']=overrides['optimization_method']
        if 'pvt_conditions' in overrides:
            current=values.get('pvt_conditions',[]);values['pvt_conditions']=current+[p for p in overrides['pvt_conditions'] if p not in current]
        intent=DesignIntent.model_validate(values)
        result=run_design(intent,out/'design',reuse_history,progress_callback,runtime)
    result.update(mode='llm_parsed_deterministic_execution',real_llm_used=isinstance(client,(LocalChatClient,CompatibleChatClient)),
                  request_output_dir=str(out),extraction=parsed,total_usage=[parsed['usage']] if parsed.get('usage') else [],
                  controller_scope='Local LLM only parses structured requirements; trusted state machine executes real numerical tools',
                  spec_parser='actual local model with the same independent rejection guard evaluated inR2')
    (out/'request_result.json').write_text(json.dumps(result,indent=2,ensure_ascii=False),encoding='utf-8')
    return result
