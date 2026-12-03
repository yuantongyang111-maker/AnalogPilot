import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
import json
from pathlib import Path
import sys
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
import model_search_v2 as study
import model_search_v2_hybrid as hybrid
from analogpilot.optimization.evolution import MatchedWarmSearch

P=study.P/'optimization'


def prepare():
    selected=hybrid.check();P.mkdir(exist_ok=False)
    paths=['src/analogpilot/optimization/evolution.py','scripts/model_search_v2_optimize.py','configs/model_search_v2_frozen.yaml',
          'experiments/model_search_v2/prior.json','experiments/model_search_v2/hybrid_selection.json','configs/spec_v1.yaml']
    methods=['bo_matern','de_matern']+(['de_selected'] if selected['selected']!='matern' else [])
    study.save(P/'freeze.json',{'source_git_sha':study.git('rev-parse','HEAD').decode().strip(),'utc':datetime.now(timezone.utc).isoformat(),
       'input_sha256':{p:study.sha(study.ROOT/p) for p in paths},'methods':methods,'seeds':[200,201,202,203,204],
       'new_calls_per_run':4,'jobs':len(methods)*5,'warm_prior_records':295,'target_variants':selected['target_variants'],
       'new_test_labels_not_used_by_optimizer':True,'paired_model_and_search_ablation':True})


def run():
    freeze=study.load(P/'freeze.json')
    for p,h in freeze['input_sha256'].items():assert study.sha(study.ROOT/p)==h
    prior=study.load(study.P/'prior.json')
    def job(pair):
        method,seed=pair;folder=P/f'{method}_seed{seed}'
        return MatchedWarmSearch(method,prior,seed,folder,freeze['target_variants']).run()
    jobs=[(m,s) for s in freeze['seeds'] for m in freeze['methods']]
    with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(job,jobs))
    study.save(P/'results.json',{'results':results,'actual_calls':sum(r['real_calls'] for r in results),
       'all_failures_retained':True,'freeze_sha256':study.sha(P/'freeze.json')})
    print(json.dumps({'runs':len(results),'calls':sum(r['real_calls'] for r in results)},indent=2))


if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('stage',choices=['prepare','run']);a=ap.parse_args();globals()[a.stage]()
