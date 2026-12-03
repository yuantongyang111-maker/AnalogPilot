# 安装与独立复现（v1.0）

实测Windows、Python3.12.10、ngspice47。原0.2已从空site-packages安装依赖；v1复用这个隔离依赖运行时并仅升级wheel，不能称再次全新下载依赖。v1已核对全部已安装.py与wheel/源码一致、sys.path无开发src/主环境依赖；加载默认与研究GP、真实重训GP256与冻结预测delta0、单点仿真、8点优化加最终复验、本地7B解析/历史复验和HTTP启动/关闭均实测。证据experiments/v1_0/independent_install/report.json；98项全测试无skip。

本机直接使用..\tools\product_clean_py312\python.exe，启动见user_guide.md。新机器在本工程根创建独立环境：

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements/demo-py312.txt
.venv\Scripts\python.exe -m pip install pytest
.venv\Scripts\python.exe -m pip install -e . --no-deps
.venv\Scripts\python.exe scripts/fetch_upstream.py
$env:NGSPICE_EXECUTABLE='C:\path\to\ngspice_con.exe'
$env:ANALOGPILOT_PROJECT_ROOT=(Get-Location).Path
.venv\Scripts\python.exe -m analogpilot simulate --no-cache --set I_Ib=0.00003
.venv\Scripts\python.exe -m streamlit run dashboard/app.py --server.address 127.0.0.1
```

安装ngspice到任务目录或使用现有合法安装，不改系统级配置。下载脚本固定上游10093e3496ef2c7d06494d91d131b0cc5de6c25b，稀疏获取必要源码/PDK并拒绝覆盖脏目录，非全资产镜像。SKY130源Git版本未知，原始及仅LF归一化哈希追溯；原工艺Apache及MIT/BSD/发行组件通知保留。wheel还需要仓库configs/datasets/可信模型/上游资产，不是单wheel包含全PDK和7B。

本机实际依赖锁requirements/product-clean-observed-win-py312.txt；兼容分组demo-py312.txt等，安装下载原始报告在tools。主运行Python3.12/sklearn1.7.2；历史XGB2.1.1和CPU Torch2.2比较复用只读Python3.9环境，记录在环境报告。不要将Py39可选模型pickle盲装进Py312。7B单独target依赖、固定权重、下载哈希、OOM/量化历史及命令见local_model_setup.md；该环境只负责推理，不是重训LLM。

Linux等价路径（本机未实测Linux/WSL部署）：

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements/demo-py312.txt
.venv/bin/python -m pip install -e . --no-deps
.venv/bin/python scripts/fetch_upstream.py
export NGSPICE_EXECUTABLE=/your/path/ngspice
export ANALOGPILOT_PROJECT_ROOT="$PWD"
.venv/bin/python -m analogpilot simulate --no-cache --set I_Ib=0.00003
.venv/bin/python -m streamlit run dashboard/app.py --server.address 127.0.0.1
```

WSL2需要用户已有可用发行版/虚拟磁盘；本机VHDX问题未擅自改系统。Dockerfile和GitHub Actions提供但本机daemon/远程执行NOT_RUN，实测隔离Windows运行时是等价部署证据。无未经授权远程发布。

真实测试：设$env:ANALOGPILOT_REAL_TEST='1'，运行python -m pytest -q --junitxml=experiments/my_tests.xml --basetemp=experiments/my_test_tmp。新输出目录，实际消耗8次SPICE；缺依赖产生skip不等于通过最终验收。断言未降低或删除。可使用api：from analogpilot.agent import run_design；from analogpilot.agent.schemas import DesignIntent；run_design(DesignIntent(budget=8,max_real_calls=10),output='experiments/my_api',reuse_history=False)。

重训已公开数据作复现（不是新独立测试）：python scripts/train_surrogate.py --dataset datasets/v1_0 --models gp --seeds 0 --output-root experiments/my_model_replay。原生读训练256/验证32/80测试并隔离，歧义不回归，固定超参数；不得据这些已解封测试重新选型后再称独立评价。GP256工件experiments/v1_0/surrogate/gp_n256_seed0/model.pkl；默认GP由configs/model_manifest_v1.json哈希保护。未知来源pickle不得加载。

数据生成random/Sobol/LHS和并行支持见scripts/generate_dataset.py --help。v1_data/v1_surrogate/v1_optimization/v1_agent_evaluation_r2脚本是冻结研究协议，现有输出会拒绝覆盖/只读校验，不在交付目录重跑大实验。源码冻结Git、配置、选型/校准哈希和逐次结果保留，可在单独资产副本复现，不覆盖原证据；新的研究需新输出路径、新数据角色、独立测试与预算。

预算运行环境由ANALOGPILOT_CAMPAIGN_DIR指向包含baseline.json的任务专用目录；启动前原子扣费，失败/超时/重试仍计数，断点保留；不要重置旧SQLite或沿用耗尽活动。v1本轮上限2000/24h，开发最多1500以预留500最终验证；当前精确消耗见budget_report.json。ANALOGPILOT_FINAL_EVALUATION=1仅用于真正独立/正式/验收工作。CLI --resume只支持有可靠状态的BO/Sobol，配置/实现变化拒绝恢复；random/GA没有完整重建则明确拒绝。C歧义/B不达标不自动重试，执行D可以明确最多一次重试并计费。

预算/版本/PDK/模型/语料/意图/报告哈希均记录，原始成功和失败run_dir保留本地。Git共享代表原始证据在evidence/v1_0_cases及evidence/final_product_cases；庞大runs和本地7B/tools不全打包，重建下载路径公开。已发表holdout不能重新用作新调参测试。
