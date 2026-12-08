// Sidebar scroll retention and real WebGL previews in an isolated project; no agent turns.
import {createRequire} from 'node:module';
import {spawn} from 'node:child_process';
import {mkdir,readFile} from 'node:fs/promises';
import assert from 'node:assert/strict';
const require=createRequire(import.meta.url),{chromium}=require(process.env.PLAYWRIGHT_PATH || 'playwright');
const fixture=spawn('python3',['tests/web_fixture.py'],{env:{...process.env,PYTHONPATH:'src',FABSYNC_ROUND24_FIXTURE:'1'},stdio:['ignore','pipe','inherit']});
let browser;
try {
  const url=await new Promise((resolve,reject)=>{let output='';fixture.stdout.on('data',chunk=>{output+=chunk;if(output.includes('\n'))resolve(output.split('\n')[0]);});fixture.on('exit',code=>reject(new Error('Fixture exited '+code)));});
  browser=await chromium.launch({headless:true,args:['--use-angle=swiftshader','--enable-unsafe-swiftshader'],...(process.env.CHROME_PATH?{executablePath:process.env.CHROME_PATH}:{})});
  const page=await browser.newPage({viewport:{width:1440,height:720}}),errors=[],requests=[];
  page.on('pageerror',error=>errors.push(error.message));page.on('request',request=>requests.push(request.url()));
  page.on('console',message=>{if(message.type()==='error')errors.push(message.text());});
  page.setDefaultTimeout(15000);
  await page.goto(url);await page.getByRole('heading',{name:'Connected workstreams'}).waitFor();
  assert.equal(requests.some(u=>u.endsWith('/vendor/model-viewer.min.js')),false,'3D library must load only when needed');
  const nav=page.locator('.sidebar nav');
  async function navigatePreservingScroll(label) {
    const button=nav.getByRole('button',{name:label,exact:true});await button.scrollIntoViewIfNeeded();await button.hover();
    const before=await nav.evaluate(el=>el.scrollTop);assert.ok(before>30,'Use a section that requires a scrolled sidebar');
    await button.click();await page.getByRole('heading',{name:label,exact:true,level:1}).waitFor();
    const after=await nav.evaluate(el=>el.scrollTop);
    assert.ok(Math.abs(after-before)<2,`Changing sections must retain sidebar scroll (${label}: ${before} → ${after})`);
    assert.equal(await page.locator('#main').evaluate(el=>el.scrollTop),0,'Main page still begins at the top');
  }
  await navigatePreservingScroll('Activity');
  const before=await nav.evaluate(el=>el.scrollTop);
  await page.evaluate(async()=>{
    const boot=await (await fetch('/api/bootstrap')).json();
    const response=await fetch('/api/projects/studio-lamp/actions',{method:'POST',headers:{'Content-Type':'application/json','X-FabSync-Token':boot.token},body:JSON.stringify({action:'metrics',budget:824})});
    if(!response.ok)throw new Error('Fixture update failed');
  });
  await page.waitForFunction(()=>document.querySelector('.metrics')?.textContent.includes('$824.00'));
  assert.ok(Math.abs(await nav.evaluate(el=>el.scrollTop)-before)<2,'Polling must retain sidebar scroll');
  await navigatePreservingScroll('Designing');await page.getByLabel('View',{exact:true}).selectOption('all');
  const modal=page.locator('#modal');
  async function openModel(name) {
    await page.locator(`[data-preview="artifacts/runs/20260101/${name}"]`).click();
    await modal.locator('canvas[data-rendered=true]').waitFor();
    await modal.getByRole('button',{name:'Reset view',exact:true}).waitFor();
    assert.ok(await modal.getByRole('link',{name:/Open original/}).isVisible());
  }
  async function interact() {
    const canvas=modal.locator('canvas'), box=await canvas.boundingBox();
    const before=await canvas.screenshot();
    await page.mouse.move(box.x+box.width*.5,box.y+box.height*.5);await page.mouse.down();
    await page.mouse.move(box.x+box.width*.7,box.y+box.height*.6,{steps:8});await page.mouse.up();
    await page.waitForTimeout(150);
    assert.notDeepEqual(await canvas.screenshot(),before,'Dragging must change the rendered model');
    await page.mouse.wheel(0,-250);await canvas.focus();await page.keyboard.press('ArrowRight');await page.keyboard.press('+');
    await modal.getByRole('button',{name:'Reset view',exact:true}).click();await page.waitForTimeout(150);
    assert.deepEqual(await canvas.screenshot(),before,'Reset must restore the fitted view');
  }
  await mkdir('/tmp/fabsync-web-qa',{recursive:true});
  for(const [name,triangles] of [['model.stl','1 triangle'],['binary.stl','1 triangle'],['model.obj','3 triangles'],['model.glb','1 triangle'],['model.3mf','2 triangles']]) {
    await openModel(name);assert.ok((await modal.locator('.viewer-caption').innerText()).includes(triangles));
    await interact();await page.screenshot({path:'/tmp/fabsync-web-qa/round24-'+name.replace('.','-')+'.png'});
    await page.mouse.click(3,3);await modal.waitFor({state:'hidden'});
  }
  assert.ok(requests.some(u=>u.startsWith('blob:')),'GLB fixture must exercise embedded texture loading');
  assert.ok(!requests.some(u=>u.startsWith('https://')),'Viewers must not request remote resources');
  // Explicit failures retain the original download, context and retry action.
  for(const [name,message] of [['broken.obj','viewable mesh'],['broken.glb','valid GLB'],['broken.3mf',null],['compressed.glb','uncompressed GLB'],['external.glb','self-contained GLB']]) {
    await page.locator(`[data-preview="artifacts/runs/20260101/${name}"]`).click();
    await modal.getByRole('heading',{name:'Model preview unavailable',exact:true}).waitFor();
    if(message)assert.ok((await modal.getByRole('alert').innerText()).includes(message));
    assert.ok(await modal.getByRole('link',{name:/Open original/}).isVisible());
    assert.ok(await modal.getByRole('button',{name:'Retry preview',exact:true}).isVisible());
    await page.mouse.click(3,3);
  }
  // Closing while a model downloads must not resurrect the dialog or attach a stale viewer.
  await page.route('**/file?path=*model.obj',async route=>{await new Promise(resolve=>setTimeout(resolve,500));await route.continue();});
  await page.locator('[data-preview="artifacts/runs/20260101/model.obj"]').click();
  await page.mouse.click(3,3);await page.waitForTimeout(900);assert.equal(await modal.isVisible(),false);
  await page.unroute('**/file?path=*model.obj');
  // Real sample files can be checked without modifying their source project.
  for(const path of JSON.parse(process.env.FABSYNC_MODEL_SAMPLES || '[]')) {
    const bytes=await readFile(path),type=path.split('.').pop().toLowerCase();
    await page.evaluate(async({base64,type})=>{
      const container=document.createElement('div');container.className='preview-content';document.querySelector('#page-content').prepend(container);
      const bytes=Uint8Array.from(atob(base64),c=>c.charCodeAt(0));
      const {mountModel}=await import('/viewer.js');window.disposeSample=await mountModel(container,bytes.buffer,type);
    },{base64:bytes.toString('base64'),type});
    await page.locator('#page-content canvas[data-rendered=true]').waitFor();
    console.log('Sample preview passed:',path,await page.locator('#page-content .viewer-caption').innerText());
    await page.locator('#page-content .model-viewer').screenshot({path:'/tmp/fabsync-web-qa/round24-sample-'+path.split('/').pop()+'.png'});
    await page.evaluate(()=>{window.disposeSample();document.querySelector('#page-content .preview-content').remove();});
  }
  // Mobile navigation retains its position when a selection closes and reopens the sidebar.
  await page.setViewportSize({width:390,height:700});
  await page.getByRole('button',{name:'Open navigation',exact:true}).click();await page.waitForTimeout(250);await navigatePreservingScroll('Activity');
  const mobileScroll=await nav.evaluate(el=>el.scrollTop);await page.getByRole('button',{name:'Open navigation',exact:true}).click();
  assert.ok(Math.abs(await nav.evaluate(el=>el.scrollTop)-mobileScroll)<2);
  await nav.getByRole('button',{name:'Designing',exact:true}).click();
  await openModel('model.glb');await page.screenshot({path:'/tmp/fabsync-web-qa/round24-mobile.png'});
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),'No horizontal overflow on mobile');
  const canvasBox=await modal.locator('canvas').boundingBox();assert.ok(canvasBox.width<=390);
  await page.mouse.click(3,3);
  const state=await (await page.request.get(url+'/api/projects/studio-lamp')).json();assert.equal(state.jobs.length,0);
  assert.deepEqual(errors,[]);
  console.log('Round 24 passed: sidebar navigation/polling/mobile scroll, ASCII/binary STL, grouped OBJ, textured GLB, assembled 3MF, rotate/pan/zoom/reset, failures, cancelled loads, local bundle and desktop/mobile previews.');
} finally {await browser?.close();fixture.kill('SIGINT');}
