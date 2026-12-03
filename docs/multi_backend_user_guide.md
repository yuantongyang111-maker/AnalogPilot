# 仿真接口预留使用方法

使用当前源码Python环境，商业依赖不是安装必需项。

```powershell
..\tools\python312\python.exe -m analogpilot simulators --cross-preflight
..\tools\python312\python.exe -m analogpilot backend-simulate --backend ngspice --output experiments/manual_backend --set I_Ib=0.00003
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
