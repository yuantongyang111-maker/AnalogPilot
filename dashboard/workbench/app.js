const $ = (s, root=document) => root.querySelector(s);
const $$ = (s, root=document) => [...root.querySelectorAll(s)];
const esc = value => String(value ?? '').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const copy = value => structuredClone(value);
const iconPaths = {
  plus:'M12 5v14M5 12h14', search:'M21 21l-5-5M18 10a8 8 0 1 1-16 0 8 8 0 0 1 16 0',
  panel:'M3 4h18v16H3zM15 4v16', sidebar:'M3 4h18v16H3zM9 4v16', close:'M6 6l12 12M18 6 6 18',
  arrow:'M12 20V4M5 11l7-7 7 7',stop:'M6 6h12v12H6z', refresh:'M20 7v5h-5M4 17v-5h5M5 8a7 7 0 0 1 12-3l3 3M19 16a7 7 0 0 1-12 3l-3-3',
  book:'M3 4h7l2 2 2-2h7v15h-7l-2 2-2-2H3zM12 6v15',chart:'M4 3v17h17M8 14l4-5 4 3 5-7',
  settings:'M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8M9 3l-1 3-3 1-2 3 2 2v3l3 1 1 3h6l1-3 3-1v-3l2-2-2-3-3-1-1-3z',
  spark:'M12 3l2 7 7 2-7 2-2 7-2-7-7-2 7-2z',activity:'M2 12h5l3-8 4 16 3-8h5',wave:'M2 12c3-14 7 14 10 0s7 14 10 0',
  file:'M6 3h8l4 4v14H6zM14 3v5h4M9 12h6M9 16h6',expand:'M8 3H3v5M16 3h5v5M3 16v5h5M21 16v5h-5',check:'M5 12l4 4L19 6',
};
const icon = name => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${iconPaths[name] || iconPaths.file}"/></svg>`;
const S = {session:null,schema:null,jobs:{},tab:'parameters',panel:false,dirty:false,viewJob:null,polling:false,signature:'',evidence:{},editingSpec:null,inlineOriginal:null};
const modeNames={auto:'自动识别',design:'自动电路设计',predict:'电路性能预测',simulate:'真实仿真',knowledge:'专业知识问答',pvt:'PVT 验证'};
const metricDefs=[['gain_db','增益','dB',1],['ugbw_hz','带宽','MHz',1e6],['phase_margin_deg','相位裕度','°',1],['power_mw','功耗','mW',1],['offset_v','输出偏差','mV',.001]];
const cornerDefs=[['低压 TT',{process:'tt',voltage:1.62,temperature_c:27}],['高压 TT',{process:'tt',voltage:1.95,temperature_c:27}],['高温 TT',{process:'tt',voltage:1.8,temperature_c:85}],['慢角 SS',{process:'ss',voltage:1.8,temperature_c:27}],['快角 FF',{process:'ff',voltage:1.8,temperature_c:27}],['SS / 低压 / 高温',{process:'ss',voltage:1.62,temperature_c:85}],['FF / 高压 / 低温',{process:'ff',voltage:1.95,temperature_c:-40}]];
const fmt = (v,digits=4) => v===null || v===undefined || !Number.isFinite(Number(v)) ? '—' : Number(Number(v).toPrecision(digits)).toLocaleString('en-US',{maximumFractionDigits:8});
const busy = job => job && ['QUEUED','RUNNING','CANCEL_REQUESTED'].includes(job.state);
const stateText = value => ({VERIFIED_FEASIBLE:'真实验证通过',VERIFIED_INFEASIBLE:'真实性能不达标',INVALID_OR_AMBIGUOUS:'测量存在歧义',SIMULATION_FAILED:'仿真执行失败',BUDGET_EXHAUSTED:'仿真预算不足',PREDICTED_ONLY:'仅预测 · 尚未真实验证',READY_FOR_CONFIRMATION:'规格已解析，待确认',RUNNING:'正在执行',QUEUED:'等待执行',CANCEL_REQUESTED:'正在安全停止',CANCELLED:'已停止',ERROR:'执行失败',INTERRUPTED:'任务已中断',COMPLETED:'已完成'}[value] || value || '尚未执行');
const tone = value => value==='VERIFIED_FEASIBLE' ? 'success' : ['ERROR','SIMULATION_FAILED','VERIFIED_INFEASIBLE'].includes(value) ? 'error' : ['INVALID_OR_AMBIGUOUS','BUDGET_EXHAUSTED','CANCEL_REQUESTED','INTERRUPTED'].includes(value) ? 'warning' : 'neutral';
const badge = value => `<span class="inline-status ${tone(value)}"><i class="status-dot ${tone(value)}"></i>${esc(stateText(value))}</span>`;
const jobState = job => job?.state==='COMPLETED' ? job.result?.result_state || 'COMPLETED' : job?.state;
const fileURL = (id,name) => `/api/jobs/${encodeURIComponent(id)}/download?name=${encodeURIComponent(name)}`;

async function api(path,method='GET',body){
  const r=await fetch(path,{method,headers:body?{'Content-Type':'application/json'}:{},body:body?JSON.stringify(body):undefined});
  const data=await r.json();if(!r.ok)throw new Error(data.error || `请求失败 ${r.status}`);return data;
}
function toast(text){$('#toast').textContent=text;$('#toast').hidden=false;clearTimeout(toast.timer);toast.timer=setTimeout(()=>$('#toast').hidden=true,3300);}
function markdown(text){
  // Preserve TeX delimiters before Markdown consumes backslash escapes.
  const formulas=[];const prefix='APMATH'+crypto.randomUUID().replaceAll('-','');
  const protectedText=(text || '').replace(/\$\$[\s\S]*?\$\$|\\\[[\s\S]*?\\\]|\\\([^\n]*?\\\)|\$[^$\n]+\$/g,formula=>{const token=prefix+formulas.length+'END';formulas.push(formula.replace(/\n[ \t]*>[ \t]?/g,'\n'));return token;});
  let value=window.marked?window.marked.parse(protectedText,{async:false,gfm:true,breaks:false}):`<p>${esc(protectedText)}</p>`;
  formulas.forEach((formula,i)=>{value=value.replaceAll(prefix+i+'END',esc(formula));});
  return window.DOMPurify?window.DOMPurify.sanitize(value,{USE_PROFILES:{html:true}}):esc(text);
}
function math(root){if(window.renderMathInElement)window.renderMathInElement(root,{delimiters:[{left:'$$',right:'$$',display:true},{left:'\\[',right:'\\]',display:true},{left:'$',right:'$',display:false},{left:'\\(',right:'\\)',display:false}],throwOnError:false,trust:false});}
function activeJob(){return S.session?S.jobs[S.session.active_job]:null;}
function viewedJob(){return S.jobs[S.viewJob] || activeJob();}
function setPanel(open){S.panel=open;$('#design-bench').classList.toggle('open',open);$('#drawer-backdrop').hidden=!open;$('#header-bench').setAttribute('aria-expanded',String(open));if(open)renderBench();if(S.editingSpec)revealInlineEditor();}
function setTab(tab){S.tab=tab;$$('[data-tab]').forEach(el=>el.setAttribute('aria-selected',String(el.dataset.tab===tab)));renderBench();}
function resizeInput(){const input=$('#message-input');input.style.height='auto';input.style.height=Math.max($('#chat-pane').classList.contains('is-home')?60:28,Math.min(220,input.scrollHeight))+'px';}

