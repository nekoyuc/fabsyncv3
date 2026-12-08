// Receipt-history regression, generic field changes and legacy Activity; isolated, no agent turns.
import {createRequire} from 'node:module';
import {spawn} from 'node:child_process';
import {mkdir} from 'node:fs/promises';
import assert from 'node:assert/strict';
const require=createRequire(import.meta.url),{chromium}=require(process.env.PLAYWRIGHT_PATH || 'playwright');
const fixture=spawn('python3',['tests/web_fixture.py'],{env:{...process.env,PYTHONPATH:'src'},stdio:['ignore','pipe','inherit']});
let browser;
try {
  const url=await new Promise((resolve,reject)=>{let output='';fixture.stdout.on('data',chunk=>{output+=chunk;if(output.includes('\n'))resolve(output.split('\n')[0]);});fixture.on('exit',code=>reject(new Error('Fixture exited '+code)));});
  browser=await chromium.launch({headless:true,...(process.env.CHROME_PATH?{executablePath:process.env.CHROME_PATH}:{})});
  const page=await browser.newPage({viewport:{width:1440,height:1000}}),errors=[];page.on('pageerror',e=>errors.push(e.message));page.setDefaultTimeout(12000);
  const boot=await (await page.request.get(url+'/api/bootstrap')).json();
  const post=async(path,data)=>{const r=await page.request.post(url+path,{headers:{'X-FabSync-Token':boot.token},data});assert.ok(r.ok(),await r.text());return r.json();};
  const state=async()=>await (await page.request.get(url+'/api/projects/studio-lamp')).json();
  const doc=await post('/api/projects/studio-lamp/documents',{operation:'upload',request_id:'r26-receipt',title:'Light receipt',filename:'light.txt',content_base64:Buffer.from('Final paid receipt, USD 18.12').toString('base64'),evidence_source:'external',external_kind:'purchase'});
  let record=(await state()).external_records[doc.external_record_id];
  const note='Human confirms this final receipt is paid. Physical receipt remains unconfirmed.';
  record=await post('/api/projects/studio-lamp/external-records',{id:record.id,expected_revision:record.revision,request_id:'r26-paid',title:'Light paid purchase',kind:'purchase',direction:'outgoing',counterparty:'Supplier',occurred_on:'2026-10-15',amount:'18.12',currency:'USD',payment_status:'paid',payment_basis:note,status:'recorded',items:[{name:'Light unit',quantity:1,unit_price:'16.68',specification:'Rechargeable LED light',url:''}]});
  // The real delivery was recorded later than its purchase; give legacy association a unique timestamp.
  await new Promise(resolve=>setTimeout(resolve,2100));
  record=await post('/api/projects/studio-lamp/external-records',{id:record.id,expected_revision:record.revision,request_id:'r26-received',fulfillment_status:'received'});
  const originalHistory=structuredClone(record.history);assert.equal(record.revision,3);
  // Emulate pre-update Activity while leaving saved snapshots untouched.
  await page.route('**/api/projects/studio-lamp',async route=>{
    const response=await route.fetch(),s=await response.json();
    s.activity=s.activity.map(a=>a.external_record_id===record.id&&a.external_revision===3?{...a,external_record_id:undefined,external_revision:undefined,title:'External record updated',detail:`${record.title} · ${record.id} · paid`}:a);
    await route.fulfill({response,json:s});
  });
  await page.goto(url+'/?project=studio-lamp#external/'+record.id);
  const modal=page.locator('#modal');await modal.getByRole('button',{name:'Edit record',exact:true}).waitFor();
  await modal.locator('.external-record-history > summary').click();
  const received=modal.locator('[data-external-revision="3"]'),paid=modal.locator('[data-external-revision="2"]');
  assert.equal((await received.locator('.external-changes').innerText()).trim(),'Delivery / transfer: Unconfirmed → Received');
  assert.ok(!(await received.innerText()).includes(note),'Unchanged payment notes must not masquerade as the delivery change');
  await received.getByText('Full record at revision 3',{exact:true}).click();
  const snapshot=received.locator('.external-snapshot');
  assert.equal(await snapshot.locator(':scope > dl > dt').count(),Object.keys(record.history[2].fields).length,'Every saved field must remain inspectable');
  await snapshot.getByText(note,{exact:true}).waitFor();
  assert.ok((await snapshot.innerText()).includes('Received'));assert.ok((await snapshot.innerText()).includes('USD 18.12'));assert.ok((await snapshot.innerText()).includes('Light unit'));
  await paid.getByText('Full record at revision 2',{exact:true}).click();
  const previous=await paid.locator('.external-snapshot').innerText();assert.ok(previous.includes('Unconfirmed'));assert.ok(previous.includes(note));
  await mkdir('/tmp/fabsync-web-qa',{recursive:true});await received.scrollIntoViewIfNeeded();await page.screenshot({path:'/tmp/fabsync-web-qa/round26-history.png'});
  await page.mouse.click(3,3);await page.getByRole('button',{name:'Activity',exact:true}).click();
  await page.getByLabel('Search activity',{exact:true}).fill('Received');
  const activity=page.locator('.activity-item').filter({has:page.getByRole('heading',{name:'Delivery / transfer updated',exact:true})});
  await activity.waitFor();await activity.getByText('View details',{exact:true}).click();await activity.getByText(/Delivery \/ transfer: Unconfirmed → Received/).waitFor();
  // Save a further delivery-only change and verify useful feedback, history and unchanged spending.
  await page.goto(url+'/?project=studio-lamp#external/'+record.id);await modal.getByRole('button',{name:'Edit record',exact:true}).click();
  await page.getByLabel('Delivery / transfer status',{exact:true}).selectOption('returned');
  await page.getByRole('button',{name:'Save changes',exact:true}).click();
  await page.locator('#toast').getByText(/Delivery \/ transfer: Received → Returned/).waitFor();
  let saved=await state();record=saved.external_records[record.id];
  assert.equal(record.revision,4);assert.deepEqual(record.history.slice(0,3),originalHistory);assert.equal(saved.metrics.actual,18.12);assert.equal(saved.spending.payment_count,1);
  await modal.getByRole('button',{name:'Edit record',exact:true}).click();await page.getByRole('button',{name:'Save changes',exact:true}).click();
  await page.locator('#toast').getByText('No changes to save.',{exact:true}).waitFor();assert.equal((await state()).external_records[record.id].revision,4);
  // Comparisons cover all fields, ignore dictionary key order, and avoid guessing across missing/ambiguous revisions.
  const checks=await page.evaluate(async()=>{
    const {externalChanges,externalChangeSummary,externalActivity}=await import('/external.js');
    const before={title:'Before',amount:'18.12',currency:'USD',payment_status:'paid',items:[{name:'A',quantity:1}],evidence:[{target:'x',kind:'artifact',label:'X'}]};
    const after={...before,title:'After',amount:'20',summary:'Updated',evidence:[{kind:'artifact',label:'X',target:'x'}]};
    const entry={revision:3,at:'2026-10-17T07:54:53Z',fields:{...after,fulfillment_status:'received'}};
    const records={id:{id:'id',title:'Saved',history:[entry]}},event={title:'External record updated',detail:'Saved · id · paid',at:entry.at};
    const gap=externalActivity(event,records);
    records.id.history=[{revision:1,at:entry.at,fields:before},{revision:2,at:entry.at,fields:after}];
    const ambiguous=externalActivity(event,records);
    return {changes:externalChanges(before,after).map(c=>c.field),summary:externalChangeSummary(before,after),gap,ambiguous};
  });
  assert.deepEqual(checks.changes.sort(),['amount','summary','title']);assert.ok(checks.summary.includes('USD 18.12 → USD 20.00'));assert.equal(checks.gap,null);assert.equal(checks.ambiguous,null);
  await page.setViewportSize({width:390,height:844});await modal.locator('.external-record-history > summary').click();
  const latest=modal.locator('[data-external-revision="4"]');await latest.getByText('Full record at revision 4',{exact:true}).click();await latest.scrollIntoViewIfNeeded();
  assert.ok(await modal.evaluate(el=>el.scrollWidth<=el.clientWidth+1));await page.screenshot({path:'/tmp/fabsync-web-qa/round26-mobile.png'});
  assert.equal(saved.jobs.length,0);assert.deepEqual(errors,[]);
  console.log('Round 26 passed: existing revision delivery delta, complete immutable snapshots, legacy Activity, meaningful save/no-op feedback, unchanged spending, generic comparisons, desktop/mobile.');
} finally {await browser?.close();fixture.kill('SIGINT');}
