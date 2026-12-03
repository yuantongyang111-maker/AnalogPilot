# ALPS复现状态：NOT_RUN

交付等级Level 1，仅保留接口。用户确认本机无国产EDA软件，明确只要求预留。没有合法ALPS程序、许可、官方版本手册、示例输出或兼容PDK证据。

| 步骤 | 状态 | 实际证据 |
|---|---|---|
| RC真实仿真 | NOT_RUN | 无 |
| MOS模型仿真 | NOT_RUN | 无 |
| SMC移植/名义仿真 | NOT_RUN | 无 |
| 修改参数/核查五指标 | NOT_RUN | 无 |
| PVT验证 | NOT_RUN | 无 |

没有下载商业安装包、猜测命令行、Mock商业波形或静默回退。AlpsBackend.simulate/prepare_netlist/parse_result抛BackendUnavailableError；get_version为null，execution_enabled为false。tests/test_alps_real_optional.py是未来条件入口，当前不执行；显式要求真实测试而驱动未验证时应失败，不能以Mock通过。

未来获得合法环境后，需按RC→MOS→同PDK SMC→参数修改→原始OP/AC→有限PVT顺序逐项取得日志，并在独立授权预算内执行；先核对官方语法和许可条款。本轮不继续开展商业移植。
