"""Standalone figure from frozen test scores; no threshold selection or fitting."""
import json
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT=Path(__file__).resolve().parents[1]


def main():
    risk=json.loads((ROOT/'experiments/final_product_v1/failure_risk/test/evaluation.json').read_text(encoding='utf-8'))
    fig,axes=plt.subplots(1,2,figsize=(11,4.4))
    for name,values in risk['evaluations'].items():
        thresholds=values['thresholds']
        ts=[float(t) for t in thresholds]
        axes[0].plot(ts,[thresholds[str(t)]['valid_error_rejection_rate'] for t in ts],marker='o',label=name)
        axes[1].plot(ts,[thresholds[str(t)]['invalid_error_allow_rate'] for t in ts],marker='o',label=name)
    for ax in axes:
        ax.set_xlabel('Frozen risk threshold'); ax.set_ylim(-.03,1.03);ax.grid(alpha=.25)
    axes[0].set_ylabel('Valid designs incorrectly rejected (n=36)')
    axes[1].set_ylabel('Invalid designs allowed (n=4)')
    axes[1].legend(fontsize=8)
    fig.suptitle('Independent risk test: descriptive only; deployment gate failed on validation',fontsize=10)
    fig.tight_layout()
    target=ROOT/'docs/figures/failure_risk_tradeoff.png'
    fig.savefig(target,dpi=180);plt.close(fig)
    print(target)


if __name__=='__main__': main()
