"""Write an evidence-based handoff; never mark missing LLM/CI evaluation as passed."""
from datetime import datetime,timezone,timedelta
import hashlib
import json
from pathlib import Path
from analogpilot.circuits.registry import PROJECT_ROOT

ROOT=PROJECT_ROOT
def write(path,text): (ROOT/path).write_text(text,encoding='utf-8')


def main():
    stamp=datetime.now(timezone(timedelta(hours=8))).isoformat()
    records=[]
    for path in ROOT.rglob('result.json'):
        if 'evidence' in path.relative_to(ROOT).parts: continue
        record=json.loads(path.read_text(encoding='utf-8'))
        records.append(record)
    cleaned=ROOT/'experiments/cleaned_spice_runs.json'
    if cleaned.exists():
        records+=json.loads(cleaned.read_text(encoding='utf-8'))['records']
    unique={r['run_id']:r for r in records}
    ledger={'updated_shanghai':stamp,'unique_local_simulator_runs':len(unique),
            'additional_official_acdc_tran_processes':6,'additional_original_transient_audit_processes':2,
            'early_external_temp_integration_runs':2,
            'cleaned_duplicate_test_runs_retained_as_metadata':len(json.loads(cleaned.read_text(encoding='utf-8'))['records']) if cleaned.exists() else 0,
            'total_known_spice_analysis_processes':len(unique)+10,
            'simulator_elapsed_sum_s':sum(r['elapsed_s'] for r in unique.values()),
            'note':'Sum of per-call wall elapsed is not CPU time. Includes withdrawn runs, failures, datasets, tests and final checks. Version-query processes excluded; full project environment/download time not inferred.',
            'llm_api_calls':0,'real_llm_evaluation':'not_run','gpu_training_used':False}
    fits=[json.loads(p.read_text(encoding='utf-8')) for p in (ROOT/'experiments').glob('surrogate*/*/report.json')]
    curves=[json.loads(p.read_text(encoding='utf-8')) for p in (ROOT/'experiments').glob('learning_curve*/summary.json')]
    curve_fits=[fit for curve in curves for fit in curve['fits']]
    ledger['learning_curve_fit_runs']=len(curve_fits)
    fits+=curve_fits
    ledger['surrogate_fit_runs_including_withdrawn']=len(fits)
    ledger['surrogate_fit_elapsed_sum_s_including_withdrawn']=sum(r['fit_s'] for r in fits)
    write('experiments/resource_ledger.json',json.dumps(ledger,indent=2))
    write('PROJECT_STATUS.md',f'''# AnalogPilot — current handoff

Updated: {stamp} (Asia/Shanghai). Session started2026-11-30.

## Current result

Numerical and offline-tool MVP runs. The complete goal is **not marked complete**:
real LLM comparisons need an authorized model endpoint; Docker/remoteCI were not executed.

- Upstream SHA10093e3496ef2c7d06494d91d131b0cc5de6c25b, clean sparse baseline at ../upstream/AnalogGym-Opt. No other research project changed.
- Phase1 GO: official evaluator, legal bias change, independent same-condition adapter and PVT.
- Current measurement: single_condition_v3_400ppd, 400AC points/decade, supply1.62..1.95V. Selected best designs also passed800ppd audit.
- Critical correction: old40ppd optimum0.121835mW has extra crossings at200ppd and is WITHDRAWN. Preserve its evidence and old reports in docs/archive. Never reuse v2 history/models as current.
- Dataset: two original64-point pilots, then exact64-point revalidation (zero new independent designs); current54ok+10ambiguous, train/val/test35/8/11.
- Surrogates: GP/XGBoost/CPU PyTorch MLP, five initializations each, fixed split. GP selected; gain MAE1.121dB, UGBW MAE60.1kHz, power MAE0.00486mW. Intervals undercovered; no full-flow speedup claim.
- Cold:5methods×5seeds,24search+1final=625calls. Status memory3wins/2losses; mean best0.130775 vs standardBO0.338964mW, driven partly by two BO stalls. No universal/target-call reduction claim.
- Warm: same64prior observations for both methods;16+1new calls,5seeds=170new calls. Four wins/one loss, history acquisition cost explicit.
- Current best nominal status design0.125728255mW,130.294dB,1.0361MHz,88.005deg; passes3/6PVT. BO best passes4/6; referenceIb30 passes6/6. These are finite corner checks, not yield.
- Nine typed tools, strict verification handles, UTF-8 events, BM25/sparseTF-IDF/RRF and structured v3history implemented.
- Four authored specifications×with/without history:8offline workflows verified;61SPICE calls including scripted protocol. Not LLM evaluation.
- Full suite11passed in5.13s including actual SPICE/cache. Current Streamlit AppTest and scripted UTF-8 controller each completed fresh verification; no real LLM used.
- Local API/CLI/YAML, launch_demo.ps1, Dockerfile, GitHub Actions and replay/evidence scripts supplied. Docker daemon unavailable; configurations are not claimed executed remotely.
- Known actual SPICE analysis processes: {ledger['total_known_spice_analysis_processes']}; exact scope in experiments/resource_ledger.json.

## Read first

docs/technical_report.md, dataset_report.md, surrogate_report.md, optimization_report.md,
pvt_report.md, agent_report.md, RESEARCH_LOG.md, EXPERIMENT_LOG.md, AGENTS.md.
Seven shareable raw cases at evidence/, all full raw runs retained locally under ignored runs/.
Adapter source snapshots match all four v3 hashes exactly; see experiments/provenance.

## Next work / external conditions

1. Real plain-Agent/RAG/history comparisons remain NOT RUN. No LLM API key/base/model or local model was configured. Do not fabricate Token/task/citation scores. Optional client requires explicit user-authorized endpoint configuration.
2. Run Docker build/remoteCI only when a daemon/remote repo is available; don't claim local AppTest as browser screenshot or remoteCI.
3. Additional statistical seeds, closed-loop stability analysis, robust optimization or LDO require a new bounded study. Do not silently change frozen specs, retune to force gains, or rerun625-call batches without a concrete new hypothesis.
4. Cleanup only confirmed useless temporary files inside workspace, preserving failures and withdrawal evidence. Earlier cleanup removed241,350,289bytes of duplicate source copies/stalled Git packs.

## Git milestones

ab2cc40 — real upstream reproduction and adapter.
f6775aa — initial paired pilots and QA.
392c09e — initial model comparison (historical v2).
6e29ca4 — constrained search/status-memory implementation and freeze.
7624c03 — historical coarse-grid formal/PVT findings.
Further v3 and delivery commits are listed by git log; no invented commit IDs.
''')
    write('README.md',r'''# AnalogPilot

基于真实ngspice / SKY130的模拟电路数据、机器学习代理与约束优化工程。基于AnalogGym-Opt二次开发，保留原始作者、论文和许可证。[English](README.en.md)

当前可运行：真实仿真、失败与多交越记录、两轮pilot及加密重验、GP/XGBoost/PyTorch MLP比较、冷/热场景约束优化、来源检索、结构化历史、确定性设计工作流和Streamlit界面。真实LLM评价尚未运行。

```powershell
# 从本项目目录运行，使用本机已准备的独立解释器
..\tools\python312\python.exe -m analogpilot list-circuits
..\tools\python312\python.exe -m analogpilot simulate --set I_Ib=0.00003
..\tools\python312\python.exe -m analogpilot design "增益不低于80 dB、带宽至少1 MHz、相位裕度至少60度，功耗低"
.\launch_demo.ps1
# 或：..\tools\python312\python.exe -m streamlit run dashboard/app.py --server.address 127.0.0.1
```

新环境：独立Python3.12，安装requirements/runtime-py312.txt后`pip install -e . --no-deps`；界面再装requirements/demo-py312.txt。运行`scripts/fetch_upstream.py`取得固定提交稀疏基线，配置NGSPICE_EXECUTABLE。官方评估器/三模型复现的第二环境说明见docs/environment.md。

**当前证据**：54条可接受标签（35/8/11分组）；3模型×5初始化；cold5方法×5种子625次，warm2方法×5种子170次新仿真。最佳名义功耗0.1257mW，通过400→800点/dec审计，但只通过3/6代表PVT角，不能称鲁棒最优或统计良率。

40点/dec旧结果漏检多交越，0.1218mW接受性已撤回。旧日志、失败样本和报告保留，当前只使用v3/400ppd。单次代理推理速度不是完整优化加速；自研状态记忆在cold三胜两负，收益只对本次有限实验成立。

![当前真实实验](docs/figures/optimization_results.png)

- [项目状态](PROJECT_STATUS.md) · [技术报告](docs/technical_report.md) · [复现与入门](docs/reproduction_report.md)
- [数据QA](docs/dataset_report.md) · [模型](docs/surrogate_report.md) · [优化/历史成本](docs/optimization_report.md) · [PVT](docs/pvt_report.md)
- [工具与未运行的LLM评价](docs/agent_report.md) · [架构](docs/architecture.md) · [个人贡献](docs/contribution_matrix.md)
- [简历材料](docs/resume_projects.md) · [36题问答](docs/interview_qa.md) · [原始证据](evidence/manifest.json)

Python测试：`ANALOGPILOT_REAL_TEST=1 python -m pytest -q`；Windows先用`$env:ANALOGPILOT_REAL_TEST='1'`。重放真实设计：`python scripts/replay_design.py evidence/bo_status_best_400ppd/result.json`。已有实验目录拒绝覆盖。

上游：[Computing Intelligent Decision Team / AnalogGym-Opt](https://github.com/Computing-Intelligent-Decision-Team/AnalogGym-Opt)，SHA10093e3496ef2c7d06494d91d131b0cc5de6c25b，论文DOI10.1109/TCAD.2026.3733612。拓扑与测试方法来自[CODA-Team / AnalogGym](https://github.com/CODA-Team/AnalogGym)。详见[第三方声明](THIRD_PARTY_NOTICES.md)。自己的工程实现不等于原创GRPO/PVT/MCP/约束BO理论。Docker与远程GitHub Actions未实际执行。
''')
    write('README.en.md','''# AnalogPilot

A real-SPICE analog sizing and simulation assistant, derived from AnalogGym-Opt with explicit attribution. [中文](README.md)

Implemented: isolated ngspice/SKY130 simulations, strict quantized domains, timeouts/cache/failure records, paired datasets, GP/XGBoost/CPU PyTorch MLP comparisons, constrained searches, local hybrid retrieval, structured design history, typed tools, deterministic workflow and Streamlit demo.

The active protocol uses 400 AC points per decade. A coarse-grid 0.1218 mW acceptance was withdrawn after independent refinement found additional crossings. Current scoped data has 54 accepted and 10 ambiguous designs, with a 35/8/11 grouped split. Fifteen current surrogate fits, 625 cold comparison calls, 170 new warm-history calls, and fresh final verification are recorded. The current best nominal design is 0.1257 mW and passes 3 of 6 representative PVT checks; this is not statistical yield or robust signoff.

```text
python -m pip install -r requirements/runtime-py312.txt
python -m pip install -e . --no-deps
python scripts/fetch_upstream.py
python -m analogpilot list-circuits
python -m analogpilot simulate --set I_Ib=0.00003
python -m pip install -r requirements/demo-py312.txt
python -m streamlit run dashboard/app.py --server.address 127.0.0.1
```

Set NGSPICE_EXECUTABLE to your executable. Existing folders are inspected or reused safely; experiment outputs are not overwritten. The source baseline is a sparse checkout pinned to 10093e3496ef2c7d06494d91d131b0cc5de6c25b. Large historical archives and layout assets are deferred, not presented as downloaded.

The optional function-calling controller has no configured provider. Scripted tests and deterministic workflows are explicitly not real LLM evaluations. No Token, real-model completion/citation score or full optimization speedup is claimed. Docker and remote CI configuration are supplied but not executed on this host.

See [status](PROJECT_STATUS.md), [technical report](docs/technical_report.md), [algorithm](docs/algorithm_design.md), [results](docs/optimization_report.md), [raw evidence](evidence/manifest.json), and [attribution/licenses](THIRD_PARTY_NOTICES.md). Standard BO, Function Calling and upstream GRPO/PVT/MCP are not claimed as original theories.
''')
    write('docs/resume_projects.md','''# 当前可用的简历项目版本（v3）

基于真实记录，使用“基于开源二次开发”表述；不写原创电路/GRPO/PVT/MCP，不引用已撤回0.1218mW或55条稳定标签。

## 半导体AI / AI EDA

**AnalogPilot：基于真实SPICE的模拟电路尺寸优化平台**

- 基于固定版本AnalogGym-Opt与SKY130/ngspice复现SMC放大器，封装隔离仿真、合法参数、缓存、超时与PVT验证，保留原始授权与出处。
- 生成128个真实设计点并对64点加密重验，识别粗频率网格漏检多交越，撤回错误最优接受性，建立54条当前可接受标签和分组验证。
- 完成5方法×5种子、625次真实调用的冷启动对照；同24次搜索预算下状态记忆的平均最优功耗0.131mW、标准BO0.339mW，三胜两负，保留全部失败与适用边界。
- 当前最佳名义0.1257mW设计经400→800点/dec复验，仅通过3/6代表PVT角；显式区分名义指标、有限角点与统计良率。

## 通用机器学习算法

**AnalogPilot：工业小样本代理建模与约束搜索**

- 实现Random/Sobol/LHS、完整参数—工况—性能配对、失败状态与版本哈希，按设计ID分组防止PVT数据泄漏。
- 比较GP、XGBoost和PyTorch MLP，固定35/8/11划分与五个初始化。GP的11点测试MAE：增益1.12dB、带宽60.1kHz、功耗0.00486mW；依据验证误差选型。
- 评价推理、训练成本、约束错放与区间覆盖；识别成功子集选择偏差和GP欠覆盖，不把推理速度当成完整优化效率。
- 独立实现拒绝状态记忆并做同预算消融；追加相同64条历史的五种子warm对照，明确170次新调用和历史采集成本，不将先验免费化。

## 大模型应用算法

**AnalogPilot：可追踪的工业工具与专业检索工作流**

- 实现9种Pydantic工具、参数校验、真实调用预算和验证句柄，报告不能接收模型伪造的性能值；提供CLI、YAML、Streamlit和真实日志导出。
- 实现BM25、稀疏TF-IDF向量、RRF及文件/行号引用，按同PDK/协议/PVT筛选结构化真实设计历史。
- 通过四类规格×有/无历史的8个确定性工作流及脚本化控制器测试，均重新调用真实SPICE；Streamlit AppTest按钮端到端验证通过。
- 真实LLM服务尚未配置：不填写模型任务完成率、Token节省或Agent+RAG提升。普通FunctionCalling与RAG属于工程贡献，不声称原创理论。

范围：五维单拓扑、小测试集；cold三胜两负、warm四胜一负不是普遍/统计显著结论。未证明达到同一功耗目标所需仿真次数或端到端时间减少。详细代码/结果见docs/technical_report.md及experiments/。
''')
    write('docs/contribution_matrix.md','''# 上游与个人贡献对照（当前v3）

|能力|上游已有|本项目独立工作与证据|
|---|---|---|
|电路拓扑/PDK/原始测试台|是|复用和归因，不算原创；官方复现与参数变化证据|
|GRPO/RGCN/Pareto|是|保留参考，缺PyG的smoke失败如实记录|
|PVT条件VAE/选择真实校验|是|不是“无代理的RL”；独立同工况测量、TT工况修正、合法高压与代表PVT检查|
|MCP/Claude工具skills|是|新增个人数值模块的9种typed工具/验证边界；不把接API算新算法|
|22/180nm历史库|是|不当SKY130配对监督数据，不再分发来源未清的历史资产|
|严格仿真工程|部分已有|独立目录、超时、内容缓存、输入拒绝、源码/模型哈希、原始曲线和失败保留|
|测量质量审计|本次新增|发现40ppd漏检、撤回旧最优、64点400ppd重验及最终800ppd检查|
|监督代理比较|未发现统一路径|35/8/11分组，3模型×5初始化，校准/错放/成本评价|
|轻量约束优化|未发现该路径|Random/Sobol/GA/cEI与同预算闭环；标准算法不算原创理论|
|拒绝状态记忆|有相关未知约束先例|独立低复杂度实现及cold/warm五种子消融；有限配置收益，不宣称理论新颖性|
|RAG/结构化经验|有历史库和工具基础|BM25/稀疏向量/RRF、来源引用、当前协议数值筛选与真实复验工作流|
|真实LLM评价|本轮无provider|仅可配置客户端与离线协议测试；不编造模型成绩|

三条个人主线：可信真实数据与代理；拒绝经验驱动的预算搜索与公平实验；带来源和验证句柄的工业工具链。原作者、论文、MIT/BSD/Apache通知完整保留。
''')
    write('CONTRIBUTION_MATRIX.md','# Contribution matrix\n\nCanonical maintained table: [docs/contribution_matrix.md](docs/contribution_matrix.md).\n')
    print(json.dumps({'known_spice_processes':ledger['total_known_spice_analysis_processes'],'updated':stamp}))


if __name__=='__main__': main()
