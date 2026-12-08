const {chromium}=require('../runtime/browser/node_modules/playwright-core');
const {spawn}=require('node:child_process');
const path=require('node:path'),fs=require('node:fs'),assert=require('node:assert/strict');
const root=path.resolve(__dirname,'..'),out=path.join(root,'validation/bauhaus-framework');fs.mkdirSync(out,{recursive:true});
const server=spawn('python3',[path.join(__dirname,'ui_fixture.py'),'--bauhaus-framework'],{cwd:root,stdio:['ignore','pipe','pipe']});
const ready=new Promise((resolve,reject)=>{let text='';server.stdout.on('data',b=>{text+=b;try{resolve(JSON.parse(text.split('\n')[0]));}catch{}});server.on('exit',code=>reject(new Error('Fixture exited '+code)));server.stderr.on('data',b=>process.stderr.write(b));});
let browser;
(async()=>{
 const fixture=await ready;
 browser=await chromium.launch({executablePath:'/usr/bin/google-chrome',headless:true,args:['--no-sandbox','--disable-dev-shm-usage']});
 const page=await browser.newPage(),errors=[];page.on('pageerror',e=>errors.push(e.message));
 await page.addInitScript(()=>localStorage.setItem('fabsync-appearance-v1',JSON.stringify({theme:'bauhaus',textSize:'standard'})));
 await page.goto(fixture.url+'/#framework');
 await page.locator('.framework-page').waitFor();await page.evaluate(()=>document.fonts.ready);
 const sections=page.locator('.framework-page > .framework-section, .framework-page > .framework-direction > .framework-section');
 assert.deepEqual(await sections.evaluateAll(els=>els.map(el=>el.dataset.sectionNumber)),['01','02','03','04','05','06','07','08','09']);
 for(const width of [1440,390]){
  await page.setViewportSize({width,height:1000});
  if(await page.locator('.nav-overlay').isVisible())await page.locator('.nav-overlay').click({position:{x:width-12,y:300}});
  if(width===390)await page.waitForFunction(()=>document.querySelector('.sidebar').getBoundingClientRect().right<=1);
  await page.locator('#main').evaluate(el=>el.scrollTop=0);
  const metrics=await sections.evaluateAll(els=>els.map(el=>{
   const label=el.tagName==='DETAILS'?el.querySelector(':scope > summary'):el;
   const style=getComputedStyle(label,'::before');
   return {number:label.dataset.sectionNumber,content:style.content,color:style.color,font:style.fontFamily,padding:getComputedStyle(el).paddingLeft};
  }));
  for(const m of metrics){assert.equal(m.color,'rgb(219, 32, 35)');assert(m.font.includes('Anton'));assert.equal(m.padding,width===390?'52px':'88px');}
  assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+2),'Framework fits viewport');
  await page.screenshot({path:path.join(out,`framework-${width}.png`),fullPage:true});
  await page.locator('.framework-page > .framework-direction > section').first().evaluate(el=>el.scrollIntoView({block:'start'}));
  await page.screenshot({path:path.join(out,`direction-${width}.png`)});
  await page.locator('.framework-tracking').evaluate(el=>el.scrollIntoView({block:'start'}));
  await page.screenshot({path:path.join(out,`review-${width}.png`)});
  // Expanding retained versions must not renumber the current framework.
  await page.locator('.framework-history > summary').click();
  const revision=page.locator('.framework-history details').filter({has:page.locator('summary').filter({hasText:'Revision 0'})}).first();
  if(!await revision.evaluate(el=>el.open))await revision.locator(':scope > summary').click();
  assert.equal(await page.locator('.framework-sources').getAttribute('data-section-number'),'08');
  assert.equal(await page.locator('.framework-history').getAttribute('data-section-number'),'09');
  assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+2),'Expanded history fits viewport');
  await page.screenshot({path:path.join(out,`history-${width}.png`),fullPage:true});
  await page.locator('.framework-history > summary').click();
 }
 assert.deepEqual(errors,[]);
 console.log('Bauhaus framework checks passed: all nine sections numbered, red markers, shared gutters, retained history and desktop/mobile layout.');
})().catch(e=>{console.error(e);process.exitCode=1;}).finally(async()=>{if(browser)await browser.close();server.kill('SIGINT');});
