"""Local Streamlit demo. Every released design comes from fresh real SPICE."""
from dataclasses import asdict
import json
from pathlib import Path
import os
import uuid
import altair as alt
import pandas as pd
import streamlit as st

from analogpilot.agent import run_workflow,run_design
from analogpilot.agent.parsing import parse_request
from analogpilot.agent.local import LocalChatClient
from analogpilot.agent.llm import run_agent
from analogpilot.agent.natural_language import run_natural_language
from analogpilot.agent.llm_workflow import run_llm_workflow
from analogpilot.agent.schemas import DesignIntent
from analogpilot.agent.tools import ToolExecutor
from analogpilot.circuits.registry import PROJECT_ROOT
from analogpilot.rag import KnowledgeIndex,DesignHistory
from analogpilot.simulator import Conditions
from analogpilot.verification import DesignSpecification

st.set_page_config(page_title='AnalogPilot',layout='wide')
st.title('AnalogPilot · 真实 SPICE 设计助手')
st.caption('SKY130 · SMC 放大器 · 五变量尺寸优化 · 400点/dec测量与真实ngspice复验')
workflow_tab,prediction_tab,optimization_tab,point_tab,knowledge_tab,experiment_tab=st.tabs(
    ['电路设计任务','性能预测','智能优化','真实验证','AI设计助手','实验与历史'])


def show_curve(directory):
    path=Path(directory)/'ac_curve.dat'
    if path.exists():
        data=pd.read_csv(path,sep=r'\s+',skiprows=1,names=['frequency_hz','gain_db','phase_deg'])
        left,right=st.columns(2)
        for column,field,title in [(left,'gain_db','增益 [dB]'),(right,'phase_deg','注入传递相位 [deg]')]:
            chart=alt.Chart(data).mark_line().encode(
                x=alt.X('frequency_hz:Q',scale=alt.Scale(type='log'),title='频率 [Hz]'),
                y=alt.Y(field+':Q',title=title),tooltip=['frequency_hz',field]).properties(height=240)
            column.altair_chart(chart,use_container_width=True)


def show_metrics(metrics):
    columns=st.columns(4)
    for column,key,label,unit in zip(columns,['gain_db','ugbw_hz','phase_margin_deg','power_mw'],
                                   ['增益','单位增益带宽','相位裕度','功耗'],[' dB',' MHz','°',' mW']):
        value=metrics.get(key)
        if value is not None:
            column.metric(label,f'{value/(1e6 if key=="ugbw_hz" else 1):.4g}{unit}')


with optimization_tab:
    st.write('本次任务的真实搜索记录；历史复用任务可直接进入最终验证。')
    live_progress=st.progress(0.)
    live_counts=st.empty()
    live_curve=st.empty()
    def update_search(event,trace):
        live_progress.progress(min(1.,event['evaluation']/st.session_state.get('active_search_budget',16)))
        live_counts.write({'已完成搜索调用':len(trace),'可行设计':sum(r['feasible'] for r in trace),
                           '测量失败或歧义':sum(r['status']!='ok' for r in trace)})
        frame=pd.DataFrame(trace).dropna(subset=['best_power_mw'])
        if not frame.empty: live_curve.line_chart(frame.set_index('evaluation')[['best_power_mw']])
    if 'workflow' in st.session_state:
        previous=st.session_state.workflow
        for trace_path in Path(previous['output_dir']).glob('optimization_*/trace.json'):
            trace=json.loads(trace_path.read_text(encoding='utf-8'))
            if trace: update_search(trace[-1],trace)
        st.write('本次总真实调用（含独立验证）：',previous['real_calls'])


