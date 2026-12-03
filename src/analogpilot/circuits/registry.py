"""Read design spaces from upstream YAML without importing its training stack."""
from __future__ import annotations

import hashlib
import math
import subprocess
import os
import json
from pathlib import Path
import yaml

def resolve_project_root():
    configured=os.getenv('ANALOGPILOT_PROJECT_ROOT')
    if configured:
        root=Path(configured).resolve()
        if not (root/'configs/spec_v1.yaml').is_file():
            raise FileNotFoundError('ANALOGPILOT_PROJECT_ROOT must point to the AnalogPilot asset checkout')
        return root
    source=Path(__file__).resolve().parents[3]
    if (source/'configs/spec_v1.yaml').is_file(): return source
    # Installed wheels keep code separate from the explicitly versioned asset checkout.
    for root in (Path.cwd(),*Path.cwd().parents):
        if (root/'configs/spec_v1.yaml').is_file() and (root/'pyproject.toml').is_file(): return root
    return Path.cwd()


PROJECT_ROOT = resolve_project_root()
DEFAULT_UPSTREAM = PROJECT_ROOT.parent / 'upstream' / 'AnalogGym-Opt'
PINNED_SHA = '10093e3496ef2c7d06494d91d131b0cc5de6c25b'


def tree_digest(root: Path, suffixes=None,normalize_line_endings=False) -> str:
    digest = hashlib.sha256()
    # Keep the original Windows ordering on every OS. Path's native comparison
    # is case-insensitive on Windows and case-sensitive on Linux; using it made
    # unchanged pinned assets fail their frozen identity check on Linux.
    def portable_order(path):
        parts=path.relative_to(root).parts
        return tuple(part.lower() for part in parts),parts
    for path in sorted(root.rglob('*'),key=portable_order):
        if path.is_file() and (suffixes is None or path.suffix in suffixes):
            digest.update(path.relative_to(root).as_posix().encode())
            content=path.read_bytes()
            digest.update(content.replace(b'\r\n',b'\n') if normalize_line_endings else content)
    return digest.hexdigest()


class CircuitSpec:
    def __init__(self, name='amp_smc', upstream=DEFAULT_UPSTREAM):
        if name not in ('amp_smc', 'amp_cfcc'):
            raise ValueError('Only audited amp_smc and amp_cfcc are enabled')
        self.name = name
        self.upstream = Path(upstream).resolve()
        if not (self.upstream/'circuit_configs'/f'{name}.yaml').is_file():
            raise FileNotFoundError('Pinned upstream not found; run scripts/fetch_upstream.py')
        git = subprocess.run(['git','-c',f'safe.directory={self.upstream.as_posix()}',
                              '-C',str(self.upstream),'rev-parse','HEAD'],
                             capture_output=True,text=True,check=True,timeout=10)
        self.upstream_sha = git.stdout.strip()
        if self.upstream_sha != PINNED_SHA:
            raise ValueError(f'Upstream SHA differs from audited version: {self.upstream_sha}')
        dirty=subprocess.run(['git','--no-optional-locks','-c',f'safe.directory={self.upstream.as_posix()}',
                              '-C',str(self.upstream),'status','--porcelain','--untracked-files=no',
                              '--','circuit_configs','simulation_files'],capture_output=True,text=True,
                             check=True,timeout=10).stdout.strip()
        if dirty:
            raise ValueError('Audited upstream circuit/config/model files have tracked modifications')
        self.config_path = self.upstream / 'circuit_configs' / f'{name}.yaml'
        self.config = yaml.safe_load(self.config_path.read_text(encoding='utf-8'))
        self.source_dir = self.upstream / 'simulation_files' / name
        self.pdk_dir = self.upstream / 'simulation_files' / 'sky130_pdk'
        self.variables = {}
        for device, config in self.config['device'].items():
            for param, bounds in config['range'].items():
                self.variables[f'{param}_{device}'] = {
                    'low': float(bounds[0]), 'high': float(bounds[1]),
                    'step': config.get('step', {}).get(param),
                    'initial': float(config['init'][param]), 'integer': param == 'M'}
        self.names = list(self.variables)
        self.circuit_hash = tree_digest(self.source_dir, {'.spice', '.cir', '.txt'})
        self.pdk_hash = tree_digest(self.pdk_dir, {'.spice'})
        self.circuit_content_hash=tree_digest(self.source_dir,{'.spice','.cir','.txt'},True)
        self.pdk_content_hash=tree_digest(self.pdk_dir,{'.spice'},True)
        self.asset_identity=json.loads((PROJECT_ROOT/'configs/asset_identity_v1.json').read_text(encoding='utf-8'))
        if (self.asset_identity['upstream_sha']!=self.upstream_sha
            or self.asset_identity['normalized_pdk_hash']!=self.pdk_content_hash
            or self.asset_identity['circuits'][self.name]['normalized_circuit_hash']!=self.circuit_content_hash):
            raise ValueError('Circuit/PDK content differs from pinned audited asset identity')

    def assets_match(self,record):
        """Accept only exact bytes or the mapped, verified CRLF/LF-equivalent assets."""
        if record.get('circuit')!=self.name: return False
        identity=self.asset_identity
        pdk_ok=(record.get('pdk_hash') in (self.pdk_hash,identity['raw_pdk_hash'])
                or record.get('pdk_content_hash')==self.pdk_content_hash)
        circuit_ok=(record.get('circuit_hash') in (self.circuit_hash,identity['circuits'][self.name]['raw_circuit_hash'])
                    or record.get('circuit_content_hash')==self.circuit_content_hash)
        return pdk_ok and circuit_ok

    def validate(self, overrides=None):
        overrides = overrides or {}
        unknown = set(overrides) - set(self.variables)
        if unknown:
            raise ValueError(f'Unknown parameters: {sorted(unknown)}')
        params = {}
        for name, spec in self.variables.items():
            value = float(overrides.get(name, spec['initial']))
            if not math.isfinite(value) or not spec['low'] <= value <= spec['high']:
                raise ValueError(f'{name}={value} outside [{spec["low"]}, {spec["high"]}]')
            if spec['integer'] and not value.is_integer():
                raise ValueError(f'{name} must be an integer')
            step = spec['step']
            if step and not math.isclose((value-spec['low'])/step,
                                         round((value-spec['low'])/step), abs_tol=1e-7):
                raise ValueError(f'{name} must follow upstream step {step}')
            params[name] = int(value) if spec['integer'] else value
        return params

    def from_unit(self, vector, local_fraction=1.0):
        if len(vector) != len(self.names) or not 0 < local_fraction <= 1:
            raise ValueError('Invalid unit-vector dimension or local fraction')
        result = {}
        for name, u in zip(self.names, vector):
            if not 0 <= u <= 1:
                raise ValueError('Unit coordinates must lie in [0,1]')
            spec = self.variables[name]
            low, high = spec['low'], spec['high']
            if local_fraction < 1:
                radius = local_fraction * (high-low)/2
                low, high = max(low, spec['initial']-radius), min(high, spec['initial']+radius)
            value = low + float(u)*(high-low)
            if spec['step']:
                value = spec['low'] + round((value-spec['low'])/spec['step'])*spec['step']
            result[name] = min(spec['high'], max(spec['low'], value))
        return self.validate(result)
