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
