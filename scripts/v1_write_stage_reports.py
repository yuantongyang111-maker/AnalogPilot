"""Read-only scientific reports and progressive acceptance, no new experiments."""
from datetime import datetime
import json
from pathlib import Path
import subprocess

ROOT=Path(__file__).resolve().parents[1];P=ROOT/'experiments/v1_0'
def load(p):return json.loads(Path(p).read_text(encoding='utf-8'))
def write(p,text):Path(p).write_text(text.strip()+'\n',encoding='utf-8')


def main():
    m=load(P/'surrogate/test_evaluation.json');opt=load(P/'optimization/analysis.json');qa=load(ROOT/'datasets/v1_0/qa_final.json')
    modelrows=[]
    for t in m['preselected']['scores']:
        a=m['baseline']['scores'][t];b=m['preselected']['scores'][t]
        modelrows.append(f"| {t} | {a['mae']:.6g} | {b['mae']:.6g} | {b['rmse']:.6g} | {b['r2']:.6f} | {b['median_absolute_error']:.6g} | {b['q95_absolute_error']:.6g} |")
    learning=[]
    for n in [35,64,128,256]:
        line=[]
        for kind in ['gp','xgboost','mlp']:
            rs=[load(P/f'surrogate/{kind}_n{n}_seed{s}/validation.json') for s in range(5)]
            line.append(sum(r['mean_nrmse'] for r in rs)/5)
        learning.append(f"| {n} | {line[0]:.6f} | {line[1]:.6f} | {line[2]:.6f} |")
    write(ROOT/'docs/v1_0_surrogate_report.md','''
# v1.0真实数据扩充及代理模型独立验证

冻结配置configs/v1_0_study_frozen.yaml；数据分配先提交，再产生标签；选型和校准另提交后才运行新测试。旧测试11、旧公开blind及风险test都没有作新选型依据。原生产模型/5%门槛完整保留。

旧35有效训练＋260新Sobol尝试中的首221有效＝256有效训练。39歧义保留。新验证37尝试取首32有效（5歧义）；新校准40尝试取首32有效（8歧义）；新测试80个预先冻结设计：50IID、20按旧GP预测靠近约束边界、10在旧歧义区域附近扰动，最终63有效/17歧义。测试包括C，不把它们静默删掉。全部417新数据尝试有原始网表/OP/AC/日志、种子、时间、版本和哈希；按完整参数签名隔离设计，不因PVT不同重复进入不同集合。原先870种历史签名已排除。

| 有效训练数 | GP验证平均NRMSE | XGBoost | MLP |
|---|---|---|---|
'''+ '\n'.join(learning)+'''

三模型各五初始化，固定既有超参数及五维域；共同32新验证、80新测试。35点15个已拟合基线复用，新增45fits，不把重载记为训练。35点MLP保留历史8验证早停，其学习曲线锚点有这一历史协议差异；64/128/256全部使用相同新32验证。五初始化不是五个独立测试集。主规模128与扩展256三模型的训练/验证/测试完全相同。GP在Python3.12/sklearn1.7.2，树/MLP在既有只读Python3.9环境，CPU运行；版本/警告/训练与单点批量计时均保留。

GP256预先通过5%验证改善及每项约束RMSE≤1.10倍的门槛，选型固定seed0，不取最好的seed。新63有效测试结果如下，单位依次为dB/Hz/degree/mW/V：

| 指标 | GP35 MAE | 研究GP256 MAE | GP256 RMSE | R² | 绝对误差中位数 | Q95 |
|---|---|---|---|---|---|---|
'''+ '\n'.join(modelrows)+f'''

共同原35训练物理标准差归一化的平均测试NRMSE：{m['baseline']['mean_nrmse']:.8f}→{m['preselected']['mean_nrmse']:.8f}。这支持“增加真实有效训练数据降低预测误差”的有限任务证据，不能推广到跨拓扑/PVT。边界子集误差、每个候选全部逐点预测、MAE/RMSE/R²/Q90/Q95、验证与计时在surrogate/test_*.json和各validation.json。

**默认升级NO-GO**：63有效设计中研究GP256仍有{m['preselected']['false_pass_n_valid']}次点预测约束错误放行，原GP35为{m['baseline']['false_pass_n_valid']}；全80尝试分别{m['preselected']['false_pass_n_all']}和{m['baseline']['false_pass_n_all']}次。虽然平均误差明显改善，冻结规则要求有效子群零错放，不能事后改门槛。保留原生产GP35不代表旧模型更准确，而是遵守本轮保守升级政策。新研究模型及加载元数据保留，不能把研究最优冒称生产默认。

联合校准32点、rank32、q={load(P/'surrogate/calibration.json')['q']:.6f}。GP256原联合覆盖{m['interval_evaluation']['raw']['joint_covered_n']}/63→{m['interval_evaluation']['joint_conformal']['joint_covered_n']}/63，区间明显变宽；数值保守通过52→44，不确定5→20，全80保守错放仍16（测量歧义不是回归能识别）。分层覆盖单列，IID子群42/42只是经验结果；边界/歧义扰动非IID，不能附会可交换性保证。预测区间不改变点均值，也不能替代测量检查或优化加速证据。新32校准工件为研究资产，原工具joint_conformal仍保持旧显式实验路径，未静默换成新工件。

单次/32点批量预测耗时及相对SPICE中位耗时保留在各validation.json；推理加速只是预测，不是完整优化加速。训练/在线BO更新/最终复验另计。512点未扩展：当前预算优先保证三规格五种子、独立Agent/PVT/交付，不能看到测试结果再追加训练并复用同一测试。

![学习曲线](figures/v1_0/learning_curve.png)
![独立测试散点](figures/v1_0/surrogate_parity.png)
![联合区间代价](figures/v1_0/uncertainty.png)
''')
    rows=[]
    for r in opt['groups']:
        p=r['conditional_final_power_mw'];mean='N/A' if p is None else f"{p['mean']:.6f} ± {p['std']:.6f}"
        ci='N/A' if p is None else '/'.join(f'{v:.6f}' for v in p['bootstrap_mean_95pct_ci'])
        rows.append(f"| {r['scene']} | {r['spec']} | {r['method']} | {r['successes']}/5 | {mean} | {ci} | {r['target_successes']}/5 | {r['target_restricted_mean_calls']:.1f} |")
    write(ROOT/'docs/v1_0_optimization_report.md','''
# 三规格五种子正式优化与消融

主算法继续为局部有效性状态记忆：标准log cEI加2log p_acc，p_acc由h=0.3的Beta(1,1)平滑邻近有效/拒绝记录估计；数值模型只用测量有效数据，记忆包含C/D等拒绝。未发明标准BO、EI或约束概率。主不足是数值GP看不到缺失/歧义区域，记忆独立改变下一次真实选点。远处p返回0.5、不硬拒绝。新学习风险分类器原NO-GO保留，本轮不在公开测试上重调LR/RF。

依据：[Gardner约束BO](https://proceedings.mlr.press/v32/gardner14.html)、[Gelbart未知约束](https://arxiv.org/abs/1403.5607)、[warm-start原研究](https://arxiv.org/abs/1608.03585)。上游已有GRPO/RGCN/PVT/MCP/历史档案。个人贡献是独立轻量状态机制、严格测量接口和同真实预算的实证，不宣称成功概率加权为原创理论。

三种规格根据旧403个唯一cold历史设计冻结，未读新测试标签：easy80dB/1MHz/PM60..120/offset10mV；medium100dB/1.5MHz/功耗≤0.6mW；hard110dB/2MHz/功耗≤0.35mW，其他约束相同。共同TT/1.8V/27°C、五维域、400ppd、8共同Sobol初始、24搜索＋最多1独立复验。目标功耗分别0.14/0.18/0.25mW，预先冻结。全部方法、五种子100..104都报告。

easy复用原正式四方法500调用；原GA125调用保留附录，不放入本轮最少四方法主表。新增两规格原计划最多1000，实际993（7次无可行候选所以没有可复验设计），不是免费补成第25次搜索。warm medium两方法×五种子×25＝250新调用，共同首64新训练尝试（55ok/9C），离线直接64次，完整训练池260次另计共享成本，不视先验免费。模型、候选池512、记忆参数都未调。

| 场景 | 规格 | 方法 | 真实复验成功 | 条件可行功耗均值±样本std mW | bootstrap均值95%CI | 达到固定目标 | 24调用截断的平均到达成本 |
|---|---|---|---|---|---|---|---|
'''+ '\n'.join(rows)+f'''

失败始终在成功率/目标发现率分母；功耗均值仅有最终真实可行设计的运行，明确标条件统计，不能忽略hard的失败来比较幸存平均值。CI基于五个独立优化种子的5000次bootstrap，不是跨拓扑泛化区间。原始逐种子、Wilson成功率区间、耗时/模型选点/无效调用、目标发现时刻和右删失标志全部在analysis.json。未达到目标保留None，截断成本24是受限统计，不是宣称失败运行24次成功。

状态记忆cold成对胜出{opt['cold_status_paired_wins']}/15，未达冻结11组且成功率不退化的部署门槛，**默认仍为{opt['default_optimizer']}**。中等规格改善较明显；高难规格状态法5/5成功、BO4/5，但条件功耗均值状态法较高，不是统一收益。medium固定目标0.18mW，cold状态法5/5达到，BO2/5；截断平均13.4对20.8次，但这是此配置、五种子且有删失的结果，不是所有任务降低35.6%。warm状态法5/5达到、BO1/5，离线64历史调用不能被抹去。

消融承接：cold BO→cold BO+状态记忆（移除项等于标准BO）；medium相同24预算cold→warm共享64先验；warm BO→warm BO+状态记忆。无学习风险准入，不虚构后续模块增益。warm也不保证总调用少，必须按一次/多次复用的摊销场景分别核算。原GRPO缺公平复现，不能宣称整体优于原始项目。

![功耗与可行发现曲线](figures/v1_0/optimization_curves.png)
![目标发现与删失](figures/v1_0/target_discovery.png)
![历史与状态记忆消融](figures/v1_0/ablation.png)
''')
    pvt=load(P/'final_candidates/summary.json');rr=[]
    for r in pvt['results']:
        rr.append('| '+r['candidate']['spec']+' | '+str(r['candidate']['nominal_metrics']['power_mw'])+' | '+r['dense_reliability']['category']+' | '+str(sum(s=='VERIFIED_FEASIBLE' for s in r['condition_states']))+'/8 | '+r['pvt_state']+' |')
    write(ROOT/'docs/v1_0_pvt_report.md','''
# 8个代表PVT工况与800ppd复核

在任何新PVT标签产生前，按各规格cold最终真实可行功耗最小选定三个候选，冻结plan.json。没有看到角点结果后重新挑好看的设计。条件为原6单独变化＋SS/1.62V/85°C、FF/1.95V/-40°C两个组合；均在已审计器件/测试平台范围内，不是foundry完整签核范围。

每候选先无缓存800ppd名义复核，再由新增verify_pvt工具真实跑完全部8个预声明工况，最后凭真实句柄生成报告；每个9调用，合计27。三候选800ppd均A，但PVT没有一个8/8通过。

| 规格 | 名义功耗mW | 800ppd | 所列工况通过 | 整体状态 |
|---|---|---|---|---|
'''+ '\n'.join(rr)+'''

这证明名义低功耗不等于代表角鲁棒性。C是测量歧义，B是可信测量不满足规格；两者都不能放行。报告逐角参数相同且必须全部存在，任何C使整体约束UNVERIFIABLE。当前GP仍限TT/1.8V/27°C，未预测非名义真实性能。有限工况通过比例不是统计良率，也不是完整角点集合验证。

![真实角点状态](figures/v1_0/pvt_states.png)
''')
    print('Updated scientific stage reports from saved evidence; no fits or SPICE')


if __name__=='__main__':main()
