# AnalogGym-Opt 源码核查

## 固定来源与读取范围

原始 URL：https://github.com/Computing-Intelligent-Decision-Team/AnalogGym-Opt

SHA：`10093e3496ef2c7d06494d91d131b0cc5de6c25b`；下载日期：2026-11-30，Asia/Shanghai。
基线在 `../upstream/AnalogGym-Opt`，独立开发仓库在本目录。Git 工作树核查无修改。
采用 depth=1、blob:none 和稀疏检出：代码、配置、SPICE 模型及数据文档可用；大数据压缩包、权重、部分布局/图形文件未物化。
Git 能按固定提交延迟取回它们，不能将本次检出称为完整离线镜像。

实际阅读了 README、LICENSE、requirements、AmpEnv/LdoEnv、配置加载器、环境工厂、utils 解析器、GRPO、models、VAE、工具接口、SMC/CFCC 网表和测试台、PDK corner 包含链、历史数据 schema/manifest/field guide。
论文 DOI：[10.1109/TCAD.2026.3733612](https://doi.org/10.1109/TCAD.2026.3733612)。IEEE 页面本次返回 JavaScript/机器人核验，未取得论文全文，本文有关实现的判断来自已下载源码，不能称为全文复现。

## 支持的电路

17 份优化 YAML：16 种放大器与 `ldo_basic`。放大器包括 nmcf、nmcnr、dfcfc1/2、pfc、raffc、smc、affc、acbc、iac、tcfc、azc、cfcc、dacfc、clia、az。
另有 6 个温度传感器和 2 个参考源实例，仅仿真、没有相应 GRPO 配置。

SMC 是 24 个晶体管、1 个补偿电容，23 个独立变量。变量按器件组共享，不是每只晶体管各有独立 W/L/M。
例如 M0 组影响多只偏置晶体管；部分器件在网表中还乘以 4 或 8。`M_C0` 是 30×30 µm MiM 单元的倍乘数，不能直接当成 pF。
CFCC 同为 24T+1C；AZ 虽然 21T 较少，但额外电阻、电容增加解释负担。

## 输入、处理和输出

| 模块 | 输入 | 实际处理 | 输出 |
|---|---|---|---|
| circuit_config_loader.py | 电路名 | YAML 数字转换、路径构建、权重归一化 | 器件范围、初值、性能约束、图配置 |
| env_factory.py | 配置 category | 选择 AmpEnv 或 LdoEnv | 可仿真的环境对象 |
| AmpEnv._write_vars_file | 参数字典 | 写 `.param` | 独立变量 SPICE 文件 |
| AmpEnv._prepare_action_files | 模板、运行目录 | 复制测试台并替换 include 路径 | 可执行 ACDC/Tran 网表 |
| AmpEnv._do_simulation | 运行目录 | subprocess 顺序调用 ngspice -b -o | 日志、wrdata、OP、瞬态波形 |
| utils.OutputParser2 | 测量文件 | 按固定列解析 | 数值列表或 None |
| AmpEnv._get_info | 测量、规格 | 约束评分、FOMS/FOML、面积代理、奖励 | info/reward |
| AmpEnv._get_obs | OP 与参数 | 使用 OP 均值/标准差归一化器件特征 | GNN 观测矩阵 |
| models.PolicyNetRGCN | 器件图、观测 | RGCN+全连接策略 | 连续动作 |
| grpo.GRPOAgent | 策略、环境 | 采样多设计、相对优势、截断策略更新 | 策略、历史、Pareto 档案 |
| vae_model.py | TT 性能与角点标签 | 条件 VAE、预测采样、在线/离线更新 | 最差角目标/约束代理 |
| tools/evaluate_design.py | YAML 初值及覆写 | 调用同一仿真环境；越界会夹紧 | 单点性能和奖励 |
| tools/mcp_server.py | MCP 结构化请求 | 包装 CLI/训练进程 | 查询、仿真、训练管理结果 |

```mermaid
flowchart TD
  CLI[官方 evaluate_design / main_AMP_grpo] --> CFG[CircuitConfigLoader]
  CFG --> Factory[env_factory.make_env]
  Factory --> Env[AmpEnv / LdoEnv]
  Env --> Vars[写变量并准备测试台]
  Vars --> SPICE[ngspice ACDC + Tran]
  SPICE --> Files[日志 / wrdata / OP / 波形]
  Files --> Parser[OutputParser2]
  Parser --> Info[观测 / 约束评分 / 奖励]
  Info --> GRPO[GRPO 分组优势与策略更新]
  GRPO --> Vars
  Info --> VAE[PVT VAE 与选择性真仿真]
  Info --> MCP[MCP / Claude skills]
```

## 测量和优化的细节

ACDC 不是单一测试：包含差模、共模、电源扰动和独立 DC 供电的多个电路副本。DC 扫描 -40..125°C，功耗取 25°C；AC/OP 默认在 27°C。增益取 0.1 Hz；带宽是首次 0 dB 交越插值；该注入方向下的输出相位在上游被用作 PM。瞬态使用 0.3→0.5 V 阶跃，提取上升/下降压摆率及后处理稳定时间。

GRPO 不是直接穷举参数。RGCN 策略产生归一化连续动作，ActionNormalizer 映射并量化到合法范围；组内依据多指标形成相对优势，用 `exp(new_log_prob-old_log_prob)` 与 PPO 式 ratio clipping 更新，并加入熵项。代码还含多目标协方差处理、Pareto 档案、真实全角和 VAE 代理 PVT 路径，不能简化成“仅有普通 RL、无代理”。

## 已有功能与实际问题

- **已有代理模型**：条件 VAE 面向 PVT 最差目标，不等于本项目拟开发的通用参数→性能监督代理。
- **已有 PVT/Agent/MCP/历史库**：包括选择性真实 PVT 校验、代理不确定性、已验证档案；后续改进需与这些内容明确区分。
- 未发现独立的 BM25+向量混合检索 RAG 管线，也没有通用 GP/XGBoost/MLP 监督学习对照流程。
- AmpEnv 构造时删除当前目录下 `simulation_output`；官方单点工具改变 cwd 到仓库；不能直接在基线上运行或并发共享 cwd。
- ngspice 调用没有超时；测量失败可能转成 0/10 等哨兵，不能直接视作监督标签。
- `_prepare_pvt_files` 将电压和温度替换放在 `proc != 'tt'` 内，TT 电压/温度组合不会实际生效。
- 测试台功耗表达式使用固定 1.8，而 PVT 会改供电参数；需要独立同工况测量核对。
- 上游 PVT 高压 1.98 V 超过 SKY130 01v8 器件文档列出的 1.95 V 模型有效上限。本适配器后续拒绝 1.98 V，代表高压工况取 1.95 V；这不是替上游证明该角合法。
- YAML PM target=60，但 `_get_info` 实际奖励区间为 45..90°；“reward>=0”不能替代本项目冻结的规格检查。
- Active_Area 最终返回面积估计的平方根，YAML 的面积单位注释有歧义；本项目暂不将其作为物理面积成果。
- 广设计空间包含失稳或无单位增益交越的设计。应保留失败及不可行记录，不能只取漂亮样本。

## 历史数据核查

文档列出 358,234 条、18 种拓扑、22/180 nm 目录标签；实际工况与单位部分不确定。schema 是性能与出处，不含完整配对的 W/L/M；原始 TD/TBM 表没有打包。manifest 保留其路径，不能据此假装已有参数标签。
本次未下载大型 gzip 数据本体；核查的是实际检出的 README、schema、manifest、assets 与质量报告。它不用于 SKY130 监督训练。
未发现历史原始来源逐项独立授权证明，根 MIT 不自动消除第三方权属问题。后续公开仓库暂不再分发该库。

## 初学者电路选择

三次官方真实调用见 reproduction_report。SMC 默认 PM≈89.28°，偏置减半后≈89.14°；CFCC 默认 PM≈36.14°。基于稳定性和一个补偿电容的解释成本，首版选择 SMC。这里没有声称它是经典两级运放，也没有把初值可仿真说成满足全部设计指标。
