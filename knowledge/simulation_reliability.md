# ngspice 仿真可靠性：项目可核查案例

来源：https://ngspice.sourceforge.io/docs.html 与 https://nmg.gitlab.io/ngspice-manual/analysesandoutputcontrol_batchmode/analyses/ac_small-signalacanalysis.html 。本文件是项目原创摘要，不是官方全文或工艺签核规范。

AC分析围绕直流工作点线性化，因此需要先确认OP有效。项目实际读取原始OP及AC，核对供电、温度、增益与交越；ngspice返回0不等于全部测量可靠。上游SMC注入测试的phase_margin_deg沿用其相位约定，不能据单个相位值保证全部反馈环路稳定性。

真实失败经验：evidence/failed_no_unity_crossing中扫描范围没有0dB交越，属于C测量不可判断；多次交越也属于C。性能达不到gain或UGBW但测量唯一可信是B。final_product_v1/system_validation中人为缺include和极短timeout实际启动了ngspice，属于D，明确标记故障注入。E表示检查到输出超轨等异常，当前没有实测自然E样本，不报告其识别准确率。

没有完整验证句柄或预声明PVT缺角，不能生成VERIFIED_FEASIBLE报告。风险分类器目前准入失败，risk_known=false；GP预测区间不负责失败分类。遇歧义不要改输出数值，应保留波形、检查测量约定并新建有界实验。
