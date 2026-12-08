// Real document intake, payment reconciliation and evidence navigation in an isolated app.
import {createRequire} from 'node:module';
import {spawn} from 'node:child_process';
import {mkdir} from 'node:fs/promises';
import assert from 'node:assert/strict';
const require=createRequire(import.meta.url),{chromium}=require(process.env.PLAYWRIGHT_PATH||'playwright');
const fixture=spawn('python3',['tests/web_fixture.py'],{env:{...process.env,PYTHONPATH:'src'},stdio:['ignore','pipe','inherit']});
let browser;
try{
 const url=await new Promise((resolve,reject)=>{let output='';fixture.stdout.on('data',chunk=>{output+=chunk;if(output.includes('\n'))resolve(output.split('\n')[0]);});fixture.on('exit',code=>reject(new Error('Fixture exited '+code)));});
 browser=await chromium.launch({headless:true,...(process.env.CHROME_PATH?{executablePath:process.env.CHROME_PATH}:{})});
 const page=await browser.newPage({viewport:{width:1440,height:1000}}),errors=[];page.on('pageerror',error=>errors.push(error.message));page.setDefaultTimeout(12000);
 const snapshot=async()=>await (await page.request.get(url+'/api/projects/studio-lamp')).json();
 await page.goto(url+'/#files');
 await page.getByRole('button',{name:'Upload files',exact:true}).click();
 await page.locator('#modal input[type=file]').setInputFiles({name:'supplier-receipt.txt',mimeType:'text/plain',buffer:Buffer.from('Supplier receipt: light, 1 unit; USD 18.12 paid. Includes tax.')});
 await page.getByLabel('Readable title',{exact:false}).fill('Light paid receipt');
 await page.getByLabel('Description (optional)',{exact:true}).fill('Human confirms this final receipt was paid.');
 await page.getByLabel('Where did this document originate?').selectOption('external');
 await page.getByLabel('External record type',{exact:true}).selectOption('purchase');
 await page.locator('#modal').getByRole('button',{name:'Save',exact:true}).click();
 const modal=page.locator('#modal');await modal.getByRole('heading',{name:'Document record · version 1 · current',exact:true}).waitFor();
 let state=await snapshot();assert.equal(Object.keys(state.external_records).length,1);assert.equal(state.jobs.length,0);assert.equal(state.metrics.actual,null);
 await modal.getByRole('heading',{name:'External exchange records',exact:true}).waitFor();
 await modal.locator('.context-reference').filter({hasText:'Light paid receipt'}).click();
 await modal.getByRole('button',{name:'Edit record',exact:true}).waitFor();
 await modal.getByRole('button',{name:'Edit record',exact:true}).click();
 const form=page.locator('#external-record-form');
 await form.getByLabel('Outside party',{exact:true}).fill('Example supplier');
 await form.getByLabel('Order / transfer reference',{exact:true}).fill('ORDER-23');
 await form.getByLabel('Documented total (including tax / shipping)',{exact:true}).fill('18.12');
 await form.getByLabel('Currency (three letters)',{exact:true}).fill('USD');
 await form.getByLabel('Payment status',{exact:true}).selectOption('paid');
 await form.getByLabel('Record state',{exact:true}).selectOption('recorded');
 await form.getByLabel('Payment evidence / human confirmation',{exact:true}).fill('Human confirms payment completed; final receipt total is USD 18.12.');
 await form.getByRole('button',{name:'Add purchased item',exact:true}).click();
 await form.getByLabel('Item name',{exact:true}).fill('Camera fill light');
 await form.getByLabel('Item unit price',{exact:true}).fill('16.68');
 await form.getByRole('button',{name:'Save changes',exact:true}).click();
 await modal.getByRole('button',{name:'Edit record',exact:true}).waitFor();
 state=await snapshot();assert.equal(state.metrics.actual,18.12);assert.equal(state.spending.payment_count,1);assert.equal(state.parts.find(p=>p.name==='Camera fill light').status,'purchased');
 const record=Object.values(state.external_records)[0];assert.equal(record.fulfillment_status,'unknown');assert.equal(record.direction,'outgoing');
 // The original evidence remains in the same reusable context panel, with Back navigation.
 await modal.getByRole('heading',{name:'Original evidence',exact:true}).waitFor();
 await modal.locator('.context-reference').filter({hasText:'Light paid receipt'}).first().click();
 await modal.getByRole('heading',{name:'Document record · version 1 · current',exact:true}).waitFor();
 await modal.getByRole('button',{name:'← Back',exact:true}).click();
 await modal.getByRole('button',{name:'Edit record',exact:true}).waitFor();
 await page.mouse.click(3,3);await modal.waitFor({state:'hidden'});
 await page.getByRole('button',{name:'Procuring',exact:true}).click();
 await page.getByRole('heading',{name:'External records',exact:true}).waitFor();
 await page.getByRole('heading',{name:'Parts & sourcing',exact:true}).waitFor();
 assert.ok((await page.locator('.metrics').innerText()).includes('Recorded paid spend'));
 assert.ok((await page.locator('.metrics').innerText()).includes('18.12'));
 await page.getByLabel('Record type',{exact:true}).selectOption('file_transfer');assert.equal(await page.locator('[data-external-row]').count(),0);
 await page.getByLabel('Record type',{exact:true}).selectOption('purchase');assert.equal(await page.locator('[data-external-row]').count(),1);
 // A copied direct record URL opens the right project/record after a page reload.
 await page.goto(url+'/?project=studio-lamp#external/'+record.id);
 await page.locator('#modal').getByRole('button',{name:'Edit record',exact:true}).waitFor();
 await page.mouse.click(3,3);
 await mkdir('/tmp/fabsync-web-qa',{recursive:true});
 await page.locator('.external-register').scrollIntoViewIfNeeded();await page.screenshot({path:'/tmp/fabsync-web-qa/round23-desktop.png',fullPage:true});
 await page.setViewportSize({width:390,height:844});await page.waitForTimeout(400);await page.getByRole('heading',{name:'External records',exact:true}).scrollIntoViewIfNeeded();await page.screenshot({path:'/tmp/fabsync-web-qa/round23-mobile.png',fullPage:true});
 assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+1));
 // Source classification is independent of the human uploader; team drafts stay separate.
 await page.goto(url+'/#files');await page.getByLabel('File source',{exact:true}).selectOption('external');
 await page.locator('#files-results').getByRole('button',{name:/Light paid receipt/}).waitFor();
 await page.getByLabel('File source',{exact:true}).selectOption('team');assert.equal(await page.locator('#files-results').getByRole('button',{name:/Light paid receipt/}).count(),0);
 // Foreign-currency payments remain separate and are labeled with their own currency.
 const bootstrap=await (await page.request.get(url+'/api/bootstrap')).json();
 const savedForeign=await page.request.post(url+'/api/projects/studio-lamp/documents',{headers:{'X-FabSync-Token':bootstrap.token},data:{operation:'upload',request_id:'foreign-document',title:'EUR receipt',filename:'eur.txt',content_base64:Buffer.from('Confirmed EUR 20 payment').toString('base64'),evidence_source:'external',external_kind:'purchase'}});
 const foreign=await savedForeign.json();state=await snapshot();const original=state.external_records[foreign.external_record_id];
 const posted=await page.request.post(url+'/api/projects/studio-lamp/external-records',{headers:{'X-FabSync-Token':bootstrap.token},data:{id:original.id,expected_revision:original.revision,request_id:'foreign-paid',amount:'20',currency:'EUR',payment_status:'paid',payment_basis:'Fixture confirmed payment',status:'recorded'}});assert.ok(posted.ok());
 await page.goto(url+'/#overview');await page.locator('.metric-note-paid').waitFor();
 await page.waitForFunction(()=>document.querySelector('.metric-note-paid')?.textContent.includes('EUR'));const note=await page.locator('.metric-note-paid').innerText();assert.ok(note.includes('EUR'));assert.ok(!note.includes('EUR $20'));
 state=await snapshot();assert.equal(state.metrics.actual,18.12);assert.deepEqual(state.spending.by_currency,{USD:18.12,EUR:20});
 assert.deepEqual(errors,[]);
 console.log('Round 23 passed: immediate external registration without agent jobs, confirmed payment→part/spend, separate delivery state, source/version/Back navigation, record filters/deep links, desktop/mobile and no browser errors.');
}finally{await browser?.close();fixture.kill('SIGINT');}
