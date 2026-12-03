"""Build current reports from saved v3 results; retain withdrawn reports as history."""
from datetime import datetime,timezone,timedelta
import json
from pathlib import Path
import shutil

from analogpilot.circuits.registry import PROJECT_ROOT


def load(path): return json.loads((PROJECT_ROOT/path).read_text(encoding='utf-8'))
def write(path,text): (PROJECT_ROOT/path).write_text(text,encoding='utf-8')
def table(headers,rows):
    return '\n'.join(['| '+' | '.join(headers)+' |','|'+'|'.join(['---']*len(headers))+'|']+
                     ['| '+' | '.join(map(str,row))+' |' for row in rows])


def main():
    archive=PROJECT_ROOT/'docs/archive'
    archive.mkdir(exist_ok=True)
    for name in ('dataset_report','surrogate_report','optimization_report','pvt_report'):
        source=PROJECT_ROOT/f'docs/{name}.md'
        target=archive/f'{name}_v2.md'
        if source.exists() and not target.exists(): shutil.copy2(source,target)
    qa=load('datasets/pilot64_mvp_v3/qa.json')
    data=load('datasets/pilot64_mvp_v3/summary.json')
    cold=load('experiments/optimization/cold_v3/analysis.json')
    warm=load('experiments/optimization/warm_v3/analysis.json')
    pvt=load('experiments/pvt_v3/summary.json')
    audit=load('experiments/final_audit_v3/audit.json')
    models={kind:load(f'experiments/surrogate_v3/{kind}_seed0/report.json') for kind in ('gp','xgboost','mlp')}
    workflows=load('experiments/workflow_evaluation_v3/evaluation.json')
    timestamp=datetime.now(timezone(timedelta(hours=8))).isoformat()
    marker=f'当前有效协议：single_condition_v3_400ppd；生成时间：{timestamp}。旧v2结果保存在docs/archive，不作为当前成果。\n\n'
    write('docs/dataset_report.md','# 真实数据与测量质量报告\n\n'+marker+f'''
两轮原始采样共128个设计点：全23维宽域64点、声明的五维子空间64点。随后对第二轮同64个参数做400点/dec重验，新增独立设计数为0，数据仿真调用累计192次。不同域/协议不无标记合并。

最终审计发现40点/dec会漏检优化边界附近的多交越，撤回原0.121835mW接受性结论。400点重验令一条旧accepted标签变为ambiguous；当前{qa['successful']}条ok、{qa['failed']}条ambiguous，失败及曲线全部保留。

分组划分 train/validation/test =35/8/11个可接受标签，按完整参数ID分组，组间无交集。回归只在ok子集上训练，覆盖率54/64，测试集恰无ambiguous，不能据此评价失败识别泛化。

活动变量：W_M8、M_M11、M_M23、I_Ib、M_C0；其余18项仍记录但固定。字段含完整参数、PVT、指标、状态、种子、PDK/拓扑/代码哈希、命令、耗时和日志目录。
模型输入输出单位与测量定义见circuit_basics和reproduction_report。多交越只表示当前判据下需额外分析，不等于已证明物理失稳。

新重验墙钟{data['wall_s']:.3f}s（4workers），调用耗时和{data['simulation_sum_s']:.3f}s。数据SHA-256：`{data['records_sha256']}`。
GO：仅该五维域的小样本模型/优化；未扩大至500点，未做跨拓扑/PVT代理迁移。有限频率网格不是完整稳定性签核。

真实命令：`python scripts/revalidate_dataset.py`，`python scripts/qa_dataset.py --dataset datasets/pilot64_mvp_v3`。
''')
    metric_rows=[]
    for index,key in enumerate(models['gp']['targets']):
        values=models['gp']['scores'][key]
        metric_rows.append([key,f"{values['mae']:.6g}",f"{values['rmse']:.6g}",f"{values['r2']:.5f}",
                            f"{models['xgboost']['scores'][key]['mae']:.6g}",f"{models['mlp']['scores'][key]['mae']:.6g}"])
    write('docs/surrogate_report.md','# 当前代理模型报告\n\n'+marker+
      '54条可接受样本，35/8/11固定分组划分；每种模型初始化种子0..4。五个初始化不是五个独立测试集。验证集选择GP，没有测试集调参。\n\n'+
      table(['指标（物理单位见名称）','GP MAE','GP RMSE','GP R²','XGBoost MAE','MLP MAE'],metric_rows)+
      '\n\n表为seed0，完整15次结果/逐点预测/模型在experiments/surrogate_v3。输入按预定义域缩放；带宽、功耗log10；目标标准化只用训练集。独立Matérn GP、每目标XGBoost和共享两层32单元SiLU MLP。\n\n'+
      table(['模型','验证平均NRMSE（seed0）','训练秒','单点预测ms','预测放行中的错放'],[[kind,
        f"{r['validation_mean_nrmse']:.4f}",f"{r['fit_s']:.4f}",f"{r['single_prediction_s']*1000:.4f}",
        f"{r['false_pass_n']}/{r['predicted_feasible_n']}"] for kind,r in models.items()])+
      '\n\n速度为预热后200次平均，实验仿真中位耗时来自4worker批处理。推理比值不代表端到端优化加速。GP标称95%区间覆盖率：'+
      str(models['gp']['nominal_95_interval_coverage'])+
      '，明显欠覆盖；核边界警告保留。35条训练样本与11条测试样本不足以宣称稳健泛化。\n\n'+
      'GP在独立Python3.12/sklearn1.7.2中训练；树/MLP只读复用Python3.9.19、XGBoost2.1.1、Torch2.2.0的CPU路径。每个结果记录运行版本，不假定pickle跨版本通用。\n')
    rows=[[r['method'],f"{r['mean_best_power_mw']:.6f} ± {r['std_best_power_mw']:.6f}",
           f"{r['median_best_power_mw']:.6f}",f"{r['mean_rejected']:.1f}",f"{r['mean_wall_s']:.3f}",
           f"{r['verified_successes']}/5"] for r in cold['methods']]
    paired=[[r['seed'],f"{r['bo_power_mw']:.6f}",f"{r['status_power_mw']:.6f}",
             f"{100*r['relative_power_reduction']:+.2f}%",r['rejected_reduction']] for r in cold['paired_status_vs_standard']]
    write('docs/optimization_report.md','# 当前真实约束优化评价\n\n'+marker+
      '测量纠正后的重新冻结比较。算法超参数未调：同5维域、spec_v1、种子100..104、共享前8个Sobol点；每组24次真实搜索+1次新复验。共625次，所有最终复验新run_id且与所选设计匹配。\n\n'+
      table(['方法','最优功耗均值±样本标准差 mW','中位数mW','平均拒绝/24','平均运行秒','最终通过'],rows)+
      '\n\n'+table(['seed','标准BO mW','状态记忆 mW','相对改善','少拒绝数'],paired)+
      f'\n\n全部比较墙钟{cold["benchmark_wall_s"]:.3f}s，4个运行并发。状态记忆三胜两负，平均值受标准BO两个停滞案例显著影响，不是普遍/统计显著收益结论。拒绝样本利用在本配置有工程价值，但固定调用数相同，未证明达到同一功耗目标所需次数减少。到首次数值可行点仍同为[4,1,1,2,1]，受共同初始化决定。\n\n'+
      '标准BO是已有约束EI；状态记忆来自已知可行性建模思路的轻量适配，独立实现不等于理论原创。去掉该项的标准BO就是成对主消融。GRPO缺torch_geometric未纳入，不造分数。\n\n'+
      '历史复用另列：两方法同获64条v3历史（含10条拒绝），新预算16+1，五种子共170新调用。\n\n'+
      table(['warm方法','均值mW','平均拒绝/16','平均运行秒'],[[r['method'],f"{r['mean_best_power_mw']:.6f}",
        f"{r['mean_rejected']:.1f}",f"{r['mean_wall_s']:.3f}"] for r in warm['methods']])+
      '\n\nwarm状态记忆四胜一负。每次若独自承担历史采集为64+17=81次；整个对照共享历史为64+170=234次。历史已有满足数值规格的点，首次可行新搜索成本为0，最终新复验仍要计费。与cold的预算和先验不同，不能直接把较短在线时间称整体加速。\n\n'+
      '旧v2的625次及两次17点pilot成本不删除；其0.121835mW接受性已撤回。新标准BO最佳0.126834901mW、状态记忆最佳0.125728255mW均通过额外800点/dec复验。当前仍是有限网格下的名义可行，不是制造/全PVT签核。\n')
    write('docs/pvt_report.md','# 当前代表性PVT验证\n\n'+marker+
      table(['设计','通过代表工况','说明'],[[name,f"{value['passed_corners']}/{value['tested_corners']}",
              '有限角点，非统计良率'] for name,value in pvt['designs'].items()])+
      '\n\n工况预先冻结为TT/1.8V/27°C、TT/1.62V/27°C、TT/1.95V/27°C、TT/1.8V/85°C、SS/1.8V/27°C、FF/1.8V/27°C。18次真实调用，所有状态与逐项约束在experiments/pvt_v3。\n\n'+
      '省电的名义最佳没有全角通过，不标为鲁棒可行。1.95V依据SKY130官方01v8模型有效范围；上游1.98V未直接照搬。参考Ib30的6/6也不是统计良率。没有开展LDO、全角主动优化或跨拓扑迁移。\n')
    workflow_rows=[[r['case'],r['reuse_history'],r['status'],r['real_calls'],f"{r['metrics']['power_mw']:.6f}"] for r in workflows['results']]
    write('docs/agent_report.md','# 工具、检索与离线工作流报告\n\n'+marker+
      '9种Pydantic工具、参数拒绝、执行事件与真实调用预算已实现。报告仅接受当前服务端verify_design保存的句柄；预测与模型自由文本不能成为真实指标。历史只接收v3/400ppd、相同电路/工况的本地SPICE记录，旧22/180nm和撤回v2数据不进入当前复用。\n\n'+
      table(['自编规格case','结构化历史复用','状态','本次真实调用','功耗mW'],workflow_rows)+
      '\n\n四类规格各一次，是功能回归，不是正式多种子Agent泛化实验。无历史路径12次搜索+优化器复验+报告前复验=14；历史路径1次新复验，历史采集625+64次不是免费。文档检索在确定性路径不参与数值选点，不能据此证明RAG提升任务成功率。\n\n'+
      '脚本化控制器测试实际完成检索→verify→report协议，使用真实SPICE但不是真实LLM，Token=None。首次遇Windows GBK编码错误；完整结果已从事件恢复并改为UTF-8，未重跑61次实验。Streamlit AppTest初始及点击后均无异常，实际完成1次新的SPICE复验。\n\n'+
      'BM25、字符n-gram稀疏TF-IDF余弦、RRF混合均有实现；不是预训练语义embedding。自编16题回归需按保存语料快照解释，不当作外部半导体检索基准。\n\n'+
      '|真实LLM模式|状态|\n|---|---|\n|普通Agent|未运行，无模型端点|\n|Agent+RAG|未运行|\n|Agent+RAG+结构化历史|未运行|\n\n'+
      '未配置/调用付费API。可选兼容Function Calling客户端已写，但服务兼容性、真实LLM解析/工具准确率/引用/Token均未评价。上游已有MCP/skills，这里不是重新宣称接API为算法创新。\n')
    best=audit['results'][1]['refined']
    write('docs/technical_report.md','# AnalogPilot技术报告\n\n'+marker+
      '项目形成真实SPICE→数据质量→监督代理→预算优化→真实复验→工具/RAG/本地演示的可运行闭环。当前主线是可信工程与有限预算实验，未宣称全流程工业签核或已完成真实LLM评价。\n\n'+
      f'上游固定SHA10093e3496ef2c7d06494d91d131b0cc5de6c25b，源码/模型原样保留。主任务SMC、五个活动变量、54条当前可接受标签、35/8/11划分；3模型×5初始化，cold5方法×5种子625次，warm2方法×5种子170次。\n\n'+
      table(['当前最佳名义SPICE指标','值'],[[key,f'{value:.9g}'] for key,value in best['metrics'].items()])+
      '\n\n该设计经400→800点/dec再次审计，状态一致；PVT仅3/6。原40点网格的0.1218mW结果已撤回，修正过程与全部旧成本保留，这是数据质量贡献而非调参挑结果。\n\n'+
      '个人贡献三线：严格真实数据与小样本代理；利用拒绝状态的预算选点实现/公平实验；可追踪工具与混合检索/结构化历史工作流。GP、约束BO、Function Calling与上游GRPO/PVT本身均不作为原创理论。\n\n'+
      '详细依据：dataset_report、surrogate_report、optimization_report、pvt_report、agent_report；图见figures，架构与算法流程见architecture。简历与36题问答必须使用当前协议，禁止引用撤回结论。\n\n'+
      '限制：单拓扑五维、一个小测试划分、GP区间欠覆盖、有限网格与代表角、收益未在更多任务证实、无真实LLM评价；Docker/远程GitHub Actions仅提供配置，现有Docker daemon不可用，未宣称构建/远程CI通过。\n')
    print('Generated current v3 reports; archived withdrawn v2 reports')


if __name__=='__main__': main()
