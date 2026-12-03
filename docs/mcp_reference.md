# 复用上游 MCP 的只读参考接口

本项目使用 MCP Python SDK1.26.0，通过真正的 stdio 协议启动固定版本上游 tools/mcp_server.py，调用 list_circuits 及 describe_circuit（SMC/CFCC）。8种上游工具 schema 均被发现，SMC返回23个尺寸变量。原服务器没有修改，查询前后检查其 Git SHA 与工作树清洁。

Python API：`analogpilot.agent.upstream_mcp.query_upstream_reference(output, circuits=('amp_smc',))`。输出必须在项目内且目录不存在；辅助进程有超时，SDK依赖只加入子进程路径。主应用 Pydantic 仍为2.10.6；MCP独立target是2.14.4。SDK会产生 lifespan forward-ref 的非致命warning，原日志保留；不把warning隐瞒为零错误运行。

实际记录 experiments/upstream_mcp_reference_v1（CLI）和 upstream_mcp_api_v1（Python API），后者3次元数据调用。运行脚本 scripts/query_upstream_mcp.py，依赖 requirements/mcp-reference-py312.txt；观察到的完整版本见 mcp-reference-observed-win-py312.txt。

白名单只允许上述两个元数据工具。上游 write/evaluate/train/stop 具有共享运行目录、原测量协议和训练副作用，不直接用于当前闭环。真实仿真、代理、优化和报告使用本项目的隔离适配器与9种工具。MCP协议及服务器是上游已有工作，个人贡献是隔离桥接、明确复用边界及新增数值模块，不是重新发明 MCP。
