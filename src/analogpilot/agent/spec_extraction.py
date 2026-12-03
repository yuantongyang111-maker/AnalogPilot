"""Single-call LLM specification extraction, separate from numerical tool execution."""
import json
from typing import Literal
from pydantic import Field
from .schemas import StrictModel,DesignIntent,PVTArguments


class ExtractedFields(StrictModel):
    is_supported: bool=True
    reason: str|None=None
    circuit: Literal['amp_smc']|None=None
    gain_db_min: float|None=None
    ugbw_hz_min: float|None=None
    phase_margin_min: float|None=None
    offset_abs_max_v: float|None=Field(default=None,description='Testbench output deviation limit relative to VDD/4 in volts; not general input-referred offset or supply voltage')
    process: Literal['tt','ss','ff','sf','fs']|None=None
    voltage: float|None=Field(default=None,description='Supply voltage VDD in volts; not input offset')
    temperature_c: float|None=None
    power_mw_max: float|None=None
    max_real_calls: int|None=None
    pvt_conditions: list[PVTArguments]|None=None
    needs_clarification: bool=False


def extract_intent(request,client,budget=8,seed=0,semantic_guard=False):
    """Never dispatches simulation tools. Invalid values remain errors, not repaired defaults."""
    tools=[{'type':'function','function':{'name':'submit_spec',
            'description':'Submit only explicitly stated requirements, normalized to dB/Hz/degrees/V/Celsius. '
                          'Do not invent missing fields. Use is_supported=false with a reason for unsupported requests.',
            'parameters':ExtractedFields.model_json_schema()}}]
    messages=[{'role':'system','content':
        'Extract the user request into submit_spec exactly once. Only SMC amplifier sizing is supported. '
        'Supported constraints: minimum gain0..200dB, minimum bandwidth>0 up to1GHz, '
        'minimum phase margin0..120degrees, positive absolute offset limit<=0.1V. '
        'PVT: tt/ss/ff/sf/fs, VDD1.62..1.95V, temperature-40..125C. '
        'Minimize power and explicit numeric maximum power are supported (normalize to mW). '
        'Maximum real SPICE attempts are max_real_calls, distinct from the server search budget. '
        'Upper gain/bandwidth/PM constraints are unsupported. '
        'Extract only explicitly stated PVT conditions. Mark needs_clarification for ambiguous units or missing gain/bandwidth. '
        'LDO/CFCC optimization/layout requests are unsupported. Convert units and preserve signs. '
        'Omit unstated fields; defaults are assigned later by trusted validation. Never simulate or optimize here.'},
        {'role':'user','content':request}]
    message,usage=client.complete(messages,tools)
    result={'request':request,'message':message,'usage':usage,'status':'invalid','fields':None,'intent':None}
    try:
        calls=message.get('tool_calls') or []
        if len(calls)!=1 or calls[0]['function']['name']!='submit_spec':
            raise ValueError('Expected one submit_spec call')
        fields=ExtractedFields.model_validate(json.loads(calls[0]['function']['arguments']))
        result['fields']=fields.model_dump(exclude_none=True)
        if not fields.is_supported:
            result.update(status='unsupported',reason=fields.reason)
            return result
        if fields.needs_clarification:
            result.update(status='needs_clarification',reason=fields.reason or 'Explicit requirements or units are missing')
            return result
        values=fields.model_dump(exclude_none=True,exclude={'is_supported','reason','needs_clarification'})
        intent=DesignIntent(**values,budget=budget,seed=seed)
        if semantic_guard:
            # This is an independent rejection guard, not a replacement parser:
            # the actual LLM-extracted values must preserve every recognized
            # explicit field. Never repair an incorrect model response silently.
            from .parsing import parse_request
            import math
            import re
            try: reference,defaults=parse_request(request,budget,seed)
            except ValueError:
                result.update(status='invalid',reason='Request fails independent physical/direction/unit guard')
                return result
            required={'gain_db_min','ugbw_hz_min'}
            if required.intersection(defaults):
                result.update(status='needs_clarification',reason='Specify gain in dB and bandwidth in Hz/kHz/MHz')
                return result
            explicit={k for k in ['gain_db_min','ugbw_hz_min','phase_margin_min','offset_abs_max_v','process','voltage','temperature_c'] if k not in defaults}
            if re.search(r'(?:功耗|power).*?\d',request,re.I):explicit.add('power_mw_max')
            calls=re.search(r'(?:最多|不超过|上限|at\s+most)\s*(\d+)\s*(?:次\s*)?(?:真实\s*)?(?:SPICE|仿真|simulations)',request,re.I)
            if calls and values.get('max_real_calls')!=int(calls.group(1)):
                result.update(status='invalid',reason='LLM changed or omitted explicit real-call budget')
                return result
            for key in explicit:
                expected=getattr(reference,key);actual=values.get(key)
                equal=(math.isclose(float(actual),float(expected),rel_tol=1e-9,abs_tol=1e-12) if isinstance(expected,(float,int)) and actual is not None else actual==expected)
                if not equal:
                    result.update(status='invalid',reason=f'LLM changed or omitted explicit requirement: {key}')
                    return result
            for key in ['phase_margin_min','offset_abs_max_v','process','voltage','temperature_c','power_mw_max']:
                if key not in explicit and key in values and values[key]!=getattr(reference,key):
                    result.update(status='invalid',reason=f'LLM invented an unstated requirement: {key}')
                    return result
            if not calls and values.get('max_real_calls') is not None:
                result.update(status='invalid',reason='LLM invented an unstated real-call budget')
                return result
            result['semantic_guard']='LLM values independently checked; no repaired field or substituted parser'
        result.update(status='parsed',intent=intent.model_dump(),
                      defaulted_fields=[k for k in DesignIntent.model_fields if k not in values and k not in ('budget','seed')])
    except (ValueError,KeyError,TypeError) as exc:
        result['error_type']=type(exc).__name__
        result['error']='Structured response or physical specification validation failed'
    return result