async function history(){
  const list=await api('/api/sessions?q='+encodeURIComponent($('#history-search').value));
  $('#history-list').innerHTML=list.length?list.map(x=>`<button class="history-item ${S.session?.id===x.id?'selected':''}" data-session="${x.id}" title="${esc(x.title)}">${esc(x.title)}</button>`).join(''):'<div class="history-empty">新的设计会保存在这里</div>';
}
async function ensureSession(){if(!S.session){S.session=await api('/api/sessions','POST',{});localStorage.setItem('analogpilot-session',S.session.id);await history();}return S.session;}
async function loadSession(id){
  clearInlineEdit();
  S.session=await api('/api/sessions/'+id);S.dirty=false;S.signature='';S.viewJob=S.session.active_job;
  const jobs=await Promise.all(S.session.jobs.map(j=>api('/api/jobs/'+j)));S.jobs=Object.fromEntries(jobs.map(j=>[j.id,j]));
  localStorage.setItem('analogpilot-session',id);$('#task-mode').value=S.session.draft.mode;
  setPanel(!!S.session.messages.some(m=>m.kind==='spec'||m.kind==='result'));render();await history();
}
function clearInlineEdit(){S.editingSpec=null;S.inlineOriginal=null;}
function newChat(){clearInlineEdit();S.session=null;S.jobs={};S.viewJob=null;S.dirty=false;S.signature='';localStorage.removeItem('analogpilot-session');$('#message-input').value='';$('#task-mode').value='auto';resizeInput();setPanel(false);render();history();$('#message-input').focus();}

function specCard(message){
  const current=S.session.draft;
  const latest=!message.job_id&&[...S.session.messages].reverse().find(m=>m.kind==='spec')?.id===message.id;
  const draft=message.job_id?message.config_snapshot:(latest?current:message.config_snapshot || current);
  const i=draft.intent;const disabled=message.job_id || !latest || busy(activeJob());
  const editing=S.editingSpec===message.id&&!disabled;
  return `<div class="tool-card spec-card" data-component="DesignSpecCard"><div class="card-top"><span class="card-title">设计任务</span><span class="card-status">${message.job_id?'运行快照':editing?'编辑配置':latest?'待确认':'历史草稿'} · v${draft.version}</span></div>
  ${editing?`<form class="inline-spec-editor" data-message="${message.id}" novalidate><div class="inline-config-fields">${paramsHTML(true)}</div><div class="card-actions"><button class="primary" type="submit">保存配置</button><button class="secondary" type="button" data-action="cancel-spec">取消</button></div><div class="hint inline-sync" data-inline-sync>${S.dirty?'有修改待保存':'在此修改，与右侧工作台共享同一份配置'}</div></form>`:`
  <div class="spec-grid"><div class="spec-item"><span>电路拓扑</span>SMC</div><div class="spec-item"><span>仿真器</span>${esc(draft.backend)}</div><div class="spec-item"><span>任务模式</span>${modeNames[draft.resolved_mode]}</div><div class="spec-item"><span>搜索预算</span>${i.budget} 次</div><div class="spec-item"><span>增益 / 带宽</span>≥${fmt(i.gain_db_min)} dB / ${fmt(i.ugbw_hz_min/1e6)} MHz</div><div class="spec-item"><span>总调用上限</span>${i.max_real_calls ?? i.budget+2} 次</div></div>
  <div class="card-actions">${!message.job_id&&latest?`<button class="primary" data-action="run" ${disabled?'disabled':''}>确认并运行</button><button class="secondary" data-action="edit-spec" data-message="${message.id}" ${disabled?'disabled':''}>修改配置</button>`:`<button class="secondary" data-action="${message.job_id?'job':'parameters'}" ${message.job_id?`data-job="${message.job_id}"`:''}>${message.job_id?'查看任务':'查看当前配置'}</button>`}</div>`}</div>`;
}
function resultCard(job){
  if(!job)return '<div class="tool-card">正在恢复任务记录…</div>';
  const r=job.result || {};const state=jobState(job);const m=r.metrics || {};const key=job.kind==='predict'?'PredictionCard':job.kind==='pvt'?'PVTResultCard':job.kind==='simulate'?'SimulationResultCard':'OptimizationResultCard';
  return `<div class="tool-card" data-component="${key}"><div class="card-top"><span class="card-title">${modeNames[job.kind] || '任务结果'}</span>${badge(state)}</div>
  ${m.power_mw!==undefined?`<div class="result-summary"><span>功耗 <strong>${fmt(m.power_mw)} mW</strong></span><span>增益 <strong>${fmt(m.gain_db)} dB</strong></span><span>带宽 <strong>${fmt(m.ugbw_hz/1e6)} MHz</strong></span></div>`:''}
  <div class="result-summary"><span>真实调用 ${job.real_calls} 次</span><span>${fmt(job.elapsed_s)} 秒</span><span>任务 v${job.snapshot.draft.version}</span></div>
  ${state==='INVALID_OR_AMBIGUOUS'?'<div class="scope-note">提取值仅供诊断，不能作为真实性能通过依据。</div>':''}
  <div class="card-actions"><button class="secondary" data-action="job" data-job="${job.id}">查看详细结果</button>${r.report?`<button class="secondary" data-action="evidence" data-job="${job.id}">仿真证据</button>`:''}</div></div>
  ${r.report?`<button class="report-row" data-action="report" data-job="${job.id}" data-component="ReportCard">${icon('file')}<span>电路设计报告<small>真实来源、约束检查与参数记录</small></span><span class="chevron">›</span></button>`:''}`;
}
function progressCard(job){
  if(!job)return '';
  const last=job.events.at(-1);const label=last?.label || ({optimize_design:'数值优化与真实仿真',verify_design:'最终真实验证',verify_pvt:'多工况真实验证',generate_report:'生成证据报告',retrieve_design_knowledge:'检索专业资料'}[last?.tool]) || '正在执行后端工具';
  return `<div class="tool-card" data-component="OptimizationProgressCard"><div class="card-top"><span class="card-title">${esc(label)}</span>${badge(job.state)}</div><div class="result-summary"><span>真实调用 ${job.real_calls} 次</span><span>${fmt(job.elapsed_s)} 秒</span></div>${job.trace.length?plot(job.trace.filter(r=>r.best_power_mw!==null).map(r=>[r.evaluation,r.best_power_mw]),'真实搜索次数','最优可行功耗 (mW)'):''}<div class="card-actions"><button class="secondary" data-action="job" data-job="${job.id}">查看执行进度</button></div></div>`;
}
function renderConversation(){
  const box=$('#conversation');const messages=S.session?.messages || [];const job=activeJob();
  const signature=JSON.stringify([messages.map(m=>[m.id,m.text,m.job_id]),S.session?.draft,S.dirty,S.editingSpec,job?.state,job?.events.length,job?.real_calls]);
  if(signature===S.signature)return;S.signature=signature;
  const nearBottom=box.scrollHeight-box.scrollTop-box.clientHeight<100;const scroll=box.scrollTop;
  box.innerHTML=messages.map(m=>{
    if(m.role==='user')return `<article class="message user"><div class="user-bubble">${esc(m.text)}</div></article>`;
    let content=`<div class="markdown">${markdown(m.text)}</div>`;
    if(m.kind==='spec')content+=specCard(m);
    if(m.kind==='error')content=`<div class="tool-card" data-component="ErrorCard"><div class="card-top"><span class="card-title">${badge('ERROR')}</span></div><div>${esc(m.text)}</div><div class="scope-note">没有替换成虚构性能或其他仿真器结果。</div></div>`;
    if(m.kind==='result')content=resultCard(S.jobs[m.job_id]);
    if(m.kind==='progress')content=busy(S.jobs[m.job_id])?progressCard(S.jobs[m.job_id]):S.jobs[m.job_id]?.kind==='parse'?'':resultCard(S.jobs[m.job_id]);
    if(m.citations?.length)content+=`<div class="citations" data-component="KnowledgeCitationCard">${m.citations.map((c,index)=>`<button class="citation" data-action="citation" data-message="${m.id}" data-index="${index}"><b>${index+1}</b><span>${esc(c.source)} · 行 ${c.line}</span></button>`).join('')}</div>`;
    return `<article class="message assistant"><div class="assistant-heading"><img src="/mark.svg" alt="">AnalogPilot</div><div class="assistant-body">${content}</div></article>`;
  }).join('');
  if(busy(job)&&!messages.some(m=>m.kind==='progress'&&m.job_id===job.id))box.innerHTML+=`<article class="message assistant"><div class="assistant-heading"><img src="/mark.svg" alt="">AnalogPilot</div><div class="assistant-body">${progressCard(job)}</div></article>`;
  math(box);box.scrollTop=nearBottom?box.scrollHeight:scroll;
}
function render(){
  const home=!S.session?.messages.length;$('#chat-pane').classList.toggle('is-home',home);$('#conversation-title').textContent=S.session?.title || '新设计任务';
  resizeInput();
  const job=activeJob();const running=busy(job);$('#send').hidden=running;$('#stop').hidden=!running;$('#running-summary').hidden=!running;
  if(running)$('#running-summary').innerHTML=`<span><i class="pulse-dot"></i>${esc(stateText(job.state))} · 任务 v${job.snapshot.draft.version}</span><span>${job.real_calls} 次真实调用 · ${fmt(job.elapsed_s)} s</span>`;
  renderConversation();if(S.panel&&S.tab!=='parameters')renderBench();
}

