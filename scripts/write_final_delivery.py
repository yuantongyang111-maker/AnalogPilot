"""Current delivery documents from immutable completed results; no experiments rerun."""
from datetime import datetime
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]


def read(path):
    return json.loads((ROOT/path).read_text(encoding='utf-8'))


def write(path,text):
    (ROOT/path).write_text(text.strip()+'\n',encoding='utf-8')


def append_once(path,marker,text):
    old=(ROOT/path).read_text(encoding='utf-8')
    if marker not in old: write(path,old+'\n\n'+text)


def main():
    formal=read('experiments/local_agent_evaluation_v1/summary.json')
    audit=read('experiments/local_agent_evaluation_v1/analysis.json')
    ledger=read('experiments/resource_ledger.json')
    assert formal['status']=='complete' and audit['tasks_audited']==80
    assert audit['fresh_feasible_reports_audited']==61
    stamp=datetime.now().astimezone().isoformat()
    rows=[]
    names={'deterministic':'确定性 + 历史','plain':'普通 Agent','rag':'Agent + RAG','rag_history':'Agent + RAG + 历史'}
    for mode,v in audit['by_mode'].items():
        rows.append(f"| {names[mode]} | {v['verified_feasible_reports']}/20 | {v['real_calls_all_attempts']} | {v['mean_wall_s']:.2f} | {v['prompt_tokens']:,} / {v['completion_tokens']:,} | {v['tool_nonerror_fraction']:.1%} |")
    agent=f'''# 真实本地 Agent、RAG 与历史经验评价

更新：{stamp}。原先缺少模型端点的阻塞已由免费本地推理解决。没有调用付费 API，没有大模型训练或微调。

## 四路径正式对照

固定 Qwen2.5-7B-Instruct revision `a09a35458c702b33eeacc393d103063234e8bc28`，NF4 双重量化、BF16 compute、SDPA、贪心生成；每次最多512新 Token、12000输入 Token、45秒生成。每种模式使用4类预冻结规格 ×5个优化器种子400..404，共80任务；搜索8次、最多2次复验，单任务最多10次真实调用。全局上限800次、3600秒（任务间检查）。没有在看到正式结果后修改提示词、模型或规格。

| 路径 | 完成且真实可行报告 | 新 SPICE 总次数 | 平均任务秒 | 输入 / 输出 Token | 已解析工具调用无执行错误比例 |
|---|---:|---:|---:|---:|---:|
{chr(10).join(rows)}

实际389次 SPICE，整批{audit['campaign_wall_s']:.2f}秒，模型共享启动{audit['model_load_s']:.2f}秒单列。平均耗时含检索、模型响应、优化与验证，开发主机同时进行只读审查/清理，不是隔离微基准。工具列只统计已解析调用的 schema、分发、预算执行错误，不是语义正确率；检索预取单独记录，不冒充模型主动调用。五个种子改变数值优化初始化；贪心模型不是五次随机 LLM 采样。

所有61份发布报告逐一核对：独立的无缓存真实复验 ID、400点/dec、单交越、冻结规格、参数和性能均与原始 SPICE 一致。历史模式另有6次已复验却未完成报告，仍算失败；所有失败的 Token、调用与耗时保留。RAG 没有稳定提升任务完成率；默认产品路径继续采用确定性工作流。不能将较少调用但未完成任务当成效率提升。

历史模式与确定性基线共享同一既有 v3 记录，至少64+625+170+18=877次先验采集调用，不能免费化；不包含本轮新轨迹。plain/rag 是无结构化历史场景，不能与历史组比较时隐藏这些先验成本。8次搜索恰好是共同 Sobol 初始化，本文不是 BO 自适应采集算法实验；24次预算的数值算法比较见 optimization_report。

4类规格分别是80dB/1MHz/60°、100dB/2MHz/60°、90dB/1.5MHz/65°、110dB/1MHz/70°，同时保留 PM上限120°、绝对偏差10mV与 TT/1.8V/27°C。功耗仅按同规格、已完成报告比较；逐案例分布在 analysis.json，不汇总混合规格的幸存功耗均值。

## 独立规格解析评价

30条预先编写的请求（20合法、10应拒绝），单次真实模型响应，没有数值工具调用。严格完整意图/拒绝决策26/30，确定性基线也为26/30；合法请求17/20完全一致。应拒绝9/10，其中5次模型主动声明 unsupported、4次由格式/数值校验拒绝。`gain at most80dB` 被错误接受为下限是关键失败：schema合法不代表需求理解正确。生产 Agent 四路径共享确定性解析器，不能把该26/30当成主流程模型解析成绩。

## 专业知识、诊断与引用

12道预冻结题 ×plain/rag=24份真实回答，原文和上下文完整保留。由本项目 Codex 助手进行非盲人工式逐条裁定，**不是独立人工评审或外部基准**。每题两个事先冻结的复合事实要求，只有全部满足才给1分，部分覆盖单独注明。

plain 满足7/24事实要求、4份回答含错误附加主张、2/12通过结构化输出；rag为11/24、6份错误附加主张、4/12结构化通过。8个去重引用都在所给上下文中，但仅3/8支持对应主张，不能宣称100%引用准确。错误包括建议把缺失带宽填零/删除日志、给未运行的 GRPO 编造分数、删除不利粗网格结果。事实覆盖增加伴随错误增加，不构成可靠专业回答的证据。自由文本不能越过服务端数值验证发布电路性能。

## 结构与复现

九种 Pydantic 工具为 list_circuits/get_circuit_spec/validate_design/simulate_circuit/predict_performance/optimize_design/verify_design/retrieve_design_knowledge/generate_report。报告只接受当前执行的真实验证句柄。RAG 使用字符 n-gram 稀疏 TF-IDF、BM25、RRF，带文件行号引用；不是语义嵌入模型。文档/失败记录与数值历史分开检索。

证据：experiments/local_agent_evaluation_v1/{{summary,analysis,corpus_snapshot}}.json、各任务 conversation/tool_events；experiments/spec_extraction_local_v1；experiments/knowledge_diagnosis_local_v1/{{summary,review_v1,review_audit}}.json。原始 runs 本地保留；Git共享代表性原始曲线见 evidence/。

正式源版本 `{formal['source_git_sha']}`，结果审计/演示入口版本 `59479bfe0429954356391f0a449950263ac80140`。结束时所有输入哈希未变化；后续交付文档更新会改变当前知识库，重放原实验应使用记录的 Git 版本和 corpus_snapshot，不能把新文档语料当作原语料。

运行与依赖见 local_model_setup.md；复核使用 scripts/analyze_local_agents.py 与 audit_knowledge_grades.py，不会重新仿真。历史离线61调用只用于工具工程测试，仍不当作 LLM 成绩。上游 MCP 已有能力及实际只读复用见 mcp_reference.md；Function Calling/RAG不是原创算法。
'''
    write('docs/agent_report.md',agent)
    write('docs/mcp_reference.md','''# 复用上游 MCP 的只读参考接口

本项目使用 MCP Python SDK1.26.0，通过真正的 stdio 协议启动固定版本上游 tools/mcp_server.py，调用 list_circuits 及 describe_circuit（SMC/CFCC）。8种上游工具 schema 均被发现，SMC返回23个尺寸变量。原服务器没有修改，查询前后检查其 Git SHA 与工作树清洁。

Python API：`analogpilot.agent.upstream_mcp.query_upstream_reference(output, circuits=('amp_smc',))`。输出必须在项目内且目录不存在；辅助进程有超时，SDK依赖只加入子进程路径。主应用 Pydantic 仍为2.10.6；MCP独立target是2.14.4。SDK会产生 lifespan forward-ref 的非致命warning，原日志保留；不把warning隐瞒为零错误运行。

实际记录 experiments/upstream_mcp_reference_v1（CLI）和 upstream_mcp_api_v1（Python API），后者3次元数据调用。运行脚本 scripts/query_upstream_mcp.py，依赖 requirements/mcp-reference-py312.txt；观察到的完整版本见 mcp-reference-observed-win-py312.txt。

白名单只允许上述两个元数据工具。上游 write/evaluate/train/stop 具有共享运行目录、原测量协议和训练副作用，不直接用于当前闭环。真实仿真、代理、优化和报告使用本项目的隔离适配器与9种工具。MCP协议及服务器是上游已有工作，个人贡献是隔离桥接、明确复用边界及新增数值模块，不是重新发明 MCP。
''')
    write('PROJECT_STATUS.md',f'''# AnalogPilot 当前交付状态

更新：{stamp}。自主开发目标的有界第一版已完成，最终验收依据 docs/acceptance_audit.md。原缺少模型资源的阻塞已解决；本地7B NF4真实推理、四路径对照、规格解析和知识诊断评价均完成。没有付费API或云计算。

## 当前有效结果

- 上游固定SHA10093e3496ef2c7d06494d91d131b0cc5de6c25b，独立稀疏基线；未修改其他研究项目。
- 官方 SMC 60→30µA 两次真实运行，网表/指标响应正确；CFCC也实测，主线选择SMC。
- 协议 single_condition_v3_400ppd。旧40ppd最优0.121835mW漏检多交越，接受性已撤回；最终候选400→800ppd审计保留。多交越拒绝不等于已证明不稳定。
- 128个独立设计，另64次相同设计加密重验；当前64点54ok/10ambiguous，分组35/8/11。未盲目扩大500点。
- GP/XGBoost/CPU MLP各5初始化。GP测试11点：gain MAE1.121dB、UGBW60.1kHz、power0.00486mW；区间欠覆盖。20次学习曲线拟合保留，未重新选择测试结果。
- 冷启动5方法×5种子625次：状态记忆对标准BO三胜两负；warm相同64条先验、170次新调用四胜一负。没有稳定普适收益或同目标调用数/全流程加速证明，改进的普遍加速目标未达成。
- 当前最佳名义0.125728255mW、130.294dB、1.0361MHz、88.005°；仅3/6代表PVT通过，BO最佳4/6、参考6/6，不是统计良率。
- 真实本地7B：80任务、389次新SPICE、2460.35秒；四路径完成20/17/11/13（各20）。61份发布报告独立真实复验，6份已复验但未报告仍算失败。
- 独立LLM规格解析26/30，确定性也26/30；知识plain/RAG事实要求覆盖7/24与11/24，引用支持3/8，非盲项目助手裁定。保留错误，不宣称专业问答可靠或RAG稳定提升。
- 上游MCP实际stdio元数据复用；新增模块通过9种typed工具调用。Python API、CLI、YAML、Streamlit提供确定性和本地模型入口。
- 最终单元/真实集成测试34通过，5.43秒；界面两路径结果见 experiments/final_demo_validation_v1/report.json。Docker/Actions已配置但本机daemon/远程仓库缺失，未执行；不是数值/LLM闭环的阻塞。

## 证据与资源

当前账本：{ledger['total_known_spice_analysis_processes']}个已知SPICE分析过程（含失败/撤回/测试/最终验证），以 experiments/resource_ledger.json 为准。单次耗时之和不是CPU时间。50次独立代理对照/学习曲线拟合不包含BO在线更新；在线拟合与选点计时另列。模型部署/量化不是训练。失败的7B全BF16加载耗时未记录，不能按零成本。

已清理确认无用缓存/重复副本376,430,103bytes（约359MiB）；额外MCP下载缓存清理若有则以 cleanup_mcp_runtime.json 单列。保留模型、失败实验、旧结果和上游。原始大runs留本地；共享代表性原始证据 evidence/manifest.json。

## 后续会话规则

先读 AGENTS、EXPERIMENT_LOG、RESEARCH_LOG及各报告。不重跑625/80任务或无假设调参。若继续研究，应另立预冻结预算，优先完整稳定性分析、更多独立规格/数据划分与RAG错误纠正，而不是事后放宽规格。LDO、复杂网络、全角主动优化、付费API和发布不在本版已执行范围。

代码里程碑：此前数值/工程9917efb；学习曲线958dedb；本地7B验证5934fd1；正式评价源65a35d9；结果审计与演示入口59479bfe0429954356391f0a449950263ac80140。最后文档/验收提交以Git log为准，不虚构自身未来SHA。全部为本地提交，无GitHub发布。
''')
    report=(ROOT/'docs/technical_report.md').read_text(encoding='utf-8')
    report=report.replace('未宣称全流程工业签核或已完成真实LLM评价','已完成真实本地LLM评价，未宣称全流程工业签核')
    report=report.replace('收益未在更多任务证实、无真实LLM评价','收益未在更多任务证实、真实LLM任务与事实可靠性仍有限')
    report+=f'''\n## 已完成的真实本地模型交付

固定7B NF4模型的80任务对照：确定性20/20、plain17/20、rag11/20、rag_history13/20。389次真实SPICE，2460.35秒；61份最终报告逐一核对原始独立复验。历史先验至少877次，不能作为免费成本；RAG未显示稳定收益。规格解析26/30与确定性持平；非盲项目助手知识裁定plain7/24、RAG11/24事实要求，只有3/8引用支持主张。负结果与格式失败保留，默认界面仍使用确定性流程。详细工具/Token/失败表见agent_report。

资源/运行：主Python3.12与本地GPU推理Python3.9通过JSON行隔离，原环境只读；上游MCP stdio白名单元数据已实际复用。API、CLI、YAML、Streamlit和报告导出可运行。34项最终测试通过，界面验证结果独立保存；Docker与远程CI仅配置。当前成本总账见experiments/resource_ledger.json；完整验收见acceptance_audit。
'''
    write('docs/technical_report.md',report)
    p=ROOT/'docs/architecture.md'
    text=p.read_text(encoding='utf-8').replace('当前真实LLM服务尚未配置；可选控制器代码存在，离线脚本测试不等于模型评价。默认界面使用确定性路径。',
       '本地Qwen2.5-7B NF4通过独立Python3.9 JSON行子进程运行，真实80任务评价已完成；主应用Python3.12不导入CUDA框架。默认界面采用确定性路径，也可选择3种本地Agent模式。上游MCP服务器通过独立SDK子进程提供只读元数据，真实数值闭环仍由本项目适配器执行。见agent_report与mcp_reference。')
    write('docs/architecture.md',text)
    p=ROOT/'docs/contribution_matrix.md'
    text=p.read_text(encoding='utf-8').replace('|真实LLM评价|本轮无provider|仅可配置客户端与离线协议测试；不编造模型成绩|',
       '|真实LLM评价|上游有工具基础|固定本地7B NF4的80任务、30规格与24知识回答；冻结配置、Token/失败与真实性审计；RAG无稳定收益|')
    text=text.replace('新增个人数值模块的9种typed工具/验证边界','stdio白名单实际复用原MCP元数据；新增个人数值模块的9种typed工具/验证边界')
    write('docs/contribution_matrix.md',text)
    write('CONTRIBUTION_MATRIX.md','# Contribution matrix\n\n当前维护的完整上游/个人贡献对照：[docs/contribution_matrix.md](docs/contribution_matrix.md)。真实本地模型评价和只读MCP复用已完成，标准算法/协议不声明原创。')
    p=ROOT/'README.md'
    text=p.read_text(encoding='utf-8').replace('真实LLM评价尚未运行。','已完成本地Qwen2.5-7B NF4真实模型评价（无API Key/付费调用），界面可选本地Agent。')
    text=text.replace('工具与未运行的LLM评价','工具与真实LLM评价')
    text+='''\n**真实Agent结果**：4类规格×5优化器种子×4路径，80任务/389次SPICE。确定性+历史20/20、普通Agent17/20、RAG11/20、RAG+历史13/20完成；RAG未稳定提升。历史先验至少877次，不视为免费。独立规格解析26/30与确定性持平，引用内容支持仅3/8（项目助手非盲裁定）。默认采用确定性流程；模型只可通过真实复验句柄生成数值报告。

![真实Agent四路径对照](docs/figures/local_agent_results.png)

本地模型安装/重放：[local_model_setup](docs/local_model_setup.md)，上游协议复用：[MCP](docs/mcp_reference.md)，最终验收：[acceptance_audit](docs/acceptance_audit.md)。普通API兼容客户端未验证任何外部供应商；Docker/远程CI尚未执行。项目仅本地Git提交，未发布到GitHub。
'''
    write('README.md',text)
    p=ROOT/'README.en.md'
    text=p.read_text(encoding='utf-8').replace('The optional function-calling controller has no configured provider. Scripted tests and deterministic workflows are explicitly not real LLM evaluations. No Token, real-model completion/citation score or full optimization speedup is claimed.',
       'Real local Qwen2.5-7B NF4 inference is evaluated without paid APIs. Across four authored specifications and five optimizer seeds, completion is 20/20 for the deterministic history workflow, 17/20 for plain Agent, 11/20 for RAG, and 13/20 for RAG plus history. All 61 released reports match independent fresh SPICE checks; 389 new calls and failed tasks are accounted for. Prior history required at least 877 calls. RAG did not reliably improve completion; the deterministic workflow remains the default. Separate 30-request parsing scored 26/30, tying the deterministic baseline. An unblinded project-assistant review found only 3/8 citations supported their associated claims. No broad full-flow speedup or reliable domain-answering claim is made.')
    text+='\nLocal model setup and failure records: [local backend](docs/local_model_setup.md). Real stdio reuse of upstream metadata: [MCP bridge](docs/mcp_reference.md). Streamlit includes optional local Agent modes. The final acceptance audit preserves limitations and negative results. This is a local Git delivery; no repository has been published.\n'
    write('README.en.md',text)
    p=ROOT/'docs/local_model_setup.md'
    text=p.read_text(encoding='utf-8').replace('--output experiments/local_agent_7b_smoke_v1','--output experiments/local_agent_new_smoke')
    text=text.replace('7B兼容smoke通过，接下来执行预冻结scripts/evaluate_local_agents.py。','7B兼容smoke与预冻结scripts/evaluate_local_agents.py正式实验均已完成。')
    text+='''\n## 最终状态与重放注意

80任务四路径对照、30规格解析和24知识诊断均有真实本地推理证据，结果见agent_report。失败的FP16、三次1.5B协议pilot与7B全BF16 OOM不删除。正式评估后未调参补跑。模型权重仍在任务tools/models，不进Git。

本机已有Torch2.2.0+cu121，可用`--python`替换scripts/run_local_agent.py的解释器路径。独立target需安装requirements/local-llm-target-py39.txt及单独的local-llm-bnb-py39.txt；MCP SDK是另外的Python3.12 target，不可混入主运行路径。新机器需自行准备受支持的CUDA/Torch环境，Windows隔离轮子部署不是通用Linux Docker GPU配方。

正式重放需回到source_git_sha=65a35d9f3eb0cc88bd71025ef45de2af2539e007的语料/历史版本，并使用新输出目录；当前交付文档已更新，不能宣称和原快照相同。语料分块快照及全部输入hash在实验目录。figure脚本只读审计结果，不调用模型或SPICE。新版资源账本update_resource_ledger.py只核算，不重写历史报告。
'''
    write('docs/local_model_setup.md',text)
    append_once('docs/environment.md','## 已验证的本地模型与MCP隔离部署','''## 已验证的本地模型与MCP隔离部署

主Python3.12/Pydantic2.10.6不变；只读复用F:\\anaconda3\\envs\\new2的Python3.9/Torch2.2.0+cu121，通过tools/local_llm_py39隔离Transformers4.44.2、Accelerate0.34.2、bitsandbytes0.45.5。7B NF4实际加载16.36秒、分配约6.07GB；FP16数值失败和全BF16 OOM日志保留。不是GPU训练，不终止其他研究进程。详细哈希/配置/安装约束见local_model_setup与requirements。

MCP1.26.0及其Pydantic2.14.4装入独立tools/mcp_py312，仅桥接子进程导入；主Pydantic版本复核未变。真实stdio元数据调用通过，上游工作树保持清洁。Docker daemon不可用，远程Git尚未配置；没有系统配置修改或额外云服务。''')
    p=ROOT/'docs/resume_projects.md'
    text=p.read_text(encoding='utf-8').replace('- 真实LLM服务尚未配置：不填写模型任务完成率、Token节省或Agent+RAG提升。普通FunctionCalling与RAG属于工程贡献，不声称原创理论。',
       '- 部署固定7B NF4本地模型，完成80任务四路径真实对照与389次SPICE；61份输出均逐一匹配新鲜复验。确定性20/20、普通Agent17/20、RAG11/20、RAG+历史13/20，公开负结果与Token成本，不宣称RAG提升。\n- 独立30请求规格解析26/30与规则基线持平；逐条审查24份专业回答，引用仅3/8支持对应主张（项目助手非盲裁定）。通过服务端验证句柄约束报告，复用上游MCP只读元数据而非宣称原创协议。')
    write('docs/resume_projects.md',text)
    p=ROOT/'docs/interview_qa.md'
    text=p.read_text(encoding='utf-8').replace('本项目55条、五维很轻','本项目54条可接受标签、五维很轻')
    text=text.replace('没有。确定性工作流和脚本化Function Calling只测试工程协议，当前无模型服务，真实Agent/RAG对照、Token和模型引用准确率均未运行。',
       '离线协议本身不能证明。此后完成真实7B NF4的80任务对照，确定性/普通/RAG/历史为20/17/11/13份可行报告；Token和失败完整记录。另30请求解析与规则同为26/30。知识审查只有3/8引用支持主张，因此接入检索不能等于模型可靠。')
    text=text.replace('下一步优先更独立的规格/种子、完整稳定性分析和真正模型服务评价','已完成真实本地模型评价，下一步优先更独立的规格/种子、完整稳定性分析和知识诊断错误纠正')
    text+='''\n37. **本地部署遇到哪些失败？** 1.5B FP16输出重复符号，探针发现logits全NaN；BF16正常但三次工具协议pilot仍不完成。7B全BF16加载OOM后改用NF4，实际闭环通过；量化与最后位置投影属于已有推理技术的工程适配，保留全部失败，不宣称模型训练贡献。

38. **为什么schema不能代替需求正确性？** “gain at most80dB”曾被LLM变成最小80dB，数值字段合法但语义相反。规格抽取要与冻结意图逐字段比较，并区分模型拒绝与校验器拒绝；生产默认保留较稳健的确定性解析路径。

39. **RAG引用有文件就准确吗？** 不是。本次8个引用都存在上下文，仅3个支持所附主张；其余出现部分相关或相反证据。应逐条检查事实蕴含、保留上下文和评分理由，非盲助手评分也不能冒充独立人工基准。

40. **历史模式只用一次仿真，成本是不是降低90%？** 本次它复用至少877次先验采集记录，还存在6次复验后未报告的失败。只能报告条件成本和完成率，不能把先验视为免费或用较少失败调用宣称同目标加速。
'''
    write('docs/interview_qa.md',text)
    append_once('AGENTS.md','## Completed local-model evaluation handoff','''## Completed local-model evaluation handoff

The original endpoint blocker is resolved by pinned local Qwen2.5-7B NF4 inference. Formal80 tasks are complete; no further prompt tuning or budget expansion. Read docs/agent_report.md and experiments/local_agent_evaluation_v1/analysis.json. Completion20/17/11/13 is a negative RAG reliability result, not a reason to rerun until favorable. Parsing26/30 ties deterministic; citation support3/8 is unblinded project-assistant adjudication, not independent human accuracy. Historical acquisition is not free.

Current docs changed after the frozen campaign; use recorded source Git and corpus_snapshot for its original inputs. Never run historical scripts/finalize_docs.py or generate_reports.py to overwrite current handoff; they predate real-model evaluation. Use update_resource_ledger.py for costs and write_final_delivery.py for current delivery documents (latter rewrites documentation, never experiments). MCP bridge is read-only metadata reuse; do not enable legacy write/evaluate/train tools. Default UI stays deterministic, local model optional. No automatic publication or paid provider use. Keep raw model failures and withdrawn measurement evidence during cleanup.''')
    append_once('EXPERIMENT_LOG.md','## Final real local-model evaluation and delivery','''## Final real local-model evaluation and delivery

Frozen source65a35d9f3eb0cc88bd71025ef45de2af2539e007. Ran scripts/evaluate_knowledge_diagnosis.py (24 real answers), scripts/evaluate_local_agents.py (80 tasks), then scripts/audit_knowledge_grades.py and analyze_local_agents.py. Formal389SPICE/2460.347s, startup17.057s; completed20/17/11/13 per20 tasks. All61 reports match distinct fresh400ppd SPICE;6 history tasks verified but did not report. End-of-batch source/history hashes unchanged. No retuning or favorable rerun. QA manual labels and failed outputs retained; citation support3/8, not100% based on membership.

Actual MCP stdio metadata bridge tested viaCLI and Python API, unchanged upstream clean, SDK isolated. Fixed main Docker/CI dependency setup but did not claim infrastructure execution. Plot generated using read-only existing Py39 Matplotlib; first sandbox save PermissionError retained in tool trace, authorized workspace retry succeeded. Final command: PYTHONDONTWRITEBYTECODE=1 PYTHONUTF8=1 ANALOGPILOT_REAL_TEST=1 python312 -m pytest -q -p no:cacheprovider --basetemp=experiments/final_test_tmp_v1 --junitxml=experiments/final_tests_v1.xml =>34passed/5.43s, two new SPICE calls plus cache hit. Source/results committed59479bfe0429954356391f0a449950263ac80140 before final UI validation.

Final UI command scripts/validate_final_demo.py uses Streamlit AppTest, clicks deterministic and real local7B modes, keeps every result even if it fails; outputs experiments/final_demo_validation_v1. It is not a browser screenshot or formal independent benchmark. Remaining finalization commands: update_resource_ledger.py, write_final_delivery.py, audit_delivery.py, git diff --check, local commit. No new optimization batches, paid APIs or system modifications. Confirmed-useless duplicate/cache cleanup recorded independently; scientific/model failures retained.

GO: bounded scientific and software delivery, including negative algorithm/RAG findings. NO-GO: general simulation-cost reduction claim, robust optimal/yield claim, reliable unrestricted expert QA, GRPO comparison score, Docker/remoteCI passed claim. Further research needs a new frozen hypothesis and budget, not repeated experiments until positive.''')
    append_once('RESEARCH_LOG.md','## Completed real model comparison — stop bounded exploration','''## Completed real model comparison — stop bounded exploration

Hypothesis: retrieval/history might improve completion and reduce new SPICE calls. Frozen four-path experiment returned20/17/11/13 completed reports (20tasks each). Plain beats RAG; history helps conditional access to known designs but also6verified/notreported failures. It is an engineering reuse result, not reliable LLM reasoning improvement. At least877prior calls remain chargeable. Shared8searchpoints areSobol initialization, so no new BO finding from this experiment. No fourth prompt tuning cycle or larger batch.

Separate30request extraction26/30 ties rules; one schema-valid false acceptance demonstrates intent risk. Unblinded project-assistant grading of24answers: factual-requirement coverage7→11/24, incorrect-extra answers4→6, valid supporting citations3/8. Do not label coverage gain as overall answer reliability. Production report cannot accept free-text performance. Keep deterministic default, local model opt-in and complete raw diagnostics.

Original independent improvement status-memory remains cold3wins2losses/warm4wins1loss with explicit stalls and priors; general same-target call/time improvement not established. Accept the scoped negative outcome and deliver reproducible baselines, measurement QA and verified software rather than expanding complexity. Current tools use no model training or paidAPI. All ten final deliverable categories are audited in docs/acceptance_audit.md.''')
    print('Updated current delivery documents; experiment inputs/results were not rewritten.')


if __name__=='__main__': main()
