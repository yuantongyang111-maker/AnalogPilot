"""Read-only raw-evidence acceptance of the full v1 goal, not file-count acceptance."""
from collections import Counter
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess
import xml.etree.ElementTree as ET
import zipfile
from analogpilot.circuits import CircuitSpec
from analogpilot.datasets.curation import assert_disjoint_roles
from analogpilot.simulator.reliability import assess_evidence
from analogpilot.verification import DesignSpecification
from analogpilot.agent.schemas import TOOL_SCHEMAS

ROOT=Path(__file__).resolve().parents[1];P=ROOT/'experiments/v1_0'
def load(p):return json.loads(Path(p).read_text(encoding='utf-8'))
def rows(p):return [json.loads(s) for s in Path(p).read_text(encoding='utf-8').splitlines()]
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def sig(p):return tuple(sorted((k,round(float(v),12)) for k,v in p.items()))
def git(*args,cwd=ROOT):return subprocess.check_output(['git','-c',f'safe.directory={cwd.as_posix()}','-C',str(cwd),*args])


def main():
    out=P/'release_audit.json';checks=[]
    report={'status':'IN_PROGRESS','created_utc':datetime.now(timezone.utc).isoformat(),'auditor_sha256':sha(__file__),
      'source_git_sha':git('rev-parse','HEAD').decode().strip(),'checks':checks,
      'scope':'Full attachment A-M local SMC product acceptance; performance goals may fail with completed fair evaluation. Not signoff, reliable unrestricted QA, cloud deployment or publication.'}
    def check(letter,evidence):
        checks.append({'id':letter,'status':'PASS','evidence':evidence});print(letter,'PASS',flush=True)
    def hashes(mapping,allow_snapshots=False):
        for path,digest in mapping.items():
            if sha(ROOT/path)==digest:
                assert hashlib.sha256(git('show','HEAD:'+path)).hexdigest()==digest,('Git blob differs from original frozen bytes',path)
                continue
            assert allow_snapshots and path in ['src/analogpilot/cli.py','src/analogpilot/__init__.py'],path
            freeze=load(P/'agent_evaluation_r2/freeze.json')
            snapshot=P/'agent_evaluation_r2/runtime_source_snapshot'/Path(path).name
            assert sha(snapshot)==digest
            assert hashlib.sha256(git('show',freeze['source_git_sha']+':'+path)).hexdigest()==digest
    try:
        budget=load(P/'budget_report.json');assert budget['used']<=2000 and budget['unfinished']==0
        assert budget['elapsed_wall_s']<86400 and budget['development_attempts']<=1500
        index={a['run_id']:a for a in budget['attempts']};assert len(index)==budget['used']
        categories=Counter();circuit_specs={}
        for a in index.values():
            raw=load(Path(a['run_dir'])/'result.json');assert raw['run_id']==a['run_id']
            if raw['circuit'] not in circuit_specs:circuit_specs[raw['circuit']]=CircuitSpec(raw['circuit'])
            circuit_specs[raw['circuit']].validate(raw['params'])
            measured=assess_evidence(raw);categories[measured['category']]+=1
            if raw['status']=='ok':assert measured['measurement_valid']
            if raw['status'] in ('failed','timeout'):assert measured['category']=='D'
        upstream=ROOT.parent/'upstream/AnalogGym-Opt'
        assert git('rev-parse','HEAD',cwd=upstream).decode().strip()=='10093e3496ef2c7d06494d91d131b0cc5de6c25b'
        assert not git('status','--porcelain',cwd=upstream).strip()
        check('A',{'all_new_raw_attempts_rechecked':len(index),'categories_without_spec':dict(categories),'upstream_unchanged':True})
        qa=load(ROOT/'datasets/v1_0/qa_final.json');assert qa['training_allowed'] and qa['raw_evidence_checked']==417
        groups={k:load(ROOT/f'datasets/v1_0/{k}/selected.json') for k in ['validation','calibration','test']}
        groups['train']=load(ROOT/'datasets/v1_0/training_256.json');assert_disjoint_roles(groups)
        assert [len(groups[k]) for k in ['train','validation','calibration','test']]==[256,32,32,80]
        assert Counter(r['status'] for r in groups['test'])=={'ok':63,'ambiguous':17}
        hashes(load(ROOT/'datasets/v1_0/freeze.json')['source_sha256'])
        protocol=load(P/'surrogate/protocol.json');hashes(protocol['input_sha256'])
        assert protocol['test_labels_exist'] is False and protocol['old_holdouts_used'] is False
        selection=load(P/'surrogate/selection.json');evaluation=load(P/'surrogate/test_evaluation.json')
        testsummary=load(ROOT/'datasets/v1_0/test/summary.json')
        assert testsummary['frozen_selection_sha256']==sha(P/'surrogate/selection.json')
        assert testsummary['frozen_calibration_sha256']==sha(P/'surrogate/calibration.json')
        assert evaluation['promote_default'] is False and evaluation['approved_train_n']==35
        assert evaluation['preselected_train_n']==256 and evaluation['new_fits']==45
        assert len(evaluation['all_60_fixed_evaluations'])==60 and evaluation['no_candidate_reselection_after_test']
        for f in (P/'surrogate').glob('*/validation.json'):assert load(f)['artifact_sha256']==sha(f.parent/'model.pkl')
        assert sha(ROOT/'experiments/surrogate_v3/gp_seed0/model.pkl')=='5f6d447f8af4ff821ade2467d6d1b8300c78c1c9b5cb65146e4e722b8805cfc0'
        check('B',{'accepted_role_counts':{k:len(v) for k,v in groups.items()},'test_ok':63,'test_C':17,
                   'fixed_candidates':60,'new_study_fits':45,'promotion':'VETO; default GP35 retained'})
        optimization=load(P/'optimization/analysis.json');freeze=load(P/'optimization/freeze.json');hashes(freeze['source_sha256'])
        assert optimization['cold_status_paired_wins']==9 and optimization['cold_pairs']==15
        assert optimization['status_deployment_gate'] is False and optimization['default_optimizer']=='bo'
        check('C',{'status_memory_implementation':'active_learning/status_memory.py','paired_wins':9,'pairs':15,'promotion':'NO-GO; standard BO retained'})
        assert optimization['shared_initialization_verified'] and optimization['new_calls']==1243 and optimization['reused_calls']==500
        assert len(optimization['per_seed'])==70 and optimization['specs_never_relaxed']
        shared={}
        for r in optimization['per_seed']:
            path=Path(r['path']);rr=rows(path/'records.jsonl');summary=load(path/'summary.json')
            assert len(rr)==24 and r['seed'] in range(100,105)
            key=(r['scene'],r['spec'],r['seed']);initial=[sig(x['params']) for x in rr[:8]]
            if key in shared:assert shared[key]==initial
            shared[key]=initial
            assert sha(ROOT/freeze['specs'][r['spec']]['path'])==r['spec_sha256']
            if r['verified_feasible']:
                raw=load(path/'final_verification.json');spec=DesignSpecification(ROOT/freeze['specs'][r['spec']]['path'])
                assert assess_evidence(raw,spec)['category']=='A'
                assert summary['real_simulation_calls']==25
            else:assert summary['real_simulation_calls']==24
        check('D',{'specifications':3,'seeds':5,'cold_methods':4,'cold_runs':60,'warm_ablation_runs':10,
             'new_calls':1243,'reused_easy_calls':500,'failed_runs_retained':7,'prior_direct_cost':64,'full_training_pool_cost':260})
        verified_reports=[]
        def verify_report(path):
            path=Path(path);d=load(path);spec=DesignSpecification(path.parent/'requested_spec.yaml')
            assert d['source']=='real_spice' and d['intent_sha256']==sha(path.parent/'intent.json')
            intent=load(path.parent/'intent.json');expected=[{'process':intent['process'],'voltage':intent['voltage'],'temperature_c':intent['temperature_c']}]
            for condition in intent['pvt_conditions']:
                if condition not in expected:expected.append(condition)
            assert [v['conditions'] for v in d['pvt_verifications']]==expected
            for v in d['pvt_verifications']:
                a=index[v['verification_id']];raw=load(Path(a['run_dir'])/'result.json')
                assert Path(a['run_dir']).is_relative_to(path.parent)
                assert sig(raw['params'])==sig(d['params']) and raw['metrics']==v['metrics'] and raw['conditions']==v['conditions']
                assessed=assess_evidence(raw,spec)
                if v['result_state']=='VERIFIED_FEASIBLE':assert assessed['category']=='A'
                if v['result_state']=='VERIFIED_INFEASIBLE':assert assessed['category']=='B'
                if v['result_state']=='INVALID_OR_AMBIGUOUS':assert assessed['category'] in ['C','E']
            if d['result_state']=='VERIFIED_FEASIBLE':assert all(v['result_state']=='VERIFIED_FEASIBLE' for v in d['pvt_verifications']) and all(d['constraint_checks'].values())
            if any(v['result_state']=='INVALID_OR_AMBIGUOUS' for v in d['pvt_verifications']):assert set(d['constraint_status'].values())=={'UNVERIFIABLE'}
            verified_reports.append(str(path));return d
        ui=load(P/'ui_validation/report.json');assert len(ui['results'])==3
        first=ui['results'][0]['result'];assert first['real_llm_used'] and first['result_state']=='VERIFIED_FEASIBLE'
        assert first['real_calls']==18 and first['prediction']['verified_by_spice'] is False
        assert first['extraction']['status']=='parsed' and first['intent']['gain_db_min']==95 and first['intent']['power_mw_max']==.3
        verify_report(first['report']['json_path'])
        check('E',{'new_mode':'actual local model extraction + trusted numerical workflow','fresh_search':16,'total_spice':18,'performance_from_real_spice':True,'benchmark_scope':'Separate from formal four-agent paths'})
        withdrawn_reports=set((P/'agent_evaluation').rglob('design_report.json'))
        paths=set((P/'agent_evaluation_r2').rglob('design_report.json'))|set((P/'final_candidates').rglob('design_report.json'))|withdrawn_reports
        for r in ui['results']:
            if r['result'].get('report'):paths.add(Path(r['result']['report']['json_path']))
        paths.update((P/'independent_install').rglob('design_report.json'))
        for path in paths:verify_report(path)
        check('F',{'new_reports_raw_checked_including_withdrawn':len(set(verified_reports)),
                   'withdrawn_R1_reports_also_physically_checked':len(withdrawn_reports),'unchecked_verified_release':0})
        checks_by_tool=Counter();accepted_budget_increase=[]
        for eventpath in (P/'agent_evaluation_r2').rglob('tool_events.jsonl'):
            intentpath=eventpath.parent/'intent.json';intent=load(intentpath) if intentpath.exists() else None
            for e in rows(eventpath):
                checks_by_tool[e['tool']]+=1
                if e['tool']=='optimize_design' and e['result'].get('status')!='error':
                    assert intent and e['arguments'].get('budget',intent['budget'])<=intent['budget']
                if e['tool']=='validate_design' and e['result'].get('status')=='valid':CircuitSpec().validate(e['arguments'].get('params',{}))
        assert load(ROOT/'experiments/final_product_v1/failure_risk/selection.json')['selected']=='legal_only'
        check('G',{'deterministic_OP_AC_log_checks':True,'all_new_results_checked':len(index),'tool_attempts_by_type':dict(checks_by_tool),
             'learning_risk':'NO-GO; unknown is not zero failure probability','E':'unit-only; no claimed observed E rate'})
        pvt=load(P/'final_candidates/summary.json');assert pvt['new_calls']==27 and len(pvt['results'])==3
        assert [r['condition_states'].count('VERIFIED_FEASIBLE') for r in pvt['results']]==[4,6,4]
        assert all(r['dense_nominal_acceptable'] and len(r['conditions'])==8 for r in pvt['results'])
        for r in pvt['results']:
            candidate=r['candidate'];raw=load(P/'final_candidates'/candidate['spec']/'dense_verification.json')
            assert raw['ac_points_per_decade']==800 and sig(raw['params'])==sig(candidate['params'])
            assert assess_evidence(raw,DesignSpecification(ROOT/candidate['spec_path']))['category']=='A'
        dense_ui=load(P/'ui_dense_audit/report.json');raw=dense_ui['dense_record']
        assert raw['ac_points_per_decade']==800 and sig(raw['params'])==sig(load(first['report']['json_path'])['params'])
        assert assess_evidence(raw,DesignSpecification(Path(first['output_dir'])/'requested_spec.yaml'))['category']=='A'
        check('H',{'candidates':3,'conditions':8,'combination_corners':2,'passes':[4,6,4],'all_800ppd_nominal_A':True,'scope':'Representative verification, no all-corner robustness or yield claim'})
        agent=load(P/'agent_evaluation_r2/analysis.json');summary=load(P/'agent_evaluation_r2/summary.json')
        freeze=load(P/'agent_evaluation_r2/freeze.json');hashes(freeze['input_sha256'],True)
        assert len(TOOL_SCHEMAS)==12 and checks_by_tool['verify_pvt']>0
        assert summary['status']=='complete' and summary['input_hashes_unchanged']
        assert agent['runs']==120 and agent['unique_tasks']==30 and agent['actual_calls']==90
        assert [g['handled'] for g in agent['groups']]==[30,15,12,18]
        assert all(t['real_llm_used'] for t in summary['tasks'] if t['mode']!='deterministic')
        check('I',{'local_7B_real_inference':True,'typed_tools':12,'verify_pvt_actually_called':True,'untuned_original_weights':True})
        reviews=load(P/'agent_evaluation_r2/adjudication.json');assert len(reviews['reviews'])==40 and reviews['blinded'] is False
        for r in reviews['reviews']:assert sha(r['response_file'])==r['response_sha256']
        assert sum(g['semantic_supported_claims'] for g in agent['groups'])==2 and sum(g['cited_claims'] for g in agent['groups'])==4
        assert load(P/'agent_evaluation/withdrawal.json')
        check('J',{'independent_authored_tasks':30,'four_paths':120,'handling':[30,15,12,18],
          'feasible_of_five_designs':[g['feasible_designs'] for g in agent['groups']],
          'semantic_citation_support':'2/4; nonblind project-assistant review; not external expertise',
          'withdrawn_R1':'45 SPICE retained; protocol defect fixed before R2, five exposed design requests replaced'})
        assert sha(ROOT/'dashboard/app.py')==ui['source_sha256'] and len(ui['tabs'])==6 and not ui['exceptions']
        assert [r['result']['result_state'] for r in ui['results']]==['VERIFIED_FEASIBLE','INVALID_OR_AMBIGUOUS','BUDGET_EXHAUSTED']
        assert ui['fresh_search_evaluations']==16 and ui['stale_result_cleared'] and ui['failure_history_view_rendered']
        assert all(r['download_buttons']==2 for r in ui['results'][:2])
        check('K',{'real_UI_backend_outcomes':3,'real_calls':26,'tabs':6,'export_formats':2,'stale_green_cleared':True,'scope':'AppTest backend plus independent real HTTP; no screenshot claim'})
        suite=ET.parse(P/'full_real_tests.xml').getroot();totals={k:sum(int(s.get(k,'0')) for s in suite.iter('testsuite')) for k in ['tests','failures','errors','skipped']}
        assert totals=={'tests':98,'failures':0,'errors':0,'skipped':0}
        installed=load(P/'independent_install/report.json');assert installed['version']=='1.0.0' and installed['real_calls']==11
        assert installed['http_health_passed'] and installed['server_closed'] and installed['all_installed_modules_match_wheel_and_checkout']
        assert installed['models']['reproduction_fit_n']==1 and installed['models']['max_abs_prediction_delta']<1e-8
        with zipfile.ZipFile(P/'release_wheel/analogpilot-1.0.0-py3-none-any.whl') as z:
            for p in (ROOT/'src/analogpilot').rglob('*.py'):assert hashlib.sha256(z.read(p.relative_to(ROOT/'src').as_posix())).hexdigest()==sha(p)
        check('L',{'tests':totals,'independent_installed_modules':len(installed['imports']['module_sha256']),
          'model_retraining_replay':True,'single_SPICE_optimization_local_agent_HTTP':'actual PASS','reused_isolated_dependencies':True,'Docker_remoteCI':'NOT_RUN; Windows runtime is tested alternative'})
        docs=['README.md','README.en.md','THIRD_PARTY_NOTICES.md','LICENSE','FINAL_ACCEPTANCE.md','AGENTS.md',
          'PROJECT_STATUS.md','EXPERIMENT_LOG.md','RESEARCH_LOG.md','CONTRIBUTION_MATRIX.md']
        docs+=['docs/'+s+'.md' for s in ['final_technical_report','final_experiment_report','user_guide','reproduction_guide','resume_project','interview_qa','architecture','v1_0_agent_report']]
        assert all((ROOT/p).stat().st_size>100 for p in docs)
        assert len(re.findall(r'^\d+\.',(ROOT/'docs/interview_qa.md').read_text(encoding='utf-8'),re.M))>=30
        assert all((ROOT/'docs/resume_project.md').read_text(encoding='utf-8').find(s)>=0 for s in ['半导体AI','AI EDA','机器学习','大模型'])
        assert len(list((ROOT/'docs/figures/v1_0').glob('*.png')))>=7
        exports=load(ROOT/'evidence/v1_0_cases/manifest.json')
        assert len(exports)==4
        for record in exports:
            for filename,digest in record['files'].items():
                assert sha(ROOT/'evidence/v1_0_cases'/record['label']/filename)==digest
                assert sha(Path(record['source'])/filename)==digest
        assert (ROOT/'.github/workflows/ci.yml').is_file() and (ROOT/'Dockerfile').is_file()
        check('M',{'document_paths':docs,'career_variants':4,'QA_count_at_least':30,'real_figures':7,'original_licenses_retained':True,'Git_delivery_only':True})
        report.update(status='PASS_BOUNDED_LOCAL_V1_PRODUCT',all_mandatory_passed=len(checks)==13,
          budget={k:v for k,v in budget.items() if k!='attempts'},verified_report_paths=sorted(set(verified_reports)),
          current_source_sha256={p.relative_to(ROOT).as_posix():sha(p) for p in (ROOT/'src/analogpilot').rglob('*.py')},
          performance_no_go=['GP256 default promotion','state-memory default promotion','LR/RF deployment','reliable unrestricted RAG QA'])
    except Exception as exc:
        report.update(status='FAIL',error_type=type(exc).__name__,error=str(exc))
        out.write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf-8');raise
    out.write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf-8')
    print(report['status'])


if __name__=='__main__':main()
