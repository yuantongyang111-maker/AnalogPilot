# GP小样本学习曲线

假设：若现有35条可接受训练样本仍明显影响误差，不能把小测试集高R²当作“数据已经充分”的依据。仅复用v3真实数据，使用固定8条验证样本；不评价、不调优11条测试样本。

实验前提交：58b820668e9010d77ddd3af224a679cb6f3fe6ea。冻结configs/learning_curve_frozen.yaml：子集种子200..204，每个种子对35条训练记录生成一个排列，使用嵌套前8/16/24/35条。共20次GP拟合，60秒墙钟上限，无新增SPICE。沿用既有GP与超参数，不重选模型。每个指标的物理RMSE除以**完整训练集**标准差，再对五指标取平均，保证各规模分母相同；模型内部的标准化仅使用本次训练子集。

| 可接受训练点 | 验证平均NRMSE均值 | 子集间样本标准差 |
|---|---:|---:|
| 8 | 0.759863 | 0.209441 |
| 16 | 0.365974 | 0.113740 |
| 24 | 0.223719 | 0.040871 |
| 35 | 0.174459 | 0.000000289 |

![固定验证集的学习曲线](../experiments/learning_curve_v1/learning_curve.png)

35点处每个种子使用同一完整训练集，近零方差来自几乎相同的拟合，**不是**泛化误差的置信区间；五个种子不是五个独立验证集。其余规模同时包含子集选择与GP优化器初始化的差异。保留核优化警告、完整子集设计ID、每指标误差与验证预测。

结论：本次8→35点误差明显下降，尚不能宣称数据饱和；24→35点平均NRMSE约下降22%。也不能从四个小规模点外推500点必然带来何种收益。当前工程MVP继续保留64点pilot范围，不盲目扩大；后续若开展新一轮数值研究，应先冻结较小的增量采样预算与独立验证方案，覆盖歧义边界，而非重复使用当前验证集不断挑选方案。该决定不等于证明35条数据足以工业部署。

运行命令（AnalogPilot目录）：

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
..\tools\python312\python.exe scripts/learning_curve.py
# 绘图复用已有Python3.9/Matplotlib，不重新拟合；该环境需要源码路径
$env:PYTHONPATH="$PWD\src"
F:\anaconda3\envs\new2\python.exe scripts/learning_curve.py --plot-only
```

实际墙钟3.658774s，模型fit耗时和3.623708s，CPU，无GPU/模型API/新SPICE。第一次绘图因该只读旧环境未安装本包而报ModuleNotFoundError，显式设置PYTHONPATH后成功；没有重复拟合。数值拟合为Python3.12、NumPy2.2.6、sklearn1.7.2。

证据：experiments/learning_curve_v1/summary.json与audit.json。源码/config/data哈希、预实验Git提交、20次拟合、选用ID、逐点预测与警告均已保存。资源总账现含50次surrogate拟合（30次既有比较含撤回版本+20次学习曲线）；1777次已知SPICE调用数不变。