with workflow_tab:
    request=st.text_area('设计需求',value='寻找增益至少80 dB、带宽至少1 MHz、相位裕度至少60度且功耗尽可能低的放大器',key='design_request')
    left,right=st.columns([2,1])
    with left:
        reuse=st.checkbox('查询已仿真的历史设计，并进行新的真实复验',value=True)
    with right:
        budget=st.selectbox('新搜索仿真预算',[8,16,24],index=1)
    mode=st.selectbox('执行方式',['deterministic','workflow','plain','rag','rag_history'],key='controller_mode',
                      format_func=lambda x: {'deterministic':'确定性工作流（无模型依赖）','workflow':'本地7B解析 + 确定性工具执行（推荐）','plain':'本地 Agent（实验）',
                      'rag':'本地 Agent + RAG','rag_history':'本地 Agent + RAG + 历史'}[x])
    input_mode=st.selectbox('需求输入方式',['自然语言','结构化规格'],key='request_mode')
    st.selectbox('已验收设计电路',['amp_smc'],key='task_circuit')
    fields=st.columns(4)
    gain_min=fields[0].number_input('最低增益 [dB]',0.,200.,80.,1.,key='task_gain')
    bandwidth_min=fields[1].number_input('最低UGBW [MHz]',.001,1000.,1.,.1,key='task_bandwidth')
    pm_min=fields[2].number_input('最低相位裕度 [°]',0.,120.,60.,1.,key='task_pm')
    maximum_calls=fields[3].number_input('真实调用总上限（含最终验证）',1,128,18,1,key='task_total_budget')
    power_enabled=st.checkbox('附加最大功耗约束',value=False,key='task_power_enabled')
    maximum_power=st.number_input('最大功耗 [mW]',.0001,100.,.2,.01,key='task_power')
    method=st.selectbox('数值优化方法',['bo','bo_status','bo_risk','random','sobol'],key='task_method')
    st.caption('目标为在满足约束后最小化功耗。风险模型当前独立验证证据不足，bo_risk保守回退为标准选点。')
    corners={'TT低压':{'voltage':1.62},'TT高压':{'voltage':1.95},'TT高温':{'temperature_c':85},
             'SS':{'process':'ss'},'FF':{'process':'ff'},
             'SS低压高温':{'process':'ss','voltage':1.62,'temperature_c':85},
             'FF高压低温':{'process':'ff','voltage':1.95,'temperature_c':-40}}
    pvt=st.multiselect('预声明额外验证工况（TT/1.8V/27°C始终验证）',list(corners),key='task_pvt')
    model_python=None
    if mode!='deterministic':
        model_python=st.text_input('本地模型 Python',value=os.getenv('ANALOGPILOT_LOCAL_PYTHON',r'F:\anaconda3\envs\new2\python.exe'))
        st.caption('使用已下载的 Qwen2.5-7B NF4，需要本地 CUDA 环境。模型可能无法完成任务；只导出经过真实复验的服务端报告。')
    st.caption('未指定项采用可查看的默认规格；正式对照中确定性流程完成率最高。')
    def current_intent():
        parsed=parse_request(request,budget)[0] if input_mode=='自然语言' else DesignIntent(gain_db_min=gain_min,
                 ugbw_hz_min=bandwidth_min*1e6,phase_margin_min=pm_min,budget=budget)
        values=parsed.model_dump()
        values.update(max_real_calls=maximum_calls,power_mw_max=maximum_power if power_enabled else parsed.power_mw_max,
                      optimization_method=method,pvt_conditions=[corners[k] for k in pvt])
        return DesignIntent.model_validate(values)
    if st.button('执行设计并真实验证',type='primary',key='workflow_run'):
        st.session_state.pop('workflow',None)
        try:
            intent=current_intent()
            st.session_state.active_search_budget=min(budget,maximum_calls-len(pvt)-2)
            with st.spinner('正在查询、计算与调用 ngspice…'):
                if mode=='deterministic' or (mode=='workflow' and input_mode=='结构化规格'):
                    result=run_design(intent,reuse_history=reuse,progress_callback=update_search)
                else:
                    out=PROJECT_ROOT/'experiments'/'interactive_local'/uuid.uuid4().hex
                    with LocalChatClient(model_python,out/'runtime',model_size='7B') as client:
                        if mode=='workflow':
                            result=run_llm_workflow(request,client,budget=budget,output=out/'task',reuse_history=reuse,
                              execution_overrides={'max_real_calls':maximum_calls,'power_mw_max':maximum_power if power_enabled else None,
                                   'optimization_method':method,'pvt_conditions':[corners[k] for k in pvt]},progress_callback=update_search)
                        elif input_mode=='自然语言':
                            result=run_natural_language(request,client,mode=mode,budget=budget,output=out/'task',
                              execution_overrides={'max_real_calls':maximum_calls,'power_mw_max':maximum_power if power_enabled else None,
                                   'optimization_method':method,'pvt_conditions':[corners[k] for k in pvt]})
                        else:
                            result=run_agent(request,client,mode=mode,budget=budget,output=out/'task',
                                             completion_reminders=1,prefetch_rag=True,intent=intent)
                    result['route']=mode
                    if mode!='workflow':result['metrics']=(result.get('report') or {}).get('metrics')
                    actual_intent=Path(result['output_dir'])/'intent.json'
                    if actual_intent.exists():result['intent']=json.loads(actual_intent.read_text(encoding='utf-8'))
                    if result.get('report'):
                        actual_output=Path(result['output_dir'])
                        result['report']={**result['report'],'json_path':str(actual_output/'design_report.json'),
                                          'report_path':str(actual_output/'design_report.md')}
                st.session_state.workflow=result
        except Exception as exc:
            st.error(str(exc))
    if 'workflow' in st.session_state:
        result=st.session_state.workflow
        st.write('结果：',result.get('result_state',result['status']),' · 路径：',result.get('route'),' · 本次真实调用：',result['real_calls'])
        st.json({'intent':result.get('intent'),'defaulted_fields':result.get('defaulted_fields')},expanded=False)
        if result.get('metrics'):
            show_metrics(result['metrics'])
            report_path=Path(result['report']['json_path'])
            report=json.loads(report_path.read_text( encoding='utf-8'))
            st.dataframe(pd.DataFrame([{'约束':k,'满足':v} for k,v in report['constraint_checks'].items()]),hide_index=True)
            if report.get('constraint_status'): st.json(report['constraint_status'],expanded=False)
            st.caption('仅在报告列明的工况验证；有限 PVT 通过率不等于统计良率。')
            st.dataframe(pd.DataFrame(report.get('pvt_verifications',[])),hide_index=True)
            with st.expander('电路参数与代理预测'):
                st.json(report['params'])
                st.json(result.get('prediction'))
            show_curve(Path(result['output_dir'])/'runs'/report['verification_id'])
            st.download_button('导出设计报告',Path(result['report']['report_path']).read_text(encoding='utf-8'),
                               file_name='analogpilot_design_report.md')
            st.download_button('导出结构化结果',report_path.read_text(encoding='utf-8'),file_name='analogpilot_design.json')

