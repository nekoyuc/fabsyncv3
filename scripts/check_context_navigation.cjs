// Exercise popup navigation in a disposable project; never touch a live project.
const {chromium}=require('../runtime/browser/node_modules/playwright-core');
const {spawn}=require('node:child_process');
const path=require('node:path'),assert=require('node:assert/strict');
const root=path.resolve(__dirname,'..');
const server=spawn('python3',[path.join(__dirname,'ui_fixture.py'),'--context-navigation'],{cwd:root,stdio:['ignore','pipe','pipe']});
const ready=new Promise((resolve,reject)=>{let text='';server.stdout.on('data',b=>{text+=b;try{resolve(JSON.parse(text.split('\n')[0]));}catch{}});server.on('exit',code=>reject(new Error('Fixture exited '+code)));server.stderr.on('data',b=>process.stderr.write(b));});
let browser;
(async()=>{
 const fixture=await ready;
 browser=await chromium.launch({executablePath:'/usr/bin/google-chrome',headless:true,args:['--no-sandbox','--disable-dev-shm-usage']});
 const page=await browser.newPage(),errors=[];page.on('pageerror',e=>errors.push(e.message));
 for(const width of [1440,390]){
  await page.setViewportSize({width,height:900});
  await page.goto(fixture.url+'/#results');
  await page.getByRole('link',{name:'Evidence explanation · version 1',exact:true}).click();
  const modal=page.locator('#modal'),back=modal.getByRole('button',{name:'Go back',exact:false});
  await modal.getByText('Exact published document version one.',{exact:true}).waitFor();
  assert.equal(await back.isVisible(),true);assert.equal(await back.isDisabled(),true);
  await modal.getByRole('link',{name:'Open linked source',exact:true}).scrollIntoViewIfNeeded();
  const scroll=await modal.evaluate(el=>el.scrollTop);assert(scroll>100);
  const bounds=await back.boundingBox(),dialog=await modal.boundingBox();
  assert(bounds.y>=dialog.y && bounds.y+bounds.height<dialog.y+dialog.height,'Go back stays pinned while scrolled');
  await modal.getByRole('link',{name:'Open linked source',exact:true}).click();
  await modal.getByText('Synthetic browser fixture. No design or physical performance claims.',{exact:true}).waitFor();
  assert.equal(await back.isEnabled(),true);
  await back.click();
  await modal.getByText('Exact published document version one.',{exact:true}).waitFor();
  assert.equal(await back.isDisabled(),true);
  assert(Math.abs(await modal.evaluate(el=>el.scrollTop)-scroll)<10,'Back restores the previous reading position');
  assert(await modal.evaluate(el=>el.scrollWidth<=el.clientWidth+2),'Popup fits viewport');
  await page.keyboard.press('Escape');
 }
 assert.deepEqual(errors,[]);
 console.log('Popup navigation passed: visible Go back, disabled at start, pinned on scroll, linked-file history and restored reading position on desktop/mobile.');
})().catch(e=>{console.error(e);process.exitCode=1;}).finally(async()=>{if(browser)await browser.close();server.kill('SIGINT');});
