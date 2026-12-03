from typing import Literal
from pydantic import BaseModel,ConfigDict,Field


class StrictModel(BaseModel):
    model_config=ConfigDict(extra='forbid',allow_inf_nan=False)


class DesignIntent(StrictModel):
    circuit: Literal['amp_smc']='amp_smc'
    gain_db_min: float=Field(default=80,ge=0,le=200)
    ugbw_hz_min: float=Field(default=1e6,gt=0,le=1e9)
    phase_margin_min: float=Field(default=60,ge=0,le=120)
    offset_abs_max_v: float=Field(default=.01,gt=0,le=.1)
    process: Literal['tt','ss','ff','sf','fs']='tt'
    voltage: float=Field(default=1.8,ge=1.62,le=1.95)
    temperature_c: float=Field(default=27,ge=-40,le=125)
    budget: int=Field(default=16,ge=8,le=64)
    seed: int=Field(default=42,ge=0,le=100000)
    power_mw_max: float | None=Field(default=None,gt=0,le=1000)
    objective: Literal['min_power']='min_power'
    max_real_calls: int | None=Field(default=None,ge=1,le=256)
    optimization_method: Literal['bo','bo_status','bo_risk','random','sobol','ga']='bo'
    pvt_conditions: list['PVTArguments']=Field(default_factory=list,max_length=12)

    def specification(self):
        config={'id':'interactive_request','circuit':self.circuit,'domain':'configs/smc_mvp_space.yaml',
                'conditions':{'process':self.process,'voltage':self.voltage,'temperature_c':self.temperature_c},
                'constraints':{'gain_db':{'min':self.gain_db_min},'ugbw_hz':{'min':self.ugbw_hz_min},
                  'phase_margin_deg':{'min':self.phase_margin_min,'max':120},
                  'offset_v':{'min':-self.offset_abs_max_v,'max':self.offset_abs_max_v}},
                'objective':{'metric':'power_mw','direction':'min'},'required_status':'ok'}
        if self.power_mw_max is not None: config['constraints']['power_mw']={'max':self.power_mw_max}
        return config


class Empty(StrictModel): pass
class CircuitArguments(StrictModel):
    circuit: Literal['amp_smc','amp_cfcc']='amp_smc'
class DesignArguments(CircuitArguments):
    params: dict[str,float]=Field(default_factory=dict)
class PVTArguments(StrictModel):
    process: Literal['tt','ss','ff','sf','fs']='tt'
    voltage: float=Field(default=1.8,ge=1.62,le=1.95)
    temperature_c: float=Field(default=27,ge=-40,le=125)
class VerificationArguments(DesignArguments):
    conditions: PVTArguments | None=None
    max_retries: int=Field(default=0,ge=0,le=1)
class PVTVerificationArguments(DesignArguments):
    max_retries: int=Field(default=0,ge=0,le=1)
class HistoryArguments(StrictModel):
    limit: int=Field(default=5,ge=1,le=20)
    include_failures: bool=False
    failures_only: bool=False
class PredictionArguments(DesignArguments):
    interval_mode: Literal['raw','joint_conformal']='raw'
class RetrieveArguments(StrictModel):
    query: str=Field(min_length=1,max_length=2000)
    limit: int=Field(default=4,ge=1,le=10)
    include_history: bool=True
class OptimizeArguments(StrictModel):
    method: Literal['bo','bo_status','bo_risk','random','sobol','ga']='bo'
    budget: int=Field(default=16,ge=8,le=64)
class ReportArguments(StrictModel):
    verification_id: str=Field(min_length=1)
    verification_ids: list[str]=Field(default_factory=list,max_length=12)


TOOL_SCHEMAS={
    'list_circuits':Empty,'get_circuit_spec':CircuitArguments,'validate_design':DesignArguments,
    'simulate_circuit':DesignArguments,'predict_performance':PredictionArguments,
    'optimize_design':OptimizeArguments,'verify_design':VerificationArguments,'verify_pvt':PVTVerificationArguments,
    'assess_simulation_risk':DesignArguments,'retrieve_historical_designs':HistoryArguments,
    'retrieve_design_knowledge':RetrieveArguments,'generate_report':ReportArguments}

DesignIntent.model_rebuild()