with prediction_tab:
    st.write('仅预测，不调用SPICE；区间满足约束仍不等于已验证可行。')
    if (PROJECT_ROOT/'experiments/v1_0/surrogate/test_evaluation.json').exists():
        st.caption('生产默认仍为35样本GP。256样本研究模型误差下降，但未通过冻结的零错放升级门槛；研究结果在“实验与历史”单列。')
    columns=st.columns(5)
    pw=columns[0].number_input('W_M8 [µm]',.5,3.,1.1,.1,key='predict_w')
    pm11=columns[1].number_input('M_M11',16,48,29,1,key='predict_m11')
    pm23=columns[2].number_input('M_M23',8,24,20,1,key='predict_m23')
    pib=columns[3].number_input('偏置 [µA]',5.,60.,5.05,.01,key='predict_ib')
    pcap=columns[4].number_input('M_C0',1,8,4,1,key='predict_cap')
    interval_mode=st.selectbox('区间方法',['raw','joint_conformal'],key='prediction_interval')
    if st.button('预测性能与测量风险',key='predict_run'):
        params={'W_M8':pw,'M_M11':pm11,'M_M23':pm23,'I_Ib':pib*1e-6,'M_C0':pcap}
        executor=ToolExecutor(DesignIntent())
        st.session_state.prediction=executor.execute('predict_performance',{'params':params,'interval_mode':interval_mode})
        st.session_state.prediction_risk=executor.execute('assess_simulation_risk',{'params':params})
    if 'prediction' in st.session_state:
        prediction=st.session_state.prediction
        st.write('预测判断：',prediction.get('prediction_state',prediction['status']))
        st.json(prediction)
        st.json(st.session_state.prediction_risk)
        st.caption('联合区间在23个ok盲测点命中23个，但平均宽3.95倍；不识别所有无效设计，不对BO挑选点承诺相同覆盖。')

