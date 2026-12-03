"""Obtain an audited sparse upstream without touching an existing dirty checkout."""
import argparse
import json
import os
from pathlib import Path
import subprocess

SHA='10093e3496ef2c7d06494d91d131b0cc5de6c25b'
URL='https://github.com/Computing-Intelligent-Decision-Team/AnalogGym-Opt.git'
ROOT=Path(__file__).resolve().parents[1]


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--destination',default=str(ROOT.parent/'upstream/AnalogGym-Opt'))
    args=ap.parse_args()
    dest=Path(args.destination).resolve()
    def git(*args,cwd=None):
        options=['git']+(['-c','http.sslBackend=openssl'] if os.name=='nt' else [])
        if cwd:
            options+=['-c',f'safe.directory={cwd.as_posix()}','-C',str(cwd)]
        result=subprocess.run(options+list(args),capture_output=True,text=True,timeout=240,check=True)
        return result.stdout.strip()
    if dest.exists():
        if not (dest/'.git').is_dir():
            raise RuntimeError('Existing destination is not a Git checkout; refusing to overwrite')
        actual=git('rev-parse','HEAD',cwd=dest)
        dirty=git('status','--porcelain',cwd=dest)
        remote=git('remote','get-url','origin',cwd=dest)
        if actual!=SHA or dirty or remote.rstrip('/')!=URL:
            raise RuntimeError('Existing baseline differs or is dirty; inspect manually, no overwrite performed')
        print(json.dumps({'status':'already_pinned','sha':actual,'destination':str(dest)},indent=2))
        return
    dest.parent.mkdir(parents=True,exist_ok=True)
    git('clone','--depth','1','--filter=blob:none','--no-checkout',URL,str(dest))
    git('fetch','--depth','1','origin',SHA,cwd=dest)
    git('sparse-checkout','set','--no-cone','/*','!*.gz','!*.zip','!*.sqlite','!*.db',
        '!*.jsonl','!*.csv','!*.pdf','!*.pt','!*.pth','!*.gds','!*.lef','!*.mag','!*.maglef',
        '!*.sym','!*.sch',cwd=dest)
    git('checkout','--detach',SHA,cwd=dest)
    print(json.dumps({'status':'downloaded','sha':git('rev-parse','HEAD',cwd=dest),
                      'destination':str(dest),'sparse':True},indent=2))


if __name__=='__main__':
    main()
