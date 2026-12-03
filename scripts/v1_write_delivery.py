"""Render current delivery docs from saved real evidence, never rerun experiments."""
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1];P=ROOT/'experiments/v1_0'
def load(p):return json.loads(Path(p).read_text(encoding='utf-8'))
def write(p,text):(ROOT/p).write_text(text.strip()+'\n',encoding='utf-8')


def main():
    ev=load(P/'surrogate/test_evaluation.json');opt=load(P/'optimization/analysis.json')
    agent=load(P/'agent_evaluation_r2/analysis.json');cost=load(P/'cost_ledger.json');budget=load(P/'budget_report.json')
    ui=load(P/'ui_validation/report.json');installed=load(P/'independent_install/report.json')
    good=ui['results'][0]['result'];metrics=good['metrics']
    audit=load(P/'release_audit.json') if (P/'release_audit.json').exists() else {}
    passed=audit.get('all_mandatory_passed',False) and audit.get('status')=='PASS_BOUNDED_LOCAL_V1_PRODUCT'
    state='全部A–M本地有界验收通过' if passed else '功能/实验完成，最终原始证据审计进行中'
    model_table='| 指标 | GP35 MAE | 研究GP256 MAE | GP256 RMSE | R² |\n|---|---:|---:|---:|---:|\n'
    for name,s in ev['preselected']['scores'].items():
        model_table+=f"| {name} | {ev['baseline']['scores'][name]['mae']:.7g} | {s['mae']:.7g} | {s['rmse']:.7g} | {s['r2']:.7f} |\n"
    opt_table='| 场景/规格 | 方法 | 成功/5 | 条件平均功耗 mW | 标准差 | 均值bootstrap 95% CI | 达标/5 | 24次截断平均目标调用 |\n|---|---|---:|---:|---:|---|---:|---:|\n'
    for g in opt['groups']:
        s=g['conditional_final_power_mw'];ci=s['bootstrap_mean_95pct_ci']
        opt_table+=f"| {g['scene']}/{g['spec']} | {g['method']} | {g['successes']} | {s['mean']:.6f} | {s['std']:.6f} | [{ci[0]:.6f}, {ci[1]:.6f}] | {g['target_successes']} | {g['target_restricted_mean_calls']:.1f} |\n"
    agent_table='| 模式 | 正确处理/30 | 找到可行设计/5 | 工具尝试/错误 | 新SPICE | 输入/输出Token | 任务wall秒 |\n|---|---:|---:|---|---:|---|---:|\n'
    for g in agent['groups']:
        agent_table+=f"| {g['mode']} | {g['handled']} | {g['feasible_designs']} | {g['tool_attempts']}/{g['tool_errors']} | {g['new_spice_calls']} | {g['prompt_tokens']}/{g['completion_tokens']} | {g['wall_s']:.2f} |\n"
    write('docs/v1_0_agent_report.md',f"""
# v1.0 本地7B、RAG与结构化历史正式评价

冻结configs/v1_0_agent_tasks_r2_frozen.json及agent_evaluation_r2/freeze.json，源31b7c0d136d323d2e398fc4792a6098f82b07503，语料哈希5594bb0a98653ab70162398eb654ea3f8a41d43bd67d0a9b4157f4764e75d986。Qwen2.5-7B-Instruct固定revision a09a35458c702b33eeacc393d103063234e8bc28，NF4双量化/BF16计算，本地贪心推理，未微调、无付费API。12个Pydantic工具含verify_pvt及assess_simulation_risk。

30个独立编写请求：设计、多约束/困难/预算、非法参数、不完整规格、知识、故障诊断、历史，每类5个，共四路径120次。不是120个独立提示词或多个LLM随机种子。全部失败在分母，正确处理预算/不可行与找到电路分开。

{agent_table}

解析设计+parse共10题：各LLM路径正确或按期望拒绝8/10；原始“显式字段保留”统计9/10不包含虚构未声明字段，不能叫完整意图90%准确。D14模型擅自增加20mW上限被守卫拒绝；I01缺单位未给恰当澄清。工具错误包括格式、schema、参数及执行错误；尝试减错误是可执行率，不能自动等同于语义正确率。plain35/47、rag24/42、rag_history21/35、确定性41/41的无错误执行比例只作诊断，不声称全面工具语义正确。预期物理拒绝和未预期工具错误分开看原始事件。

引用：RAG两路径共4个被引用主张，只有2个获得内容支持。40份知识/诊断回答逐份审阅并保存响应哈希；审阅者为当前项目Codex助手，非盲、非外部人类专家，任务和规则为自编小样本。K05无微调引用支持；F02从超时推断性能不达标没有证据，引用真实超时文本也不能支持该推断。不能用引用存在、引文匹配或检索命中率替代事实正确率。H02模型请求failures_only而获取不达标记录，任务失败；后端没有把它标成可行。

R1先暴露服务端允许搜索预算8→9的协议缺陷，虽然总调用上限仍守住，仍撤回该批：17完整路径、45SPICE和D05_partial保留，不记为正式成功。修复服务端子预算后，五个已暴露设计请求全部换新，其他25个此前未执行。模型权重、提示、解码和评分规则未调。R2首次正式运行完成120路径、90SPICE，不能隐藏R1成本或将重复题算独立。未报告的R1在途Token成本未知，不按零算。

冻结后新增的workflow模式是“同一个真实LLM解析器＋同一语义拒绝守卫＋可信确定性执行状态机”。它实际调用检索、GP、优化器和SPICE；不是普通Agent改名，也不把三个演示当30题成功率。UI独立新请求完成16点BO搜索和2次复验，独立安装的新请求以历史1次复验完成。自由Agent和专业解释继续标注实验性，不宣称RAG提高可靠性。

正式快照来自冻结Git。CLI及包版本在评价结束后新增入口/改版本，保存了与冻结哈希相同的事后快照和明确provenance；不是伪装成事前提交。语料只包含configs/rag_corpus_v1_0.json六个预冻结文件和合法来源摘要，新测试/校准标签未进入DesignHistory。原始summary、conversation、extraction、tool_events、模型运行时、adjudication及analysis见experiments/v1_0/agent_evaluation_r2。
""")
    write('docs/final_experiment_report.md',f"""
# AnalogPilot v1.0 真实实验汇总

所有数值读取冻结实验工件。旧0.2.0、40ppd撤回结果、旧盲评和风险负结果保留于各原目录及Git历史，不能当新holdout。

## 数据与模型

417次新增数据仿真：260训练尝试取首221有效＋旧35＝256训练；37验证取32、40校准取32；80全新混合测试63有效/17歧义。五维设计签名隔离，80含50IID/20预测边界/10历史歧义附近，不能把这80点无效率当总体无效率。35/64/128/256×GP/XGB/MLP×5初始化，共60固定候选（15原拟合复用、45新增）。35-MLP早停保留旧8验证；其余规模三模型用同32新验证。

{model_table}

单位依次dB/Hz/degree/mW/V；offset为原测试台输出相对VDD/4偏差，并非通用输入等效失调。63有效共同测试平均NRMSE0.115272→0.021649（约81.22%下降），高R²不意味着安全发布。GP256有效子群1次点预测错放、GP35为4；80全体分别17和21，含无效测量。GP256未通过冻结零错放准入，不替换默认35。

GP256联合校准34/63→63/63，区间约5.86倍宽，80全体保守数值错放仍16；研究工件不自动用于原工具joint模式。GP256 seed0拟合约4秒、单点预测约0.270ms（本机固定CPU时点）；各候选训练/批量/推理及SPICE计时在validation.json。单次推理加速与完整设计加速分开，未证明普遍完整流程加速。

![学习曲线](figures/v1_0/learning_curve.png)
![测试散点](figures/v1_0/surrogate_parity.png)
![区间覆盖和宽度](figures/v1_0/uncertainty.png)

## 正式优化与消融

三规格×五种子×四方法，60cold；medium两方法×五种子10warm。均24搜索＋最多1新鲜最终复验，共同8初始点。easy的500个合规既有调用复用；新增cold993、warm250，7无最终可行候选仅24调用。规格与质量目标在新实验前按旧403历史冻结，不能事后放宽。warm共享同64新训练尝试（55ok9C），直接离线成本64，来源整池260明确计费。

{opt_table}

功耗只对成功运行做条件统计，失败独立展示，不能填0。CI为5种子bootstrap均值区间，成功率Wilson区间和全部逐种子在optimization/analysis.json。目标未达到在24次右截断，截断均值不是只统计成功者；搜索次数不含另外一次最终验证，部署全成本另列。medium状态法13.4对20.8只支持这个固定目标的有限观察，不能写普遍节省35.6%。hard状态法条件功耗反而更高；总体9/15成对胜出未达事前11门槛，默认BO。

![真实最优轨迹及发现率](figures/v1_0/optimization_curves.png)
![冻结目标发现率](figures/v1_0/target_discovery.png)
![状态记忆/历史消融及实际耗时](figures/v1_0/ablation.png)

曲线的条件中位数可能因新种子首次找到可行点而上升；下方发现率展示样本群变化，不意味着单次best-so-far上升。实际wall受四并发影响，各运行模型更新/选点、失败仿真和最终验证都记录；不从异步运行wall宣称硬件公平的全流程加速。没有公平GRPO性能排名。

## PVT、Agent与产品

三个预选名义最优800ppd均A，八代表工况通过4/8、6/8、4/8；包括SS低压高温和FF高压低温，无候选全通过。不是鲁棒最优/统计良率，名义GP不预测这些角。

{agent_table}

详细解析/调用/引用限制、R1撤回见v1_0_agent_report.md。正式120路径90SPICE，引用支持2/4，RAG未稳定改善。

本次UI实际三不同结果，26SPICE；新请求找到{metrics['power_mw']:.9f}mW，增益{metrics['gain_db']:.3f}dB，UGBW{metrics['ugbw_hz']/1e6:.5f}MHz，PM{metrics['phase_margin_deg']:.4f}°。额外800ppd原参数复验A；另一路八角不全通过，预算1调用任务零执行退出。98项真实集成/单元测试全通过无skip。独立安装v1wheel全部源码哈希一致，GP256重训预测delta0，单点+8搜索/最终+本地LLM历史复验共11次，HTTP启动和关闭通过。

## 完整成本

本轮{budget['used']}/2000次（失败/撤回/测试/最终全计），无未完成，历史累计{cost['total_known_spice_processes']}已知过程；新45研究fits＋1独立重训，历史累计111独立代理拟合，在线BO更新另列。已保存{cost['observed_responses']}模型响应，输入{cost['observed_prompt_tokens']}、输出{cost['observed_completion_tokens']}Token，推理wall和{cost['observed_inference_s']:.2f}秒；R1未报告的在途开销未知。SPICE wall和{cost['spice_wall_sum_s']:.2f}秒不是CPU时间，也不是端到端wall。预算导出时整阶段经过{budget['elapsed_wall_s']/60:.1f}分钟，24小时内；最终结束时另读审计/状态时间。

账本experiments/v1_0/cost_ledger.json和budget_report.json、RESOURCE_BUDGET.md；免费本地推理不等于零计算成本。无模型微调、付费API、商业许可证或云计算。
""")
    write('docs/final_technical_report.md',f"""
# AnalogPilot v1.0 技术与入门报告

当前状态：{state}。这是可独立本地运行的SMC五维设计实验平台，覆盖真实EDA数据、机器学习、约束优化和LLM工具应用；没有完整芯片设计/布局/商业签核声明。

## 工程问题与上游归属

模拟电路尺寸缺少能同时满足增益、速度、稳定性和功耗的通用反解，需要反复仿真。项目把“改参数—测性能—选择下一个设计—真实验收”做成可追溯闭环，降低算法研究门槛。AnalogGym-Opt提供电路、SKY130、网表、测试台和原GRPO/RGCN、条件VAE/PVT、MCP等，独立固定基线SHA10093e3496ef2c7d06494d91d131b0cc5de6c25b未改。MIT、CODA AnalogGym BSD与PDK Apache通知保留；历史22/180nm未当SKY130标签。论文DOI10.1109/TCAD.2026.3733612，仅核实元数据，未获取全文，不声称读完论文。详细源码调用图在upstream_analysis.md。

三条个人贡献是：可信配对SPICE数据/代理评价；局部测量状态记忆的低复杂度约束优化及公平实证；专业来源/历史经验和真实句柄保护的工具工作流。GP、标准BO/EI、conformal、Function Calling、BM25及PVT概念均有先例，不宣称原创理论。

## 给初学者的电路和模型解释

W像可调导电通道宽度，M是并联器件/电容倍乘，偏置电流决定工作状态；参数影响彼此耦合，没有“电流越小所有性能越好”的单调规则。合法五维W_M8[0.5,3]µm、M_M11[16,48]、M_M23[8,24]、I_Ib[5,60]µA、M_C0[1,8]，离散量按上游步长量化，其余固定。

增益是低频放大能力，UGBW是单位增益交越频率；相位裕度遵守原注入测试台的相位定义，不等于已经完成全部环路稳定性签核。power由供电电流符号与VDD换算mW。offset_v是测试台输出相对VDD/4的偏差，不是通用输入等效失调。没有单交越或多交越时，提取出的漂亮数字仍可能不可靠。

代理模型学的是参数x到SPICE性能y的近似映射。五个独立sklearn GP，每项一个Matérn5/2 ARD核＋常数缩放＋WhiteKernel；输入按固定合法域缩放，带宽/功耗log10，五输出各自标准化，预测后反变换。没有跨指标多任务共享网络。比较的树为五个独立XGB（200树/深3/学习率.03），MLP为5→32→32→5、SiLU、Adam/MSE、验证早停/权重衰减，CPU训练。

当前默认是GP35，最新研究是GP256。新数据及严格隔离见v1_0_surrogate_report.md；GP256新63有效测试五项R²0.9967以上、平均NRMSE约低81.22%，但有效子群1次错放，冻结门槛否决升级。默认保留不代表旧模型更准，更不意味着默认预测可以免仿真。联合区间增覆盖同时大幅增宽；校准不是提高点精度或失败分类。

## 模块的输入、过程、输出

| 模块 | 输入 | 处理 | 输出 |
|---|---|---|---|
| circuits/simulator | 尺寸、PVT | 合法量化、隔离写网表、原子预算、ngspice/超时/缓存 | 参数/版本/OP/AC/日志/指标 |
| reliability | 原始仿真及规格 | 返回码、OP/交越/相位/功耗交叉核验 | A可行/B不达/C歧义/D执行失败/E异常工作点 |
| datasets/surrogate | 配对真实记录 | 去重角色隔离、固定模型和学习曲线、校准 | 可保存预测器、误差/覆盖/成本 |
| optimization/active_learning | 冻结约束和预算、可选历史 | 数值GP约束EI、可选状态记忆、每次真实更新 | 最优真实可行参数和完整轨迹 |
| RAG/history | 需求/诊断/查询 | BM25＋稀疏TF-IDF向量＋RRF、版本/PVT筛选 | 原文引用及已验证/失败经验 |
| agent/tools | 自然语言或YAML | 真实本地解析、Pydantic、意图/预算冻结、执行状态 | 工具链、真实句柄、失败原因 |
| verification/report/UI | 本次验证句柄 | 相同参数、全部预声明角、源哈希核对 | 明确状态、曲线、JSON/Markdown导出 |

## 优化的原理、贡献及负结果

标准BO先用真实样本拟合GP，再以低功耗期望改进乘数值约束概率选择下一个真实仿真。历史默认预测器和BO在线拟合是两条路径：本次正式cold优化没有读取预训练GP35/256，在线模型随每轮真实数据更新。因此不能把GP256预测误差下降直接当作优化收益。

状态记忆使用所有测量可接受/拒绝样本，归一化距离权重w_i=exp(-||x-x_i||²/(2h²))，p_ok(x)=(1+Σw_i a_i)/(2+Σw_i)，在标准采集分数上乘p_ok²，h=.3事前固定。a是测量有效性而非数值规格可行性；没有把无效提取值当可靠标签。平滑先验保留未知区域探索，但也可能惩罚靠近失败区的优良设计、且高维距离会失效。

三规格五种子四方法及cold/warm消融全部完成。medium条件平均功耗0.316863→0.139765mW、冻结目标截断调用20.8→13.4；hard条件功耗0.202143→0.214951反而较差。总体9/15成对胜出未达预冻结11，默认BO不变。独立实现和公平负结果是贡献，不能包装为普遍20%–30%加速。学习LR/RF风险因验证只有2个无效未达最低5，不部署；risk_known=false不是零失败概率。没有公平GRPO结果，不能说优于整个上游。

## 本地大模型、RAG与安全边界

固定Qwen2.5-7B NF4未微调，只解析规格/调用工具；GP、优化器和SPICE生成数值。推荐自然语言入口workflow由真实LLM解析后交可信执行器，普通Agent/RAG自由调度是独立实验入口；纯确定性仍可无GPU运行。语义拒绝守卫核对明确单位、方向、数值、不允许凭空增加约束；不静默修复模型错误。12种typed工具包含verify_pvt，所有真实可行报告必须引用本任务的新鲜无缓存SPICE句柄，覆盖全部预声明PVT。

知识语料是合法官方来源链接及自写摘要、原项目/本项目解释和失败记录；向量检索是稀疏TF-IDF，不冒称深度语义embedding。R2的30独立请求×四路径正确处理30/15/12/18、可行设计4/2/1/3（各5设计题），引用2/4内容支持，非盲项目助手裁定。RAG未稳定提升且不可靠通用专业问答；来源存在不保证模型结论。R1子预算缺陷撤回，45次成本保留。新推荐入口不混入正式四路径成功率。

## 真实验证、工程和边界

417新数据尝试、70正式优化运行（easy500旧调用合规复用）、三个名义候选800ppd＋八角、120Agent路径、三UI结果、98无跳过测试、独立v1wheel模型重训/仿真/优化/LLM/HTTP均有工件。八角通过4/8、6/8、4/8，不是全角鲁棒性或良率。旧40ppd0.121835mW伪最优已撤回，原始失败保持。

API/CLI/YAML、random/Sobol/LHS、并行隔离、内容缓存、原子预算、超时/明确重试、BO/Sobol检查点及拒绝不兼容恢复、数据/模型版本、日志、CI/Docker工件已提供。实际部署证据为Windows隔离环境；Docker daemon/WSL2 VHDX和远程CI未通过/未执行，Linux说明不冒充实测。wheel需配套configs/datasets/可信模型和上游资产；7B权重/工具解释器在独立tools，不修改其他研究环境。

完整图表/逐种子/CI/成本见final_experiment_report.md，架构和算法图见architecture.md，使用/安装见user_guide.md和reproduction_guide.md。第二电路、跨PVT代理、跨拓扑、LLM微调、复杂RL、商业EDA和自动布局为未完成可选范围。
""")
    write('docs/architecture.md',"""
# AnalogPilot v1.0 系统与算法流程

```mermaid
flowchart TD
 U[自然语言 / UI / CLI] --> L[固定本地Qwen7B 实际规格解析]
 L --> G[结构与语义拒绝守卫 / 冻结意图和总预算]
 Y[YAML / Python API] --> G
 G --> W[可信确定性执行状态机]
 G -.显式实验选项.-> A[普通Agent / RAG / RAG加历史]
 W --> T[12种Pydantic工具 / 服务端预算和句柄]
 A --> T
 T --> R[BM25 / TF-IDF / RRF 来源与结构化历史]
 T --> P[固定默认GP35 / 研究GP256单列]
 T --> O[标准约束BO / 显式状态记忆实验]
 O --> S[ngspice SKY130 隔离真实仿真]
 S --> Q[OP / AC / 日志 A-B-C-D-E核验]
 Q --> O
 Q --> D[真实配对数据 / 独立角色 / 哈希]
 D --> M[GP-XGB-MLP 固定学习曲线]
 T --> V[本任务全部预声明PVT 无缓存复验]
 V --> F[真实可行 / 不可行 / 歧义 / 失败 / 预算]
 F --> E[JSON和Markdown / 真实曲线 / 历史]
```

```mermaid
flowchart LR
 I[固定规格及预算] --> H{有匹配已验证历史?}
 H -->|有| C[选历史候选但仍真实复验]
 H -->|无| B[共享8初始样本 / 真实SPICE]
 B --> GP[在线拟合GP]
 GP --> EI[EI乘数值约束概率]
 EI --> MEM[可选测量状态记忆 p_ok平方]
 MEM --> N[下一真实仿真 / 全部失败保留]
 N --> J{搜索预算剩余?}
 J -->|是| GP
 J -->|否| C
 C --> V[全部预声明角真实验证]
 V --> R{各角有效且满足约束?}
 R -->|是| A[VERIFIED_FEASIBLE]
 R -->|否| X[真实不达标或歧义等 明确报告]
```

固定代理预测不是优化器在线模型。仅预测不会生成真实句柄。历史数值需同拓扑/PDK/协议/PVT，测试/校准不进候选库；全部原始失败和成本保留。更详细上游模块调用图在upstream_analysis.md，个人方法及先例在algorithm_design.md，新增多规格证据在v1_0_optimization_report.md。
""")
    write('docs/user_guide.md',fr"""
# 启动与完整操作演示（v1.0）

本机PowerShell：

```powershell
Set-Location F:\eda\AI_EDA_Workspace\AnalogPilot
$env:ANALOGPILOT_PROJECT_ROOT=(Get-Location).Path
..\tools\product_clean_py312\python.exe -m streamlit run dashboard/app.py --server.address 127.0.0.1 --server.port 8501 --browser.gatherUsageStats false
```

打开http://127.0.0.1:8501，终止用该终端Ctrl+C。也可运行launch_demo.ps1（使用主独立Python）。需要本地模型时，选择“本地7B解析＋确定性工具执行”，模型Python填F:\anaconda3\envs\new2\python.exe；模型已准备在本工作区tools，不需要API Key。纯确定性模式不加载7B。

在“电路设计任务”，自然语言输入：

> 寻找增益至少95 dB、带宽至少1 MHz、相位裕度至少63度、功耗不超过0.3 mW的SMC放大器，功耗尽可能低，最多18次真实SPICE仿真。

选择workflow，取消历史复用，新搜索预算16、真实调用总上限18、数值方法bo，不额外声明PVT。点击执行。本次已真实完成：模型解析→检索来源→16次真实搜索（8初始＋8后续选点）→优化器独立复验→最终报告新鲜复验，共18。每次新运行会有新ID和耗时，不保证逐字节相同输出。

实测名义增益{metrics['gain_db']:.3f}dB、UGBW{metrics['ugbw_hz']/1e6:.5f}MHz、PM{metrics['phase_margin_deg']:.4f}°、功耗{metrics['power_mw']:.9f}mW、输出偏差{metrics['offset_v']:.9f}V。最终参数、原始OP/AC、报告见experiments/v1_0/ui_validation/report.json指向的真实目录；同参数800ppd加密复验A在ui_dense_audit/report.json。

“智能优化”看实际累计调用、可行候选数、失败/歧义和最优功耗轨迹。曲线是已测真实性能，不是模型预测。18包含最终复验，不等于18个不同训练设计。历史复用可跳搜索，所以若想演示参数优化务必取消历史。

“性能预测”输入最终五参数；界面偏置单位µA，JSON用A。预测是默认GP35，给五项数值/区间及适用范围；GP256在实验页单列，未替换。可以对照真实指标看误差，区间漏盖并不被隐藏；joint是旧显式校准工件而非新研究模型。预测可行仍未验证，不代表SPICE通过或统计95%安全。

任务完成区提供参数、预测、真实约束、AC曲线，以及“导出设计报告”和“导出结构化结果”两个按钮，分别导出Markdown和JSON。AC横轴频率为对数，观察增益与0dB交越；相位是原测试台注入传递定义，不能凭一条曲线声称全环路签核。报告应核对真实句柄、params、conditions、来源与全部PVT。

再演示第二种结果：切到确定性/结构化，规格80dB/1MHz/60°，勾历史复用并选全部七个额外工况（加名义共八角），总上限18。实际8次验证返回INVALID_OR_AMBIGUOUS，不能因名义满足而显示“鲁棒成功”；任角歧义时总体约束UNVERIFIABLE。

第三种结果：取消历史和PVT，总上限1。系统识别不足以覆盖最小8搜索及最终验证，返回BUDGET_EXHAUSTED，0次SPICE。输入负增益还会拒绝并清掉上一次成功展示，避免沿用旧结果。

六功能区：电路任务、性能预测、智能优化、真实验证、AI助手、实验与历史。AI助手默认展示可核查混合检索来源，可选本地解释仍实验性（正式引用仅2/4获内容支持）；历史可筛可行或失败/歧义。不要把未知风险当0%风险。

命令行真实本地入口：

```powershell
..\tools\product_clean_py312\python.exe -m analogpilot assist "增益至少95 dB、带宽至少1 MHz、相位裕度至少63度、功耗不超过0.3 mW" --mode workflow --local-python F:\anaconda3\envs\new2\python.exe --budget 16 --max-real-calls 18 --output experiments/my_assistant
```

CLI默认允许历史复用，完整新搜索用UI取消复用或design --no-history。输出必须新目录；现有结果不覆盖。自然语言缺单位或被模型错误解析会明确拒绝，不静默修成成功。状态对照：PREDICTED为预测、VERIFIED_FEASIBLE仅已验工况、VERIFIED_INFEASIBLE为性能不达、INVALID_OR_AMBIGUOUS为指标不可靠、SIMULATION_FAILED为执行失败、BUDGET_EXHAUSTED为预算耗尽；未声明其他PVT等于尚未验证。
""")
    write('docs/reproduction_guide.md',r"""
# 安装与独立复现（v1.0）

实测Windows、Python3.12.10、ngspice47。原0.2已从空site-packages安装依赖；v1复用这个隔离依赖运行时并仅升级wheel，不能称再次全新下载依赖。v1已核对全部已安装.py与wheel/源码一致、sys.path无开发src/主环境依赖；加载默认与研究GP、真实重训GP256与冻结预测delta0、单点仿真、8点优化加最终复验、本地7B解析/历史复验和HTTP启动/关闭均实测。证据experiments/v1_0/independent_install/report.json；98项全测试无skip。

本机直接使用..\tools\product_clean_py312\python.exe，启动见user_guide.md。新机器在本工程根创建独立环境：

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements/demo-py312.txt
.venv\Scripts\python.exe -m pip install pytest
.venv\Scripts\python.exe -m pip install -e . --no-deps
.venv\Scripts\python.exe scripts/fetch_upstream.py
$env:NGSPICE_EXECUTABLE='C:\path\to\ngspice_con.exe'
$env:ANALOGPILOT_PROJECT_ROOT=(Get-Location).Path
.venv\Scripts\python.exe -m analogpilot simulate --no-cache --set I_Ib=0.00003
.venv\Scripts\python.exe -m streamlit run dashboard/app.py --server.address 127.0.0.1
```

安装ngspice到任务目录或使用现有合法安装，不改系统级配置。下载脚本固定上游10093e3496ef2c7d06494d91d131b0cc5de6c25b，稀疏获取必要源码/PDK并拒绝覆盖脏目录，非全资产镜像。SKY130源Git版本未知，原始及仅LF归一化哈希追溯；原工艺Apache及MIT/BSD/发行组件通知保留。wheel还需要仓库configs/datasets/可信模型/上游资产，不是单wheel包含全PDK和7B。

本机实际依赖锁requirements/product-clean-observed-win-py312.txt；兼容分组demo-py312.txt等，安装下载原始报告在tools。主运行Python3.12/sklearn1.7.2；历史XGB2.1.1和CPU Torch2.2比较复用只读Python3.9环境，记录在环境报告。不要将Py39可选模型pickle盲装进Py312。7B单独target依赖、固定权重、下载哈希、OOM/量化历史及命令见local_model_setup.md；该环境只负责推理，不是重训LLM。

Linux等价路径（本机未实测Linux/WSL部署）：

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements/demo-py312.txt
.venv/bin/python -m pip install -e . --no-deps
.venv/bin/python scripts/fetch_upstream.py
export NGSPICE_EXECUTABLE=/your/path/ngspice
export ANALOGPILOT_PROJECT_ROOT="$PWD"
.venv/bin/python -m analogpilot simulate --no-cache --set I_Ib=0.00003
.venv/bin/python -m streamlit run dashboard/app.py --server.address 127.0.0.1
```

WSL2需要用户已有可用发行版/虚拟磁盘；本机VHDX问题未擅自改系统。Dockerfile和GitHub Actions提供但本机daemon/远程执行NOT_RUN，实测隔离Windows运行时是等价部署证据。无未经授权远程发布。

真实测试：设$env:ANALOGPILOT_REAL_TEST='1'，运行python -m pytest -q --junitxml=experiments/my_tests.xml --basetemp=experiments/my_test_tmp。新输出目录，实际消耗8次SPICE；缺依赖产生skip不等于通过最终验收。断言未降低或删除。可使用api：from analogpilot.agent import run_design；from analogpilot.agent.schemas import DesignIntent；run_design(DesignIntent(budget=8,max_real_calls=10),output='experiments/my_api',reuse_history=False)。

重训已公开数据作复现（不是新独立测试）：python scripts/train_surrogate.py --dataset datasets/v1_0 --models gp --seeds 0 --output-root experiments/my_model_replay。原生读训练256/验证32/80测试并隔离，歧义不回归，固定超参数；不得据这些已解封测试重新选型后再称独立评价。GP256工件experiments/v1_0/surrogate/gp_n256_seed0/model.pkl；默认GP由configs/model_manifest_v1.json哈希保护。未知来源pickle不得加载。

数据生成random/Sobol/LHS和并行支持见scripts/generate_dataset.py --help。v1_data/v1_surrogate/v1_optimization/v1_agent_evaluation_r2脚本是冻结研究协议，现有输出会拒绝覆盖/只读校验，不在交付目录重跑大实验。源码冻结Git、配置、选型/校准哈希和逐次结果保留，可在单独资产副本复现，不覆盖原证据；新的研究需新输出路径、新数据角色、独立测试与预算。

预算运行环境由ANALOGPILOT_CAMPAIGN_DIR指向包含baseline.json的任务专用目录；启动前原子扣费，失败/超时/重试仍计数，断点保留；不要重置旧SQLite或沿用耗尽活动。v1本轮上限2000/24h，开发最多1500以预留500最终验证；当前精确消耗见budget_report.json。ANALOGPILOT_FINAL_EVALUATION=1仅用于真正独立/正式/验收工作。CLI --resume只支持有可靠状态的BO/Sobol，配置/实现变化拒绝恢复；random/GA没有完整重建则明确拒绝。C歧义/B不达标不自动重试，执行D可以明确最多一次重试并计费。

预算/版本/PDK/模型/语料/意图/报告哈希均记录，原始成功和失败run_dir保留本地。Git共享代表原始证据在evidence/v1_0_cases及evidence/final_product_cases；庞大runs和本地7B/tools不全打包，重建下载路径公开。已发表holdout不能重新用作新调参测试。
""")
    write('docs/resume_project.md',"""
# 四类岗位简历项目经历（v1.0真实证据）

统一描述：基于AnalogGym-Opt二次开发的真实SPICE模拟电路数据、代理建模、约束优化和本地LLM工具平台。以下数字均见final_experiment_report与原始工件；不要写成原创GP/GRPO/PVT/MCP或7B训练。

## 半导体AI工程师

- 复现SKY130/ngspice放大器与网表参数写入，新增417次真实数据尝试，建立256有效训练、32验证、32校准和80独立混合测试，保留失败、波形及版本；识别粗AC漏检并撤回旧伪最优。
- 开发OP/AC/日志交叉核验、A/B/C/D/E状态及真实句柄报告，完成三个名义候选800ppd和8代表PVT验证，通过4/8、6/8、4/8，区分名义设计、测量歧义与鲁棒性。
- 集成六功能Streamlit，实际运行新参数搜索、PVT不通过、预算耗尽三种结果并导出真实证据。

## AI EDA算法工程师

- 独立实现局部测量状态记忆约束BO，以有效/拒绝经验调整候选选择，完成三规格×五种子×四方法60次cold与10次warm消融；新增1243次真实调用并合规复用500次，离线历史成本另计。
- medium五种子条件平均可行功耗0.316863→0.139765mW，冻结目标24次截断平均搜索调用20.8→13.4；hard功耗反向且总体9/15胜未达准入，保留负结果和标准BO默认，不宣称普遍加速。
- 完成逐种子、失败、置信区间、右截断、模型更新/选点和最终复验的公平成本评价，没有未复现GRPO优越性声明。

## 机器学习算法工程师

- 比较GP/XGBoost/5→32→32→5 PyTorch MLP，建立35/64/128/256×五初始化学习曲线，60固定候选（45新拟合）；训练/验证/测试按设计严格隔离。
- GP256在63个有效独立测试设计的平均NRMSE较GP35下降约81.22%，五项R²≥0.9967，增益MAE0.140dB、UGBW17.5kHz、功耗0.00055mW；17歧义测试单列。
- 联合校准覆盖34/63→63/63伴约5.86倍区间，公开错放与条件覆盖边界；GP256仍1次有效子群错放，按冻结规则不替换默认。独立环境同数据/种子重训预测delta0。

## 大模型应用算法工程师

- 部署固定Qwen2.5-7B NF4本地推理，未微调；开发12种Pydantic工具、语义拒绝守卫、不可上调预算、新鲜验证句柄及全部预声明PVT保护，实现需求到数值优化、真实仿真和报告闭环。
- 实现BM25/稀疏TF-IDF/RRF来源检索和同拓扑/工艺/协议历史经验，冻结语料与版本；30独立任务四路径120次实测，处理30/15/12/18，引用支持2/4，公开RAG负结果和非盲裁定限制。
- 将真实模型解析与可信确定性执行结合，UI新任务实际18次SPICE完成搜索/预测/复验，独立安装环境验证LLM与真实后端；自由Agent仍实验性，不将三演示宣传成正式任务高成功率。

工程：Python API/CLI/YAML、缓存/并行/预算/超时/重试/检查点、98项无skip含真实集成测试、独立v1wheel全部源码哈希核验、模型加载/重训/仿真/优化/Agent/HTTP实测；Docker/远程CI仅配置，未称线上生产。详细失败、成本与限定条件必须随面试解释。
""")
    write('README.md',fr"""
# AnalogPilot

真实SPICE驱动的模拟电路数据、代理建模、约束优化和本地LLM设计助手。[English](README.en.md)。v1.0为本地Git交付候选，{state}；没有公开发布。

本地Qwen7B解析自然语言 → 专业来源/历史检索 → GP预测 → 数值优化 → ngspice真实验证 → 参数、曲线及报告。仅SMC五变量/固定其余参数；名义模型TT/1.8V/27°C，有限PVT不等于良率。LLM固定权重NF4推理，没有微调/再训练。

```powershell
Set-Location F:\eda\AI_EDA_Workspace\AnalogPilot
..\tools\product_clean_py312\python.exe -m streamlit run dashboard/app.py --server.address 127.0.0.1 --server.port 8501 --browser.gatherUsageStats false
```

在界面选“本地7B解析＋确定性工具执行”，输入“增益至少95 dB、带宽至少1 MHz、相位裕度至少63度、功耗不超过0.3 mW”，取消历史，16搜索/18总调用。本机实测0.129446054mW，另800ppd复验A。按已验证工况解释，不是鲁棒最优。完整过程、预测对照和导出见[使用指南](docs/user_guide.md)，新机器见[安装复现](docs/reproduction_guide.md)及[本地模型](docs/local_model_setup.md)。

| 真实成果 | 结论和边界 |
|---|---|
| 数据 | 256有效训练/32验证/32校准/80全新混合测试，63有效17歧义，417新数据尝试 |
| 代理 | 35/64/128/256，GP/XGB/MLP各五初始化；GP256测试NRMSE约低81.22%，仍1错放，默认GP35不变 |
| 优化 | 三规格五种子四方法＋warm消融；状态记忆9/15胜未达11门槛，默认标准BO |
| PVT | 三候选800ppd均A；八角通过4/8、6/8、4/8，未全角通过 |
| Agent/RAG | 30独立任务×四路径处理30/15/12/18，引用内容支持2/4；自由Agent/知识解释实验性 |
| 工程 | 98项含真实集成测试无跳过；独立wheel模型/重训/仿真/优化/本地LLM/HTTP通过；UI三结果 |

![真实数据学习曲线](docs/figures/v1_0/learning_curve.png)

- [完整技术与入门报告](docs/final_technical_report.md) · [真实实验/负结果/曲线](docs/final_experiment_report.md)
- [模型研究](docs/v1_0_surrogate_report.md) · [优化及消融](docs/v1_0_optimization_report.md) · [PVT](docs/v1_0_pvt_report.md) · [Agent正式评价](docs/v1_0_agent_report.md)
- [验收矩阵](FINAL_ACCEPTANCE.md) · [状态](PROJECT_STATUS.md) · [架构/算法图](docs/architecture.md) · [个人贡献](docs/contribution_matrix.md)
- [四岗位简历](docs/resume_project.md) · [面试问答](docs/interview_qa.md) · [第三方许可](THIRD_PARTY_NOTICES.md)

本轮{budget['used']}/2000真实调用含全部失败/撤回/验收，历史累计{cost['total_known_spice_processes']}；精确原始账本experiments/v1_0/cost_ledger.json及budget_report.json。预测推理加速不是完整优化加速。旧40ppd伪最优、R1预算缺陷撤回、旧风险/模型升级失败保留。

上游[Computing Intelligent Decision Team/AnalogGym-Opt](https://github.com/Computing-Intelligent-Decision-Team/AnalogGym-Opt)，固定SHA10093e3496ef2c7d06494d91d131b0cc5de6c25b；电路/测试来源[CODA-Team/AnalogGym](https://github.com/CODA-Team/AnalogGym)，论文DOI10.1109/TCAD.2026.3733612。MIT/BSD/Apache原作者通知保留；GRPO/PVT/MCP/BO/Function Calling不冒称原创。Docker/远程GitHub Actions未执行，实测Windows隔离环境为部署替代。第二电路/跨PVT预测/商业签核未完成且不在当前声明范围。
""")
    write('README.en.md',fr"""
# AnalogPilot

Real-SPICE analog sizing, surrogate modeling, constrained search and a local-model assistant. Version1.0.0 is a local Git delivery candidate, not a public deployment. Chinese documentation: [README](README.md), [technical report](docs/final_technical_report.md), [installation](docs/reproduction_guide.md).

Local pinned Qwen2.5-7B NF4 extracts requirements, then a trusted workflow retrieves sources/history, predicts with GP, numerically optimizes, verifies with ngspice and exports Markdown/JSON. No LLM fine-tuning. Free tool-selection Agent modes remain experimental and separate from this workflow.

The scoped circuit is SKY130 SMC with five active variables; other parameters are fixed. The surrogate applies only at TT/1.8V/27°C. The new study contains256 accepted training,32 validation,32 calibration and80 new test designs (63 valid,17 ambiguous), generated from417 new real data attempts. GP/XGBoost/MLP learning curves cover35/64/128/256 at five initializations. ResearchGP256 reduces mean normalized test RMSE by about81.22% versusGP35, with R²≥0.9967, but one valid-subgroup false acceptance vetoes promotion. DefaultGP35 remains; neither predictor can release designs without real SPICE.

Formal optimization covers three frozen specs, five seeds and four methods, plus ten warm ablations:1243 new calls and500 eligible old calls reused. Status memory wins9/15 pairs, below its frozen11-win promotion gate. Medium results improve, hard conditional power worsens; standard BO stays default. Prior acquisition costs are explicit. Three preselected candidates pass dense800ppd nominal audits but only4/8,6/8,4/8 representative corners. No yield, full signoff, GRPO superiority or universal optimization-speedup claim.

Thirty authored independent tasks evaluated through four paths produce120 runs: handled30/15/12/18 and feasible designs4/2/1/3 out of five design tasks. Citation support is2/4 under nonblind project-assistant review, not an external expert result. RAG does not reliably improve completion. A withdrawn R1 budget-protocol defect and its45 real calls remain accounted for.

Actual validation:98 tests including real SPICE, no skips; three UI outcomes (verified feasible, ambiguous PVT, exhausted budget); installed wheel byte checks, identical GP256 retraining replay, real simulation, optimization, local7B workflow and HTTP start/stop. Existing isolated dependencies were reused for the v1 wheel upgrade; this is not a second clean dependency installation. Docker/remote CI were not executed; tested isolated Windows is the deployment alternative.

```powershell
..\tools\product_clean_py312\python.exe -m streamlit run dashboard/app.py --server.address 127.0.0.1 --server.port 8501
```

For another machine create a Python3.12 venv, install requirements/demo-py312.txt, install the package, run scripts/fetch_upstream.py and configure NGSPICE_EXECUTABLE. The wheel requires the checkout's configs/data/trusted models and pinned upstream assets. Optional local7B uses the separate documented CUDA runtime. Linux instructions are supplied but not tested on this host.

New campaign:{budget['used']}/2000 SPICE attempts including failures, withdrawn runs and validation; total known historical processes:{cost['total_known_spice_processes']}. Full evidence:[experiments](docs/final_experiment_report.md), [acceptance](FINAL_ACCEPTANCE.md), [architecture](docs/architecture.md), [contributions](docs/contribution_matrix.md), [licenses](THIRD_PARTY_NOTICES.md). Large local runs and7B weights are not bundled as a full asset mirror; representative raw evidence and download/reproduction instructions are retained.

Based on [AnalogGym-Opt](https://github.com/Computing-Intelligent-Decision-Team/AnalogGym-Opt), commit10093e3496ef2c7d06494d91d131b0cc5de6c25b, with circuits/testbenches from [AnalogGym](https://github.com/CODA-Team/AnalogGym). MIT/BSD/Apache attribution retained. Existing BO, GP, conformal, upstream GRPO/PVT/MCP and function calling are not claimed as original theories. No publication, paid APIs, commercial licenses or cloud usage.
""")
    names=['真实电路仿真','充分真实数据与独立代理评价','独立优化算法实现与公平评价','三规格正式对照与消融','本地需求到真实设计闭环','所有真实可行输出均有原始证据','失败/歧义与非法参数守卫','八代表PVT含组合真实验证','本地Qwen7B实际工具调用','30独立任务RAG/历史评价','六功能UI及三不同结果','真实测试与独立安装全链','许可/文档/四岗位/问答']
    found={r['id']:r for r in audit.get('checks',[])}
    lines=['# AnalogPilot v1.0 最终验收矩阵','',state+'。性能努力目标未达与研究评价完成分开，边界为单SMC五维本地产品。','',
      '| 验收 | 状态 | 可核查证据与限制 |','|---|---|---|']
    for letter,name in zip('ABCDEFGHIJKLM',names):
        c=found.get(letter);e=json.dumps(c['evidence'],ensure_ascii=False) if c else '最终机器审计待完成；阶段真实工件见docs/final_experiment_report.md'
        lines.append(f"| {letter} {name} | {c['status'] if c else 'PARTIAL'} | {e} |")
    lines+=['','最终机器审计experiments/v1_0/release_audit.json；当前数值发布源及最终Git提交见git log，不在文件中虚构自身未来SHA。',
      f"本轮{budget['used']}/2000、开发{budget['development_attempts']}、独立/正式/最终{budget['final_evaluation_attempts']}，0未完成；24小时以内。失败/撤回/测试均计。",
      '','未升级/未达预期：GP256零错放门槛、状态法11/15门槛、LR/RF风险部署、可靠自由专业问答。均保留代码与负结果；默认GP35/标准BO，推荐自然语言用实际模型解析＋可信执行，不混淆正式自由Agent评价。',
      '','未完成可选项：第二电路优化闭环、跨PVT/拓扑模型、LLM微调、复杂RL、全角/硅片签核、统计良率；Docker/远程CI NOT_RUN，独立Windows为实际部署替代。上述可选项不冒称通过。']
    write('FINAL_ACCEPTANCE.md','\n'.join(lines))
    write('docs/final_acceptance_report.md','# v1.0 最终验收\n\n'+state+'。\n\n完整13项矩阵见[FINAL_ACCEPTANCE](../FINAL_ACCEPTANCE.md)，原始机器证据[release_audit](../experiments/v1_0/release_audit.json)。\n\n这不是仅凭文件存在或测试数量通过：逐次原始OP/AC/日志、数据角色与冻结哈希、70正式运行、真实报告句柄、120Agent路径、三UI结果与独立安装均核对。性能负结果及未执行Docker/远程CI明确保留。旧0.2验收保留在Git历史和experiments/final_product_v1，不替代本轮A–M。')
    status=f"""# AnalogPilot 当前状态：v1.0

{state}。目标附件4f1b2eb5-e810-4b9a-9bb8-7accf8577d8b/pasted-text-1.txt，验收FINAL_ACCEPTANCE.md和experiments/v1_0/release_audit.json。只本地Git交付，无远程发布。

- 256有效训练、32验证、32校准、80新独立混合测试63ok/17C；417次数据尝试、原始失败全部保留。
- GP256测试平均NRMSE约低81.22%、R²≥.9967，但有效子群1错放，冻结门槛否决默认升级；仍GP35，标准BO。新研究校准34/63→63/63且宽约5.86倍，实验性。
- 三规格五种子四方法60cold＋10warm，1243新调用、500既有合规复用；状态法9/15胜未达11，hard负结果不隐藏。
- 三名义候选800ppd A，八PVT通过4/8、6/8、4/8；有限角验证非良率/鲁棒最优。
- Qwen7B固定量化推理无微调。R2三十独立请求四路径120次，处理30/15/12/18，引用2/4；R1协议缺陷撤回45次成本保留。推荐实际LLM解析＋确定性执行，新入口独立验证，不冒称正式30题高成功率。
- 当前UI三不同结果26次，新搜索0.129446054mW另800ppd A；98真实集成/单元全通过、无skip；独立v1wheel全部源码一致、重训预测delta0、真实单点/优化/LLM/HTTP11次通过。
- 本轮{budget['used']}/2000、历史总{cost['total_known_spice_processes']}、0未完成、45新研究fits＋1重训。观察Token和完整开销见cost_ledger，R1在途未知不当零。

启动：..\\tools\\product_clean_py312\\python.exe -m streamlit run dashboard/app.py --server.address 127.0.0.1 --server.port 8501。详见docs/user_guide.md、reproduction_guide.md、final_technical_report.md、final_experiment_report.md。四岗位和问答已按新证据更新。

限制：单SMC五维名义GP，非跨PVT/拓扑；学习风险NO-GO；自由LLM/RAG不可靠；E仅单元验证；无GRPO公平排名/第二电路/商业签核/Docker/远程CI。Windows独立运行时实测作部署替代。旧结果/负结果在原目录与Git历史。

继续研究：新冻结假设、独立holdout和预算，不复用已解封测试选型或放宽门槛。最终交付SHA以git log为准，数值冻结源、选择/校准和语料快照分别记录，不能把事后恢复快照叫事前提交。
"""
    write('PROJECT_STATUS.md',status)
    write('CONTRIBUTION_MATRIX.md','# v1.0 个人贡献索引\n\n详细原始/个人对照见[docs/contribution_matrix.md](docs/contribution_matrix.md)。三主线：真实配对仿真与独立代理评价；低复杂度状态记忆约束优化及公平多规格实证；专业来源/历史和真实句柄守卫的本地LLM工具闭环。\n\n新增256训练/80测试、60固定模型评价、70优化运行、30独立请求四路径、三UI结果及独立v1安装；GP256/状态法/学习风险/RAG未达门槛或期望均保留。原电路/GRPO/GNN/PVT/MCP及标准GP/BO/Function Calling不是个人原创。没有LLM微调。')
    for file,text in {
      'docs/contribution_matrix.md':'\n\nv1.0补充：417真实数据尝试、256有效训练/32验证/32校准/80独立混合测试；三模型四规模五初始化；三规格五种子四方法及warm70运行；状态记忆9/15未升级；三候选八角及800ppd；30独立Agent任务四路径120次，引用2/4；12typed工具与实际LLM解析＋可信工作流；98无skip测试、独立v1wheel全源码/重训/真实后端验证。完整量化及负结果见final_experiment_report.md。',
      'docs/interview_qa.md':'\n\n51. 为何GP256更准还不替换默认？答：事前冻结有效子群零错放准入，测试仍1次，不能看结果改门槛；保留旧默认不代表其更准，最终仍要SPICE。\n\n52. 五初始化是否五个独立测试集？答：不是，共用冻结测试，仅反映拟合初始化差异，不能扩大独立样本数。\n\n53. 80新测试为何只63个进入回归指标？答：17个测量歧义没有可信回归标签，但它们仍进入状态/全体错放评价和成本，不能静默删除。\n\n54. GP预测改善能否证明BO变快？答：正式cold BO另做在线拟合，不读取静态研究GP；必须按同目标、相同仿真预算独立比较。\n\n55. 目标调用未达如何统计？答：保留失败及24次右截断，报告达标比例和限制平均次数，不能只对成功者平均。\n\n56. 状态法9/15胜为何不部署默认？答：未达事前11门槛，hard功耗反向，保留研究选项和标准BO。\n\n57. 引用原文真实为何主张可能错？答：超时日志不能支持性能不达标；成员关系/引文匹配与语义支持是不同检查。\n\n58. 新workflow是否让Agent完成率变高？答：它是独立的真实LLM解析＋可信执行入口，只验证演示/安装，不替换原30题四路径结果。\n\n59. 独立重训delta0说明泛化100%吗？答：只证明同数据/种子/实现的重现，不是新独立泛化或测试数据增加。\n\n60. 八角6/8等于75%良率吗？答：不是，角是人为代表条件，不是随机制造分布；只报告有限工况通过数。'
    }.items():
        old=(ROOT/file).read_text(encoding='utf-8')
        marker='v1.0补充：' if file.endswith('contribution_matrix.md') else '51. 为何GP256'
        if marker not in old:write(file,old+text)
    write('docs/demo_walkthrough.md','# v1.0演示入口\n\n当前完整启动、自然语言新搜索、预测/真实结果对照、八角不通过和预算耗尽、导出及解读统一维护在[user_guide.md](user_guide.md)。真实三结果证据experiments/v1_0/ui_validation/report.json，旧演示原始结果和Git历史完整保留，避免重复维护不同默认版本。')
    print('Updated current v1 delivery docs; acceptance:',state)


if __name__=='__main__':main()
