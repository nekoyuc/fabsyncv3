// Independent information-only chat, including paused projects and mobile access.
import {createRequire} from 'node:module';
import {spawn} from 'node:child_process';
import {mkdir} from 'node:fs/promises';
import assert from 'node:assert/strict';
const require=createRequire(import.meta.url),{chromium}=require(process.env.PLAYWRIGHT_PATH||'playwright');
const fixture=spawn('python3',['tests/web_fixture.py'],{env:{...process.env,PYTHONPATH:'src'},stdio:['ignore','pipe','inherit']});
let browser;
try {
  const url=await new Promise((resolve,reject)=>{let output='';fixture.stdout.on('data',c=>{output+=c;if(output.includes('\n'))resolve(output.split('\n')[0]);});fixture.on('exit',c=>reject(Error('Fixture exit '+c)));});
  browser=await chromium.launch({headless:true,executablePath:process.env.CHROME_PATH||'/usr/bin/google-chrome'});
  const page=await browser.newPage({viewport:{width:1440,height:1050}}),errors=[];
  page.on('pageerror',e=>errors.push(e.message));page.setDefaultTimeout(12000);
  await page.goto(url+'/?project=studio-lamp#overview');
  const state=async()=>await (await page.request.get(url+'/api/projects/studio-lamp')).json();
  const before=await state();
  await page.getByRole('button',{name:'Ask Project Guide',exact:true}).click();
  await page.getByRole('heading',{name:'Project Guide',exact:true}).waitFor();
  await page.getByText('Read-only Q&A · Independent from work',{exact:true}).waitFor();
  assert.equal(await page.locator('#chat-channel').inputValue(),'guide');
  await page.locator('#chat-input').fill('What is the latest progress?');
  await page.locator('#chat-input').press('Enter');
  await page.locator('.message.assistant').getByText('The finish is awaiting human review. This answer does not change project work.',{exact:true}).waitFor();
  let after=await state();
  for(const key of ['jobs','project_control','framework','activity','requirements','decisions','components','metrics'])
    assert.deepEqual(after[key],before[key],key+' must not change for Q&A');
  assert.equal(after.guide_jobs.length,1);
  assert.equal(after.chats.guide.length,2);
  await page.locator('#chat-channel').selectOption('orchestrator');
  assert.equal(await page.locator('.messages').getByText('Saved project progress',{exact:true}).count(),0);
  const bootstrap=await (await page.request.get(url+'/api/bootstrap')).json();
  const paused=await page.request.post(url+'/api/projects/studio-lamp/pause-project',{
    headers:{'X-FabSync-Token':bootstrap.token},data:{}});
  assert.equal(paused.status(),200);
  await page.reload();
  await page.getByRole('button',{name:'Ask Project Guide',exact:true}).click();
  await page.locator('.message.assistant').getByText('Saved project progress',{exact:true}).waitFor();
  await page.locator('#chat-input').fill('Can I ask questions while work is paused?');
  await page.getByRole('button',{name:'Send message',exact:true}).click();
  await page.waitForFunction(()=>document.querySelectorAll('.message.assistant').length===2);
  after=await state();
  assert.equal(after.project_status.state,'paused');
  assert.equal(after.jobs.length,before.jobs.length);
  assert.equal(after.guide_jobs.length,2);
  await mkdir('/tmp/fabsync-web-qa',{recursive:true});
  await page.screenshot({path:'/tmp/fabsync-web-qa/project-guide-desktop.png',animations:'disabled'});
  await page.setViewportSize({width:390,height:844});
  await page.waitForTimeout(200);
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
  await page.screenshot({path:'/tmp/fabsync-web-qa/project-guide-mobile.png',animations:'disabled'});
  assert.deepEqual(errors,[]);
  console.log('Project Guide browser checks passed: isolated Q&A, no work mutations, saved history, paused use, desktop/mobile.');
} finally {await browser?.close();fixture.kill('SIGINT');}
