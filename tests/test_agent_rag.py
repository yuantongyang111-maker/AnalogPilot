import json
from pathlib import Path
import pytest

pytest.importorskip('pydantic')
from analogpilot.agent.parsing import parse_request
from analogpilot.agent.schemas import DesignIntent
from analogpilot.agent.tools import ToolExecutor
from analogpilot.rag import KnowledgeIndex


def test_parser_units_and_unsupported_topology():
    intent,_=parse_request('gain至少90 dB，UGBW至少2000 kHz，相位裕度至少65度')
    assert intent.gain_db_min==90
    assert intent.ugbw_hz_min==2e6
    assert intent.phase_margin_min==65
    assert parse_request('增益不低于80 dB')[0].gain_db_min==80
    with pytest.raises(ValueError): parse_request('设计LDO稳压器')
    with pytest.raises(ValueError): parse_request('优化CFCC放大器参数')
    with pytest.raises(ValueError): parse_request('自动完成版图布局布线并签核')


@pytest.mark.parametrize('query',[
    '增益至少-20 dB','带宽至少-1 MHz','VDD=-1.8 V','相位裕度至少−60度',
    'gain at most 80 dB','带宽不超过2 MHz','PM ≤ 60度',
    '功耗0.2 mW','功耗不超过-0.2mW的放大器','输入失调电压1 mV'])
def test_parser_rejects_negative_or_unsupported_explicit_constraints(query):
    with pytest.raises(ValueError): parse_request(query)


def test_explicit_upper_power_and_offset_are_supported_without_cross_constraint_leakage():
    intent,_=parse_request('增益至少80 dB、带宽至少1 MHz、相位裕度至少60度，功耗不超过200 uW，输入失调电压不超过1 mV')
    assert intent.power_mw_max==.2 and intent.offset_abs_max_v==.001
    assert intent.phase_margin_min==60 and intent.gain_db_min==80


def test_report_requires_server_verification_and_rejects_extra_arguments(tmp_path):
    executor=ToolExecutor(DesignIntent(),tmp_path/'request')
    result=executor.execute('generate_report',{'verification_id':'invented'})
    assert result['status']=='error'
    result=executor.execute('validate_design',{'params':{},'fake_metrics':{'gain':100}})
    assert result['status']=='error'
    assert executor.real_calls==0


def test_retrieval_citations_exist_and_point_into_sources():
    index=KnowledgeIndex()
    for hit in index.search('SKY130 电压 1.95 模型有效范围'):
        source=index.root/hit['source']
        assert source.exists()
        assert hit['line']<=len(source.read_text(encoding='utf-8').splitlines())
