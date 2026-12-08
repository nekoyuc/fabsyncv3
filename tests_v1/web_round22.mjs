// Picker cancellation preserves its enclosing upload form; dialog dismissal still works.
import {createRequire} from 'node:module';
import {spawn} from 'node:child_process';
import assert from 'node:assert/strict';
const require=createRequire(import.meta.url),{chromium}=require(process.env.PLAYWRIGHT_PATH||'playwright');
const fixture=spawn('python3',['tests/web_fixture.py'],{env:{...process.env,PYTHONPATH:'src'},stdio:['ignore','pipe','inherit']});
let browser;
try{
 const url=await new Promise((resolve,reject)=>{let output='';fixture.stdout.on('data',chunk=>{output+=chunk;if(output.includes('\n'))resolve(output.split('\n')[0]);});fixture.on('exit',code=>reject(new Error('Fixture exited '+code)));});
 browser=await chromium.launch({headless:true,...(process.env.CHROME_PATH?{executablePath:process.env.CHROME_PATH}:{})});
 const page=await browser.newPage(),errors=[];page.on('pageerror',error=>errors.push(error.message));page.setDefaultTimeout(15000);
 await page.goto(url+'/#files');
 const modal=page.locator('#modal'),open=()=>page.getByRole('button',{name:'Upload files',exact:true}).click();
 await open();
 await page.getByLabel('Readable title',{exact:false}).fill('Invoice draft');
 await page.getByLabel('Description (optional)',{exact:true}).fill('Keep this description when browsing is cancelled.');
 await page.getByLabel('Notify the team after saving',{exact:false}).check();
 const picker=modal.locator('input[type="file"]');
 // This is the bubbling event produced when a native file picker is dismissed.
 await picker.dispatchEvent('cancel',{bubbles:true});
 assert.ok(await modal.evaluate(dialog=>dialog.open));
 assert.equal(await page.getByLabel('Readable title',{exact:false}).inputValue(),'Invoice draft');
 assert.equal(await page.getByLabel('Description (optional)',{exact:true}).inputValue(),'Keep this description when browsing is cancelled.');
 assert.equal(await page.getByLabel('Notify the team after saving',{exact:false}).isChecked(),true);
 assert.equal(await picker.evaluate(input=>input.files.length),0);
 await picker.setInputFiles({name:'invoice.pdf',mimeType:'application/pdf',buffer:Buffer.from('%PDF-1.4 fixture')});
 await picker.dispatchEvent('cancel',{bubbles:true});
 assert.ok(await modal.evaluate(dialog=>dialog.open));
 assert.deepEqual(await picker.evaluate(input=>Array.from(input.files,file=>({name:file.name,size:file.size}))),[{name:'invoice.pdf',size:16}]);
 assert.equal(await page.getByLabel('Readable title',{exact:false}).inputValue(),'Invoice draft');
 // After returning from the picker, a separate Escape dismisses the actual popup.
 await picker.focus();await page.keyboard.press('Escape');
 await modal.waitFor({state:'hidden'});
 await open();await modal.getByRole('button',{name:'Cancel',exact:true}).click();
 await modal.waitFor({state:'hidden'});
 await open();await modal.getByRole('button',{name:'Close dialog',exact:true}).click();
 await modal.waitFor({state:'hidden'});
 await open();await page.mouse.click(3,3);
 await modal.waitFor({state:'hidden'});
 const state=await (await page.request.get(url+'/api/projects/studio-lamp')).json();
 assert.equal(Object.keys(state.documents||{}).length,0);
 assert.equal(state.jobs.length,0);
 assert.deepEqual(errors,[]);
 console.log('Round 22 passed: picker cancellation keeps empty/selected-file drafts, actual Escape/Cancel/Close/outside click dismiss normally, and no document or task is submitted.');
}finally{await browser?.close();fixture.kill('SIGINT');}
