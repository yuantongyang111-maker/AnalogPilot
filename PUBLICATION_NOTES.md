# 公开包说明

创建于2026-12-03T08:30:33.728355+00:00（UTC）；原开发仓库提交`99ea686d38ec4185843c21b414531d1a207c39f2`。本文件夹是整理后的源码/证据快照；没有复制原.git，原仓库完整历史仍保留在本机原目录。这是最初本地整理阶段的记录；随后已由用户授权发布到 https://github.com/yuantongyang111-maker/AnalogPilot 。需要保留完整开发历史时应从原仓库评审后上传，不能将本快照的初次提交冒称完整历史。

包含：全部核心源码、两种界面、配置、监督数据、RAG资料、测试、研究脚本、五个必要模型工件、许可证、研究汇总及代表性真实证据。省略：本地Python/CUDA环境、ngspice二进制、上游完整镜像、Qwen权重、商业资产、开发会话、临时目录、重复/大规模raw runs、非运行必需的对照权重；这些都未从原项目删除。

发布适配：根README中英文、快速入门/结果说明、个人贡献表、维护规则、PowerShell启动路径、.gitignore/.gitattributes与CI说明。tests/test_backend_interfaces.py的一项历史证据测试把随包原始记录复制到pytest临时目录，仅将临时副本run_dir改为该目录，避免依赖原机器F盘；原记录和核心解析/校验算法不修改。这个单元回放不是一次新SPICE。

原始记录保留原工作站路径、日志与版本以供追溯；它们不是新机器的安装路径。原阶段报告里的历史绝对路径与命令仅作记录，当前安装以README和docs/PUBLIC_QUICKSTART.md为准。不要运行旧finalize/generate/write_delivery脚本覆盖新发布说明；完整原始Git源码/证据仍在原项目。

PUBLIC_FILE_MANIFEST.json按SHA256区分逐字节原文件与上述发布适配，源文件缺失/哈希错误将阻止打包成功。PACKAGING_VALIDATION.json记录整理后真实本地检查；未发生的fresh dependency install、Linux、远程CI、Docker或商业EDA执行不标为通过。

## 首次远程CI与跨平台修复

首次公开提交a11c4d6已上传1794文件。GitHub Linux CI实际运行后发现，Path默认排序在Windows忽略大小写、Linux区分大小写，导致相同PDK/电路内容计算出不同哈希。现显式按小写路径组件排序、保留原始相对路径与内容参与哈希。原Windows冻结PDK及两种电路的哈希全部保持不变，未修改工艺模型、数据标签、设计域、性能规格或放松校验。增加混合大小写/目录顺序测试，本地3项资产身份测试通过；远程完整结果见仓库Actions。

因此当前源码相对99ea686的原始快照另有registry.py这一项可移植修复；PUBLIC_FILE_MANIFEST明确标记该变化。先前120项本地检查为打包时的历史结果，后续CI不会冒称为真实SPICE、Docker或商业EDA验证。
