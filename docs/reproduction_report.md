# Phase 1 真实仿真复现报告

## 完成内容与验收

GO：已通过真实 ngspice、合法偏置修改、网表反映和性能变化验证。
这只代表仿真链可用，不代表满足上游所有规格、完成优化或统计良率验证。

上游固定 SHA `10093e3496ef2c7d06494d91d131b0cc5de6c25b`；原始工作树未修改。
官方 evaluator 在独立复制的 runtime 中运行，原作者代码没有补丁。
ngspice_con.exe 复制为工具目录下的 ngspice.exe，以匹配上游命令名；没有修改二进制内容。

## 官方接口实测

| 电路/设置 | 增益 dB | UGBW Hz | PM deg | 功耗 mW | 外层调用秒 |
|---|---:|---:|---:|---:|---:|
| SMC，Ib=60 µA | 69.92846 | 1,920,621 | 89.28200 | 1.45480644 | 4.504 |
| SMC，Ib=30 µA | 94.24413 | 1,863,439 | 89.14488 | 0.74071548 | 4.599 |
| CFCC，默认 | 99.64226 | 5,367,931 | 36.14111 | 0.26052948 | 4.715 |

证据：experiments/phase1 下三个 official_* 目录的 execution.json、stdout/stderr 和 produced。
两份 `AMP_SMC_vars.spice` 分别包含 `.param I_Ib=6e-05` 与 `.param I_Ib=3e-05`。
输出是本次 ngspice 生成，不是上游随附参考文件。

官方 DC 温度扫描功耗取 25°C，AC/OP 在 27°C；其结果与本项目同工况测量协议不能直接混成一套标签。
官方还产生瞬态输出：默认 SMC 上升/下降压摆率约 1.4443/2.4155 V/µs。

## 独立适配器

复用上游拓扑、器件模型、ACDC 测试台电路连接和合法变量，替换控制/提取块。
当前协议 `single_condition_v3_400ppd`：在同一明确 PVT 下测 OP 供电功耗、偏差、0.1 Hz 增益、0 dB 交越和相位；AC 400 点/decade。
v1 曾使用同工况测量但未显式拒绝多交越；宽域 pilot 揭示风险后，v2 将多交越标记 ambiguous。
随后加密审计发现 v2 的 40 点/decade 仍可能漏检多交越，旧最优设计的接受性已撤回。v2 测量保存在 `experiments/phase1/adapter_results_v2.json`，当前表格来自 `adapter_results.json` 的 v3 真实重验。
多交越结果不能作为训练稳定性标签或自动放行设计；单交越也不等于完整闭环稳定性签核。

| SMC 设置 | gain dB | UGBW Hz | PM deg | power mW |
|---|---:|---:|---:|---:|
| TT/1.8 V/27°C，60 µA | 69.9285 | 1,913,390 | 89.2847 | 1.45512763 |
| TT/1.8 V/27°C，30 µA | 94.2441 | 1,852,890 | 89.1498 | 0.74096818 |
| TT/1.62 V/27°C，30 µA | 81.8475 | 1,267,750 | 89.4018 | 0.65210715 |
| TT/1.8 V/85°C，30 µA | 92.8701 | 1,862,180 | 89.0232 | 0.74801871 |
| SS/1.8 V/27°C，30 µA | 89.1591 | 1,484,320 | 89.2737 | 0.73401883 |

本次 v3 复验每点约 1.66–1.80 秒。这与官方总调用时长的差别包含移除温度扫描/瞬态、解释器和依赖加载等协议差异，不是 ML 代理加速。
TT 的电压、温度改动独立写入网表；corner include 切换为 SS；日志和输出确实发生变化。仅基础复现检查，不是冻结后的正式鲁棒优化实验。

缓存键包含完整参数、PVT、拓扑/PDK 内容哈希、测量协议、ngspice 版本/可得二进制哈希。只缓存 ok；每次真实调用有独立目录、45 秒超时、原始日志、OP 和 AC 曲线。未知/越界/非整数倍乘数直接拒绝，不静默夹紧。

## GRPO smoke

在一次官方 runtime 中执行：

```text
python main_AMP_grpo.py --circuit amp_smc --steps 1 --pvt-mode tt
```

真实返回 1：`ModuleNotFoundError: No module named 'torch_geometric'`。
日志位于 official_default/grpo_smoke_*.txt。没有启动 GRPO 训练，没有 GRPO 性能结果；没有为此安装全 RL/GNN 依赖。

## 文件、资源、问题与下一步

新增 src/analogpilot/{circuits,simulator}、run_official.py、run_phase1.py、test_simulator.py 和本报告。
资源：CPU 仿真，无 GPU 计算、无付费 API。官方 3 点调用累计约 13.82 秒；适配器 v1/v2 的重复复测成本分别保留，不能只统计最终一组。
实验 Git 里程碑见 PROJECT_STATUS/EXPERIMENT_LOG；报告本身不嵌入尚未生成的提交 SHA。

局限：测试台 PM 遵循上游的注入约定；多交越设计暂保守拒绝。没有完成完整环路稳定性签核、版图寄生或制造验证。
后续门控已执行：v3 重验 64 个既有设计后得到 54 ok / 10 ambiguous，数据 QA 通过后才重训模型与重跑正式对照。当前结果见 dataset_report、surrogate_report、optimization_report 和 PROJECT_STATUS；本报告只验收仿真链。
