const fs=require('node:fs');
const path=require('node:path');
const root=path.resolve(__dirname,'../..');
const {chromium}=require(path.join(root,'runtime/browser/node_modules/playwright-core'));
(async()=>{
 const browser=await chromium.launch({executablePath:'/opt/google/chrome/chrome',headless:true,args:['--no-sandbox','--disable-dev-shm-usage']});
 try {
  const page=await browser.newPage({viewport:{width:1440,height:1000}});const errors=[];page.on('pageerror',x=>errors.push(x.message));
  await page.goto('file://'+path.join(__dirname,'REPORT.html'));
  if(await page.locator('article.finding').count()!==14)throw Error('Missing findings');
  await page.screenshot({path:path.join(__dirname,'report-preview.png')});
  await page.setViewportSize({width:390,height:844});
  const overflow=await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth+2);
  fs.writeFileSync(path.join(__dirname,'report-render-check.json'),JSON.stringify({findings:14,desktop_rendered:true,mobile_overflow:overflow,errors},null,2)+'\n');
  if(overflow||errors.length)throw Error('Report rendering needs correction');
  console.log('Report rendered: 14 findings, no mobile overflow or JavaScript errors.');
 } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1});
