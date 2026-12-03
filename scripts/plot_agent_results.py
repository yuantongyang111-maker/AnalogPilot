"""Scientific figure from complete, audited real local-agent results only."""
import json
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT=Path(__file__).resolve().parents[1]


def main():
    data=json.loads((ROOT/'experiments/local_agent_evaluation_v1/analysis.json').read_text(encoding='utf-8'))
    modes=['deterministic','plain','rag','rag_history']
    labels=['Workflow\n+ history','Agent','Agent\n+ RAG','Agent + RAG\n+ history']
    values=[data['by_mode'][m] for m in modes]
    fig,axes=plt.subplots(1,3,figsize=(12,4))
    axes[0].bar(labels,[v['verified_feasible_reports'] for v in values],color=['#446b84','#709ab4','#9c8465','#65856d'])
    axes[0].set(ylabel='Fresh verified reports / 20 tasks',ylim=(0,21),title='Task completion')
    axes[1].bar(labels,[v['real_calls_all_attempts']/v['tasks'] for v in values],color='#709ab4')
    axes[1].set(ylabel='New SPICE calls / attempted task',title='Includes incomplete tasks')
    axes[2].bar(labels,[v['mean_wall_s'] for v in values],color='#9c8465')
    axes[2].set(ylabel='Mean task wall time [s]',title='Shared startup separate')
    for ax in axes:
        ax.spines['top'].set_visible(False)
        ax.spines['right'].set_visible(False)
        ax.grid(axis='y',alpha=.2)
        ax.set_axisbelow(True)
    fig.suptitle('4 authored specifications x 5 optimizer seeds; fixed NF4 model and budgets')
    fig.tight_layout()
    out=ROOT/'docs/figures/local_agent_results.png'
    fig.savefig(out,dpi=170)
    plt.close(fig)


if __name__=='__main__': main()