with point_tab:
    with st.form('single_point'):
        columns=st.columns(5)
        w=columns[0].number_input('W_M8 [µm]',.5,3.,1.,.1)
        m11=columns[1].number_input('M_M11',16,48,32,1)
        m23=columns[2].number_input('M_M23',8,24,16,1)
        ib=columns[3].number_input('偏置 [µA]',5.,60.,30.,1.)
        cap=columns[4].number_input('M_C0',1,8,3,1)
        a,b,c=st.columns(3)
        process=a.selectbox('工艺角',['tt','ss','ff','sf','fs'])
        voltage=b.number_input('供电 [V]',1.62,1.95,1.8,.01)
        temperature=c.number_input('温度 [°C]',-40.,125.,27.,1.)
        submitted=st.form_submit_button('运行单点真实仿真')
    if submitted:
        try:
            intent=DesignIntent(process=process,voltage=voltage,temperature_c=temperature)
            executor=ToolExecutor(intent)
            params={'W_M8':w,'M_M11':m11,'M_M23':m23,'I_Ib':ib*1e-6,'M_C0':cap}
            with st.spinner('ngspice 仿真中…'):
                st.session_state.point_result=executor.execute('verify_design',{'params':params})
        except Exception as exc:
            st.error(str(exc))
    if 'point_result' in st.session_state:
        point=st.session_state.point_result
        st.write('仿真状态：',point['status'])
        if not point.get('reliability',{}).get('measurement_valid',False):
            st.warning('指标无效或存在歧义。以下原始提取值仅供诊断，不作为性能通过依据。')
        if point.get('metrics'):
            show_metrics(point['metrics']); st.json(point['constraint_checks'])
            show_curve(point['run_dir'])
        if point.get('error'): st.error(point['error'])

with experiment_tab:
    current=PROJECT_ROOT/'experiments/v1_0/optimization/analysis.json'
    if current.exists():
        evidence=json.loads(current.read_text(encoding='utf-8'))
        st.write('v1.0 · 三规格×五种子正式对照及历史复用消融')
        st.dataframe(pd.DataFrame([{'场景':r['scene'],'规格':r['spec'],'方法':r['method'],
             '最终真实成功':str(r['successes'])+'/5','条件可行功耗均值mW':(r['conditional_final_power_mw'] or {}).get('mean'),
             '达到固定目标':str(r['target_successes'])+'/5','真实调用':r['real_calls']} for r in evidence['groups']]),hide_index=True)
        st.caption('失败保留在成功率分母；功耗均值仅针对真实可行运行。状态法9/15成对胜出，未达到默认升级门槛。')
        for figure in ['optimization_curves.png','learning_curve.png','surrogate_parity.png','pvt_states.png']:
            path=PROJECT_ROOT/'docs/figures/v1_0'/figure
            if path.exists():st.image(str(path))
        st.write('生产模型与研究模型、名义通过与8角验证分别报告，未将研究指标当默认模型性能。')
    path=PROJECT_ROOT/'experiments/optimization/cold_v3/analysis.json'
    if path.exists():
        analysis=json.loads(path.read_text( encoding='utf-8'))
        st.write('固定规格 · 5种方法 ×5个种子 · 625次真实调用（含最终复验）')
        st.dataframe(pd.DataFrame(analysis['methods']).drop(columns=['first_feasible_calls']),hide_index=True)
        st.info('本次五种子：状态记忆三胜两负；均值受标准BO两个停滞案例影响，未证明普遍收益或达到同目标的调用数加速。')
        st.image(str(PROJECT_ROOT/'docs/figures/optimization_results.png'))
    st.image(str(PROJECT_ROOT/'docs/figures/surrogate_parity.png'))
    st.write('状态记忆最佳设计通过3/6、标准BO最佳通过4/6代表PVT工况；参考通过6/6，均不等同统计良率。')
    if (PROJECT_ROOT/'docs/figures/local_agent_results.png').exists():
        st.image(str(PROJECT_ROOT/'docs/figures/local_agent_results.png'))
        st.caption('4类规格 ×5优化器种子。历史采集至少877次，不计作免费；RAG没有稳定提高任务完成率。')

