// Readability, provenance and editorial traceability; isolated fixture, no real agents.
import {createRequire} from 'node:module';
import {spawn} from 'node:child_process';
import {mkdir} from 'node:fs/promises';
import assert from 'node:assert/strict';
const require=createRequire(import.meta.url),{chromium}=require(process.env.PLAYWRIGHT_PATH||'playwright');
const fixture=spawn('python3',['tests/web_fixture.py'],{env:{...process.env,PYTHONPATH:'src',FABSYNC_FRAMEWORK_READABILITY_FIXTURE:'1'},stdio:['ignore','pipe','inherit']});
let browser;
try {
  const url=await new Promise((resolve,reject)=>{let output='';fixture.stdout.on('data',c=>{output+=c;if(output.includes('\n'))resolve(output.split('\n')[0]);});fixture.on('exit',code=>reject(new Error('Fixture exited '+code)));});
  browser=await chromium.launch({headless:true,...(process.env.CHROME_PATH?{executablePath:process.env.CHROME_PATH}:{})});
  const page=await browser.newPage({viewport:{width:1550,height:1050}}),errors=[],writes=[];
  page.on('pageerror',e=>errors.push(e.message));
  page.on('request',r=>{if(!['GET','HEAD'].includes(r.method()))writes.push(r.url());});
  page.setDefaultTimeout(10000);
  const saved=async()=>await(await page.request.get(url+'/api/projects/studio-lamp')).json();
  const before=await saved();
  await page.goto(url+'/?project=studio-lamp#framework');
  await page.locator('.framework-goal').first().waitFor();
  assert.equal(await page.getByRole('heading',{name:'Project framework',exact:true}).count(),1);
  assert.equal(await page.locator('.framework-purpose strong').innerText(),'reading comfortable');
  assert.ok(!(await page.locator('.framework-purpose').innerText()).includes('Reconciled'));
  const detail=page.locator('.framework-goal-detail').first();
  assert.equal(await detail.evaluate(el=>el.tagName),'DIV','Validation is visible in place');
  await detail.getByRole('heading',{name:'How we will validate it',exact:true}).waitFor();
  const resource=page.locator('.framework-direction>.panel').filter({has:page.getByRole('heading',{name:'Resource limits & effort policy',exact:true})});
  assert.equal(await resource.locator('.markdown h4').count(),5,'Long resources have meaningful topic groups');
  assert.equal(await resource.locator('.markdown ul').count(),5);
  assert.equal(await resource.locator('.markdown strong').first().innerText(),'Not agreed:');
  assert.equal(await resource.locator('details').count(),0,'Current resource guidance is not hidden');
  await page.locator('.framework-review-detail').getByRole('heading',{name:'Progress & missing evidence',exact:true}).waitFor();
  assert.equal(await page.locator('.framework-scope').first().innerText(),'Scope: accepted');
  assert.equal(await page.locator('.framework-scope').nth(1).innerText(),'Scope: proposed');
  assert.equal(await page.locator('.framework-requirement .readiness').count(),0,'No ambiguous status pills');
  await page.locator('.framework-requirement button').first().click();
  const modal=page.locator('#modal');
  await modal.locator('.requirement-editorial-history>summary').click();
  await modal.getByText('Proposal—not accepted:',{exact:false}).waitFor();
  await modal.getByRole('button',{name:'Close dialog',exact:true}).click();
  await detail.getByRole('heading',{name:'How we will validate it',exact:true}).waitFor();
  await page.locator('.framework-sources>summary').click();
  await page.locator('.framework-sources').getByText('Reconciled from the original brief and recorded human direction.',{exact:true}).waitFor();
  await page.locator('.framework-history>summary').click();
  assert.equal(await page.locator('.framework-history').getByText('Review 3 focus',{exact:true}).count(),0,'Latest review is not duplicated in history');
  await page.locator('.framework-editorial>summary').click();
  await page.locator('.framework-editorial').getByText('Old purpose with provenance.',{exact:true}).waitFor();
  await page.reload();await page.locator('.framework-goal').first().waitFor();
  assert.equal(await page.locator('.framework-sources').evaluate(el=>el.open),true);
  assert.equal(await page.locator('.framework-editorial').evaluate(el=>el.open),true);
  // Force one live poll update; expansion and keyboard focus survive a rerender.
  await page.locator('.framework-sources>summary').focus();
  const focused=await page.locator('.framework-sources').getAttribute('data-disclosure');
  await page.route('**/api/projects/studio-lamp',async route=>{const response=await route.fetch();const data=await response.json();data.version+=100;await route.fulfill({response,json:data});});
  await page.waitForTimeout(3000);
  assert.equal(await page.locator('.framework-sources').evaluate(el=>el.open),true);
  assert.equal(await page.evaluate(()=>document.activeElement?.parentElement?.dataset.disclosure),focused);
  await page.unroute('**/api/projects/studio-lamp');
  for(const selector of ['.framework-sources','.framework-history'])
    await page.locator(selector).evaluateAll(els=>els.forEach(el=>el.open=false));
  await mkdir('/tmp/fabsync-web-qa',{recursive:true});
  const themes=['retro-space-age','atelier-oxide','draft-signal','bauhaus','ghibli','pixar','elden-ring'];
  for(const theme of themes) {
    await page.getByRole('button',{name:'Appearance',exact:true}).click();
    await page.locator(`[data-theme-choice="${theme}"]`).click();
    await page.getByRole('button',{name:'Done',exact:true}).click();
    const styles=await page.evaluate(()=>{
      const px=s=>parseFloat(getComputedStyle(document.querySelector(s)).fontSize);
      const rgb=s=>(s.match(/[\d.]+/g)||[]).slice(0,3).map(Number);
      const lum=c=>c.map(v=>v/255).map(v=>v<=.04045?v/12.92:((v+.055)/1.055)**2.4).reduce((sum,v,i)=>sum+v*[.2126,.7152,.0722][i],0);
      return {title:px('.framework-goal>h3'),label:px('.framework-goal-detail h4'),body:px('.framework-goal>.framework-copy'),contrast:['.framework-meta','.framework-scope','.framework-direction .markdown h4','.framework-purpose strong'].map(s=>{
        const el=document.querySelector(s);let p=el,bg;
        while(p){bg=getComputedStyle(p).backgroundColor;if(bg!=='transparent'&&!bg.endsWith(', 0)'))break;p=p.parentElement;}
        const a=lum(rgb(getComputedStyle(el).color)),b=lum(rgb(bg));return {selector:s,ratio:(Math.max(a,b)+.05)/(Math.min(a,b)+.05)};
      })};
    });
    assert.ok(styles.title>styles.label,theme+' goal titles lead subsection labels');
    assert.equal(styles.body,16);
    for(const c of styles.contrast)assert.ok(c.ratio>=4.5,theme+': '+JSON.stringify(c));
    const summaryPadding=await page.locator('.framework-sources>summary').evaluate(el=>{const s=getComputedStyle(el);return {left:parseFloat(s.paddingLeft),right:parseFloat(s.paddingRight),gap:parseFloat(s.gap),height:el.getBoundingClientRect().height};});
    assert.ok(summaryPadding.left>=12 && summaryPadding.right>=12 && summaryPadding.gap>=8 && summaryPadding.height>=44,theme+' disclosures keep padded labels and separate markers');
    for(const width of [1550,390,320]) {
      await page.setViewportSize({width,height:width>700?1050:844});
      assert.ok(await page.locator('#main').evaluate(el=>el.scrollWidth<=el.clientWidth+1),theme+' fits '+width);
      assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),theme+' page fits '+width);
      assert.ok(await page.locator('.framework-purpose').evaluate(el=>el.getBoundingClientRect().right<=innerWidth+1),theme+' purpose fits viewport '+width);
    }
    {
      await page.setViewportSize({width:1550,height:1050});await page.locator('#main').evaluate(el=>el.scrollTop=0);
      await page.evaluate(()=>document.fonts.ready);
      if(theme==='bauhaus') {
        assert.ok(await page.evaluate(()=>document.fonts.check('16px Anton')),'Condensed type loads locally');
        assert.ok(await page.locator('.framework-purpose').evaluate(el=>el.querySelector('h2').getBoundingClientRect().left-el.getBoundingClientRect().left>=80),'Section number has its own column');
      }
      await page.screenshot({path:`/tmp/fabsync-web-qa/framework-round29-${theme}-desktop.png`,animations:"disabled"});
      await page.setViewportSize({width:390,height:844});
      await page.screenshot({path:`/tmp/fabsync-web-qa/framework-round29-${theme}-mobile.png`,animations:"disabled"});
    }
    await page.setViewportSize({width:1550,height:1050});
  }
  assert.deepEqual(writes,[],'Reading the framework creates no writes');
  const after=await saved();assert.deepEqual(after.framework,before.framework);assert.deepEqual(after.requirements,before.requirements);assert.deepEqual(after.jobs,before.jobs);
  // Provenance remains editable and round-trips without being appended to purpose.
  await page.getByRole('button',{name:'Edit framework',exact:true}).click();
  await modal.locator('[name="source_note"]').fill('Updated source note.');
  await modal.getByRole('button',{name:'Save framework draft',exact:true}).click();
  await page.getByText('Draft · revision 2',{exact:false}).first().waitFor();
  const edited=await saved();assert.equal(edited.framework.content.source_note,'Updated source note.');assert.equal(edited.framework.content.purpose,before.framework.content.purpose);
  assert.deepEqual(edited.requirements,before.requirements);assert.deepEqual(errors,[]);
  console.log('Framework readability passed: 7 themes, hierarchy/contrast, 320/390/1550 layouts, visible validation/tracking, semantic Markdown resource groups, exact scope labels, provenance/history, disclosure persistence/live refresh, read-only browsing and source-note editing.');
} finally {await browser?.close();fixture.kill('SIGINT');}