function numberField(label,key,value,min,max,step,unit='',multiplier=1){return `<label class="compact-field"><span>${label} ${unit?`<span class="unit">(${unit})</span>`:''}</span><input type="number" data-intent="${key}" data-multiplier="${multiplier}" value="${esc(value)}" min="${min}" max="${max}" step="${step}" aria-label="${label}"></label>`;}
function paramsHTML(inline=false){
  if(!S.session)return empty('配置随任务生成','发送需求后，结构化规格会显示在这里。');
  const d=S.session.draft,i=d.intent,p=S.schema.design_schema.properties;
  const presets=[['tt|1.8|27','TT / 1.8 V / 27°C'],['tt|1.62|27','TT / 1.62 V / 27°C'],['tt|1.95|27','TT / 1.95 V / 27°C'],['tt|1.8|85','TT / 1.8 V / 85°C'],['ss|1.8|27','SS / 1.8 V / 27°C'],['ff|1.8|27','FF / 1.8 V / 27°C']];
  const condition=`${i.process}|${i.voltage}|${i.temperature_c}`;
  return `<div data-config-form="${inline?'inline':'bench'}"><div class="form-stack"><div class="field"><label>电路拓扑</label><select aria-label="电路拓扑"><option>SMC Amplifier</option></select></div>
  <div class="field"><label>仿真后端</label><select data-backend aria-label="仿真后端"><option value="ngspice">ngspice</option><option value="alps" disabled>Empyrean ALPS · 接口预留</option><option value="cross" disabled>双仿真器验证 · 尚不可用</option></select><div class="hint">ALPS 未安装，授权与接口均未验证。</div></div>
  <div class="field"><label>工作条件</label><select data-preset aria-label="工作条件">${presets.map(([value,label])=>`<option value="${value}" ${value===condition?'selected':''}>${label}</option>`).join('')}${!presets.some(x=>x[0]===condition)?`<option selected value="${condition}">自定义 · ${esc(condition)}</option>`:''}</select></div></div>
  <section class="form-section"><h3 class="section-title">性能约束</h3>${numberField('最低增益','gain_db_min',i.gain_db_min,p.gain_db_min.minimum,p.gain_db_min.maximum,1,'dB')}${numberField('最低带宽','ugbw_hz_min',i.ugbw_hz_min/1e6,.001,1000,.1,'MHz',1e6)}${numberField('最低相位裕度','phase_margin_min',i.phase_margin_min,p.phase_margin_min.minimum,p.phase_margin_min.maximum,1,'°')}
  <label class="check-field"><input type="checkbox" data-enable-power ${i.power_mw_max!==null?'checked':''}>附加最大功耗约束</label>${i.power_mw_max!==null?numberField('最大功耗','power_mw_max',i.power_mw_max,.0001,100,.01,'mW'):''}
  <div class="compact-field"><span>优化目标</span><span>最小化功耗</span></div>${numberField('搜索预算','budget',i.budget,p.budget.minimum,p.budget.maximum,1,'次')}
  <div class="hint">实际总调用还包含最终复验；未满足约束的设计不会作为可行结果发布。</div></section>
  <details class="advanced" ${['predict','simulate','pvt'].includes(d.resolved_mode)?'open':''}><summary>高级器件参数</summary><div class="hint">${d.resolved_mode==='design'?'自动设计时由优化器选取，以下参数用于预测和单点仿真。':'按后端合法范围和离散步长校验。'}</div>
  ${S.schema.variables.map(v=>`<label class="compact-field"><span>${esc(v.key)} <span class="unit">(${v.unit})</span></span><input type="number" data-param="${v.key}" data-scale="${v.scale}" value="${esc(d.params[v.key]*v.scale)}" min="${v.min}" max="${v.max}" step="${v.step}" aria-label="${v.key}"></label>`).join('')}
  <div class="hint">${S.schema.variables.map(v=>`${v.key}: ${fmt(v.min)}–${fmt(v.max)} ${v.unit}`).join(' · ')}</div></details>
  <details class="advanced"><summary>运行与模型设置</summary><div class="field"><label>优化算法</label><select data-intent="optimization_method" aria-label="优化算法">${[['bo','标准约束 BO'],['bo_status','状态记忆 BO（研究）'],['random','随机搜索'],['sobol','Sobol 搜索'],['bo_risk','风险感知 BO（当前回退）']].map(([v,t])=>`<option value="${v}" ${i.optimization_method===v?'selected':''}>${t}</option>`).join('')}</select></div>
  ${numberField('随机种子','seed',i.seed,0,100000,1)}${numberField('真实调用总上限','max_real_calls',i.max_real_calls ?? i.budget+2,1,256,1,'次')}${numberField('输出偏差上限','offset_abs_max_v',i.offset_abs_max_v*1000,.001,100,.1,'mV',.001)}
  <label class="check-field"><input type="checkbox" data-history ${d.reuse_history?'checked':''}>复用匹配的历史候选，并进行新的真实复验</label>
  <div class="field"><label>预测任务模型</label><select data-profile aria-label="预测模型">${S.schema.profiles.map(x=>`<option value="${x.id}" ${d.prediction_profile===x.id?'selected':''}>${x.label}</option>`).join('')}</select><div class="hint">设计工作流保留其版本化默认 GP；预测任务可单独比较模型。</div></div></details>
  <details class="advanced"><summary>预声明 PVT 工况</summary><div class="hint">首先验证所选工作条件；额外工况使用同一组参数。</div>${cornerDefs.map(([label,value],index)=>`<label class="check-field"><input type="checkbox" data-corner="${index}" ${i.pvt_conditions.some(c=>JSON.stringify(c)===JSON.stringify(value))?'checked':''}>${label}</label>`).join('')}</details>
  <div class="scope-note">输出偏差为 Vout − VDD/4；相位采用原测试台的注入传递定义。当前名义模型不用于跨 PVT 预测。</div><div class="form-error" ${inline?'':'id="form-error"'} data-form-error role="alert"></div></div>`;
}
function empty(title,description){return `<div class="empty-state">${icon('file')}<strong>${esc(title)}</strong>${esc(description)}</div>`;}
function plot(points,xlabel,ylabel,log=false){
  points=points.filter(p=>p.every(Number.isFinite));if(!points.length)return '<div class="scope-note">还没有真实曲线数据。</div>';
  const w=480,h=252,l=62,r=18,t=24,b=48;
  const xx=points.map(p=>log?Math.log10(p[0]):p[0]),yy=points.map(p=>p[1]);let xmin=Math.min(...xx),xmax=Math.max(...xx),ymin=Math.min(...yy),ymax=Math.max(...yy);
  if(xmin===xmax){xmin-=.5;xmax+=.5;}const pad=(ymax-ymin)*.08||Math.abs(ymin)*.08||1;ymin-=pad;ymax+=pad;
  const X=x=>l+(x-xmin)/(xmax-xmin)*(w-l-r),Y=y=>h-b-(y-ymin)/(ymax-ymin)*(h-t-b);
  let grid='',labels='';for(let k=0;k<5;k++){const y=ymin+(ymax-ymin)*k/4,py=Y(y);grid+=`<path d="M${l} ${py}H${w-r}" stroke="var(--border)"/>`;labels+=`<text x="${l-8}" y="${py+4}" text-anchor="end">${fmt(y,3)}</text>`;}
  const axis=v=>Math.abs(v)>=1e6?fmt(v/1e6,3)+'M':Math.abs(v)>=1e3?fmt(v/1e3,3)+'k':fmt(v,3);
  for(let k=0;k<5;k++){const x=xmin+(xmax-xmin)*k/4;labels+=`<text x="${X(x)}" y="${h-b+21}" text-anchor="${k===0?'start':k===4?'end':'middle'}">${axis(log?10**x:x)}</text>`;}
  const path=points.map((p,index)=>`${index?'L':'M'}${X(xx[index]).toFixed(2)} ${Y(p[1]).toFixed(2)}`).join(' ');
  return `<div class="mini-plot"><svg viewBox="0 0 ${w} ${h}" role="img" aria-label="${esc(ylabel)}"><g fill="var(--muted)" font-family="inherit" font-size="13">${grid}${labels}<text x="${(l+w-r)/2}" y="${h-5}" text-anchor="middle">${esc(xlabel)}</text><text x="${l}" y="15">${esc(ylabel)}</text></g><path d="M${l} ${t}V${h-b}H${w-r}" stroke="var(--border)" fill="none"/><path d="${path}" stroke="var(--primary)" stroke-width="1.7" fill="none"/>${points.length<30?points.map((p,index)=>`<circle cx="${X(xx[index])}" cy="${Y(p[1])}" r="2.5" fill="var(--primary)"/>`).join(''):''}</svg></div>`;
}

