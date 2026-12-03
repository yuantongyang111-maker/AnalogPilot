"""Small JSON CLI for audited circuit specifications and real simulation."""
import argparse
import json
from pathlib import Path
import yaml

from analogpilot.circuits import CircuitSpec
from analogpilot.simulator import Conditions, NgspiceSimulator


def main():
    ap = argparse.ArgumentParser(prog='analogpilot')
    ap.add_argument('--config', help='YAML runtime configuration')
    sub = ap.add_subparsers(dest='command', required=True)
    sub.add_parser('list-circuits')
    backends=sub.add_parser('simulators',help='Inspect reserved simulator interfaces; no commercial execution')
    backends.add_argument('--backend-config')
    backends.add_argument('--cross-preflight',action='store_true')
    backend_sim=sub.add_parser('backend-simulate',help='Unified backend adapter; ALPS reservation always refuses execution')
    backend_sim.add_argument('--backend',choices=['ngspice','alps'],default='ngspice')
    backend_sim.add_argument('--backend-config')
    backend_sim.add_argument('--set',nargs='*',default=[],metavar='NAME=VALUE')
    backend_sim.add_argument('--output',required=True)
    backend_sim.add_argument('--no-cache',action='store_true')
    predict=sub.add_parser('predict',help='Saved validated prediction profiles; never verifies a design')
    predict.add_argument('--profile',choices=['recommended','gp35','gp256','targetwise_v2'],default='recommended')
    predict.add_argument('--set',nargs='*',default=[],metavar='NAME=VALUE')
    describe = sub.add_parser('spec')
    describe.add_argument('--circuit', default='amp_smc')
    sim = sub.add_parser('simulate')
    sim.add_argument('--circuit', default='amp_smc')
    sim.add_argument('--set', nargs='*', default=[], metavar='NAME=VALUE')
    sim.add_argument('--process', default=None)
    sim.add_argument('--voltage', type=float, default=None)
    sim.add_argument('--temperature', type=float, default=None)
    sim.add_argument('--no-cache', action='store_true')
    design = sub.add_parser('design')
    design.add_argument('request',nargs='?')
    design.add_argument('--intent',help='Structured DesignIntent YAML or JSON')
    design.add_argument('--budget',type=int)
    design.add_argument('--no-history',action='store_true')
    design.add_argument('--max-real-calls',type=int)
    design.add_argument('--power-max',type=float,help='Maximum nominal power [mW]')
    design.add_argument('--output')
    assist=sub.add_parser('assist',help='Actual local7B requirement extraction and tool execution')
    assist.add_argument('request')
    assist.add_argument('--local-python',required=True,help='Isolated local model Python interpreter')
    assist.add_argument('--mode',choices=['workflow','plain','rag','rag_history'],default='workflow')
    assist.add_argument('--budget',type=int,default=8)
    assist.add_argument('--max-real-calls',type=int,default=10)
    assist.add_argument('--seed',type=int,default=42)
    assist.add_argument('--output',required=True)
    optimize = sub.add_parser('optimize')
    optimize.add_argument('--method',choices=['random','sobol','ga','bo','bo_status','bo_risk'],default='bo')
    optimize.add_argument('--budget',type=int,default=16)
    optimize.add_argument('--seed',type=int,default=42)
    optimize.add_argument('--output',required=True)
    optimize.add_argument('--resume',action='store_true')
    optimize.add_argument('--prior-dataset')
    optimize.add_argument('--initial-points',type=int,default=8)
    args = ap.parse_args()
    config = yaml.safe_load(Path(args.config).read_text( encoding='utf-8')) if args.config else {}
    config = config or {}
    allowed={'upstream','ngspice','timeout_s','output_root','process','voltage','temperature_c'}
    if set(config)-allowed:
        raise ValueError(f'Unknown runtime configuration keys: {sorted(set(config)-allowed)}')
    if config.get('ngspice'):
        import os
        os.environ['NGSPICE_EXECUTABLE']=str(config['ngspice'])
    if args.command=='predict':
        from analogpilot.surrogate.profiles import predict_profile
        params={k:float(v) for k,v in (item.split('=',1) for item in args.set)}
        conditions={k:config.get(k,v) for k,v in [('process','tt'),('voltage',1.8),('temperature_c',27)]}
        print(json.dumps(predict_profile(params,args.profile,conditions),indent=2,ensure_ascii=False))
        return
    if args.command=='simulators':
        from analogpilot.simulator import list_backends,preflight_cross_validation
        value=preflight_cross_validation(args.backend_config) if args.cross_preflight else {'backends':list_backends(args.backend_config)}
        print(json.dumps(value,indent=2,ensure_ascii=False))
        return
    if args.command=='backend-simulate':
        from analogpilot.simulator import create_backend,SimulationRequest,BackendUnavailableError
        backend=create_backend(args.backend,args.backend_config,output_root=args.output)
        params={k:float(v) for k,v in (item.split('=',1) for item in args.set)}
        condition=Conditions(config.get('process','tt'),config.get('voltage',1.8),config.get('temperature_c',27))
        try:result=backend.simulate(SimulationRequest(design_parameters=params,conditions=condition),use_cache=not args.no_cache)
        except BackendUnavailableError as exc:
            from dataclasses import asdict
            print(json.dumps({'status':'BACKEND_UNAVAILABLE','availability':asdict(exc.availability),'real_simulations_executed':0,
                              'fallback_performed':False},indent=2,ensure_ascii=False))
            raise SystemExit(2)
        print(json.dumps(result.to_dict(),indent=2,ensure_ascii=False))
        if result.simulation_status!='OK':raise SystemExit(2)
        return
    if args.command=='assist':
        from analogpilot.agent.local import LocalChatClient
        from analogpilot.agent.natural_language import run_natural_language
        from analogpilot.agent.llm_workflow import run_llm_workflow
        out=Path(args.output)
        if out.exists():raise FileExistsError('Use a new assistant output directory')
        runtime={k:v for k,v in config.items() if k in ('ngspice','timeout_s','output_root','upstream')}
        with LocalChatClient(args.local_python,out/'runtime',model_size='7B') as client:
            if args.mode=='workflow':
                result=run_llm_workflow(args.request,client,args.budget,args.seed,out/'request',
                     execution_overrides={'max_real_calls':args.max_real_calls},runtime=runtime)
            else:
                result=run_natural_language(args.request,client,args.mode,args.budget,args.seed,out/'request',
                     execution_overrides={'max_real_calls':args.max_real_calls},runtime=runtime)
        print(json.dumps(result,indent=2,ensure_ascii=False))
        return
    if args.command=='design':
        from analogpilot.agent import run_design
        from analogpilot.agent.schemas import DesignIntent
        from analogpilot.agent.parsing import parse_request
        if bool(args.intent)==bool(args.request): raise ValueError('Provide exactly one request or --intent file')
        intent=DesignIntent.model_validate(yaml.safe_load(Path(args.intent).read_text(encoding='utf-8'))) if args.intent else parse_request(args.request,args.budget or 16)[0]
        values=intent.model_dump()
        if args.budget is not None: values['budget']=args.budget
        if args.max_real_calls is not None: values['max_real_calls']=args.max_real_calls
        if args.power_max is not None: values['power_mw_max']=args.power_max
        for source,dest in [('process','process'),('voltage','voltage'),('temperature_c','temperature_c')]:
            if source in config: values[dest]=config[source]
        runtime={k:v for k,v in config.items() if k in ('ngspice','timeout_s','output_root','upstream')}
        print(json.dumps(run_design(DesignIntent.model_validate(values),output=args.output,reuse_history=not args.no_history,runtime=runtime),
                         indent=2,ensure_ascii=False))
        return
    if args.command=='optimize':
        from analogpilot.optimization import OptimizationRunner
        print(json.dumps(OptimizationRunner(args.method,args.seed,args.budget,output=args.output,
                         initial_points=args.initial_points,prior_dataset=args.prior_dataset,resume=args.resume,runtime=config).run(),indent=2))
        return
    if args.command == 'list-circuits':
        print(json.dumps({'audited':['amp_smc','amp_cfcc']},indent=2))
        return
    spec = CircuitSpec(args.circuit, **({'upstream':config['upstream']} if 'upstream' in config else {}))
    if args.command == 'spec':
        print(json.dumps({'name':spec.name,'variables':spec.variables,'pdk_hash':spec.pdk_hash,
                          'metric_units':{'gain_db':'dB','ugbw_hz':'Hz','phase_margin_deg':'deg',
                                          'power_mw':'mW','offset_v':'V'}},indent=2))
        return
    overrides = {k:float(v) for k,v in (item.split('=',1) for item in args.set)}
    simulator = NgspiceSimulator(spec, executable=config.get('ngspice'),
                                timeout_s=config.get('timeout_s',45),output_root=config.get('output_root'))
    condition = Conditions(args.process or config.get('process','tt'),
                           args.voltage if args.voltage is not None else config.get('voltage',1.8),
                           args.temperature if args.temperature is not None else config.get('temperature_c',27))
    result = simulator.simulate(overrides, condition, use_cache=not args.no_cache)
    print(json.dumps(result,indent=2,allow_nan=False))
    if result['status'] != 'ok':
        raise SystemExit(2)
