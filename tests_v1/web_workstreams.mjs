// Workstream filters are local view preferences; stage colors remain legible across themes.
import {createRequire} from 'node:module';
import {spawn} from 'node:child_process';
import {mkdir} from 'node:fs/promises';
import assert from 'node:assert/strict';
const require=createRequire(import.meta.url),{chromium}=require(process.env.PLAYWRIGHT_PATH||'playwright');
const fixture=spawn('python3',['tests/web_fixture.py'],{env:{...process.env,PYTHONPATH:'src',FABSYNC_COORDINATION_FIXTURE:'1',FABSYNC_WORKSTREAM_FILTER_FIXTURE:'1'},stdio:['ignore','pipe','inherit']});
let browser;
try {
 const url=await new Promise((resolve,reject)=>{let out='';fixture.stdout.on('data',c=>{out+=c;if(out.includes('\n'))resolve(out.split('\n')[0]);});fixture.on('exit',c=>reject(Error('Fixture exited '+c)));});
 browser=await chromium.launch({headless:true,executablePath:process.env.CHROME_PATH||'/usr/bin/google-chrome'});
 const page=await browser.newPage({viewport:{width:1440,height:1050}}),errors=[];
 page.on('pageerror',e=>errors.push(e.message));page.setDefaultTimeout(12000);
 await page.route('**/api/**',route=>{assert.equal(route.request().method(),'GET','Changing a filter must not write project state');return route.continue();});
 await page.goto(url+'/?project=studio-lamp#coordination');
 const filter=page.getByRole('combobox',{name:'Workstream status',exact:true}),cards=page.locator('.workstream-card');
 await filter.waitFor();assert.equal(await cards.count(),5);
 assert.equal(await filter.inputValue(),'all');
 await cards.filter({hasText:'Scoped evidence assessment'}).getByText('Reported active; no task currently running',{exact:true}).waitFor();
 for(const status of ['ready','active','blocked','deferred','complete']) {
   await filter.selectOption(status);assert.equal(await cards.count(),1);
   assert.equal(await cards.getAttribute('data-workstream-status'),status);
   assert.ok((await page.locator('.workstream-count').innerText()).startsWith('Showing 1 of 5'));
   assert.equal(await page.locator('.prerequisite-card').count(),1,'Filtering work does not hide human prerequisites');
 }
 await filter.selectOption('unfinished');assert.equal(await cards.count(),4);
 assert.equal(await page.locator('[data-workstream-status="complete"]').count(),0);
 await page.reload();await filter.waitFor();assert.equal(await filter.inputValue(),'unfinished');assert.equal(await cards.count(),4);
 await page.getByRole('button',{name:'Overview',exact:true}).click();
 await page.getByRole('button',{name:'Next actions & work',exact:true}).click();assert.equal(await filter.inputValue(),'unfinished');
 await page.locator('#project-select').selectOption('second-lamp');
 await page.waitForURL(/project=second-lamp/);await filter.waitFor();assert.equal(await filter.inputValue(),'all');
 await filter.selectOption('blocked');
 await page.locator('#project-select').selectOption('studio-lamp');
 await page.waitForURL(/project=studio-lamp/);await filter.waitFor();assert.equal(await filter.inputValue(),'unfinished');
 await filter.selectOption('complete');await filter.focus();
 // An incoming plan update removes the last matching stage, without changing the saved preference.
 await page.route('**/api/projects/studio-lamp',async route=>{
   const response=await route.fetch(),s=await response.json();s.version+=100;
   s.coordination_plan.workstreams.find(w=>w.status==='complete').status='deferred';
   await route.fulfill({response,json:s});
 });
 await page.getByText('No workstreams match this status. Choose another status or clear the filter.',{exact:true}).waitFor();
 assert.equal(await filter.inputValue(),'complete');assert.equal(await page.evaluate(()=>document.activeElement?.id),'workstream-status','Filter focus survives polling');
 await page.getByRole('button',{name:'Clear filter',exact:true}).click();assert.equal(await cards.count(),5);assert.equal(await filter.inputValue(),'all');
 await page.unroute('**/api/projects/studio-lamp');await page.reload();await filter.waitFor();
 await mkdir('/tmp/fabsync-web-qa',{recursive:true});
 for(const theme of ['clear','forest','midnight','atelier','atelier-oxide','graphite','graphite-cobalt','graphite-brass','draft','draft-signal']) {
   await page.getByRole('button',{name:'Appearance',exact:true}).click();
   await page.locator(`[data-theme-choice="${theme}"]`).click();
   await page.getByRole('button',{name:'Done',exact:true}).click();
   const colors=await page.locator('.workstream-status').evaluateAll(nodes=>{
     const rgb=v=>v.match(/[\d.]+/g).slice(0,3).map(Number);
     const luma=v=>v.map(x=>{x/=255;return x<=.04045?x/12.92:((x+.055)/1.055)**2.4;}).reduce((sum,x,i)=>sum+x*[.2126,.7152,.0722][i],0);
     return nodes.map(n=>{const s=getComputedStyle(n),a=luma(rgb(s.color)),b=luma(rgb(s.backgroundColor));return {color:s.color,ratio:(Math.max(a,b)+.05)/(Math.min(a,b)+.05),label:n.textContent};});
   });
   assert.equal(new Set(colors.map(c=>c.color)).size,5,theme+' has distinct stage colors');
   for(const c of colors)assert.ok(c.ratio>=4.5,theme+' badge contrast '+JSON.stringify(c));
   if(['atelier-oxide','graphite'].includes(theme)) {
     await page.locator('.workstream-toolbar').scrollIntoViewIfNeeded();
     await page.screenshot({path:`/tmp/fabsync-web-qa/workstreams-${theme}-desktop.png`,animations:'disabled'});
   }
 }
 await page.setViewportSize({width:390,height:844});
 await filter.selectOption('unfinished');await filter.scrollIntoViewIfNeeded();
 assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),'No mobile horizontal overflow');
 await page.screenshot({path:'/tmp/fabsync-web-qa/workstreams-mobile.png',animations:'disabled'});
 const saved=await (await page.request.get(url+'/api/projects/studio-lamp')).json();
 assert.equal(saved.coordination_plan.workstreams.length,5);assert.equal(saved.jobs.length,0);
 assert.equal(saved.coordination_plan.workstreams.filter(w=>w.status==='complete').length,1,'Views do not change completion');
 assert.deepEqual(errors,[]);
 console.log('Workstream browser checks passed: all status filters/counts, unfinished view, clear/empty states, project-scoped persistence, navigation/reload/polling focus, unchanged records, ten-theme contrast/distinct colors and mobile.');
} finally {await browser?.close();fixture.kill('SIGINT');}
