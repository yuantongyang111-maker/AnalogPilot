"""Durable sessions, immutable task versions and cooperative background execution."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from datetime import datetime,timezone
import copy
import hashlib
import json
from pathlib import Path
import re
import threading
import time
import uuid
import numpy as np
from analogpilot.agent.schemas import DesignIntent
from analogpilot.agent.parsing import parse_request
from analogpilot.agent.tools import ToolExecutor
from analogpilot.agent.workflow import run_design
from analogpilot.circuits.registry import PROJECT_ROOT
from analogpilot.optimization.search import SizingDomain
from analogpilot.rag import KnowledgeIndex,DesignHistory
from analogpilot.simulator import Conditions,list_backends
from analogpilot.verification import DesignSpecification


def now():return datetime.now(timezone.utc).isoformat()
def clone(value):return copy.deepcopy(value)


class TaskCancelled(RuntimeError):pass


class WorkbenchService:
    def __init__(self,data_root=None):
        self.root=Path(data_root or PROJECT_ROOT/'experiments/workbench').resolve();self.root.mkdir(parents=True,exist_ok=True)
        for name in ['sessions','jobs']:(self.root/name).mkdir(exist_ok=True)
        self.lock=threading.RLock();self.pool=ThreadPoolExecutor(max_workers=1);self.cancellations={};self.futures={};self.knowledge=None
        self.domain=SizingDomain();self.initial={k:self.domain.initial[k] for k in self.domain.names}
        self.settings={'use_llm':False,'local_python':r'F:\anaconda3\envs\new2\python.exe'}
        if (self.root/'settings.json').exists():self.settings.update(self._read(self.root/'settings.json'))
        for path in (self.root/'jobs').glob('*/job.json'):
            job=self._read(path)
            if job['state'] in ('QUEUED','RUNNING','CANCEL_REQUESTED'):
                job.update(state='INTERRUPTED',error='服务已重启，已有证据保留；请建立新版本后重新执行。',ended_utc=now())
                self._write(path,job)

    def _read(self,path):return json.loads(Path(path).read_text(encoding='utf-8'))
    def _write(self,path,value):
        path=Path(path);temp=path.with_suffix('.'+uuid.uuid4().hex+'.tmp')
        temp.write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8');temp.replace(path)
    def _id(self,value):
        if not re.fullmatch(r'[a-f0-9]{32}',value or ''):raise ValueError('Invalid local task identifier')
        return value
    def _session_path(self,sid):return self.root/'sessions'/(self._id(sid)+'.json')
    def _job_path(self,jid):return self.root/'jobs'/self._id(jid)/'job.json'

    def schema(self):
        variables=[]
        for name,(low,high) in self.domain.bounds.items():
            scale=1e6 if name=='I_Ib' else 1
            variables.append({'key':name,'label':{'W_M8':'晶体管宽度','M_M11':'M11 倍乘数','M_M23':'M23 倍乘数','I_Ib':'偏置电流','M_C0':'电容倍乘数'}[name],
                'min':low*scale,'max':high*scale,'step':(self.domain.spec.variables[name]['step'] or 1e-8)*scale,
                'scale':scale,'unit':'µA' if name=='I_Ib' else 'µm' if name=='W_M8' else '倍','default':self.initial[name]*scale})
        return {'design_schema':DesignIntent.model_json_schema(),'variables':variables,'backends':list_backends(),
            'settings':self.settings,'local_model_environment_detected':Path(self.settings['local_python']).is_file(),
            'profiles':[{'id':'gp35','label':'GP35 · 原版默认'},{'id':'gp256','label':'GP256 · 研究基线'},
                        {'id':'targetwise_v2','label':'按指标组合 GP · 新研究模型'}],
            'scope':'SMC五变量；代理仅TT/1.8V/27°C；有限PVT不等于统计良率；ALPS仅预留接口'}

    def create_session(self):
        with self.lock:
            sid=uuid.uuid4().hex
            data={'id':sid,'title':'新设计任务','created_utc':now(),'updated_utc':now(),'messages':[],'jobs':[],
              'draft':{'version':1,'mode':'auto','resolved_mode':'design','backend':'ngspice','intent':DesignIntent(max_real_calls=18).model_dump(),
                 'params':clone(self.initial),'reuse_history':True,'prediction_profile':'gp35'},'active_job':None}
            self._write(self._session_path(sid),data);return data

    def session(self,sid):
        with self.lock:return self._read(self._session_path(sid))

    def sessions(self,query=''):
        with self.lock:
            all_=[self._read(p) for p in (self.root/'sessions').glob('*.json')]
            return [{'id':s['id'],'title':s['title'],'updated_utc':s['updated_utc'],'messages':len(s['messages'])}
                for s in sorted(all_,key=lambda x:x['updated_utc'],reverse=True) if query.lower() in s['title'].lower()]

    def _save(self,s):s['updated_utc']=now();self._write(self._session_path(s['id']),s)
    def _message(self,s,role,text='',kind='text',**data):
        m={'id':uuid.uuid4().hex,'role':role,'text':text,'kind':kind,'created_utc':now(),**data};s['messages'].append(m);return m

    def _validated_draft(self,draft):
        if set(draft)-{'version','mode','resolved_mode','backend','intent','params','reuse_history','prediction_profile'}:raise ValueError('Unknown task configuration field')
        if draft['backend'] not in ('ngspice','alps','cross'):raise ValueError('Unknown simulator selection')
        if draft['mode'] not in ('auto','design','predict','simulate','knowledge','pvt'):raise ValueError('Unknown task mode')
        if draft['resolved_mode'] not in ('design','predict','simulate','knowledge','pvt'):raise ValueError('Unknown resolved task mode')
        draft['intent']=DesignIntent.model_validate(draft['intent']).model_dump()
        params=self.domain.spec.validate(draft['params'])
        for key,(low,high) in self.domain.bounds.items():
            if not low-1e-12<=params[key]<=high+1e-12:raise ValueError(f'{key} 超出模型设计范围')
        if any(params[k]!=v for k,v in self.domain.initial.items() if k not in self.domain.names):raise ValueError('只能编辑当前五个设计变量')
        draft['params']={k:params[k] for k in self.domain.names}
        if draft['prediction_profile'] not in ('gp35','gp256','targetwise_v2'):raise ValueError('Unknown prediction profile')
        return draft

    def update_draft(self,sid,draft,expected_version=None):
        with self.lock:
            s=self.session(sid)
            if expected_version is not None and s['draft']['version']!=expected_version:raise ValueError('配置版本已更新，请刷新后重试')
            draft=self._validated_draft(clone(draft));draft['version']=s['draft']['version']+1;s['draft']=draft
            pending=next((m for m in reversed(s['messages']) if m['kind']=='spec'),None)
            if pending and not pending.get('job_id'):pending.update(draft_version=draft['version'],config_snapshot=clone(draft))
            self._save(s);return s

    def _resolve(self,text,mode):
        if mode!='auto':return mode
        if re.search(r'PVT|工况验证|多角验证',text,re.I):return 'pvt'
        if re.search(r'什么|为什么|解释|区别|如何理解|问答',text):return 'knowledge'
        if re.search(r'预测|predict',text,re.I):return 'predict'
        if re.search(r'优化|设计|寻找|搜索|降低功耗',text):return 'design'
        if re.search(r'仿真|simulate|SPICE',text,re.I):return 'simulate'
        if re.search(r'增益|带宽|相位裕度|dB|MHz',text,re.I):return 'design'
        return 'knowledge'

    def _merge_request(self,s,text,mode):
        draft=clone(s['draft']);draft['resolved_mode']=mode
        if mode in ('design','pvt'):
            if re.search(r'增益[^\d]{0,12}\d',text) and not re.search(r'\bdB\b',text,re.I):raise ValueError('请为增益数值注明dB单位，再确认设计规格。')
            if re.search(r'带宽[^\d]{0,12}\d',text) and not re.search(r'Hz',text,re.I):raise ValueError('请为带宽数值注明Hz/kHz/MHz单位。')
            parsed,defaults=parse_request(text,draft['intent']['budget'],draft['intent']['seed'])
            values=parsed.model_dump()
            for key in ['gain_db_min','ugbw_hz_min','phase_margin_min','offset_abs_max_v','process','voltage','temperature_c']:
                if key not in defaults:draft['intent'][key]=values[key]
            for key in ['power_mw_max','max_real_calls']:
                if values[key] is not None:draft['intent'][key]=values[key]
            budget=re.search(r'(?:搜索预算|搜索|search budget)\s*(\d+)\s*(?:次|点)?',text,re.I)
            if budget:
                draft['intent']['budget']=int(budget.group(1))
                if values['max_real_calls'] is None:draft['intent']['max_real_calls']=int(budget.group(1))+2+len(draft['intent']['pvt_conditions'])
        for match in re.finditer(r'\b(W_M8|M_M11|M_M23|I_Ib|M_C0)\s*[:=]\s*([+-]?\d+(?:\.\d+)?(?:e[+-]?\d+)?)\s*(µA|μA|uA|mA|A)?',text,re.I):
            key=next(k for k in self.domain.names if k.lower()==match.group(1).lower());value=float(match.group(2))
            if key=='I_Ib' and match.group(3):value*= {'µa':1e-6,'μa':1e-6,'ua':1e-6,'ma':1e-3,'a':1}[match.group(3).lower()]
            draft['params'][key]=value
        draft['version']+=1;s['draft']=self._validated_draft(draft)

    def chat(self,sid,text,mode='auto'):
        if not isinstance(text,str) or not text.strip() or len(text)>16000:raise ValueError('请输入1–16000字的任务需求')
        with self.lock:
            s=self.session(sid);self._message(s,'user',text.strip());s['draft']['mode']=mode
            if s['title']=='新设计任务':s['title']=text.strip().splitlines()[0][:24]
            resolved=self._resolve(text,mode)
            if len(s['messages'])==1 and resolved!='knowledge':s['title']={'design':'SMC 放大器优化','predict':'电路性能预测','simulate':'真实 SPICE 仿真','pvt':'PVT 工况验证'}[resolved]
            try:
                if resolved=='knowledge':
                    if self.knowledge is None:self.knowledge=KnowledgeIndex()
                    hits=self.knowledge.search(text,limit=3)
                    answer='以下内容来自当前项目的可追溯资料。\n\n'+'\n\n'.join('> '+h['text'][:560].replace('\n','\n> ') for h in hits)
                    if re.search(r'功耗|power',text,re.I):answer='测试台按供电电流方向计算功耗：\n\n$$P_{mW}=-V_{DD}I_{supply}\\times1000$$\n\n'+answer
                    self._message(s,'assistant',answer,'knowledge',citations=hits,answer_source='retrieval_excerpts')
                elif resolved=='design' and self.settings['use_llm']:
                    self._save(s);job=self.start(sid,parse_request_text=text);s=self.session(sid)
                    self._message(s,'assistant','正在使用本地 Qwen 7B 解析需求。','progress',job_id=job['id'])
                else:
                    self._merge_request(s,text,resolved)
                    self._message(s,'assistant','已整理任务配置。确认后将调用真实后端；你也可以继续修改需求。','spec',draft_version=s['draft']['version'],config_snapshot=clone(s['draft']),parser='deterministic')
            except (ValueError,RuntimeError) as exc:self._message(s,'assistant',str(exc),'error')
            self._save(s);return s

    def import_parameters(self,sid,payload):
        if not isinstance(payload,dict):raise ValueError('配置必须是JSON或YAML对象')
        if payload.get('circuit',payload.get('circuit_id','amp_smc')) not in ('amp_smc','SMC'):raise ValueError('当前仅支持SMC电路参数导入')
        with self.lock:
            s=self.session(sid);draft=clone(s['draft']);values=payload.get('params',payload.get('design_parameters',payload))
            if isinstance(values,dict):
                chosen={k:v for k,v in values.items() if k in self.domain.names}
                if not chosen:raise ValueError('文件未包含支持的五个器件参数')
                draft['params'].update(chosen)
            s=self.update_draft(sid,draft)
            self._message(s,'assistant','已导入器件参数。文件中的性能数值不会被当成真实验证结果。','spec',draft_version=s['draft']['version'],config_snapshot=clone(s['draft']))
            self._save(s);return s

    def update_settings(self,values):
        if set(values)-{'use_llm','local_python'}:raise ValueError('Unknown setting')
        if 'use_llm' in values and not isinstance(values['use_llm'],bool):raise ValueError('use_llm must be a boolean')
        if 'local_python' in values and not isinstance(values['local_python'],str):raise ValueError('local_python must be a path string')
        with self.lock:self.settings.update(values);self._write(self.root/'settings.json',self.settings)
        return self.settings

    def job(self,jid):
        with self.lock:
            job=self._read(self._job_path(jid))
            if job.get('started_utc') and not job.get('ended_utc'):job['elapsed_s']=(datetime.now(timezone.utc)-datetime.fromisoformat(job['started_utc'])).total_seconds()
            return job

    def start(self,sid,expected_version=None,parse_request_text=None):
        with self.lock:
            s=self.session(sid)
            if any(not f.done() for f in self.futures.values()):raise ValueError('当前已有任务运行；可编辑下一版本草稿，或先停止当前任务')
            if expected_version is not None and s['draft']['version']!=expected_version:raise ValueError('任务版本已变化，请重新确认')
            draft=self._validated_draft(clone(s['draft']))
            if draft['backend']!='ngspice':raise ValueError('ALPS及双后端仅预留接口，当前不可执行；不会回退为ngspice')
            jid=uuid.uuid4().hex;folder=self.root/'jobs'/jid;folder.mkdir()
            snapshot={'session_id':sid,'draft':draft,'settings':clone(self.settings),'created_utc':now()};self._write(folder/'snapshot.json',snapshot)
            job={'id':jid,'session_id':sid,'kind':'parse' if parse_request_text else draft['resolved_mode'],'state':'QUEUED','snapshot':snapshot,
              'snapshot_sha256':hashlib.sha256((folder/'snapshot.json').read_bytes()).hexdigest(),'created_utc':now(),'started_utc':None,'ended_utc':None,
              'events':[],'trace':[],'real_calls':0,'elapsed_s':0.,'result':None,'error':None}
            self._write(folder/'job.json',job);s['jobs'].append(jid);s['active_job']=jid
            pending=next((m for m in reversed(s['messages']) if m['kind']=='spec'),None)
            if pending and not pending.get('job_id'):pending.update(job_id=jid,config_snapshot=clone(draft))
            self._save(s);event=threading.Event();self.cancellations[jid]=event
            self.futures[jid]=self.pool.submit(self._run,jid,parse_request_text)
            return job

    def _event(self,jid,**values):
        with self.lock:
            job=self.job(jid);job['events'].append({'utc':now(),**values});job['events']=job['events'][-160:]
            job['real_calls']=self._count_runs(self.root/'jobs'/jid)
            self._write(self._job_path(jid),job)

    def _count_runs(self,folder):
        return sum(1 for p in Path(folder).rglob('result.json') if p.parent.parent.name=='runs')

    def cancel(self,jid):
        with self.lock:
            job=self.job(jid)
            if job['state'] in ('QUEUED','RUNNING','CANCEL_REQUESTED'):
                self.cancellations[jid].set();job['state']='CANCEL_REQUESTED';self._write(self._job_path(jid),job)
            return job

    def _run(self,jid,parse_text):
        job=self.job(jid);folder=self.root/'jobs'/jid;draft=clone(job['snapshot']['draft']);intent=DesignIntent.model_validate(draft['intent'])
        start=time.perf_counter();event=self.cancellations[jid]
        def check():
            if event.is_set():raise TaskCancelled('已停止后续工具调用，当前已产生的真实证据保留。')
        def tool_event(value):self._event(jid,kind='tool',**value)
        def progress(value,trace):
            with self.lock:
                current=self.job(jid);current['trace']=trace;current['real_calls']=self._count_runs(folder);self._write(self._job_path(jid),current)
            check()
        with self.lock:job.update(state='RUNNING',started_utc=now());self._write(self._job_path(jid),job)
        try:
            check()
            if parse_text is not None:
                from analogpilot.agent.local import LocalChatClient
                from analogpilot.agent.spec_extraction import extract_intent
                self._event(jid,kind='model',phase='loading',label='加载本地Qwen7B')
                with LocalChatClient(job['snapshot']['settings']['local_python'],folder/'model_runtime',model_size='7B') as client:
                    self._event(jid,kind='model',phase='ready',label='本地Qwen7B已就绪')
                    parsed=extract_intent(parse_text,client,intent.budget,intent.seed,semantic_guard=True)
                check();self._write(folder/'extraction.json',parsed)
                if parsed['status']!='parsed':raise ValueError(parsed.get('reason',parsed.get('error','模型未形成可用规格')))
                with self.lock:
                    s=self.session(job['session_id'])
                    if s['draft']['version']!=draft['version']:raise ValueError('解析期间草稿已修改，请重新解析以避免覆盖')
                    values=clone(parsed['intent'])
                    for key in ['max_real_calls','power_mw_max']:
                        limit=draft['intent'].get(key)
                        if limit is not None:values[key]=min(limit,values[key]) if values.get(key) is not None else limit
                    values['optimization_method']=draft['intent']['optimization_method']
                    values['pvt_conditions']=values['pvt_conditions']+[p for p in draft['intent']['pvt_conditions'] if p not in values['pvt_conditions']]
                    s['draft']['intent']=DesignIntent.model_validate(values).model_dump();s['draft']['version']+=1
                    self._message(s,'assistant','本地Qwen7B已完成结构化解析，请确认任务配置。','spec',draft_version=s['draft']['version'],config_snapshot=clone(s['draft']),parser='actual_local_qwen7b')
                    self._save(s)
                result={'status':'parsed','result_state':'READY_FOR_CONFIRMATION','real_calls':0,'real_llm_used':True,'usage':parsed.get('usage')}
            elif draft['resolved_mode']=='predict':
                from analogpilot.surrogate.profiles import predict_profile
                result=predict_profile(draft['params'],draft['prediction_profile'],{'process':intent.process,'voltage':intent.voltage,'temperature_c':intent.temperature_c})
                result.update(result_state='PREDICTED_ONLY',real_calls=0)
            elif draft['resolved_mode']=='design':
                result=run_design(intent,folder/'design',reuse_history=draft['reuse_history'],progress_callback=progress,
                                  event_callback=tool_event,cancellation_check=check)
            elif draft['resolved_mode'] in ('simulate','pvt'):
                ex=ToolExecutor(intent,folder/'verification',event_callback=tool_event,cancellation_check=check)
                prediction=ex.execute('predict_performance',{'params':draft['params']})
                verified=ex.execute('verify_pvt',{'params':draft['params']}) if draft['resolved_mode']=='pvt' or intent.pvt_conditions else ex.execute('verify_design',{'params':draft['params']})
                if verified.get('verification_id'):
                    report=ex.execute('generate_report',{'verification_id':verified['verification_id']})
                elif verified.get('next_action',{}).get('name')=='generate_report':report=ex.execute('generate_report',verified['next_action']['arguments'])
                else:report=None
                result={'status':verified['status'],'result_state':report.get('result_state') if report else verified.get('result_state','SIMULATION_FAILED'),
                   'real_calls':ex.real_calls,'prediction':prediction,'report':report,'output_dir':str(ex.out),
                   'metrics':next(iter(ex.verifications.values()))['metrics'] if ex.verifications else None,'error':verified.get('error')}
            else:raise ValueError('该任务无需数值执行，请直接在聊天中查询资料')
            check();state='COMPLETED'
        except TaskCancelled as exc:result=None;state='CANCELLED';error=str(exc)
        except Exception as exc:result=None;state='ERROR';error=f'{type(exc).__name__}: {exc}'
        with self.lock:
            job=self.job(jid);job.update(state=state,result=result,error=error if state in ('ERROR','CANCELLED') else None,
               ended_utc=now(),elapsed_s=time.perf_counter()-start,real_calls=self._count_runs(folder))
            self._write(self._job_path(jid),job);s=self.session(job['session_id'])
            if state=='COMPLETED' and job['kind']!='parse':
                self._message(s,'assistant','任务已完成，结果与证据已保存。','result',job_id=jid)
            elif state in ('ERROR','CANCELLED'):self._message(s,'assistant',job['error'],'error',job_id=jid)
            self._save(s)

    def evidence(self,jid):
        job=self.job(jid);result=job.get('result') or {};report=result.get('report') or {}
        path=report.get('json_path')
        if not path:return {'available':False,'reason':'此任务尚无真实SPICE报告；预测不构成真实验证。'}
        report_path=Path(path).resolve()
        if not report_path.is_relative_to(self.root):raise ValueError('Report outside task storage')
        data=self._read(report_path);run=Path(result['output_dir'])/'runs'/data['verification_id']
        record=self._read(run/'result.json');curve=[]
        if (run/'ac_curve.dat').exists():curve=np.loadtxt(run/'ac_curve.dat',skiprows=1,ndmin=2).tolist()
        return {'available':True,'report':data,'record':record,'curve':curve,
          'netlist':(run/'testbench.cir').read_text(encoding='utf-8') if (run/'testbench.cir').exists() else '',
          'parameters':(run/'design.spice').read_text(encoding='utf-8') if (run/'design.spice').exists() else '',
          'log':(run/'ngspice.log').read_text(encoding='utf-8',errors='replace') if (run/'ngspice.log').exists() else '',
          'source_scope':'Actual current-task raw files; only declared conditions verified'}

    def download(self,jid,name):
        job=self.job(jid);result=job.get('result') or {};report=result.get('report') or {}
        if name in ('report.md','report.json'):
            key='report_path' if name=='report.md' else 'json_path';path=Path(report.get(key,''))
        elif name in ('curve.dat','ngspice.log','netlist.cir'):
            evidence=self.evidence(jid)
            if not evidence['available']:raise ValueError('No real evidence available')
            run=Path(evidence['record']['run_dir']);path=run/{'curve.dat':'ac_curve.dat','ngspice.log':'ngspice.log','netlist.cir':'testbench.cir'}[name]
        else:raise ValueError('Unknown export')
        path=path.resolve()
        if not path.is_relative_to(self.root) or not path.is_file():raise ValueError('Export is not available for this task')
        return path.read_bytes()

    def experiments(self):
        p=PROJECT_ROOT/'experiments/model_search_v2/test_evaluation.json';optimization=PROJECT_ROOT/'experiments/v1_0/optimization/analysis.json'
        return {'model':self._read(p) if p.exists() else None,'optimization':self._read(optimization) if optimization.exists() else None,
          'history':DesignHistory().search(DesignSpecification(),asdict(Conditions()),limit=12,include_failures=True),
          'scope':'Saved historical real results, not new runs or current-task verification'}
