"""Observed response/call ledger; do not count duplicated wrapper usage twice."""
from collections import Counter
from datetime import datetime,timezone
import json
from pathlib import Path
import sqlite3

ROOT=Path(__file__).resolve().parents[1];P=ROOT/'experiments/v1_0'
def load(p):return json.loads(Path(p).read_text(encoding='utf-8'))


def main():
    roots=[P]
    ui=P/'ui_validation/report.json'
    if ui.exists():
        for r in load(ui).get('results',[]):
            result=r.get('result',r)
            path=result.get('request_output_dir') or result.get('output_dir')
            if path:roots.append(Path(path).parent if result.get('request_output_dir') else Path(path))
    files=set()
    for root in roots:
        for pattern in ['extraction.json','agent_result.json','parse_result.json','restricted_result.json','result.json']:
            files.update(root.rglob(pattern))
    responses=[]
    for file in sorted(files):
        d=load(file);usages=[];scope=None
        if file.name=='extraction.json':usages=[d['usage']] if d.get('usage') else [];scope='LLM_extraction'
        elif file.name=='agent_result.json' and d.get('provider_used')=='LocalChatClient':usages=d.get('usage') or [];scope='controller'
        elif file.name=='parse_result.json' and d.get('real_llm_used'):usages=[d['extraction']['usage']] if d.get('extraction',{}).get('usage') else [];scope='parse_only'
        elif file.name in ('restricted_result.json','result.json') and d.get('real_llm_used') and 'run_id' not in d:usages=d.get('usage') or [];scope='restricted_or_knowledge'
        for i,u in enumerate(usages):
            if 'prompt_tokens' not in u:continue
            responses.append({'source':file.relative_to(ROOT).as_posix(),'index':i,'scope':scope,
                'prompt_tokens':u['prompt_tokens'],'completion_tokens':u['completion_tokens'],
                'inference_s':u.get('inference_s'),'gpu_peak_allocated_bytes':u.get('gpu_peak_allocated_bytes')})
    if (P/'local_profile/report.json').exists():
        u=load(P/'local_profile/report.json')['usage']
        responses.append({'source':'experiments/v1_0/local_profile/report.json','index':0,'scope':'cost_probe',
                         **{k:u.get(k) for k in ['prompt_tokens','completion_tokens','inference_s','gpu_peak_allocated_bytes']}})
    with sqlite3.connect(P/'attempts.sqlite') as db:
        attempts=[dict(zip(['run_id','run_dir','started_utc','stage','final'],r)) for r in db.execute('SELECT * FROM attempts ORDER BY started_utc')]
    missing=[];seconds=0.
    for a in attempts:
        file=Path(a['run_dir'])/'result.json'
        if not file.exists():missing.append(a['run_id']);continue
        a['status']=load(file)['status'];a['elapsed_s']=load(file)['elapsed_s'];seconds+=a['elapsed_s']
    fits=[load(p) for p in (P/'surrogate').glob('*/validation.json')]
    runtime_paths={p for root in roots for p in root.rglob('model_runtime.json')}
    runtimes=[{'source':p.relative_to(ROOT).as_posix(),**load(p)} for p in sorted(runtime_paths)]
    install=P/'independent_install/report.json'
    replay=load(install)['models'] if install.exists() else {}
    replay_fits=replay.get('reproduction_fit_n',0)
    report={'updated_utc':datetime.now(timezone.utc).isoformat(),'new_spice_attempts':len(attempts),
      'total_known_spice_processes':2486+len(attempts),'spice_wall_sum_s':seconds,'stages':dict(Counter(a['stage'] for a in attempts)),
      'missing_raw_results':missing,'new_study_fits':sum(not r['reused_historical_fit'] for r in fits),
      'independent_reproduction_fits':replay_fits,
      'new_standalone_fits':sum(not r['reused_historical_fit'] for r in fits)+replay_fits,
      'new_standalone_fit_sum_s':sum(r['fit_s'] for r in fits if not r['reused_historical_fit'])+replay.get('fit_s',0),
      'reused_fits':sum(r['reused_historical_fit'] for r in fits),
      'total_known_standalone_surrogate_fits':65+sum(not r['reused_historical_fit'] for r in fits)+replay_fits,
      'observed_responses':len(responses),'observed_prompt_tokens':sum(r['prompt_tokens'] for r in responses),
      'observed_completion_tokens':sum(r['completion_tokens'] for r in responses),
      'observed_inference_s':sum(r['inference_s'] or 0 for r in responses),
      'response_sources':responses,'model_loads':runtimes,'successful_model_load_s':sum(r['load_s'] for r in runtimes),
      'unknown_costs':['R1 D05_plain was interrupted after confirmed budget-protocol deviation; unreported in-flight inference/token cost is unknown, not zero'],
      'scope':'Observed saved responses only; extraction/controller/QA separated, wrapper total_usage not summed again. Withdrawn runs count. Wall sums are not CPU time; online BO updates in optimization timing.',
      'paid_api_calls':0,'model_finetuning':False}
    (P/'cost_ledger.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k in ['new_spice_attempts','total_known_spice_processes','new_standalone_fits','observed_responses','observed_prompt_tokens','observed_completion_tokens','missing_raw_results']},indent=2))


if __name__=='__main__':main()
