"""Render release documentation from saved evidence; never fit or simulate.

Historical reports remain snapshots. This script updates only the current product
guides and adds an explicit pointer where older documents could be misleading.
"""
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
PRODUCT=ROOT/'experiments/final_product_v1'


def read(path):
    return json.loads((ROOT/path).read_text(encoding='utf-8'))


def write(path,text):
    (ROOT/path).write_text(text.strip()+'\n',encoding='utf-8')


def main():
    reliability=read('experiments/final_product_v1/reliability_audit_v2/summary.json')
    risk=read('experiments/final_product_v1/failure_risk/test/evaluation.json')
    selection=read('experiments/final_product_v1/failure_risk/selection.json')
    model=read('experiments/model_refinement_v1/evaluation.json')['results'][0]
    cold=read('experiments/optimization/cold_v3/analysis.json')
    warm=read('experiments/optimization/warm_v3/analysis.json')
    cases=read('experiments/final_product_v1/system_validation/summary_resumed.json')['cases']
    write('docs/simulation_reliability_report.md',f'''
# SPICE 可靠性与测量证据

本轮默认 GP 未改。优先修复仿真结束后“数字存在但不能用于设计判断”的问题。实现位于 `src/analogpilot/simulator/reliability.py`，版本 `evidence_checks_v1`；独立于仿真前风险模型。

| 分类 | 含义 | 判据与处理 |
|---|---|---|
| A | 测量有效且满足当前规格 | 有效 OP/AC、唯一交越、所有数值约束通过 |
| B | 测量有效但不满足规格 | 保留真实性能；不作为仿真失败训练标签 |
| C | 指标缺失或歧义 | 零/多次单位增益交越、缺失数据、OP/AC/日志不一致；禁止发布为可行 |
| D | 执行失败 | 非零返回码、fatal/分析终止、超时；最多一次显式重试，预算照扣 |
| E | 工作状态异常 | 当前检查输出超供电轨±50mV；拒绝指标，不声称已检测全部晶体管失效模式 |

没有传入规格时，有效测量标为 `VALID_UNASSESSED`，不会擅自标 A/B。分类随请求规格变化，原始测量不会随之改写。

检查原始 ASCII OP 的465变量格式、有限数和唯一变量名；供电/输出/供电电流存在且供电与请求相符；日志实际 TEMP 与请求相符。AC 必须为有限三列、频率正且递增。独立重算0dB交越和展开相位，并核对测量：增益0.01dB、UGBW相对5e-4或1Hz、相位模360差0.05°。功耗用 `-VDD*i(vvdddc)*1000` 转 mW，并与OP核对；offset采用上游测试台输出相对 VDD/4 的偏差，不能直接称通用输入失调电压。

phase_margin_deg 沿用上游注入传递函数在交越处的相位约定。它不是全部反馈环路的Nyquist、瞬态或硅后稳定性签核。多交越保守拒绝代表测量策略不接受，不能据此断言电路物理上必然不稳定。有限400ppd网格仍可能遗漏细节，正式选定的历史最佳另有800ppd检查。

只读审计600条cold搜索记录及7个共享原始案例：{reliability['category_counts']}；187多交越、1零交越，原ok记录新增拒绝{reliability['legacy_ok_now_rejected']}条。不是607个独立设计，也不是新产生607次仿真。源JSONL哈希及逐条分类在 `experiments/final_product_v1/reliability_audit_v2/`，旧结果未覆盖。

本轮另实际执行合法偏置变化、缺include、极短超时、无交越、失败后重试、缓存篡改恢复及PVT等测试。D为明确标注的进程故障注入，真实启动ngspice；没有将其伪装为自然电路故障。E与NaN/缺数据/日志不一致采用单元测试，实际数据没有观测到E，不能报告E类经验识别率。

缓存签名包含工艺、参数、协议、可执行文件与守卫源码哈希；命中时重新核对记录、路径和原始OP/AC。缓存不满足条件会新跑仿真。最终 verify 强制禁用缓存。超时保留部分stdout/stderr，所有失败保留run_id。

依据：[ngspice官方手册入口](https://ngspice.sourceforge.io/docs.html)、[官方AC分析说明](https://nmg.gitlab.io/ngspice-manual/analysesandoutputcontrol_batchmode/analyses/ac_small-signalacanalysis.html)、实际上游网表与原始波形。本报告的误差容限是项目工程政策，不是PDK保证。
''')
    rows=[]
    for name,result in risk['evaluations'].items():
        m=result['thresholds']['0.5']
        rows.append(f"| {name} | {m['precision']:.3f} | {m['recall']:.3f} | {m['f1']:.3f} | {m['pr_auc_average_precision']:.3f} | {m['valid_rejected_n']}/36 | {m['invalid_allowed_n']}/4 | {m['allowed_fraction']:.3f} |")
    write('docs/failure_detection_report.md','''
# 仿真前风险研究：独立评价与 NO-GO

冻结源 ac66ef04c5c9507791deab3d19053f496738a86b；配置 `configs/final_product_risk_frozen.yaml`，证据 `experiments/final_product_v1/failure_risk/`。只读复用cold历史得到403个唯一训练设计：A188/B84/C131。标签是测量无效 C/D/E；B属于正常测量。五个归一化设计参数是唯一特征，没有使用事后性能或日志，工况固定TT/1.8V/27°C。

预先冻结 legal-only、标准化Logistic(C=1,balanced)、RandomForest(200树,depth6,leaf3,balanced)、冻结GP标准差经验CDF代理。后者是排序启发式，不是失败概率，也没有重新训练GP。四个候选只有LR/RF实际拟合分类器。

新40点验证 A29/B9/C2；预设至少5个无效样本的准入条件失败。保留 legal_only、阈值1.01，不降低门槛、不追加点数。随后一次性解封新40点测试 A26/B10/C4；未使用上一轮公开blind作选型。训练/验证/测试设计ID不重叠。测试只有4个无效，以下固定0.5阈值数字是诊断，不是五种子正式分类比较，更不能事后选择LR部署。

| 候选 | Precision | Recall | F1 | AP(PR面积摘要) | 有效误拒 | 无效放行 | 允许比例 |
|---|---|---|---|---|---|---|---|
'''+ '\n'.join(rows)+'''

全部冻结阈值0.1/0.25/0.5/0.75/0.9/1.01的覆盖与错误率、逐点分数、拟合耗时和采样输入均已保存。API 返回 `risk_known=false, high_risk=null`，分数0代表当前策略不惩罚，不代表失败概率0%。风险只影响优先级，不允许硬发布或替代SPICE。D/E没有充分训练数据，不能推广至不收敛/异常工作点识别。

候选风险cEI已独立实现 `log(cEI)+log(max(0.05,1-risk))`，每第五个自适应步骤取消风险惩罚保留探索。准入失败后risk=0，数学上与标准cEI完全相同，单元测试验证这一等价性。因此取消原130次无区别BO重复实验；没有下游收益数据，不宣称节省仿真或风险优化优于BO。主个人算法仍为已完成五种子公平消融的局部状态记忆，见 algorithm_design.md。

本方向一轮有假设研究，80次新SPICE全计入成本。结论：确定性事后检查可交付；仿真前学习风险和下游风险优化 NO-GO。需要更多新的失败样本及任务外验证后才能重新冻结研究，旧测试不再是可调参holdout。
''')
    interval_rows=[]
    for target in model['scores']:
        raw=model['intervals']['raw']; cp=model['intervals']['joint_conformal']
        interval_rows.append(f"| {target} | {raw['marginal_covered_n'][target]}/23 | {cp['marginal_covered_n'][target]}/23 | {raw['mean_width'][target]:.6g} | {cp['mean_width'][target]:.6g} |")
    optrows=[]
    for scene,data in [('cold',cold),('warm',warm)]:
        for r in data['methods']:
            optrows.append(f"| {scene} | {r['method']} | {r['seeds']} | {r['mean_best_power_mw']:.6f} ± {r['std_best_power_mw']:.6f} | {r['mean_wall_s']:.2f} | {r['verified_successes']}/5 |")
    case_rows=['| '+c['name']+' | '+str(c.get('result_state','CHECKPOINT_RESUMED'))+' | '+str(c['real_calls'])+' |' for c in cases]
    write('docs/final_experiment_report.md','''
# 最终真实实验汇总

所有正式数值比较使用冻结规格、single_condition_v3_400ppd、同一五维域。原始数据、失败、旧40ppd撤回和负结果均保留。新产品验收是兼容性/可靠性测试，不能替代历史正式多种子比较。

代理：128个独立设计、64次同设计加密复验；当前64点54ok/10ambiguous，按设计分35/8/11。GP/XGBoost/CPU PyTorch MLP各五初始化，只用验证选型，GP测试11点gain MAE1.121dB、UGBW60.1kHz、power0.00486mW。模型详细MAE/RMSE/R²、拟合与推理计时、约束错放在 surrogate_report.md 与各report.json。单点推理加速不等于完整优化加速，不能据此宣称降低设计总耗时。

后续3候选×5初始化15fits。加性趋势GP验证NRMSE改善4.72%，未达冻结5%；历史增强模型PM退化，不推广。默认GP及原数据哈希保持。另64新点用于28ok校准/23ok独立盲评：默认均值相同，仅可选联合区间变宽。

| 指标 | 原区间覆盖 | 校准覆盖 | 原平均全宽 | 校准全宽（相同物理单位） |
|---|---|---|---|---|
'''+ '\n'.join(interval_rows)+'''

五指标联合12/23→23/23，平均归一化宽度约3.95倍，区间评分变差。保守数值判定通过14→11，ok子群错放1→0，但全部32尝试的点预测仍错放10（含9歧义）。校准条件是同分布且测量ok子群，不能赋予BO自适应点、PVT或全部失败设计95%保证；不是100%准确率。API显式opt-in，未替换默认、未证明优化收益。

| 场景 | 方法 | 种子 | 最终功耗均值±标准差 mW | 平均完整运行秒 | 独立复验成功 |
|---|---|---|---|---|---|
'''+ '\n'.join(optrows)+'''

cold每方法每种子24搜索+1独立复验，共625；warm两方法各五种子16+1，共170新调用，并各共享同64条历史（历史采集/重验成本独列）。状态记忆cold三胜两负、warm四胜一负，cold均值受标准BO两次停滞影响。标准BO是移除状态记忆的消融；warm给双方相同先验是历史复用消融。首次可行调用序列相同，不能宣称同目标样本数减少。没有另把标准EI/约束概率命名为创新；GRPO依赖与公平预算不可复现，未纳入性能排名。

历史最佳名义0.125728255mW、130.294dB、1.0361MHz、88.005°；400→800ppd一致，仅3/6代表角通过。人工Ib30参考6/6通过，不能称自动鲁棒最优或统计良率。已撤回40ppd 0.121835mW接受性。

新可靠性/风险见 simulation_reliability_report.md 与 failure_detection_report.md；独立风险测试只有4个无效，未部署。risk=0的bo_risk是标准BO等价路径，未浪费130次预算重复评价，未伪造其优化收益。

| 新系统场景 | 状态 | 真实尝试 |
|---|---|---|
'''+ '\n'.join(case_rows)+'''

11场景共26次；include/timeout明确故障注入，checkpoint保留2次已完成后恢复、总5次。初版PVT测试错误预期仅“不达标”，实际低压多交越C优先；原失败summary保存，修正分类预期而未改约束。额外手工Ib30六工况全通过。六页面AppTest真实新搜索18次、功耗0.129446mW，JSON/Markdown两种下载；非法输入清除旧结果。最终重复验收与完整预算以 final_acceptance_report.md / budget_report.json 为准，不相加重复统计场景摘要。

真实LLM正式80任务（4路径各20、优化器种子5个、greedy非随机LLM种子）：确定性20、plain17、RAG11、RAG+历史13，389次SPICE，61份发布报告均有新鲜验证。独立解析26/30与规则持平；知识引用3/8支持（项目助手非盲评）。新增产品兼容smoke另列，不混入80任务或改旧结论；RAG并未稳定提高可靠性。专业解释需要来源和数值工具，不能把检索分数当事实正确率。

完整成本：experiments/resource_ledger.json 与 final_product_v1/budget_report.json；包含失败、重试、撤回、复验、测试，65独立代理fits之外另有2分类器fits及在线BO更新。逐调用wall sum不是CPU时间；未知历史加载耗时不填0。训练/推理/选点/仿真/模型部署分别核算，无付费API、无模型微调。

![真实五种子优化](figures/optimization_results.png)
![模型改进与校准代价](figures/model_refinement.png)
![真实四路径Agent](figures/local_agent_results.png)
''')
    write('docs/user_guide.md',r'''
# 启动与完整操作演示

本机已配置两个独立Python3.12运行时。PowerShell执行：

```powershell
Set-Location F:\eda\AI_EDA_Workspace\AnalogPilot
..\tools\product_clean_py312\python.exe -m streamlit run dashboard/app.py --server.address 127.0.0.1 --server.port 8501 --browser.gatherUsageStats false
```

打开 http://127.0.0.1:8501 。原开发解释器 `..\tools\python312\python.exe` 同样可用；也可运行 `launch_demo.ps1`，无需修改系统执行策略，若被本机策略阻止则使用上面的Python命令。Ctrl+C停止服务。

在“电路设计任务”输入：**寻找增益至少80 dB、单位增益带宽至少1 MHz、相位裕度至少60度、功耗不超过0.2 mW的放大器，并尽量降低功耗。** 首次演示保持确定性控制器；本地7B是可选模块，需要额外权重和CUDA环境，不是训练本项目的必需条件。

先在“电路性能预测”填写/保持合法参数，选择默认GP或实验joint_conformal并点预测。显示五项均值、区间、模型与数据版本、适用范围和风险提示。这里只产生PREDICTED/UNCERTAIN等状态；没有SPICE验证句柄。风险未知是当前分类器未通过准入，不是0%失败。超出五维训练域、改固定参数或PVT，模型会拒绝/提示转真实仿真。

回任务页，关闭“复用历史”以展示新优化，选择16点搜索与总预算18（16搜索、优化器自身最终检查1、报告独立验证1），标准BO，TT/1.8V/27°C，启动。进入“智能优化”查看每次真实调用、累计计数、可行数、拒绝状态、最佳可行功耗曲线。预算不足会明确退出；不会用预测假装完成。

本项目已执行这一流程：18次SPICE，最终约0.129446mW；它是固定演示条件的实测，不保证任意种子/机器完全相同。历史最佳0.125728mW来自另一次正式实验，不能混作本次搜索结果。打开历史复用则通常只需要重新真实验证选中历史设计，历史采集成本仍存在。

在“真实验证”读取本次参数、OP与AC响应和约束。增益看低频幅值；带宽看唯一0dB交越；相位按本测试台约定读取；功耗mW越小越好但必须先满足规格。检查状态必须为VERIFIED_FEASIBLE，source=real_spice，且每个预声明工况都有验证ID。C类原始数字只用于诊断，不可当合格性能。任一角歧义时总约束为UNVERIFIABLE；只检查名义点不能称PVT通过。

点击Markdown/JSON下载报告。JSON含参数、真实指标、逐角状态、约束、验证ID、源版本和模型信息；同目录tool_events.jsonl记录工具链，runs下保留网表、OP、AC和日志。报告不能接受手填性能，也不能拿预测句柄发布。部署权重/模型pickle仅加载本项目受哈希保护的可信资产。

“AI设计助手”可检索知识/失败案例与来源，解析需求并调用确定性工具链；任务页选本地模型时才是真实LLM控制。历史80任务显示RAG可能降低任务完成率，不能把回答当签核结论。“实验与历史”显示真实对照与版本匹配历史，可查看成功和失败。11typed工具见代码schemas；无LLM仍能完成核心闭环。

CLI等价演示（输出目录每次换新）：

```powershell
..\tools\product_clean_py312\python.exe -m analogpilot design --intent configs/product_demo_intent.yaml --max-real-calls 18 --output experiments/my_design_001
..\tools\product_clean_py312\python.exe -m analogpilot design "增益至少80 dB、带宽至少1 MHz、相位裕度至少60度、功耗不超过0.2 mW" --no-history --budget 16 --max-real-calls 18 --output experiments/my_design_002
```

Python API：`from analogpilot.agent import run_design`，传入`DesignIntent`或同字段dict。max_real_calls是全流程真实尝试上限，budget仍兼容旧API表示搜索上限。优化方法bo是保守默认，bo_status显式可选；bo_risk当前风险门控未通过，是等价路径，不推荐作为创新演示。

常见结果：VERIFIED_INFEASIBLE=测量可信但规格未达；INVALID_OR_AMBIGUOUS=测量不能判断；SIMULATION_FAILED=进程/超时；BUDGET_EXHAUSTED=预算内没有获得完整已验证可行设计。保留失败目录检查日志，修改需求请新建任务，禁止悄悄放宽同一任务规格。PVT最多是所列有限角的验证，不是统计良率。
''')
    write('docs/reproduction_guide.md',r'''
# 安装、复现与发布候选验证

已实际验证Windows10（build19045）、Python3.12.10、ngspice47，以及全新site-packages的独立安装；Docker和远程Actions尚未运行。Linux步骤是提供的复现路径，不冒充本机已执行。

在独立AnalogPilot仓库根目录，建议Python3.12创建venv（不修改系统配置）：

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements/demo-py312.txt
.venv\Scripts\python.exe -m pip install -e . --no-deps
.venv\Scripts\python.exe scripts/fetch_upstream.py
$env:NGSPICE_EXECUTABLE='F:\eda\AI_EDA_Workspace\tools\Spice64\bin\ngspice_con.exe'
$env:ANALOGPILOT_PROJECT_ROOT=(Get-Location).Path
.venv\Scripts\python.exe -m analogpilot list-circuits
.venv\Scripts\python.exe -m analogpilot simulate --set I_Ib=0.00003
.venv\Scripts\python.exe -m streamlit run dashboard/app.py --server.address 127.0.0.1
```

ngspice来自官方发布，遵守发行包各组件通知；新机器请将NGSPICE_EXECUTABLE改为自身路径或把已安装ngspice放PATH。Linux可用现有ngspice和`.venv/bin/python`运行同样Python命令。上游下载脚本固定SHA10093e3496ef2c7d06494d91d131b0cc5de6c25b，以稀疏方式取源码/工艺模型，检查已存在目标且拒绝覆盖脏目录；不是全仓库资产镜像。SKY130工艺Git SHA未知，使用固定上游+逐文件SHA，保留Apache通知。

主运行依赖锁 `requirements/demo-py312.txt`；本机新环境全部实际版本见 `requirements/product-clean-observed-win-py312.txt`，下载URL及archive hash见clean_dependencies_install_report.json。无需安装上游GRPO/GNN或训练LLM。三模型历史复现实验可选第二环境见environment.md；运行主平台只需GP依赖。真实LLM7B配置见local_model_setup.md，已有24GB RTX4090D验证；未声称8GB显存必能运行。

模型/数据随项目保留：默认GP由configs/model_manifest_v1.json哈希锁定，joint校准单独opt-in。pickle加载前先校验固定哈希；不要替换为未知来源文件。数据35/8/11与已解封blind不得用于事后选型。本机CRLF与LinuxLF通过显式仅换行归一化内容哈希等价，原始字节哈希照常保留，不能允许其他网表内容变化。

真实集成测试：

```powershell
$env:ANALOGPILOT_REAL_TEST='1'
.venv\Scripts\python.exe -m pytest tests -q --junitxml=experiments/my_tests.xml --basetemp=experiments/my_test_tmp
```

当前发布源87项全通过，没有跳过真实测试。pytest目录应每次用新名称；失败JUnit和raw保留。测试会调用实际ngspice，不能当纯单元测试估算成本。无ngspice时真实测试可跳过，但必须如实报告未完成本地真实验收，不能搬用本机结果冒充。

数据生成支持random/sobol/lhs、workers、种子与失败保留，先读`python scripts/generate_dataset.py --help`；不要直接重跑所有大实验。数据、优化脚本均使用新输出目录。优化CLI `--resume` 支持已完成记录恢复；仅支持有可靠检查点的BO/Sobol，参数、规格、先验或实现改变会拒绝恢复，随机/GA未实现完整状态重建则明确拒绝。超时失败可显式重试一次，歧义及性能不达标不自动重试。

本轮开发全部通过持久SQLite原子预算上限300次，开发最多212以保护88次最终评价。新研究应另建冻结账本，不能重置旧账本或覆盖旧结果。最终导出budget_report.json供Git追踪，SQLite为本机运行状态。所有失败/重试/独立复验均计入真实调用。

实测安装验收脚本 `scripts/validate_clean_install.py` 用独立runtime执行wheel模块字节核对、真实CLI、新鲜验证与HTTP健康检查；`validate_product_ui.py`实际AppTest点按钮并导出；`validate_product_system.py`覆盖错误/预算/PVT；`validate_product_agent.py`使用真实7B，不是mock。均拒绝覆盖旧目录。最终证据路径见final_acceptance_report.md。CI配置.github/workflows/ci.yml和Dockerfile是待外部平台验证的复现工件，不是已通过的远程执行记录。

兼容说明：旧budget含义保持搜索预算；新max_real_calls明确总预算。旧小写status保留，新增大写result_state。报告约束对全部预声明PVT汇总，nominal_constraint_checks单列；遇歧义显示UNVERIFIABLE。默认GP、标准BO和确定性控制器保持；新增风险及joint校准不自动启用。core wheel需要仓库的configs/datasets/可信模型与上游资产，不能仅复制wheel声称完整独立部署。
''')
    write('docs/final_technical_report.md','''
# AnalogPilot 最终技术报告（0.2.0）

## 1. 企业问题与项目边界

模拟电路没有一个通用公式直接给出所有晶体管尺寸。工程师反复改尺寸、运行SPICE、检查增益/带宽/稳定性/功耗及工艺角，仿真昂贵且失败输出可能具有误导性。AnalogPilot把这一循环做成可审计的小规模实验平台，面向求职展示与算法验证；当前只优化SMC放大器五个参数，不代表完整芯片自动设计或商业签核。

## 2. 原始项目及继承内容

AnalogGym-Opt提供真实电路环境、参数写网表、ngspice调用/测量、GRPO/RGCN策略、PVT与VAE、MCP/历史档案等。源码分析见upstream_analysis.md。上游SHA10093e3496ef2c7d06494d91d131b0cc5de6c25b保持独立且未修改。MIT、AnalogGym BSD和SKY130 Apache通知保留；不把原GRPO/PVT/Agent/MCP包装为个人发明。论文DOI10.1109/TCAD.2026.3733612，全文未获取，未宣称读完全文。

## 3. 新增实现与模块输入输出

| 模块 | 输入 | 处理 | 输出 |
|---|---|---|---|
| circuits | 电路ID、尺寸、工况 | 合法边界/离散量化与版本核验 | 合法完整参数、内容哈希 |
| simulator | 参数+PVT | 隔离目录写网表、预算预扣、运行ngspice、超时/缓存 | 原始OP/AC/日志与测量记录 |
| reliability | 真实记录/原始数据/可选规格 | 返回码、日志、OP/AC/单位及交越交叉检查 | A/B/C/D/E及原因 |
| datasets | 域、采样器、种子 | random/Sobol/LHS并行调用、失败保留、分组拆分 | 配对JSONL与QA |
| surrogate | 五维设计 | 固定GP或可选联合区间、范围/哈希检查 | 五项预测及不确定性，非真实性能 |
| optimization | 冻结规格、预算、可选历史 | 标准约束EI或独立状态记忆选点，迭代真实更新 | 最优真实可行参数、逐步记录 |
| risk | 仿真前参数 | 已冻结候选比较，未通过部署门控则返回unknown | 排序风险，不发布设计 |
| verification/report | 本次新鲜验证句柄、全部预声明角 | 核对参数/意图/工况、汇总约束 | 状态、真实指标、Markdown/JSON证据 |
| Agent/RAG | 自然语言/知识查询 | 11typed工具、混合检索、版本匹配结构化历史 | 可追踪工具链及可核查来源 |
| UI/CLI | 自然语言或YAML | 同一后端、进度、错误展示和导出 | 六页面交互或机器可读报告 |

主要新增不是改一层LLM包装：真实数据、测量可靠性、独立轻量优化与公平实验、可追踪闭环和工程交付均由本项目实现。GP/cEI/Function Calling是已有技术，独立实现和实证价值不等于原创理论。

## 4. 数据如何产生

基于上游SKY130模型和测试台，先官方60→30µA真实仿真，确认网表/指标响应后采样。128独立点与64加密重验之后，当前64点54ok/10ambiguous，按设计35/8/11避免PVT泄漏。后来cold/warm优化、新校准64、新风险80等分别记录来源与预算；失败不删除。上游22/180nm历史没有配对本电路SKY130输入，未作监督标签或重新分发。PDK源Git版本未提供，字节与归一化哈希标识，不冒称foundry signoff版本。

## 5. 为什么默认GP，为什么不换模型

GP适合少量五维样本并给出不确定性，原五初始化GP/XGB/MLP用验证选型，独立11点评价。后续趋势GP只改善4.72%，未达事前5%准入；历史增强PM严重退化，所以保留默认，不能为升级改门槛。联合校准28ok数据使新23ok测试五指标联合12/23→23/23，但宽3.95倍、区间评分变差、可确定接受候选减少。它不修正点预测，也不能识别所有失败，未推广为默认或宣称优化加速。

## 6. 如何识别失败与歧义

先做确定性事后检查：B是性能不达标，C是测量不可靠，D是执行失败，E是检测到异常工作状态。工作点供电/输出/电流、日志TEMP、AC频率/交越/展开相位、功耗单位和测量交叉核验，输出原因与原始证据。607条历史侧审计A281/B138/C188；D通过真实故障注入验证，E是单元验证而非已观测频率。

再研究事前风险：仅五维参数训练LR/RF及规则/GP不确定性基线。新验证40点仅2无效，不足冻结最低5例，部署NO-GO；测试40点4无效仍保留全部诊断，不事后挑LR。风险未知时不误称零风险，最终真实验证永远必需。

## 7. 如何优化，个人算法的价值与限制

标准BO用GP估计低功耗改善和数值约束满足概率。个人局部状态记忆另用全部真实有效/拒绝记录，对邻近已知无效区降低选点分数，平滑先验保留远处探索；h=0.3、指数2事前固定。cold五方法各五种子同24+1调用，状态法平均0.130775mW、BO0.338964mW，三胜两负；warm共享同64先验，16+1调用四胜一负。主张限定为本任务固定预算下的经验结果，没有普遍或同目标调用次数下降证明。完整数学、消融与失败边界见algorithm_design.md。

新学习风险cEI具独立代码与探索保底，门控不通过后risk0与标准BO等价，取消无差别下游实验，不宣称新分类器改善优化。默认bo、bo_status显式选择。历史数据可热启动，但不能将历史采集成本抹去。

## 8. LLM实际承担什么工作

本地开源Qwen2.5-7B NF4使用原权重，没有微调、再训练或付费API。模型负责需求理解和工具调度，数值由GP/优化器/SPICE生成。11种Pydantic工具校验参数，报告只能引用本次verify_design真实句柄；模型自己写的性能、伪造ID和预测不能发布为真实可行。

RAG采用BM25、稀疏TF-IDF向量和RRF（没有冒称深度语义embedding），引用文件/行号与语料哈希；历史按电路/PDK/协议/PVT匹配，包含成功、性能失败和测量失败。官方资料使用链接及原创说明，不复制受限全文。80真实任务RAG未稳定提升，知识引用质量低，默认确定性流程。工具正确约束与知识回答正确性是两件独立指标。

## 9. 系统架构

```mermaid
flowchart TD
  U[自然语言或YAML] --> I[冻结DesignIntent和总预算]
  I --> D[确定性工作流或可选本地7B]
  D --> T[11个Pydantic工具]
  T --> K[BM25/TF-IDF/RRF与版本匹配历史]
  T --> P[固定GP和可选联合区间]
  T --> O[约束BO/状态记忆]
  O --> S[隔离ngspice和原子预算]
  S --> C[OP/AC/日志确定性可靠性检查]
  C --> O
  T --> V[全部预声明PVT新鲜验证]
  V --> R[真实句柄约束报告与状态]
  R --> UI[六页面界面/CLI/JSON/Markdown]
```

## 10. 算法与发布流程

```mermaid
flowchart TD
  A[校验规格/锁定总预算] --> B{有匹配历史?}
  B -->|有| H[选取真实历史候选]
  B -->|无| C[共同初始采样]
  C --> D[GP数值约束与EI]
  D --> E[可选状态记忆/通过门控的风险项]
  E --> F[实际SPICE并保存有效与失败]
  F --> G{搜索剩余预算?}
  G -->|有| D
  G -->|无| H
  H --> J{找到真实可行候选?}
  J -->|无| X[BUDGET_EXHAUSTED]
  J -->|有| V[无缓存验证所有预声明角]
  V --> Q{每角测量有效且全部达标?}
  Q -->|是| R[VERIFIED_FEASIBLE及证据报告]
  Q -->|否| Y[不达标/歧义/执行失败明确分开]
```

## 11. 真实成果与成本

完整表格、真实曲线与场景见final_experiment_report.md。名义历史最优0.125728255mW，800ppd复验一致，只有3/6代表角通过；手工参考6/6并非自动鲁棒最优。六页面真实新优化18次最终0.129446mW；困难/非法/预算不足/超时/缺模型/歧义/预测回退/重试/恢复全部有记录。87项本地测试含真实SPICE通过，全新独立Python环境安装wheel、真实CLI和HTTP启动通过。最终精确预算、源哈希、运行路径和验收以机器审计为准。

## 12. 如何演示与复现

user_guide.md给出一个中文需求→预测→16点优化→真实验证→两种导出的完整步骤；reproduction_guide.md说明依赖、上游、ngspice、独立环境、测试与兼容迁移。模型权重/工具置独立目录，原环境只读。核心wheel需要仓库资产，不冒称单wheel含PDK。原始日志大目录保留本地，代表证据哈希随Git交付。所有Git提交仅本地，不自动发布。

## 13. 尚未达到的目标

未证明跨电路/高维/更多数据划分的普适收益；未证明同目标真实调用或端到端加速；风险分类器未部署，校准未替代默认；没有全环路稳定性/瞬态签核、统计良率、全角主动优化、LDO扩展或GRPO公平排名。RAG事实可靠性与完成率仍不足，7B量化是推理部署不是训练。Docker daemon不可用、远程CI未执行；已提供并实际验证Windows独立部署替代。原始论文全文与PDK源提交未知如实保留。上述研究边界不通过伪造实验消除。
''')
    write('docs/resume_project.md','''
# 四类岗位简历项目经历

统一项目：AnalogPilot，基于AnalogGym-Opt二次开发的真实SPICE模拟电路优化平台。原始算法/电路/许可证明确归属，不写原创GRPO、PVT、MCP或LLM训练。全部数字来自final_experiment_report及其原始记录。

## 半导体AI工程师

- 复现固定SKY130/ngspice放大器，构建128个真实设计与64次加密重验，识别并撤回粗网格多交越伪最优，建立54条可接受标签与35/8/11分组评价。
- 实现OP/AC/日志交叉核验、A/B/C/D/E测量状态、有限PVT与真实验证句柄，保留失败与版本；六页面工具可运行真实搜索和导出证据报告。
- 历史最佳名义0.1257mW经400→800ppd检查，仅3/6代表角通过，明确区分名义最优与鲁棒性。

## AI EDA算法工程师

- 独立实现基于有效/拒绝经验的局部状态记忆约束BO，冻结h与惩罚后完成5方法×5种子、625次公平真实调用比较；平均最优0.131mW对标准BO0.339mW，成对三胜两负，限定本任务经验结论。
- 同64条历史先验完成两方法五种子warm消融、170次新调用，四胜一负；显式核算先验、失败、选点与最终复验成本，没有宣称同目标调用数降低。
- 研究参数驱动LR/RF风险排序，新40验证/40测试失败样本不足准入，保留负结果并阻止未经证明模型进入优化发布。

## 机器学习算法工程师

- 比较GP/XGBoost/PyTorch MLP各五初始化，基于验证选型；GP测试11点增益MAE1.12dB、带宽60.1kHz、功耗0.00486mW。
- 后续15次候选拟合保留冻结5%升级门槛，趋势GP4.72%未升级；独立64次SPICE校准/盲评，23有效测试五指标联合覆盖12/23→23/23，区间约3.95倍，公开保守性代价与全体失败样本错放。
- 建立数据/模型哈希、范围与分布距离提示、预测回退、分类器独立验证及误拒/放行分析，预测从不替代真实可行性。

## 大模型应用算法工程师

- 部署固定开源7B NF4本地推理，无微调与付费API；构建11种Pydantic工具、意图冻结、预算、执行状态及服务端验证句柄，实现语言到数值优化和真实验证闭环。
- 实现BM25/稀疏TF-IDF/RRF与来源引用、同工艺协议历史复用，语料与模型版本可追踪。
- 完成80真实任务四路径对照、389次SPICE与61份新鲜验证报告；确定性20/20、plain17/20、RAG11/20、RAG+历史13/20，保留RAG负结果与引用质量局限。

工程补充：六页面Streamlit、API/CLI/YAML、并行/缓存/超时/重试/检查点、87项含真实集成测试、新独立环境wheel安装和HTTP启动；Docker/远程CI仅配置未实际运行。不能将本地测试描述为线上生产部署。
''')
    # Keep one canonical question bank, add current reliability/negative results.
    qa=ROOT/'docs/interview_qa.md'
    content=qa.read_text(encoding='utf-8')
    if '## 本轮成品可靠性补充' not in content:
        content+='''\n## 本轮成品可靠性补充\n\n41. 为什么B不能作为仿真失败标签？答：B的测量有效，仅目标规格不满足；混入失败会让分类器学习规格而非测量风险。\n\n42. 为什么新风险分类器不部署？答：预冻结验证最低5个无效样本，实际只有2个；不能看到测试LR更好后改选。\n\n43. 风险分数0为何不是0%失败？答：当前退回legal-only不惩罚策略，risk_known=false；没有校准概率证据。\n\n44. 多交越是否证明不稳定？答：只说明本测试台的单交越测量策略不适用，完整稳定性需额外环路/瞬态分析。\n\n45. 如何避免PVT报告全绿却实际不完整？答：先冻结工况、每角新鲜句柄、相同参数、全部条件齐全后汇总；任角歧义则UNVERIFIABLE。\n\n46. 如何处理超时和恢复成本？答：启动前原子预扣，超时/失败/重试均占预算；检查点保留已完成ID并拒绝版本或配置变化。\n\n47. 为什么不重复跑risk=0的BO比较？答：采集分数数学等价且单元验证，重复真实仿真不能提供新假设证据；如实说明未证明风险优化收益。\n\n48. 怎样验证安装不偷用开发依赖？答：空site-packages独立解释器、安装wheel、检查sys.path及八个模块字节哈希，实际CLI和HTTP启动。\n\n49. 开源LLM是否重新训练？答：没有。固定原7B权重NF4部署推理，训练的是小样本代理/分类器；原模型预训练不算个人贡献。\n\n50. 为什么需要原始字节和归一化哈希？答：原始哈希追踪实验内容，CRLF→LF专门归一化解决跨OS换行差异，同时拒绝其他参数/模型变化。\n'''
        qa.write_text(content,encoding='utf-8')
    write('docs/interview_questions.md','''
# 项目技术面试题与答案

唯一维护的完整题库见 [interview_qa.md](interview_qa.md)，包含至少40道原问题及本轮41—50可靠性问题，每题有答案。最新成果与边界以final_technical_report.md为准；旧章节的9工具/34测试是历史时点，当前11工具/87测试，未变更原实验记录。
''')
    for legacy,current in [('docs/technical_report.md','final_technical_report.md'),('docs/resume_projects.md','resume_project.md')]:
        p=ROOT/legacy; text=p.read_text(encoding='utf-8')
        marker='> 历史交付快照'
        if not text.startswith(marker): p.write_text(f'{marker}：当前0.2.0成品内容请读 [{current}]({current})。下文保留原时间点，不用旧工具数/测试数代表当前。\n\n'+text,encoding='utf-8')
    write('knowledge/simulation_reliability.md','''
# ngspice 仿真可靠性：项目可核查案例

来源：https://ngspice.sourceforge.io/docs.html 与 https://nmg.gitlab.io/ngspice-manual/analysesandoutputcontrol_batchmode/analyses/ac_small-signalacanalysis.html 。本文件是项目原创摘要，不是官方全文或工艺签核规范。

AC分析围绕直流工作点线性化，因此需要先确认OP有效。项目实际读取原始OP及AC，核对供电、温度、增益与交越；ngspice返回0不等于全部测量可靠。上游SMC注入测试的phase_margin_deg沿用其相位约定，不能据单个相位值保证全部反馈环路稳定性。

真实失败经验：evidence/failed_no_unity_crossing中扫描范围没有0dB交越，属于C测量不可判断；多次交越也属于C。性能达不到gain或UGBW但测量唯一可信是B。final_product_v1/system_validation中人为缺include和极短timeout实际启动了ngspice，属于D，明确标记故障注入。E表示检查到输出超轨等异常，当前没有实测自然E样本，不报告其识别准确率。

没有完整验证句柄或预声明PVT缺角，不能生成VERIFIED_FEASIBLE报告。风险分类器目前准入失败，risk_known=false；GP预测区间不负责失败分类。遇歧义不要改输出数值，应保留波形、检查测量约定并新建有界实验。
''')
    features=[
      ('原始接口/许可证','已完成并通过真实验证','官方两偏置/CFCC、固定SHA与第三方声明；论文全文/PDK源提交未知'),
      ('数据生成/管理','已完成并通过真实验证','128独立/64重验、35/8/11、失败保留、版本哈希'),
      ('GP/MLP/XGB','已完成并通过真实验证','各五初始化；后续15fits未越5%门槛，默认不变'),
      ('不确定性','已完成有限验证','联合区间opt-in，覆盖/宽度/错放完整报告；无普遍或优化收益证明'),
      ('标准约束BO','已完成并通过真实验证','cold/warm五种子；总预算/检查点/进度新增'),
      ('改进优化算法','已完成有限评价','状态记忆独立代码+五种子消融；risk新方法NO-GO，无收益宣称'),
      ('仿真失败识别','已完成并通过真实验证','A/B/C/D/E确定性检查；LR/RF独立新数据研究未部署，E单元验证'),
      ('指标解析/异常','已完成并通过真实验证','OP/AC/日志交叉核验；607历史侧审计及实际C/D，非全稳定签核'),
      ('PVT真实性','已完成有限验证','全部预声明角强制核对；负例6角非可行，人工参考6/6，不是良率'),
      ('Agent/工具','已完成并通过真实验证','11typed工具，真实7B兼容smoke及历史80任务，报告真实句柄'),
      ('RAG/经验','已完成有限验证','BM25/TFIDF/RRF、语料哈希、结构化成功/失败历史；事实可靠性不足'),
      ('API/CLI/YAML','已完成并通过真实验证','结构化功耗/目标/总预算/PVT、旧API兼容、安装后CLI'),
      ('交互界面','已完成并通过真实验证','六页面、预测、进度、OP/AC、助手、历史、18次新优化与下载'),
      ('对照/消融','已完成并通过真实验证','五种子cold/warm、80LLM、80新风险、11错误与正常系统场景'),
      ('测试/安装/部署','已完成本地验证','87含真实测试；独立安装/HTTP/LF资产；Docker/远程CI尚未执行'),
      ('文档/求职','已完成待最终机器审计','13问题技术报告、用户/复现指南、四岗位与50题；最终审计另列')]
    write('docs/final_product_gap_analysis.md','''
# 最终产品差距审计（从69c0c4c到0.2.0）

按完整goal-objective.md十六项评估。旧MVP/模型研究验收不是本轮产品验收。本轮先修复真实性与预算，再做风险独立研究，随后闭环/PVT/工具/界面/独立安装；默认GP/5%门槛及旧blind保护不变。判定依据为实际行为和证据，不是文件存在。

| 功能 | 当前判定 | 真实证据及剩余边界 |
|---|---|---|
'''+ '\n'.join('| '+' | '.join(row)+' |' for row in features)+'''

最终十类强制验收由scripts/audit_final_product.py输出，不以本表自动推断通过。风险研究统计不足、RAG负收益、有限PVT、远程部署未运行均保留；完整芯片签核、LDO、复杂网络、模型微调当前不需要实现。
''')
    print('Updated current product guides; no simulations or model fitting')


if __name__=='__main__': main()
