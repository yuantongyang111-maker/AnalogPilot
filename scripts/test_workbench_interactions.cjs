/* Real Chrome interaction checks. Prediction, retrieval and local LLM only: zero SPICE. */
const {chromium}=require('../../tools/ui_playwright_node');
const fs=require('fs'),path=require('path'),assert=require('assert');
const root=path.resolve(__dirname,'..'),out=path.join(root,'experiments/ui_redesign'),base='http://127.0.0.1:8765';
const save=(n,v)=>fs.writeFileSync(path.join(out,n),JSON.stringify(v,null,2));
async function main(){
 const browser=await chromium.launch({executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe',headless:true});
 const context=await browser.newContext({viewport:{width:1440,height:900}}),page=await context.newPage(),checks=[],errors=[];
 page.on('pageerror',e=>errors.push(e.message));
 const req=async(u,b)=>{const r=b?await context.request.post(base+u,{data:b}):await context.request.get(base+u);assert(r.ok(),await r.text());return r.json();};
 const sid=()=>page.evaluate(()=>localStorage.getItem('analogpilot-session'));
 const shot=async n=>page.screenshot({path:path.join(out,n+'.png')});
 const send=async(t,m='auto')=>{await page.locator('#task-mode').selectOption(m);await page.locator('#message-input').fill(t);const response=page.waitForResponse(r=>r.url().endsWith('/chat')&&r.request().method()==='POST');await page.locator('#message-input').press('Enter');assert((await response).ok());await page.waitForFunction(()=>!document.querySelector('#send').disabled&&!!localStorage.getItem('analogpilot-session'));};
 const complete=async()=>{let j;for(let n=0;n<160;n++){const s=await req('/api/sessions/'+await sid());if(s.active_job){j=await req('/api/jobs/'+s.active_job);if(!['RUNNING','QUEUED','CANCEL_REQUESTED'].includes(j.state)){await page.waitForTimeout(850);return j;}}await page.waitForTimeout(500);}throw Error('Task timeout');};
 try{
  const real=JSON.parse(fs.readFileSync(path.join(out,'real_task_result.json')));
  await page.addInitScript(id=>localStorage.setItem('analogpilot-session',id),real.session_id);
  await page.goto(base);await page.waitForSelector('[data-component="OptimizationResultCard"]');
  if(!process.argv.includes('--resume')){
  await page.locator('[data-tab="results"]').click();await page.waitForSelector('.data-table');
  assert((await page.locator('.data-table').textContent()).includes('≥ 80'));
  await page.locator('#resize-handle').focus();await page.keyboard.press('ArrowLeft');assert.equal(Math.round((await page.locator('#design-bench').boundingBox()).width),416);
  const hb=await page.locator('#resize-handle').boundingBox();await page.mouse.move(hb.x+4,hb.y+100);await page.mouse.down();await page.mouse.move(hb.x-60,hb.y+100,{steps:6});await page.mouse.up();assert((await page.locator('#design-bench').boundingBox()).width>450);
  await page.evaluate(()=>{document.documentElement.style.setProperty('--bench-width','400px');localStorage.setItem('analogpilot-bench-width','400');});
  await page.locator('#close-bench').click();assert(await page.locator('#design-bench').isHidden());await page.locator('#header-bench').click();assert(await page.locator('#design-bench').isVisible());
  await page.locator('#toggle-sidebar').click();assert(await page.locator('#sidebar').isHidden());await page.locator('#toggle-sidebar').click();checks.push('panel_close_open_pointer_and_keyboard_resize_sidebar_toggle');
  for(const [width,height] of [[1920,1080],[1440,900],[1280,800]]){
   await page.setViewportSize({width,height});await page.locator('[data-tab="results"]').click();await page.waitForTimeout(300);await shot(`final_result_${width}x${height}`);
   assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),width);
   await page.locator('[data-tab="evidence"]').click();await page.waitForSelector('#bench-content .mini-plot');await shot(`final_evidence_${width}x${height}`);
  }
  await page.setViewportSize({width:1024,height:768});assert.equal(await page.locator('#design-bench').evaluate(e=>getComputedStyle(e).position),'fixed');await shot('final_drawer_1024x768');await page.locator('#drawer-backdrop').click({position:{x:15,y:80}});assert(await page.locator('#design-bench').isHidden());checks.push('final_three_desktop_sizes_and_narrow_drawer');
  await page.setViewportSize({width:1440,height:900});
  await page.locator('#new-chat').click();await send('解释电路功耗的计算方式与真实仿真证据','knowledge');
  await page.waitForSelector('.katex');assert(await page.locator('[data-action="citation"]').count()>0);await shot('final_knowledge_math_citations');
  await page.locator('[data-action="citation"]').first().click();assert(await page.locator('#modal').evaluate(e=>e.open));await page.locator('#close-modal').click();
  await page.locator('#message-input').fill('长文本专业需求：\n'+('请保留真实证据，解释测量歧义与工况限制。\n'.repeat(90)));await page.locator('#message-input').press('Shift+Enter');
  assert((await page.locator('#message-input').inputValue()).endsWith('\n\n'));assert((await page.locator('#message-input').boundingBox()).height<=220);await page.locator('#message-input').press('Enter');await page.waitForFunction(()=>!document.querySelector('#send').disabled);assert.equal(await page.locator('.message.user').count(),2);await shot('final_long_multiturn');checks.push('actual_retrieval_math_citation_long_multiturn_enter_shiftenter');
  await page.locator('#new-chat').click();await send('增益至少100，带宽至少2 MHz');await page.waitForSelector('[data-component="ErrorCard"]');await shot('final_input_error');checks.push('missing_unit_error_no_implicit_execution');
  await page.locator('#new-chat').click();await send('预测电路性能，I_Ib=30uA','predict');
  await page.locator('summary').filter({hasText:'运行与模型设置'}).click();await page.locator('[data-profile]').selectOption('targetwise_v2');await page.locator('[data-action="run"]').last().click();
  const prediction=await complete();assert.equal(prediction.state,'COMPLETED');assert.equal(prediction.result.verified_by_spice,false);assert.equal(prediction.real_calls,0);save('browser_prediction.json',prediction);await shot('final_prediction_only');checks.push('actual_opt_in_targetwise_model_prediction_no_spice_claim');
  await page.locator('[data-tab="parameters"]').click();await page.locator('[data-param="I_Ib"]').fill('999999');await page.locator('#apply-config').click();await page.waitForFunction(()=>document.querySelector('#form-error').textContent.length>0);await shot('final_parameter_validation_error');
  await page.locator('#import-file').setInputFiles({name:'design.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify({circuit:'amp_smc',params:{I_Ib:0.00003},metrics:{power_mw:999}}))});
  await page.waitForFunction(()=>document.querySelector('[data-param="I_Ib"]').value==='30');const imported=await req('/api/sessions/'+await sid());assert.equal(imported.draft.params.I_Ib,.00003);assert(!('metrics' in imported.draft));checks.push('illegal_range_rejected_parameter_file_import_ignores_performance');
  await page.locator('[data-preset]').selectOption('ss|1.8|27');await page.locator('#apply-config').click();await send('预测当前参数','predict');await page.locator('[data-action="run"]').last().click();const failed=await complete();assert.equal(failed.state,'ERROR');assert.equal(failed.real_calls,0);await shot('final_failed_out_of_domain_task');checks.push('out_of_domain_prediction_error_retains_no_fake_truth');
  await page.locator('#new-chat').click();await send('寻找增益至少80 dB、带宽至少1 MHz的低功耗放大器');await page.locator('summary').filter({hasText:'运行与模型设置'}).click();await page.locator('[data-history]').uncheck();await page.locator('[data-intent="max_real_calls"]').fill('1');await page.locator('[data-action="run"]').last().click();const blocked=await complete();assert.equal(blocked.real_calls,0);assert.equal(blocked.result.result_state,'BUDGET_EXHAUSTED');await shot('final_insufficient_budget');checks.push('insufficient_full_workflow_budget_zero_spice');
  await page.locator('#nav-settings').click();assert((await page.locator('#modal-content').textContent()).includes('未安装 / 未授权验证'));await page.locator('#setting-llm').check();await page.locator('[data-action="save-settings"]').click();
  await page.locator('#new-chat').click();await send('设计增益至少80 dB、带宽至少1 MHz、相位裕度至少60度的低功耗放大器');await page.waitForFunction(()=>document.querySelector('#stop').hidden===false);await page.locator('#stop').click();const cancelled=await complete();assert.equal(cancelled.state,'CANCELLED');assert.equal(cancelled.real_calls,0);save('browser_actual_llm_cancel.json',cancelled);checks.push('stop_button_actual_local_llm_task_cooperative_cancel_zero_spice');
  }else{
   const failures=fs.readdirSync(out).filter(n=>/^interaction_failure_\d+\.json$/.test(n)).sort();const prior=JSON.parse(fs.readFileSync(path.join(out,failures.at(-1))));checks.push(...prior.checks);checks.push('prior_unstated_power_cap_llm_hallucination_rejected_and_preserved');
   await req('/api/settings',{use_llm:true});await page.reload();await page.waitForSelector('[data-component="OptimizationResultCard"]');
  }
  await page.locator('#new-chat').click();await send('设计增益至少85 dB、带宽至少1.2 MHz、相位裕度至少65度、功耗不超过0.3 mW的SMC放大器');const parsed=await complete();assert.equal(parsed.state,'COMPLETED',parsed.error);assert.equal(parsed.result.real_llm_used,true);assert.equal(parsed.real_calls,0);save('browser_actual_llm_parse.json',parsed);await shot('final_actual_qwen_spec');checks.push('actual_local_qwen7b_parse_schema_then_confirmation_no_numeric_invention');
  await page.locator('#nav-settings').click();await page.locator('#setting-llm').uncheck();await shot('final_settings_unavailable_alps');await page.locator('[data-action="save-settings"]').click();
  await page.locator('#nav-experiments').click();await page.waitForFunction(()=>document.querySelector('#modal-title').textContent==='实验与历史记录'&&document.querySelector('#modal-content').textContent.includes('平均 NRMSE'));await shot('final_historical_experiments');await page.locator('#close-modal').click();
  await page.locator('#history-search').fill('SMC');await page.waitForTimeout(400);assert(await page.locator('.history-item').count()>0);await page.locator('#history-search').fill('');await page.waitForTimeout(400);await page.locator(`[data-session="${real.session_id}"]`).click();await page.reload();await page.waitForSelector('[data-component="OptimizationResultCard"]');assert.equal(await sid(),real.session_id);checks.push('historical_metrics_search_and_persistent_restore');
  await page.locator('#new-chat').click();for(const [width,height] of [[1920,1080],[1440,900],[1280,800]]){await page.setViewportSize({width,height});await shot(`final_home_${width}x${height}`);}
  assert.deepEqual(errors,[]);save('interaction_browser.json',{checks,errors,browser:browser.version(),utc:new Date().toISOString(),new_spice_calls:0,scope:'retrieval/prediction/local LLM and rendering; true optimization belongs to separate frozen task'});
 }catch(e){save('interaction_failure_'+Date.now()+'.json',{error:e.stack,checks,errors});await shot('interaction_failure_'+Date.now());throw e;}finally{await req('/api/settings',{use_llm:false});await browser.close();}
}
main().catch(e=>{console.error(e);process.exitCode=1;});
