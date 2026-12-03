"""AppTest and scripted-controller regression; both use real SPICE, neither is an LLM score."""
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from streamlit.testing.v1 import AppTest
from analogpilot.agent.llm import run_agent
from analogpilot.circuits.registry import PROJECT_ROOT
from evaluate_workflows import CASES,ScriptedProtocolClient


def main():
    out=PROJECT_ROOT/'experiments/demo_validation_v3'
    out.mkdir(exist_ok=False)
    app=AppTest.from_file(str(PROJECT_ROOT/'dashboard/app.py')).run(timeout=30)
    assert not app.exception,[e.message for e in app.exception]
    app.button(key='workflow_run').click().run(timeout=90)
    assert not app.exception,[e.message for e in app.exception]
    workflow=app.session_state['workflow']
    assert workflow['status']=='verified_feasible'
    protocol=run_agent(CASES[0],ScriptedProtocolClient(),output=out/'scripted_utf8_protocol')
    assert protocol['status']=='verified_feasible' and protocol['real_llm_used'] is False
    conversation=json.loads((out/'scripted_utf8_protocol/conversation.json').read_text(encoding='utf-8'))
    report={'app_exceptions':0,'app_workflow':workflow,'scripted_protocol':protocol,
            'conversation_messages':len(conversation),'real_calls':workflow['real_calls']+protocol['real_calls'],
            'evaluation_type':'current Streamlit + real ngspice and scripted tool protocol; no real LLM'}
    (out/'report.json').write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf-8')
    print(json.dumps({'app_status':workflow['status'],'scripted_status':protocol['status'],
                       'real_calls':report['real_calls'],'real_llm_used':False},indent=2))


if __name__=='__main__': main()
