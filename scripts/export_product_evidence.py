"""Copy representative current raw evidence byte-for-byte, never fabricate runs."""
import hashlib
import json
from pathlib import Path
import shutil

ROOT=Path(__file__).resolve().parents[1]
P=ROOT/'experiments/final_product_v1'


def main():
    out=ROOT/'evidence/final_product_cases'
    out.mkdir(exist_ok=False)
    budget=json.loads((P/'budget_report.json').read_text(encoding='utf-8'))
    by_id={r['run_id']:Path(r['run_dir']) for r in budget['attempts']}
    ui=json.loads((P/'release_ui/report.json').read_text(encoding='utf-8'))
    selected=[('release_nominal',by_id[ui['results'][0]['report']['verification_id']],False)]
    for name,folder in [('missing_include','process_fault'),('timeout','timeout_fault'),('no_unity','no_unity')]:
        rows=[json.loads(s) for s in (P/'system_validation'/folder/'tool_events.jsonl').read_text(encoding='utf-8').splitlines()]
        selected.append((name,by_id[rows[0]['result']['verification_id']],name in ('missing_include','timeout')))
    pvt=json.loads((P/'system_validation/pvt_all_required/design_report.json').read_text(encoding='utf-8'))
    for i,label in [(1,'low_voltage_ambiguous'),(4,'slow_corner_infeasible')]:
        selected.append((label,by_id[pvt['pvt_verifications'][i]['verification_id']],False))
    manifest=[]
    for label,source,fault in selected:
        target=out/label; target.mkdir()
        files={}
        for p in sorted(source.iterdir()):
            if p.is_file():
                shutil.copy2(p,target/p.name)
                digest=hashlib.sha256(p.read_bytes()).hexdigest()
                assert hashlib.sha256((target/p.name).read_bytes()).hexdigest()==digest
                files[p.name]=digest
        manifest.append({'label':label,'source_run':str(source),'fault_injection':fault,'files':files})
    (out/'manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    print(json.dumps({'cases':len(manifest),'files':sum(len(r['files']) for r in manifest)},indent=2))


if __name__=='__main__': main()
