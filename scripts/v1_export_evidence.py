"""Share a small byte-identical subset without deleting the complete local raw runs."""
import hashlib
import json
from pathlib import Path
import shutil

ROOT=Path(__file__).resolve().parents[1]
out=ROOT/'evidence/v1_0_cases';out.mkdir(exist_ok=False)
manifest=[]
for role in ['training','test']:
    rr=[json.loads(s) for s in (ROOT/f'datasets/v1_0/{role}/records.jsonl').read_text(encoding='utf-8').splitlines()]
    for status in ['ok','ambiguous']:
        record=next(r for r in rr if r['status']==status)
        source=Path(record['run_dir']);folder=out/(role+'_'+status);folder.mkdir()
        files={}
        for path in source.iterdir():
            if path.is_file():
                target=folder/path.name;shutil.copyfile(path,target)
                digest=hashlib.sha256(path.read_bytes()).hexdigest()
                assert hashlib.sha256(target.read_bytes()).hexdigest()==digest;files[path.name]=digest
        manifest.append({'label':folder.name,'source':str(source),'run_id':record['run_id'],'files':files,
            'scope':'Representative export only; not a new simulation, favorable selection or complete raw-data mirror'})
(out/'manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
print('Exported',sum(len(m['files']) for m in manifest),'raw files from four pre-existing runs')
