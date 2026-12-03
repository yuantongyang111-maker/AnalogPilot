"""Bounded AppTest of both default workflow and real local GPU Agent entry."""
import json
from pathlib import Path
from streamlit.testing.v1 import AppTest
from analogpilot.circuits.registry import PROJECT_ROOT as ROOT


def main():
    out=ROOT/'experiments/final_demo_validation_v1'
    out.mkdir(exist_ok=False)
    report={'type':'Streamlit AppTest; no browser screenshot',
            'budget':'2 button executions, each <=10 new SPICE calls; one real local-model task',
            'results':[]}
    app=AppTest.from_file(str(ROOT/'dashboard/app.py')).run(timeout=30)
    assert not app.exception
    app.selectbox[0].set_value(8).run()
    for mode in ('deterministic','rag_history'):
        app.selectbox(key='controller_mode').set_value(mode).run()
        app.button(key='workflow_run').click().run(timeout=240)
        result=app.session_state['workflow']
        exceptions=[e.message for e in app.exception]
        report['results'].append({'mode':mode,'exceptions':exceptions,'result':result})
        (out/'report.json').write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf-8')
        assert not exceptions,exceptions
        assert result['real_llm_used']==(mode!='deterministic')
        assert result['status']=='verified_feasible',result['status']
        path=Path(result['report']['json_path'])
        assert path.exists() and Path(result['report']['report_path']).exists()
        assert app.get('download_button')
    print(json.dumps({'modes_tested':len(report['results']),
          'real_calls':sum(r['result']['real_calls'] for r in report['results']),
          'statuses':[r['result']['status'] for r in report['results']]},indent=2))


if __name__=='__main__': main()
