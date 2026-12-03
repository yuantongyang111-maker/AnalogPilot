"""State and trust-boundary tests; no fabricated simulation performance."""
import hashlib
import json
import threading
import time
from unittest.mock import patch
import pytest
from analogpilot.workbench.service import WorkbenchService,TaskCancelled
from analogpilot.agent.tools import ToolExecutor
from analogpilot.agent.schemas import DesignIntent


@pytest.fixture
def service(tmp_path):
    value=WorkbenchService(tmp_path/'workspace')
    yield value
    value.pool.shutdown(wait=True,cancel_futures=True)


def wait_job(service,jid):
    for _ in range(100):
        job=service.job(jid)
        if job['state'] not in ('QUEUED','RUNNING','CANCEL_REQUESTED'):return job
        time.sleep(.03)
    raise AssertionError('Background task did not reach a terminal state')


def test_chat_and_form_share_versioned_canonical_draft(service):
    session=service.create_session();session=service.chat(session['id'],'增益至少80 dB、带宽至少1 MHz')
    draft=session['draft'];draft['intent']['gain_db_min']=100
    updated=service.update_draft(session['id'],draft,expected_version=draft['version'])
    card=updated['messages'][-1]
    assert card['config_snapshot']==updated['draft'] and card['config_snapshot']['intent']['gain_db_min']==100
    with pytest.raises(ValueError,match='版本'):service.update_draft(session['id'],draft,expected_version=1)


def test_invalid_units_are_persisted_as_error_not_silent_defaults(service):
    s=service.create_session();s=service.chat(s['id'],'增益至少100、带宽至少2 MHz')
    assert s['messages'][-1]['kind']=='error' and not s['jobs']


def test_unavailable_backend_never_starts_a_worker(service):
    s=service.create_session();draft=s['draft'];draft['backend']='alps';s=service.update_draft(s['id'],draft)
    with pytest.raises(ValueError,match='不可执行'):service.start(s['id'])
    assert not service.futures and not list((service.root/'jobs').iterdir())


def test_running_snapshot_survives_new_draft_edits(service):
    from analogpilot.surrogate.profiles import predict_profile
    entered=threading.Event();release=threading.Event()
    def gated(*args,**kwargs):
        entered.set();assert release.wait(5)
        return predict_profile(*args,**kwargs)
    s=service.create_session();draft=s['draft'];draft['resolved_mode']='predict';s=service.update_draft(s['id'],draft)
    with patch('analogpilot.surrogate.profiles.predict_profile',side_effect=gated):
        job=service.start(s['id']);assert entered.wait(5)
        try:
            path=service.root/'jobs'/job['id']/'snapshot.json';before=hashlib.sha256(path.read_bytes()).hexdigest()
            current=service.session(s['id']);current['draft']['intent']['gain_db_min']=110;service.update_draft(s['id'],current['draft'])
            assert before==hashlib.sha256(path.read_bytes()).hexdigest()
            assert service.job(job['id'])['snapshot']['draft']['intent']['gain_db_min']==80
        finally:release.set()
        result=wait_job(service,job['id'])
    assert result['state']=='COMPLETED' and result['result']['verified_by_spice'] is False and result['real_calls']==0


def test_cancellation_preserves_snapshot_and_does_not_claim_failure_measurements(service):
    from analogpilot.surrogate.profiles import predict_profile
    entered=threading.Event();release=threading.Event()
    def gated(*a,**kw):entered.set();release.wait(5);return predict_profile(*a,**kw)
    s=service.create_session();s['draft']['resolved_mode']='predict';service.update_draft(s['id'],s['draft'])
    with patch('analogpilot.surrogate.profiles.predict_profile',side_effect=gated):
        job=service.start(s['id']);assert entered.wait(5);service.cancel(job['id']);release.set();result=wait_job(service,job['id'])
    assert result['state']=='CANCELLED' and result['result'] is None and result['real_calls']==0


def test_optional_cancel_hook_stops_before_tool_dispatch(tmp_path):
    def stop():raise TaskCancelled('unit-only cancellation before any tool')
    executor=ToolExecutor(DesignIntent(),tmp_path/'executor',cancellation_check=stop)
    with patch.object(executor,'_execute') as tool:
        with pytest.raises(TaskCancelled):executor.execute('get_circuit_spec',{})
        assert not tool.called


def test_history_roundtrip_and_parameter_import_cannot_import_performance(service):
    s=service.create_session();s=service.import_parameters(s['id'],{'params':{'I_Ib':2e-5},'metrics':{'power_mw':999}})
    restored=service.session(s['id'])
    assert restored['draft']['params']['I_Ib']==2e-5 and not restored['jobs']
    assert 'metrics' not in restored['draft']
    with pytest.raises(ValueError):service.import_parameters(s['id'],{'circuit':'amp_cfcc','params':{'I_Ib':2e-5}})


def test_completed_newer_spec_does_not_reactivate_an_older_draft_card(service):
    s=service.create_session();s=service.chat(s['id'],'增益至少80 dB、带宽至少1 MHz')
    original=json.loads(json.dumps(s['messages'][-1]))
    s=service.chat(s['id'],'预测当前器件参数性能','predict')
    job=service.start(s['id']);assert wait_job(service,job['id'])['state']=='COMPLETED'
    s=service.session(s['id']);s['draft']['intent']['gain_db_min']=110
    s=service.update_draft(s['id'],s['draft'])
    assert s['messages'][1]==original
    bound=next(m for m in s['messages'] if m.get('job_id')==job['id'] and m['kind']=='spec')
    assert bound['config_snapshot']['intent']['gain_db_min']==80
