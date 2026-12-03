/* Actual browser + persistence regression for editing directly inside DesignSpecCard. */
const {chromium}=require('../../tools/ui_playwright_node');
const fs=require('fs'),path=require('path'),assert=require('assert');
const root=path.resolve(__dirname,'..'),out=path.join(root,'experiments/inline_config');fs.mkdirSync(out,{recursive:true});
const url='http://127.0.0.1:8767';
async function main(){
 const browser=await chromium.launch({executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe',headless:true});
 const context=await browser.newContext({viewport:{width:1440,height:900}}),page=await context.newPage();const checks=[],errors=[];
 page.on('pageerror',e=>errors.push(e.message));
 const req=async p=>{const r=await context.request.get(url+p);assert(r.ok(),await r.text());return r.json();};
 const session=async()=>req('/api/sessions/'+await page.evaluate(()=>localStorage.getItem('analogpilot-session')));
 const card=()=>page.locator('[data-component="DesignSpecCard"]').last();
 const inline=()=>card().locator('[data-config-form="inline"]');
 const bench=()=>page.locator('[data-config-form="bench"]');
 const edit=()=>card().getByRole('button',{name:'修改配置',exact:true}).click();
 const save=async()=>{const response=page.waitForResponse(r=>r.url().endsWith('/draft')&&r.request().method()==='POST');await card().getByRole('button',{name:'保存配置',exact:true}).click();return response;};
 const chat=async text=>{await page.locator('#task-mode').selectOption('auto');await page.locator('#message-input').fill(text);const response=page.waitForResponse(r=>r.url().endsWith('/chat'));await page.locator('#message-input').press('Enter');assert((await response).ok());await page.waitForFunction(()=>!document.querySelector('#send').disabled);};
 try{
  await page.goto(url);await page.waitForFunction(()=>document.querySelector('#simulator-status').textContent.includes('可用'));
  await chat('寻找增益至少80 dB、带宽至少1 MHz、相位裕度至少60度，功耗不超过0.3 mW的SMC放大器');
  await page.locator('#close-bench').click();await edit();assert(await inline().isVisible());assert(await page.locator('#design-bench').isHidden());
  const gain=inline().locator('[data-intent="gain_db_min"]');await gain.fill('');await gain.pressSequentially('95',{delay:60});assert(await gain.evaluate(el=>el===document.activeElement));assert.equal(await gain.inputValue(),'95');
  assert.equal(await bench().locator('[data-intent="gain_db_min"]').inputValue(),'95');checks.push('edit_opens_inside_same_card_without_opening_bench_and_typing_keeps_focus');
  await page.locator('#header-bench').click();await bench().locator('[data-intent="ugbw_hz_min"]').fill('2');assert.equal(await inline().locator('[data-intent="ugbw_hz_min"]').inputValue(),'2');
  await inline().locator('[data-intent="budget"]').fill('9');await inline().locator('summary').filter({hasText:'运行与模型设置'}).click();
  assert.equal(await inline().locator('[data-intent="max_real_calls"]').inputValue(),'11');assert.equal(await bench().locator('[data-intent="max_real_calls"]').inputValue(),'11');
  assert((await save()).ok());await page.waitForSelector('.inline-spec-editor',{state:'detached'});let s=await session();assert.equal(s.draft.intent.gain_db_min,95);assert.equal(s.draft.intent.ugbw_hz_min,2e6);assert.equal(s.draft.intent.budget,9);assert.equal(s.jobs.length,0);assert.deepEqual(s.messages.at(-1).config_snapshot,s.draft);checks.push('two_way_form_sync_save_version_and_budget_units_persist_without_execution');
  const savedVersion=s.draft.version;await page.reload();await page.waitForSelector('[data-action="edit-spec"]');await edit();assert.equal(await inline().locator('[data-intent="gain_db_min"]').inputValue(),'95');
  await inline().locator('[data-intent="gain_db_min"]').fill('110');await inline().locator('[data-intent="budget"]').fill('12');await card().getByRole('button',{name:'取消',exact:true}).click();
  s=await session();assert.equal(s.draft.version,savedVersion);assert.equal(s.draft.intent.gain_db_min,95);assert.equal(await bench().locator('[data-intent="gain_db_min"]').inputValue(),'95');checks.push('cancel_restores_opening_draft_and_reload_restores_saved_configuration');
  await edit();await inline().locator('summary').filter({hasText:'高级器件参数'}).click();await inline().locator('[data-param="I_Ib"]').fill('999999');assert.equal((await save()).status(),400);await page.waitForFunction(()=>document.querySelector('.inline-spec-editor [data-form-error]').textContent.length>0);assert.equal((await session()).draft.version,savedVersion);assert(await inline().isVisible());
  await page.screenshot({path:path.join(out,'invalid_parameter.png')});await inline().locator('[data-param="I_Ib"]').fill('30');assert((await save()).ok());await page.waitForSelector('.inline-spec-editor',{state:'detached'});checks.push('inline_validation_error_keeps_editor_and_saved_version_then_legal_parameter_saves');
  await edit();await inline().locator('[data-intent="gain_db_min"]').fill('100');const applied=page.waitForResponse(r=>r.url().endsWith('/draft'));await page.locator('#apply-config').click();assert((await applied).ok());await page.waitForFunction(()=>document.querySelector('#config-sync').textContent.includes('v5'));
  await inline().locator('[data-intent="gain_db_min"]').fill('120');await card().getByRole('button',{name:'取消',exact:true}).click();await edit();assert.equal(await inline().locator('[data-intent="gain_db_min"]').inputValue(),'100');await card().getByRole('button',{name:'取消',exact:true}).click();checks.push('cancel_after_bench_save_keeps_newest_committed_version');
  // A real saved-model prediction costs zero SPICE and lets us check run-snapshot isolation.
  await chat('预测当前器件参数的性能');await card().getByRole('button',{name:'确认并运行',exact:true}).click();
  let j;for(let n=0;n<60;n++){s=await session();if(s.active_job){j=await req('/api/jobs/'+s.active_job);if(j.state==='COMPLETED')break;}await page.waitForTimeout(250);}
  assert.equal(j.state,'COMPLETED');assert.equal(j.real_calls,0);const frozen=j.snapshot_sha256;await page.waitForSelector('[data-component="PredictionCard"]');assert.equal(await page.locator('[data-component="DesignSpecCard"] [data-action="edit-spec"]').count(),0);
  await chat('把增益要求改为至少105 dB');await edit();await inline().locator('[data-intent="gain_db_min"]').fill('106');assert((await save()).ok());await page.waitForSelector('.inline-spec-editor',{state:'detached'});const old=await req('/api/jobs/'+j.id);assert.equal(old.snapshot_sha256,frozen);assert.equal(old.snapshot.draft.intent.gain_db_min,100);checks.push('executed_cards_read_only_new_draft_does_not_modify_prediction_snapshot');
  await edit();await page.locator('#close-bench').click();
  await page.waitForFunction(()=>document.querySelector('#toast').hidden);
  for(const [width,height] of [[1920,1080],[1440,900],[1280,800]]){await page.setViewportSize({width,height});await page.waitForTimeout(100);assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),width);const saveBox=await card().getByRole('button',{name:'保存配置',exact:true}).boundingBox(),chatBox=await page.locator('#conversation').boundingBox();assert(saveBox.y>=chatBox.y&&saveBox.y+saveBox.height<=chatBox.y+chatBox.height,'Save button must stay above the composer');await page.screenshot({path:path.join(out,`inline_${width}x${height}.png`)});}
  assert(await inline().locator('option[value="alps"]').isDisabled());assert(await inline().locator('option[value="cross"]').isDisabled());checks.push('three_desktop_sizes_no_horizontal_overflow_and_commercial_options_remain_disabled');
  assert.deepEqual(errors,[]);s=await session();fs.writeFileSync(path.join(out,'browser.json'),JSON.stringify({checks,errors,browser:browser.version(),session_id:s.id,new_spice_calls:0,saved_prediction_job:j.id},null,2));
 }catch(e){fs.writeFileSync(path.join(out,'failure_'+Date.now()+'.json'),JSON.stringify({error:e.stack,checks,errors},null,2));await page.screenshot({path:path.join(out,'failure_'+Date.now()+'.png')});throw e;}finally{await browser.close();}
}
main().catch(e=>{console.error(e);process.exitCode=1;});
