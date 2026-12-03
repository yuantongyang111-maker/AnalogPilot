# 实际环境与隔离策略

检查日期：2026-11-30，Asia/Shanghai。初始工作目录 `F:\eda` 为空；未覆盖其他研究项目。

| 项目 | 实测 |
|---|---|
| OS | Windows 10，build 19045，AMD64 |
| CPU | 后续获准CIM检查：AMD Ryzen9 7900X，12物理核心、24逻辑处理器 |
| RAM | 50,665,127,936 bytes，约 47.19 GiB；检查时可用约 16.27 GiB |
| GPU | NVIDIA RTX 4090 D，24,564 MiB，驱动 616.92；本阶段仿真没有使用 GPU |
| F: 剩余磁盘 | 初检 468,919,468,032 bytes，约 436.72 GiB |
| Git | 2.54.0.windows.1 |
| 已有 Python | F:\anaconda3 3.9.0；new/new2/yolov7 3.9.19 |
| 主工程便携 Python | 官方 CPython 3.12.10 embeddable，工作区 tools/python312 |
| 实际先期仿真解释器 | 只读复用 new2 Python 3.9.19、NumPy 1.26.4、SciPy 1.13.1、PyYAML 6.0.2、Torch 2.2.0+cu121 |
| 补充依赖 | tabulate 0.9.0 安装到 tools/upstream_py39_deps；没有改动 new2 |
| ngspice | 官方 Windows 47，build 2026-08-11；实际日志显示使用 SPARSE 1.3 求解器 |
| PDK | 上游捆绑 SKY130；其原始 PDK release SHA 未提供，改用 SPICE 内容哈希标识 |

## 遇到的真实限制

沙箱 CIM 拒绝访问，Anaconda Python 返回 0xC0000022。获准在沙箱外执行工具后可运行。
WSL 注册了 Ubuntu-24.04，但 `G:\WSL\Ubuntu-24.04\ext4.vhdx` 不存在，启动报 ERROR_PATH_NOT_FOUND。
Docker CLI 可用而 daemon pipe 不存在。没有重新注册 WSL、安装发行版或更改系统服务。

Git 默认 Schannel 报 SEC_E_NO_CREDENTIALS。使用每条命令局部的 `-c http.sslBackend=openssl` 成功，没有关闭 TLS 校验。
沙箱/桌面用户不同，沙箱外 Git 需 `-c safe.directory=F:/eda/AI_EDA_Workspace/upstream/AnalogGym-Opt`；没有添加全局例外。
中断的 fetch 留下 shallow.lock；确认没有 git.exe 进程后，仅删除该新仓库中的锁文件，未删除其他目录。

网络下载慢并出现连接中断。GitHub API 返回 403 rate-limit，改用官方文件下载地址。未配置付费服务。
Python 3.12 的依赖下载在先期实验时尚未完成，先使用现成 3.9 运行经实际验证兼容的单点仿真代码。
上游文档要求 3.10+，不能把这次 3.9 兼容性运行当作其官方支持声明。

## 可复现路径

```powershell
# 本次成功的官方路径：仅依赖已有只读 Torch 环境与独立 tabulate 目录
F:\anaconda3\envs\new2\python.exe scripts/run_official.py --python F:\anaconda3\envs\new2\python.exe
F:\anaconda3\envs\new2\python.exe scripts/run_official.py --python F:\anaconda3\envs\new2\python.exe --label official_ib30 --vars I_Ib=0.00003

# 轻量适配器不导入 Torch、torch-geometric 或上游 utils
F:\anaconda3\envs\new2\python.exe scripts/run_phase1.py
F:\anaconda3\envs\new2\python.exe scripts/generate_dataset.py --count 64 --workers 4
F:\anaconda3\envs\new2\python.exe scripts/qa_dataset.py
```

已有输出目录时脚本拒绝覆盖。复跑官方/数据生成需换 label/output。
主工程常规安装方式为独立 Python 3.10+ venv：`python -m pip install -e ".[test,ml]"`。
Windows 嵌入式 Python 不包含 venv；本机 tools/python312 是整个独立解释器目录，通过 pip 安装到其内部。
便携 Python `.pth` 启用了本地 site-packages；这不是对用户 Anaconda 的改动。

模型集 SHA-256：`4798daa6b838e57decf61563ccb5c384bb2cca447a14ee6bb3b4e382dceb50ae`。
SMC 源文件 SHA-256：`27157bc84bc69ddb914c06f1fc1694a83a1f19ecaf4ea9094b27eea3f207f314`。
工具下载哈希见 tool_download_hashes.json；哈希为下载后的本地实测，未完成独立签名校验。

后续核查 [SKY130 器件有效电压](https://skywater-pdk.readthedocs.io/en/main/rules/device-details.html#v-8-nmos-fet)：01v8 MOS 的 VDS/VGS 上限 1.95 V。适配器供电守卫修正为1.62..1.95 V。全部已执行实验为1.8或1.62 V，没有1.98 V数据。当前1.8 V正式比较的电路/控制块不受此校验上限修正影响，源文件哈希仍逐条记录。

交付状态：独立Python3.12环境、Streamlit1.41.1、Pydantic2.10.6均安装成功；完整版本见requirements-observed-py312.txt及requirements/。发现Windows默认GBK无法序列化检索中的Unicode字符，已统一显式UTF-8，记录encoding_migration.json并通过新的脚本协议与界面复验。
当前v3采用400AC点/dec，最终候选再做800点检查；已执行代表高压为1.95V。上一段“全部1.8/1.62”描述的是纠正上限前的早期时点。


## 已验证的本地模型与MCP隔离部署

主Python3.12/Pydantic2.10.6不变；只读复用F:\anaconda3\envs\new2的Python3.9/Torch2.2.0+cu121，通过tools/local_llm_py39隔离Transformers4.44.2、Accelerate0.34.2、bitsandbytes0.45.5。7B NF4实际加载16.36秒、分配约6.07GB；FP16数值失败和全BF16 OOM日志保留。不是GPU训练，不终止其他研究进程。详细哈希/配置/安装约束见local_model_setup与requirements。

MCP1.26.0及其Pydantic2.14.4装入独立tools/mcp_py312，仅桥接子进程导入；主Pydantic版本复核未变。真实stdio元数据调用通过，上游工作树保持清洁。Docker daemon不可用，远程Git尚未配置；没有系统配置修改或额外云服务。