function metricsTable(job,evidence){
  const r=job.result || {},d=job.snapshot.draft,i=d.intent;
  const prediction=job.kind==='predict'?r:r.prediction || {};const pm=prediction.metrics || {};
  const low=prediction.interval95_low || prediction.interval_low || {},high=prediction.interval95_high || prediction.interval_high || {};
  const real=job.kind==='predict'?{}:(evidence?.report?.metrics || r.metrics || {});const report=evidence?.report;
  const target={gain_db:`≥ ${fmt(i.gain_db_min)}`,ugbw_hz:`≥ ${fmt(i.ugbw_hz_min/1e6)}`,phase_margin_deg:`${fmt(i.phase_margin_min)}–120`,power_mw:i.power_mw_max?`≤ ${fmt(i.power_mw_max)}`:'最小化',offset_v:`± ${fmt(i.offset_abs_max_v*1000)}`};
  return `<table class="data-table"><thead><tr><th>指标</th><th>设计目标</th><th>GP 预测 / 区间</th><th>SPICE</th><th>约束</th></tr></thead><tbody>${metricDefs.map(([key,label,unit,scale])=>{
    const valid=report?.constraint_status?.[key];let status='未验证',color='neutral';
    if(valid==='UNVERIFIABLE'){status='歧义';color='warning';}else if(real[key]!==undefined&&report){const pass=report.constraint_checks?.[key];status=pass?'通过':'不达标';color=pass?'success':'error';}
    if(key==='power_mw'&&real[key]!==undefined&&report&&!i.power_mw_max){status=report.result_state==='VERIFIED_FEASIBLE'?'已测':'待核验';color='neutral';}
    return `<tr><td>${label}<span class="unit">${unit}</span></td><td>${target[key]}</td><td>${fmt(pm[key]===undefined?null:pm[key]/scale)}${low[key]!==undefined?`<span class="interval">[${fmt(low[key]/scale,3)}, ${fmt(high[key]/scale,3)}]</span>`:''}</td><td>${fmt(real[key]===undefined?null:real[key]/scale)}</td><td><span class="inline-status ${color}">${status}</span></td></tr>`;
  }).join('')}</tbody></table>`;
}
async function getEvidence(job){if(!job?.result?.report)return null;if(!S.evidence[job.id])S.evidence[job.id]=await api('/api/jobs/'+job.id+'/evidence');return S.evidence[job.id];}
function exportsHTML(job){return `<div class="export-links"><a href="${fileURL(job.id,'report.md')}">导出设计报告</a><a href="${fileURL(job.id,'report.json')}">导出 JSON</a><a href="${fileURL(job.id,'curve.dat')}">AC 数据</a></div>`;}
async function renderBench(){
  $('#bench-footer').hidden=S.tab!=='parameters';
  if(S.tab==='parameters'){$('#bench-content').innerHTML=paramsHTML();$('#config-sync').textContent=S.dirty?'有修改待应用':`与聊天任务同步 · v${S.session?.draft.version || 1}`;return;}
  const job=viewedJob();if(!job){$('#bench-content').innerHTML=empty('还没有任务结果','配置并确认任务后，这里会显示真实运行记录。');return;}
  const jid=job.id;const tab=S.tab;const evidence=await getEvidence(job);
  if(viewedJob()?.id!==jid||S.tab!==tab)return;
  let html=`<div class="card-top"><span class="card-title">${modeNames[job.kind] || '规格解析'}</span>${badge(jobState(job))}</div><div class="snapshot-note">结果来自任务 v${job.snapshot.draft.version}${S.session?.draft.version!==job.snapshot.draft.version?`；当前草稿为 v${S.session.draft.version}`:''}。运行参数使用不可变快照。</div>`;
  if(tab==='results'){
    html+=metricsTable(job,evidence)+`<dl class="detail-pairs"><dt>真实仿真次数</dt><dd>${job.real_calls}</dd><dt>实际耗时</dt><dd>${fmt(job.elapsed_s)} s</dd><dt>设计条件</dt><dd>${esc(job.snapshot.draft.intent.process.toUpperCase())} / ${job.snapshot.draft.intent.voltage} V / ${job.snapshot.draft.intent.temperature_c}°C</dd></dl>`;
    if(job.trace.length)html+=`<div class="plot-heading">最优可行功耗<button class="icon-button" data-action="expand-optimization" data-job="${jid}" aria-label="放大优化曲线">${icon('expand')}</button></div>`+plot(job.trace.filter(x=>x.best_power_mw!==null).map(x=>[x.evaluation,x.best_power_mw]),'真实搜索次数','功耗 (mW)')+'<div class="plot-caption">只绘制已产生的真实搜索记录；歧义与失败保留在调用统计中。</div>';
    if(evidence?.available){html+='<h3 class="section-title form-section">最终器件参数</h3><dl class="detail-pairs">'+S.schema.variables.map(v=>`<dt>${esc(v.key)}</dt><dd>${fmt(evidence.report.params[v.key]*v.scale)} ${v.unit}</dd>`).join('')+'</dl>'+exportsHTML(job);}
    if(job.result?.prediction?.calibration_note || job.kind==='predict')html+='<div class="scope-note">预测区间不保证测量有效性；只有真实SPICE证据可以确认设计可行。</div>';
    if(job.error)html+=`<div class="form-error">${esc(job.error)}</div>`;
    if(job.events.length)html+='<details class="evidence-details"><summary>工具调用摘要</summary><ul class="step-list">'+job.events.filter(e=>e.phase==='completed').map(e=>`<li><span>${esc(e.tool || e.label)}</span><code>${fmt(e.elapsed_s,3)} s</code></li>`).join('')+'</ul></details>';
  }else if(!evidence?.available){html+=empty('尚无真实仿真证据','预测、等待执行或被拒绝的任务不会生成SPICE波形与真实性能。');}
  else{
    const r=evidence.record;
    html+=`<dl class="detail-pairs"><dt>仿真器</dt><dd>ngspice ${esc((r.ngspice.match(/ngspice-?\s*(\d+)/i)||[])[1] || '')}</dd><dt>PDK</dt><dd>SKY130 · 内容哈希追溯</dd><dt>工况</dt><dd>${esc(r.conditions.process.toUpperCase())} / ${r.conditions.voltage} V / ${r.conditions.temperature_c}°C</dd><dt>AC 密度</dt><dd>${r.ac_points_per_decade} 点/dec</dd><dt>单位增益交越</dt><dd>${r.unity_crossing_count ?? '—'} 个</dd></dl>`;
    for(const [field,title,unit] of [[1,'增益频率响应','增益 (dB)'],[2,'相位频率响应','注入传递相位 (°)']])html+=`<div class="plot-heading">${title}<button class="icon-button" data-action="expand-ac" data-field="${field}" data-job="${jid}" aria-label="放大${title}">${icon('expand')}</button></div>`+plot(evidence.curve.map(p=>[p[0],p[field]]),'频率 (Hz，对数)',unit,true);
    html+=exportsHTML(job)+`<details class="evidence-details"><summary>原始仿真日志</summary><pre>${esc(evidence.log)}</pre><a class="hint" href="${fileURL(jid,'ngspice.log')}">下载完整日志</a></details><details class="evidence-details"><summary>真实网表与器件参数</summary><pre>${esc(evidence.parameters+'\n'+evidence.netlist)}</pre><a class="hint" href="${fileURL(jid,'netlist.cir')}">下载网表</a></details><details class="evidence-details"><summary>性能提取与来源哈希</summary><pre>${esc(JSON.stringify({metrics:r.metrics,reliability:r.reliability,netlist_sha256:r.netlist_sha256,pdk_hash:r.pdk_content_hash || r.pdk_hash,run_id:r.run_id},null,2))}</pre></details>`;
    const pvt=evidence.report.pvt_verifications || [];html+=`<details class="evidence-details" ${pvt.length>1?'open':''}><summary>PVT 验证 · ${pvt.length} 个已声明工况</summary><table class="modal-table"><thead><tr><th>工况</th><th>真实状态</th></tr></thead><tbody>${pvt.map(v=>`<tr><td>${esc(v.conditions.process)} / ${v.conditions.voltage} V / ${v.conditions.temperature_c}°C</td><td>${badge(v.result_state)}</td></tr>`).join('')}</tbody></table></details><div class="scope-note">有限工况通过率不等于统计良率。未执行双仿真器比较，ALPS仅为接口预留。</div>`;
  }
  $('#bench-content').innerHTML=html;
}

