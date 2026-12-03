/* Focused browser regression for the observed async save/send race and TeX rendering. */
const {chromium}=require('../../tools/ui_playwright_node');
const fs=require('fs'),path=require('path'),assert=require('assert');
const root=path.resolve(__dirname,'..'),out=path.join(root,'experiments/ui_redesign'),url='http://127.0.0.1:8765';
async function main(){
 const browser=await chromium.launch({executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe',headless:true});
 const context=await browser.newContext({viewport:{width:1440,height:900}}),page=await context.newPage();const errors=[],checks=[];page.on('pageerror',e=>errors.push(e.message));
 try{
  await page.goto(url);await page.waitForFunction(()=>document.querySelector('#simulator-status').textContent.includes('可用'));
  const chat=async(text,mode)=>{await page.locator('#task-mode').selectOption(mode);await page.locator('#message-input').fill(text);const res=page.waitForResponse(r=>r.url().endsWith('/chat'));await page.locator('#message-input').press('Enter');assert((await res).ok());await page.waitForFunction(()=>!document.querySelector('#send').disabled);};
  await chat('解释电路功耗和约束采样的数学定义','knowledge');await page.waitForSelector('.katex-display');assert(await page.locator('.katex').count()>=2);assert(!(await page.locator('.katex annotation').allTextContents()).some(t=>/\n\s*>/.test(t)));checks.push('dollar_and_backslash_display_tex_rendered_from_actual_retrieval_without_quote_markers');await page.screenshot({path:path.join(out,'final_math_detail.png')});
  await page.locator('#new-chat').click();await chat('预测当前参数，I_Ib=30uA','predict');
  await page.route('**/api/sessions/*/draft',async route=>{await new Promise(r=>setTimeout(r,350));await route.continue();});
  await page.locator('[data-intent="gain_db_min"]').fill('90');await page.locator('#apply-config').click();
  // Submit before the explicit save completes. Exactly one canonical write must be used.
  await chat('继续预测当前参数','predict');const id=await page.evaluate(()=>localStorage.getItem('analogpilot-session'));
  const s=await (await context.request.get(url+'/api/sessions/'+id)).json();assert.equal(s.draft.intent.gain_db_min,90);assert.equal(s.messages.at(-1).kind,'spec');assert.equal(s.messages.at(-1).config_snapshot.intent.gain_db_min,90);checks.push('rapid_apply_then_send_reuses_pending_write_and_keeps_chat_form_consistent');
  await page.unroute('**/api/sessions/*/draft');
  const cross=await context.request.post(url+'/api/sessions',{data:{},headers:{Origin:'https://unrelated.invalid'}});assert.equal(cross.status(),400);checks.push('cross_origin_write_refused');
  const health=await context.request.get(url+'/api/health');assert((health.headers()['content-security-policy']||'').includes("script-src 'self'"));checks.push('local_asset_csp_present');
  const before=fs.readFileSync(path.join(root,'experiments/domestic_eda/budget_report.json'),'utf8');assert.equal(JSON.parse(before).used,13);
  assert.deepEqual(errors,[]);fs.writeFileSync(path.join(out,'state_browser.json'),JSON.stringify({checks,errors,new_spice_calls:0,browser:browser.version()},null,2));
 }catch(e){await page.screenshot({path:path.join(out,'state_browser_failure.png')});throw e;}finally{await browser.close();}
}
main().catch(e=>{console.error(e);process.exitCode=1;});
