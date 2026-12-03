"""Isolated real ngspice adapter. Uses upstream topology and ACDC fixture.

The versioned `single_condition_v3_400ppd` control block measures gain/UGBW/PM and
single-instance supply power at the SAME PVT, unlike the upstream temperature sweep.
No output/reference file is ever copied into a run directory.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import re
import subprocess
import time
import uuid
import shutil
import numpy as np

from analogpilot.circuits.registry import CircuitSpec, PROJECT_ROOT, PINNED_SHA
from .reliability import assess_evidence,VERSION as RELIABILITY_VERSION
from .budget import reserve_attempt,BudgetExhausted

ADAPTER_VERSION = 'single_condition_v3_400ppd'


@dataclass(frozen=True)
class Conditions:
    process: str = 'tt'
    voltage: float = 1.8
    temperature_c: float = 27.0

    def validate(self):
        if self.process not in ('tt', 'ss', 'ff', 'sf', 'fs'):
            raise ValueError('Unsupported SKY130 corner')
        if not math.isfinite(self.voltage) or not 1.62 <= self.voltage <= 1.95:
            raise ValueError('Audited supply range: 1.62..1.95 V (SKY130 01v8 model limit)')
        if not math.isfinite(self.temperature_c) or not -40 <= self.temperature_c <= 125:
            raise ValueError('Audited temperature range: -40..125 C')


def parse_measurements(log: str, dc_file: Path):
    metrics = {}
    for key in ('gain_db', 'ugbw_hz', 'phase_margin_deg'):
        match = re.search(r'^\s*' + key + r'\s*=\s*([-+\deE.]+)', log, re.MULTILINE)
        if not match:
            raise ValueError(f'Missing measurement: {key}')
        metrics[key] = float(match.group(1))
    rows = dc_file.read_text( encoding='utf-8').splitlines()
    data = [line.split() for line in rows if line.strip() and not line.lstrip()[0].isalpha()]
    if len(data) != 1 or len(data[0]) != 3:
        raise ValueError('Expected one OP row: scale, power_mw, offset_v')
    metrics['power_mw'], metrics['offset_v'] = map(float, data[0][1:])
    if not all(math.isfinite(v) for v in metrics.values()):
        raise ValueError('Nonfinite measurement')
    if metrics['power_mw'] <= 0 or metrics['ugbw_hz'] <= 0:
        raise ValueError('Nonphysical supply power or bandwidth')
    return metrics


class NgspiceSimulator:
    def __init__(self, spec=None, executable=None, output_root=None, timeout_s=45,ac_points_per_decade=400):
        self.spec = spec or CircuitSpec()
        default_exe = PROJECT_ROOT.parent / 'tools' / 'Spice64' / 'bin' / 'ngspice_con.exe'
        self.executable = str(executable or os.environ.get('NGSPICE_EXECUTABLE') or
                              (default_exe if default_exe.exists() else 'ngspice'))
        self.output_root = Path(output_root or PROJECT_ROOT / 'experiments' / 'phase1' / 'runs').resolve()
        self.output_root.mkdir(parents=True, exist_ok=True)
        self.timeout_s = timeout_s
        if not math.isfinite(timeout_s) or timeout_s<=0:
            raise ValueError('timeout_s must be finite and positive')
        if not isinstance(ac_points_per_decade,int) or not 10<=ac_points_per_decade<=1600:
            raise ValueError('AC points per decade must be an integer in [10,1600]')
        self.ac_points_per_decade=ac_points_per_decade
        self.protocol=ADAPTER_VERSION if ac_points_per_decade==400 else f'single_condition_v3_audit_{ac_points_per_decade}ppd'
        version = subprocess.run([self.executable, '--version'], capture_output=True,
                                 timeout=10, encoding='utf-8', errors='replace', check=True).stdout
        self.version = version.strip()
        exe_path = Path(self.executable)
        if not exe_path.is_file() and shutil.which(self.executable): exe_path=Path(shutil.which(self.executable))
        self.executable_hash = hashlib.sha256(exe_path.read_bytes()).hexdigest() if exe_path.is_file() else None

    def _netlist(self, run_dir, conditions):
        cfg = self.spec.config['file_paths']
        text = (self.spec.source_dir / cfg['ACDC_cir_path']).read_text( encoding='utf-8')
        text = text.split('.control')[0]
        for filename in (cfg['netlist_path'],):
            text = text.replace('./'+filename, '"'+(self.spec.source_dir/filename).as_posix()+'"')
        text = text.replace('./'+cfg['vars_path'], '"'+(run_dir/'design.spice').as_posix()+'"')
        text = text.replace('../sky130_pdk/', self.spec.pdk_dir.as_posix()+'/')
        text = text.replace('/corners/tt.spice', f'/corners/{conditions.process}.spice')
        text = text.replace('/corners/tt/specialized_cells.spice',
                            f'/corners/{conditions.process}/specialized_cells.spice')
        text = re.sub(r'(?im)^\.PARAM supply_voltage\s*=.*$',
                      f'.PARAM supply_voltage = {conditions.voltage}', text)
        text = text.replace('*.temp', f'.temp {conditions.temperature_c}')
        vdd = conditions.voltage
        return text + f'''
.control
set filetype=ascii
set wr_singlescale
set wr_vecnames
set units=degrees
set numdgt=12
op
let power_mw = -i(VVDDdc) * {vdd} * 1000
let offset_v = v(vout6) - {vdd} * 0.25
wrdata metrics_dc.dat power_mw offset_v
write operating_point.raw all
ac dec {self.ac_points_per_decade} 0.1 1G
meas ac gain_db find vdb(opout) at=0.1
meas ac ugbw_hz when vdb(opout)=0
meas ac phase_margin_deg find vp(opout) when vdb(opout)=0
wrdata ac_curve.dat vdb(opout) vp(opout)
quit
.endc
.end
'''

    def simulate(self, overrides=None, conditions=None, seed=None, use_cache=True):
        conditions = conditions or Conditions()
        conditions.validate()
        params = self.spec.validate(overrides)
        signature = {'circuit': self.spec.name, 'circuit_hash': self.spec.circuit_hash,
                     'circuit_content_hash':self.spec.circuit_content_hash,'pdk_content_hash':self.spec.pdk_content_hash,
                     'ac_points_per_decade':self.ac_points_per_decade,
                     'adapter_source_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                     'reliability_version':RELIABILITY_VERSION,
                     'reliability_source_sha256':hashlib.sha256(Path(__file__).with_name('reliability.py').read_bytes()).hexdigest(),
                     'pdk_hash': self.spec.pdk_hash, 'adapter': self.protocol,
                     'params': params, 'conditions': asdict(conditions),
                     'ngspice': self.version, 'executable_hash': self.executable_hash}
        key = hashlib.sha256(json.dumps(signature, sort_keys=True).encode()).hexdigest()
        cache = self.output_root / 'cache' / f'{key}.json'
        cache_note=None
        if use_cache and cache.exists():
            try:
                record=json.loads(cache.read_text(encoding='utf-8'))
                raw_dir=Path(record['run_dir']).resolve()
                if not raw_dir.is_relative_to(self.output_root): raise ValueError('Cache record escaped output directory')
                original=json.loads((raw_dir/'result.json').read_text(encoding='utf-8'))
                if (record.get('cache_key')!=key or record.get('status')!='ok'
                    or any(record.get(k)!=original.get(k) for k in ('params','metrics','conditions','cache_key','run_id','status'))
                    or any(record.get(k)!=v for k,v in signature.items())
                    or not assess_evidence(original)['measurement_valid']):
                    raise ValueError('Cache/raw/protocol evidence mismatch')
                record['cache_hit'] = True
                record['reliability']=assess_evidence(original)
                record['lookup_seed'] = seed
                return record
            except (OSError,ValueError,KeyError,TypeError):
                cache_note='Invalid or incomplete cache ignored; fresh simulation required'
        run_dir = self.output_root / (key[:12]+'_'+uuid.uuid4().hex[:8])
        run_dir.mkdir()
        (run_dir/'design.spice').write_text(''.join(f'.param {k}={v}\n' for k,v in params.items()), encoding='utf-8')
        netlist = self._netlist(run_dir, conditions)
        (run_dir/'testbench.cir').write_text(netlist, encoding='utf-8')
        record = {**signature, 'upstream_sha': PINNED_SHA, 'design_id': hashlib.sha256(
                  json.dumps({'circuit': self.spec.name, 'params': params}, sort_keys=True).encode()).hexdigest(),
                  'cache_key': key, 'cache_hit': False, 'run_id': run_dir.name,
                  'run_dir': str(run_dir), 'seed': seed, 'status': 'pending', 'metrics': {},
                  'created_utc': datetime.now(timezone.utc).isoformat(),
                  'netlist_sha256': hashlib.sha256(netlist.encode()).hexdigest()}
        if cache_note: record['cache_note']=cache_note
        command = [self.executable, '-b', '-o', 'ngspice.log', 'testbench.cir']
        record['command'] = command
        start = time.perf_counter()
        # Reserve before launching the process; retries must reserve new attempts.
        record['campaign_budget']=reserve_attempt(record['run_id'],run_dir)
        try:
            result = subprocess.run(command, cwd=run_dir, capture_output=True,
                                    timeout=self.timeout_s, encoding='utf-8', errors='replace')
            record['returncode'] = result.returncode
            (run_dir/'stdout.txt').write_text(result.stdout, encoding='utf-8')
            (run_dir/'stderr.txt').write_text(result.stderr, encoding='utf-8')
            log = (run_dir/'ngspice.log').read_text(errors='replace', encoding='utf-8')
            if result.returncode:
                raise RuntimeError(f'ngspice exit {result.returncode}')
            record['metrics'] = parse_measurements(log, run_dir/'metrics_dc.dat')
            curve = np.loadtxt(run_dir/'ac_curve.dat', skiprows=1)
            gain = curve[:,1]
            count = int(np.sum((gain[:-1]>=0)!=(gain[1:]>=0)))
            record['unity_crossing_count'] = count
            record['status'] = 'ok' if count == 1 else 'ambiguous'
            if count != 1:
                record['error'] = f'{count} unity crossings; first-crossing PM not accepted as stability label'
        except subprocess.TimeoutExpired as exc:
            for filename,value in (('stdout.txt',exc.stdout),('stderr.txt',exc.stderr)):
                if isinstance(value,bytes): value=value.decode('utf-8',errors='replace')
                (run_dir/filename).write_text(value or '',encoding='utf-8')
            record.update(status='timeout', error=f'Exceeded {self.timeout_s} seconds')
        except (OSError, ValueError, RuntimeError) as exc:
            record.update(status='failed', error=str(exc))
        record['elapsed_s'] = time.perf_counter()-start
        record['reliability']=assess_evidence(record)
        if not record['reliability']['measurement_valid'] and record['status']=='ok':
            record.update(status='ambiguous',error=';'.join(record['reliability']['reasons']))
        elif record['status']=='failed' and record['reliability']['category'] in ('C','E'):
            record.update(status='ambiguous')
        (run_dir/'result.json').write_text(json.dumps(record, indent=2, allow_nan=False), encoding='utf-8')
        if record['status'] == 'ok':
            cache.parent.mkdir(exist_ok=True)
            temp = cache.with_suffix('.'+uuid.uuid4().hex+'.tmp')
            temp.write_text(json.dumps(record, allow_nan=False), encoding='utf-8')
            temp.replace(cache)
        return record