function showConfigError(text){$$('[data-form-error]').forEach(el=>el.textContent=text);}
function syncConfigForms(source){
  const d=S.session.draft;
  $$('[data-config-form] input,[data-config-form] select').forEach(el=>{
    if(el===source||el===document.activeElement)return;
    if(el.dataset.intent){const v=d.intent[el.dataset.intent];el.value=v===null?'':el.tagName==='SELECT'?v:v/Number(el.dataset.multiplier || 1);}
    if(el.dataset.param)el.value=d.params[el.dataset.param]*Number(el.dataset.scale);
    if(el.hasAttribute('data-preset'))el.value=`${d.intent.process}|${d.intent.voltage}|${d.intent.temperature_c}`;
    if(el.hasAttribute('data-history'))el.checked=d.reuse_history;
    if(el.hasAttribute('data-profile'))el.value=d.prediction_profile;
    if(el.hasAttribute('data-enable-power'))el.checked=d.intent.power_mw_max!==null;
    if(el.dataset.corner!==undefined)el.checked=d.intent.pvt_conditions.some(c=>JSON.stringify(c)===JSON.stringify(cornerDefs[Number(el.dataset.corner)][1]));
  });
}
function dirty(source){
  S.dirty=true;S.signature='';$('#config-sync').textContent='有修改待应用';showConfigError('');
  if(!source?.closest('[data-config-form="inline"]'))renderConversation();
  syncConfigForms(source);$$('[data-inline-sync]').forEach(el=>el.textContent='有修改待保存 · 与右侧工作台同步');
}
function beginInlineEdit(id){
  const pending=[...S.session.messages].reverse().find(m=>m.kind==='spec');
  if(pending?.id!==id||pending.job_id||busy(activeJob())||S.applying)return;
  S.editingSpec=id;S.inlineOriginal={draft:copy(S.session.draft),dirty:S.dirty};renderConversation();
  revealInlineEditor();
  $('.inline-spec-editor input')?.focus({preventScroll:true});
}
function revealInlineEditor(){
  const card=$('.inline-spec-editor')?.closest('.spec-card');if(!card)return;
  const box=$('#conversation'),c=card.getBoundingClientRect(),b=box.getBoundingClientRect();
  if(c.height>box.clientHeight-16)box.scrollTop+=c.top-b.top-8;
  else if(c.bottom>b.bottom-8)box.scrollTop+=c.bottom-b.bottom+8;
  else if(c.top<b.top+8)box.scrollTop+=c.top-b.top-8;
}
function cancelInlineEdit(){
  if(S.applying){toast('配置正在保存，请稍候');return;}
  if(S.inlineOriginal){S.session.draft=copy(S.inlineOriginal.draft);S.dirty=S.inlineOriginal.dirty;}
  clearInlineEdit();S.signature='';renderConversation();if(S.tab==='parameters')renderBench();
}
async function saveInlineEdit(){
  const sid=S.session?.id,id=S.editingSpec;if(!id)return;
  try{
    while(S.dirty)await applyDraft();
    if(S.session?.id!==sid||S.editingSpec!==id)return;
    clearInlineEdit();S.signature='';renderConversation();if(S.tab==='parameters')renderBench();
  }catch(e){showConfigError(e.message);toast(e.message);}
}
async function applyDraft(){
  if(!S.session)return;
  if(S.applying)return S.applying;
  if(!S.dirty)return;
  const sid=S.session.id,draft=copy(S.session.draft);
  S.applying=(async()=>{
    try{const updated=await api('/api/sessions/'+sid+'/draft','POST',{draft,expected_version:draft.version});
      if(S.session?.id!==sid)return;
      // Preserve edits typed while the previous version was being saved.
      if(JSON.stringify(S.session.draft)===JSON.stringify(draft)){S.session=updated;S.dirty=false;}
      else{S.session.draft.version=updated.draft.version;S.session.messages=updated.messages;}
      if(S.editingSpec&&!S.dirty)S.inlineOriginal={draft:copy(S.session.draft),dirty:false};
      S.signature='';renderBench();renderConversation();toast('任务配置已同步 · v'+updated.draft.version);
    }catch(error){showConfigError(error.message);throw error;}
  })();
  try{return await S.applying;}finally{S.applying=null;}
}
async function run(){
  try{await ensureSession();while(S.dirty)await applyDraft();const sid=S.session.id;const job=await api('/api/sessions/'+sid+'/run','POST',{expected_version:S.session.draft.version});S.jobs[job.id]=job;if(S.session?.id!==sid)return;S.session=await api('/api/sessions/'+sid);S.viewJob=job.id;S.signature='';setPanel(true);setTab('results');render();history();}
  catch(e){toast(e.message);showConfigError(e.message);}
}
async function submit(){
  const text=$('#message-input').value.trim();if(!text||$('#send').disabled||busy(activeJob()))return;
  $('#send').disabled=true;
  try{await ensureSession();while(S.dirty)await applyDraft();const sid=S.session.id;const updated=await api('/api/sessions/'+sid+'/chat','POST',{text,mode:$('#task-mode').value});if(S.session?.id!==sid){await history();return;}clearInlineEdit();S.session=updated;$('#message-input').value='';resizeInput();
    if(S.session.active_job&&!S.jobs[S.session.active_job]){const job=await api('/api/jobs/'+S.session.active_job);S.jobs[job.id]=job;S.viewJob=job.id;}
    const last=S.session.messages.at(-1);if(last.kind==='spec'){setPanel(true);setTab('parameters');}S.signature='';render();await history();
  }catch(e){toast(e.message);}finally{$('#send').disabled=false;}
}
function modal(title,html){$('#modal-title').textContent=title;$('#modal-content').innerHTML=html;math($('#modal-content'));if(!$('#modal').open)$('#modal').showModal();}
async function settings(){
  modal('系统设置',`<div class="settings-row"><div><p>本地 Qwen 7B 解析需求</p><small>启用后进行真实本地模型调用；数值仍由优化器和SPICE生成。</small></div><input type="checkbox" id="setting-llm" ${S.schema.settings.use_llm?'checked':''} aria-label="启用本地Qwen解析"></div><div class="settings-row"><div><p>模型 Python</p><small>使用已准备的独立 CUDA 环境</small></div><input type="text" id="setting-python" value="${esc(S.schema.settings.local_python)}" aria-label="模型Python路径"></div><h3 class="section-title form-section">仿真后端</h3><table class="modal-table"><thead><tr><th>后端</th><th>状态</th><th>说明</th></tr></thead><tbody>${S.schema.backends.map(b=>`<tr><td>${b.simulator_name==='alps'?'Empyrean ALPS':b.simulator_name}</td><td>${b.execution_enabled?'可用':'不可执行'}</td><td>${b.execution_enabled?'本机版本已检测，使用真实仿真适配器':'未安装 / 未授权验证；仅预留接口'}</td></tr>`).join('')}</tbody></table><div class="card-actions"><button class="primary" data-action="save-settings">保存设置</button></div><div class="scope-note">服务仅绑定本机。停止为协作式取消：当前工具安全结束后不再提交后续调用。</div>`);
}
async function experiments(){
  modal('实验与历史记录','<div class="empty-state">正在读取真实实验记录…</div>');
  const e=await api('/api/experiments');const results=e.model?.results || {};
  let html='<p class="scope-note">以下是已保存的历史实验，不是本次任务的新仿真结果。</p><h3 class="section-title">代理模型独立评价</h3><table class="modal-table"><thead><tr><th>模型</th><th>有效测试数</th><th>平均 NRMSE</th><th>有效子群错放</th></tr></thead><tbody>'+Object.entries(results).map(([key,r])=>`<tr><td>${esc(key)}</td><td>${r.valid_n}</td><td>${fmt(r.mean_nrmse,5)}</td><td>${r.false_pass_valid}</td></tr>`).join('')+'</tbody></table><img class="modal-figure" src="/figures/v1_0/learning_curve.png" alt="真实数据规模学习曲线">';
  html+='<h3 class="section-title">已仿真设计</h3><table class="modal-table"><thead><tr><th>来源</th><th>状态</th><th>功耗 (mW)</th><th>增益 (dB)</th></tr></thead><tbody>'+e.history.map(r=>`<tr><td>${esc(r.design_id.slice(0,10))}</td><td>${esc(r.status)}</td><td>${fmt(r.metrics.power_mw)}</td><td>${fmt(r.metrics.gain_db)}</td></tr>`).join('')+'</tbody></table><p class="scope-note">历史候选仍需新的真实验证。状态法与RAG的负结果保留，未宣称普遍优化加速。</p>';
  modal('实验与历史记录',html);
}
async function knowledge(){modal('电路与知识库',`<h3 class="section-title">SMC Amplifier</h3><p>当前已验收的设计拓扑为SKY130 SMC放大器，开放五个尺寸与偏置变量。</p><table class="modal-table"><thead><tr><th>参数</th><th>合法范围</th><th>步长</th></tr></thead><tbody>${S.schema.variables.map(v=>`<tr><td>${v.key}</td><td>${fmt(v.min)}–${fmt(v.max)} ${v.unit}</td><td>${fmt(v.step)} ${v.unit}</td></tr>`).join('')}</tbody></table><p class="scope-note">知识来源包含项目源码分析、ngspice/SKY130官方资料摘要和真实仿真经验。引用存在不代表生成结论一定正确。</p><div class="card-actions"><button class="primary" data-action="ask-knowledge">开始专业知识问答</button></div>`);}

