"""Small authored engineering regression set, not an external RAG benchmark."""
import json
from analogpilot.circuits.registry import PROJECT_ROOT
from analogpilot.rag import KnowledgeIndex

CASES=[
 ('SKY130 电压1.95模型有效范围','knowledge/semiconductor_notes.md'),
 ('多交越相位裕度 ambiguous','docs/dataset_report.md'),
 ('原始项目 GRPO RGCN 输入输出','docs/upstream_analysis.md'),
 ('22 180 nm 历史数据参数配对','docs/upstream_analysis.md'),
 ('单位增益带宽是什么意思','docs/circuit_basics.md'),
 ('偏置电流 I_Ib 减半','docs/reproduction_report.md'),
 ('代理模型 GP XGBoost MLP 测试 MAE','docs/surrogate_report.md'),
 ('95% 置信区间 欠覆盖','docs/surrogate_report.md'),
 ('优化状态记忆 失败条件','docs/algorithm_design.md'),
 ('五种子 2胜2负','docs/optimization_report.md'),
 ('PVT 3/6 统计良率','docs/pvt_report.md'),
 ('WSL VHDX 缺失 Docker','docs/environment.md'),
 ('失败样本保留 分组划分 泄漏','docs/dataset_report.md'),
 ('上游已有 MCP Claude skills','docs/contribution_matrix.md'),
 ('GA Random Sobol 最优功耗','docs/optimization_report.md'),
 ('工作点 OP AC 瞬态','docs/circuit_basics.md')]


def main():
    index=KnowledgeIndex()
    results=[]
    for mode in ('bm25','vector','hybrid'):
        rows=[]
        for query,gold in CASES:
            hits=index.search(query,3,mode)
            rows.append({'query':query,'expected_source':gold,'hit_at_3':any(h['source']==gold for h in hits),
                         'citations':[h['citation'] for h in hits]})
        results.append({'mode':mode,'hit_at_3':sum(r['hit_at_3'] for r in rows)/len(rows),'queries':rows})
    out=PROJECT_ROOT/'experiments/rag_v3'
    out.mkdir(exist_ok=True)
    (out/'retrieval_evaluation.json').write_text(json.dumps({'corpus_chunks':len(index.chunks),
              'query_count':len(CASES),'evaluation_type':'authored local engineering regression, not LLM citation accuracy',
              'results':results},indent=2,ensure_ascii=False), encoding='utf-8')
    (out/'corpus_snapshot.json').write_text(json.dumps(index.chunks,indent=2,ensure_ascii=False), encoding='utf-8')
    print([(r['mode'],r['hit_at_3']) for r in results])


if __name__=='__main__': main()