with knowledge_tab:
    query=st.text_input('检索电路知识',value='多交越相位裕度 ambiguous')
    if st.button('混合检索来源'):
        index=KnowledgeIndex()
        for hit in index.search(query):
            st.markdown(f'**{hit["citation"]}**'); st.write(hit['text'])
    st.write('设计需求解析与工具执行使用第一页；此处提供可核查的知识证据。')
    if st.button('解析当前自然语言规格（不仿真）',key='parse_intent'):
        try: st.json(parse_request(request,budget)[0].model_dump())
        except ValueError as exc: st.error(str(exc))
    st.caption('知识回答的事实可靠性尚有限，直接展示原文和来源；未将自由文本当成真实电路性能。')
    knowledge_python=st.text_input('可选知识解释模型 Python',value=os.getenv('ANALOGPILOT_LOCAL_PYTHON',r'F:\anaconda3\envs\new2\python.exe'),key='knowledge_python')
    if st.button('本地模型解释（实验性，需核查来源）',key='knowledge_explain'):
        from analogpilot.agent.assistant import explain
        out=PROJECT_ROOT/'experiments/knowledge_requests'/uuid.uuid4().hex
        try:
            with LocalChatClient(knowledge_python,out/'runtime',model_size='7B') as client:
                st.session_state.knowledge_answer=explain(query,client,mode='rag',output=out/'answer')
        except Exception as exc:st.error(str(exc))
    if 'knowledge_answer' in st.session_state:
        answer=st.session_state.knowledge_answer
        if answer['status']=='explanation':
            st.warning('以下是模型解释，未作为真实验证结论；引用存在或引文匹配并不保证主张正确。')
            st.write(answer['answer']);st.json(answer['claims'])
        else:st.warning('本地模型未形成可校验的结构化解释，请查看检索来源。')
    if st.button('调用当前设计任务工具链并真实验证',key='assistant_run'):
        try:
            st.session_state.workflow=run_design(current_intent(),reuse_history=reuse,progress_callback=update_search)
            st.json({'result_state':st.session_state.workflow['result_state'],
                     'real_calls':st.session_state.workflow['real_calls'],'report':st.session_state.workflow.get('report')})
        except (ValueError,RuntimeError) as exc: st.error(str(exc))
    if 'point_result' in st.session_state:
        st.write('最近一次真实验证的确定性诊断：')
        st.json(st.session_state.point_result.get('reliability'))

with experiment_tab:
    st.write('当前规格下已仿真的历史设计（仍需新的复验）')
    failure_view=st.selectbox('历史记录类型',['可行候选','不达标或歧义'],key='history_filter')=='不达标或歧义'
    history=DesignHistory().search(DesignSpecification(),asdict(Conditions()),limit=10,include_failures=failure_view,failures_only=failure_view)
    if failure_view:st.warning('这些记录不是已验证可行设计；歧义样本的原始提取数值仅用于诊断。')
    st.dataframe(pd.DataFrame([{'design_id':r['design_id'][:12],'status':r['status'],**r['metrics'],'source':r['history_source']} for r in history]),hide_index=True)
