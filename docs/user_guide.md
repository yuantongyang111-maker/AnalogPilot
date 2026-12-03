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

实测名义增益127.776dB、UGBW1.17083MHz、PM87.8843°、功耗0.129446054mW、输出偏差-0.000310784V。最终参数、原始OP/AC、报告见experiments/v1_0/ui_validation/report.json指向的真实目录；同参数800ppd加密复验A在ui_dense_audit/report.json。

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
