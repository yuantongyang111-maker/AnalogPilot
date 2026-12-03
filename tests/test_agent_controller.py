"""Protocol fault injection only: no model, network or simulated SPICE metrics."""
import json
import pytest

pytest.importorskip('pydantic')
from analogpilot.agent.llm import run_agent
from analogpilot.agent.tools import ToolExecutor


def call(name, arguments, call_id='step'):
    return {'id':call_id,'type':'function',
            'function':{'name':name,'arguments':arguments}}


class FixtureClient:
    def __init__(self, replies):
        self.replies=iter(replies)

    def complete(self, messages, tools):
        reply=next(self.replies)
        if isinstance(reply,Exception): raise reply
        return reply,{'total_tokens':7}


def test_provider_failure_preserves_completed_events_and_redacts_error(tmp_path):
    client=FixtureClient([
        {'role':'assistant','tool_calls':[call('list_circuits','{}')]},
        RuntimeError('secret-key-must-not-be-written')])
    result=run_agent('增益至少80 dB',client,output=tmp_path/'fault')
    assert result['status']=='incomplete'
    assert result['stop_reason']=='controller_error'
    assert result['provider_attempts']==2
    assert result['provider_responses']==1
    assert result['real_calls']==0 and result['real_llm_used'] is False
    assert result['usage']==[{'total_tokens':7}]
    assert json.loads((tmp_path/'fault/tool_events.jsonl').read_text(encoding='utf-8'))['tool']=='list_circuits'
    for path in (tmp_path/'fault').iterdir():
        assert 'secret-key-must-not-be-written' not in path.read_text(encoding='utf-8')
    assert len(json.loads((tmp_path/'fault/conversation.json').read_text(encoding='utf-8')))==4


@pytest.mark.parametrize('arguments',['{broken','[]','null'])
def test_invalid_arguments_never_execute_a_default_design(tmp_path,monkeypatch,arguments):
    def forbidden(*args): raise AssertionError('Invalid arguments reached executor')
    monkeypatch.setattr(ToolExecutor,'execute',forbidden)
    client=FixtureClient([
        {'role':'assistant','tool_calls':[call('simulate_circuit',arguments)]},
        {'role':'assistant','content':'stopped'}])
    result=run_agent('增益至少80 dB',client,output=tmp_path/'malformed')
    assert result['stop_reason']=='model_stopped_without_report'
    assert result['failure'] is None and result['real_calls']==0
    assert result['controller_events'][0]['status']=='error'


def test_invalid_envelope_prevents_partial_turn_execution(tmp_path):
    client=FixtureClient([{'role':'assistant','tool_calls':[
        call('list_circuits','{}'),call('list_circuits','{}')]}])
    result=run_agent('增益至少80 dB',client,output=tmp_path/'duplicate')
    assert result['stop_reason']=='controller_error'
    assert not (tmp_path/'duplicate/tool_events.jsonl').exists()


def test_completion_reminder_is_bounded_and_cannot_release_text(tmp_path):
    client=FixtureClient([{'role':'assistant','content':'Please verify this yourself.'}]*2)
    result=run_agent('增益至少80 dB',client,output=tmp_path/'reminder',completion_reminders=1)
    assert result['completion_reminders_used']==1
    assert result['provider_attempts']==2
    assert result['status']=='incomplete' and result['report'] is None
    assert result['real_calls']==0 and result['stop_reason']=='model_stopped_without_report'


def test_rag_prefetch_is_explicit_and_plain_mode_has_none(tmp_path,monkeypatch):
    executed=[]
    def retrieve(executor,name,arguments):
        executed.append((name,arguments['include_history']))
        return {'status':'ok','knowledge':[],'verified_history':[]}
    monkeypatch.setattr(ToolExecutor,'execute',retrieve)
    stop={'role':'assistant','content':'stopped'}
    rag=run_agent('增益至少80 dB',FixtureClient([stop]),mode='rag',
                  output=tmp_path/'rag',prefetch_rag=True)
    plain=run_agent('增益至少80 dB',FixtureClient([stop]),mode='plain',
                    output=tmp_path/'plain',prefetch_rag=True)
    assert executed==[('retrieve_design_knowledge',False)]
    assert rag['rag_prefetch_enabled'] and not plain['rag_prefetch_enabled']
    assert not rag['real_llm_used'] and not plain['real_llm_used']


def test_report_finalization_prevents_later_tools_in_same_turn(tmp_path,monkeypatch):
    # Stub only the executor state transition; this is not a verified design.
    executed=[]
    def finalize(executor,name,arguments):
        executed.append(name)
        assert name=='generate_report'
        executor.last_report={'status':'fixture_report_no_spice'}
        return executor.last_report
    monkeypatch.setattr(ToolExecutor,'execute',finalize)
    client=FixtureClient([{'role':'assistant','tool_calls':[
        call('generate_report','{"verification_id":"fixture"}','report'),
        call('simulate_circuit','{}','extra')]}])
    result=run_agent('增益至少80 dB',client,output=tmp_path/'finalized')
    assert executed==['generate_report']
    assert result['stop_reason']=='report_generated'
    assert result['controller_events'][-1]['status']=='error'
