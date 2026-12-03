> 历史交付快照：当前0.2.0成品内容请读 [final_technical_report.md](final_technical_report.md)。下文保留原时间点，不用旧工具数/测试数代表当前。

# AnalogPilot技术报告

当前有效协议：single_condition_v3_400ppd；生成时间：2026-11-30T23:55:57.087083+08:00。旧v2结果保存在docs/archive，不作为当前成果。

项目形成真实SPICE→数据质量→监督代理→预算优化→真实复验→工具/RAG/本地演示的可运行闭环。当前主线是可信工程与有限预算实验，已完成真实本地LLM评价，未宣称全流程工业签核。

上游固定SHA10093e3496ef2c7d06494d91d131b0cc5de6c25b，源码/模型原样保留。主任务SMC、五个活动变量、54条当前可接受标签、35/8/11划分；3模型×5初始化，cold5方法×5种子625次，warm2方法×5种子170次。

| 当前最佳名义SPICE指标 | 值 |
|---|---|
| gain_db | 130.294 |
| ugbw_hz | 1036090 |
| phase_margin_deg | 88.005 |
| power_mw | 0.125728255 |
| offset_v | -0.000234460498 |

该设计经400→800点/dec再次审计，状态一致；PVT仅3/6。原40点网格的0.1218mW结果已撤回，修正过程与全部旧成本保留，这是数据质量贡献而非调参挑结果。

个人贡献三线：严格真实数据与小样本代理；利用拒绝状态的预算选点实现/公平实验；可追踪工具与混合检索/结构化历史工作流。GP、约束BO、Function Calling与上游GRPO/PVT本身均不作为原创理论。

详细依据：dataset_report、surrogate_report、optimization_report、pvt_report、agent_report；图见figures，架构与算法流程见architecture。简历与36题问答必须使用当前协议，禁止引用撤回结论。

限制：单拓扑五维、一个小测试划分、GP区间欠覆盖、有限网格与代表角、收益未在更多任务证实、真实LLM任务与事实可靠性仍有限；Docker/远程GitHub Actions仅提供配置，现有Docker daemon不可用，未宣称构建/远程CI通过。

## 已完成的真实本地模型交付

固定7B NF4模型的80任务对照：确定性20/20、plain17/20、rag11/20、rag_history13/20。389次真实SPICE，2460.35秒；61份最终报告逐一核对原始独立复验。历史先验至少877次，不能作为免费成本；RAG未显示稳定收益。规格解析26/30与确定性持平；非盲项目助手知识裁定plain7/24、RAG11/24事实要求，只有3/8引用支持主张。负结果与格式失败保留，默认界面仍使用确定性流程。详细工具/Token/失败表见agent_report。

资源/运行：主Python3.12与本地GPU推理Python3.9通过JSON行隔离，原环境只读；上游MCP stdio白名单元数据已实际复用。API、CLI、YAML、Streamlit和报告导出可运行。34项最终测试通过，界面验证结果独立保存；Docker与远程CI仅配置。当前成本总账见experiments/resource_ledger.json；完整验收见acceptance_audit。
