const {chromium}=require('../runtime/browser/node_modules/playwright-core');
const {spawn}=require('node:child_process');
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const root=path.resolve(__dirname,'..'),out=path.join(root,'validation/authority-response-fix');fs.mkdirSync(out,{recursive:true});
const server=spawn('python3',[path.join(__dirname,'ui_fixture.py'),'--response-controls'],{cwd:root,stdio:['ignore','pipe','pipe']});
const ready=new Promise((resolve,reject)=>{let text='';server.stdout.on('data',b=>{text+=b;try{resolve(JSON.parse(text.split('\n')[0]));}catch{}});server.on('exit',c=>reject(Error('Fixture exit '+c)));server.stderr.on('data',b=>process.stderr.write(b));});
let browser;
(async()=>{
 const fixture=await ready;browser=await chromium.launch({executablePath:'/opt/google/chrome/chrome',headless:true,args:['--no-sandbox','--disable-dev-shm-usage']});
 const context=await browser.newContext({viewport:{width:1440,height:1000}}),page=await context.newPage(),errors=[];page.on('pageerror',e=>errors.push(e.message));
 await page.goto(fixture.url+'/#decisions');await page.locator('.decision-fields textarea').first().fill('Synthetic saved printer observation.');
 let lost=false;await page.route('**/ui-proof/answers',async route=>{if(!lost){lost=true;await route.fetch();await route.abort('failed');}else await route.continue();});
 await page.getByRole('button',{name:/Save answers/}).click();await page.locator('#toast').getByText(/Answers saved.*held by project stop/).waitFor();
 await page.getByText('Follow-up held by project stop',{exact:false}).first().waitFor();
 await page.getByRole('heading',{name:'Responses with the team',exact:true}).waitFor();
 assert.equal(await page.locator('.request-assessment-needed').count(),0,'Pending owned delivery is not missing assessment');
 const s=await (await context.request.get(fixture.url+'/api/projects/ui-proof')).json();
 assert.equal(s.project_control.last_action,'stop');assert.equal(s.jobs.length,0);assert.equal(s.decisions.filter(q=>q.status==='answered').length,1);
 assert.equal(s.decisions.find(q=>q.status==='answered').responses.length,1);assert.equal(s.decisions.filter(q=>q.status==='pending').length,1);
 await page.screenshot({path:path.join(out,'stopped-answers-desktop.png'),fullPage:true});
 await page.setViewportSize({width:390,height:844});await page.keyboard.press('Escape');
 await page.screenshot({path:path.join(out,'stopped-answers-mobile.png'),fullPage:true,animations:'disabled'});
 assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+2));assert.deepEqual(errors,[]);
 fs.writeFileSync(path.join(out,'browser.json'),JSON.stringify({passed:true,stop_preserved:true,partial_answers:true,lost_acknowledgment_retry:true,
  one_saved_response:true,no_execution_jobs:true,delivery_hold_visible:true,no_false_assessment_warning:true,desktop_mobile:true,uncaught_errors:errors},null,2)+'\n');
 console.log('Response control browser checks passed.');
})().catch(e=>{console.error(e);process.exitCode=1;}).finally(async()=>{if(browser)await browser.close();server.kill('SIGINT');});
