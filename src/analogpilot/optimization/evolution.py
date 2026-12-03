"""Matched warm-start comparison: cEI versus surrogate-assisted differential evolution.

DE minimizes predicted power with a deterministic constraint penalty. It does
not use expected improvement or an acquisition function renamed as evolution.
Every accepted incumbent and final result comes from actual SPICE.
"""
from collections import Counter
import hashlib
import json
from pathlib import Path
import time
import numpy as np
from scipy.optimize import differential_evolution
from scipy.stats import qmc
from analogpilot.circuits.registry import PROJECT_ROOT
from analogpilot.datasets.curation import parameter_signature
from analogpilot.simulator import NgspiceSimulator,Conditions
from analogpilot.simulator.reliability import assess_evidence
from analogpilot.surrogate import PerformanceSurrogate,TARGETS
from analogpilot.surrogate.targetwise import TargetwiseSurrogate
from analogpilot.verification import DesignSpecification
from .search import SizingDomain,constrained_log_ei


def penalized_prediction(prediction,specification,scales):
    prediction=np.asarray(prediction,dtype=float)
    score=np.log10(np.maximum(prediction[:,3],1e-12));violation=np.zeros(len(prediction))
    for target,bounds in specification.config['constraints'].items():
        j=TARGETS.index(target)
        for side,value in bounds.items():
            delta=value-prediction[:,j] if side=='min' else prediction[:,j]-value
            violation+=np.maximum(delta/scales[j],0)**2
    score+=100*violation
    score[~np.isfinite(prediction).all(axis=1)|(prediction[:,3]<=0)]=1e12
    return score


class MatchedWarmSearch:
    def __init__(self,method,prior,seed,output,target_variants,search_calls=3,specification_path=None):
        if method not in ('bo_matern','de_matern','de_selected'):raise ValueError('Unsupported matched search')
        if not isinstance(search_calls,int) or not 1<=search_calls<=64:raise ValueError('Search calls must be an integer in[1,64]')
        if not prior:raise ValueError('Matched warm search requires a real shared prior')
        self.method,self.seed,self.budget=method,seed,search_calls
        self.domain=SizingDomain();self.spec=DesignSpecification(specification_path);self.condition=Conditions(**self.spec.config['conditions'])
        self.prior=list(prior);self.target_variants=list(target_variants);self.out=Path(output)
        if self.out.exists():raise FileExistsError('Never overwrite a real search')
        self.out.mkdir(parents=True)
        for r in self.prior:
            if r['adapter']!='single_condition_v3_400ppd' or not self.domain.spec.assets_match(r) or r['conditions']!=self.spec.config['conditions']:
                raise ValueError('Prior circuit/PDK/protocol/PVT mismatch')
        self.simulator=NgspiceSimulator(self.domain.spec,output_root=self.out/'runs')
        self.fit_events=[]

    def run(self):
        start=time.perf_counter();records=[];trace=[];model_s=0.
        seen={parameter_signature(r['params']) for r in self.prior}
        for step in range(self.budget):
            observed=self.prior+records;good=[r for r in observed if r['status']=='ok']
            x=np.clip(np.array([self.domain.encode(r['params']) for r in good]),0,1)
            y=np.array([[r['metrics'][t] for t in TARGETS] for r in good]);scales=np.maximum(y.std(axis=0),1e-8)
            before=time.perf_counter()
            model=(TargetwiseSurrogate(self.target_variants,self.seed) if self.method=='de_selected' else PerformanceSurrogate('gp',self.seed)).fit(x,y)
            self.fit_events.append({'step':step+1,'fit_s':model.fit_s,'model':self.method,
                 'member_fits':len(set(self.target_variants)) if self.method=='de_selected' else 1,'training_n':len(good)})
            feasible=[r for r in observed if self.spec.is_feasible(r)];best=min(r['metrics']['power_mw'] for r in feasible) if feasible else None
            if self.method=='bo_matern':
                pool=qmc.Sobol(5,scramble=True,seed=self.seed*1000+step+10000).random_base2(9)
                params=[self.domain.decode(u) for u in pool];params=[p for p in params if parameter_signature(p) not in seen]
                cx=np.clip(np.array([self.domain.encode(p) for p in params]),0,1)
                candidate=params[int(np.argmax(constrained_log_ei(model,cx,self.spec,best)))];evaluations=len(params)
            else:
                def objective(vectors):
                    uu=np.atleast_2d(vectors.T);params=[self.domain.decode(u) for u in uu]
                    xx=np.clip(np.array([self.domain.encode(p) for p in params]),0,1)
                    score=penalized_prediction(model.predict(xx),self.spec,scales)
                    for i,p in enumerate(params):
                        if parameter_signature(p) in seen:score[i]=1e12
                    return score
                de=differential_evolution(objective,[(0,1)]*5,maxiter=40,popsize=12,mutation=(.5,1),
                      recombination=.7,rng=np.random.default_rng(self.seed*100+step),polish=False,
                      updating='deferred',vectorized=True,init='sobol')
                candidate=self.domain.decode(de.x);evaluations=de.nfev*len(de.population)
                if parameter_signature(candidate) in seen:raise RuntimeError('DE returned a duplicate; do not silently resimulate it')
            model_s+=time.perf_counter()-before
            seen.add(parameter_signature(candidate));raw=self.simulator.simulate(candidate,self.condition,seed=self.seed,use_cache=False)
            records.append(raw)
            with (self.out/'records.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps(raw)+'\n')
            feasible=[r for r in self.prior+records if self.spec.is_feasible(r)]
            trace.append({'evaluation':step+1,'status':raw['status'],'feasible':self.spec.is_feasible(raw),
              'best_power_mw':min((r['metrics']['power_mw'] for r in feasible),default=None),'surrogate_evaluations':evaluations,
              'wall_s':time.perf_counter()-start})
            (self.out/'trace.json').write_text(json.dumps(trace,indent=2),encoding='utf-8')
            print(self.method,self.seed,step+1,raw['status'],trace[-1]['best_power_mw'],flush=True)
        feasible=[r for r in self.prior+records if self.spec.is_feasible(r)];best=min(feasible,key=lambda r:r['metrics']['power_mw']) if feasible else None
        final=self.simulator.simulate(best['params'],self.condition,seed=self.seed,use_cache=False) if best else None
        if final:(self.out/'final_verification.json').write_text(json.dumps(final,indent=2),encoding='utf-8')
        summary={'method':self.method,'seed':self.seed,'search_calls':len(records),'real_calls':len(records)+bool(final),
          'verified_feasible':bool(final and assess_evidence(final,self.spec)['category']=='A'),
          'best_power_mw':final['metrics']['power_mw'] if final and self.spec.is_feasible(final) else None,
          'initial_prior_best_mw':min(r['metrics']['power_mw'] for r in self.prior if self.spec.is_feasible(r)),
          'failed_or_ambiguous':sum(r['status']!='ok' for r in records),'statuses':dict(Counter(r['status'] for r in records)),
          'prior_records':len(self.prior),'shared_offline_history_not_free':True,'target_variants':self.target_variants if self.method=='de_selected' else ['matern']*5,
          'model_and_selection_s':model_s,'wall_s':time.perf_counter()-start,'fits':self.fit_events,
          'source_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
          'scope':'Three adaptive warm calls plus fresh final, five seeds, one frozen nominal spec; not a cold-start or universal win claim'}
        (self.out/'summary.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
        return summary
