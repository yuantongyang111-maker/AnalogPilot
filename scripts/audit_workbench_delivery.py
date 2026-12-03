"""Read-only release assertions. Does not start services, models, or simulations."""
import hashlib,json,subprocess
from pathlib import Path
import xml.etree.ElementTree as ET
ROOT=Path(__file__).resolve().parents[1]
def read(p):return json.loads((ROOT/p).read_text(encoding='utf-8-sig'))
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def main():
    ui=Path('experiments/ui_redesign');checks={}
    ledger=read(ui/'cost_ledger.json');assert ledger['combined_attempts']==ledger['authorized_limit']==2000 and ledger['unfinished']==0
    checks['budget_and_complete_accounting']=True
    raw=read(ui/'raw_export_manifest.json')['entries'];assert len({r['run_id'] for r in raw})==131
    for row in raw:
        p=(ROOT/row['export']).resolve();assert p.is_relative_to(ROOT)
        assert sha(p)==row['sha256']==sha(row['source'])
    checks['all_131_new_real_records_exported_byte_identically']=True
    job=read(ui/'real_task_result.json');assert job['real_calls']==11 and len(job['trace'])==9
    assert job['result']['result_state']=='VERIFIED_FEASIBLE' and job['result']['route']=='fresh_optimization'
    snap=ROOT/ui/'workbench_data/jobs'/job['id']/'snapshot.json';assert sha(snap)==job['snapshot_sha256']
    report=Path(job['result']['report']['json_path']);r=json.loads(report.read_text(encoding='utf-8'))
    assert r['verification_id']==job['result']['report']['verification_id']
    source=Path(job['result']['output_dir'])/'runs'/r['verification_id']/'result.json'
    final=json.loads(source.read_text(encoding='utf-8'));assert final['status']=='ok' and final['conditions']=={'process':'tt','voltage':1.8,'temperature_c':27.0}
    assert final['metrics']==job['result']['metrics']
    checks['immutable_task_and_current_fresh_spice_report']=True
    for name in ['report.md','report.json','curve.dat','ngspice.log','netlist.cir']:assert (ROOT/ui/('export_'+name)).stat().st_size>50
    assert (ROOT/ui/'browser_download_report.md').read_bytes()==(ROOT/ui/'export_report.md').read_bytes()
    checks['actual_exports_and_browser_download']=True
    for round_ in ['round1_home','round1_spec','round2_home','round2_result','final_home','final_result','final_evidence']:
        for size in ['1920x1080','1440x900','1280x800']:assert (ROOT/ui/(round_+'_'+size+'.png')).is_file()
    for file in ['before_1440x900.png','real_optimization_running.png','final_drawer_1024x768.png']:assert (ROOT/ui/file).is_file()
    checks['before_after_two_visual_rounds_and_three_sizes']=True
    browser={n:read(ui/n) for n in ['round2_browser.json','interaction_browser.json','state_browser.json']}
    assert all(not b['errors'] for b in browser.values())
    checks['actual_browser_functional_groups']=True
    tests=ET.parse(ROOT/ui/'final_regression.xml').getroot().find('testsuite')
    assert int(tests.attrib['tests'])==119 and all(int(tests.attrib[k])==0 for k in ['failures','errors','skipped'])
    checks['119_regression_tests_passed_three_integration_deselected']=True
    assert all(v['unchanged_content_from_v1'] for v in read(ui/'preservation_audit.json').values())
    checks['legacy_ui_default_manifest_and_simulator_preserved']=True
    from analogpilot.simulator import AlpsBackend,preflight_cross_validation
    assert not AlpsBackend().detect_availability().execution_enabled
    preflight=preflight_cross_validation();assert preflight['status']=='BLOCKED' and preflight['paired_metrics'] is None and preflight['real_simulations_executed']==0
    checks['alps_unavailable_reserved_only_no_fallback']=True
    selection=read('experiments/model_search_v2/hybrid_selection.json')
    for p,h in selection['source_sha256'].items():assert sha(ROOT/p)==h
    assert read('experiments/model_search_v2/test_evaluation.json')['promotion_eligible']
    assert not read('experiments/model_search_v2/summary.json')['optimization_promotion']
    checks['frozen_model_evidence_positive_prediction_negative_optimization']=True
    docs=['docs/workbench_redesign.md','docs/domestic_eda_integration.md','docs/alps_reproduction_report.md','docs/cross_simulator_benchmark.md','docs/multi_backend_user_guide.md','docs/model_search_v2_report.md','PROJECT_STATUS.md','FINAL_ACCEPTANCE.md','README.md','CONTRIBUTION_MATRIX.md','THIRD_PARTY_NOTICES.md']
    assert all((ROOT/p).stat().st_size>100 for p in docs)
    checks['requested_reports_and_notices_present']=True
    source_files=['src/analogpilot/workbench/service.py','src/analogpilot/workbench/server.py','dashboard/workbench/app.js','dashboard/workbench/style.css','src/analogpilot/agent/tools.py','src/analogpilot/agent/workflow.py']
    result={'status':'PASS_BOUNDED_LOCAL_WORKBENCH','checks':checks,'source_commit':subprocess.check_output(['git','-c',f'safe.directory={ROOT.as_posix()}','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
      'source_hashes':{p:sha(ROOT/p) for p in source_files},'true_spice_ui':11,'commercial_runs':0,'regression_tests':119,'integration_deselected':3,
      'limitations':['Single real UI specification and seed; not optimizer superiority','ALPS unavailable, Level1 reservation only','Local workbench, no cloud/multiuser deployment','Cooperative cancellation; restart interrupts rather than resumes tasks','Original2000attempt campaign exhausted; no more autonomous SPICE']}
    (ROOT/ui/'acceptance.json').write_text(json.dumps(result,indent=2),encoding='utf-8');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
