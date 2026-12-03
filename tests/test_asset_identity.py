import json
import hashlib
from pathlib import Path
from analogpilot.circuits import CircuitSpec
from analogpilot.circuits.registry import PROJECT_ROOT,tree_digest


def test_asset_digest_uses_portable_case_insensitive_component_order(tmp_path):
    names=['z.spice','Alpha.spice','part/Z.spice','Part.ext.spice','part/a.spice']
    for index,name in enumerate(names):
        path=tmp_path/name;path.parent.mkdir(parents=True,exist_ok=True)
        path.write_bytes(f'.param value={index}\r\n'.encode())
    expected=hashlib.sha256()
    for name in ['Alpha.spice','part/a.spice','part/Z.spice','Part.ext.spice','z.spice']:
        expected.update(name.encode());expected.update((tmp_path/name).read_bytes().replace(b'\r\n',b'\n'))
    assert tree_digest(tmp_path,{'.spice'},True)==expected.hexdigest()


def test_line_endings_equivalent_but_other_byte_changes_are_not(tmp_path):
    one=tmp_path/'one';two=tmp_path/'two'
    one.mkdir();two.mkdir()
    (one/'model.spice').write_bytes(b'.model transistor\r\n.param x=1\r\n')
    (two/'model.spice').write_bytes(b'.model transistor\n.param x=1\n')
    assert tree_digest(one)!=tree_digest(two)
    assert tree_digest(one,normalize_line_endings=True)==tree_digest(two,normalize_line_endings=True)
    (two/'model.spice').write_bytes(b'.model transistor\n.param x=2\n')
    assert tree_digest(one,normalize_line_endings=True)!=tree_digest(two,normalize_line_endings=True)


def test_actual_training_assets_match_and_unknown_fingerprints_reject():
    spec=CircuitSpec()
    record=json.loads((PROJECT_ROOT/'evidence/bo_status_best_400ppd/result.json').read_text(encoding='utf-8'))
    assert spec.assets_match(record)
    assert spec.pdk_content_hash==spec.asset_identity['normalized_pdk_hash']
    record['pdk_hash']='unknown'
    assert not spec.assets_match(record)
