"""Structured extraction validation fixtures; not real-model accuracy results."""
import json
import pytest

pytest.importorskip('pydantic')
from analogpilot.agent.spec_extraction import extract_intent


class FixtureClient:
    def __init__(self,arguments,name='submit_spec'):
        self.arguments,self.name=arguments,name

    def complete(self,messages,tools):
        assert len(tools)==1 and tools[0]['function']['name']=='submit_spec'
        return {'role':'assistant','tool_calls':[{'function':{
            'name':self.name,'arguments':json.dumps(self.arguments)}}]},None


def test_validated_fields_preserve_offset_and_server_budget():
    result=extract_intent('fixture',FixtureClient({'gain_db_min':90,'offset_abs_max_v':.002}),budget=8,seed=5)
    assert result['status']=='parsed'
    assert result['intent']['gain_db_min']==90 and result['intent']['offset_abs_max_v']==.002
    assert result['intent']['budget']==8 and result['intent']['seed']==5
    assert result['intent']['voltage']==1.8
    assert 'voltage' in result['defaulted_fields']


@pytest.mark.parametrize('fields',[{'voltage':-1.8},{'ugbw_hz_min':-1e6},{'budget':64}])
def test_model_fields_never_flip_sign_or_override_budget(fields):
    result=extract_intent('fixture',FixtureClient(fields))
    assert result['status']=='invalid' and result['intent'] is None


def test_model_can_explicitly_decline_and_cannot_dispatch_numerical_tools():
    declined=extract_intent('fixture',FixtureClient({'is_supported':False,'reason':'LDO unsupported'}))
    assert declined['status']=='unsupported' and declined['intent'] is None
    wrong=extract_intent('fixture',FixtureClient({'budget':8},name='optimize_design'))
    assert wrong['status']=='invalid' and wrong['intent'] is None
