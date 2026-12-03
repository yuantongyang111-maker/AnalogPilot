/* Actual Chrome/HTTP end-to-end evidence. --real executes ONE frozen 11-call task. */
const {chromium}=require('../../tools/ui_playwright_node');
const fs=require('fs'),path=require('path'),assert=require('assert');
const root=path.resolve(__dirname,'..'),out=path.join(root,'experiments/ui_redesign');
const base='http://127.0.0.1:8765',sizes=[[1920,1080],[1440,900],[1280,800]];
const save=(n,v)=>fs.writeFileSync(path.join(out,n),JSON.stringify(v,null,2));
async function main(){
 const browser=await chromium.launch({executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe',headless:true});
 const context=await browser.newContext({viewport:{width:1440,height:900},acceptDownloads:true});
 const page=await context.newPage(),errors=[],checks=[];
 page.on('pageerror',e=>errors.push(e.message));
 const shot=async n=>page.screenshot({path:path.join(out,n+'.png')});
 const req=async(u,body)=>{const r=body?await context.request.post(base+u,{data:body}):await context.request.get(base+u);assert(r.ok(),await r.text());return r.json();};
 const session=()=>page.evaluate(()=>localStorage.getItem('analogpilot-session'));
 const send=async(text,mode='auto')=>{await page.locator('#task-mode').selectOption(mode);await page.locator('#message-input').fill(text);await page.locator('#message-input').press('Enter');await page.waitForFunction(()=>!document.querySelector('#send').disabled);};
 try{
  await page.goto(base);await page.waitForFunction(()=>document.querySelector('#simulator-status').textContent.includes('可用'));
  for(const [width,height] of sizes){await page.setViewportSize({width,height});await shot(`round2_home_${width}x${height}`);assert(await page.locator('#design-bench').isHidden());assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),width);}
  await page.setViewportSize({width:1440,height:900});checks.push('home_three_sizes_no_overflow_panel_closed');
  await send('寻找增益至少80 dB、带宽至少1 MHz、相位裕度至少60度且功耗尽可能低的SMC放大器');
  await page.locator('[data-intent="budget"]').fill('9');
  await page.locator('summary').filter({hasText:'运行与模型设置'}).click();
  await page.locator('[data-history]').uncheck();await page.locator('#apply-config').click();
  await page.waitForFunction(()=>document.querySelector('#config-sync').textContent.includes('v3'));
  const sid=await session(),s=await req('/api/sessions/'+sid);assert.equal(s.draft.intent.budget,9);assert.equal(s.draft.intent.max_real_calls,11);assert.equal(s.draft.reuse_history,false);assert.equal(s.draft.intent.pvt_conditions.length,0);
  assert((await page.locator('[data-component="DesignSpecCard"]').last().textContent()).includes('9 次'));
  assert(await page.locator('option[value="alps"]').isDisabled());assert(await page.locator('option[value="cross"]').isDisabled());checks.push('canonical_form_chat_sync_and_disabled_commercial_backends');
  await shot('round2_spec_1440x900');
  if(process.argv.includes('--real')){
   const plan=JSON.parse(fs.readFileSync(path.join(out,'real_task_plan.json'),'utf8'));assert.equal(plan.search_calls,9);assert.equal(plan.max_real_calls,11);
   assert(!fs.existsSync(path.join(out,'real_task_started.json')),'Real task already attempted; restore existing evidence instead of repeating');
   save('real_task_started.json',{session_id:sid,draft:s.draft,utc:new Date().toISOString(),scope:'ONE actual task; never auto-repeat'});
   await page.locator('[data-action="run"]').last().click();
   await page.waitForFunction(()=>document.querySelector('#stop').hidden===false);
   let jid,last,progressCaptured=false;const deadline=Date.now()+15*60*1000;
   while(Date.now()<deadline){
    const state=await req('/api/sessions/'+sid);jid=state.active_job;if(!jid){await page.waitForTimeout(500);continue;}
    last=await req('/api/jobs/'+jid);save('real_task_latest.json',last);
    if(last.trace.length&&!progressCaptured&&last.state==='RUNNING'){await shot('real_optimization_running');progressCaptured=true;}
    if(!['QUEUED','RUNNING','CANCEL_REQUESTED'].includes(last.state))break;
    await page.waitForTimeout(1500);
   }
   assert(last&&last.state==='COMPLETED',JSON.stringify(last?.error));assert.equal(last.real_calls,11);assert.equal(last.trace.length,9);assert.equal(last.result.result_state,'VERIFIED_FEASIBLE');
   save('real_task_result.json',last);checks.push('actual_9_search_2_final_spice_verified_feasible');
   await page.waitForFunction(()=>document.querySelector('[data-component="OptimizationResultCard"]')!==null);
   for(const [width,height] of sizes){await page.setViewportSize({width,height});await page.locator('[data-tab="results"]').click();await page.waitForTimeout(500);await shot(`round2_result_${width}x${height}`);assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),width);}
   await page.setViewportSize({width:1440,height:900});await page.locator('[data-tab="evidence"]').click();await page.waitForFunction(()=>document.querySelectorAll('#bench-content .mini-plot').length===2);
   const evidence=await req('/api/jobs/'+jid+'/evidence');assert(evidence.available&&evidence.curve.length>100);save('real_evidence_summary.json',{record:evidence.record,curve_rows:evidence.curve.length,verification_id:evidence.report.verification_id});
   await shot('round2_evidence_1440x900');
   await page.locator('summary').filter({hasText:'原始仿真日志'}).click();assert((await page.locator('.evidence-details pre').first().textContent()).includes('ngspice'));
   await shot('round2_raw_log');
   const downloads=[];
   for(const name of ['report.md','report.json','curve.dat','ngspice.log','netlist.cir']){
    const r=await context.request.get(`${base}/api/jobs/${jid}/download?name=${encodeURIComponent(name)}`);assert(r.ok());const body=await r.body();assert(body.length>50);fs.writeFileSync(path.join(out,'export_'+name),body);downloads.push({name,bytes:body.length});
   }
   // Also exercise the actual browser anchor/download path.
   const dlPromise=page.waitForEvent('download');await page.locator('#bench-content a').filter({hasText:'导出设计报告'}).click();const dl=await dlPromise;await dl.saveAs(path.join(out,'browser_download_report.md'));assert.equal(await dl.failure(),null);
   save('download_checks.json',downloads);checks.push('actual_waveforms_raw_logs_and_five_exports_browser_download');
   await page.reload();await page.waitForFunction(()=>document.querySelector('[data-component="OptimizationResultCard"]')!==null);assert.equal(await session(),sid);checks.push('history_restore_same_verified_task');
   await page.locator('[data-tab="parameters"]').click();await page.locator('[data-intent="gain_db_min"]').fill('90');await page.locator('#apply-config').click();
   const updated=await req('/api/sessions/'+sid),old=await req('/api/jobs/'+jid);assert.equal(updated.draft.intent.gain_db_min,90);assert.equal(old.snapshot.draft.intent.gain_db_min,80);assert.equal(old.snapshot_sha256,last.snapshot_sha256);checks.push('new_version_preserves_immutable_real_snapshot');
  }
  save('round2_browser.json',{checks,errors,utc:new Date().toISOString(),browser:browser.version()});assert.deepEqual(errors,[]);
 }catch(error){save('browser_failure_'+Date.now()+'.json',{error:error.stack,checks,errors});await shot('browser_failure_'+Date.now());throw error;}
 finally{await browser.close();}
}
main().catch(e=>{console.error(e);process.exitCode=1;});
