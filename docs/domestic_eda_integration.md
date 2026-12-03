# 国产EDA接口预留（Level 1）

用户已确认未安装国产软件，并将目标缩小为“预留接口”。本轮完成统一契约和ngspice复用适配，不安装商业软件，不声称完成ALPS调用。

## 官方资料核查

资料检索日期2026-12-02，产品宣传能力与本机已验证能力严格分开。

| 产品 | 公开资料确认的定位 | 本项目状态 |
|---|---|---|
| ALPS | 晶体管级电路仿真；公开旧版资料列命令行、DC/AC/Transient与Corner分析 | 无可执行程序/许可/版本手册；命令及输出解析均未实现 |
| Aether SE | 原理图设计入口 | 未安装 |
| Aether MDE | 仿真环境设置、分析与多角验证 | 未安装 |
| pyAether | Aether内Python脚本与扩展能力 | 无合法运行环境或API手册 |
| AetherWings | PyAether配套定制化工具包，官方提到部分源码与Demo | 未下载或再分发；不等于整个商业平台开源 |

[Aether官方2024资料](https://www.empyrean-tech.com/f/image/20240623/1719100802643368.pdf)列x86-64 RHEL6/7、CentOS6/7，Python/TCL定制和MDE功能。这是有日期的产品资料，不是2026支持矩阵；未找到本机版本的Windows/WSL适用保证。[ALPS产品页](https://www.empyrean.com.cn/solutions/index-32.html)、[2019历史datasheet](https://www.empyrean.com.cn/f/image/20190702/1562043761631405.pdf)及[2020历史datasheet](https://www.empyrean.com.cn/f/image/20200313/1584096340807957.pdf)提供产品级描述，不能据此编造当前版本参数。部分链接本次重开返回工具Internal Error；不把访问失败当成下载成功。

[PyAether官方介绍](https://www.empyrean.com.cn/solutions/index-128.html)说明Python生态、API和AetherWings；未获得可在本机合法执行的接口定义。不安装名称相近的非华大九天Python包。

## 尚未证实的事项

ALPS确切命令行、批处理参数、版本查询、许可诊断、输出文件扩展名/二进制格式、Python包名和API、PVT语法、当前OS支持、SKY130兼容性均未知。公开的SPICE/器件模型支持描述不保证ngspice控制块、向量表达式、测量和PDK展开规则逐项兼容。SMC同工艺交叉验证尚不成立，不能换模型后称等价。

合法获取应通过[官方联系入口](https://www.empyrean-tech.com/solutions/index-16.html)或学校已有授权管理员确认具体授权范围。未发现可依赖的通用免费高校许可承诺；没有EULA就不推断可再分发软件、手册、PDK或高校许可。项目不收集或保存许可证密钥、密码。

## 实际环境

Windows的PATH、软件登记与有限目录只读检查未发现ALPS/Aether；环境变量仅检查名称，无密钥读取。用户确认未安装。WSL登记有docker-desktop及Ubuntu-24.04，均停止；Ubuntu只读探测失败ERROR_PATH_NOT_FOUND，磁盘G:/WSL/Ubuntu-24.04/ext4.vhdx不存在。未修改WSL或系统设置。无用户提供的远程授权环境，未联系任何许可服务器。证据experiments/domestic_eda/environment_inventory.json、wsl_probe.json。不能把有限搜索宣称为扫描了所有磁盘或验证了不存在的许可。

## 已实现契约

SimulatorBackend提供detect_availability/get_version/get_capabilities/validate_netlist/prepare_netlist/simulate/parse_result/validate_result/simulate_pvt。NgspiceBackend委托原真实NgspiceSimulator，原核心未修改。AlpsBackend为显式拒绝的占位适配器，不能通过配置路径变为已验证；不尝试猜测命令或解析ngspice输出。跨后端preflight只报告就绪状态，零真实调用，不输出配对指标。

统一结果包含设计、后端及版本、PDK/模型哈希、网表哈希、测试台版本、PVT、五指标、状态、耗时、日志与验证证据。单位固定gain dB/ugf Hz/phase °/power mW/output deviation V。PDK原仓库没有发布版本时保留null并使用内容哈希，不伪造版本。新缓存命名空间包含后端和版本，不允许ngspice结果标为ALPS。静态网表检查不等于商业语法签核。

## 验收

10项适配契约测试通过；2次真实ngspice偏置30→40µA，功耗0.740968→0.979794mW，重复命中缓存不增加真实调用。ALPS模拟输出0、真实ALPS调用0。GO：接口预留/原开源路径继续运行；NO-GO：Level 2/3、ALPS性能比较和跨仿真器模型。
