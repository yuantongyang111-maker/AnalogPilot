"""Bounded GP learning curve from existing real data; test labels never evaluated."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time

os.environ.setdefault('OMP_NUM_THREADS','1')
os.environ.setdefault('OPENBLAS_NUM_THREADS','1')
import numpy as np
import sklearn
import yaml
from analogpilot.surrogate import PerformanceSurrogate,TARGETS
from analogpilot.circuits.registry import PROJECT_ROOT as ROOT


def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()


def plot(out):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    report=json.loads((out/'summary.json').read_text(encoding='utf-8'))
    fig,ax=plt.subplots(figsize=(6,4))
    for seed in report['config']['seeds']:
        rows=[r for r in report['fits'] if r['seed']==seed]
        ax.plot([r['train_n'] for r in rows],[r['validation_mean_nrmse'] for r in rows],
                'o-',alpha=.45,label=str(seed))
    ax.set(xlabel='Accepted training designs',ylabel='Validation mean normalized RMSE',
           title='GP: nested subsets; fixed 8-design validation set')
    ax.grid(alpha=.2)
    ax.legend(title='Subset seed',fontsize=8)
    fig.tight_layout()
    fig.savefig(out/'learning_curve.png',dpi=170)
    plt.close(fig)


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--output',default='experiments/learning_curve_v1')
    ap.add_argument('--plot-only',action='store_true')
    args=ap.parse_args()
    out=ROOT/args.output
    if args.plot_only:
        plot(out)
        return
    config_path=ROOT/'configs/learning_curve_frozen.yaml'
    config=yaml.safe_load(config_path.read_text(encoding='utf-8'))
    data_dir=ROOT/config['dataset']
    qa=json.loads((data_dir/'qa.json').read_text(encoding='utf-8'))
    if not qa['training_allowed']: raise ValueError('Dataset QA gate failed')
    splits=json.loads((data_dir/'splits.json').read_text(encoding='utf-8'))
    groups={key:set(ids) for key,ids in splits.items()}
    if any(groups[a]&groups[b] for a,b in [('train','validation'),('train','test'),('validation','test')]):
        raise ValueError('Split leakage')
    records=[json.loads(line) for line in (data_dir/'records.jsonl').read_text(encoding='utf-8').splitlines()]
    # Filter before constructing any target arrays. No test-set metric is computed.
    good=[r for r in records if r['status']=='ok' and r['design_id'] in groups['train']|groups['validation']]
    if any(r['adapter']!='single_condition_v3_400ppd' for r in good):
        raise ValueError('Wrong measurement protocol')
    train=[r for r in good if r['design_id'] in groups['train']]
    validation=[r for r in good if r['design_id'] in groups['validation']]
    if len(train)!=35 or len(validation)!=8: raise ValueError('Frozen split changed')
    domain=train[0]['domain_config']['active_variables']
    def arrays(rows):
        return (np.array([[(r['params'][k]-lo)/(hi-lo) for k,(lo,hi) in domain.items()] for r in rows]),
                np.array([[r['metrics'][k] for k in TARGETS] for r in rows]))
    x,y=arrays(train)
    vx,vy=arrays(validation)
    scale=np.maximum(y.std(axis=0),1e-8)
    if len(config['sizes'])*len(config['seeds'])>config['max_fits']: raise ValueError('Fit budget exceeded')
    out.mkdir(parents=True,exist_ok=False)
    git_sha=subprocess.check_output(['git','-c',f'safe.directory={ROOT.as_posix()}',
                                    '-C',str(ROOT),'rev-parse','HEAD'],text=True).strip()
    report={'config':config,'config_sha256':sha(config_path),'data_sha256':sha(data_dir/'records.jsonl'),
            'source_git_sha':git_sha,'script_sha256':sha(Path(__file__)),
            'model_source_sha256':sha(ROOT/'src/analogpilot/surrogate/models.py'),
            'sklearn':sklearn.__version__,'numpy':np.__version__,
            'normalization_std':dict(zip(TARGETS,scale.tolist())),
            'validation_ids':[r['design_id'] for r in validation],
            'test_evaluated':False,'new_spice_calls':0,'fits':[],'status':'running'}
    started=time.perf_counter()
    def save():
        report['wall_s']=time.perf_counter()-started
        (out/'summary.json').write_text(json.dumps(report,indent=2,allow_nan=False),encoding='utf-8')
    save()
    for seed in config['seeds']:
        order=np.random.default_rng(seed).permutation(len(train))
        for size in config['sizes']:
            if time.perf_counter()-started>config['max_wall_seconds']:
                report['status']='stopped_at_wall_budget'
                save()
                return
            chosen=order[:size]
            model=PerformanceSurrogate('gp',seed).fit(x[chosen],y[chosen])
            prediction=model.predict(vx)
            rmse=np.sqrt(np.mean((prediction-vy)**2,axis=0))
            report['fits'].append({'seed':seed,'train_n':size,
                'train_ids':[train[i]['design_id'] for i in chosen],
                'validation_mean_nrmse':float(np.mean(rmse/scale)),
                'validation_rmse':dict(zip(TARGETS,rmse.tolist())),
                'validation_true':vy.tolist(),'validation_prediction':prediction.tolist(),
                'fit_s':model.fit_s,'warnings':model.fit_warnings})
            save()
    report['status']='complete'
    report['fit_s_sum']=sum(r['fit_s'] for r in report['fits'])
    report['by_size']={str(size):{'mean':float(np.mean(values)),
                                 'std':float(np.std(values,ddof=1))}
                      for size in config['sizes']
                      for values in [[r['validation_mean_nrmse'] for r in report['fits'] if r['train_n']==size]]}
    save()
    print(json.dumps({'status':report['status'],'wall_s':report['wall_s'],
                      'fit_s_sum':report['fit_s_sum'],'by_size':report['by_size']},indent=2))


if __name__=='__main__': main()
