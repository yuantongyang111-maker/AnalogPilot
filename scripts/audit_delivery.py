"""Fail closed on missing final deliverables; only inspect saved real evidence."""
from datetime import datetime
import hashlib
import json
from pathlib import Path
import subprocess
import xml.etree.ElementTree as ET

ROOT=Path(__file__).resolve().parents[1]
PIN='10093e3496ef2c7d06494d91d131b0cc5de6c25b'


def load(path): return json.loads((ROOT/path).read_text(encoding='utf-8'))


def main():
    required=['README.md','README.en.md','AGENTS.md','PROJECT_STATUS.md','EXPERIMENT_LOG.md',
      'RESEARCH_LOG.md','CONTRIBUTION_MATRIX.md','LICENSE','THIRD_PARTY_NOTICES.md','Dockerfile',
      'pyproject.toml','.github/workflows/ci.yml','launch_demo.ps1','dashboard/app.py',
      'docs/upstream_analysis.md','docs/circuit_basics.md','docs/contribution_matrix.md','docs/environment.md',
      'docs/reproduction_report.md','docs/dataset_report.md','docs/surrogate_report.md',
      'docs/algorithm_design.md','docs/optimization_report.md','docs/pvt_report.md','docs/agent_report.md',
      'docs/technical_report.md','docs/architecture.md','docs/resume_projects.md','docs/interview_qa.md',
      'docs/mcp_reference.md','docs/local_model_setup.md','scripts/generate_dataset.py',
      'scripts/train_surrogate.py','tests/test_simulator.py']
    required += ['src/analogpilot/'+p for p in ('circuits','simulator','datasets','surrogate','optimization',
                  'active_learning','verification','agent','rag','reporting')]
    assert all((ROOT/p).exists() for p in required),'Required artifact missing'
    upstream=ROOT.parent/'upstream/AnalogGym-Opt'
    def git(*args,where=ROOT):
        return subprocess.check_output(['git','-c',f'safe.directory={where.as_posix()}',
                                        '-C',str(where),*args],text=True).strip()
    assert git('rev-parse','HEAD',where=upstream)==PIN
    assert git('status','--porcelain',where=upstream)==''
    data=ROOT/'datasets/pilot64_mvp_v3/records.jsonl'
    assert hashlib.sha256(data.read_bytes()).hexdigest()=='5db237fa8b506fe78b90162f4604293f7731fe356bccef4bca1fd2cf9d4d0e51'
    qa=load('datasets/pilot64_mvp_v3/qa.json')
    assert qa['training_allowed'] and qa['successful']==54 and qa['failed']==10
    assert not qa['design_split_overlap'] and qa['failed_logs_retained']
    models=list((ROOT/'experiments/surrogate_v3').glob('*/report.json'))
    assert len(models)==15 and {load(p.relative_to(ROOT))['kind'] for p in models}=={'gp','xgboost','mlp'}
    cold=list((ROOT/'experiments/optimization/cold_v3').glob('*/summary.json'))
    warm=list((ROOT/'experiments/optimization/warm_v3').glob('*/summary.json'))
    assert len(cold)==25 and len(warm)==10
    for p in cold+warm:
        assert (p.parent/'records.jsonl').exists() and (p.parent/'final_verification.json').exists()
    assert load('experiments/final_audit_v3/audit.json')['passed']
    assert load('experiments/pvt_v3/summary.json')['real_calls']==18
    manifest=load('evidence/manifest.json')
    count=0
    for row in manifest:
        for name,digest in row['files'].items():
            assert hashlib.sha256((ROOT/'evidence'/row['label']/name).read_bytes()).hexdigest()==digest
            count+=1
    assert len(manifest)==7 and count==63
    formal=load('experiments/local_agent_evaluation_v1/summary.json')
    audit=load('experiments/local_agent_evaluation_v1/analysis.json')
    assert formal['status']=='complete' and formal['input_files_unchanged']
    assert audit['tasks_audited']==80 and audit['fresh_feasible_reports_audited']==61
    assert audit['all_real_call_counts_match_raw_records'] and audit['all_released_metrics_and_parameters_match_spice']
    assert len(load('experiments/spec_extraction_local_v1/summary.json')['results'])==30
    assert load('experiments/knowledge_diagnosis_local_v1/review_audit.json')['answers_reviewed']==24
    mcp=load('experiments/upstream_mcp_api_v1/reference.json')
    assert mcp['upstream_worktree_clean_after'] and mcp['transport']=='real stdio MCP' and mcp['spice_calls']==0
    suites=ET.parse(ROOT/'experiments/final_tests_v1.xml').getroot()
    suite=suites.find('testsuite')
    assert int(suite.attrib['tests'])==34 and int(suite.attrib['failures'])==0 and int(suite.attrib['errors'])==0
    demo=load('experiments/final_demo_validation_v1/report.json')
    assert len(demo['results'])==2
    assert all(not r['exceptions'] and r['result']['status']=='verified_feasible' for r in demo['results'])
    assert [r['result']['real_llm_used'] for r in demo['results']]==[False,True]
    assert len([x for x in (ROOT/'docs/interview_qa.md').read_text(encoding='utf-8').splitlines()
                if x.split('.',1)[0].isdigit()])>=30
    ledger=load('experiments/resource_ledger.json')
    assert ledger['total_known_spice_analysis_processes']>=2198 and ledger['paid_api_calls']==0
    summary={'time':datetime.now().astimezone().isoformat(),'source_commit_at_audit':git('rev-parse','HEAD'),
      'audit_script_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
      'source_version_note':'HEAD before delivery-document commit; exact audit script bytes hashed, final commit identified by Git history.',
      'scope':'Saved real evidence and deliverable checks, no new simulations or model calls',
      'required_artifacts_checked':len(required),'ten_deliverable_categories':'passed_with_documented_limits',
      'upstream_sha':PIN,'upstream_worktree_clean':True,'dataset_sha256':hashlib.sha256(data.read_bytes()).hexdigest(),
      'current_surrogate_fits':len(models),'cold_runs':len(cold),'warm_runs':len(warm),
      'shareable_raw_evidence_files_hashed':count,'formal_agent_tasks':80,'fresh_report_audits':61,
      'spec_extraction_cases':30,'knowledge_answers_reviewed':24,'pytest_tests_passed':34,
      'streamlit_paths_verified':2,'total_known_spice_processes':ledger['total_known_spice_analysis_processes'],
      'universal_algorithm_acceleration_goal_achieved':False,'reliable_rag_expert_qa_demonstrated':False,
      'docker_built':False,'remote_ci_executed':False,'github_published':False,
      'note':'Negative scientific outcomes accepted by requested scope; not industrial signoff or external benchmark.'}
    (ROOT/'experiments/final_acceptance.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
    rows=[
      ('1. 固定版本/许可证/真实复现','PASS：固定SHA、独立干净稀疏基线、许可证及第三方边界、官方SMC两偏置/CFCC真实结果。论文全文不可得，不声称全文复现。'),
      ('2. 真实监督数据','PASS：128独立设计、64次加密重验；当前54ok/10ambiguous，35/8/11分组，数据哈希通过。'),
      ('3. 三种代理','PASS：GP/XGB/CPU MLP各5初始化、真实测试与不确定性/成本报告；学习曲线20fits。区间欠覆盖。'),
      ('4. 标准约束BO闭环','PASS：冻结规格、5种子标准BO、真实最终复验；无代理预测冒充通过。'),
      ('5. 独立改进与公平评价','PASS（有界/负结果）：局部Beta平滑拒绝状态记忆独立实现；冷启动三胜两负，warm四胜一负，同预算/同先验；普遍减少调用/时间的算法目标未达成。'),
      ('6. 对照/消融/失败','PASS：cold25run/625call，warm10run/170newcall；去status项为成对消融；全部失败/撤回保留；80任务真实Agent四路径消融。GRPO未训练，无伪造分数。'),
      ('7. 真实优化结果','PASS：400→800ppd审计、7组63文件hash；最佳名义0.125728mW，6代表角中3通过，不是鲁棒最优或良率。'),
      ('8. Agent与专业RAG','PASS（可靠性有限）：真实7B NF4、9typed工具、BM25/稀疏向量/RRF、结构化历史、MCP stdio元数据复用；80任务20/17/11/13，30解析、24知识回答；不宣称RAG稳定提升。'),
      ('9. API/CLI/测试/演示','PASS：Python/CLI/YAML、隔离并行/缓存/超时/日志；34测试通过，两种Streamlit入口各完成新真实复验和报告导出。Docker/Actions配置提供但未执行，不等同浏览器截图验收。'),
      ('10. 独立Git/复现/求职材料','PASS：本地Git阶段提交、中英README、报告/图表/流程图、贡献表、三类简历、40道问答。未发布远程。')]
    text='# 最终验收审计\n\n'+summary['time']+'。十类交付已通过有边界验收；用户允许严格验证的负结果，未将研究改进包装为普遍加速。原外部模型阻塞已解决。机器检查：experiments/final_acceptance.json；检查命令：python scripts/audit_delivery.py。\n\n'
    text+='| 最终条件 | 证据与判定 |\n|---|---|\n'+'\n'.join(f'| {a} | {b} |' for a,b in rows)
    text+='''\n\n真实模型正式源65a35d9f3eb0cc88bd71025ef45de2af2539e007；审计/UI源59479bfe0429954356391f0a449950263ac80140。末次验收文档提交见Git log，不虚构未来SHA。当前语料在正式实验结束后更新，原快照和输入hash保存，不能将新版语料结果归为旧实验。所有阶段命令、成本与失败见EXPERIMENT_LOG、RESEARCH_LOG、各阶段报告及resource_ledger。

2198个已知SPICE分析过程，含失败/撤回/重验/测试；1,617,928输入与64,501输出Token是保存响应之和，失败未报告请求的成本未知，不能认为免费。独立代理50fits不含BO在线更新；CPU/GPU墙钟和启动分开。无付费API/LLM微调/云资源。清理确认无用缓存和副本405,346,096bytes（约386.57MiB），保留原始失败/模型/基线；见cleanup*.json。

范围限制：主线单拓扑五变量、11点测试集、有限AC采样与6代表PVT，非完整环路稳定性/版图/制造签核。知识评分是非盲项目助手裁定，非独立人工或外部基准；引用支持3/8提示不能信任自由专业回答。最终数值报告受真实仿真句柄约束。第二LDO、500–2000点、dense embedding、多Agent/模型微调均为门控后的可选扩展，未执行。Docker daemon与远程仓库不可用，构建/远程CI/发布未完成且不声称成功；外部API兼容性也未测。

停止依据：已完成有界第一版全部十类交付与公平负结果评价，不因结果不理想增加预算或放宽冻结条件。若继续追求普遍成本收益，应另立预冻结任务/数据划分与预算；若要Docker/远程CI/公开发布，需要对应基础设施及发布授权。完整论文需合法可访问全文再核验，不绕过访问控制。\n'''
    (ROOT/'docs/acceptance_audit.md').write_text(text,encoding='utf-8')
    print(json.dumps(summary,indent=2))


if __name__=='__main__': main()
