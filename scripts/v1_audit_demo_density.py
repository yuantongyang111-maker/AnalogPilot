"""Post-selection higher-resolution verification of the UI candidate; no reselection."""
import json
from pathlib import Path
from analogpilot.circuits.registry import PROJECT_ROOT as ROOT
from analogpilot.simulator import NgspiceSimulator
from analogpilot.simulator.reliability import assess_evidence
from analogpilot.verification import DesignSpecification

p=ROOT/'experiments/v1_0/ui_dense_audit';p.mkdir(exist_ok=False)
ui=json.loads((ROOT/'experiments/v1_0/ui_validation/report.json').read_text(encoding='utf-8'))
result=ui['results'][0]['result'];report=json.loads(Path(result['report']['json_path']).read_text(encoding='utf-8'))
spec=DesignSpecification(Path(result['output_dir'])/'requested_spec.yaml')
raw=NgspiceSimulator(output_root=p/'runs',ac_points_per_decade=800).simulate(report['params'],use_cache=False)
a=assess_evidence(raw,spec)
out={'source_report':result['report']['json_path'],'original_400ppd_metrics':report['metrics'],
     'dense_record':raw,'assessment':a,'new_calls':1,'same_parameters':raw['params']==report['params'],
     'scope':'One post-selection800ppd audit; candidate/requirements unchanged, not another optimization trial'}
(p/'report.json').write_text(json.dumps(out,indent=2),encoding='utf-8')
assert a['category']=='A' and out['same_parameters']
print(json.dumps({'dense_category':a['category'],'new_calls':1},indent=2))
