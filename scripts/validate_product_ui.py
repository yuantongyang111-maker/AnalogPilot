"""Current six-page AppTest, including fresh optimization and stale-result rejection."""
import hashlib
import argparse
import json
from pathlib import Path
import time
from streamlit.testing.v1 import AppTest
from analogpilot.circuits.registry import PROJECT_ROOT as ROOT


def main():
    parser=argparse.ArgumentParser(); parser.add_argument('--output',default='experiments/final_product_v1/ui_validation'); args=parser.parse_args()
    out=(ROOT/args.output).resolve()
    if not out.is_relative_to(ROOT): raise ValueError('Output must remain in project')
    out.mkdir(exist_ok=False)
    report={'type':'Streamlit AppTest actual backend; not a browser screenshot',
            'source_sha256':hashlib.sha256((ROOT/'dashboard/app.py').read_bytes()).hexdigest(),
            'maximum_real_calls':18,'results':[]}
    start=time.perf_counter()
    def save():
        report['wall_s']=time.perf_counter()-start
        (out/'report.json').write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf-8')
    app=AppTest.from_file(str(ROOT/'dashboard/app.py')).run(timeout=30)
    assert not app.exception
    report['tabs']=[t.label for t in app.tabs]
    assert len(app.tabs)==6
    app.selectbox(key='prediction_interval').set_value('joint_conformal')
    app.button(key='predict_run').click().run(timeout=30)
    assert not app.exception
    report['prediction']=app.session_state['prediction']
    report['risk']=app.session_state['prediction_risk']
    assert report['prediction']['verified_by_spice'] is False
    assert report['risk']['risk_known'] is False
    app.checkbox[0].uncheck()
    app.button(key='workflow_run').click().run(timeout=180)
    result=app.session_state['workflow']
    report['results'].append(result)
    report['exceptions']=[e.message for e in app.exception]
    report['download_buttons']=len(app.get('download_button'))
    save()
    assert not app.exception
    assert result['route']=='fresh_optimization' and result['result_state']=='VERIFIED_FEASIBLE'
    assert result['real_calls']==18 and report['download_buttons']==2
    app.text_area(key='design_request').set_value('增益至少-20 dB')
    app.button(key='workflow_run').click().run(timeout=30)
    assert not app.exception
    report['illegal_request_errors']=[e.value for e in app.error]
    report['stale_result_cleared']='workflow' not in app.session_state
    assert report['illegal_request_errors'] and report['stale_result_cleared']
    save()
    print(json.dumps({'tabs':len(report['tabs']),'real_calls':result['real_calls'],
          'status':result['result_state'],'downloads':report['download_buttons'],
          'stale_result_cleared':report['stale_result_cleared']},indent=2))


if __name__=='__main__': main()
