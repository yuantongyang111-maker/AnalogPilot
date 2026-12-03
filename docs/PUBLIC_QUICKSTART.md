# 从公开仓库启动

## 环境与文件

实测Python3.12.10、scikit-learn1.7.2、ngspice47、Windows。保留固定版本依赖以读取本项目可信模型；不附带Python环境、ngspice可执行程序、PDK镜像或大模型权重。必须保留experiments中的必要小型GP/risk模型和对应哈希，不能只下载src。

按根README安装依赖并运行scripts/fetch_upstream.py。上游创建在当前仓库的父目录/upstream/AnalogGym-Opt，固定提交并拒绝覆盖脏目录；使用的是上游公开SKY130模型，无商业PDK。设置NGSPICE_EXECUTABLE为实际合法安装的ngspice路径。若使用系统PATH里的ngspice，可不设置该变量。

Windows激活环境后，可运行 `python -m analogpilot.workbench --port 8765`，或 `.\launch_workbench.ps1`。Linux路径使用`.venv/bin/python`，需自行安装git/ngspice；本开发机没有宣称完整Linux或Docker运行通过。Dockerfile保留CLI环境示例，构建和远程CI未在本机验证。

## 低成本查看流程

可以先问“什么是相位裕度？”或切换预测模式，不产生新SPICE。设计模式先解析，再在原卡片内编辑并保存；与右侧工作台共享草稿。运行后使用不可变快照，修改下一版不会修改旧结果。

新搜索示例为80dB/1MHz/60°/≤0.3mW，TT/1.8V/27°C；搜索9点、总调用11、关闭历史复用。绿色通过只解释本次声明条件下的真实结果；预测区间、名义通过和有限PVT不等于统计良率。ALPS禁用，不能回退成ngspice冒充商业结果。

## 命令

```powershell
python -m analogpilot simulators --cross-preflight
python -m analogpilot predict --profile targetwise_v2 --set I_Ib=0.00003
python -m pytest -m "not integration" -q
```

以上验证不会启动新的SPICE仿真（可用性探测可能查询ngspice版本）。真实集成测试单独设置ANALOGPILOT_REAL_TEST=1并运行，产生额外仿真成本，不能重用已耗尽研究账本。本公开包整理只进行离线/零新SPICE检查。训练与正式大规模研究脚本不在安装时自动执行。

## 可选本地模型

Qwen默认关闭。配置你自己的合法本地Qwen2.5-7B环境，再在设置里填写实际Python路径；原开发机F盘环境路径不是可移植安装承诺。权重固定版本、NF4和失败记录见local_model_setup.md。接入模型不代表微调；自由Agent/RAG准确率的负结果见PUBLIC_RESULTS.md。

## 历史文档

docs中保留按阶段生成的技术报告，一些历史命令与绝对路径仅用于实验出处。当前启动以本文和根README为准。原研究完整raw runs、全部模型对照权重和本地会话不在该公开包中；不得宣称该包能在没有外部软件/资产准备的情况下复现所有旧环境。
