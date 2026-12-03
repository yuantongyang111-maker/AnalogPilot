"""Freeze nominal finalists then actually verify dense AC and all eight corners."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import yaml
from analogpilot.agent.schemas import DesignIntent
from analogpilot.agent.tools import ToolExecutor
from analogpilot.circuits.registry import PROJECT_ROOT as ROOT
from analogpilot.simulator import NgspiceSimulator
from analogpilot.simulator.reliability import assess_evidence
from analogpilot.verification import DesignSpecification

P=ROOT/'experiments/v1_0/final_candidates'


def load(p):return json.loads(Path(p).read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,d):Path(p).write_text(json.dumps(d,indent=2,allow_nan=False),encoding='utf-8')


def prepare():
    P.mkdir(exist_ok=False)
    analysis=load(ROOT/'experiments/v1_0/optimization/analysis.json')
    opt=load(ROOT/'experiments/v1_0/optimization/freeze.json')
    plan={'corners':yaml.safe_load((ROOT/'configs/v1_0_pvt_frozen.yaml').read_text(encoding='utf-8')),
       'source_git_sha':subprocess.check_output(['git','-c',f'safe.directory={ROOT.as_posix()}','rev-parse','HEAD']).decode().strip(),
       'pvt_config_sha256':sha(ROOT/'configs/v1_0_pvt_frozen.yaml'),'analysis_sha256':sha(ROOT/'experiments/v1_0/optimization/analysis.json'),'candidates':[]}
    for name in ['easy','medium','hard']:
        candidates=[r for r in analysis['per_seed'] if r['scene']=='cold' and r['spec']==name and r['verified_feasible']]
        selected=min(candidates,key=lambda r:r['best_power_mw'])
        path=Path(selected['path'])/'final_verification.json';record=load(path)
        plan['candidates'].append({'spec':name,'spec_path':opt['specs'][name]['path'],'method':selected['method'],'seed':selected['seed'],
          'nominal_record':str(path),'nominal_record_sha256':sha(path),'params':record['params'],'nominal_metrics':record['metrics']})
    save(P/'plan.json',plan)
    print(json.dumps({'candidates':[(c['spec'],c['method'],c['nominal_metrics']['power_mw']) for c in plan['candidates']],'max_new_calls':27},indent=2))


def run():
    plan=load(P/'plan.json');assert sha(ROOT/'configs/v1_0_pvt_frozen.yaml')==plan['pvt_config_sha256']
    results=[]
    for candidate in plan['candidates']:
        folder=P/candidate['spec']
        if folder.exists():raise FileExistsError('Candidate evidence already exists; inspect before continuation')
        folder.mkdir()
        spec=DesignSpecification(ROOT/candidate['spec_path']);config=spec.config
        assert sha(Path(candidate['nominal_record']))==candidate['nominal_record_sha256']
        dense=NgspiceSimulator(output_root=folder/'dense_runs',ac_points_per_decade=800).simulate(candidate['params'],use_cache=False)
        a=assess_evidence(dense,spec);save(folder/'dense_verification.json',dense)
        constraint=config['constraints']
        intent=DesignIntent(gain_db_min=constraint['gain_db']['min'],ugbw_hz_min=constraint['ugbw_hz']['min'],
          phase_margin_min=constraint['phase_margin_deg']['min'],offset_abs_max_v=constraint['offset_v']['max'],
          power_mw_max=constraint.get('power_mw',{}).get('max'),max_real_calls=8,
          pvt_conditions=plan['corners']['conditions'][1:])
        ex=ToolExecutor(intent,folder/'pvt')
        verified=ex.execute('verify_pvt',{'params':candidate['params']})
        assert verified.get('pvt_status')=='COMPLETE' and ex.real_calls==8
        report=ex.execute('generate_report',verified['next_action']['arguments'])
        result={'candidate':candidate,'dense_reliability':a,'dense_nominal_acceptable':a['category']=='A',
          'pvt_state':verified['result_state'],'condition_states':[r['result_state'] for r in verified['condition_results']],
          'conditions':verified['conditions'],'actual_calls':9,'report':report,
          'scope':'Preselected nominal best, not robust-optimized; no post-PVT reselection or yield claim'}
        results.append(result);save(P/'summary.json',{'results':results,'new_calls':9*len(results)})
        print(candidate['spec'],'800ppd',a['category'],'PVT',result['pvt_state'],result['condition_states'],flush=True)
    assert len(results)==3


if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('stage',choices=['prepare','run']);a=ap.parse_args()
    if a.stage=='prepare':prepare()
    else:run()
