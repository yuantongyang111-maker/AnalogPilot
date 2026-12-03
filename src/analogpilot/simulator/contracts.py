"""Simulator-neutral contracts. No commercial runtime dependency."""
from dataclasses import asdict,dataclass,field
from typing import Any
from .ngspice import Conditions

ACTIVE_PARAMETERS=('W_M8','M_M11','M_M23','I_Ib','M_C0')
METRIC_UNITS={'gain':'dB','ugf':'Hz','phase_margin':'degree','power':'mW','output_deviation':'V'}


@dataclass(frozen=True)
class BackendAvailability:
    simulator_name:str
    executable_detected:bool
    execution_enabled:bool
    license_status:str
    interface_verified:bool
    reasons:tuple[str,...]=()
    executable:str|None=None


@dataclass(frozen=True)
class SimulatorCapabilities:
    simulator_name:str
    verified_analyses:tuple[str,...]
    pvt_supported:bool
    implementation_status:str
    vendor_declared_analyses:tuple[str,...]=()
    source_urls:tuple[str,...]=()


@dataclass(frozen=True)
class SimulationRequest:
    circuit_id:str='amp_smc'
    design_parameters:dict[str,float]=field(default_factory=dict)
    conditions:Conditions=field(default_factory=Conditions)
    seed:int|None=None


@dataclass(frozen=True)
class PreparedNetlist:
    simulator_name:str
    netlist_path:str
    parameter_path:str
    netlist_hash:str
    testbench_version:str
    validation_scope:str='Static preparation only; no simulator execution or syntax signoff'


@dataclass(frozen=True)
class ValidationResult:
    valid:bool
    reasons:tuple[str,...]
    evidence_scope:str


@dataclass
class SimulationResult:
    circuit_id:str
    design_parameters:dict[str,float]
    simulator_name:str
    simulator_version:str|None
    pdk_id:str
    pdk_version:str|None
    model_hash:str|None
    netlist_hash:str|None
    testbench_version:str
    process_corner:str
    voltage:float
    temperature:float
    gain:float|None
    ugf:float|None
    phase_margin:float|None
    power:float|None
    output_deviation:float|None
    simulation_status:str
    runtime:float
    raw_log:str|None
    verification_evidence:dict[str,Any]
    cache_identity:str
    metric_units:dict[str,str]=field(default_factory=lambda:dict(METRIC_UNITS))

    def to_dict(self):return asdict(self)


class BackendUnavailableError(RuntimeError):
    """A selected backend cannot run. Never implies a fallback was performed."""
    def __init__(self,availability:BackendAvailability):
        self.availability=availability
        super().__init__(f"{availability.simulator_name}: "+'; '.join(availability.reasons))
