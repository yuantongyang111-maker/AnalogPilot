# AnalogPilot

**基于真实 SPICE、机器学习与结构化 Agent 的模拟电路设计工作台**

[English](README.en.md) · [安装与启动](docs/PUBLIC_QUICKSTART.md) · [实验结果](docs/PUBLIC_RESULTS.md) · [个人贡献](CONTRIBUTION_MATRIX.md) · [上游来源](docs/upstream_analysis.md)

![真实运行的三栏工作台](docs/assets/workbench.png)

用自然语言描述设计规格，在任务卡片内编辑约束，执行参数搜索，再通过真实 ngspice 验证并导出报告。当前闭环面向 **SKY130 SMC 放大器的五个设计变量**：`W_M8`、`M_M11`、`M_M23`、`I_Ib`、`M_C0`。

## 功能

- **真实仿真**：网表生成、OP/AC、增益/带宽/相位裕度/功耗/输出偏差提取，缓存、超时、失败分类与来源哈希。
- **代理预测**：默认 GP35；可选 GP256 与按指标组合 GP，明确展示预测区间，预测不能代替实际验证。
- **参数优化**：保留标准约束 BO、Random/Sobol 与已有对照；独立 DE 研究代码与负结果一起保留。
- **自然语言入口**：确定性解析与可选本地 Qwen2.5-7B NF4 结构化解析，数值始终来自数值后端。没有对 Qwen 微调。
- **专业检索**：BM25、稀疏向量混合检索、来源引用与结构化历史设计复用。
- **交互工作台**：黑白灰三栏布局、卡片内配置、共享草稿、不可变执行快照、进度、真实曲线/日志及报告下载。
- **仿真后端契约**：统一 SimulatorBackend；ALPS 仅预留接口，当前不可执行。

```mermaid
flowchart LR
  A[自然语言需求] --> B[Schema与用户确认]
  Q[可选Qwen解析与知识检索] --> B
  B --> C[数值优化与GP预测]
  C --> D[真实ngspice]
  D --> E[约束和测量有效性检查]
  E --> F[来源可追溯的报告]
```

## 快速开始

已验证环境为 Windows + Python 3.12 + ngspice47。先准备 Git、Python3.12 和合法 ngspice 安装，然后在本仓库根目录运行：

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements/demo-py312.txt
.\.venv\Scripts\python.exe -m pip install -e . --no-deps --no-build-isolation
.\.venv\Scripts\python.exe scripts/fetch_upstream.py
# 换成你实际安装的 ngspice 可执行文件路径
$env:NGSPICE_EXECUTABLE = "C:\your\path\ngspice_con.exe"
.\.venv\Scripts\python.exe -m analogpilot.workbench --port 8765
```

打开 **http://127.0.0.1:8765**。依赖安装及上游获取需要网络；本仓库不附带 Python、ngspice、商业EDA软件或7B权重。Qwen默认关闭，预测/优化/仿真闭环可单独运行。

示例需求：

> 帮我设计一个SMC放大器，TT、1.8 V、27°C，增益至少80 dB、带宽至少1 MHz、相位裕度至少60度，功耗不超过0.3 mW，并尽可能降低功耗。

点击卡片“修改配置”可直接编辑；保存后“确认并运行”。希望看到新搜索时关闭历史复用，设置搜索预算9、真实调用总上限11。每个新任务产生的新仿真都需单独记录成本。查看“优化结果”“仿真证据”，下载Markdown/JSON报告。

![卡片内直接修改配置](docs/assets/inline-config.png)

## 已记录结果及边界

| 验证 | 实际结果 | 解释 |
|---|---|---|
| 新组合GP的独立混合测试 | 56设计：50可测、6歧义；可测子群平均NRMSE比GP256低48.57% | 有效子群数值错放0，含歧义全体仍错放6；不保证测量有效性 |
| 新DE与标准BO对照 | 5种子、每组3次新搜索+1次复验；DE/Matérn仅1/5胜，DE/新模型0/5胜 | 未达到4/5升级门槛，默认BO保留 |
| 网页真实闭环 | 11次SPICE，22.23s；0.225971567mW、124.559dB、2.25888MHz、87.308° | 一个规格/种子的名义工况演示，非普遍最优或效率结论 |
| 软件验证 | 原发布119项回归通过，后续卡片编辑8项相关单元与7组浏览器场景通过 | 各自版本证据保留；本公开包另有独立检查记录 |
| 商业EDA | ALPS真实运行0次 | Level1接口预留，按钮禁用 |

完整成本：原研究授权2000次已用完，历史已知总次数4486；公开包整理不增加真实仿真。保留模型未升级、RAG不可靠、PVT未全角通过等负结果，详见[实验说明](docs/PUBLIC_RESULTS.md)。

## 工程结构

```text
src/analogpilot/    仿真、数据、模型、优化、验证、Agent、RAG、报告
dashboard/         新工作台与保留的Streamlit界面
configs/           电路域、模型哈希、冻结协议
datasets/          本地真实仿真数据，保留失败/歧义状态
experiments/       必要模型与选取的研究记录
evidence/          代表性原始仿真证据（含失败及撤回样本）
tests/             单元、边界与条件式真实集成测试
docs/              架构、复现、结果、许可、实际截图
```

## 来源与个人贡献

基于 [Computing Intelligent Decision Team/AnalogGym-Opt](https://github.com/Computing-Intelligent-Decision-Team/AnalogGym-Opt)，固定提交`10093e3496ef2c7d06494d91d131b0cc5de6c25b`；电路来源同时致谢[CODA-Team/AnalogGym](https://github.com/CODA-Team/AnalogGym)。个人工作是独立适配、可信测量/验证边界、监督建模和公平优化研究、结构化工作流与交互工程。上游已有GRPO/GNN/PVT/MCP，标准BO/Function Calling/接入开源模型均不冒称原创。

MIT；上游、SKY130和前端组件保留各自许可证，见[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。公开包是原开发仓库的整理快照，原始数据协议和代码来源见[PUBLICATION_NOTES.md](PUBLICATION_NOTES.md)。GitHub展示代码与文档，交互后端按上面的本地命令启动。
