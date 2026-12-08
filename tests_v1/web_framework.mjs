// Shared alignment lifecycle on isolated project state; no real agents or purchases.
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
  const page=await browser.newPage({viewport:{width:1440,height:1100}}),errors=[];
  page.on('pageerror',e=>errors.push(e.message));page.setDefaultTimeout(12000);
  const boot=await (await page.request.get(url+'/api/bootstrap')).json();
  const post=async(path,data)=>{const r=await page.request.post(url+path,{headers:{'X-FabSync-Token':boot.token},data});assert.ok(r.ok(),await r.text());return r.json();};
  const saved=async()=>await (await page.request.get(url+'/api/projects/studio-lamp')).json();
  const before=await saved();
  await page.goto(url+'/?project=studio-lamp#overview');
  await page.getByRole('heading',{name:'Why we’re doing this',exact:true}).waitFor();
  const placement=await page.evaluate(()=>({framework:document.querySelector('.framework-summary').getBoundingClientRect().top,metrics:document.querySelector('.metrics').getBoundingClientRect().top}));
  assert.ok(placement.framework<placement.metrics,'Purpose and goals precede resources and task details');
  await page.getByRole('button',{name:'Project framework',exact:true}).click();
  await page.getByRole('heading',{name:'Goals, requirements & validation',exact:true}).waitFor();
  await page.getByRole('button',{name:'Edit framework',exact:true}).click();
  const modal=page.locator('#modal');
  await page.locator('#modal[open]').waitFor({timeout:3000}).catch(async error=>{console.log('Editor feedback:',await page.locator('#toast').innerText());throw error;});
  await modal.getByLabel('Why this project matters',{exact:true}).fill('Make reading comfortable with useful, low-cost lighting.');
  await modal.getByLabel('Priorities & tradeoffs',{exact:true}).fill('Useful lighting first. Bound refinement by expected value.');
  await modal.getByRole('button',{name:'Add goal',exact:true}).click();
  let goals=modal.locator('.framework-goal-editor');
  await goals.nth(1).getByLabel('Goal title',{exact:true}).fill('Simple assembly');
  await goals.nth(1).getByLabel('Valuable outcome',{exact:true}).fill('A new teammate can assemble the light.');
  await goals.nth(1).getByLabel('Validation & current evidence gaps',{exact:true}).fill('Observe one assembly; no physical evidence yet.');
  await goals.nth(1).locator('input[type=checkbox]').first().check();
  await modal.getByRole('button',{name:'Save framework draft',exact:true}).click();
  await page.getByText('Draft · revision 2',{exact:false}).first().waitFor();
  let state=await saved();assert.equal(state.framework.content.goals.length,2);assert.equal(state.framework.aligned_revision,null);
  assert.deepEqual(state.requirements,before.requirements);assert.deepEqual(state.jobs,before.jobs);assert.deepEqual(state.metrics,before.metrics);
  // Human alignment is independent of a project resume and of scope approval.
  await post('/api/projects/studio-lamp/pause-project',{});
  await page.reload();await page.getByRole('button',{name:'Align before resuming',exact:true}).waitFor();
  const denied=await page.request.post(url+'/api/projects/studio-lamp/resume-project',{headers:{'X-FabSync-Token':boot.token},data:{}});
  assert.equal(denied.status(),400);
  await page.getByRole('button',{name:'Record alignment on revision 2',exact:true}).click();
  await page.getByRole('button',{name:'Resume project',exact:true}).waitFor();
  state=await saved();assert.equal(state.framework.aligned_revision,2);assert.equal(state.project_status.state,'paused');assert.equal(state.jobs.length,0);
  assert.equal(state.framework.needs_coordination_review,true);
  // Goal links open the existing requirement context, retaining its verification method.
  await page.locator('.framework-requirement .text-button').first().click();
  await modal.getByText('Human review of design renders.',{exact:false}).first().waitFor();
  await modal.getByRole('button',{name:'Close dialog',exact:true}).click();
  await mkdir('/tmp/fabsync-web-qa',{recursive:true});
  await page.locator('#main').evaluate(el=>el.scrollTop=0);
  await page.screenshot({path:'/tmp/fabsync-web-qa/framework-desktop.png',animations:'disabled'});
  await page.setViewportSize({width:390,height:844});
  await page.waitForTimeout(400);
  await page.screenshot({path:'/tmp/fabsync-web-qa/framework-mobile.png',animations:'disabled'});
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
  await page.getByRole('button',{name:'Edit framework',exact:true}).click();
  assert.ok(await modal.evaluate(el=>el.scrollWidth<=el.clientWidth+1));
  await modal.getByRole('button',{name:'Cancel',exact:true}).click();
  // A fresh project begins with an alignment draft, not invented agreement.
  const created=await post('/api/projects',{slug:'fresh-framework',brief:'A useful new object'});
  assert.equal(created.framework.revision,0);assert.equal(created.framework.aligned_revision,null);
  assert.equal(created.framework.content.goals.length,0);
  assert.deepEqual(errors,[]);
  console.log('Framework browser checks passed: overview prominence, editable goals and links, draft/alignment lifecycle, paused protection, requirement context, project initialization, desktop/mobile.');
} finally {await browser?.close();fixture.kill('SIGINT');}
