# Semiconductor simulation knowledge — curated paraphrases

## SKY130 voltage limits

The official SKY130 device-details documentation lists the standard 1.8 V NMOS model VDS and VGS regime up to1.95 V. AnalogPilot restricts its audited supply to1.62..1.95 V; this guard alone is not a terminal-by-terminal signoff check. 上游1.98 V工况不能直接当成模型有效范围。
Source: https://skywater-pdk.readthedocs.io/en/main/rules/device-details.html#v-8-nmos-fet

## ngspice analysis

An operating-point analysis solves the nonlinear bias state. AC analysis linearizes around an operating point and sweeps frequency. A transient analysis integrates time-domain behavior. These answer different questions; fast surrogate inference does not replace actual SPICE verification. 工作点、AC和瞬态分别检查不同电路行为。
Source: https://ngspice.sourceforge.io/docs.html
Local evidence: docs/reproduction_report.md and experiments/phase1/official_default/produced.

## Phase margin and ambiguous unity crossings

本项目测试台采用特定注入方向，把0 dB交越处输出相位作为PM。多个交越会使首次交越的单值不足以证明稳定性。AnalogPilot marks these records ambiguous and excludes them from accepted regression labels while retaining the logs and curves. Negative or missing PM is never fabricated as a successful zero.
Source: pinned AnalogGym-Opt simulation_files/amp_smc/AMP_SMC_ACDC.cir; docs/dataset_report.md.

## Nominal results and PVT

工艺process、电压voltage、温度temperature共同改变器件行为。通过有限角点不能推断统计良率。Under the current400ppd protocol, the lowest-power status-memory design passed3/6 representative corners, the BO best passed4/6, and the reference passed6/6. Report both the scope and failures.
Source: experiments/pvt_v3/summary.json; docs/pvt_report.md.

## Attribution and history

上游已有GRPO、RGCN、PVT条件VAE、MCP和Claude skills。普通Function Calling和标准约束BO不是本项目原创理论。Historical22/180 nm performance rows lack bundled paired sizing tables and are not SKY130 supervised labels.
Source: docs/upstream_analysis.md; docs/contribution_matrix.md.
