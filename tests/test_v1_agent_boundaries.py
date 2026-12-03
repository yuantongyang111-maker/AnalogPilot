import json
from unittest.mock import patch
from analogpilot.agent.spec_extraction import extract_intent
from analogpilot.agent.tools import ToolExecutor
from analogpilot.agent.schemas import DesignIntent


class Fixture:
    def __init__(self,fields):self.fields=fields
    def complete(self,messages,tools):
        return {'tool_calls':[{'function':{'name':'submit_spec','arguments':json.dumps(self.fields)}}]},None


def test_extraction_guard_rejects_relaxed_explicit_requirement():
    r=extract_intent('增益至少100 dB、带宽至少2 MHz',Fixture({'gain_db_min':80,'ugbw_hz_min':2e6}),semantic_guard=True)
    assert r['status']=='invalid' and r['intent'] is None


def test_extraction_guard_preserves_units_power_and_budget():
    r=extract_intent('增益至少80 dB、带宽至少1 MHz、功耗不超过200 uW，最多10次真实SPICE',
       Fixture({'gain_db_min':80,'ugbw_hz_min':1e6,'power_mw_max':.2,'max_real_calls':10}),semantic_guard=True)
    assert r['status']=='parsed' and r['intent']['power_mw_max']==.2 and r['intent']['max_real_calls']==10


def test_incomplete_units_need_clarification_before_execution():
    r=extract_intent('增益80、带宽1',Fixture({'gain_db_min':80,'ugbw_hz_min':1e6}),semantic_guard=True)
    assert r['status']=='needs_clarification' and r['intent'] is None


def test_explicit_pvt_tool_preflights_all_corners(tmp_path):
    ex=ToolExecutor(DesignIntent(max_real_calls=1,pvt_conditions=[{'process':'ss'}]),tmp_path/'pvt')
    with patch('analogpilot.agent.tools.NgspiceSimulator') as simulator:
        r=ex.execute('verify_pvt',{'params':{'I_Ib':3e-5}})
        assert r['pvt_status']=='INCOMPLETE' and r['result_state']=='BUDGET_EXHAUSTED'
        assert ex.real_calls==0 and not simulator.called


def test_plain_mode_cannot_obtain_history_by_direct_tool(tmp_path):
    ex=ToolExecutor(DesignIntent(),tmp_path/'plain',history_enabled=False)
    r=ex.execute('retrieve_historical_designs',{})
    assert r['status']=='error' and 'disabled' in r['error']


def test_design_agent_cannot_bypass_optimizer_with_manual_candidate(tmp_path):
    from analogpilot.circuits import CircuitSpec
    ex=ToolExecutor(DesignIntent(),tmp_path/'origin',require_optimization_origin=True)
    # Protocol fixture only, deliberately no invented performance or SPICE run.
    ex.verifications['fixture_never_simulated']={'params':CircuitSpec().validate(),
        'conditions':{'process':'tt','voltage':1.8,'temperature_c':27},'circuit':'amp_smc'}
    result=ex.execute('generate_report',{'verification_id':'fixture_never_simulated'})
    assert result['status']=='error' and 'cannot bypass optimization' in result['error']
    assert not (ex.out/'design_report.json').exists()


def test_agent_cannot_raise_frozen_search_subbudget(tmp_path):
    ex=ToolExecutor(DesignIntent(budget=8,max_real_calls=10),tmp_path/'budget')
    with patch('analogpilot.agent.tools.OptimizationRunner') as optimizer:
        result=ex.execute('optimize_design',{'budget':9})
        assert result['status']=='error' and 'frozen search budget' in result['error']
        assert ex.real_calls==0 and not optimizer.called
    schema=next(s['function']['parameters'] for s in ex.schemas() if s['function']['name']=='optimize_design')
    assert schema['properties']['budget']['default']==8 and schema['properties']['budget']['maximum']==8
