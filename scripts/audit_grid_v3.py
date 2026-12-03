"""Independent selected-design 400→800 points/decade convergence audit."""
import json
from pathlib import Path
from analogpilot.circuits.registry import PROJECT_ROOT
from analogpilot.simulator import NgspiceSimulator


def main():
    out=PROJECT_ROOT/'experiments/final_audit_v3'
    out.mkdir(exist_ok=False)
    simulator=NgspiceSimulator(output_root=out/'runs',ac_points_per_decade=800)
    selected={}
    root=PROJECT_ROOT/'experiments/optimization/cold_v3'
    for method in ('bo','bo_status'):
        rows=[json.loads(path.read_text( encoding='utf-8')) for path in root.glob(f'{method}_seed*/final_verification.json')]
        selected[method]=min(rows,key=lambda r:r['metrics']['power_mw'])
    results=[]
    for label,original in selected.items():
        refined=simulator.simulate(original['params'],use_cache=False)
        results.append({'method':label,'original':original,'refined':refined,
                        'accepted_at_both_grids':original['status']==refined['status']=='ok',
                        'ugbw_relative_change':refined['metrics']['ugbw_hz']/original['metrics']['ugbw_hz']-1})
    report={'primary_ppd':400,'audit_ppd':800,'real_calls':len(results),'results':results,
            'passed':all(r['accepted_at_both_grids'] for r in results),
            'scope':'selected-design grid convergence; not general mathematical or fabrication signoff'}
    (out/'audit.json').write_text(json.dumps(report,indent=2), encoding='utf-8')
    print(json.dumps({'passed':report['passed'],'results':[{'method':r['method'],'status':r['refined']['status'],
                         'metrics':r['refined']['metrics'],'ugbw_relative_change':r['ugbw_relative_change']} for r in results]},indent=2))


if __name__=='__main__': main()
