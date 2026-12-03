"""Read saved evidence, export byte-identical UI raw files and write bounded delivery notes.

Never invokes a simulator, trains a model, rewrites frozen protocols or regenerates v1 docs.
"""
from collections import Counter
from datetime import datetime,timezone
import hashlib,json,statistics,subprocess
from pathlib import Path
import shutil
import xml.etree.ElementTree as ET

ROOT=Path(__file__).resolve().parents[1]
def read(p):return json.loads((ROOT/p).read_text(encoding='utf-8-sig'))
def put(p,v):
    path=ROOT/p;path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(v,ensure_ascii=False,indent=2) if not isinstance(v,str) else v,encoding='utf-8')
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def prepend(p,section):
    path=ROOT/p;text=path.read_text(encoding='utf-8');marker='<!-- workbench-delivery-current -->'
    if text.startswith(marker):text=text.split('<!-- workbench-delivery-end -->\n',1)[1]
    path.write_text(marker+'\n'+section+'\n<!-- workbench-delivery-end -->\n'+text,encoding='utf-8')

def main():
    ui=Path('experiments/ui_redesign');model=Path('experiments/model_search_v2');dom=Path('experiments/domestic_eda')
    task=read(ui/'real_task_result.json');eval_=read(model/'test_evaluation.json');op=read(model/'optimization/results.json');dev=read(model/'development.json')
    mb=read(model/'budget_report.json');db=read(dom/'budget_report.json')
    assert mb['used']==118 and db['used']==13 and mb['unfinished']==db['unfinished']==0
    assert 1869+mb['used']+db['used']==2000
    assert task['real_calls']==11 and task['result']['result_state']=='VERIFIED_FEASIBLE'
    # Export all new real raw records. Original run directories remain intact.
    manifests=[]
    for campaign in [model,dom]:
        for attempt in read(campaign/'budget_report.json')['attempts']:
            source=Path(attempt['run_dir']);dest=ROOT/campaign/'raw_evidence'/attempt['run_id']
            for name in ['result.json','testbench.cir','design.spice','ngspice.log','ac_curve.dat','metrics_dc.dat','operating_point.raw','stdout.txt','stderr.txt']:
                src=source/name
                if src.is_file():
                    target=dest/name;target.parent.mkdir(parents=True,exist_ok=True)
                    if not target.exists():shutil.copyfile(src,target)
                    assert sha(src)==sha(target)
                    manifests.append({'campaign':str(campaign),'run_id':attempt['run_id'],'source':str(src),'export':str(target.relative_to(ROOT)),'sha256':sha(src),'bytes':src.stat().st_size})
    # Preserve UI session snapshots and all actual error/cancelled/local-model records without caches.
    store=ROOT/ui/'workbench_data';export=ROOT/ui/'session_evidence'
    for src in store.rglob('*'):
        if not src.is_file():continue
        rel=src.relative_to(store)
        if any(x in rel.parts for x in ['runs','cache']):continue
        if src.suffix not in ('.json','.jsonl','.md','.yaml','.txt','.log'):continue
        target=export/rel;target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(src,target)
    put(ui/'raw_export_manifest.json',{'entries':manifests,'copied_only':True,'all_hashes_match':True})
    grouped={}
    for name in ['bo_matern','de_matern','de_selected']:
        rows=[r for r in op['results'] if r['method']==name]
        grouped[name]={'seeds':[r['seed'] for r in rows],'successes':sum(r['verified_feasible'] for r in rows),'n':len(rows),
          'mean_power_mw':statistics.mean(r['best_power_mw'] for r in rows),'median_power_mw':statistics.median(r['best_power_mw'] for r in rows),
          'best_power_mw':min(r['best_power_mw'] for r in rows),'mean_wall_s':statistics.mean(r['wall_s'] for r in rows),
          'wall_sum_s':sum(r['wall_s'] for r in rows),'model_fit_and_selection_sum_s':sum(r['model_and_selection_s'] for r in rows),
          'failed_or_ambiguous':sum(r['failed_or_ambiguous'] for r in rows),'real_calls':sum(r['real_calls'] for r in rows),
          'model_bank_fits':sum(sum(f['member_fits'] for f in r['fits']) for r in rows),
          'quality_target_hits':sum(r['best_power_mw']<=.14 for r in rows)}
    bo={r['seed']:r for r in op['results'] if r['method']=='bo_matern'}
    wins={name:sum(r['best_power_mw']<bo[r['seed']]['best_power_mw']-1e-12 for r in op['results'] if r['method']==name) for name in ['de_matern','de_selected']}
    put(model/'summary.json',{'methods':grouped,'paired_power_wins_vs_bo':wins,'promotion_gate_wins':4,'optimization_promotion':False,'no_reselection_or_new_labels':True})
    bank_fits=6*5+sum(v['model_bank_fits'] for v in grouped.values())
    llm_jobs=[]
    for p in (store/'jobs').glob('*/job.json'):
        j=json.loads(p.read_text(encoding='utf-8'))
        if j['kind']=='parse':llm_jobs.append({'job':j['id'],'state':j['state'],'elapsed_s':j['elapsed_s'],'real_calls':j['real_calls'],'error':j['error']})
    ledger={'updated_utc':datetime.now(timezone.utc).isoformat(),'v1_attempts':1869,'model_v2_attempts':118,'backend_regression_attempts':2,'new_ui_attempts':11,
      'combined_attempts':2000,'authorized_limit':2000,'remaining':0,'total_known_historical_processes':4486,'unfinished':0,
      'model_v2_new_multitarget_bank_fits':bank_fits,'bank_fit_definition':'30 candidate/CV groups +60 optimizer update groups; each GP group has5 regressors. Hybrid composition itself reused fitted banks.',
      'candidate_final_fit_s':sum(r['fit_s'] for r in dev['results']),'candidate_cv_fit_s':sum(sum(f['fit_s'] for f in r['folds']) for r in dev['results']),
      'optimization_wall_s':sum(v['wall_sum_s'] for v in grouped.values()),'model_v2_spice_elapsed_sum_s':mb['simulation_elapsed_sum_s'],'reservation_ui_spice_elapsed_sum_s':db['simulation_elapsed_sum_s'],
      'ui_actual_local_llm_jobs':llm_jobs,'llm_training':False,'paid_calls':0,'scope':'No inference latency is represented as end-to-end optimization speedup; failed attempts and cancelled model tasks retained.'}
    put(ui/'cost_ledger.json',ledger)
    # Original simulation kernel, default model manifest and legacy UI remain byte-identical.
    preserved={}
    for name in ['src/analogpilot/simulator/ngspice.py','configs/model_manifest_v1.json','dashboard/app.py']:
        old=subprocess.check_output(['git','-c',f'safe.directory={ROOT.as_posix()}','show','776bcff:'+name],cwd=ROOT)
        current=(ROOT/name).read_bytes()
        preserved[name]={'sha256':sha(ROOT/name),'byte_identical_to_v1_git':old==current,
          'unchanged_content_from_v1':old.replace(b'\r\n',b'\n')==current.replace(b'\r\n',b'\n'),
          'line_ending_only_if_not_exact':old!=current}
        assert preserved[name]['unchanged_content_from_v1']
    put(ui/'preservation_audit.json',preserved)
    metrics=task['result']['metrics'];tests=ET.parse(ROOT/ui/'final_regression.xml').getroot().find('testsuite')
    passed=int(tests.attrib['tests'])-int(tests.attrib['failures'])-int(tests.attrib['errors'])-int(tests.attrib['skipped'])
    assert passed>=119
    put('docs/workbench_redesign.md',f'''# AnalogPilot 黑白灰工作台交付

本轮在本地工程内实现独立三栏工作台，未发布到公网。参考用户提供的布局图，现有Streamlit单页无法原生提供可拖动侧栏、固定聊天输入、任务后台执行和持久化会话；因此增加原生HTML/CSS/JS和Python标准库HTTP薄层，未引入React构建链，也未重写数值后端。旧网页仍为dashboard/app.py。

## 启动与演示

在项目根目录运行：
```powershell
..\\tools\\python312\\python.exe -m analogpilot.workbench --port 8765
```
打开 http://127.0.0.1:8765 。PowerShell快捷入口为 .\\launch_workbench.ps1。必须使用当前源码环境；旧product_clean_py312安装的v1.0 wheel尚不包含这个新增模块。使用已有验证会话可指定 --data-dir experiments/ui_redesign/workbench_data；默认新会话保存在experiments/workbench。

输入：“寻找增益至少80 dB、带宽至少1 MHz、相位裕度至少60度且功耗尽可能低的SMC放大器”。右栏可修改约束、搜索预算、随机种子和历史复用；应用配置后，聊天卡片同步版本，确认运行后生成不可变快照。默认历史复用可能只进行少量真实复验；希望展示新搜索时关闭历史复用。搜索预算不等于总调用上限，还包括优化器与发布复验。

“优化结果”对照五项目标、预测区间和真实测量；绿色仅指本次声明工况下的真实通过。“仿真证据”提供实际AC增益/注入相位、原始日志、网表、模型哈希和报告下载。数值预测不能确认多交越测量有效性；低功耗也不代表全局最优或全部PVT通过。

预测模式可选GP35、GP256和按指标组合GP；自动设计保留版本化原默认GP/BO。专业问答默认返回带出处的检索摘录，明确不冒称LLM综合推理。系统设置可启用已有本地Qwen7B；无需重新训练。模型所加的未声明规格会被守卫拒绝。

## 实际验证结果

- 冻结源码7fa50e9后，只执行一个新真实优化任务：9次搜索＋优化器复验1次＋报告最终复验1次，共11次ngspice47；TT/1.8V/27°C，400ppd，耗时{task['elapsed_s']:.2f}s。
- 最终 gain={metrics['gain_db']:.6g}dB、UGBW={metrics['ugbw_hz']/1e6:.6g}MHz、PM={metrics['phase_margin_deg']:.6g}°、power={metrics['power_mw']:.12g}mW、offset={metrics['offset_v']*1000:.6g}mV，VERIFIED_FEASIBLE。第9点出现测量歧义，保留并计入预算。收敛曲线为平线是实际结果，没有绘制虚构收益。
- 五类真实文件导出成功，另实际点击浏览器下载Markdown报告；历史恢复后仍指向同一个verification_id。将草稿增益改为90dB后，旧结果继续用80dB快照解释，原文件哈希不变。
- {passed}项单元/回归通过；3项集成测试本轮未重复执行（其中ALPS条件测试不可用）。原v1的98项含真实集成记录保持原样。新ngspice适配器另有2次真实回归。
- 实际Chrome158 / Playwright-core1.65.2，1920×1080、1440×900、1280×800无文档横向溢出；1024宽为抽屉。测试真实后台优化进度、知识/公式/引用、多轮长文、参数导入与错误、面板键盘/鼠标调整、预算拒绝、模型工况拒绝、停止、历史检索和恢复。浏览器无未捕获JS错误。
- Qwen本轮实际解析/取消及失败均保存。无功耗上限的请求曾被模型补入power_mw_max，正确拒绝；明确声明≤0.3mW的请求实际解析成功。它是功能smoke test，不是新增准确率研究。未修改冻结提示词或降低语义守卫。

## 两轮视觉审查

1. round1_home/spec截图：输入框偏高、历史标题过长、报告弹窗跳转未关闭；修为单行自动增高、简短任务标题、关闭弹窗后切换证据，并修正草稿卡片更新签名。
2. round2_result/evidence截图：400px面板的表格/坐标字号偏小、频率轴最右标签裁切；提高表格字号、缩短刻度为k/M、端点向内对齐、调整SVG比例，补齐TeX反斜杠保留。final_*为实际修订后截图。

同步保存的竞争问题由快速连续浏览器操作发现：发送按钮在首个异步请求前立即锁定，配置写入串行合并，并保留保存途中继续输入的修改。早期失败日志没有删除。

## 证据与文件

前后截图：experiments/ui_redesign/before_1440x900.png、round1_*、round2_*、final_*。真实任务real_task_result.json、real_evidence_summary.json、raw_export_manifest.json、session_evidence/；浏览器round2_browser.json、interaction_browser.json和state_browser.json；最终测试final_regression.xml；成本cost_ledger.json。

主要修改：dashboard/workbench/、src/analogpilot/workbench/、agent/tools.py与workflow.py的可选事件/取消回调、launch_workbench.ps1、tests/test_workbench.py、scripts/test_workbench*.cjs。仿真核心与旧Streamlit源码和v1 Git逐字节一致；模型清单仅有已存在的CRLF/LF差别，内容/模型哈希相同，见preservation_audit.json。

## 当前边界

本地可信个人使用，单工作进程串行执行数值任务；无多租户认证、云部署或后台任务跨服务重启续跑。重启将进行中任务标为INTERRUPTED，保留证据。停止为协作式，当前工具完成后停止后续调用。自动识别是确定性规则；启用本地Qwen仅解析设计需求。问答是可追溯检索摘录，历史负面RAG证据不变。

单SMC、五变量；名义代理不外推PVT，PVT沿用已有真实工具但本轮未新增角仿真。ALPS和双后端禁用，商业执行0次。未增加深色主题。本轮真实演示只有一个规格/种子，不能用作优化算法优越性证据。800ppd检查来自此前研究候选，本轮界面演示未另加密。

原2000次研究预算已全部用完；验证服务器保留预算限制，并在验收后关闭。不能继续由代理自动仿真。后续用户手动演示按正常入口启动，由每个任务的预算控制并单独记录成本，不回写已冻结研究账本。
''')
    put('docs/domestic_eda_integration.md','''# 国产EDA接口预留（Level 1）

用户已确认未安装国产软件，并将目标缩小为“预留接口”。本轮完成统一契约和ngspice复用适配，不安装商业软件，不声称完成ALPS调用。

## 官方资料核查

资料检索日期2026-12-02，产品宣传能力与本机已验证能力严格分开。

| 产品 | 公开资料确认的定位 | 本项目状态 |
|---|---|---|
| ALPS | 晶体管级电路仿真；公开旧版资料列命令行、DC/AC/Transient与Corner分析 | 无可执行程序/许可/版本手册；命令及输出解析均未实现 |
| Aether SE | 原理图设计入口 | 未安装 |
| Aether MDE | 仿真环境设置、分析与多角验证 | 未安装 |
| pyAether | Aether内Python脚本与扩展能力 | 无合法运行环境或API手册 |
| AetherWings | PyAether配套定制化工具包，官方提到部分源码与Demo | 未下载或再分发；不等于整个商业平台开源 |

[Aether官方2024资料](https://www.empyrean-tech.com/f/image/20240623/1719100802643368.pdf)列x86-64 RHEL6/7、CentOS6/7，Python/TCL定制和MDE功能。这是有日期的产品资料，不是2026支持矩阵；未找到本机版本的Windows/WSL适用保证。[ALPS产品页](https://www.empyrean.com.cn/solutions/index-32.html)、[2019历史datasheet](https://www.empyrean.com.cn/f/image/20190702/1562043761631405.pdf)及[2020历史datasheet](https://www.empyrean.com.cn/f/image/20200313/1584096340807957.pdf)提供产品级描述，不能据此编造当前版本参数。部分链接本次重开返回工具Internal Error；不把访问失败当成下载成功。

[PyAether官方介绍](https://www.empyrean.com.cn/solutions/index-128.html)说明Python生态、API和AetherWings；未获得可在本机合法执行的接口定义。不安装名称相近的非华大九天Python包。

## 尚未证实的事项

ALPS确切命令行、批处理参数、版本查询、许可诊断、输出文件扩展名/二进制格式、Python包名和API、PVT语法、当前OS支持、SKY130兼容性均未知。公开的SPICE/器件模型支持描述不保证ngspice控制块、向量表达式、测量和PDK展开规则逐项兼容。SMC同工艺交叉验证尚不成立，不能换模型后称等价。

合法获取应通过[官方联系入口](https://www.empyrean-tech.com/solutions/index-16.html)或学校已有授权管理员确认具体授权范围。未发现可依赖的通用免费高校许可承诺；没有EULA就不推断可再分发软件、手册、PDK或高校许可。项目不收集或保存许可证密钥、密码。

## 实际环境

Windows的PATH、软件登记与有限目录只读检查未发现ALPS/Aether；环境变量仅检查名称，无密钥读取。用户确认未安装。WSL登记有docker-desktop及Ubuntu-24.04，均停止；Ubuntu只读探测失败ERROR_PATH_NOT_FOUND，磁盘G:/WSL/Ubuntu-24.04/ext4.vhdx不存在。未修改WSL或系统设置。无用户提供的远程授权环境，未联系任何许可服务器。证据experiments/domestic_eda/environment_inventory.json、wsl_probe.json。不能把有限搜索宣称为扫描了所有磁盘或验证了不存在的许可。

## 已实现契约

SimulatorBackend提供detect_availability/get_version/get_capabilities/validate_netlist/prepare_netlist/simulate/parse_result/validate_result/simulate_pvt。NgspiceBackend委托原真实NgspiceSimulator，原核心未修改。AlpsBackend为显式拒绝的占位适配器，不能通过配置路径变为已验证；不尝试猜测命令或解析ngspice输出。跨后端preflight只报告就绪状态，零真实调用，不输出配对指标。

统一结果包含设计、后端及版本、PDK/模型哈希、网表哈希、测试台版本、PVT、五指标、状态、耗时、日志与验证证据。单位固定gain dB/ugf Hz/phase °/power mW/output deviation V。PDK原仓库没有发布版本时保留null并使用内容哈希，不伪造版本。新缓存命名空间包含后端和版本，不允许ngspice结果标为ALPS。静态网表检查不等于商业语法签核。

## 验收

10项适配契约测试通过；2次真实ngspice偏置30→40µA，功耗0.740968→0.979794mW，重复命中缓存不增加真实调用。ALPS模拟输出0、真实ALPS调用0。GO：接口预留/原开源路径继续运行；NO-GO：Level 2/3、ALPS性能比较和跨仿真器模型。
''')
    put('docs/alps_reproduction_report.md','''# ALPS复现状态：NOT_RUN

交付等级Level 1，仅保留接口。用户确认本机无国产EDA软件，明确只要求预留。没有合法ALPS程序、许可、官方版本手册、示例输出或兼容PDK证据。

| 步骤 | 状态 | 实际证据 |
|---|---|---|
| RC真实仿真 | NOT_RUN | 无 |
| MOS模型仿真 | NOT_RUN | 无 |
| SMC移植/名义仿真 | NOT_RUN | 无 |
| 修改参数/核查五指标 | NOT_RUN | 无 |
| PVT验证 | NOT_RUN | 无 |

没有下载商业安装包、猜测命令行、Mock商业波形或静默回退。AlpsBackend.simulate/prepare_netlist/parse_result抛BackendUnavailableError；get_version为null，execution_enabled为false。tests/test_alps_real_optional.py是未来条件入口，当前不执行；显式要求真实测试而驱动未验证时应失败，不能以Mock通过。

未来获得合法环境后，需按RC→MOS→同PDK SMC→参数修改→原始OP/AC→有限PVT顺序逐项取得日志，并在独立授权预算内执行；先核对官方语法和许可条款。本轮不继续开展商业移植。
''')
    put('docs/cross_simulator_benchmark.md','''# 双仿真器对照状态：NOT_RUN

用户将当前范围缩小为接口预留。ALPS未安装/未授权验证，因此未生成30–50组正式配对设计、未运行ALPS、未计算配对MAE/RMSE/偏差/一致率或速度排名。preflight的paired_metrics=null，不能把ngspice两次回归称为双后端对照。

未来若恢复该任务，应在取得同PDK兼容性证据和独立预算后事前冻结30–50组正常/边界/困难设计、五变量、模型内容哈希、负载、PVT和五项测量定义。每个设计分别运行两个真实后端，保留单侧失败；只在合法等价定义下计算配对误差、分位数、约束一致性与全成本。不预设ALPS更快或更准确。

不能将有限角通过率当良率；不能更换晶体管模型后声称同工艺验证。ngspice代理不得直接标为ALPS代理。目前不进行差异修正或多保真建模。
''')
    put('docs/multi_backend_user_guide.md','''# 仿真接口预留使用方法

使用当前源码Python环境，商业依赖不是安装必需项。

```powershell
..\\tools\\python312\\python.exe -m analogpilot simulators --cross-preflight
..\\tools\\python312\\python.exe -m analogpilot backend-simulate --backend ngspice --output experiments/manual_backend --set I_Ib=0.00003
```

第二条会产生新的真实仿真，须单独计费和记录预算。本轮已用完原2000次研究授权，交付脚本不会自动重跑它。

```python
from analogpilot.simulator import create_backend, SimulationRequest
backend = create_backend("ngspice")
print(backend.detect_availability())
# 在新的有界任务中：result = backend.simulate(SimulationRequest(), use_cache=False)
```

配置位于configs/simulators.yaml。ALPS路径/手册为null只是待填元数据；填入路径不能启用驱动。create_backend('alps')保留契约但simulate始终拒绝，CLI返回明确阻塞及非零退出码，无ngspice回退。跨验证只做可用性preflight，不运行两个仿真器。

新增工作台在仿真器下拉中禁用ALPS/双后端，系统设置显示真实可用性。原Streamlit、Qwen、RAG及冻结实验不变。不提供虚构ALPS启动命令或PyAether导入示例。真实商业执行留给未来取得版本手册与合法环境后的独立任务。
''')
    rows=eval_['results'];sel=rows['selected'];ratio=1-sel['mean_nrmse']/rows['gp256']['mean_nrmse']
    table='\n'.join(f"| {k} | {v['mean_nrmse']:.8f} | {v['false_pass_valid']} | {v['false_pass_all']} |" for k,v in rows.items())
    opttable='\n'.join(f"| {k} | {v['successes']}/5 | {v['mean_power_mw']:.9f} | {v['best_power_mw']:.9f} | {v['mean_wall_s']:.2f} | {v['quality_target_hits']}/5 |" for k,v in grouped.items())
    put('docs/model_search_v2_report.md',f'''# 第二轮模型与非BO搜索研究

## 冻结与数据隔离

原v1.0与默认GP35保持不变。新模型基于原256有效训练设计，相同4折与原32开发验证；新56独立设计(42 IID+14基线预测边界)在选择/校准冻结18c2668后才取真实标签，得到50有效/6歧义。旧测试没有用于本轮模型选型，新测试现在已解封，不可再调参重用为盲测。

六个低复杂度候选Matérn、RBF、log-RBF、二次趋势残差RBF、ExtraTrees、SVR。第一轮全指标统一模型均未通过原5%/单约束不退化门槛，保留负结果。第二轮在新标签取得前冻结按指标组合假设：增益/偏差用Matérn，带宽/相位/功耗用二次Ridge趋势＋残差RBF GP；仅用开发数据选型。没有接入大模型训练或神经网络微调。

实际artifact含两个多输出模型组，每组5个回归器，共10个GP回归器存储/计算；最终5列按冻结规则选择，不能声称物理上只有5个模型或自动融合所有候选。组合本身复用已拟合组，没有额外训练。

## 新测试结果（50个可测设计）

| 模型 | 平均NRMSE | 有效子群数值错放 | 全56个数值错放（含歧义） |
|---|---:|---:|---:|
{table}

新组合相对GP256平均NRMSE降低{ratio*100:.2f}%，通过冻结预测门槛，已增加可显式选择的targetwise_v2 API/CLI及新版网页预测选项。原默认自动优化GP35与标准BO不变，避免改变旧实验解释。

新组合五指标RMSE依次为{sel['targets']['gain_db']['rmse']:.6g}dB、{sel['targets']['ugbw_hz']['rmse']:.6g}Hz、{sel['targets']['phase_margin_deg']['rmse']:.6g}°、{sel['targets']['power_mw']['rmse']:.6g}mW、{sel['targets']['offset_v']['rmse']:.6g}V。完整MAE/RMSE/R²、分层与逐设计预测见test_evaluation.json。

固定32校准行形成按量纲缩放的联合残差区间，50/50有效新设计落在区间内，但区间较宽、混合采样、校准集已公开复用；不宣称普适100%覆盖或区间更高效。6个歧义设计仍全部数值放行，说明它不是测量有效性分类器，必须真实SPICE判断。零有效错放只有50例，不能当作零风险保证。

## 非BO算法对照与消融

同规格80dB/1MHz/60°/偏差10mV，同295历史记录(256可测+39歧义)、同五种子200–204，每组3新搜索＋1新复验。历史数据成本不是免费。比较标准约束EI/Matérn、差分进化DE/Matérn、DE/新组合。DE最小化预测log功耗＋100倍平方标准化约束违反，不使用EI/UCB，确实为独立搜索路径。

| 方法 | 最终真实通过 | 平均功耗mW | 最低功耗mW | 平均总耗时s | 达0.14mW目标 |
|---|---:|---:|---:|---:|---:|
{opttable}

DE/Matérn仅seed204比同种子BO改进，1/5胜；新组合DE为0/5胜。原门槛4/5未达到，**优化器升级NO-GO**。新组合预测误差更低没有带来这次优化收益，模型更新开销反而更大。失败/歧义全部保留；极小3步暖启动限制明显，没有追加预算试到有利。

预先选出的代表性两组唯一最终参数另经800ppd真实复验均A：共享历史解0.157682124mW；DE/Matérn一次新解0.113806877631mW、128.439dB、1.01176MHz、87.8879°。后者有真实证据，但只出现1/5且本轮未做PVT，不能宣称稳定优于BO或鲁棒最优。15次400ppd最终复验都真实可行。

## 成本与启动

本研究新SPICE118=56测试+60对照+2加密；累计仿真耗时{mb['simulation_elapsed_sum_s']:.3f}s，15组优化外层总耗时{ledger['optimization_wall_s']:.3f}s。新增90次多输出模型组fit=30候选/CV+60优化更新；组合复用不再算fit。完整CPU模型选择、训练、失败仿真和历史获取成本分别保留，不把单次预测速度当整体优化提速。只读预测计时见prediction_timing.json：新组合热模型点预测中位0.615ms，包含加载、哈希、输入验证及区间的API约430ms；真实SPICE记录中位1.776s。二者的点调用比值不代表完整设计效率提升，新组合本身比单组GP预测慢。

```powershell
..\\tools\\python312\\python.exe -m analogpilot predict --profile targetwise_v2 --set I_Ib=0.00003
```

原研究脚本/假设已经冻结，不能在看过测试后修改。下一研究需要新假设、新独立数据和新预算；当前合并授权2000次已用完，不自动继续仿真或训练。
''')
    current=f'''# 当前增量交付：黑白灰工作台／接口预留

新版工作台已实现并通过实际Chrome与真实ngspice验证。启动：`..\\tools\\python312\\python.exe -m analogpilot.workbench --port 8765`，打开 http://127.0.0.1:8765 。旧Streamlit入口保留。详见[新版说明](docs/workbench_redesign.md)。

- 三栏聊天工作台、动态参数、版本快照、真实事件、结果/波形/日志/报告、历史、可选本地Qwen和带引用检索；{passed}项回归通过，3项集成本轮未重复。实际11次新SPICE，最终0.225971567mW/124.559dB/2.25888MHz/87.308°，仅名义工况。
- [模型新研究](docs/model_search_v2_report.md)：50有效＋6歧义新测试，组合GP相对GP256平均NRMSE低48.57%；可选预测已部署。五种子非BO/BO对照未稳定胜出，默认GP35/BO不变，不能宣称整体优化加速。
- [国产EDA](docs/domestic_eda_integration.md)：用户确认未安装，范围仅接口预留Level 1；无真实ALPS、无配对商业实验，入口禁用。2次ngspice适配回归通过。
- 成本：1869原v1＋118新模型研究＋2适配器＋11网页=2000/2000，0未完成；历史累计4486。后续自动仿真需要新的有界授权，不能重置旧账本。原始失败、负结果、旧网页/模型/仿真核心均保留。

新版截图：experiments/ui_redesign/final_home_1440x900.png、final_result_1440x900.png、final_evidence_1440x900.png。冻结数值协议未改变；源码冻结7fa50e9，最终修订与证据提交见git log。

下面为原v1交付历史，数值与范围继续有效。
'''
    for name in ['PROJECT_STATUS.md','FINAL_ACCEPTANCE.md','CONTRIBUTION_MATRIX.md','README.md']:prepend(name,current)
    if (ROOT/'README.en.md').exists():prepend('README.en.md','''# Local workbench update

New monochrome three-column workbench: `..\\tools\\python312\\python.exe -m analogpilot.workbench --port 8765` → http://127.0.0.1:8765. Legacy Streamlit and the original GP35/BO workflow remain available. See docs/workbench_redesign.md for evidence and limitations. One actual browser-driven task made11ngspice calls and passed nominal constraints;119regression tests passed,3integration tests deselected. ALPS is an unavailable reserved interface (Level1), with zero commercial runs. Targetwise GP is opt-in for prediction; improved prediction did not yield stable DE optimization gains. The combined authorized campaign reached2000/2000attempts; no further autonomous simulations.
''')
    rules='''## Current continuation after workbench delivery

Read docs/workbench_redesign.md, model_search_v2_report.md and domestic_eda_integration.md first. User explicitly reduced domestic task to interface reservation; no installed ALPS, no commercial integration or Mock performance claim. Default GP35/BO/legacyStreamlit and ngspice core preserved. Targetwise prediction passed new56point gates but6ambiguous numeric falsepasses remain; DE optimization1/5 or0/5wins fails4/5promotion. No tuning on now-open tests.

Combined budget1869+118+2+11=2000/2000,0unfinished,4486known historical calls. Do not launch ANY additional autonomousSPICE without a NEW explicit bounded authorization. Never reset ledgers or reuse v1 remaining131 after it was consumed. New regression uses `-m "not integration"`; actual new adapter2/UI11evidence separate. Workbench is local stdlibHTTP plus static JS; old installed wheel does not include it. Raw run dirs/runtime sessions stay intact; byte-identical portable exports in model_search_v2/raw_evidence,domestic_eda/raw_evidence andui_redesign/session_evidence. Historical report generators MUST NOT overwrite these new sections or frozen RAG documents.

No delegation requested. Do not treat local Qwen smoke failures as a new formal benchmark. Preserve rejected invented power-cap responses and all browser/test failure logs. Future public hosting/authentication/multiuser deployment is outside this local deliverable.
'''
    prepend('AGENTS.md',rules)
    log_path=ROOT/'EXPERIMENT_LOG.md'
    if '## Model v2 / backend reservation / workbench closure' not in log_path.read_text(encoding='utf-8'):
        with log_path.open('a',encoding='utf-8') as stream:
            stream.write(f'''\n## Model v2 / backend reservation / workbench closure — {datetime.now(timezone.utc).isoformat()}\n\nFrozen ML source and selection commits6df3153/18c2668, warm comparison5418f98, dense883aac4;118real attempts,50valid6ambiguous fresh test. Targetwise48.57%lower meanNRMSE vsGP256;6full-pop ambiguous falsepasses. BO/DE matched5seeds60calls:DEmatern1/5wins,DEselected0/5, promotionNO-GO;2denseA.90newmultitargetbankfits;allnegatives preserved.\n\nUser narrowed commercial task to reserved interfaces only;03365a0contract/adapters, Windows boundedread-onlyinventory and failedWSLprobe.2realngspicebias regressions, noALPSrun/APIguess/pairedcomparison.\n\nWorkbench source/frozenUIplan7fa50e9 before true task; originalscript test_workbench_browser.cjs --real ranONCE9search+2final=11calls22.23s,VERIFIED_FEASIBLE. Browser interaction iterations preserved failures: asynchronousformsendrace fixed; localQwen inventedunstatedpowercap correctlyrejected, explicitcap parsed. Cooperativecancel isactualLLM, noSPICE. Defaultdeterministic, same numericalbackend. Two screenshotreview/revision rounds andthree desktopwidths plusdrawer completed. Fiveactualexports includingbrowserdownload, immutableversion/history checks.\n\nCommands: python scripts/campaign_status.py --campaign experiments/model_search_v2 / domestic_eda; node scripts/test_workbench_browser.cjs --real (doNOTrepeat); node scripts/test_workbench_interactions.cjs, --resume; python -m pytest -m "not integration" -q --junitxml=experiments/ui_redesign/final_regression.xml; python scripts/finalize_workbench_delivery.py (read-onlyevidenceexport/docs). {passed}passed,3deselected; oldreal98testproofunchanged, newadapter2+UI11actualintegration. Newfiles dashboard/workbench,src/workbench, optionaltoolcallbacks, tests/browser scripts, configs/simulators, fourEDA docs, workbench/modelreports, status/acceptance/notice updates.\n\nTotal2000/2000 authorized,4486historical,0unfinished. GOlocalworkbench+prediction+interfacecontract;NO-GOcommercialLevel2/3,stableDEsuperiority/generalQA/yield/overallacceleration. Newreports cite exactevidence. Cleanup onlyownedrebuildablecache afterpathverification, rawfailedrecordsandmodelassets protected. Finalsource/evidencecommitfollows in gitlog.\n''')
    with (ROOT/'THIRD_PARTY_NOTICES.md').open('a',encoding='utf-8') as stream:
        marker='## Workbench and reserved commercial interfaces'
        # This writer is normally executed once; avoid duplicate license notices on read-only re-export.
        if marker not in (ROOT/'THIRD_PARTY_NOTICES.md').read_text(encoding='utf-8'):
            stream.write('''\n## Workbench and reserved commercial interfaces\n\n- marked18.4.0 (MIT), DOMPurify3.5.1 (dual Apache-2.0/MPL-2.0, Apache option retained), KaTeX0.19.1 (MIT incl fonts): exact local runtime assets and full licenses underdashboard/workbench/vendor; npmSHA512 acquisition records experiments/ui_redesign/vendor_assets.json. No CDN requests.\n- Playwright-core1.65.2 (Apache-2.0) is a test-only siblingtools runtime with its LICENSE/NOTICE; no downloadedbrowser distribution in projectGit. ExistingGoogleChrome was used under its own terms.\n- Empyrean/ALPS/Aether/pyAether/AetherWings names belong to their respective owners. Only public product references and an independently written refusal interface are included. No commercial executable, licensed API bindings, manuals, license files, example output or commercial PDK is redistributed; partial-demo availability does not grant a platform license.\n''')
    put(ui/'delivery_summary.json',{'tests_passed':passed,'integration_deselected':3,'real_ui_calls':11,'real_adapter_calls':2,'combined_authorized_calls':2000,'known_historical':4486,'model_bank_fits_new':bank_fits,'preserved':preserved,'docs_written':True,'raw_files_exported':len(manifests)})
    print(json.dumps(read(ui/'delivery_summary.json'),ensure_ascii=False,indent=2))

if __name__=='__main__':main()
