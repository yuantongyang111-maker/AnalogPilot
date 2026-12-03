"""Small-budget real-SPICE searches. Standard cEI is a baseline, not an invention."""
from __future__ import annotations

from collections import Counter
import hashlib
import json
from pathlib import Path
import time
import numpy as np
from scipy.special import ndtr
from scipy.stats import norm, qmc
import yaml

from analogpilot.circuits import CircuitSpec
from analogpilot.circuits.registry import PROJECT_ROOT
from analogpilot.simulator import Conditions, NgspiceSimulator
from analogpilot.surrogate import PerformanceSurrogate,TARGETS
from analogpilot.verification import DesignSpecification
from analogpilot.active_learning import acceptance_probability
from analogpilot.active_learning.risk_acquisition import risk_adjusted_scores


class SizingDomain:
    def __init__(self,spec=None,path=None):
        self.spec = spec or CircuitSpec()
        self.path = Path(path or PROJECT_ROOT/'configs/smc_mvp_space.yaml')
        self.config = yaml.safe_load(self.path.read_text( encoding='utf-8'))
        self.bounds = self.config['active_variables']
        self.names = list(self.bounds)
        self.initial = self.spec.validate(self.config.get('fixed_overrides',{}))

    def decode(self,vector):
        params = dict(self.initial)
        if len(vector)!=len(self.names):
            raise ValueError('Wrong dimension')
        for name,u in zip(self.names,vector):
            if not 0<=u<=1:
                raise ValueError('Coordinate outside unit domain')
            lo,hi = self.bounds[name]
            value = lo+float(u)*(hi-lo)
            variable = self.spec.variables[name]
            if variable['step']:
                value = variable['low']+round((value-variable['low'])/variable['step'])*variable['step']
            if not lo-1e-9<=value<=hi+1e-9:
                raise ValueError('Quantization exceeded scoped domain')
            params[name]=value
        return self.spec.validate(params)

    def encode(self,params):
        return np.array([(params[k]-v[0])/(v[1]-v[0]) for k,v in self.bounds.items()])


def constrained_log_ei(model,x,specification,best_power):
    """Independent Gaussian outcomes; EI for minimizing standardized log10(power)."""
    prediction = [gp.predict(x,return_std=True) for gp in model.models]
    log_p = np.zeros(len(x))
    for key,bounds in specification.config['constraints'].items():
        index = TARGETS.index(key)
        mean,std = prediction[index]
        std = np.maximum(std,1e-9)
        limits=[]
        for side in ('min','max'):
            value = bounds.get(side, -np.inf if side=='min' else np.inf)
            if index in (1,3) and np.isfinite(value):
                value=np.log10(value)
            limits.append((value-model.y_mean[index])/model.y_std[index])
        probability = ndtr((limits[1]-mean)/std)-ndtr((limits[0]-mean)/std)
        log_p += np.log(np.maximum(probability,1e-300))
    if best_power is None:
        return log_p
    mean,std = prediction[3]
    std=np.maximum(std,1e-9)
    best=(np.log10(best_power)-model.y_mean[3])/model.y_std[3]
    improvement=best-mean
    z=improvement/std
    ei=np.maximum(improvement*norm.cdf(z)+std*norm.pdf(z),1e-300)
    return np.log(ei)+log_p


