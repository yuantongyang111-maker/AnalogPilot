"""Trust-boundary tests for the additive parsed-model orchestration mode."""
import json
from unittest.mock import patch
from analogpilot.agent.llm_workflow import run_llm_workflow


class Fixture:
    def __init__(self,fields):self.fields=fields
    def complete(self,messages,tools):
        return {'tool_calls':[{'function':{'name':'submit_spec','arguments':json.dumps(self.fields)}}]},None


def test_rejected_model_extraction_cannot_start_numerical_workflow(tmp_path):
    with patch('analogpilot.agent.llm_workflow.run_design') as numerical:
        r=run_llm_workflow('增益至少100 dB、带宽至少2 MHz',
           Fixture({'gain_db_min':80,'ugbw_hz_min':2e6}),output=tmp_path/'bad')
        assert r['result_state']=='INVALID_REQUEST' and r['real_calls']==0
        assert not numerical.called and r['real_llm_used'] is False


def test_explicit_limits_survive_larger_ui_caps_and_pvt_is_not_removed(tmp_path):
    fields={'gain_db_min':80,'ugbw_hz_min':1e6,'power_mw_max':.2,'max_real_calls':10}
    with patch('analogpilot.agent.llm_workflow.run_design',return_value={'status':'fixture_no_simulation','real_calls':0}) as numerical:
        run_llm_workflow('增益至少80 dB、带宽至少1 MHz、功耗不超过0.2 mW，最多10次真实SPICE',
          Fixture(fields),output=tmp_path/'limits',execution_overrides={'max_real_calls':20,'power_mw_max':.8,
                                      'pvt_conditions':[{'process':'ss','voltage':1.62,'temperature_c':85}]})
        intent=numerical.call_args.args[0]
        assert intent.max_real_calls==10 and intent.power_mw_max==.2
        assert intent.pvt_conditions[0].process=='ss' and intent.pvt_conditions[0].voltage==1.62
