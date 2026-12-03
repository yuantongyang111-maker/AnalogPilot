"""Audit all completed local-agent tasks against fresh raw SPICE, then aggregate costs."""
import json
from pathlib import Path
from statistics import mean,median
from analogpilot.circuits.registry import PROJECT_ROOT as ROOT,PINNED_SHA
from analogpilot.verification import DesignSpecification


def main():
    out=ROOT/'experiments/local_agent_evaluation_v1'
    report=json.loads((out/'summary.json').read_text(encoding='utf-8'))
    if report['status']!='complete': raise RuntimeError('Full frozen campaign has not completed')
    if not report['input_files_unchanged']: raise RuntimeError('Campaign input drift')
    tasks=report['tasks']
    cfg=report['config']
    expected={(case,seed,mode) for case in range(len(cfg['cases'])) for seed in cfg['seeds'] for mode in cfg['modes']}
    assert {(r['case'],r['seed'],r['mode']) for r in tasks}==expected
    assert len(tasks)==len(expected)==80
    checked=[]
    ids=[]
    for row in tasks:
        folder=Path(row['result_dir'])
        records=[json.loads(p.read_text(encoding='utf-8')) for p in folder.rglob('result.json')]
        assert len({r['run_id'] for r in records})==row['real_calls']
        events=[json.loads(line) for line in (folder/'tool_events.jsonl').read_text(encoding='utf-8').splitlines()] if (folder/'tool_events.jsonl').exists() else []
        row_audit={'case':row['case'],'seed':row['seed'],'mode':row['mode'],
                   'recorded_real_calls':len(records),'verified_but_not_reported':False}
        if row['verified_feasible']:
            design=json.loads((folder/'design_report.json').read_text(encoding='utf-8'))
            verification_id=design['verification_id']
            raw=next(r for r in records if r['run_id']==verification_id)
            ids.append(verification_id)
            assert raw['cache_hit'] is False and raw['returncode']==0
            assert raw['adapter']=='single_condition_v3_400ppd' and raw['ac_points_per_decade']==400
            assert raw['unity_crossing_count']==1 and raw['upstream_sha']==PINNED_SHA
            assert design['metrics']==raw['metrics'] and design['params']==raw['params']
            assert design['conditions']==raw['conditions']
            assert DesignSpecification(folder/'requested_spec.yaml').is_feasible(raw)
            row_audit['fresh_verification_id']=verification_id
        else:
            row_audit['verified_but_not_reported']=any(e['tool']=='verify_design' and e['result'].get('feasible') for e in events)
        checked.append(row_audit)
    assert len(ids)==len(set(ids)),'Final verification must be fresh for every released report'
    summary={'tasks_audited':len(tasks),'fresh_feasible_reports_audited':len(ids),
             'distinct_final_verification_ids':len(set(ids)),'all_real_call_counts_match_raw_records':True,
             'all_released_metrics_and_parameters_match_spice':True,
             'input_hashes_unchanged':True,'rows':checked,
             'timing_scope':'Development host with concurrent read-only review/cleanup. Per-task wall includes retrieval, model/optimizer/tools/verification; shared model startup separately reported. Not an isolated microbenchmark.',
             'history_scope':report['history_acquisition_cost_note'],
             'spec_parser_scope':cfg['spec_parser'],
             'seed_scope':report['seed_scope'],
             'model_load_s':report['model_runtime']['load_s'],
             'campaign_wall_s':report['wall_s'],
             'all_attempts_real_calls':sum(r['real_calls'] for r in tasks),
             'by_mode':{},'by_case':{}}
    for mode in cfg['modes']:
        rows=[r for r in tasks if r['mode']==mode]
        attempts=sum(r['tool_attempts'] for r in rows)
        errors=sum(r['tool_errors'] for r in rows)
        summary['by_mode'][mode]={'tasks':len(rows),'verified_feasible_reports':sum(r['verified_feasible'] for r in rows),
            'optimization_task_completed':sum(r['optimization_task_completed'] for r in rows),
            'real_calls_all_attempts':sum(r['real_calls'] for r in rows),
            'mean_wall_s':mean(r['wall_s'] for r in rows),'median_wall_s':median(r['wall_s'] for r in rows),
            'prompt_tokens':sum(r['prompt_tokens'] for r in rows),
            'completion_tokens':sum(r['completion_tokens'] for r in rows),
            'tool_attempts':attempts,'tool_errors':errors,
            'tool_nonerror_fraction':(attempts-errors)/attempts if attempts else None,
            'tool_accuracy_scope':'Schema/dispatch/budget errors among parsed calls; not factual correctness. Prefetch is logged separately and not an LLM-selected call.',
            'retrieval_calls':sum(r['retrieval_calls'] for r in rows),
            'history_candidates_exposed':sum(r['history_candidates_exposed'] for r in rows),
            'completion_reminders_used':sum(r['completion_reminders_used'] for r in rows),
            'verified_but_not_reported':sum(r['verified_but_not_reported'] for r in checked if r['mode']==mode)}
        summary['by_case'][mode]={}
        for case in range(len(cfg['cases'])):
            subset=[r for r in rows if r['case']==case]
            powers=[r['power_mw'] for r in subset if r['verified_feasible']]
            summary['by_case'][mode][str(case)]={'completed':sum(r['verified_feasible'] for r in subset),
                'tasks':len(subset),'mean_real_calls':mean(r['real_calls'] for r in subset),
                'reported_power_values_mw':powers,'median_completed_power_mw':median(powers) if powers else None,
                'note':'Power conditional on completed reports; do not hide missing tasks or compare mixed-spec survivor means.'}
    (out/'analysis.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
    print(json.dumps({k:summary[k] for k in ('tasks_audited','fresh_feasible_reports_audited',
                     'all_attempts_real_calls','campaign_wall_s','by_mode')},indent=2))


if __name__=='__main__': main()