class OptimizationRunner:
    def __init__(self,method='bo',seed=0,budget=16,initial_points=8,output=None,specification_path=None,prior_dataset=None,resume=False,progress_callback=None,runtime=None):
        if method not in ('random','sobol','ga','bo','bo_status','bo_risk'):
            raise ValueError('Unsupported method')
        if not 4<=initial_points<=budget<=64:
            raise ValueError('Search budget must satisfy 4<=initial<=budget<=64')
        self.method,self.seed,self.budget,self.initial_points=method,seed,budget,initial_points
        self.progress_callback=progress_callback
        self.resume=resume
        self.risk_model=None
        if method=='bo_risk':
            from analogpilot.active_learning.risk import load_risk
            self.risk_model,self.risk_metadata=load_risk()
        runtime=dict(runtime or {})
        self.domain=SizingDomain(spec=CircuitSpec(upstream=runtime['upstream']) if runtime.get('upstream') else None)
        self.specification=DesignSpecification(specification_path)
        config=self.specification.config['conditions']
        self.conditions=Conditions(**config)
        self.prior=[]
        self.prior_dataset=str(prior_dataset) if prior_dataset else None
        if prior_dataset:
            rows=[json.loads(line) for line in Path(prior_dataset).read_text(encoding='utf-8').splitlines()]
            expected={'process':self.conditions.process,'voltage':self.conditions.voltage,
                      'temperature_c':self.conditions.temperature_c}
            for record in rows:
                if (record.get('adapter')!='single_condition_v3_400ppd' or record.get('ac_points_per_decade')!=400
                    or record['conditions']!=expected or not self.domain.spec.assets_match(record)):
                    raise ValueError('History protocol/PDK/circuit/conditions differ from this run')
                if not np.all((self.domain.encode(record['params'])>=0)&(self.domain.encode(record['params'])<=1)):
                    raise ValueError('History outside active sizing domain')
            self.prior=rows
        self.out=Path(output or PROJECT_ROOT/'experiments/optimization'/f'pilot_{method}_seed{seed}')
        if self.out.exists() and not resume:
            raise RuntimeError('Refusing to overwrite an optimization run')
        self.out.mkdir(parents=True,exist_ok=resume)
        configuration={'method':method,'seed':seed,'budget':budget,'initial_points':initial_points,
          'optimizer_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
          'risk_sha256':self.risk_metadata['artifact_sha256'][self.risk_metadata['selected']] if self.risk_model is not None else None,
          'spec_sha256':hashlib.sha256(self.specification.path.read_bytes()).hexdigest(),
          'prior_sha256':hashlib.sha256(Path(prior_dataset).read_bytes()).hexdigest() if prior_dataset else None}
        configuration['runtime']={k:str(v) for k,v in runtime.items() if k!='output_root'}
        if resume:
            if not (self.out/'run_config.json').exists() or json.loads((self.out/'run_config.json').read_text(encoding='utf-8'))!=configuration:
                raise ValueError('Resume configuration differs from saved run')
        else: (self.out/'run_config.json').write_text(json.dumps(configuration,indent=2),encoding='utf-8')
        self.simulator=NgspiceSimulator(self.domain.spec,output_root=self.out/'runs',
          **({'executable':runtime['ngspice']} if runtime.get('ngspice') else {}),
          **({'timeout_s':runtime['timeout_s']} if 'timeout_s' in runtime else {}))

    def run(self):
        gate=json.loads((PROJECT_ROOT/'experiments/phase1/gate.json').read_text( encoding='utf-8'))
        if not gate['passed']:
            raise RuntimeError('Simulation gate not passed')
        rng=np.random.default_rng(self.seed)
        engine=qmc.Sobol(len(self.domain.names),scramble=True,seed=self.seed)
        sequence=engine.random_base2(int(np.ceil(np.log2(self.budget))))[:self.budget]
        initial=sequence[:self.initial_points]
        records=[]; trace=[]; model_seconds=0.; start=time.perf_counter()
        if self.resume and (self.out/'records.jsonl').exists():
            records=[json.loads(line) for line in (self.out/'records.jsonl').read_text(encoding='utf-8').splitlines()]
            trace=json.loads((self.out/'trace.json').read_text(encoding='utf-8')) if (self.out/'trace.json').exists() else []
            if len(records)>self.budget: raise ValueError('Saved records exceed frozen budget')
            indexed={r['run_id'] for r in records}
            if (self.out/'final_verification.json').exists(): indexed.add(json.loads((self.out/'final_verification.json').read_text(encoding='utf-8'))['run_id'])
            raw={p.parent.name for p in (self.out/'runs').glob('*/result.json')}
            partial={p.parent.name for p in (self.out/'runs').glob('*/testbench.cir')}
            if raw-indexed or indexed-raw or partial-raw: raise ValueError('Missing, unindexed or incomplete simulator evidence; inspect checkpoint before resume, never silently replay')
            # Advance the only RNG used after initial sampling for reproducible random/GA resumes.
            if self.method in ('random','ga') and len(records)>self.initial_points:
                raise ValueError('Random/GA adaptive resume requires saved RNG state; use BO/Sobol resume')
        def key(params):
            return json.dumps(params,sort_keys=True)
        seen={key(r['params']) for r in self.prior+records}
        for step in range(len(records),self.budget):
            model_start=time.perf_counter()
            model_records=self.prior+records
            if step<self.initial_points:
                candidates=[self.domain.decode(initial[step])]
            elif self.method=='random':
                candidates=[self.domain.decode(v) for v in rng.random((32,len(self.domain.names)))]
            elif self.method=='sobol':
                candidates=[self.domain.decode(sequence[step])]
            elif self.method=='ga':
                def ranking(record):
                    if record['status']!='ok':
                        return (1,1e6,1e6)
                    violation=0.
                    for metric,bounds in self.specification.config['constraints'].items():
                        value=record['metrics'][metric]
                        if 'min' in bounds:
                            violation+=max(0.,(bounds['min']-value)/max(abs(bounds['min']),.01))
                        if 'max' in bounds:
                            violation+=max(0.,(value-bounds['max'])/max(abs(bounds['max']),.01))
                    return (int(violation>0),violation,record['metrics']['power_mw'])
                parents=sorted(model_records,key=ranking)[:8]
                candidates=[]
                for _ in range(32):
                    a,b=rng.choice(len(parents),2,replace=True)
                    first,second=self.domain.encode(parents[a]['params']),self.domain.encode(parents[b]['params'])
                    child=np.where(rng.random(len(first))<.5,first,second)
                    mask=rng.random(len(first))<.3
                    mask[rng.integers(len(first))]=True
                    child=np.clip(child+mask*rng.normal(0,.2,len(first)),0,1)
                    candidates.append(self.domain.decode(child))
            else:
                # Fresh Sobol pool each iteration, same construction for all BO variants.
                pool=qmc.Sobol(len(self.domain.names),scramble=True,
                               seed=self.seed*1000+step+10000).random_base2(9)
                candidates=[self.domain.decode(v) for v in pool]
            candidates=[p for p in candidates if key(p) not in seen]
            if not candidates:
                raise RuntimeError('Candidate pool exhausted')
            good=[r for r in model_records if r['status']=='ok']
            feasible=[r for r in model_records if self.specification.is_feasible(r)]
            if self.method in ('bo','bo_status','bo_risk') and step>=self.initial_points and len(good)>=4:
                x=np.array([self.domain.encode(r['params']) for r in good])
                y=np.array([[r['metrics'][k] for k in TARGETS] for r in good])
                model=PerformanceSurrogate('gp',self.seed).fit(x,y)
                cx=np.array([self.domain.encode(p) for p in candidates])
                best=min((r['metrics']['power_mw'] for r in feasible),default=None)
                score=constrained_log_ei(model,cx,self.specification,best)
                if self.method=='bo_status':
                    history=np.array([self.domain.encode(r['params']) for r in model_records])
                    accepted=np.array([r['status']=='ok' for r in model_records])
                    probability=acceptance_probability(cx,history,accepted)
                    score=score+2*np.log(probability)
                elif self.method=='bo_risk':
                    score=risk_adjusted_scores(score,self.risk_model.predict_risk(cx),step-self.initial_points+1)
                candidate=candidates[int(np.argmax(score))]
            else:
                candidate=candidates[0]
            model_seconds+=time.perf_counter()-model_start
            seen.add(key(candidate))
            result=self.simulator.simulate(candidate,self.conditions,seed=self.seed,use_cache=False)
            result['evaluation_index']=step+1
            records.append(result)
            feasible=[r for r in self.prior+records if self.specification.is_feasible(r)]
            best=min((r['metrics']['power_mw'] for r in feasible),default=None)
            trace.append({'evaluation':step+1,'status':result['status'],
                          'feasible':self.specification.is_feasible(result),'best_power_mw':best,
                          'wall_s':time.perf_counter()-start})
            with (self.out/'records.jsonl').open('a') as stream:
                stream.write(json.dumps(result,allow_nan=False)+'\n')
            (self.out/'trace.json').write_text(json.dumps(trace,indent=2), encoding='utf-8')
            if self.progress_callback: self.progress_callback(trace[-1],list(trace))
            print(f'{self.method} seed={self.seed} {step+1}/{self.budget} {result["status"]} best={best}',flush=True)
        feasible=[r for r in self.prior+records if self.specification.is_feasible(r)]
        best_record=min(feasible,key=lambda r:r['metrics']['power_mw']) if feasible else None
        verification=None
        if best_record:
            if self.resume and (self.out/'final_verification.json').exists():
                verification=json.loads((self.out/'final_verification.json').read_text(encoding='utf-8'))
                if verification['params']!=best_record['params']: raise ValueError('Resume final verification design mismatch')
            else:
                verification=self.simulator.simulate(best_record['params'],self.conditions,
                                                      seed=self.seed,use_cache=False)
            (self.out/'final_verification.json').write_text(json.dumps(verification,indent=2), encoding='utf-8')
        summary={'method':self.method,'seed':self.seed,'budget':self.budget,'initial_points':self.initial_points,
                 'real_simulation_calls':len(records)+(1 if verification else 0),
                 'prior_data_calls':len(self.prior),'prior_dataset':self.prior_dataset,
                 'unamortized_total_calls':len(self.prior)+len(records)+(1 if verification else 0),
                 'failed_or_ambiguous':sum(r['status']!='ok' for r in records),
                 'feasible_count':len(feasible),'best_power_mw':None if not best_record else best_record['metrics']['power_mw'],
                 'verified_feasible':bool(verification and self.specification.is_feasible(verification)),
                 'model_and_selection_s':model_seconds,'wall_s':time.perf_counter()-start,
                 'simulation_elapsed_sum_s':sum(r['elapsed_s'] for r in records)+(verification['elapsed_s'] if verification else 0),
                 'spec_sha256':hashlib.sha256(self.specification.path.read_bytes()).hexdigest(),
                 'domain_sha256':hashlib.sha256(self.domain.path.read_bytes()).hexdigest(),
                 'scenario':'warm_history' if self.prior else 'cold_start; no pilot rows or pretrained surrogate used',
                 'resumed':self.resume,'risk_model':getattr(self,'risk_metadata',None),
                 'status_counts':dict(Counter(r['status'] for r in records))}
        (self.out/'summary.json').write_text(json.dumps(summary,indent=2), encoding='utf-8')
        return summary
