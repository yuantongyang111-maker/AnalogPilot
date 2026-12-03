"""Frozen real local-model comparison; keep failures and explicit cost scopes."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import time
import yaml
from analogpilot.agent.local import LocalChatClient
from analogpilot.agent.llm import run_agent
from analogpilot.agent.workflow import run_workflow
from analogpilot.circuits.registry import PROJECT_ROOT as ROOT
from analogpilot.rag import KnowledgeIndex


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--python',default=r'F:\anaconda3\envs\new2\python.exe')
    ap.add_argument('--output',default='experiments/local_agent_evaluation_v1')
    args=ap.parse_args()
    config_path=ROOT/'configs/local_agent_evaluation_frozen.yaml'
    config=yaml.safe_load(config_path.read_text(encoding='utf-8'))
    out=ROOT/args.output
    out.mkdir(parents=True,exist_ok=False)
    revision=subprocess.check_output(['git','-c',f'safe.directory={ROOT.as_posix()}',
                                      '-C',str(ROOT),'rev-parse','HEAD'],text=True).strip()
    report={'config':config,'config_sha256':hashlib.sha256(config_path.read_bytes()).hexdigest(),
            'source_git_sha':revision,'tasks':[],'status':'running',
            'token_scope':'Actual local tokenizer counts, including prompts and tool schemas on each response; deterministic baseline has no model tokens',
            'citation_metric_scope':'Tool source provenance only; no automatic factual citation-accuracy claim',
            'seed_scope':'Five independent optimizer seeds; greedy model decoding is deterministic, not five stochastic LLM samples',
            'history_cost_scope':'Prior acquisition is not free; existing v3 dataset/formal runs shared as in workflow_evaluation_v3',
            'real_llm_spec_parse_accuracy':None,'paid_api_calls':0}
    started=time.perf_counter()
    index=KnowledgeIndex()
    (out/'corpus_snapshot.json').write_text(json.dumps(index.chunks,ensure_ascii=False,indent=2),encoding='utf-8')
    paths={ROOT/c['source'] for c in index.chunks}
    paths.update((ROOT/'datasets').glob('*/records.jsonl'))
    paths.update((ROOT/'experiments/optimization').glob('*/*/records.jsonl'))
    paths.update((ROOT/'experiments/optimization').glob('pilot_*/records.jsonl'))
    paths.update((ROOT/'experiments').glob('pvt_v3/records.jsonl'))
    report['input_file_sha256']={p.relative_to(ROOT).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
                                 for p in sorted(paths)}
    report['history_acquisition_cost_note']='Eligible history includes v3 pilot, cold, warm and representative PVT records; at least64+625+170+18=877 acquired calls, not free. Ineligible coarse-grid sources excluded by runtime filter.'
    def save():
        report['wall_s']=time.perf_counter()-started
        (out/'summary.json').write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf-8')
    save()
    with LocalChatClient(args.python,out/'runtime',model_size=config['model_size']) as client:
        report['model_runtime']=client.metadata
        if client.metadata['revision']!=config['revision']: raise ValueError('Wrong model revision')
        for case_id,request in enumerate(config['cases']):
            for seed in config['seeds']:
                for mode in config['modes']:
                    if time.perf_counter()-started>config['max_wall_seconds']:
                        report['status']='stopped_at_wall_budget'
                        save()
                        return
                    task_out=out/f'case{case_id}_seed{seed}_{mode}'
                    t=time.perf_counter()
                    if mode=='deterministic':
                        result=run_workflow(request,budget=config['search_budget'],seed=seed,
                                            reuse_history=True,output=task_out)
                        raw_report=(task_out/'design_report.json')
                        design=json.loads(raw_report.read_text(encoding='utf-8')) if raw_report.exists() else None
                    else:
                        result=run_agent(request,client,mode=mode,budget=config['search_budget'],
                                         seed=seed,output=task_out,
                                         completion_reminders=config['completion_reminders'],prefetch_rag=True)
                        design=result['report']
                    calls=result['real_calls']
                    if calls>config['max_real_calls_per_task']: raise ValueError('Real-call budget exceeded')
                    events=[json.loads(line) for line in (task_out/'tool_events.jsonl').read_text(encoding='utf-8').splitlines()] if (task_out/'tool_events.jsonl').exists() else []
                    controls=result.get('controller_events',[])
                    usage=result.get('usage') or []
                    verified=result['status']=='verified_feasible'
                    row={'case':case_id,'seed':seed,'mode':mode,'status':result['status'],
                         'real_llm_used':result['real_llm_used'],'real_calls':calls,
                         'verified_feasible':verified,
                         'optimization_task_completed':bool(verified and design and design['optimization_source'] in ('fresh_numerical_optimizer','retrieved_real_design_history')),
                         'design_origin':design.get('optimization_source') if design else None,
                         'power_mw':design['metrics']['power_mw'] if design else None,
                         'wall_s':time.perf_counter()-t,'tool_attempts':len(controls) if mode!='deterministic' else len(events),
                         'tool_errors':sum(e['status']=='error' for e in controls) if mode!='deterministic' else sum(e['result'].get('status')=='error' for e in events),
                         'prompt_tokens':sum(u['prompt_tokens'] for u in usage),
                         'completion_tokens':sum(u['completion_tokens'] for u in usage),
                         'model_responses':result.get('provider_responses',0),
                         'model_tool_parse_errors':sum(bool(u.get('tool_parse_error')) for u in usage),
                         'stop_reason':result.get('stop_reason'),
                         'completion_reminders_used':result.get('completion_reminders_used',0),
                         'retrieval_calls':sum(e['tool']=='retrieve_design_knowledge' for e in events),
                         'history_candidates_exposed':sum(len(e['result'].get('verified_history',[])) for e in events),
                         'citations':design.get('citations',[]) if design else [],
                         'result_dir':str(task_out)}
                    report['tasks'].append(row)
                    save()
                    print(json.dumps({k:row[k] for k in ('case','seed','mode','status','real_calls','wall_s')},ensure_ascii=False),flush=True)
    report['input_files_unchanged']=all(hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==digest
                                       for p,digest in report['input_file_sha256'].items())
    report['status']='complete' if report['input_files_unchanged'] else 'invalid_input_drift'
    report['real_calls']=sum(r['real_calls'] for r in report['tasks'])
    report['model_responses']=sum(r['model_responses'] for r in report['tasks'])
    report['by_mode']={mode:{'tasks':len(rows),'verified_feasible':sum(r['verified_feasible'] for r in rows),
                          'optimization_task_completed':sum(r['optimization_task_completed'] for r in rows),
                          'real_calls':sum(r['real_calls'] for r in rows),
                          'model_responses':sum(r['model_responses'] for r in rows),
                          'prompt_tokens':sum(r['prompt_tokens'] for r in rows),
                          'completion_tokens':sum(r['completion_tokens'] for r in rows),
                          'tool_attempts':sum(r['tool_attempts'] for r in rows),
                          'tool_errors':sum(r['tool_errors'] for r in rows)}
                       for mode in config['modes'] for rows in [[r for r in report['tasks'] if r['mode']==mode]]}
    if report['real_calls']>config['max_real_calls_total']: raise ValueError('Global real-call budget exceeded')
    save()


if __name__=='__main__': main()
