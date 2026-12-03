"""Keep a compact raw evidence bundle, including failures and the withdrawn result."""
import hashlib
import json
from pathlib import Path
import shutil
from analogpilot.circuits.registry import PROJECT_ROOT


def main():
    root=PROJECT_ROOT
    selected={}
    audit=json.loads((root/'experiments/final_audit_v3/audit.json').read_text(encoding='utf-8'))
    for result in audit['results']:
        selected[f'{result["method"]}_best_400ppd']=result['original']
        selected[f'{result["method"]}_best_800ppd']=result['refined']
    withdrawn=json.loads((root/'experiments/final_audit_v1/audit.json').read_text(encoding='utf-8'))
    selected['withdrawn_v2_best_200ppd']=withdrawn['results'][1]['refined_ac']
    for line in (root/'datasets/pilot64_mvp_v3/records.jsonl').read_text(encoding='utf-8').splitlines():
        record=json.loads(line)
        if record['revalidation_of']['previous_status']=='ok' and record['status']=='ambiguous':
            selected['pilot_label_corrected_v3']=record; break
    for line in (root/'datasets/pilot64/records.jsonl').read_text(encoding='utf-8').splitlines():
        record=json.loads(line)
        if record['status']=='failed': selected['failed_no_unity_crossing']=record; break
    manifest=[]
    names=['result.json','testbench.cir','design.spice','ngspice.log','metrics_dc.dat','ac_curve.dat','operating_point.raw','stdout.txt','stderr.txt']
    for label,record in selected.items():
        source=Path(record['run_dir'])
        target=root/'evidence'/label
        target.mkdir(exist_ok=True)
        for name in names:
            if (source/name).exists():
                shutil.copy2(source/name,target/name)
        manifest.append({'label':label,'source_run':str(source),'status':record['status'],
                         'files':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in target.iterdir() if p.is_file()}})
    (root/'evidence/manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    print(f'Exported {len(manifest)} selected runs, including withdrawn and failed cases')


if __name__=='__main__': main()
