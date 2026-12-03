from datetime import datetime,timezone
import json
from .parsing import parse_request
from .tools import ToolExecutor
from .schemas import DesignIntent
from dataclasses import asdict


def run_design(intent,output=None,reuse_history=True,progress_callback=None,runtime=None,event_callback=None,cancellation_check=None):
    intent=intent if isinstance(intent,DesignIntent) else DesignIntent.model_validate(intent)
    controls={}
    if event_callback is not None:controls['event_callback']=event_callback
    if cancellation_check is not None:controls['cancellation_check']=cancellation_check
    executor=ToolExecutor(intent,output,progress_callback=progress_callback,runtime=runtime,**controls)
    states=[]
    def state(name):
        states.append({'state':name,'time_utc':datetime.now(timezone.utc).isoformat()})
        (executor.out/'state.json').write_text(json.dumps(states,indent=2), encoding='utf-8')
    state('parsed')
    executor.execute('get_circuit_spec',{'circuit':intent.circuit})
    planned=[asdict(executor.condition)]
    for p in intent.pvt_conditions:
        if p.model_dump() not in planned: planned.append(p.model_dump())
    state('retrieving')
    retrieved=executor.execute('retrieve_design_knowledge',{'query':'SMC 电路设计约束和真实仿真验证','include_history':reuse_history})
    history=retrieved.get('verified_history',[])
    route='history_reuse' if history else 'fresh_optimization'
    enough_final_budget=len(planned)<=executor.max_real_calls
    budget=min(intent.budget,executor.max_real_calls-len(planned)-1)
    if not enough_final_budget or (not history and budget<8):
        result={'status':'budget_exhausted','result_state':'BUDGET_EXHAUSTED','route':route,'real_calls':0,
                'error':'Budget cannot cover minimum search and all predeclared final conditions'}
        result.update(intent=intent.model_dump(),output_dir=str(executor.out),max_real_calls=executor.max_real_calls,
                      mode='deterministic_workflow',real_llm_used=False,tokens=None)
        (executor.out/'workflow_result.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
        return result
    if history:
        params=history[0]['params']
    else:
        state('optimizing')
        optimized=executor.execute('optimize_design',{'method':intent.optimization_method,'budget':budget})
        params=optimized.get('params')
    if not params:
        state('no_feasible_design')
        failed=optimized.get('status')=='error'
        exhausted=not failed or optimized.get('error_type')=='BudgetExhausted' or 'budget' in optimized.get('error','').lower()
        result={'status':'no_feasible_design' if not failed else 'failed_optimization',
                'result_state':'BUDGET_EXHAUSTED' if exhausted else 'SIMULATION_FAILED','route':route,'real_calls':executor.real_calls,
                'error':optimized.get('error','Search budget exhausted without a feasible design')}
    else:
        executor.execute('validate_design',{'params':params})
        prediction=executor.execute('predict_performance',{'params':params})
        risk=executor.execute('assess_simulation_risk',{'params':params})
        state('verifying')
        verifications=[]
        for condition in planned:
            verified=executor.execute('verify_design',{'params':params,'conditions':condition})
            if not verified.get('verification_id'): break
            verifications.append(verified)
        if len(verifications)==len(planned):
            report=executor.execute('generate_report',{'verification_id':verifications[0]['verification_id'],
                      'verification_ids':[r['verification_id'] for r in verifications[1:]]})
            state('completed' if report['status']=='verified_feasible' else 'failed_verification')
            result={'status':report['status'],'result_state':report.get('result_state','SIMULATION_FAILED'),
                    'route':route,'prediction':prediction,'risk':risk,'report':report,
                    'metrics':verifications[0]['metrics'],'real_calls':executor.real_calls,
                    'prediction_fallback_used':prediction.get('status')!='predicted','verified_condition_count':len(verifications)}
        else:
            state('failed_verification')
            result={'status':'failed_verification','result_state':'BUDGET_EXHAUSTED' if executor.real_calls>=executor.max_real_calls else 'SIMULATION_FAILED',
                    'error':verified,'real_calls':executor.real_calls}
    result.update(mode='deterministic_workflow',real_llm_used=False,tokens=None,
                  intent=intent.model_dump(),max_real_calls=executor.max_real_calls,output_dir=str(executor.out))
    (executor.out/'workflow_result.json').write_text(json.dumps(result,indent=2,ensure_ascii=False), encoding='utf-8')
    return result


def run_workflow(request,budget=16,seed=42,reuse_history=True,output=None,progress_callback=None,runtime=None):
    intent,defaults=parse_request(request,budget,seed)
    result=run_design(intent,output,reuse_history,progress_callback,runtime)
    result['defaulted_fields']=defaults
    from pathlib import Path
    (Path(result['output_dir'])/'workflow_result.json').write_text(json.dumps(result,indent=2,ensure_ascii=False),encoding='utf-8')
    return result
