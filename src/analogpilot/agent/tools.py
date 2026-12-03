from dataclasses import asdict
from datetime import datetime,timezone
import json
import hashlib
import math
from pathlib import Path
import pickle
import time
import uuid
import yaml

from analogpilot.circuits import CircuitSpec
from analogpilot.circuits.registry import PROJECT_ROOT
from analogpilot.optimization import OptimizationRunner
from analogpilot.rag import KnowledgeIndex,DesignHistory
from analogpilot.simulator import NgspiceSimulator,Conditions
from analogpilot.surrogate import TARGETS
from analogpilot.verification import DesignSpecification
from analogpilot.reporting import render_design_markdown
from analogpilot.simulator.reliability import assess_evidence
from analogpilot.verification.states import result_state
from .schemas import TOOL_SCHEMAS
from analogpilot.datasets.curation import parameter_signature


class ToolExecutor:
    def __init__(self,intent,output=None,history_enabled=True,progress_callback=None,runtime=None,require_optimization_origin=False,event_callback=None,cancellation_check=None):
        self.intent=intent.model_copy(deep=True)
        self.runtime=dict(runtime or {})
        if set(self.runtime)-{'ngspice','timeout_s','output_root','upstream'}: raise ValueError('Unknown tool runtime configuration')
        self.out=Path(output or Path(self.runtime.get('output_root',PROJECT_ROOT/'experiments/agent'))/uuid.uuid4().hex[:12])
        self.out.mkdir(parents=True,exist_ok=False)
        (self.out/'intent.json').write_text(self.intent.model_dump_json(indent=2),encoding='utf-8')
        self.intent_sha256=hashlib.sha256((self.out/'intent.json').read_bytes()).hexdigest()
        self.spec_path=self.out/'requested_spec.yaml'
        self.spec_path.write_text(yaml.safe_dump(intent.specification(),sort_keys=False), encoding='utf-8')
        self.specification=DesignSpecification(self.spec_path)
        self.condition=Conditions(intent.process,intent.voltage,intent.temperature_c)
        self.real_calls=0
        self.max_real_calls=intent.max_real_calls if intent.max_real_calls is not None else intent.budget+2
        self.progress_callback=progress_callback
        self.verifications={}
        self.last_report=None
        self.knowledge=None
        self.citations=[]
        self.calls=[]
        self.history_enabled=history_enabled
        self.require_optimization_origin=require_optimization_origin
        self.optimization_source='not_optimized'
        self.history_params=set()
        self.optimized_params=set()
        self.event_callback=event_callback
        self.cancellation_check=cancellation_check

    def required_conditions(self):
        planned=[asdict(self.condition)]
        for p in self.intent.pvt_conditions:
            if p.model_dump() not in planned: planned.append(p.model_dump())
        return planned

    def schemas(self):
        descriptions={
            'list_circuits':'List supported circuit identifiers and which support optimization.',
            'get_circuit_spec':'Read legal parameter bounds and PVT conditions. Does not simulate or optimize.',
            'validate_design':'Check parameter legality only. This does NOT run SPICE or produce a verification_id.',
            'simulate_circuit':'Run one real SPICE simulation. To release a report use verify_design instead.',
            'predict_performance':'Surrogate prediction only; it cannot verify or release a design.',
            'assess_simulation_risk':'Presimulation measurement-risk ranking from parameters only. Never verifies feasibility; high risk is not a hard rejection.',
            'retrieve_historical_designs':'Read versioned historical parameter/metric records matching this request and PVT; fresh verification still required.',
            'optimize_design':'Run a bounded numerical search ONCE, spending budget+1 SPICE calls. On success follow next_action: verify_design on returned params. Do not repeat optimization after success.',
            'verify_design':'Run one fresh real SPICE check of chosen params. Returns verification_id required by generate_report. Call after successful optimization or selecting a verified_history candidate.',
            'verify_pvt':'Freshly verify the SAME params at ALL predeclared nominal/PVT conditions. Preflight total budget, return verification_ids and next_action generate_report. Does not add unrequested corners.',
            'retrieve_design_knowledge':'Retrieve source-cited knowledge and, when enabled, verified_history designs satisfying the requested spec. Select a history candidate then verify_design on its params.',
            'generate_report':'Finalize the workflow from a real verify_design verification_id. Call immediately after verification. Never invent an id.'}
        schemas=[]
        for name,model in TOOL_SCHEMAS.items():
            parameters=model.model_json_schema()
            if name=='optimize_design':
                parameters['properties']['budget']['maximum']=self.intent.budget
                parameters['properties']['budget']['default']=self.intent.budget
            schemas.append({'type':'function','function':{'name':name,'description':descriptions[name],'parameters':parameters}})
        return schemas

    def execute(self,name,arguments):
        if self.cancellation_check:self.cancellation_check()
        if self.event_callback:self.event_callback({'tool':name,'phase':'started'})
        started=time.perf_counter()
        try:
            if name not in TOOL_SCHEMAS: raise ValueError('Unknown tool')
            args=TOOL_SCHEMAS[name].model_validate(arguments)
            result=self._execute(name,args)
        except Exception as exc:
            result={'status':'error','error_type':type(exc).__name__,'error':str(exc)}
            if name=='predict_performance':
                result['prediction_state']='OUT_OF_MODEL_SCOPE' if any(t in str(exc) for t in ('limited to','domain','parameter was changed')) else 'MODEL_UNAVAILABLE'
                result['fallback']='Use real simulation within the explicit budget; do not substitute invented predictions'
        event={'tool':name,'arguments':arguments,'result':result,
               'elapsed_s':time.perf_counter()-started,'time_utc':datetime.now(timezone.utc).isoformat()}
        self.calls.append(event)
        with (self.out/'tool_events.jsonl').open('a',encoding='utf-8') as stream:
            stream.write(json.dumps(event,ensure_ascii=False,allow_nan=False)+'\n')
        if self.event_callback:self.event_callback({'tool':name,'phase':'completed','status':result.get('status'),'elapsed_s':event['elapsed_s']})
        return result

    def _execute(self,name,args):
        if name=='list_circuits': return {'status':'ok','circuits':['amp_smc','amp_cfcc'],'optimization_circuits':['amp_smc']}
        if name=='get_circuit_spec':
            spec=CircuitSpec(args.circuit)
            return {'status':'ok','circuit':args.circuit,'variables':spec.variables,'conditions':asdict(self.condition)}
        if name=='validate_design':
            return {'status':'ok','params':CircuitSpec(args.circuit).validate(args.params)}
        if name=='assess_simulation_risk':
            if args.circuit!='amp_smc' or asdict(self.condition)!={'process':'tt','voltage':1.8,'temperature_c':27.}:
                return {'status':'out_of_scope','risk_known':False,'note':'Risk model only validated for nominal SMC'}
            from analogpilot.active_learning.risk import load_risk
            from analogpilot.optimization.search import SizingDomain
            domain=SizingDomain()
            params=domain.spec.validate(args.params)
            if any(params[k]!=v for k,v in domain.initial.items() if k not in domain.names):
                raise ValueError('Risk model fixed training parameter changed')
            model,selection=load_risk()
            score=float(model.predict_risk([domain.encode(params)])[0])
            return {'status':'assessed_risk','source':'presimulation_parameter_model','risk_score':score,
                    'risk_model':selection['selected'],'threshold':selection['threshold'],
                    'risk_known':selection['enough_validation_outcomes'],
                    'high_risk':score>=selection['threshold'] if selection['enough_validation_outcomes'] else None,'verified_by_spice':False,
                    'scope':selection['scope'],'score_is_calibrated_probability':False,
                    'note':'Prioritize simulation only; no hard rejection or replacement of SPICE'}
        if name=='retrieve_historical_designs':
            if not self.history_enabled:raise ValueError('Structured history is disabled in this mode')
            rows=DesignHistory().search(self.specification,asdict(self.condition),args.limit,
                 include_failures=args.include_failures or args.failures_only,failures_only=args.failures_only)
            self.history_params.update(parameter_signature(r['params']) for r in rows if r['feasible_for_requested_spec'])
            fields=('design_id','params','metrics','status','conditions','history_source','feasible_for_requested_spec','nonfeasible_reason')
            return {'status':'ok','records':[{k:r[k] for k in fields} for r in rows],'fresh_verification_required':True}
        if name=='verify_pvt':
            planned=self.required_conditions()
            if self.max_real_calls-self.real_calls<len(planned):
                return {'status':'budget_exhausted','result_state':'BUDGET_EXHAUSTED','pvt_status':'INCOMPLETE',
                        'verified_condition_count':0,'required_condition_count':len(planned),'reason':'Cannot cover every predeclared condition'}
            checked=[]
            for i,condition in enumerate(planned):
                can_retry=self.max_real_calls-self.real_calls>len(planned)-i
                verified=self.execute('verify_design',{'circuit':args.circuit,'params':args.params,'conditions':condition,
                         'max_retries':args.max_retries if can_retry else 0})
                if not verified.get('verification_id'):
                    return {'status':'error','result_state':'SIMULATION_FAILED','pvt_status':'INCOMPLETE','completed':checked,'error':verified}
                checked.append(verified)
            states=[r['result_state'] for r in checked]
            state='VERIFIED_FEASIBLE' if all(s=='VERIFIED_FEASIBLE' for s in states) else 'SIMULATION_FAILED' if 'SIMULATION_FAILED' in states else 'INVALID_OR_AMBIGUOUS' if 'INVALID_OR_AMBIGUOUS' in states else 'VERIFIED_INFEASIBLE'
            return {'status':'verified_pvt','result_state':state,'pvt_status':'COMPLETE','conditions':planned,
                    'verified_condition_count':len(checked),'verification_ids':[r['verification_id'] for r in checked],
                    'condition_results':checked,'next_action':{'name':'generate_report','arguments':{
                      'verification_id':checked[0]['verification_id'],'verification_ids':[r['verification_id'] for r in checked[1:]]}}}
        if name in ('simulate_circuit','verify_design'):
            if self.real_calls>=self.max_real_calls: raise ValueError('Real simulation budget exhausted')
            simulator=NgspiceSimulator(CircuitSpec(args.circuit,**({'upstream':self.runtime['upstream']} if self.runtime.get('upstream') else {})),output_root=self.out/'runs',
                       **({'executable':self.runtime['ngspice']} if self.runtime.get('ngspice') else {}),
                       **({'timeout_s':self.runtime['timeout_s']} if 'timeout_s' in self.runtime else {}))
            condition=self.condition
            if name=='verify_design' and args.conditions is not None:
                condition=Conditions(**args.conditions.model_dump())
                planned=self.required_conditions()
                if asdict(condition) not in planned: raise ValueError('Verification condition was not predeclared in intent')
            attempts=[]
            for retry in range((args.max_retries if name=='verify_design' else 0)+1):
                if self.real_calls>=self.max_real_calls: break
                record=simulator.simulate(args.params,condition,use_cache=False)
                self.real_calls+=1
                record['reliability']=assess_evidence(record,self.specification)
                attempts.append(record['run_id'])
                if record['reliability']['category']!='D': break
            if name=='verify_design': self.verifications[record['run_id']]=record
            return {'status':record['status'],'source':'real_spice','verification_id':record['run_id'] if name=='verify_design' else None,
                    'metrics':record['metrics'],'params':record['params'],
                    'feasible':self.specification.is_feasible(record),'run_dir':record['run_dir'],
                    'next_action':{'name':'generate_report','arguments':{'verification_id':record['run_id']}} if name=='verify_design' else None,
                    'error':record.get('error'),
                    'result_state':result_state(record,self.specification),'reliability':record['reliability'],
                    'attempt_ids':attempts,'retry_count':len(attempts)-1,
                    'constraint_checks':self.specification.check_metrics(record['metrics'])}
        if name=='predict_performance':
            if args.circuit!='amp_smc' or asdict(self.condition)!={'process':'tt','voltage':1.8,'temperature_c':27.}:
                raise ValueError('Surrogate is limited to nominal SMC conditions')
            params=CircuitSpec().validate(args.params)
            calibration_metadata=None
            artifact_path=PROJECT_ROOT/'experiments/surrogate_v3/gp_seed0/model.pkl'
            if args.interval_mode=='raw':
                manifest=json.loads((PROJECT_ROOT/'configs/model_manifest_v1.json').read_text(encoding='utf-8'))
                if hashlib.sha256(artifact_path.read_bytes()).hexdigest()!=manifest['default_gp_sha256']:
                    raise ValueError('Default surrogate artifact integrity check failed; use real simulation')
            if args.interval_mode=='joint_conformal':
                study=PROJECT_ROOT/'experiments/model_refinement_v1'
                evaluation=json.loads((study/'evaluation.json').read_text(encoding='utf-8'))
                if evaluation['status']!='complete_once_only':
                    raise ValueError('Independent calibration audit has not completed')
                chosen=evaluation['selected_before_new_labels']
                calibrated=json.loads((study/'calibration.json').read_text(encoding='utf-8'))
                row=next(r for r in calibrated['results'] if r['candidate']==chosen and r['seed']==600)
                if not row['finite']:
                    raise ValueError('Insufficient calibration for finite joint intervals')
                artifact_path=study/f'{chosen}_seed600'/'calibrated.pkl'
                if hashlib.sha256(artifact_path.read_bytes()).hexdigest()!=row['artifact_sha256']:
                    raise ValueError('Calibrated artifact hash mismatch')
                calibration_metadata={'method':'split_conformal_max_five_targets','alpha':.05,
                    'calibration_n':row['calibration_n'],'q':row['q'],'candidate':chosen,'seed':600,
                    'rank':row['rank'],'std_floor':1e-6,'joint_targets':TARGETS,
                    'artifact_sha256':row['artifact_sha256'],
                    'calibration_records_sha256':calibrated['calibration_records_sha256'],
                    'point_prediction_unchanged_relative_to':'frozen_uncalibrated_same_seed_model',
                    'scope':'Joint targets on IID nominal ok subgroup; not a guarantee for optimizer-selected designs or measurement validity',
                    'deployment':'opt_in_experimental_default_model_unchanged'}
            with artifact_path.open('rb') as stream:
                artifact=pickle.load(stream)
            if artifact.get('measurement_protocol')!='single_condition_v3_400ppd':
                raise ValueError('Surrogate is from the withdrawn coarse-grid protocol; retrain after v3 QA')
            x=[]
            for key in artifact['features']:
                lo,hi=artifact['domain'][key]
                if not lo<=params[key]<=hi: raise ValueError('Outside surrogate domain')
                x.append((params[key]-lo)/(hi-lo))
            # Fixed variables also belong to the learned domain.
            initial=CircuitSpec().validate()
            if any(params[k]!=initial[k] for k in params if k not in artifact['features']):
                raise ValueError('A fixed training-domain parameter was changed')
            values,lo,hi=artifact['model'].predict([x],return_interval=True)
            if not all(math.isfinite(float(v)) for row in (values,lo,hi) for v in row[0]):
                raise ValueError('Finite prediction intervals are unavailable')
            bounds=self.specification.config['constraints']
            predicted_valid=all((k not in bounds or (lo[0][j]>=bounds[k].get('min',-math.inf) and hi[0][j]<=bounds[k].get('max',math.inf))) for j,k in enumerate(TARGETS))
            predicted_invalid=any(k in bounds and (hi[0][j]<bounds[k].get('min',-math.inf) or lo[0][j]>bounds[k].get('max',math.inf)) for j,k in enumerate(TARGETS))
            base=getattr(artifact['model'],'base',artifact['model'])
            import numpy as np
            distance=float(np.min(np.linalg.norm(base.models[0].X_train_-np.array(x),axis=1))/np.sqrt(len(x)))
            return {'status':'predicted','source':'surrogate','verified_by_spice':False,
                    'prediction_state':'PREDICTED_FEASIBLE' if predicted_valid else 'PREDICTED_INFEASIBLE' if predicted_invalid else 'UNCERTAIN_REQUIRES_SIMULATION',
                    'model_sha256':hashlib.sha256(artifact_path.read_bytes()).hexdigest(),
                    'measurement_protocol':artifact['measurement_protocol'],
                    'training_support':{'nearest_normalized_rms_distance':distance,'sparse_support_warning':distance>.25,'heuristic_not_a_probability':True},
                    'metrics':dict(zip(TARGETS,map(float,values[0]))),
                    'interval95_low':dict(zip(TARGETS,map(float,lo[0]))),
                    'interval95_high':dict(zip(TARGETS,map(float,hi[0]))),
                    'interval_mode':args.interval_mode,'calibration':calibration_metadata,
                    'calibration_note':('Independent calibration; small audit and distribution-shift limits apply; predictions cannot release a design'
                                        if calibration_metadata else 'Small-test intervals undercovered; predictions cannot release a design')}
        if name=='retrieve_design_knowledge':
            if self.knowledge is None: self.knowledge=KnowledgeIndex()
            hits=self.knowledge.search(args.query,args.limit)
            self.citations=[h['citation'] for h in hits]
            history=DesignHistory().search(self.specification,asdict(self.condition),args.limit) if args.include_history and self.history_enabled else []
            failures=DesignHistory().search(self.specification,asdict(self.condition),args.limit,
                        include_failures=True,failures_only=True) if args.include_history and self.history_enabled else []
            self.history_params.update(parameter_signature(r['params']) for r in history)
            fields=('design_id','params','metrics','status','conditions','history_source')
            return {'status':'ok','knowledge':hits,'verified_history':[{k:r[k] for k in fields} for r in history],
                    'measured_failures':[{**{k:r[k] for k in fields},'feasible_for_requested_spec':False,
                                          'error':r.get('error')} for r in failures]}
        if name=='optimize_design':
            if args.budget>self.intent.budget:
                raise ValueError('Requested optimization exceeds frozen search budget')
            if args.budget+1>self.max_real_calls-self.real_calls:
                raise ValueError('Requested optimization exceeds remaining real-call budget')
            target=self.out/('optimization_'+uuid.uuid4().hex[:6])
            runner=OptimizationRunner(args.method,self.intent.seed,args.budget,output=target,specification_path=self.spec_path,progress_callback=self.progress_callback,runtime=self.runtime)
            try:
                summary=runner.run()
            finally:
                records_path=target/'records.jsonl'
                completed=len(records_path.read_text( encoding='utf-8').splitlines()) if records_path.exists() else 0
                physical_dirs=[p for p in (target/'runs').glob('*') if p.is_dir() and ((p/'result.json').exists() or (p/'ngspice.log').exists())]
                self.real_calls+=max(completed+int((target/'final_verification.json').exists()),len(physical_dirs))
            self.optimization_source='fresh_numerical_optimizer'
            final=target/'final_verification.json'
            if final.exists(): self.optimized_params.add(parameter_signature(json.loads(final.read_text( encoding='utf-8'))['params']))
            return {'status':'ok' if summary['verified_feasible'] else 'no_feasible_design','summary':summary,
                    'params':json.loads(final.read_text( encoding='utf-8'))['params'] if final.exists() else None,
                    'next_action':{'name':'verify_design','arguments':{'params':json.loads(final.read_text(encoding='utf-8'))['params']}} if final.exists() else None,
                    'note':'Call verify_design before generating a release report'}
        if name=='generate_report':
            if args.verification_id not in self.verifications:
                raise ValueError('Report requires an actual verify_design handle from this execution')
            record=self.verifications[args.verification_id]
            other_ids=[i for i in args.verification_ids if i!=args.verification_id]
            if any(i not in self.verifications for i in other_ids): raise ValueError('Unknown PVT verification handle')
            verification_records=[record]+[self.verifications[i] for i in other_ids]
            if any(r['params']!=record['params'] for r in verification_records): raise ValueError('PVT verification designs differ')
            planned=self.required_conditions()
            if any(not any(r['conditions']==p for r in verification_records) for p in planned):
                raise ValueError('Incomplete predeclared PVT verification; cannot release report')
            if any(r['circuit']!=self.intent.circuit for r in verification_records): raise ValueError('Verification circuit differs from requested intent')
            if hashlib.sha256((self.out/'intent.json').read_bytes()).hexdigest()!=self.intent_sha256:
                raise ValueError('Predeclared intent evidence changed during execution')
            signature=parameter_signature(record['params'])
            origin=('fresh_numerical_optimizer' if signature in self.optimized_params else
                    'retrieved_real_design_history' if signature in self.history_params else
                    'verified_manual_candidate_not_optimized')
            if self.require_optimization_origin and origin=='verified_manual_candidate_not_optimized':
                raise ValueError('Design Agent report requires a numerical-optimizer or matched-history candidate; manual verification cannot bypass optimization')
            feasible=all(self.specification.is_feasible(r) and r['reliability']['measurement_valid'] for r in verification_records)
            states=[result_state(r,self.specification) for r in verification_records]
            canonical='VERIFIED_FEASIBLE' if feasible else ('SIMULATION_FAILED' if 'SIMULATION_FAILED' in states else 'INVALID_OR_AMBIGUOUS' if 'INVALID_OR_AMBIGUOUS' in states else 'VERIFIED_INFEASIBLE')
            per_condition_checks=[self.specification.check_metrics(r['metrics']) for r in verification_records]
            all_measurements_valid=all(r['reliability']['measurement_valid'] for r in verification_records)
            overall_checks={k:all_measurements_valid and all(c[k] for c in per_condition_checks) for k in per_condition_checks[0]}
            report={'status':'verified_feasible' if feasible else 'verification_failed','source':'real_spice',
                    'circuit':record['circuit'],'conditions':record['conditions'],'params':record['params'],'metrics':record['metrics'],
                    'optimization_source':origin,
                    'constraint_checks':overall_checks,
                    'nominal_constraint_checks':per_condition_checks[0],
                    'constraint_status':{k:'UNVERIFIABLE' if not all_measurements_valid else 'PASS' if passed else 'FAIL' for k,passed in overall_checks.items()},
                    'result_state':canonical,'reliability':record['reliability'],
                    'intent_sha256':self.intent_sha256,
                    'pvt_verifications':[{'verification_id':r['run_id'],'conditions':r['conditions'],'metrics':r['metrics'],'result_state':s} for r,s in zip(verification_records,states)],
                    'verification_id':args.verification_id,'real_calls_this_workflow':self.real_calls,
                    'measurement_protocol':record['adapter'],'ac_points_per_decade':record['ac_points_per_decade'],
                    'requested_specification':self.specification.config,'verified_utc':record['created_utc'],
                    'citations':self.citations,'pvt_scope':f'All {len(planned)} predeclared conditions checked; finite corner verification only, no yield claim',
                    'knowledge_corpus_sha256':getattr(self.knowledge,'corpus_sha256',None),
                    'upstream_sha':record['upstream_sha'],'pdk_hash':record['pdk_hash'],
                    'pdk_content_hash':record.get('pdk_content_hash'),'circuit_content_hash':record.get('circuit_content_hash')}
            (self.out/'design_report.json').write_text(json.dumps(report,indent=2,ensure_ascii=False), encoding='utf-8')
            (self.out/'design_report.md').write_text(render_design_markdown(report),encoding='utf-8')
            self.last_report=report
            return {'status':report['status'],'report_path':str(self.out/'design_report.md'),
                    'json_path':str(self.out/'design_report.json'),'verification_id':args.verification_id,'result_state':canonical}
        raise ValueError('Unhandled tool')
