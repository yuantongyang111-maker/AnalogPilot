"""Fetch pinned registry assets, verify SHA512, copy only browser files/licenses."""
import base64
import hashlib
import io
import json
from pathlib import Path
import tarfile
import urllib.request

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'dashboard/workbench/vendor'
OUT.mkdir(parents=True,exist_ok=True)
report=[]
for package in ['marked','dompurify','katex']:
    meta=json.loads((ROOT/f'experiments/ui_redesign/{package}_package_metadata.json').read_text(encoding='utf-8-sig'))
    data=urllib.request.urlopen(meta['dist.tarball'],timeout=60).read()
    expected=meta['dist.integrity'].split('-',1)[1]
    assert base64.b64encode(hashlib.sha512(data).digest()).decode()==expected
    with tarfile.open(fileobj=io.BytesIO(data),mode='r:gz') as archive:
        names=archive.getnames()
        license_path=next((n for n in ['package/LICENSE','package/LICENSE.md','package/LICENSE.txt'] if n in names),None)
        if not license_path:raise RuntimeError('Package license not found')
        if package=='marked':
            targets={'package/lib/marked.umd.js':'marked.js',license_path:'marked.LICENSE.md'}
        elif package=='dompurify':
            targets={'package/dist/purify.min.js':'purify.min.js',license_path:'dompurify.LICENSE'}
        else:
            targets={'package/dist/katex.min.js':'katex/katex.min.js','package/dist/katex.min.css':'katex/katex.min.css',
                'package/dist/contrib/auto-render.min.js':'katex/auto-render.min.js',license_path:'katex/LICENSE'}
            targets.update({n:'katex/'+n.removeprefix('package/dist/') for n in names if n.startswith('package/dist/fonts/') and archive.getmember(n).isfile()})
        missing=set(targets)-set(names)
        if missing:raise RuntimeError(f'Package paths changed: {package}: {missing}')
        copied={}
        for source,target in targets.items():
            member=archive.getmember(source)
            if not member.isfile():raise ValueError('Only regular asset files allowed')
            path=(OUT/target).resolve();assert path.is_relative_to(OUT.resolve())
            path.parent.mkdir(parents=True,exist_ok=True);blob=archive.extractfile(member).read();path.write_bytes(blob)
            copied[path.relative_to(ROOT).as_posix()]=hashlib.sha256(blob).hexdigest()
    report.append({'name':package,'version':meta['version'],'url':meta['dist.tarball'],'integrity':meta['dist.integrity'],
      'sha512_verified':True,'files_sha256':copied,'scope':'Browser rendering only; no node_modules/build/runtime service required'})
(ROOT/'experiments/ui_redesign/vendor_assets.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
print(json.dumps([{'name':p['name'],'version':p['version'],'files':len(p['files_sha256'])} for p in report],indent=2))
