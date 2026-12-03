# AnalogPilot专业知识：原理与可核查边界

这是项目原创摘要，依据官方资料和本项目原始记录；不是官方全文、foundry签核保证或模型回答评价标签。

## 工作点与AC

ngspice的AC分析在直流工作点附近线性化非线性器件。仿真返回码0并不保证每个性能提取都有效。没有单位增益交越时，UGBW与该处相位无法按本测试台定义可靠提取；应记录C类歧义、保留日志和波形，不能填0后放行。多次0dB交越也按C处理，不能仅凭第一次交越宣布稳定或不稳定。完整反馈稳定性还需要适当的环路/瞬态分析。

来源：https://ngspice.sourceforge.io/docs.html 及 https://ngspice.sourceforge.io/docs/ngspice-manual.pdf 的AC分析章节；项目simulator/reliability.py与evidence/failed_no_unity_crossing。

## 指标与单位

本SMC测试台功耗按供电电流方向计算：power_mw = -VDD * i(vvdddc) * 1000。电压单位V、电流A，乘1000转换成mW。需要检查供电电流符号和OP供电，不把多个测试副本的总电流当单只放大器功耗。offset_v是输出相对VDD/4的测试台偏差，不能直接称通用输入失调电压。phase_margin_deg沿用上游注入传递相位约定，不能等同于完整稳定性签核。

来源：本项目src/analogpilot/simulator/ngspice.py、reliability.py和上游SMC测试台。公式是本测试台定义，不能不加检查地套用其他拓扑。

## GP适用范围与失败风险

当前生产GP只允许SMC五维W_M8、M_M11、M_M23、I_Ib、M_C0，其余参数固定，TT/1.8V/27°C。SS工艺角、1.62V或85°C属于该代理模型范围外，需要真实SPICE；不能将名义点预测作为其他工况的真实性能。GP标准差和预测区间用于表达模型不确定性，不能替代测量有效性分类或最终真实验证。

来源：configs/smc_mvp_space.yaml、agent/tools.py；GP方法资料：https://scikit-learn.org/1.7/modules/gaussian_process.html 。生产默认、研究候选与模型升级结果分别记录，不凭检索文本选择部署。

## PVT与统计良率

PVT分别是工艺、电压和温度。SKY130提供TT、SS、FF、SF、FS等器件模型角，实际名称及器件适用性须检查所用模型。项目允许1.62–1.95V、-40–125°C是已审计测试范围，不是完整foundry保证。有限6/6或8/8代表工况通过只能证明这些条件的检查通过，不能称100%统计良率，也不等于完整工况集合签核。

来源：https://skywater-pdk.readthedocs.io/en/main/rules/device-details.html ，项目Conditions.validate和冻结PVT配置。工艺模型源Git SHA未由上游提供，当前用固定上游SHA与内容哈希追踪。

## 真实证据与状态

A是测量可信且满足当前规格，B是测量可信但性能不满足规格，C是测量缺失/歧义，D是进程失败/不收敛/超时，E是检查到异常工作状态。B不能当作仿真失败分类标签。已有E检查不覆盖全部MOS工作区失效，不能夸大识别能力。缺include的真实故障注入属于D；无交越属于C；有唯一可信交越但增益不足属于B。

来源：docs/simulation_reliability_report.md，evidence/final_product_cases中的原始数据。风险模型只能辅助选择仿真优先级，不能替代verify_design/verify_pvt。

## 大模型与历史经验

本地Qwen2.5-7B使用固定原权重与NF4量化推理，没有微调或再训练。模型负责解析需求、检索和调度工具，数值由代理/优化器/真实SPICE产生。generate_report只接受当前任务真实验证句柄，不能接收模型自由编写的性能。原始上游GRPO、GNN、PVT、MCP和历史库不是本项目原创。

结构化历史必须匹配电路、工艺模型内容、测量协议和PVT。22/180nm历史性能不能直接当SKY130监督标签；历史可行也不等于当前新鲜验证通过，最终发布必须另跑SPICE。历史无匹配只说明没有找到记录，不证明全设计空间不可行。热启动必须核算离线历史采集和在线新调用成本。

来源：THIRD_PARTY_NOTICES.md、docs/upstream_analysis.md及agent/tools.py与rag/retrieval.py的服务端校验。
