# 联合校准预测 API（实验选项）

默认界面与 `predict_performance` 仍使用原GP。新选项只改变实验性区间接口，不替代真实仿真、失败识别或PVT验证。研究结果与代价见 [model_refinement_report](model_refinement_report.md)。

在本项目已配置的Python3.12环境运行：

```python
import json
from pathlib import Path
from analogpilot.agent.schemas import DesignIntent
from analogpilot.agent.tools import ToolExecutor

# 读取一组已知参数；也可给合法的五变量参数，其余使用初值。
params = json.loads(Path('evidence/bo_status_best_400ppd/result.json')
                    .read_text(encoding='utf-8'))['params']
executor = ToolExecutor(DesignIntent())  # 每次自动建立独立输出目录
prediction = executor.execute('predict_performance', {
    'params': params,
    'interval_mode': 'joint_conformal',
})
print(json.dumps(prediction, ensure_ascii=False, indent=2))
```

输出的 `interval95_low/high` 在此模式下为五项指标联合校准区间；`calibration` 给出方法、alpha、目标、28条校准记录、rank28、q、标准差下限、模型及校准数据哈希。`verified_by_spice=False`：它不能生成验证句柄或直接发布设计报告。

不传 `interval_mode` 或传 `raw` 保持原默认行为。实验选项加载预冻结 `baseline_gp_seed600`，原默认是历史 `gp_seed0`；区间校准不改变同一seed基础模型的均值，两seed优化初始化可能有微小差异，不能声称两模式均值逐bit相同。默认点预测未换成失败候选。

仅允许当前SMC五维域和TT/1.8V/27°C；修改其余固定参数或PVT会拒绝。工件哈希不符、没有完成独立评价或校准样本不足以产生有限区间也会拒绝。代码没有安装任何新依赖、训练大模型或调用付费API。

本次校准在23个独立盲测ok设计上联合命中23个，区间宽度约为原来的3.95倍；这不是总体100%覆盖。全32个候选仍有9个实际为ambiguous，而性能回归不是无效设计分类器。对BO主动挑选的点也不承诺相同覆盖保证。发布性能仍须 `verify_design` 后使用真实句柄 `generate_report`。
