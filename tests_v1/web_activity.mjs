// Activity pagination/navigation against isolated records; no model or production writes.
import {createRequire} from 'node:module';
import {spawn} from 'node:child_process';
import {mkdir} from 'node:fs/promises';
import assert from 'node:assert/strict';
const require=createRequire(import.meta.url),{chromium}=require(process.env.PLAYWRIGHT_PATH||'playwright');
const fixture=spawn('python3',['tests/web_fixture.py'],{env:{...process.env,PYTHONPATH:'src',FABSYNC_ACTIVITY_FIXTURE:'1'},stdio:['ignore','pipe','inherit']});
let browser;
try {
  const url=await new Promise((resolve,reject)=>{let output='';fixture.stdout.on('data',c=>{output+=c;if(output.includes('\n'))resolve(output.split('\n')[0]);});fixture.on('exit',code=>reject(Error('Fixture exited '+code)));});
  browser=await chromium.launch({headless:true,...(process.env.CHROME_PATH?{executablePath:process.env.CHROME_PATH}:{})});
  const page=await browser.newPage({viewport:{width:1550,height:1100}}),errors=[],writes=[];
  page.on('pageerror',e=>errors.push(e.message));page.on('request',r=>{if(!['GET','HEAD'].includes(r.method()))writes.push(r.url());});page.setDefaultTimeout(10000);
  const saved=async slug=>(await page.request.get(url+'/api/projects/'+slug)).json();
  const before=await saved('studio-lamp');assert.equal(before.jobs.length,68);
  await page.goto(url+'/?project=studio-lamp#activity');
  const events=()=>page.locator('#activity-results .activity-item h3').allTextContents();
  const jobs=()=>page.locator('#activity-results [data-job-card]');
  const top=()=>page.getByRole('navigation',{name:/pages above results/});
  await page.getByRole('tab',{name:'Events',exact:true}).waitFor();
  assert.equal(await page.locator('#activity-results .activity-item').count(),25);
  assert.equal(await jobs().count(),0,'Task cards no longer precede event filters');
  assert.equal((await events())[0],'Inspection 067');
  assert.ok((await top().innerText()).includes('1–25 of 68'));
  await top().getByRole('button',{name:'Next',exact:true}).click();
  const pinned=await events();assert.equal(pinned[0],'Inspection 042');assert.equal(pinned.length,25);
  // New records must not reorder older pages, even while a pager button has keyboard focus.
  let extraEvents=2,extraTasks=0,statusChange=false;
  await page.route('**/api/projects/studio-lamp',async route=>{
    const response=await route.fetch(),data=await response.json();data.version+=100+extraEvents+extraTasks+Number(statusChange);
    for(let i=0;i<extraEvents;i++)data.activity.push({id:'r33-live-event-'+i,at:`2026-12-01T12:00:0${i}Z`,component:'research',kind:'evidence',title:'New arrival '+i,detail:'New evidence.'});
    for(let i=0;i<extraTasks;i++)data.jobs.push({...data.jobs[0],id:'r33-live-task-'+i,created_at:`2026-12-01T12:00:0${i}Z`,headline:'New task '+i,status:'complete'});
    if(statusChange)data.jobs.find(j=>j.id==='r33-task-039').status='complete';
    await route.fulfill({response,json:data});
  });
  await page.getByText('2 new matching events available.',{exact:true}).waitFor();
  assert.deepEqual(await events(),pinned);
  assert.equal(await page.evaluate(()=>document.activeElement.id),'activity-page-top-2');
  await page.reload();await page.getByText('2 new matching events available.',{exact:true}).waitFor();
  assert.deepEqual(await events(),pinned,'Pinned order survives reload');
  await page.getByRole('button',{name:'Refresh list',exact:true}).click();
  assert.equal((await events())[0],'New arrival 1');
  await page.getByLabel('Component',{exact:true}).selectOption('research');
  await page.getByLabel('Event type',{exact:true}).selectOption('error');
  assert.ok((await events()).every(t=>Number(t.slice(-3))%3===0));
  await page.getByLabel('Search activity',{exact:true}).fill('Group even');
  assert.ok((await events()).every(t=>Number(t.slice(-3))%2===0));
  await page.getByLabel('Sort by',{exact:true}).selectOption('oldest');
  const remembered=await events();
  await page.getByRole('tab',{name:'Tasks',exact:true}).click();
  assert.equal(await jobs().count(),25);
  assert.equal(await page.getByLabel('Component',{exact:true}).inputValue(),'all');
  assert.equal(await jobs().first().getAttribute('data-job-card'),'r33-task-067');
  await page.getByLabel('Task status',{exact:true}).selectOption('failed');
  assert.equal(await jobs().count(),14);
  assert.ok((await page.locator('#activity-results .job-top .badge').allTextContents()).every(v=>v==='failed'));
  await page.getByLabel('Search tasks',{exact:true}).fill('r33-task-001');assert.equal(await jobs().count(),1);
  await page.getByRole('button',{name:'Clear filters',exact:true}).click();
  await page.getByLabel('Per page',{exact:true}).selectOption('50');assert.equal(await jobs().count(),50);
  await top().getByRole('button',{name:'Next',exact:true}).click();assert.equal(await jobs().count(),18);
  await page.getByLabel('Per page',{exact:true}).selectOption('100');assert.equal(await jobs().count(),68);
  await page.getByLabel('Per page',{exact:true}).selectOption('25');
  await top().getByRole('button',{name:'Go to page 3',exact:true}).click();assert.equal(await jobs().count(),18);
  assert.equal(await jobs().last().getAttribute('data-job-card'),'r33-task-000','All saved task history is reachable');
  await top().getByRole('button',{name:'Previous',exact:true}).click();
  const pinnedTasks=await jobs().evaluateAll(els=>els.map(el=>el.dataset.jobCard));
  extraTasks=1;statusChange=true;
  await page.getByText('1 new matching task available.',{exact:true}).waitFor();
  assert.deepEqual(await jobs().evaluateAll(els=>els.map(el=>el.dataset.jobCard)),pinnedTasks);
  assert.equal(await page.locator('[data-job-card="r33-task-039"] .badge').innerText(),'complete','Task status updates while page order stays fixed');
  await page.getByRole('tab',{name:'Events',exact:true}).click();assert.deepEqual(await events(),remembered);
  await page.getByRole('tab',{name:'Tasks',exact:true}).click();assert.deepEqual(await jobs().evaluateAll(els=>els.map(el=>el.dataset.jobCard)),pinnedTasks);
  await page.getByRole('button',{name:'Overview',exact:true}).click();await page.getByRole('button',{name:'Activity',exact:true}).click();
  assert.deepEqual(await jobs().evaluateAll(els=>els.map(el=>el.dataset.jobCard)),pinnedTasks);
  await page.reload();await page.getByText('1 new matching task available.',{exact:true}).waitFor();assert.deepEqual(await jobs().evaluateAll(els=>els.map(el=>el.dataset.jobCard)),pinnedTasks);
  await page.getByLabel('Select project').selectOption('second-lamp');
  await page.waitForFunction(()=>document.querySelector('#project-status').dataset.signature.includes('second-lamp'));
  assert.equal(await page.getByRole('tab',{name:'Events',exact:true}).getAttribute('aria-selected'),'true');
  await page.getByLabel('Select project').selectOption('studio-lamp');
  await page.waitForFunction(()=>document.querySelector('#project-status').dataset.signature.includes('studio-lamp'));
  assert.equal(await page.getByRole('tab',{name:'Tasks',exact:true}).getAttribute('aria-selected'),'true');
  await page.getByRole('button',{name:'Clear filters',exact:true}).click();
  await page.getByLabel('Search tasks',{exact:true}).fill('<script>unknown</script>');await page.getByRole('heading',{name:'No matching tasks',exact:true}).waitFor();
  assert.equal(await page.locator('#activity-results script').count(),0);
  await page.getByRole('button',{name:'Clear filters',exact:true}).click();
  await page.getByRole('tab',{name:'Tasks',exact:true}).focus();await page.keyboard.press('ArrowLeft');
  assert.equal(await page.getByRole('tab',{name:'Events',exact:true}).getAttribute('aria-selected'),'true');
  await page.getByRole('button',{name:'Clear filters',exact:true}).click();
  await page.getByLabel('Search activity',{exact:true}).fill('<script>unknown</script>');await page.getByRole('heading',{name:'No matching activity',exact:true}).waitFor();
  await page.getByRole('button',{name:'Clear filters',exact:true}).click();
  await mkdir('/tmp/fabsync-web-qa',{recursive:true});
  const themes=['retro-space-age','atelier-oxide','draft-signal','bauhaus','ghibli','pixar','elden-ring'];
  for(const theme of themes){
    await page.getByRole('button',{name:'Appearance',exact:true}).click();await page.locator(`[data-theme-choice="${theme}"]`).click();await page.getByRole('button',{name:'Done',exact:true}).click();
    const contrast=await page.evaluate(()=>{
      const rgb=s=>(s.match(/[\d.]+/g)||[]).slice(0,3).map(Number),lum=c=>c.map(v=>v/255).map(v=>v<=.04045?v/12.92:((v+.055)/1.055)**2.4).reduce((sum,v,i)=>sum+v*[.2126,.7152,.0722][i],0);
      return ['.activity-match-count','.activity-tabs .active','.activity-pagination .primary'].map(selector=>{const el=document.querySelector(selector);let p=el,bg;while(p){bg=getComputedStyle(p).backgroundColor;if(bg!=='transparent'&&!bg.endsWith(', 0)'))break;p=p.parentElement;}const a=lum(rgb(getComputedStyle(el).color)),b=lum(rgb(bg));return {selector,ratio:(Math.max(a,b)+.05)/(Math.min(a,b)+.05)};});
    });for(const c of contrast)assert.ok(c.ratio>=4.5,theme+': '+JSON.stringify(c));
    for(const width of [1550,390,320]){
      await page.setViewportSize({width,height:width>700?1100:844});assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),theme+' page fits '+width);
      assert.ok(await page.locator('#main').evaluate(el=>el.scrollWidth<=el.clientWidth+1),theme+' content fits '+width);
    }
    if(['retro-space-age','elden-ring'].includes(theme)){
      await page.setViewportSize({width:1550,height:1100});await page.locator('.activity-tabs').evaluate(el=>{const main=document.getElementById('main');main.scrollTop+=el.getBoundingClientRect().top-main.getBoundingClientRect().top-12;});
      await page.screenshot({path:`/tmp/fabsync-web-qa/activity-round33-${theme}-desktop.png`,animations:'disabled'});
      await page.setViewportSize({width:390,height:844});await page.screenshot({path:`/tmp/fabsync-web-qa/activity-round33-${theme}-mobile.png`,animations:'disabled'});
    }await page.setViewportSize({width:1550,height:1100});
  }
  // One place for each shared destination; both historical URLs keep working.
  await page.getByRole('button',{name:'Library & resources',exact:true}).click();
  assert.equal(await page.locator('.sidebar [data-route="resources/skills"]').count(),0);
  assert.equal(await page.locator('[data-resource-tab="learning"]').count(),0);
  assert.equal(await page.locator('.sidebar [data-route="resources/learning"]').count(),1);
  await page.getByRole('button',{name:'Skills & guidance',exact:true}).click();
  await page.getByRole('heading',{name:'Where skills live',exact:true}).waitFor();
  assert.equal(await page.getByRole('button',{name:'Library & resources',exact:true}).getAttribute('aria-current'),'page');
  await page.reload();await page.getByRole('heading',{name:'Where skills live',exact:true}).waitFor();
  assert.ok(page.url().endsWith('#resources/skills'));
  await page.getByRole('button',{name:'Learning',exact:true}).click();await page.getByRole('heading',{name:'Learning',level:1,exact:true}).waitFor();
  await page.reload();await page.getByRole('heading',{name:'Learning',level:1,exact:true}).waitFor();assert.ok(page.url().endsWith('#resources/learning'));
  assert.equal(await page.locator('.sidebar .nav-item[aria-current="page"]').count(),1);
  await page.unroute('**/api/projects/studio-lamp');
  const after=await saved('studio-lamp');assert.deepEqual(after,before,'All browsing and controls are read-only');assert.deepEqual(errors,[]);assert.deepEqual(writes,[]);
  console.log('Round 33 passed: paginated event/task history, independent filters/page sizes, stable older pages/live notices/statuses, persistence/project isolation, keyboard tabs, all seven themes/mobile, canonical Learning/Skills navigation and bookmark compatibility; no writes or browser errors.');
} finally {await browser?.close();fixture.kill('SIGINT');}
