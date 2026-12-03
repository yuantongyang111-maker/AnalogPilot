# Phase 2 小规模配对数据实验

## 数据来源与字段

全部由真实 ngspice 47 + 固定上游 SKY130 模型生成，没有使用历史 22/180 nm 行或合成性能。
每条 JSONL 含电路、上游 SHA、拓扑/PDK 哈希、测量协议、完整 23 项设计参数、PVT、五项性能、状态、错误、耗时、随机种子、采样器、真实命令和原始运行目录。
其中 5 个参数为第二轮的活动变量，其他 18 个仍完整记录且固定。未记录的瞬态/SR 不是本监督任务输出。

## 两轮 pilot 及负结果

| 项目 | 全 23 维宽域 | 声明的 5 维 MVP 子空间 |
|---|---:|---:|
| 实际设计数 | 64 | 64 |
| adapter | single_condition_v1 | single_condition_v2 |
| 数据集种子 | 42 | 142 |
| Random/Sobol/LHS 点数 | 22/21/21 | 22/21/21 |
| 提取失败 | 5，无 0 dB 交越 | 0 |
| 多交越歧义 | 15，后续 QA 发现 | 9，仿真时显式标记 ambiguous |
| 可用于该测量协议的单交越标签 | 44 | 55 |
| 墙钟秒，4 workers | 30.161 | 29.149 |
| 各调用耗时之和，秒 | 119.983 | 115.338 |
| 初始训练 gate | NO-GO | QA 通过后仅允许小模型 pilot |

不能用“59 次完整提取”代替第一轮“59 个可信稳定设计”。第一轮有 6 个负 PM，且 15 个多交越。全部原始行、失败日志、曲线仍保留。
第二轮不是扩大到 128 个同分布训练点：它改变了任务域和测量版本，两轮禁止无标记合并。

第二轮 55 条单交越测量的范围：gain 66.30..124.88 dB，UGBW 0.574..11.229 MHz，PM 85.09..89.72°，power 0.151..1.557 mW。
PM 变化很小，R² 可能不稳；应同时看绝对误差。多交越无法通过“相位看起来足够大”而放行。

## 设计空间与划分

声明于 configs/smc_mvp_space.yaml：W_M8 0.5..3 µm、M_M11 16..48、M_M23 8..24、I_Ib 5..60 µA、M_C0 1..8；其他取上游初值。
范围在上游合法边界内，使用上游步长量化。没有声称完整 23 维全局优化。

按完整参数设计 ID 分组后，以数据集种子打乱为 70/15/15。所有状态都有 split；同一设计的不同 PVT 将归同组。
第二轮有效单交越行 train/validation/test=36/8/11，组间无交集。失败与 ambiguous 不作为回归标签，仍在全记录中，后续需要单独建模可仿真/可接受状态。只在成功子集评估回归会有选择偏差，必须报告覆盖率 55/64。

## 质量控制和决策

qa.json 检查参数完整、有限数值、失败日志、分组交集与 AC 交越次数。
第二轮 GO：仅进入小样本代理比较；NO-GO：不扩至 500–2000 点，不声称稳定性分类泛化或流程加速。
诊断规格 gain>=80 dB、UGBW>=1 MHz、60<=PM<=120°仅用于 pilot 描述；正式优化规格还需冻结独立文件，并加入明确的状态和偏差约束。

实际命令：

```text
python scripts/generate_dataset.py --count 64 --workers 4
python scripts/qa_dataset.py
python scripts/generate_dataset.py --count 64 --workers 4 --seed 142 --space configs/smc_mvp_space.yaml --output datasets/pilot64_mvp
python scripts/qa_dataset.py --dataset datasets/pilot64_mvp
```

文件：datasets/pilot64 与 datasets/pilot64_mvp 的 records.jsonl、splits.json、summary.json、qa.json；runs 保留真实网表/日志/OP/AC。当前不删除失败案例。
计算成本：两轮数据生成累计实际调用耗时约 235.32 秒，墙钟约 59.31 秒；这不是单线程等价 CPU 时间，也不含环境下载、复现、模型和最终验证成本。
