"""Actual Streamlit frontend/backend validation; no browser screenshot claim."""
import hashlib
import json
from pathlib import Path
import time
from streamlit.testing.v1 import AppTest
from analogpilot.circuits.registry import PROJECT_ROOT as ROOT


def main():
    out=ROOT/'experiments/v1_0/ui_validation'
    out.mkdir(exist_ok=False)
    report={'type':'Streamlit AppTest actual UI/backend, not a browser screenshot',
      'source_sha256':hashlib.sha256((ROOT/'dashboard/app.py').read_bytes()).hexdigest(),
      'workflow_source_sha256':hashlib.sha256((ROOT/'src/analogpilot/agent/llm_workflow.py').read_bytes()).hexdigest(),
      'results':[],'scope':'Three different complete task outcomes; no population completion-rate claim'}
    start=time.perf_counter()
    def save():
        report['wall_s']=time.perf_counter()-start
        (out/'report.json').write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf-8')
    app=AppTest.from_file(str(ROOT/'dashboard/app.py')).run(timeout=60)
    assert not app.exception
    report['tabs']=[t.label for t in app.tabs]
    assert len(report['tabs'])==6
    app.button(key='predict_run').click().run(timeout=60)
    report['prediction']=app.session_state['prediction']
    assert report['prediction']['verified_by_spice'] is False
    app.selectbox(key='controller_mode').set_value('workflow').run()
    app.checkbox[0].uncheck()
    request='寻找增益至少95 dB、带宽至少1 MHz、相位裕度至少63度、功耗不超过0.3 mW的SMC放大器，功耗尽可能低，最多18次真实SPICE仿真。'
    app.text_area(key='design_request').set_value(request)
    app.button(key='workflow_run').click().run(timeout=300)
    first=app.session_state['workflow']
    report['results'].append({'case':'actual_local_parser_fresh_bo','request':request,'result':first,
                             'download_buttons':len(app.get('download_button'))})
    report['exceptions']=[e.message for e in app.exception];save()
    assert not app.exception
    assert first['real_llm_used'] and first['mode']=='llm_parsed_deterministic_execution'
    assert first['result_state']=='VERIFIED_FEASIBLE' and first['real_calls']==18
    assert first['prediction']['status']=='predicted' and len(app.get('download_button'))==2
    trace=json.loads(next(Path(first['output_dir']).glob('optimization_*/trace.json')).read_text(encoding='utf-8'))
    report['fresh_search_evaluations']=len(trace)
    assert len(trace)==16
    # Reuse a historical nominal design but actually verify every declared corner.
    app.selectbox(key='controller_mode').set_value('deterministic').run()
    app.selectbox(key='request_mode').set_value('结构化规格')
    app.checkbox[0].check()
    app.number_input(key='task_total_budget').set_value(18)
    app.multiselect(key='task_pvt').set_value(['TT低压','TT高压','TT高温','SS','FF','SS低压高温','FF高压低温'])
    app.button(key='workflow_run').click().run(timeout=120)
    second=app.session_state['workflow']
    report['results'].append({'case':'nominal_history_eight_real_corners','result':second,
                             'download_buttons':len(app.get('download_button'))})
    save();assert not app.exception
    assert second['real_calls']==8 and second['verified_condition_count']==8
    assert second['result_state'] in ['INVALID_OR_AMBIGUOUS','VERIFIED_INFEASIBLE']
    assert len(app.get('download_button'))==2
    app.checkbox[0].uncheck()
    app.multiselect(key='task_pvt').set_value([])
    app.number_input(key='task_total_budget').set_value(1)
    app.button(key='workflow_run').click().run(timeout=60)
    third=app.session_state['workflow']
    report['results'].append({'case':'insufficient_search_and_final_budget','result':third})
    save();assert not app.exception
    assert third['result_state']=='BUDGET_EXHAUSTED' and third['real_calls']==0
    app.selectbox(key='history_filter').set_value('不达标或歧义').run()
    report['failure_history_view_rendered']=not bool(app.exception)
    app.selectbox(key='request_mode').set_value('自然语言')
    app.text_area(key='design_request').set_value('增益至少-20 dB')
    app.button(key='workflow_run').click().run(timeout=60)
    report['stale_result_cleared']='workflow' not in app.session_state
    report['illegal_request_errors']=[e.value for e in app.error]
    assert report['stale_result_cleared'] and report['illegal_request_errors']
    save()
    print(json.dumps({'outcomes':[r['result']['result_state'] for r in report['results']],
        'real_calls':sum(r['result']['real_calls'] for r in report['results']),
        'fresh_search_evaluations':len(trace),'tabs':len(report['tabs'])},indent=2))


if __name__=='__main__':main()
