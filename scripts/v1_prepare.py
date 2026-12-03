"""Initialize prospective v1.0 evidence/budget without changing old campaigns."""
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import subprocess
import xml.etree.ElementTree as ET
import yaml

ROOT=Path(__file__).resolve().parents[1]


def main():
    out=ROOT/'experiments/v1_0';out.mkdir(exist_ok=False)
    git=['git','-c',f'safe.directory={ROOT.as_posix()}','-C',str(ROOT)]
    cfg=yaml.safe_load((ROOT/'configs/v1_0_study_frozen.yaml').read_text(encoding='utf-8'))
    baseline={'started_utc':datetime.now(timezone.utc).isoformat(),
       'source_commit':subprocess.check_output(git+['rev-parse','HEAD']).decode().strip(),
       'max_attempts':cfg['maximum_new_spice_attempts'],'reserved_final_attempts':cfg['reserved_final_attempts'],
       'max_wall_seconds':cfg['maximum_wall_seconds'],'baseline_known_spice_processes':2486,
       'study_config_sha256':hashlib.sha256((ROOT/'configs/v1_0_study_frozen.yaml').read_bytes()).hexdigest()}
    (out/'baseline.json').write_text(json.dumps(baseline,indent=2),encoding='utf-8')
    old=ROOT/'experiments/final_product_v1/release_tests.xml'
    suite=ET.parse(old).getroot()
    tests={k:sum(int(s.get(k,'0')) for s in suite.iter('testsuite')) for k in ('tests','failures','errors','skipped')}
    manifest=json.loads((ROOT/'configs/model_manifest_v1.json').read_text(encoding='utf-8'))
    assert hashlib.sha256((ROOT/'experiments/surrogate_v3/gp_seed0/model.pkl').read_bytes()).hexdigest()==manifest['default_gp_sha256']
    ref=json.loads((ROOT/'experiments/model_refinement_v1/evaluation.json').read_text(encoding='utf-8'))
    assert ref['promote_default'] is False
    audit={'baseline':baseline,'original_release_tests':tests,'default_manifest':manifest,
           'refinement_promoted_default':False,'old_test_policy':'All published old test/blind sets excluded from new selection',
           'required_new_evidence':['256 accepted training','80 fresh mixed tests','3 specs x5seeds formal','30 unique agent cases x4paths','combination PVT','3 UI task outcomes'],
           'v1_complete':False}
    (out/'initial_audit.json').write_text(json.dumps(audit,indent=2),encoding='utf-8')
    print(json.dumps(audit,indent=2))


if __name__=='__main__': main()
