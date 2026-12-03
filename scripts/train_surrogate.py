"""Reproducible small-data model benchmark. Never trains on failed/ambiguous rows."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import pickle
import platform
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
os.environ.setdefault('OMP_NUM_THREADS','1')
os.environ.setdefault('OPENBLAS_NUM_THREADS','1')
import numpy as np
import sklearn
from sklearn.metrics import mean_absolute_error,mean_squared_error,r2_score
from analogpilot.surrogate import PerformanceSurrogate,TARGETS
from analogpilot.verification import DesignSpecification


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dataset',default='datasets/pilot64_mvp_v3')
    ap.add_argument('--output-root',default='experiments/surrogate_v3')
    ap.add_argument('--models',default='gp,xgboost,mlp')
    ap.add_argument('--seeds',default='0,1,2,3,4')
    args = ap.parse_args()
    data_dir = ROOT/args.dataset
    native_v1=(data_dir/'training_256.json').exists()
    qa = json.loads((data_dir/('qa_final.json' if native_v1 else 'qa.json')).read_text( encoding='utf-8'))
    if not qa['training_allowed']:
        raise RuntimeError('Dataset QA does not allow training')
    if native_v1:
        inputs={'train':data_dir/'training_256.json','validation':data_dir/'validation/selected.json','test':data_dir/'test/selected.json'}
        groups={k:json.loads(p.read_text(encoding='utf-8')) for k,p in inputs.items()}
        from analogpilot.datasets.curation import assert_disjoint_roles
        assert_disjoint_roles(groups)
        records=[r for group in groups.values() for r in group]
        splits={k:[r['design_id'] for r in rr] for k,rr in groups.items()}
        data_sha256=hashlib.sha256(b''.join(p.read_bytes() for p in inputs.values())).hexdigest()
    else:
        records = [json.loads(line) for line in (data_dir/'records.jsonl').read_text( encoding='utf-8').splitlines()]
        splits = json.loads((data_dir/'splits.json').read_text( encoding='utf-8'))
        data_sha256=hashlib.sha256((data_dir/'records.jsonl').read_bytes()).hexdigest()
    good = [r for r in records if r['status']=='ok']
    domain = good[0]['domain_config']['active_variables']
    names = list(domain)
    def xrow(r):
        return [(r['params'][k]-domain[k][0])/(domain[k][1]-domain[k][0]) for k in names]
    data = {}
    for split,ids in splits.items():
        subset = [r for r in good if r['design_id'] in ids]
        data[split]=(np.array([xrow(r) for r in subset]),
                     np.array([[r['metrics'][k] for k in TARGETS] for r in subset]),subset)
    design_spec = DesignSpecification()
    test_x,test_y,test_rows = data['test']
    val_x,val_y,_ = data['validation']
    train_x,train_y,_ = data['train']
    for kind in args.models.split(','):
        for seed in map(int,args.seeds.split(',')):
            out = ROOT/args.output_root/f'{kind}_seed{seed}'
            if out.exists():
                raise RuntimeError(f'Refusing to overwrite {out}')
            out.mkdir(parents=True)
            model = PerformanceSurrogate(kind,seed).fit(train_x,train_y,val_x,val_y)
            prediction = model.predict(test_x)
            val_pred = model.predict(val_x)
            repeats = 200
            model.predict(test_x[:1])
            start = time.perf_counter()
            for _ in range(repeats):
                model.predict(test_x[:1])
            prediction_s = (time.perf_counter()-start)/repeats
            scores = {k:{'mae':float(mean_absolute_error(test_y[:,i],prediction[:,i])),
                         'rmse':float(np.sqrt(mean_squared_error(test_y[:,i],prediction[:,i]))),
                         'r2':float(r2_score(test_y[:,i],prediction[:,i]))} for i,k in enumerate(TARGETS)}
            pred_feasible=np.array([all(design_spec.check_metrics(dict(zip(TARGETS,row))).values()) for row in prediction])
            true_feasible=np.array([design_spec.is_feasible(row) for row in test_rows])
            false_pass=int(np.sum(pred_feasible & ~true_feasible))
            validation_nrmse=float(np.mean(np.sqrt(np.mean((val_pred-val_y)**2,axis=0))/
                                             np.maximum(train_y.std(axis=0),1e-8)))
            report={'kind':kind,'seed':seed,'features':names,'targets':TARGETS,
                    'measurement_protocol':good[0]['adapter'],'ac_points_per_decade':good[0].get('ac_points_per_decade',40),
                    'train_n':len(train_x),'validation_n':len(val_x),'test_n':len(test_x),
                    'scores':scores,'validation_mean_nrmse':validation_nrmse,
                    'fit_s':model.fit_s,'single_prediction_s':prediction_s,
                    'spice_median_s':float(np.median([r['elapsed_s'] for r in good])),
                    'inference_only_speed_ratio':float(np.median([r['elapsed_s'] for r in good])/prediction_s),
                    'optimization_speed_ratio':None,'predicted_feasible_n':int(pred_feasible.sum()),
                    'false_pass_n':false_pass,'false_pass_rate_among_predicted':false_pass/int(pred_feasible.sum()) if pred_feasible.any() else None,
                    'true_feasible_n':int(true_feasible.sum()),'fit_warnings':model.fit_warnings,
                    'python':sys.version,'sklearn':sklearn.__version__,'platform':platform.platform(),
                    'data_sha256':data_sha256,
                    'spec_sha256':hashlib.sha256(design_spec.path.read_bytes()).hexdigest(),
                    'selection_rule':'compare validation_mean_nrmse; test never used for tuning'}
            if kind=='gp':
                _,lo,hi=model.predict(test_x,return_interval=True)
                report['nominal_95_interval_coverage']={k:float(np.mean((test_y[:,i]>=lo[:,i]) &
                                                           (test_y[:,i]<=hi[:,i]))) for i,k in enumerate(TARGETS)}
            if kind=='mlp':
                report['best_epoch']=model.best_epoch
            (out/'report.json').write_text(json.dumps(report,indent=2,allow_nan=False), encoding='utf-8')
            (out/'predictions.json').write_text(json.dumps({'design_ids':[r['design_id'] for r in test_rows],
                                                          'true':test_y.tolist(),'predicted':prediction.tolist()},indent=2), encoding='utf-8')
            with (out/'model.pkl').open('wb') as stream:
                pickle.dump({'model':model,'features':names,'domain':domain,'runtime':report['python'],
                             'measurement_protocol':good[0]['adapter'],
                             'sklearn':sklearn.__version__},stream)
            print(json.dumps({k:report[k] for k in ('kind','seed','fit_s','validation_mean_nrmse','false_pass_n')},indent=2),flush=True)


if __name__=='__main__':
    main()
