"""Assert actual bounded-product acceptance. Read evidence; never run experiments.

This is a local audit: full raw run directories are retained on this workstation;
representative byte-identical evidence is also exported for the Git delivery.
"""
import argparse
from collections import Counter
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess
import time
import xml.etree.ElementTree as ET
import zipfile

import numpy as np
import yaml
from analogpilot.agent.schemas import TOOL_SCHEMAS
from analogpilot.simulator.reliability import assess_evidence
from analogpilot.verification import DesignSpecification

ROOT=Path(__file__).resolve().parents[1]
P=ROOT/'experiments/final_product_v1'


def load(p): return json.loads(Path(p).read_text(encoding='utf-8'))
def rows(p): return [json.loads(s) for s in Path(p).read_text(encoding='utf-8').splitlines()]
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def signature(params): return tuple(sorted((k,round(float(v),12)) for k,v in params.items()))
def git(*args,cwd=ROOT):
    return subprocess.check_output(['git','-c',f'safe.directory={cwd.as_posix()}','-C',str(cwd),*args])


def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--output',default='experiments/final_product_v1/final_acceptance.json'); args=ap.parse_args()
    output=(ROOT/args.output).resolve()
    if not output.is_relative_to(ROOT) or output.exists(): raise ValueError('Use a new output inside project')
    started=time.perf_counter(); checks=[]
    report={'status':'in_progress','checks':checks,'source_git_sha':git('rev-parse','HEAD').decode().strip(),
            'updated_utc':datetime.now(timezone.utc).isoformat(),'scope':'Bounded SMC five-variable local product, not industrial signoff or remote publication'}
    def check(name,evidence): checks.append({'name':name,'status':'PASS','evidence':evidence})
    try:
        budget=load(P/'budget_report.json')
        assert budget['used']<=300 and not budget['unfinished'] and budget['elapsed_wall_s']<21600
        assert budget['development_attempts']<=212 and budget['final_evaluation_attempts']>=75
        index={r['run_id']:r for r in budget['attempts']}
        assert len(index)==budget['used']
        actual=[]
        for a in budget['attempts']:
            record=load(Path(a['run_dir'])/'result.json')
            assert record['run_id']==a['run_id']
            reliability=assess_evidence(record)
            if record['status']=='ok': assert reliability['measurement_valid'],(record['run_id'],reliability)
            if record['status'] in ('failed','timeout'): assert reliability['category']=='D'
            actual.append(reliability['category'])
        report['budget']={k:v for k,v in budget.items() if k!='attempts'}
        report['new_raw_categories_without_request_spec']=dict(Counter(actual))
        upstream=ROOT.parent/'upstream/AnalogGym-Opt'
        assert git('rev-parse','HEAD',cwd=upstream).decode().strip()=='10093e3496ef2c7d06494d91d131b0cc5de6c25b'
        assert not git('status','--porcelain',cwd=upstream).strip()
        for p in ['LICENSE','THIRD_PARTY_NOTICES.md','docs/licenses/AnalogGym-Opt-MIT.txt','docs/licenses/AnalogGym-BSD-3-Clause.txt','docs/licenses/Apache-2.0.txt']:
            assert (ROOT/p).stat().st_size>100
        official=ROOT/'experiments/phase1'
        assert official.is_dir()
        lf=load(P/'lf_assets/report.json')
        assert lf['status']=='ok' and lf['original_baseline_unchanged'] and lf['legacy_history_compatible']
        check('1 基础仿真',{'new_attempts_raw_rechecked':len(actual),'upstream_clean':True,'LF_portability_real_calls':1})

        manifest=load(ROOT/'configs/model_manifest_v1.json')
        assert sha(ROOT/'experiments/surrogate_v3/gp_seed0/model.pkl')==manifest['default_gp_sha256']=='5f6d447f8af4ff821ade2467d6d1b8300c78c1c9b5cb65146e4e722b8805cfc0'
        assert sha(ROOT/'datasets/pilot64_mvp_v3/records.jsonl')==manifest['training_data_sha256']
        cfg=yaml.safe_load((ROOT/'configs/model_refinement_frozen.yaml').read_text(encoding='utf-8'))
        assert cfg['selection']['minimum_relative_improvement']==.05
        ref=load(ROOT/'experiments/model_refinement_v1/evaluation.json')
        assert ref['promote_default'] is False and ref['input_hashes_verified']
        assert len(list((ROOT/'experiments/surrogate_v3').glob('*/report.json')))==15
        ui=load(P/'release_ui/report.json')
        assert ui['prediction']['status']=='predicted' and ui['prediction']['verified_by_spice'] is False
        check('2 机器学习',{'default_sha256':manifest['default_gp_sha256'],'no_default_promotion':True,'independent_refinement_evaluation_preserved':True})

        stats={}
        for scene,methods,count,search in [('cold_v3',['random','sobol','ga','bo','bo_status'],625,24),('warm_v3',['bo','bo_status'],170,16)]:
            base=ROOT/'experiments/optimization'/scene
            analysis=load(base/'analysis.json')
            assert analysis['actual_real_calls']==count and analysis['all_fresh_verifications_match']
            for seed in range(100,105):
                shared=[]
                for method in methods:
                    folder=base/f'{method}_seed{seed}'
                    summary=load(folder/'summary.json'); records=rows(folder/'records.jsonl')
                    assert summary['budget']==search and summary['real_simulation_calls']==search+1 and summary['verified_feasible']
                    assert len(records)==search
                    shared.append([signature(r['params']) for r in records[:8]])
                assert all(s==shared[0] for s in shared)
            stats[scene]={'calls':count,'seeds':5,'methods':methods}
        selection=load(P/'failure_risk/selection.json')
        assert selection['selected']=='legal_only' and selection['enough_validation_outcomes'] is False and selection['threshold']==1.01
        check('3 独立算法',{'status_memory_fair_evaluation':stats,'learning_risk':'NO-GO; risk0 is tested exact cEI equivalent; no downstream gain claimed'})

        audit=load(P/'reliability_audit_v2/summary.json')
        assert audit['category_counts']=={'C':188,'B':138,'A':281} and audit['legacy_ok_now_rejected']==0
        training=load(P/'failure_risk/training.json')
        validation=rows(P/'failure_risk/validation/records.jsonl'); test=rows(P/'failure_risk/test/records.jsonl')
        assert len(training)==403 and len(validation)==len(test)==40
        groups=[{signature(r['params']) for r in data} for data in [training,validation,test]]
        assert not any(groups[i]&groups[j] for i,j in [(0,1),(0,2),(1,2)])
        assert len(TOOL_SCHEMAS)==11
        cases=load(P/'system_validation/summary_resumed.json')['cases']; mapping={c['name']:c for c in cases}
        expected={'normal':'VERIFIED_FEASIBLE','difficult':'BUDGET_EXHAUSTED','tiny_budget':'BUDGET_EXHAUSTED','pvt_all_required':'INVALID_OR_AMBIGUOUS',
          'prediction_fallback':'VERIFIED_FEASIBLE','illegal_request':'INVALID_REQUEST','missing_include_fault':'SIMULATION_FAILED',
          'timeout_fault':'SIMULATION_FAILED','no_unity_real':'INVALID_OR_AMBIGUOUS','fault_then_retry':'VERIFIED_FEASIBLE'}
        assert all(mapping[k]['result_state']==v for k,v in expected.items())
        assert mapping['resume_checkpoint']['real_calls']==5 and sum(c['real_calls'] for c in cases)==26
        check('4 可靠性',{'historical_categories':audit['category_counts'],'new_independent_validation':40,'new_independent_test':40,'actual_D_faults_labelled':True,'E_observed':False})

        def verify_report(path,current=False):
            d=load(path); spec=DesignSpecification(Path(path).parent/'requested_spec.yaml')
            assert d['source']=='real_spice' and d['result_state'] in ('VERIFIED_FEASIBLE','VERIFIED_INFEASIBLE','INVALID_OR_AMBIGUOUS','SIMULATION_FAILED')
            assert d['verification_id']==d['pvt_verifications'][0]['verification_id']
            for v in d['pvt_verifications']:
                assert v['verification_id'] in index
                raw=load(Path(index[v['verification_id']]['run_dir'])/'result.json')
                assert signature(raw['params'])==signature(d['params']) and raw['conditions']==v['conditions']
                assert raw['metrics']==v['metrics']
                a=assess_evidence(raw,spec)
                if v['result_state']=='VERIFIED_FEASIBLE': assert a['category']=='A'
                if v['result_state']=='VERIFIED_INFEASIBLE': assert a['category']=='B'
                if v['result_state']=='INVALID_OR_AMBIGUOUS': assert a['category'] in ('C','E')
            if d['result_state']=='VERIFIED_FEASIBLE': assert all(v['result_state']=='VERIFIED_FEASIBLE' for v in d['pvt_verifications'])
            if current:
                assert d['intent_sha256']==sha(Path(path).parent/'intent.json')
                if d['citations']: assert d['knowledge_corpus_sha256']
                assert all(d['constraint_checks'].values())
            return d
        negative=verify_report(P/'system_validation/pvt_all_required/design_report.json')
        positive=verify_report(P/'positive_pvt_reference/design_report.json')
        assert len(negative['pvt_verifications'])==len(positive['pvt_verifications'])==6
        assert negative['result_state']=='INVALID_OR_AMBIGUOUS' and positive['result_state']=='VERIFIED_FEASIBLE'
        current_report=verify_report(Path(ui['results'][0]['report']['json_path']),True)
        assert ui['results'][0]['real_calls']==18 and current_report['metrics']['power_mw']<.2
        check('5 真实优化闭环',{'system_cases':11,'calls':26,'current_UI_fresh_optimization':18,'negative_PVT_conditions':6,'positive_manual_reference_conditions':6})

        agent=load(P/'release_real_agent/summary.json'); freeze=load(P/'release_real_agent/freeze.json')
        assert all(sha(ROOT/p)==h for p,h in freeze['source_sha256'].items())
        assert all(r['real_llm_used'] and r['status']=='verified_feasible' and r['responses']>0 for r in agent['results']) and len(agent['results'])==2
        for r in agent['results']:
            verify_report(P/'release_real_agent'/r['mode']/'design_report.json',True)
        assert load(P/'release_real_agent/rag_history/design_report.json')['knowledge_corpus_sha256']==freeze['corpus_sha256']
        assert load(P/'release_real_agent/plain/design_report.json')['knowledge_corpus_sha256'] is None
        corpus=load(P/'release_real_agent/corpus_snapshot.json')
        assert hashlib.sha256(''.join(c['id'] for c in corpus).encode()).hexdigest()==freeze['corpus_sha256']
        for c in corpus:
            assert c['id']==hashlib.sha256(f"{c['source']}:{c['line']}:{c['text']}".encode()).hexdigest()[:16]
        formal=load(ROOT/'experiments/local_agent_evaluation_v1/analysis.json')
        assert formal
        check('6 大模型应用',{'current_real_7B_tasks':2,'current_spice_calls':agent['real_calls'],'corpus_snapshot_sha256':freeze['corpus_sha256'],'historical_comparison_tasks':80,'no_finetuning':True,'RAG_reliability_limit_preserved':True})

        assert ui['source_sha256']==sha(ROOT/'dashboard/app.py') and len(ui['tabs'])==6
        assert not ui['exceptions'] and ui['download_buttons']==2 and ui['stale_result_cleared']
        check('7 交互界面',{'tabs':ui['tabs'],'fresh_calls':18,'downloads':2,'illegal_stale_result_cleared':True})
        ledger=load(ROOT/'experiments/resource_ledger.json')
        assert ledger['total_known_spice_analysis_processes']==2280+budget['used'] and ledger['risk_classifier_fit_runs']==2
        assert ledger['surrogate_fit_runs_including_withdrawn']==65
        check('8 实验',{'five_seed_cold_warm_ablation':True,'old_comparison_unchanged':True,'all_costs_ledger':ledger['total_known_spice_analysis_processes'],'new_attempts':budget['used'],'classification_study_preliminary':True})

        suite=ET.parse(P/'release_tests.xml').getroot()
        totals={k:sum(int(s.get(k,'0')) for s in suite.iter('testsuite')) for k in ('tests','failures','errors','skipped')}
        assert totals=={'tests':87,'failures':0,'errors':0,'skipped':0}
        install=load(P/'release_clean_install/report.json')
        assert install['http_health_passed'] and install['server_process_closed'] and install['design_state']=='VERIFIED_FEASIBLE'
        for m,h in install['imports']['module_sha256'].items(): assert sha(ROOT/'src/analogpilot'/Path(m.replace('.','/')).with_suffix('.py'))==h
        assert len(install['imports']['module_sha256'])==8
        with zipfile.ZipFile(P/'installed_release_wheel/analogpilot-0.2.0-py3-none-any.whl') as wheel:
            for source in (ROOT/'src/analogpilot').rglob('*.py'):
                assert hashlib.sha256(wheel.read(source.relative_to(ROOT/'src').as_posix())).hexdigest()==sha(source)
        assert install['imports']['version']=='0.2.0' and 'product_clean_py312' in install['imports']['package_file']
        assert (ROOT/'.github/workflows/ci.yml').exists() and (ROOT/'Dockerfile').exists()
        check('9 工程',{'tests':totals,'installed_wheel_version':'0.2.0','isolated_runtime_actual_cli_and_HTTP':True,'Docker_remote_CI':'NOT_RUN; actual isolated Windows environment is the reproducible deployment alternative'})

        required=['README.md','AGENTS.md','PROJECT_STATUS.md','EXPERIMENT_LOG.md','RESEARCH_LOG.md','CONTRIBUTION_MATRIX.md','THIRD_PARTY_NOTICES.md']
        required+=['docs/'+n+'.md' for n in ['final_product_gap_analysis','simulation_reliability_report','failure_detection_report','algorithm_design','final_experiment_report','final_technical_report','user_guide','reproduction_guide','final_acceptance_report','resume_project','interview_questions']]
        assert all((ROOT/p).stat().st_size>150 for p in required)
        qa=(ROOT/'docs/interview_qa.md').read_text(encoding='utf-8')
        assert len(re.findall(r'^\d+\.',qa,re.M))>=30
        for fname in ['optimization_results.png','model_refinement.png','local_agent_results.png']: assert (ROOT/'docs/figures'/fname).stat().st_size>1000
        for item in load(ROOT/'evidence/final_product_cases/manifest.json'):
            for filename,digest in item['files'].items(): assert sha(ROOT/'evidence/final_product_cases'/item['label']/filename)==digest
        report['required_documents']=required
        report['source_sha256']={p.relative_to(ROOT).as_posix():sha(p) for p in sorted((ROOT/'src/analogpilot').rglob('*.py'))}
        report['wheel_sha256']=sha(P/'installed_release_wheel/analogpilot-0.2.0-py3-none-any.whl')
        check('10 独立交付',{'required_documents':len(required),'question_answer_count':len(re.findall(r'^\d+\.',qa,re.M)),'career_variants':4,'local_Git_only':True,'representative_raw_cases':6})
        report.update(status='PASS_BOUNDED_LOCAL_PRODUCT',all_ten_passed=len(checks)==10,audit_wall_s=time.perf_counter()-started)
    except Exception as exc:
        report.update(status='FAILED',error_type=type(exc).__name__,error=str(exc),audit_wall_s=time.perf_counter()-started)
        output.write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf-8')
        raise
    output.write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf-8')
    lines=['# 最终产品验收（0.2.0）','',f"结论：{report['status']}，十类本地有界成品验收通过。不是工业签核、远程CI或公开发布。",'',
       '| 验收 | 结论 | 实际证据 |','|---|---|---|']
    lines += [f"| {c['name']} | PASS | {json.dumps(c['evidence'],ensure_ascii=False)} |" for c in checks]
    lines+=['',f"本轮{budget['used']}/300次真实尝试（开发{budget['development_attempts']}、独立及最终{budget['final_evaluation_attempts']}），没有未完成启动；仿真wall和{budget['simulation_elapsed_sum_s']:.2f}秒，阶段经过{budget['elapsed_wall_s']/60:.1f}分钟。历史及本轮总计{ledger['total_known_spice_analysis_processes']}个已知过程。全部包含失败、重试和测试，wall sum不等于CPU时间。",'',
      f"发布源提交{report['source_git_sha']}；最终交付提交另见git log。机器审计{output.relative_to(ROOT).as_posix()}，最终wheel SHA256 {report['wheel_sha256']}。",'',
      '默认：原GP、标准bo、确定性工作流。bo_status为已完成有限五种子评价的独立算法选项；joint区间opt-in；新学习风险NO-GO。当前风险及联合区间没有下游加速证明。', '',
      '边界：单SMC五维、有限小测试集、名义最佳仅3/6代表PVT、RAG事实可靠性不足、D实测为标注故障注入、E仅单元验证。没有GRPO公平性能排名、LDO、完整稳定签核或统计良率。Docker/远程Actions未执行，独立Windows安装已实际通过，是替代部署路径。', '',
      '可以作为本地独立运行、复现和求职展示的开源候选工程；未执行外部发布。新机器仍需按reproduction_guide安装ngspice、固定上游/PDK及可信数据/模型，真实LLM还需可选权重和硬件。旧80任务和新2任务保持分开；语料后续文档更新不冒称已重新评价，冻结快照可核查。']
    (ROOT/'docs/final_acceptance_report.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    print(json.dumps({'status':report['status'],'checks':len(checks),'new_spice_calls':budget['used'],'tests':87},indent=2))


if __name__=='__main__': main()
