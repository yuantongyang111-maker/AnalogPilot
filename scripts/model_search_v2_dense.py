"""Audit the preselected best per method at800ppd, deduplicating identical designs."""
import argparse
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import model_search_v2 as study
from analogpilot.datasets.curation import parameter_signature
from analogpilot.simulator import NgspiceSimulator,Conditions
from analogpilot.simulator.reliability import assess_evidence
from analogpilot.verification import DesignSpecification

P=study.P/'dense_audit'


def prepare():
    P.mkdir(exist_ok=False);runs=study.load(study.P/'optimization/results.json')['results'];unique={};selected=[]
    for method in sorted({r['method'] for r in runs}):
        good=[r for r in runs if r['method']==method and r['verified_feasible']]
        winner=min(good,key=lambda r:(r['best_power_mw'],r['seed']))
        path=study.P/'optimization'/f"{method}_seed{winner['seed']}"/'final_verification.json'
        raw=study.load(path);sig=parameter_signature(raw['params'])
        if sig not in unique:unique[sig]={'index':len(unique),'params':raw['params'],'methods':[]}
        unique[sig]['methods'].append(method)
        selected.append({'method':method,'seed':winner['seed'],'raw400':str(path),'raw400_sha256':study.sha(path),'dense_index':unique[sig]['index']})
    study.save(P/'plan.json',{'selected_before_dense_labels':selected,'unique_designs':list(unique.values()),
      'source_sha256':study.sha(Path(__file__)),'source_git_sha':study.git('rev-parse','HEAD').decode().strip(),
      'scope':'Same parameters, same nominal spec. No post-density reselection, no PVT or yield claim.'})


def run():
    plan=study.load(P/'plan.json');assert study.sha(Path(__file__))==plan['source_sha256'];results=[]
    for point in plan['unique_designs']:
        sim=NgspiceSimulator(output_root=P/f"point{point['index']}"/'runs',ac_points_per_decade=800)
        raw=sim.simulate(point['params'],Conditions(),use_cache=False);assessment=assess_evidence(raw,DesignSpecification())
        results.append({'index':point['index'],'methods':point['methods'],'raw':raw,'assessment':assessment})
        study.save(P/'results.json',{'results':results,'new_calls':len(results),'plan_sha256':study.sha(P/'plan.json')})
        print(point['methods'],assessment['category'],raw['metrics'],flush=True)


if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('stage',choices=['prepare','run']);args=ap.parse_args();globals()[args.stage]()
