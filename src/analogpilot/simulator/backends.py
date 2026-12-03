"""Adapters over the existing ngspice implementation and an ALPS reservation.

ALPS deliberately has no command construction, output parser or fake runtime.
Availability of an executable alone never enables an unverified interface.
"""
from abc import ABC,abstractmethod
from dataclasses import asdict
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import yaml
from analogpilot.circuits.registry import PROJECT_ROOT
from .ngspice import NgspiceSimulator,Conditions
from .reliability import assess_evidence
from .contracts import (ACTIVE_PARAMETERS,BackendAvailability,SimulatorCapabilities,SimulationRequest,
    PreparedNetlist,SimulationResult,ValidationResult,BackendUnavailableError)


def digest(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class SimulatorBackend(ABC):
    @abstractmethod
    def detect_availability(self)->BackendAvailability: ...
    @abstractmethod
    def get_version(self)->str|None: ...
    @abstractmethod
    def get_capabilities(self)->SimulatorCapabilities: ...
    @abstractmethod
    def validate_netlist(self,path)->ValidationResult: ...
    @abstractmethod
    def prepare_netlist(self,request:SimulationRequest,workdir)->PreparedNetlist: ...
    @abstractmethod
    def simulate(self,request:SimulationRequest,*,use_cache=True)->SimulationResult: ...
    @abstractmethod
    def parse_result(self,raw)->SimulationResult: ...
    @abstractmethod
    def validate_result(self,result:SimulationResult)->ValidationResult: ...

    def simulate_pvt(self,request,conditions,*,max_real_calls,use_cache=False):
        """Preflight every declared condition before submitting any work."""
        availability=self.detect_availability()
        if not availability.execution_enabled:raise BackendUnavailableError(availability)
        if not conditions:raise ValueError('At least one PVT condition required')
        unique=[]
        for condition in conditions:
            condition.validate()
            if condition not in unique:unique.append(condition)
        if max_real_calls<len(unique):raise ValueError('Budget cannot cover all predeclared PVT conditions')
        return [self.simulate(SimulationRequest(request.circuit_id,dict(request.design_parameters),c,request.seed),use_cache=use_cache) for c in unique]

    def cache_identity(self,design_identity):
        payload={'simulator':self.detect_availability().simulator_name,'version':self.get_version(),'design':design_identity}
        return hashlib.sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest()


class NgspiceBackend(SimulatorBackend):
    def __init__(self,executable=None,output_root=None,timeout_s=45,ac_points_per_decade=400):
        self.options={'executable':executable,'output_root':output_root,'timeout_s':timeout_s,'ac_points_per_decade':ac_points_per_decade}
        self._simulator=None

    def _executable(self):
        configured=self.options['executable'] or os.getenv('NGSPICE_EXECUTABLE')
        if configured:return str(configured)
        installed=PROJECT_ROOT.parent/'tools/Spice64/bin/ngspice_con.exe'
        return str(installed) if installed.is_file() else shutil.which('ngspice')

    @property
    def simulator(self):
        if self._simulator is None:self._simulator=NgspiceSimulator(**self.options)
        return self._simulator

    def get_version(self):
        executable=self._executable()
        if not executable:return None
        try:
            r=subprocess.run([executable,'--version'],capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=10,check=True)
            version=r.stdout.strip()
            return version if 'ngspice' in version.lower() else None
        except (OSError,subprocess.SubprocessError):return None

    def detect_availability(self):
        executable=self._executable();detected=bool(executable and (Path(executable).is_file() or shutil.which(executable)))
        version=self.get_version() if detected else None
        return BackendAvailability('ngspice',detected,bool(version),'OPEN_SOURCE_NO_COMMERCIAL_LICENSE',bool(version),
          () if version else ('ngspice executable/version probe unavailable',),executable)

    def get_capabilities(self):
        return SimulatorCapabilities('ngspice',('operating_point','ac'),True,'EXISTING_REAL_SMC_ADAPTER',
           source_urls=('https://ngspice.sourceforge.io/docs.html',))

    def _validate_request(self,request):
        if request.circuit_id!='amp_smc':raise ValueError('Unified adapter currently supports SMC only')
        request.conditions.validate();spec=self.simulator.spec;params=spec.validate(request.design_parameters)
        domain=yaml.safe_load((PROJECT_ROOT/'configs/smc_mvp_space.yaml').read_text(encoding='utf-8'))
        initial=spec.validate(domain.get('fixed_overrides',{}));bounds=domain['active_variables']
        if any(params[k]!=v for k,v in initial.items() if k not in ACTIVE_PARAMETERS):raise ValueError('Fixed SMC parameter changed')
        if any(not lo-1e-12<=params[k]<=hi+1e-12 for k,(lo,hi) in bounds.items()):raise ValueError('Outside five-variable design domain')
        return params

    def validate_netlist(self,path):
        path=Path(path)
        if not path.is_file():return ValidationResult(False,('Netlist file not found',),'Static file checks only')
        text=path.read_text(encoding='utf-8');reasons=[]
        for pattern in [r'(?im)^\.control\s*$',r'(?im)^\.endc\s*$',r'(?im)^\.end\s*$']:
            if len(re.findall(pattern,text))!=1:reasons.append('Expected one complete ngspice control/end block')
        for match in re.finditer(r'(?im)^\s*\.(?:include|inc|lib)\s+(?:"([^"]+)"|\x27([^\x27]+)\x27|(\S+))',text):
            include=Path(next(v for v in match.groups() if v))
            if not include.is_absolute():include=path.parent/include
            if not include.is_file():reasons.append('Referenced include file is missing')
        return ValidationResult(not reasons,tuple(reasons),'Static structure/include checks; real ngspice still required')

    def prepare_netlist(self,request,workdir):
        params=self._validate_request(request);folder=Path(workdir).resolve()
        if folder.exists() and any(folder.iterdir()):raise FileExistsError('Refusing to overwrite prepared netlist directory')
        folder.mkdir(parents=True,exist_ok=True)
        parameter=folder/'design.spice';parameter.write_text(''.join(f'.param {k}={v}\n' for k,v in params.items()),encoding='utf-8')
        netlist=folder/'testbench.cir';netlist.write_text(self.simulator._netlist(folder,request.conditions),encoding='utf-8')
        validation=self.validate_netlist(netlist)
        if not validation.valid:raise ValueError('; '.join(validation.reasons))
        return PreparedNetlist('ngspice',str(netlist),str(parameter),digest(netlist),self.simulator.protocol)

    def simulate(self,request,*,use_cache=True):
        availability=self.detect_availability()
        if not availability.execution_enabled:raise BackendUnavailableError(availability)
        params=self._validate_request(request)
        # Original simulator, cache, measurement definition and budget stay intact.
        raw=self.simulator.simulate(params,request.conditions,seed=request.seed,use_cache=use_cache)
        return self.parse_result(raw)

    def parse_result(self,raw):
        raw=json.loads(Path(raw).read_text(encoding='utf-8')) if isinstance(raw,(str,Path)) else raw
        if raw.get('circuit')!='amp_smc' or not raw.get('ngspice') or not str(raw.get('adapter','')).startswith('single_condition_v3_'):
            raise ValueError('Not an existing supported ngspice record')
        run=Path(raw['run_dir']);metrics=raw.get('metrics',{});condition=raw['conditions']
        names=['result.json','ngspice.log','operating_point.raw','ac_curve.dat','metrics_dc.dat','testbench.cir','design.spice']
        files={name:digest(run/name) for name in names if (run/name).is_file()}
        model_hash=raw.get('pdk_content_hash') or raw.get('pdk_hash')
        if not model_hash:raise ValueError('Device model identity missing from raw record')
        hash_kind='normalized_content_sha256' if raw.get('pdk_content_hash') else 'historical_raw_bytes_sha256'
        identity={'circuit':raw['circuit'],'parameters':raw['params'],'conditions':condition,'pdk':model_hash,'hash_kind':hash_kind,
                  'testbench':raw['adapter'],'executable_hash':raw.get('executable_hash')}
        return SimulationResult(circuit_id=raw['circuit'],design_parameters=dict(raw['params']),simulator_name='ngspice',
          simulator_version=raw['ngspice'],pdk_id='SKY130',pdk_version=None,model_hash=model_hash,
          netlist_hash=files.get('testbench.cir'),testbench_version=raw['adapter'],process_corner=condition['process'],
          voltage=condition['voltage'],temperature=condition['temperature_c'],gain=metrics.get('gain_db'),ugf=metrics.get('ugbw_hz'),
          phase_margin=metrics.get('phase_margin_deg'),power=metrics.get('power_mw'),output_deviation=metrics.get('offset_v'),
          simulation_status=raw['status'].upper(),runtime=raw['elapsed_s'],raw_log=str(run/'ngspice.log'),
          verification_evidence={'kind':'real_ngspice_process','run_id':raw['run_id'],'raw_result':str(run/'result.json'),
             'files_sha256':files,'cache_hit':raw['cache_hit'],'legacy_normalized_netlist_hash':raw['netlist_sha256'],'reliability':assess_evidence(raw),
             'measurement_definition':'gain@0.1Hz; single unity crossing; upstream injected phase; -VDD*Isupply in mW; Vout-VDD/4',
             'model_hash_kind':hash_kind,'upstream_sha':raw.get('upstream_sha'),
             'pdk_version_note':'Source PDK revision not supplied; hash kind is explicit; historical raw hash is not asserted equal to a normalized hash',
             'cross_simulator_equivalence':'NOT_VALIDATED'},
          cache_identity=hashlib.sha256(json.dumps({'simulator':'ngspice','version':raw['ngspice'],'design':identity},sort_keys=True).encode()).hexdigest())

    def validate_result(self,result):
        if result.simulator_name!='ngspice':return ValidationResult(False,('Wrong simulator provenance',),'Real ngspice only')
        try:
            evidence=result.verification_evidence;path=Path(evidence['raw_result']);run=path.parent
            if evidence['kind']!='real_ngspice_process':raise ValueError('Unverified evidence kind')
            for name,expected in evidence['files_sha256'].items():
                if name not in ('result.json','ngspice.log','operating_point.raw','ac_curve.dat','metrics_dc.dat','testbench.cir','design.spice'):raise ValueError('Unexpected evidence file')
                if digest(run/name)!=expected:raise ValueError('Raw evidence hash changed')
            raw=json.loads(path.read_text(encoding='utf-8'));normalized=self.parse_result(raw)
            # A cache lookup is not another physical run. Its source record still
            # has cache_hit=false; only this lookup annotation may differ.
            if not isinstance(evidence.get('cache_hit'),bool):raise ValueError('Invalid cache lookup annotation')
            normalized.verification_evidence['cache_hit']=evidence['cache_hit']
            if result.to_dict()!=normalized.to_dict():raise ValueError('Normalized record differs from raw evidence')
            reliability=assess_evidence(raw)
            return ValidationResult(reliability['measurement_valid'],tuple(reliability['reasons']),'Original OP/AC/log checks; numeric feasibility assessed separately')
        except (OSError,ValueError,KeyError,TypeError) as exc:return ValidationResult(False,(str(exc),),'Raw evidence validation failed')


class AlpsBackend(SimulatorBackend):
    """Reserved commercial integration boundary, never an operational ALPS driver."""
    def __init__(self,executable=None,official_manual=None):
        self.executable=executable or os.getenv('ANALOGPILOT_ALPS_EXECUTABLE');self.official_manual=official_manual

    def detect_availability(self):
        detected=bool(self.executable and Path(self.executable).is_file())
        return BackendAvailability('alps',detected,False,'NOT_VERIFIED',False,
          ('Official runtime/command/output interface not obtained or verified','Legal license checkout not verified',
           'SKY130 and SMC equivalence not verified'),str(self.executable) if self.executable else None)

    def get_version(self):return None  # No invented --version option.

    def get_capabilities(self):
        return SimulatorCapabilities('alps',(),False,'RESERVED_INTERFACE_ONLY',
          ('operating_point','dc','ac','transient','corner'),
          ('https://www.empyrean.com.cn/f/image/20190702/1562043761631405.pdf',))

    def _unavailable(self):raise BackendUnavailableError(self.detect_availability())
    def validate_netlist(self,path):return ValidationResult(False,('Official ALPS dialect/parser not verified',),'No commercial syntax check performed')
    def prepare_netlist(self,request,workdir):self._unavailable()
    def simulate(self,request,*,use_cache=True):self._unavailable()
    def parse_result(self,raw):self._unavailable()
    def validate_result(self,result):return ValidationResult(False,('No verified ALPS result parser or raw-evidence contract',),'Commercial execution not verified')


def create_backend(name,config_path=None,*,output_root=None):
    path=Path(config_path or PROJECT_ROOT/'configs/simulators.yaml')
    configuration=yaml.safe_load(path.read_text(encoding='utf-8'))
    if configuration.get('schema_version')!=1:raise ValueError('Unsupported simulator configuration schema')
    if name not in ('ngspice','alps'):raise ValueError('Unknown simulator backend; no implicit fallback')
    settings=dict(configuration['backends'][name])
    allowed={'executable','timeout_s','ac_points_per_decade'} if name=='ngspice' else {'executable','official_manual'}
    if set(settings)-allowed:raise ValueError('Unsupported backend configuration keys')
    return NgspiceBackend(output_root=output_root,**settings) if name=='ngspice' else AlpsBackend(**settings)


def list_backends(config_path=None):
    return [{**asdict(create_backend(name,config_path).detect_availability()),
             'capabilities':asdict(create_backend(name,config_path).get_capabilities())} for name in ('ngspice','alps')]


def preflight_cross_validation(config_path=None):
    """Reserved coordinator gate. Does not execute either backend."""
    states=list_backends(config_path)
    blocked=[s for s in states if not s['execution_enabled']]
    return {'mode':'cross','status':'BLOCKED' if blocked else 'INTERFACE_RESERVED',
      'backends':states,'real_simulations_executed':0,'paired_metrics':None,
      'reason':'Commercial driver and model equivalence require future verified implementation; no fallback or paired result is generated'}