async function poll(){
  if(S.polling||!S.session?.active_job)return;S.polling=true;
  try{
    const old=S.jobs[S.session.active_job];if(!busy(old))return;
    const job=await api('/api/jobs/'+S.session.active_job);S.jobs[job.id]=job;
    if(!busy(job)){S.session=await api('/api/sessions/'+S.session.id);S.signature='';if(job.kind==='parse'&&job.state==='COMPLETED'){setPanel(true);setTab('parameters');}await history();}
    render();
  }catch(e){console.error(e);}finally{S.polling=false;}
}

document.addEventListener('click',async event=>{
  const action=event.target.closest('[data-action]');const session=event.target.closest('[data-session]');const shortcut=event.target.closest('[data-task]');
  if(session){try{await loadSession(session.dataset.session);}catch(e){toast(e.message);}return;}
  if(shortcut){const mode=shortcut.dataset.task;$('#task-mode').value=mode;$('#message-input').value={design:'寻找增益至少80 dB、带宽至少1 MHz、相位裕度至少60度且功耗尽可能低的SMC放大器',predict:'预测当前器件参数的电路性能',simulate:'对当前器件参数运行真实SPICE仿真',knowledge:'什么是相位裕度，测量出现多交越时应该如何理解？'}[mode];resizeInput();$('#message-input').focus();return;}
  if(!action)return;
  try{
    const a=action.dataset.action;
    if(a==='run')return await run();
    if(a==='edit-spec'){beginInlineEdit(action.dataset.message);return;}
    if(a==='cancel-spec'){cancelInlineEdit();return;}
    if(a==='parameters'){await ensureSession();setPanel(true);setTab('parameters');return;}
    if(a==='job'||a==='evidence'){if($('#modal').open)$('#modal').close();S.viewJob=action.dataset.job;setPanel(true);setTab(a==='evidence'?'evidence':'results');return;}
    if(a==='report'){const job=S.jobs[action.dataset.job];modal('电路设计报告',`${badge(jobState(job))}<p class="scope-note">报告从当前任务的新鲜真实验证句柄生成。</p>${exportsHTML(job)}<div class="card-actions"><button class="secondary" data-action="evidence" data-job="${job.id}">查看原始证据</button></div>`);return;}
    if(a==='citation'){const m=S.session.messages.find(x=>x.id===action.dataset.message);const c=m.citations[Number(action.dataset.index)];modal('专业知识来源',`<div class="scope-note">${esc(c.source)} · 行 ${c.line} · ${esc(c.id)}</div><div class="markdown">${markdown(c.text)}</div>`);return;}
    if(a==='expand-ac'){const job=S.jobs[action.dataset.job];const e=await getEvidence(job);const field=Number(action.dataset.field);modal(field===1?'增益频率响应':'相位频率响应',plot(e.curve.map(p=>[p[0],p[field]]),'频率 (Hz，对数)',field===1?'增益 (dB)':'注入传递相位 (°)',true)+`<a class="secondary" href="${fileURL(job.id,'curve.dat')}">下载完整真实数据</a>`);return;}
    if(a==='expand-optimization'){const job=S.jobs[action.dataset.job];modal('真实优化收敛曲线',plot(job.trace.filter(x=>x.best_power_mw!==null).map(x=>[x.evaluation,x.best_power_mw]),'真实搜索次数','最优可行功耗 (mW)')+'<table class="modal-table"><thead><tr><th>调用</th><th>状态</th><th>最佳功耗 (mW)</th></tr></thead><tbody>'+job.trace.map(x=>`<tr><td>${x.evaluation}</td><td>${esc(x.status)}</td><td>${fmt(x.best_power_mw)}</td></tr>`).join('')+'</tbody></table>');return;}
    if(a==='save-settings'){S.schema.settings=await api('/api/settings','POST',{use_llm:$('#setting-llm').checked,local_python:$('#setting-python').value});$('#model-status').textContent=S.schema.settings.use_llm?'Qwen 7B · 本地':'Qwen 7B · 可选';$('#modal').close();toast('设置已保存');return;}
    if(a==='ask-knowledge'){$('#modal').close();$('#task-mode').value='knowledge';$('#message-input').focus();}
  }catch(e){toast(e.message);}
});

