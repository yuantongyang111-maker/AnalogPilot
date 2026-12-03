"""Fresh local sparse checkout with LF assets; never alter the upstream baseline."""
import json
from pathlib import Path
import subprocess
import numpy as np
from analogpilot.circuits import CircuitSpec
from analogpilot.circuits.registry import PROJECT_ROOT as ROOT,PINNED_SHA
from analogpilot.simulator import NgspiceSimulator


def main():
    out=ROOT/'experiments/final_product_v1/lf_assets'
    out.mkdir(exist_ok=True)
    if (out/'report.json').exists(): raise FileExistsError('Completed LF validation cannot be overwritten')
    source=ROOT.parent/'upstream/AnalogGym-Opt'
    target=out/'checkout'
    def git(*args,cwd=None):
        cmd=['git','-c','core.autocrlf=false']
        if cwd: cmd+=['-c',f'safe.directory={cwd.as_posix()}','-C',str(cwd)]
        r=subprocess.run(cmd+list(args),capture_output=True,text=True,timeout=120)
        (out/'git_log.txt').open('a',encoding='utf-8').write(r.stdout+r.stderr)
        r.check_returncode()
        return r.stdout.strip()
    if target.exists() and not (target/'.git/objects/info/alternates').exists():
        raise FileExistsError('Existing destination is not this task-owned partial checkout')
    # A normal clone of a shallow promisor repository can request absent excluded
    # blobs. Reuse its immutable local object cache through a separate Git repo.
    if not target.exists(): git('init',str(target))
    # Git's alternates file requires literal LF, including on Windows.
    (target/'.git/objects/info/alternates').write_bytes((source/'.git/objects').as_posix().encode()+b'\n')
    if (source/'.git/shallow').exists():
        (target/'.git/shallow').write_bytes((source/'.git/shallow').read_bytes())
    subprocess.run(['git','-C',str(target),'hash-object','-w','--stdin'],input=b'',check=True,capture_output=True)
    git('sparse-checkout','init','--no-cone',cwd=target)
    (target/'.git/info/sparse-checkout').write_bytes((source/'.git/info/sparse-checkout').read_bytes())
    git('update-ref','HEAD',PINNED_SHA,cwd=target)
    git('checkout','--detach',PINNED_SHA,cwd=target)
    spec=CircuitSpec(upstream=target)
    host=CircuitSpec()
    assert spec.pdk_content_hash==host.pdk_content_hash and spec.circuit_content_hash==host.circuit_content_hash
    assert spec.pdk_hash!=host.pdk_hash and spec.circuit_hash!=host.circuit_hash
    original=json.loads((ROOT/'evidence/bo_status_best_400ppd/result.json').read_text(encoding='utf-8'))
    assert spec.assets_match(original)
    result=NgspiceSimulator(spec,output_root=out/'runs').simulate({'I_Ib':3e-5},use_cache=False)
    assert result['status']=='ok' and result['reliability']['measurement_valid']
    assert abs(result['metrics']['gain_db']-94.2441)<.001
    assert git('status','--porcelain',cwd=source)==''
    report={'upstream_sha':PINNED_SHA,'original_baseline_unchanged':True,
      'host_raw_pdk_hash':host.pdk_hash,'lf_raw_pdk_hash':spec.pdk_hash,'normalized_pdk_hash':spec.pdk_content_hash,
      'host_raw_circuit_hash':host.circuit_hash,'lf_raw_circuit_hash':spec.circuit_hash,
      'normalized_circuit_hash':spec.circuit_content_hash,'legacy_history_compatible':spec.assets_match(original),
      'status':result['status'],'metrics':result['metrics'],'real_calls':1,
      'scope':'Separate sparse LF checkout using read-only cached Git objects and the same Windows ngspice47 binary; initial shared-clone failure retained; not a new remote download, Linux or Docker execution claim'}
    (out/'report.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(report,indent=2))


if __name__=='__main__': main()
