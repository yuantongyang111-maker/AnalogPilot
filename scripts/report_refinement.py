"""Report immutable refinement results; never fit a model or run SPICE.

The optional plot branch imports Matplotlib only after loading the saved summary,
so the existing read-only Python 3.9 plotting runtime can be reused.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[1]
EXPERIMENT = ROOT / 'experiments/model_refinement_v1'
TARGETS = ['gain_db', 'ugbw_hz', 'phase_margin_deg', 'power_mw', 'offset_v']
CANDIDATES = ['baseline_gp', 'linear_matern_gp', 'history_gp']
SEEDS = [600, 601, 602, 603, 604]


def load(path):
    return json.loads(path.read_text(encoding='utf-8'))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def table(headers, rows):
    lines = ['| ' + ' | '.join(headers) + ' |', '|' + '|'.join(['---'] * len(headers)) + '|']
    lines += ['| ' + ' | '.join(map(str, row)) + ' |' for row in rows]
    return '\n'.join(lines)


def wilson(successes, n):
    z = 1.959963984540054
    p = successes / n
    den = 1 + z * z / n
    center = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return [max(0., center - half), min(1., center + half)]


def make_summary():
    source_paths = [EXPERIMENT / name for name in
                    ('selection.json', 'calibration.json', 'evaluation.json',
                     'calibration/summary.json', 'blind/summary.json', 'historical_training_rows.json')]
    selection, calibration, evaluation, calibration_data, blind_data, history = map(load, source_paths)
    assert evaluation['status'] == 'complete_once_only' and evaluation['input_hashes_verified']
    assert selection['selected_before_new_labels'] == evaluation['selected_before_new_labels'] == 'baseline_gp'
    observed = {(r['candidate'], r['seed']) for r in evaluation['results']}
    expected = {(c, s) for c in CANDIDATES for s in SEEDS}
    assert observed == expected and len(evaluation['results']) == 15
    assert calibration_data['attempts'] == blind_data['attempts'] == 32
    assert calibration_data['status_counts'] == {'ok': 28, 'ambiguous': 4}
    assert blind_data['status_counts'] == {'ok': 23, 'ambiguous': 9}
    rows = []
    for result in evaluation['results']:
        path = EXPERIMENT / f"{result['candidate']}_seed{result['seed']}/report.json"
        report = load(path)
        source_paths.append(path)
        assert result['blind_ok_n'] == 23 and report['validation_n'] == 8
        rows.append({'candidate': result['candidate'], 'seed': result['seed'],
                     'train_n': report['train_n'], 'fit_s': report['fit_s'],
                     'validation_nrmse': report['validation_mean_nrmse'],
                     'validation_rmse': report['validation_rmse'],
                     'blind_nrmse': result['mean_nrmse'],
                     'blind_rmse': {t: result['scores'][t]['rmse'] for t in TARGETS},
                     'point_false_pass_n_ok': result['point_false_pass_n'],
                     'numeric_false_pass_n_full': result['full_population_numeric_false_pass_n'],
                     'raw_joint_covered_n': result['intervals']['raw']['joint_covered_n'],
                     'conformal_joint_covered_n': result['intervals']['joint_conformal']['joint_covered_n']})
    aggregates = {}
    for candidate in CANDIDATES:
        selected = [r for r in rows if r['candidate'] == candidate]
        aggregates[candidate] = {
            'train_n': selected[0]['train_n'],
            'validation_mean_nrmse': mean(r['validation_nrmse'] for r in selected),
            'blind_mean_nrmse': mean(r['blind_nrmse'] for r in selected),
            'validation_rmse': {t: mean(r['validation_rmse'][t] for r in selected) for t in TARGETS},
            'blind_rmse': {t: mean(r['blind_rmse'][t] for r in selected) for t in TARGETS}}
    primary = next(r for r in evaluation['results'] if r['candidate'] == 'baseline_gp' and r['seed'] == 600)
    history_primary = next(r for r in evaluation['results'] if r['candidate'] == 'history_gp' and r['seed'] == 600)
    primary_calibration = next(r for r in calibration['results'] if r['candidate'] == 'baseline_gp' and r['seed'] == 600)
    raw = primary['intervals']['raw']
    calibrated = primary['intervals']['joint_conformal']
    pm_errors = [abs(a[2] - b[2]) for a, b in zip(history_primary['true'], history_primary['predicted'])]
    worst = max(range(len(pm_errors)), key=pm_errors.__getitem__)
    assert primary_calibration['rank'] == 28 and primary_calibration['q'] == max(primary_calibration['scores'])
    assert len(history) == 128
    return {
        'generated_utc': datetime.now(timezone.utc).isoformat(),
        'generator': 'Read-only saved-result reporting, no fitting or simulation',
        'source_sha256': {p.relative_to(ROOT).as_posix(): digest(p) for p in source_paths},
        'frozen_fit_commit': '72da2b1', 'calibration_freeze_commit': '8970036',
        'selected_before_new_labels': evaluation['selected_before_new_labels'],
        'promotion_checks': evaluation['promotion_checks'],
        'passes_research_promotion_gate': evaluation['passes_research_promotion_gate'],
        'promote_default': evaluation['promote_default'], 'per_seed': rows, 'aggregate': aggregates,
        'calibration': {k: primary_calibration[k] for k in ('calibration_n', 'rank', 'q', 'finite')},
        'primary': {
            'seed': 600, 'blind_ok_n': 23, 'raw': raw, 'joint_conformal': calibrated,
            'width_ratio': calibrated['mean_normalized_width'] / raw['mean_normalized_width'],
            'joint_coverage_wilson_95': wilson(calibrated['joint_covered_n'], 23),
            'point_predicted_pass_n_ok': primary['point_predicted_pass_n'],
            'point_false_pass_n_ok': primary['point_false_pass_n'],
            'numeric_predicted_pass_n_all_attempts': primary['numeric_predicted_pass_n_all_attempts'],
            'full_population_numeric_false_pass_n': primary['full_population_numeric_false_pass_n'],
            'non_ok_predicted_numeric_pass_n': primary['non_ok_predicted_numeric_pass_n']},
        'history_pm': {
            'baseline_primary_rmse_deg': primary['scores']['phase_margin_deg']['rmse'],
            'history_primary_rmse_deg': history_primary['scores']['phase_margin_deg']['rmse'],
            'primary_rmse_ratio_to_baseline': history_primary['scores']['phase_margin_deg']['rmse'] / primary['scores']['phase_margin_deg']['rmse'],
            'worst_blind_design_id': history_primary['blind_ids'][worst],
            'worst_true_deg': history_primary['true'][worst][2],
            'worst_predicted_deg': history_primary['predicted'][worst][2],
            'worst_absolute_error_deg': pm_errors[worst]},
        'costs': {
            'shared_prior_acquisition_calls': {'pilot_v3': 64, 'cold_v3': 625, 'total': 689},
            'historical_training_rows_selected': len(history),
            'new_spice_calls_including_failures': 64,
            'calibration_status': calibration_data['status_counts'], 'blind_status': blind_data['status_counts'],
            'fit_calls': selection['fit_count'], 'fit_s_sum': selection['fit_s_sum'],
            'fit_stage_wall_s': selection['wall_s'],
            'calibration_simulation_wall_s': calibration_data['wall_s'],
            'blind_simulation_wall_s': blind_data['wall_s'],
            'simulation_elapsed_sum_s': calibration_data['sum_simulation_s'] + blind_data['sum_simulation_s'],
            'interval_calibration_compute_s': None,
            'timing_note': 'Calibration-wrapper computation was not separately instrumented; null means unknown, not zero. Simulation wall used four workers; elapsed sums are not CPU time.'},
        'scope': 'One fresh calibration and blind split, five model initializations; not five independent test datasets. Coverage conditional on ok randomized designs, not adaptive optimization or PVT.'}


def render(summary):
    primary, calibration = summary['primary'], summary['calibration']
    raw, calibrated = primary['raw'], primary['joint_conformal']
    aggregate, costs = summary['aggregate'], summary['costs']
    lines = ['# 代理模型后续优化与联合区间校准报告', '',
        '该报告由 scripts/report_refinement.py 只读生成；不训练模型、不调用SPICE、不改实验标签。冻结结果和负结果全部保留。', '',
        '## 实验与选型边界', '',
        '固定 single_condition_v3_400ppd、SMC五变量、TT/1.8V/27°C。比较baseline GP、线性核加Matérn GP、复用128条历史的GP；每候选5个初始化600..604，共15次拟合。旧训练35点、验证8点用于预先冻结的选型；旧11点测试没有重新预测。', '',
        '五个初始化共用同一8点验证集及同一23点盲测ok子集，**不是五个独立测试数据集**。新校准和盲测分别预先随机采样32次，校准28ok/4ambiguous、盲测23ok/9ambiguous；64次新SPICE包含全部失败，没有追加点数凑覆盖。', '',
        '拟合代码/规则冻结提交72da2b1；校准阈值在新盲测标签产生前冻结于8970036。实际selection源版本详见selection.json。主seed固定600，不能从5次初始化挑最好者。', '',
        '候选必须在验证平均NRMSE上至少改善5%，并且每项约束指标RMSE不超过基线1.10倍。线性加Matérn平均改善约4.72%，未达5%门槛；history GP的PM退化超过门槛，因此在新标签出现前保留baseline。不可在看过blind之后改选history或更换seed。', '',
        table(['候选', '训练ok点', '5初始化验证平均NRMSE', '5初始化blind平均NRMSE'],
              [[c, aggregate[c]['train_n'], f"{aggregate[c]['validation_mean_nrmse']:.8f}",
                f"{aggregate[c]['blind_mean_nrmse']:.8f}"] for c in CANDIDATES]), '',
        table(['候选', 'seed', '验证NRMSE', 'blind NRMSE', 'blind原区间联合覆盖', 'blind校准联合覆盖'],
              [[r['candidate'], r['seed'], f"{r['validation_nrmse']:.8f}", f"{r['blind_nrmse']:.8f}",
                f"{r['raw_joint_covered_n']}/23", f"{r['conformal_joint_covered_n']}/23"] for r in summary['per_seed']]), '',
        'NRMSE使用冻结的原训练集各目标物理标准差作为共同分母，五指标平均；不因history训练规模不同改变比较分母。', '',
        '## History GP的逐目标利弊', '',
        table(['指标', 'baseline验证RMSE均值', 'history验证RMSE均值', 'baseline盲测RMSE均值', 'history盲测RMSE均值'],
              [[t, f"{aggregate['baseline_gp']['validation_rmse'][t]:.8g}", f"{aggregate['history_gp']['validation_rmse'][t]:.8g}",
                f"{aggregate['baseline_gp']['blind_rmse'][t]:.8g}", f"{aggregate['history_gp']['blind_rmse'][t]:.8g}"] for t in TARGETS]), '',
        '单位依次为dB、Hz、degree、mW、V。历史复用改善若干指标，不能只展示功耗/增益的有利数字而忽略PM。', '',
        f"主seed600的PM盲测RMSE：baseline {summary['history_pm']['baseline_primary_rmse_deg']:.6g}deg，history {summary['history_pm']['history_primary_rmse_deg']:.6g}deg；primary比值{summary['history_pm']['primary_rmse_ratio_to_baseline']:.3f}倍。history最差盲测PM绝对误差{summary['history_pm']['worst_absolute_error_deg']:.6g}deg，真实{summary['history_pm']['worst_true_deg']:.6g}deg、预测{summary['history_pm']['worst_predicted_deg']:.6g}deg，设计ID `{summary['history_pm']['worst_blind_design_id']}`。未针对该点重新调参。", '',
        '## 预选baseline主seed600：联合覆盖与宽度代价', '',
        '原始GP输出是每个指标各自标称95%的区间，不能把其拼接称为五指标联合95%。联合事件要求一个设计的五个真值同时落入各自区间。', '',
        table(['指标/口径', '原始逐指标GP区间', '联合conformal区间'], [
            ['gain覆盖', f"{raw['marginal_covered_n']['gain_db']}/23", f"{calibrated['marginal_covered_n']['gain_db']}/23"],
            ['UGBW覆盖', f"{raw['marginal_covered_n']['ugbw_hz']}/23", f"{calibrated['marginal_covered_n']['ugbw_hz']}/23"],
            ['PM覆盖', f"{raw['marginal_covered_n']['phase_margin_deg']}/23", f"{calibrated['marginal_covered_n']['phase_margin_deg']}/23"],
            ['power覆盖', f"{raw['marginal_covered_n']['power_mw']}/23", f"{calibrated['marginal_covered_n']['power_mw']}/23"],
            ['offset覆盖', f"{raw['marginal_covered_n']['offset_v']}/23", f"{calibrated['marginal_covered_n']['offset_v']}/23"],
            ['五指标同时覆盖', f"{raw['joint_covered_n']}/23", f"{calibrated['joint_covered_n']}/23"],
            ['平均归一化宽度', f"{raw['mean_normalized_width']:.8f}", f"{calibrated['mean_normalized_width']:.8f}"],
            ['平均归一化逐目标区间评分', f"{raw['mean_normalized_interval_score']:.8f}", f"{calibrated['mean_normalized_interval_score']:.8f}"],
            ['保守数值放行数（仅ok子群）', raw['conservative_numeric_pass_n'], calibrated['conservative_numeric_pass_n']],
            ['上述放行中的错误数', raw['conservative_false_pass_n'], calibrated['conservative_false_pass_n']]]), '',
        f"联合经验覆盖12/23（52.2%）→23/23，平均归一化宽度扩大{primary['width_ratio']:.3f}倍，**点预测没有改变**。逐目标区间评分越低越好，此处反而变差；该评分的逐指标95%目标与联合95%目标也不是完全相同操作目标，所以不以一个指标宣称整体质量胜出。", '',
        table(['指标', '原始平均宽度', '联合校准平均宽度'],
              [[t, f"{raw['mean_width'][t]:.8g}", f"{calibrated['mean_width'][t]:.8g}"] for t in TARGETS]), '',
        f"23/23只是本次有限盲测的经验结果。按23个独立Bernoulli覆盖事件计算的Wilson双侧95%区间约为[{primary['joint_coverage_wilson_95'][0]:.3f}, {primary['joint_coverage_wilson_95'][1]:.3f}]，并不证实真实覆盖已达95%，更不是100%保证。", '',
        '## 有限样本与使用限制', '',
        f"分数取五个标准化目标残差除GP标准差的最大值，标准差下限1e-6。m={calibration['calibration_n']}，alpha=.05，k=ceil((m+1)*(1-alpha))={calibration['rank']}，q={calibration['q']:.8f}，即28个校准分数中的最大值。最大分数决定阈值是小样本的保守代价，不得事后删除它缩窄区间。若只有8校准点，k=9>8，正确阈值是无穷而非夹紧到最大有限值。", '',
        '覆盖含义限定于与校准数据同分布、可交换的随机设计ok子群，并对校准随机性取边际意义；不是任意固定x、任意固定校准集、主动BO最优设计、不同PVT的条件95%保证。多个目标采用max分数以校准联合事件，不把5个单独95%承诺相乘或拼成联合95%。当前有限样本证据不支持跳过SPICE。', '',
        f"盲测全部32次尝试中，主baseline点预测数值放行{primary['numeric_predicted_pass_n_all_attempts']}个，实际错误{primary['full_population_numeric_false_pass_n']}个，其中{primary['non_ok_predicted_numeric_pass_n']}个来自非ok设计。只看23ok子群是14个点预测放行、1个错放；联合区间保守规则降至11个、0错放，不能据此写全32次零错放，也不能把这当成失败设计分类器。", '',
        '## 决策、成本与可复现记录', '',
        'research promotion gate未通过，默认模型不替换。不能以新盲测挑候选，不能将校准覆盖改善写成点预测准确率提升、优化加速或原创conformal理论。本轮保留可选校准能力与负结果，不继续增加样本/调整阈值直到结果变好。', '',
        f"历史共享先验至少64次pilot v3重验＋625次cold v3真实调用，共689次。history训练额外选128条ok记录，来自这625次，而非免费新数据；其总训练163条。该共享成本不是128次简单相加，也不把已见旧测试/验证行混入训练。本轮新仿真64次（含13个ambiguous），新增拟合{costs['fit_calls']}次，fit_s总和{costs['fit_s_sum']:.6f}秒，fit阶段墙钟{costs['fit_stage_wall_s']:.6f}秒。", '',
        f"校准数据仿真墙钟{costs['calibration_simulation_wall_s']:.6f}秒，blind数据仿真墙钟{costs['blind_simulation_wall_s']:.6f}秒（4worker）；各SPICE调用耗时之和{costs['simulation_elapsed_sum_s']:.6f}秒，不是CPU时间。计算校准阈值/写wrapper耗时未单独计时，记为null，不伪造0或完整端到端加速。无GPU训练/付费API。", '',
        '原始证据：experiments/model_refinement_v1下selection.json、calibration.json、evaluation.json、各seed report、calibration/blind records和原始runs。report_summary.json只由这些结果聚合并保存输入SHA256，不改动原件。', '',
        '```powershell', '..\\tools\\python312\\python.exe scripts/report_refinement.py',
        'F:\\anaconda3\\envs\\new2\\python.exe scripts/report_refinement.py --plot-only', '```', '',
        '![联合经验覆盖与区间宽度代价](figures/model_refinement.png)', '',
        '## 方法来源', '',
        'GP核/边际似然与噪声设置参照[sklearn 1.7 GP官方文档](https://scikit-learn.org/1.7/modules/gaussian_process.html)，线性核参照[DotProduct官方文档](https://scikit-learn.org/1.7/modules/generated/sklearn.gaussian_process.kernels.DotProduct.html)。这些是成熟方法，本项目贡献为受控实验、真实资产追踪及适用边界验证。', '',
        'Split conformal与局部缩放回归区间参照[Lei等原始论文](https://arxiv.org/html/1604.04173v2)；标准差分数的校准说明见[Angelopoulos与Bates，2.3节](https://arxiv.org/html/2107.07511v6#S2.SS3)。有限样本秩、联合max分数与可交换假设不能省略。']
    return '\n'.join(lines) + '\n'


def plot(summary):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    primary = summary['primary']
    raw, calibrated = primary['raw'], primary['joint_conformal']
    labels = ['Per-target GP\n(no joint 95% claim)', 'Joint conformal\n(nominal joint 95%)']
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.7))
    covered = [raw['joint_covered_n'], calibrated['joint_covered_n']]
    bars = axes[0].bar(labels, covered, color=['#7c9bb0', '#4d8670'])
    axes[0].set(ylabel='All five targets covered / 23 blind ok designs', ylim=(0, 26), title='Observed joint coverage')
    for bar, value in zip(bars, covered):
        axes[0].text(bar.get_x() + bar.get_width()/2, value + .4, f'{value}/23', ha='center')
    widths = [raw['mean_normalized_width'], calibrated['mean_normalized_width']]
    bars = axes[1].bar(labels, widths, color=['#7c9bb0', '#4d8670'])
    axes[1].set(ylabel='Mean width / original training target std', ylim=(0, 1.12), title='Wider intervals: point predictions unchanged')
    for bar, value in zip(bars, widths):
        axes[1].text(bar.get_x() + bar.get_width()/2, value + .02, f'{value:.3f}', ha='center')
    for axis in axes:
        axis.spines['top'].set_visible(False)
        axis.spines['right'].set_visible(False)
        axis.grid(axis='y', alpha=.2)
        axis.set_axisbelow(True)
    fig.suptitle('Frozen baseline GP, seed 600; one blind split, not a population guarantee', fontsize=11)
    fig.text(.5, .015, 'Raw intervals target marginal coverage; calibrated intervals target joint coverage. Widths are not free.',
             ha='center', fontsize=9)
    fig.tight_layout(rect=(0, .055, 1, .94))
    fig.savefig(ROOT / 'docs/figures/model_refinement.png', dpi=170)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plot-only', action='store_true')
    args = parser.parse_args()
    summary_path = EXPERIMENT / 'report_summary.json'
    if args.plot_only:
        plot(load(summary_path))
        print('Plotted saved summary; no training/SPICE.')
        return
    summary = make_summary()
    summary_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding='utf-8')
    (ROOT / 'docs/model_refinement_report.md').write_text(render(summary), encoding='utf-8')
    print(json.dumps({'results_read': len(summary['per_seed']), 'primary_seed': summary['primary']['seed'],
          'new_spice_calls_reported': summary['costs']['new_spice_calls_including_failures'],
          'raw_joint_covered': summary['primary']['raw']['joint_covered_n'],
          'calibrated_joint_covered': summary['primary']['joint_conformal']['joint_covered_n'],
          'width_ratio': summary['primary']['width_ratio'], 'default_promoted': summary['promote_default']}, indent=2))


if __name__ == '__main__':
    main()