document.addEventListener('input',event=>{
  if(!S.session||!event.target.closest('[data-config-form]'))return;const el=event.target,d=S.session.draft;
  if(el.dataset.intent){d.intent[el.dataset.intent]=el.tagName==='SELECT'?el.value:(el.value===''?null:Number(el.value)*Number(el.dataset.multiplier || 1));if(el.dataset.intent==='budget')d.intent.max_real_calls=Number(el.value)+2+d.intent.pvt_conditions.length;dirty(el);}
  if(el.dataset.param){d.params[el.dataset.param]=Number(el.value)/Number(el.dataset.scale);dirty(el);}
});
document.addEventListener('change',event=>{
  if(!S.session||!event.target.closest('[data-config-form]'))return;const el=event.target,d=S.session.draft;
  if(el.hasAttribute('data-preset')){const [p,v,t]=el.value.split('|');Object.assign(d.intent,{process:p,voltage:Number(v),temperature_c:Number(t)});dirty(el);}
  if(el.hasAttribute('data-enable-power')){d.intent.power_mw_max=el.checked ? .3 : null;dirty(el);renderBench();renderConversation();}
  if(el.hasAttribute('data-history')){d.reuse_history=el.checked;dirty(el);}
  if(el.hasAttribute('data-profile')){d.prediction_profile=el.value;dirty(el);}
  if(el.dataset.corner!==undefined){const value=cornerDefs[Number(el.dataset.corner)][1];d.intent.pvt_conditions=d.intent.pvt_conditions.filter(c=>JSON.stringify(c)!==JSON.stringify(value));if(el.checked)d.intent.pvt_conditions.push(copy(value));dirty(el);}
});
document.addEventListener('submit',event=>{if(event.target.matches('.inline-spec-editor')){event.preventDefault();saveInlineEdit();}});
$('#composer').addEventListener('submit',event=>{event.preventDefault();submit();});
$('#message-input').addEventListener('input',resizeInput);
$('#message-input').addEventListener('keydown',event=>{if(event.key==='Enter'&&!event.shiftKey&&!event.isComposing){event.preventDefault();if(!busy(activeJob()))submit();}});
$('#new-chat').onclick=newChat;
$('#history-search').oninput=()=>{clearTimeout(history.timer);history.timer=setTimeout(history,180);};
$('#toggle-sidebar').innerHTML=icon('sidebar');$('#header-bench').innerHTML=icon('panel');$('#conversation-bench').innerHTML=icon('panel');$('#composer-bench').innerHTML=icon('panel');$('#close-bench').innerHTML=icon('close');$('#close-modal').innerHTML=icon('close');$('#attach').innerHTML=icon('plus');$('#send').innerHTML=icon('arrow');$('#stop').innerHTML=icon('stop');$('#regenerate').innerHTML=icon('refresh');
$$('[data-icon]').forEach(el=>el.innerHTML=icon(el.dataset.icon));
$('#toggle-sidebar').onclick=()=>{$('#layout').classList.toggle('sidebar-collapsed');localStorage.setItem('analogpilot-sidebar',String($('#layout').classList.contains('sidebar-collapsed')));};
for(const id of ['header-bench','conversation-bench','composer-bench'])$('#'+id).onclick=async()=>{await ensureSession();setPanel(!S.panel);};
$('#close-bench').onclick=()=>setPanel(false);$('#drawer-backdrop').onclick=()=>setPanel(false);
$$('[data-tab]').forEach(el=>el.onclick=()=>setTab(el.dataset.tab));
$('#apply-config').onclick=()=>applyDraft().catch(e=>toast(e.message));
$('#stop').onclick=async()=>{const job=activeJob();try{if(job){S.jobs[job.id]=await api('/api/jobs/'+job.id+'/cancel','POST',{});render();}}catch(e){toast(e.message);}};
$('#attach').onclick=()=>$('#import-file').click();
$('#import-file').onchange=async event=>{const file=event.target.files[0];if(!file)return;try{if(file.size>131072)throw new Error('参数文件上限128KiB');await ensureSession();S.session=await api('/api/sessions/'+S.session.id+'/import','POST',{text:await file.text()});clearInlineEdit();S.dirty=false;S.signature='';setPanel(true);setTab('parameters');render();history();toast('参数已导入，真实性能需重新验证');}catch(e){toast(e.message);}event.target.value='';};
$('#nav-settings').onclick=settings;$('#model-status').onclick=settings;$('#nav-knowledge').onclick=knowledge;$('#nav-experiments').onclick=experiments;
$('#close-modal').onclick=()=>$('#modal').close();
$('#regenerate').onclick=()=>{const user=[...(S.session?.messages || [])].reverse().find(m=>m.role==='user');if(user){$('#message-input').value=user.text;resizeInput();$('#message-input').focus();toast('已放回输入框；发送后建立新的任务版本');}};
const handle=$('#resize-handle');let drag=null;
const setWidth=w=>{const max=Math.min(560,window.innerWidth-($('#layout').classList.contains('sidebar-collapsed')?0:220)-440);const width=Math.max(360,Math.min(max,w));document.documentElement.style.setProperty('--bench-width',width+'px');localStorage.setItem('analogpilot-bench-width',String(width));};
handle.onpointerdown=event=>{drag={x:event.clientX,width:$('#design-bench').getBoundingClientRect().width};handle.setPointerCapture(event.pointerId);document.body.classList.add('resizing');};
handle.onpointermove=event=>{if(drag)setWidth(drag.width+drag.x-event.clientX);};
handle.onpointerup=()=>{drag=null;document.body.classList.remove('resizing');};
handle.onkeydown=event=>{if(['ArrowLeft','ArrowRight'].includes(event.key)){event.preventDefault();setWidth($('#design-bench').getBoundingClientRect().width+(event.key==='ArrowLeft'?16:-16));}};
window.addEventListener('resize',()=>{if(S.editingSpec)revealInlineEditor();});

async function init(){
  try{S.schema=await api('/api/schema');const ng=S.schema.backends.find(b=>b.simulator_name==='ngspice');$('#simulator-status').innerHTML=`<i class="status-dot ${ng.execution_enabled?'success':'warning'}"></i>ngspice ${ng.execution_enabled?'可用':'未就绪'}`;$('#model-status').textContent=S.schema.settings.use_llm?'Qwen 7B · 本地':'Qwen 7B · 可选';
    if(localStorage.getItem('analogpilot-sidebar')==='true')$('#layout').classList.add('sidebar-collapsed');const width=Number(localStorage.getItem('analogpilot-bench-width'));if(width)setWidth(width);
    const id=localStorage.getItem('analogpilot-session');if(id){try{await loadSession(id);}catch{localStorage.removeItem('analogpilot-session');newChat();}}else{render();await history();}
    resizeInput();setInterval(poll,650);
  }catch(error){toast('后端连接失败：'+error.message);$('#simulator-status').textContent='后端未连接';console.error(error);}
}
init();
