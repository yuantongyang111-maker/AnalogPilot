"""Exercise an installed v1 wheel in the existing isolated dependency runtime.

The clean dependency installation belongs to0.2 provenance. This script upgrades
only our wheel and never claims another fresh dependency download or container.
"""
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import time
import urllib.request
import zipfile

ROOT=Path(__file__).resolve().parents[1]


def main():
    out=ROOT/'experiments/v1_0/independent_install';out.mkdir(exist_ok=False)
    python=ROOT.parent/'tools/product_clean_py312/python.exe'
    env=dict(os.environ,PYTHONUTF8='1',PYTHONDONTWRITEBYTECODE='1',ANALOGPILOT_PROJECT_ROOT=str(ROOT))
    env.pop('PYTHONPATH',None)
    def run(args,name,timeout=180):
        r=subprocess.run([str(python),*args],cwd=ROOT,env=env,capture_output=True,text=True,encoding='utf-8',timeout=timeout)
        (out/(name+'_stdout.txt')).write_text(r.stdout,encoding='utf-8');(out/(name+'_stderr.txt')).write_text(r.stderr,encoding='utf-8')
        r.check_returncode();return r.stdout
    def value(s):return json.loads(s[s.find('{'):])
    code="""import json,sys,analogpilot,importlib,pathlib,hashlib
root=pathlib.Path(analogpilot.__file__).parent
print(json.dumps({'package_file':analogpilot.__file__,'version':analogpilot.__version__,'executable':sys.executable,'paths':sys.path,
 'module_sha256':{p.relative_to(root).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in root.rglob('*.py')}}))"""
    info=value(run(['-c',code],'imports'))
    assert info['version']=='1.0.0' and 'product_clean_py312' in info['package_file']
    assert not any('tools\\python312\\Lib' in p or p.replace('\\','/').endswith('AnalogPilot/src') for p in info['paths'])
    wheel=next((ROOT/'experiments/v1_0/release_wheel').glob('analogpilot-1.0.0-*.whl'))
    with zipfile.ZipFile(wheel) as z:
        wheel_hashes={n[len('analogpilot/'):]:hashlib.sha256(z.read(n)).hexdigest() for n in z.namelist() if n.startswith('analogpilot/') and n.endswith('.py')}
    assert wheel_hashes==info['module_sha256']
    assert all(hashlib.sha256((ROOT/'src/analogpilot'/p).read_bytes()).hexdigest()==h for p,h in wheel_hashes.items())
    # One exact-protocol reproduction fit, not a new selected model or holdout.
    code="""import json,pickle,time,hashlib
from pathlib import Path
import numpy as np
from analogpilot.surrogate import PerformanceSurrogate,TARGETS
from analogpilot.optimization.search import SizingDomain
from analogpilot.agent.schemas import DesignIntent
from analogpilot.agent.tools import ToolExecutor
root=Path.cwd();d=SizingDomain()
rows=json.loads((root/'datasets/v1_0/training_256.json').read_text())
test=json.loads((root/'datasets/v1_0/test/selected.json').read_text());test=[r for r in test if r['status']=='ok']
x=np.array([d.encode(r['params']) for r in rows]);y=np.array([[r['metrics'][t] for t in TARGETS] for r in rows])
tx=np.array([d.encode(r['params']) for r in test]);model=PerformanceSurrogate('gp',0).fit(x,y)
path=root/'experiments/v1_0/surrogate/gp_n256_seed0/model.pkl'
with path.open('rb') as f:frozen=pickle.load(f)['model']
delta=float(np.max(np.abs(model.predict(tx)-frozen.predict(tx))))
assert np.allclose(model.predict(tx),frozen.predict(tx),rtol=1e-10,atol=1e-10)
prediction=ToolExecutor(DesignIntent()).execute('predict_performance',{'params':{'I_Ib':3e-5}})
assert prediction['status']=='predicted' and prediction['verified_by_spice'] is False
print(json.dumps({'training_n':len(rows),'reproduction_fit_n':1,'fit_s':model.fit_s,'max_abs_prediction_delta':delta,
 'frozen_artifact_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'default_prediction':prediction,
 'scope':'Exact seed0/data/hyperparameter replay, no model reselection, test already evaluated'}))"""
    models=value(run(['-c',code],'models'))
    point=value(run(['-m','analogpilot','simulate','--no-cache','--set','I_Ib=0.00003'],'single_spice'))
    assert point['status']=='ok'
    optimized=value(run(['-m','analogpilot','optimize','--budget','8','--seed','202','--output',str(out/'optimization')],'optimization'))
    assert optimized['verified_feasible'] and optimized['real_simulation_calls']==9
    request='设计SMC放大器，增益至少93 dB、带宽至少1.3 MHz、相位裕度至少61度、功耗不超过0.4 mW，功耗尽可能低，最多2次真实SPICE。'
    agent=value(run(['-m','analogpilot','assist',request,'--local-python',r'F:\anaconda3\envs\new2\python.exe',
       '--mode','workflow','--budget','8','--max-real-calls','2','--output',str(out/'assistant')],'assistant'))
    assert agent['real_llm_used'] and agent['result_state']=='VERIFIED_FEASIBLE' and agent['real_calls']==1
    with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
    log=(out/'server_stdout.txt').open('w',encoding='utf-8')
    process=subprocess.Popen([str(python),'-m','streamlit','run',str(ROOT/'dashboard/app.py'),
      '--server.address','127.0.0.1','--server.port',str(port),'--server.headless','true',
      '--browser.gatherUsageStats','false'],cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT,
      creationflags=0x08000000 if os.name=='nt' else 0)
    healthy=False;start=time.perf_counter()
    try:
        while time.perf_counter()-start<30 and process.poll() is None:
            try:
                with urllib.request.urlopen(f'http://127.0.0.1:{port}/_stcore/health',timeout=1) as r:healthy=r.read().decode().strip()=='ok'
                if healthy:break
            except (OSError,TimeoutError):pass
            time.sleep(.2)
    finally:
        process.terminate()
        try:process.wait(timeout=10)
        except subprocess.TimeoutExpired:process.kill();process.wait(timeout=10)
        log.close()
    report={'version':info['version'],'imports':info,'wheel_sha256':hashlib.sha256(wheel.read_bytes()).hexdigest(),
      'all_installed_modules_match_wheel_and_checkout':True,'models':models,'single_spice':point,
      'optimization':optimized,'agent':agent,'http_health_passed':healthy,'server_closed':process.poll() is not None,
      'source_ui_sha256':hashlib.sha256((ROOT/'dashboard/app.py').read_bytes()).hexdigest(),
      'real_calls':1+optimized['real_simulation_calls']+agent['real_calls'],
      'scope':'Installed v1 wheel in a pre-existing isolated dependency environment; no source-path fallback. Local7B worker uses its documented separate CUDA runtime. Docker/remoteCI NOT_RUN.'}
    (out/'report.json').write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf-8')
    assert healthy
    print(json.dumps({'version':info['version'],'real_calls':report['real_calls'],'http_health_passed':healthy,
                      'reproduction_fit_n':1},indent=2))


if __name__=='__main__':main()
