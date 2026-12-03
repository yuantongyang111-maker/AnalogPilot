"""Validate installed wheel, assets, actual design CLI and a local HTTP server."""
import json
import argparse
import hashlib
import os
from pathlib import Path
import socket
import subprocess
import time
import urllib.request

ROOT=Path(__file__).resolve().parents[1]


def main():
    parser=argparse.ArgumentParser(); parser.add_argument('--output',default='experiments/final_product_v1/clean_install'); args=parser.parse_args()
    out=(ROOT/args.output).resolve()
    if not out.is_relative_to(ROOT): raise ValueError('Output must stay within project')
    out.mkdir(exist_ok=False)
    python=ROOT.parent/'tools/product_clean_py312/python.exe'
    env=dict(os.environ,PYTHONUTF8='1',PYTHONDONTWRITEBYTECODE='1',ANALOGPILOT_PROJECT_ROOT=str(ROOT))
    env.pop('PYTHONPATH',None)
    def run(args,name):
        r=subprocess.run([str(python),*args],cwd=ROOT,env=env,capture_output=True,text=True,encoding='utf-8',timeout=120)
        (out/(name+'_stdout.txt')).write_text(r.stdout,encoding='utf-8')
        (out/(name+'_stderr.txt')).write_text(r.stderr,encoding='utf-8')
        r.check_returncode()
        return r.stdout
    modules=['circuits.registry','simulator.ngspice','simulator.reliability','agent.tools','agent.workflow','agent.llm','rag.retrieval','cli']
    code="import json,sys,analogpilot,sklearn,streamlit,importlib,hashlib,pathlib; from analogpilot.circuits.registry import PROJECT_ROOT; modules="+repr(modules)+"; hashes={m:hashlib.sha256(pathlib.Path(importlib.import_module('analogpilot.'+m).__file__).read_bytes()).hexdigest() for m in modules}; print(json.dumps({'module_sha256':hashes,'package_file':analogpilot.__file__,'version':analogpilot.__version__,'executable':sys.executable,'paths':sys.path,'project_root':str(PROJECT_ROOT),'sklearn':sklearn.__version__,'streamlit':streamlit.__version__}))"
    info=json.loads(run(['-c',code],'import'))
    assert 'product_clean_py312' in info['package_file'] and info['version']=='0.2.0'
    assert not any('tools\\python312\\Lib' in p or p.replace('\\','/').endswith('AnalogPilot/src') for p in info['paths'])
    assert all(hashlib.sha256((ROOT/'src/analogpilot'/Path(m.replace('.','/')).with_suffix('.py')).read_bytes()).hexdigest()==h for m,h in info['module_sha256'].items())
    result=json.loads(run(['-m','analogpilot','design','--intent','configs/product_demo_intent.yaml',
         '--max-real-calls','2','--output',str(out/'design')],'design'))
    assert result['result_state']=='VERIFIED_FEASIBLE' and result['real_calls']==1
    assert result['prediction']['status']=='predicted' and result['risk']['risk_known'] is False
    with socket.socket() as s:
        s.bind(('127.0.0.1',0)); port=s.getsockname()[1]
    log=(out/'server_stdout.txt').open('w',encoding='utf-8')
    process=subprocess.Popen([str(python),'-m','streamlit','run',str(ROOT/'dashboard/app.py'),
        '--server.address','127.0.0.1','--server.port',str(port),'--server.headless','true',
        '--browser.gatherUsageStats','false'],cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT,
        creationflags=0x08000000 if os.name=='nt' else 0)
    healthy=False; start=time.perf_counter()
    try:
        while time.perf_counter()-start<30 and process.poll() is None:
            try:
                with urllib.request.urlopen(f'http://127.0.0.1:{port}/_stcore/health',timeout=1) as r:
                    healthy=r.read().decode().strip()=='ok'
                if healthy: break
            except (OSError,TimeoutError): pass
            time.sleep(.2)
    finally:
        process.terminate()
        try: process.wait(timeout=10)
        except subprocess.TimeoutExpired: process.kill(); process.wait(timeout=10)
        log.close()
    report={'imports':info,'design_state':result['result_state'],'real_calls':result['real_calls'],
       'design_report':result['report'],'http_health_passed':healthy,'server_port':port,
       'server_process_closed':process.poll() is not None,
       'scope':'Fresh dependency runtime and installed wheel; main AppTest separately validates6pages. No Docker/remoteCI claim.'}
    (out/'report.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    assert healthy
    print(json.dumps({'version':info['version'],'real_calls':result['real_calls'],'http_health_passed':healthy},indent=2))


if __name__=='__main__': main()
