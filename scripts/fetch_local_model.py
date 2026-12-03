"""Fetch a pinned, public Apache-2.0 model into task tools, never into another project."""
import hashlib
import argparse
import json
from pathlib import Path
import shutil
import time
import urllib.request

ROOT=Path(__file__).resolve().parents[1]
REVISIONS={'1.5B':'989aa7980e4cf806f80c7fef2b1adb7bc71aa306',
           '7B':'a09a35458c702b33eeacc393d103063234e8bc28'}


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--model-size',choices=list(REVISIONS),default='1.5B')
    args=ap.parse_args()
    REPO=f'Qwen/Qwen2.5-{args.model_size}-Instruct'
    REVISION=REVISIONS[args.model_size]
    out=ROOT.parent/'tools/models'/REPO.split('/')[1]
    out.mkdir(parents=True,exist_ok=True)
    api=f'https://huggingface.co/api/models/{REPO}/revision/{REVISION}?blobs=true'
    with urllib.request.urlopen(api,timeout=30) as response:
        metadata=json.load(response)
    if metadata['sha']!=REVISION: raise ValueError('Model revision mismatch')
    (out/'upstream_metadata.json').write_text(json.dumps(metadata,indent=2),encoding='utf-8')
    files=[f for f in metadata['siblings'] if f['rfilename']!='.gitattributes']
    total=sum(f.get('size',0) for f in files)
    if not 0<total<(4 if args.model_size=='1.5B' else 17)*1024**3: raise ValueError('Unexpected download size')
    with urllib.request.urlopen(f'https://modelscope.cn/api/v1/models/{REPO}/repo/files?Revision=master&Recursive=true',timeout=30) as response:
        alternate_metadata=json.load(response)
    alternate_files={f['Name']:f for f in alternate_metadata['Data']['Files']}
    (out/'modelscope_metadata.json').write_text(json.dumps(alternate_metadata,indent=2),encoding='utf-8')
    print(json.dumps({'repo':REPO,'revision':REVISION,'bytes':total}),flush=True)
    manifest=[]
    for entry in files:
        name=entry['rfilename']
        if '/' in name or '\\' in name: raise ValueError('Unexpected nested file')
        target=out/name
        part=out/(name+'.part')
        size=entry['size']
        reusable=ROOT.parent/'tools/models/Qwen2.5-1.5B-Instruct'/name
        if not target.exists() and not entry.get('lfs') and reusable.exists() and reusable!=target:
            data=reusable.read_bytes()
            blob=hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()
            if blob==entry['blobId']: shutil.copyfile(reusable,target)
        if not target.exists():
            offset=part.stat().st_size if part.exists() else 0
            headers={'Range':f'bytes={offset}-'} if offset else {}
            # Public CDN caches can retain truncated responses or expired signed redirects.
            url=f'https://huggingface.co/{REPO}/resolve/{REVISION}/{name}?download=true&fresh={time.time_ns()}'
            alternate=out/'modelscope_weight_metadata.json'
            if entry.get('lfs'):
                other=alternate_files.get(name)
                if not other or other['Sha256']!=entry['lfs']['sha256'] or other['Size']!=size:
                    raise ValueError('Official alternate weight differs from pinned HF bytes')
                url=f"https://modelscope.cn/models/{REPO}/resolve/{other['Revision']}/{name}"
            if name=='model.safetensors' and alternate.exists():
                other=json.loads(alternate.read_text(encoding='utf-8'))
                if other['Sha256']!=entry['lfs']['sha256'] or other['Size']!=size:
                    raise ValueError('Alternate publisher copy differs from pinned weights')
                url=f"https://modelscope.cn/models/{REPO}/resolve/{other['Revision']}/{name}"
            request=urllib.request.Request(url,headers=headers)
            with urllib.request.urlopen(request,timeout=45) as response:
                append=offset>0 and response.status==206
                if not append: offset=0
                last=time.monotonic()
                with part.open('ab' if append else 'wb') as stream:
                    while True:
                        block=response.read(1024*1024)
                        if not block: break
                        stream.write(block)
                        offset+=len(block)
                        if offset>size: raise ValueError('Download larger than manifest')
                        if time.monotonic()-last>15:
                            print(json.dumps({'file':name,'downloaded':offset,'size':size}),flush=True)
                            last=time.monotonic()
            if part.stat().st_size!=size: raise ValueError('Incomplete download retained for resume')
            part.replace(target)
        if target.stat().st_size!=size: raise ValueError('Existing model file has unexpected size')
        digest=hashlib.sha256()
        with target.open('rb') as stream:
            for block in iter(lambda:stream.read(4*1024*1024),b''): digest.update(block)
        checksum=digest.hexdigest()
        expected=entry.get('lfs',{}).get('sha256')
        if expected and checksum!=expected: raise ValueError('LFS SHA256 mismatch')
        if not expected:
            blob=hashlib.sha1(b'blob '+str(size).encode()+b'\0'+target.read_bytes()).hexdigest()
            if blob!=entry['blobId']: raise ValueError('Git blob SHA mismatch')
        manifest.append({'file':name,'bytes':size,'sha256':checksum,'lfs_sha256_checked':bool(expected)})
        print(json.dumps({'verified':name,'bytes':size}),flush=True)
    report={'repo':REPO,'revision':REVISION,'files':manifest,'bytes':total,
            'weights_redistributed_in_project':False,'license':'Apache-2.0',
            'remote_python_code_executed':False}
    (out/'download_manifest.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    report['alternate_weight_metadata']=[f for f in alternate_files.values() if f.get('IsLFS') and f['Name'].endswith('.safetensors')]
    evidence=ROOT/'experiments'/('local_model_setup_v1' if args.model_size=='1.5B' else 'local_model_7b_setup_v1')
    evidence.mkdir(exist_ok=True)
    (evidence/'download_manifest.json').write_text(json.dumps(report,indent=2),encoding='utf-8')


if __name__=='__main__': main()
