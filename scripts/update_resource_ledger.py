"""Recompute observed costs without rewriting handoff documents or historical results."""
from datetime import datetime
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]


def main():
    records=[]
    for path in ROOT.rglob('result.json'):
        if 'evidence' in path.relative_to(ROOT).parts: continue
        row=json.loads(path.read_text(encoding='utf-8'))
        if 'run_id' in row and 'elapsed_s' in row: records.append(row)
    cleaned=ROOT/'experiments/cleaned_spice_runs.json'
    cleaned_records=json.loads(cleaned.read_text(encoding='utf-8'))['records'] if cleaned.exists() else []
    unique={r['run_id']:r for r in records+cleaned_records}
    standalone=[json.loads(p.read_text(encoding='utf-8')) for p in (ROOT/'experiments').glob('surrogate*/*/report.json')]
    curve=[f for p in (ROOT/'experiments').glob('learning_curve*/summary.json')
            for f in json.loads(p.read_text(encoding='utf-8'))['fits']]
    refinement=[json.loads(p.read_text(encoding='utf-8')) for p in (ROOT/'experiments').glob('model_refinement*/*/report.json')]
    selection=[]
    for path in (ROOT/'experiments').rglob('summary.json'):
        row=json.loads(path.read_text(encoding='utf-8'))
        if 'model_and_selection_s' in row and 'real_simulation_calls' in row:
            selection.append(row)
    chats=[]
    for path in (ROOT/'experiments').rglob('agent_result.json'):
        row=json.loads(path.read_text(encoding='utf-8'))
        if row.get('provider_used')=='LocalChatClient': chats.append(row)
    usages=[u for r in chats for u in r.get('usage') or []]
    parsing=[json.loads(p.read_text(encoding='utf-8')) for p in (ROOT/'experiments').glob('spec_extraction_local*/summary.json')]
    parsing_usage=[row['result']['usage'] for report in parsing for row in report['results'] if row['result'].get('usage')]
    usages+=parsing_usage
    qa=[json.loads(p.read_text(encoding='utf-8')) for p in (ROOT/'experiments').glob('knowledge_diagnosis_local*/summary.json')]
    qa_usage=[row['usage'] for report in qa for row in report['results'] if row.get('usage')]
    usages+=qa_usage
    runtimes=[json.loads(p.read_text(encoding='utf-8')) for p in (ROOT/'experiments').rglob('model_runtime.json')]
    diagnostics=[]
    for path in (ROOT/'experiments').glob('local_precision*/diagnostic.json'):
        diagnostics+=json.loads(path.read_text(encoding='utf-8'))['results']
    last_logits=[json.loads(p.read_text(encoding='utf-8')) for p in (ROOT/'experiments').glob('local_last_logits*/diagnostic.json')]
    formal=ROOT/'experiments/local_agent_evaluation_v1/summary.json'
    formal_state=json.loads(formal.read_text(encoding='utf-8'))['status'] if formal.exists() else 'not_run'
    report={
        'updated_shanghai':datetime.now().astimezone().isoformat(),
        'unique_local_simulator_runs':len(unique),
        'additional_official_acdc_tran_processes':6,
        'additional_original_transient_audit_processes':2,
        'early_external_temp_integration_runs':2,
        'cleaned_duplicate_test_runs_retained_as_metadata':len(cleaned_records),
        'total_known_spice_analysis_processes':len(unique)+10,
        'simulator_elapsed_sum_s':sum(r['elapsed_s'] for r in unique.values()),
        'note':'Per-call wall sums are not CPU time. Includes failures, withdrawn work, revalidation, tests and fresh checks; version-query processes excluded.',
        'llm_api_calls':0,'paid_api_calls':0,'gpu_training_used':False,
        'local_gpu_inference_used':bool(runtimes),
        'real_llm_evaluation':'completed_bounded_local_comparison' if formal_state=='complete' else ('local_compatibility_pilots' if chats else 'not_run'),
        'formal_local_comparison_state':formal_state,
        'surrogate_fit_runs_including_withdrawn':len(standalone)+len(curve)+len(refinement),
        'learning_curve_fit_runs':len(curve),
        'model_refinement_fit_runs':len(refinement),
        'model_refinement_fit_sum_s':sum(r['fit_s'] for r in refinement),
        'surrogate_fit_elapsed_sum_s_including_withdrawn':sum(r['fit_s'] for r in standalone+curve+refinement),
        'surrogate_fit_count_scope':'Standalone comparisons, learning curves and model refinement only; online optimizer updates are additional and included in model_and_selection timing. Conformal interval calibration does not refit the GP.',
        'optimizer_runs_with_timing':len(selection),
        'optimizer_model_and_selection_sum_s':sum(r['model_and_selection_s'] for r in selection),
        'optimizer_timing_scope':'Includes online fitting and candidate selection together; exact fitting-only time/count was not instrumented retrospectively.',
        'local_chat_workflows':len(chats),
        'local_chat_attempted_requests':sum(r.get('provider_attempts',0) for r in chats),
        'local_chat_responses':sum(r.get('provider_responses',0) for r in chats),
        'local_spec_extraction_responses':len(parsing_usage),
        'local_spec_extraction_attempts':sum(r.get('provider_attempts',0) for r in parsing),
        'local_knowledge_diagnosis_responses':len(qa_usage),
        'local_knowledge_diagnosis_attempts':sum(r.get('provider_attempts',0) for r in qa),
        'local_prompt_tokens':sum(u['prompt_tokens'] for u in usages),
        'local_completion_tokens':sum(u['completion_tokens'] for u in usages),
        'local_reported_inference_s':sum(u.get('inference_s',0) for u in usages),
        'local_model_loads':len(runtimes),
        'local_model_load_sum_s':sum(r['load_s'] for r in runtimes),
        'local_gpu_peak_allocated_bytes':max((u.get('gpu_peak_allocated_bytes',0) for u in usages),default=0),
        'precision_diagnostic_forward_probes':len(diagnostics),
        'precision_diagnostic_generated_tokens':sum(r.get('generated_tokens',0) for r in diagnostics),
        'last_position_diagnostic_forward_passes':2*len(last_logits),
        'last_position_diagnostic_generated_tokens':sum(r['diagnostic_generated_tokens_total'] for r in last_logits),
        'local_model_load_scope':'Successful worker loads only; diagnostic loads and failed full-BF16 setup were not timed in this aggregate. Failed setup cost is unknown, not zero.',
        'token_scope':'Saved local agent, specification-extraction and knowledge-diagnosis responses; precision diagnostic generation reported separately, failed/unreported requests not assumed free. Greedy output includes failed FP16 smoke.'}
    product=ROOT/'experiments/final_product_v1'
    if (product/'budget_report.json').exists():
        budget=json.loads((product/'budget_report.json').read_text(encoding='utf-8'))
        fits=[json.loads((product/'failure_risk'/kind/'fit.json').read_text(encoding='utf-8'))
              for kind in ('logistic','random_forest')]
        report.update(final_product_attempts=budget['used'],final_product_baseline_known_processes=2280,
                      final_product_budget_limit=budget['limit'],
                      risk_classifier_fit_runs=len(fits),risk_classifier_fit_sum_s=sum(f['fit_s'] for f in fits),
                      risk_fit_scope='LR/RF only; legal rule and frozen GP uncertainty do not refit a model')
        current=ROOT/'experiments/v1_0/cost_ledger.json'
        new_stage=json.loads(current.read_text(encoding='utf-8')) if current.exists() else None
        expected=2280+budget['used']+(new_stage['new_spice_attempts'] if new_stage else 0)
        assert report['total_known_spice_analysis_processes']==expected, 'Raw result and campaign ledger mismatch'
        if new_stage:
            report.update(v1_0_cost_ledger='experiments/v1_0/cost_ledger.json',v1_0_new_spice_attempts=new_stage['new_spice_attempts'],
              v1_0_new_standalone_surrogate_fits=new_stage['new_standalone_fits'],
              total_known_standalone_surrogate_fits_with_v1=report['surrogate_fit_runs_including_withdrawn']+new_stage['new_standalone_fits'],
              v1_0_token_scope='Complete observed v1 extraction/controller/QA/profile costs are separate in cost_ledger.json; legacy aggregate above includes some v1 controllers and must not be added to it directly.')
    (ROOT/'experiments/resource_ledger.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps({k:report[k] for k in ('total_known_spice_analysis_processes','local_chat_responses',
                     'local_prompt_tokens','local_completion_tokens','formal_local_comparison_state')},indent=2))


if __name__=='__main__': main()
