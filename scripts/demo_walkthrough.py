"""One bounded, reproducible UI walkthrough with fresh optimization and SPICE."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import time
from streamlit.testing.v1 import AppTest
from analogpilot.circuits.registry import PROJECT_ROOT as ROOT


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--output',default='experiments/user_walkthrough_v1')
    args=parser.parse_args()
    out=(ROOT/args.output).resolve()
    if not out.is_relative_to(ROOT): raise ValueError('Output must stay in project')
    out.mkdir(parents=True,exist_ok=False)
    request='寻找增益至少80 dB、带宽至少1 MHz、相位裕度至少60度且功耗尽可能低的放大器'
    provenance={'request':request,'search_budget':16,'reuse_history':False,'mode':'deterministic',
        'maximum_spice_calls':18,'source_git_sha':subprocess.check_output(
            ['git','-c',f'safe.directory={ROOT.as_posix()}','-C',str(ROOT),'rev-parse','HEAD'],text=True).strip(),
        'source_sha256':{p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in
            ['dashboard/app.py','src/analogpilot/agent/workflow.py','scripts/demo_walkthrough.py']},
        'type':'Actual Streamlit AppTest button execution; not a browser screenshot or formal comparison'}
    (out/'invocation.json').write_text(json.dumps(provenance,indent=2,ensure_ascii=False),encoding='utf-8')
    started=time.perf_counter()
    app=AppTest.from_file(str(ROOT/'dashboard/app.py')).run(timeout=30)
    assert not app.exception
    app.text_area(key='design_request').set_value(request)
    app.checkbox[0].uncheck()
    app.selectbox[0].set_value(16)
    app.selectbox(key='controller_mode').set_value('deterministic')
    app.button(key='workflow_run').click().run(timeout=150)
    result=app.session_state['workflow']
    saved={'workflow':result,'wall_s':time.perf_counter()-started,
           'exceptions':[e.message for e in app.exception],
           'download_button_count':len(app.get('download_button'))}
    (out/'result.json').write_text(json.dumps(saved,indent=2,ensure_ascii=False),encoding='utf-8')
    assert not app.exception
    assert result['route']=='fresh_optimization' and result['status']=='verified_feasible'
    assert result['real_calls']<=18 and len(app.get('download_button'))==2
    report=json.loads(Path(result['report']['json_path']).read_text(encoding='utf-8'))
    saved['design_report']=report
    (out/'result.json').write_text(json.dumps(saved,indent=2,ensure_ascii=False),encoding='utf-8')
    print(json.dumps({'status':result['status'],'real_calls':result['real_calls'],
         'wall_s':saved['wall_s'],'metrics':result['metrics'],'prediction':result['prediction'],
         'params':report['params'],'output_dir':result['output_dir']},indent=2,ensure_ascii=False))


if __name__=='__main__': main()
