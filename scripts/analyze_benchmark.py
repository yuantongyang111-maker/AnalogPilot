"""Audit paired budgets and summarize all frozen comparison runs, not just winners."""
import hashlib
import argparse
import json
from pathlib import Path
import numpy as np
import yaml

ROOT=Path(__file__).resolve().parents[1]


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--experiment',default='cold_v3')
    args=ap.parse_args()
    out=ROOT/'experiments/optimization'/args.experiment
    report=json.loads((out/'benchmark.json').read_text( encoding='utf-8'))
    config=report['config']
    by_method={m:[] for m in config['methods']}
    trace_by_method={m:[] for m in config['methods']}
    initials={}
    verification_matches=[]
    for summary in report['runs']:
        method,seed=summary['method'],summary['seed']
        directory=out/f'{method}_seed{seed}'
        records=[json.loads(s) for s in (directory/'records.jsonl').read_text( encoding='utf-8').splitlines()]
        trace=json.loads((directory/'trace.json').read_text( encoding='utf-8'))
        by_method[method].append(summary)
        trace_by_method[method].append(trace)
        candidate=[r['params'] for r in records[:config['shared_initial_points']]]
        if seed in initials:
            assert candidate==initials[seed], 'Unfair initial designs'
        else:
            initials[seed]=candidate
        assert len(records)==config['search_budget']
        assert len({r['design_id'] for r in records})==len(records)
        assert summary['spec_sha256']==hashlib.sha256((ROOT/'configs/spec_v1.yaml').read_bytes()).hexdigest()
        final=json.loads((directory/'final_verification.json').read_text( encoding='utf-8'))
        assert final['cache_hit'] is False
        assert final['run_id'] not in {r['run_id'] for r in records}
        prior=[]
        if config.get('prior_dataset'):
            prior=[json.loads(s) for s in (ROOT/config['prior_dataset']).read_text(encoding='utf-8').splitlines()]
        best=next(r for r in prior+records if r['design_id']==final['design_id'])
        verification_matches.append(all(np.isclose(final['metrics'][k],best['metrics'][k],rtol=1e-6,atol=1e-10)
                                        for k in final['metrics']))
    summary_rows=[]
    for method,rows in by_method.items():
        powers=np.array([r['best_power_mw'] for r in rows])
        first=[next((t['evaluation'] for t in trace if t['feasible']),None) for trace in trace_by_method[method]]
        summary_rows.append({'method':method,'seeds':len(rows),'verified_successes':sum(r['verified_feasible'] for r in rows),
                             'mean_best_power_mw':float(powers.mean()),'std_best_power_mw':float(powers.std(ddof=1)),
                             'median_best_power_mw':float(np.median(powers)),
                             'mean_rejected':float(np.mean([r['failed_or_ambiguous'] for r in rows])),
                             'mean_wall_s':float(np.mean([r['wall_s'] for r in rows])),
                             'mean_model_selection_s':float(np.mean([r['model_and_selection_s'] for r in rows])),
                             'first_feasible_calls':first})
    standard=sorted(by_method['bo'],key=lambda r:r['seed'])
    status=sorted(by_method['bo_status'],key=lambda r:r['seed'])
    paired=[{'seed':a['seed'],'bo_power_mw':a['best_power_mw'],'status_power_mw':b['best_power_mw'],
             'relative_power_reduction':1-b['best_power_mw']/a['best_power_mw'],
             'rejected_reduction':a['failed_or_ambiguous']-b['failed_or_ambiguous']} for a,b in zip(standard,status)]
    result={'methods':summary_rows,'paired_status_vs_standard':paired,
            'shared_initialization_audit':True,'unique_designs_per_run':True,
            'all_fresh_verifications_match':all(verification_matches),
            'actual_real_calls':report['actual_real_calls'],'benchmark_wall_s':report['wall_s'],
            'reused_pilot_calls':config.get('prior_data_cost',0),'history_cost':config.get('prior_data_cost',0),
            'unamortized_calls_per_run':config.get('prior_data_cost',0)+config['search_budget']+1,
            'ablation':'status exponent=0 is identical to standard BO; baseline supplies the paired ablation',
            'first_feasible_interpretation':'All methods share initial points; warm history may already contain feasible designs. Do not infer target-call acceleration from this metric.'}
    (out/'analysis.json').write_text(json.dumps(result,indent=2), encoding='utf-8')
    print(json.dumps(result,indent=2))


if __name__=='__main__':
    main()
