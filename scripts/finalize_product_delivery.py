"""Update current handoff from a successful audit. No experiment execution."""
from datetime import datetime
import json
from pathlib import Path
import subprocess

ROOT=Path(__file__).resolve().parents[1]


def main():
    p=ROOT/'experiments/final_product_v1'
    audit=json.loads((p/'final_acceptance_v2.json').read_text(encoding='utf-8'))
    assert audit['all_ten_passed'] and audit['status']=='PASS_BOUNDED_LOCAL_PRODUCT'
    budget=json.loads((p/'budget_report.json').read_text(encoding='utf-8'))
    cleanup=json.loads((ROOT/'docs/cleanup_product.json').read_text(encoding='utf-8-sig'))
    git=['git','-c',f'safe.directory={ROOT.as_posix()}','-C',str(ROOT)]
    commits=subprocess.check_output(git+['log','-8','--format=%h %s']).decode().strip()
    now=datetime.now().astimezone().isoformat()
    status=f'''# AnalogPilot 当前状态：0.2.0 本地成品验收通过

更新时间：{now}。完整外部目标已按十类强制验收核查，状态PASS_BOUNDED_LOCAL_PRODUCT，证据[final_acceptance_report](docs/final_acceptance_report.md)、机器审计experiments/final_product_v1/final_acceptance_v2.json。可以独立本地运行、复现、演示及用于求职；仅本地Git交付，未公开发布。旧MVP与旧模型研究状态保留在下方作为历史，不代表当前工具数/测试数。

- 默认：原GP（SHA5f6d447f…）、标准约束BO、确定性控制器。后续模型改善4.72%仍未达冻结5%，没有替换默认或利用旧blind再调参。联合校准opt-in，覆盖12/23→23/23伴随3.95倍区间，非100%准确率。
- 新可靠性：OP/AC/日志交叉核验，A真实可行/B性能不达/C歧义/D执行失败/E异常OP分开；607历史记录侧审计，D真实故障注入标注，E仅单元覆盖。默认GP预测不承担失败判定。
- 新风险研究：403历史训练，40新验证仅2无效未达最低5，学习风险NO-GO；40新测试4无效只做诊断，不挑测试最优部署。risk_known=false。取消risk0与标准BO无差别的130次重复对照，无新风险优化收益宣称。
- 独立算法：状态记忆已有五种子cold三胜两负、warm四胜一负；625/170次正式调用与先验成本保留，没有同目标仿真次数/普遍速度收益证明。
- 产品：功耗/目标/总预算/PVT结构化规格、意图冻结、11typed工具、预测范围/哈希/回退、缓存校验、重试与检查点、全部预声明角真实句柄、六页面交互和两种报告导出。
- 当前验收：87项测试全部通过且无跳过；当前界面18次新搜索、0.129446mW；真实7B plain10次/rag_history1次完成；11系统场景26次包含困难/非法/预算/歧义/故障/恢复；人工参考6代表角通过，非自动鲁棒最优。
- 部署：独立空site-packages环境安装0.2.0wheel，8模块SHA和全部wheel源码匹配，真实CLI及HTTP服务启动/关闭通过；独立LF资产实际SPICE通过。Docker/远程CI没有执行，用已实测Windows独立环境作为部署替代。
- 资源：本轮{budget['used']}/300真实尝试（开发{budget['development_attempts']}、独立/最终{budget['final_evaluation_attempts']}），0未完成；累计已知{budget['historical_plus_new_known_spice_processes']}个过程；65独立代理fits+2分类器fits，在线BO另计。预算内结束，不为用满额度重复实验。
- 清理：本轮确认无用缓存/冗余wheel/构建/空文件{cleanup['removed_bytes']:,}bytes；最终wheel、干净运行时、上游、全部失败/负结果与原始证据保留。6新代表案例47原始文件按哈希共享。

启动：`..\\tools\\product_clean_py312\\python.exe -m streamlit run dashboard/app.py --server.address 127.0.0.1 --server.port 8501`。完整中文需求演示见docs/user_guide.md；安装见reproduction_guide；13问题技术报告、四岗位经历、50题问答已更新。

未达到且不伪装：新风险模型准入、普遍优化加速、全环路稳定性/统计良率、LDO/GRPO公平排名、可靠无限制专业问答、Docker/远程CI。历史最优仅3/6PVT；开源7B只是固定权重量化推理，没有微调/再训练。以上为明确研究边界，不影响本版声明范围内十类验收。

当前源发布提交42a098a，最终文档/证据提交以git log为准，不在文件内虚构自身未来SHA。继续开发须新冻结假设、独立holdout及预算，不重用已解封测试选型、不擅自发布。

---

'''
    target=ROOT/'PROJECT_STATUS.md'
    old=target.read_text(encoding='utf-8')
    if '# AnalogPilot 当前状态：0.2.0 本地成品验收通过' not in old:
        target.write_text(status+old,encoding='utf-8')
    log=f'''
## Final product 0.2.0 — 2026-12-02

Completed P0 reliability+new risk study, P1 structured power/totalbudget/PVT/fresh reports/retry/resume and P2 six-page UI/11tools/current real7B/isolated installation/docs. DefaultGP,5%gate and oldblind intact. New learningrisk NO-GO (validation2invalid<5), new test4invalid diagnostic; cancelled130no-op cEI comparisons rather than manufacture benefit. Existing cold/warm five-seed state-memory remains independent algorithm evidence.

Actual commands (python312 in tasktools; all new real-SPICE commands set ANALOGPILOT_CAMPAIGN_DIR=experiments/final_product_v1, explicit stage and final flag):

```text
scripts/audit_simulation_reliability.py
scripts/failure_risk_study.py prepare|fit|validation|select|test|evaluate_test (sequential stages; original frozen source ac66ef0)
scripts/validate_product_system.py; --resume (original failed PVT expectation preserved)
python -m pytest tests -q --junitxml=experiments/final_product_v1/release_tests.xml --basetemp=experiments/final_product_v1/release_test_tmp (ANALOGPILOT_REAL_TEST=1)
python -m pip wheel . --no-deps --no-build-isolation --wheel-dir experiments/final_product_v1/installed_release_wheel
python -m pip --python ../tools/product_clean_py312/python.exe install --force-reinstall --no-deps experiments/final_product_v1/installed_release_wheel/analogpilot-0.2.0-py3-none-any.whl
scripts/validate_clean_install.py --output experiments/final_product_v1/release_clean_install
scripts/validate_product_ui.py --output experiments/final_product_v1/release_ui
scripts/validate_product_agent.py --output experiments/final_product_v1/release_real_agent
scripts/campaign_status.py; scripts/update_resource_ledger.py; scripts/export_product_evidence.py
scripts/audit_final_product.py --output experiments/final_product_v1/final_acceptance_v2.json
```

Final87passed19.77s,0skip; UI18SPICE/VERIFIED_FEASIBLE0.129446mW+2downloads+illegalclears; real7Btwo tasks11SPICE; fullsystem11cases26SPICE plus manually specified positive6PVT. Isolated installedmodule8SHA/allwheel37sourceSHA,CLIreal1call,HTTPhealthythenprocessclosed. RawOP/AC/temperature/power/new attempts rechecked. LFcheckout1actualSPICE, notLinuxexecution. Newattempts{budget['used']}/300, development{budget['development_attempts']} final{budget['final_evaluation_attempts']}, simwallsum{budget['simulation_elapsed_sum_s']:.6f}s; total2486known. LR/RFfit0.0045875+0.1177756s, noGP/LLMretraining. Failed auditv1 usedwrongfieldname, preserved; correctedtoactualintent_sha256 and plainmode nullcorpus, noassertionweakened. Product installation officialPyPIslowinterruptedthenHTTPSmirror, exactURLs/hasheslocked, noTLSdisabled/systemchange.

Files: src simulator/reliability,budget,ngspice; agent tools/schemas/workflow/parsing/llm; optimization search/risk; circuits identities; sixpage dashboard; configs; reliability/product/asset tests; final_product_v1 actualrecords/logs/JUnit/cleaninstall/corpusfreeze/wheel; 18required docs,50Q&A,4career variants, truefigures. Cleanup{cleanup['removed_bytes']}bytes recorded docs/cleanup_product.json; supersededwheelhashes kept, rawfailures/model/baselines retained. Existing baseline staysclean; noexternalpush/APIpayment.

GO: all10boundedlocalproductchecks, reproduciblelocaldemo/careeruse. NO-GO: learnedriskdeployment/defaultGPpromotion/generalcall-timeimprovement/robustyield/RAGexpertclaims. Docker/remoteCI remainNOT_RUN with realWindowsalternativepassed. Nextstage: optionalexternalfresh-machine/remoteCI validation or a NEW frozen reliability hypothesis; no remaining mandatory work inside declared product scope. Milestone commits:

```text
{commits}
```
'''
    logfile=ROOT/'EXPERIMENT_LOG.md'
    if '## Final product 0.2.0 — 2026-12-02' not in logfile.read_text(encoding='utf-8'):
        with logfile.open('a',encoding='utf-8') as f: f.write(log)
    research='''
## R8 — presimulation validity risk and bounded product delivery

Hypothesis: parameter-only LR/RF or frozenGP uncertainty can prioritize measurement-valid candidates while avoiding leakage from SPICE metrics. Freeze ac66ef0:403unique cold-history labels (A188/B84valid,C131invalid); independent40validation +40test, oldblind not reused. ValidationA29/B9/C2 fails minimum5invalid gate, so legal_only retained. TestA26/B10/C4: at fixed0.5 LRprecision.6 recall.75 F1.667 AP.830, RF.4/.5/.444/.736, GPproxy.308/1/.471/.336; valid misreject2/36,3/36,9/36. These are diagnostics with4invalid, not five-cohort statistical evidence or permission to select LR after test. No topups/threshold relaxation. No D/E population claim; D tested via labelled real faults, Eunitonly.

The new candidate acquisition logcEI+log(max(.05,1-risk)), everyfifth adaptive step ignoring risk, is independently implemented and tested. Deploymentgatefailed =>risk0 exactly standardcEI, so planned130newBOcalls cancelled as scientifically redundant; no downstream risk improvement claimed. State-memory remains evaluated independent algorithm, cold3wins2losses/warm4wins1loss; shared-prior and removed-memory ablations preserved. DefaultGP/standardBO/deterministicworkflow remain. This is one hypothesis-driven round, stop without fishing.

P0 established distinct A/B/C/D/E, rawOP/AC/log checks, supply/TEMP/units and failure evidence; 607historical sidecar classifications, no oldok rejected, realzero/multicross and processfault scenarios. Engineering closes real scope/power/totalbudget/PVT/freshverification, predictionfallback, intent/hash/cache protection, retries/resume, sixfunctionalpages and11tools. Final87real-inclusive tests pass. Current7Bplain10calls/history1call both report; historical80tasks and negativeRAG conclusions unchanged. Frozen corpus/source snapshot differentiates current smoke from historical benchmark. Independent emptydependency Windows runtime installed exactwheel, CLI1realcall/HTTPstartpassed; Linux/Docker/remoteCI not claimed.

Bounded goal now passes ten evidence-based local acceptance categories, including honest negative scientific results. No mandatory accuracy win, no LLMtraining, no universal optimize-speed claim. New study consumed206attempts under300; remaining94unused by design. Cleaning preserved failures and original baselines. Future research must create new untouched data and protocol, not promote models using this now-public test.
'''
    rp=ROOT/'RESEARCH_LOG.md'
    if '## R8 — presimulation validity risk' not in rp.read_text(encoding='utf-8'):
        with rp.open('a',encoding='utf-8') as f: f.write(research)
    print('Updated current handoff, stage commands/results/commits/resources/GO-NO-GO; no simulations')


if __name__=='__main__': main()
