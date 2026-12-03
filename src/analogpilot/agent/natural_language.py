"""Real LLM extraction before numerical execution; preserves user constraints."""
import json
from pathlib import Path
import uuid
from .schemas import DesignIntent
from .spec_extraction import extract_intent
from .llm import run_agent,CompatibleChatClient
from .local import LocalChatClient
from analogpilot.circuits.registry import PROJECT_ROOT


def run_natural_language(request,client,mode='rag_history',budget=8,seed=42,output=None,execution_overrides=None,runtime=None):
    out=Path(output or PROJECT_ROOT/'experiments/natural_language'/uuid.uuid4().hex)
    out.mkdir(parents=True,exist_ok=False)
    extraction=extract_intent(request,client,budget,seed,semantic_guard=True)
    (out/'extraction.json').write_text(json.dumps(extraction,indent=2,ensure_ascii=False),encoding='utf-8')
    if extraction['status']!='parsed':
        result={'status':extraction['status'],'result_state':'NEEDS_CLARIFICATION' if extraction['status']=='needs_clarification' else 'INVALID_REQUEST',
                'real_calls':0,'real_llm_used':isinstance(client,(LocalChatClient,CompatibleChatClient)),'extraction':extraction,'output_dir':str(out),
                'reason':extraction.get('reason',extraction.get('error')),'spec_parser':'actual LLM extraction with independent rejection guard'}
    else:
        values=json.loads(json.dumps(extraction['intent']));overrides=dict(execution_overrides or {})
        if set(overrides)-{'max_real_calls','power_mw_max','optimization_method','pvt_conditions'}:raise ValueError('Unexpected execution override')
        for key in ['max_real_calls','power_mw_max']:
            if overrides.get(key) is not None:
                values[key]=min(values[key],overrides[key]) if values.get(key) is not None else overrides[key]
        if 'optimization_method' in overrides:values['optimization_method']=overrides['optimization_method']
        if 'pvt_conditions' in overrides:
            existing=values.get('pvt_conditions',[])
            values['pvt_conditions']=existing+[p for p in overrides['pvt_conditions'] if p not in existing]
        intent=DesignIntent.model_validate(values)
        result=run_agent(request,client,mode,budget,seed,out/'design',completion_reminders=1,prefetch_rag=True,
                         intent=intent,intent_provenance='actual LLM extraction with independent rejection guard',runtime=runtime)
        result['extraction']=extraction;result['request_output_dir']=str(out)
    result['total_usage']=([extraction['usage']] if extraction.get('usage') else [])+list(result.get('usage') or [])
    result['usage_scope']='total_usage includes actual requirement-extraction and controller responses; failed unreported requests are not assumed free'
    (out/'request_result.json').write_text(json.dumps(result,indent=2,ensure_ascii=False),encoding='utf-8')
    return result
