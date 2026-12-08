// Isolated regression checks for themes, readability and shared skill guidance.
import { createRequire } from 'node:module';
import { spawn } from 'node:child_process';
import { mkdir } from 'node:fs/promises';
import assert from 'node:assert/strict';
const require = createRequire(import.meta.url);
const { chromium } = require(process.env.PLAYWRIGHT_PATH || 'playwright');
const fixture = spawn('python3', ['tests/web_fixture.py'], {env:{...process.env,PYTHONPATH:'src'},stdio:['ignore','pipe','inherit']});
let browser, page;
try {
  const url=await new Promise((resolve,reject)=>{let text=''; fixture.stdout.on('data',data=>{text+=data;if(text.includes('\n'))resolve(text.split('\n')[0]);}); fixture.on('exit',code=>reject(new Error(`Fixture exited ${code}`)));});
  browser=await chromium.launch({headless:true,...(process.env.CHROME_PATH?{executablePath:process.env.CHROME_PATH}:{})});
  page=await browser.newPage({viewport:{width:1440,height:1000}});
  const errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  await mkdir('/tmp/fabsync-web-qa',{recursive:true});
  await page.goto(url);
  await page.getByRole('heading',{name:'Connected workstreams'}).waitFor();
  const researchCard=page.locator('.component-card').filter({has:page.getByRole('heading',{name:'Research',exact:true})});
  await researchCard.locator('h3').click();
  assert.equal(await page.locator('h1').innerText(),'Overview','Information cards must not navigate when their text is clicked');
  assert.equal(await researchCard.evaluate(el=>el.tagName),'ARTICLE');
  await researchCard.getByRole('button',{name:'Open Research',exact:true}).click();
  assert.equal(await page.locator('h1').innerText(),'Research','Explicit card action still navigates');
  await page.getByRole('button',{name:'Overview',exact:true}).click();
  const teamResearch=page.locator('.team-status-item').filter({has:page.getByRole('button',{name:'Open Research from team activity',exact:true})});
  await teamResearch.locator('strong').click();
  assert.equal(await page.locator('h1').innerText(),'Overview');
  await teamResearch.getByRole('button').click();
  assert.equal(await page.locator('h1').innerText(),'Research');
  await page.getByRole('button',{name:'Overview',exact:true}).click();
  async function checkContrast(selectors,context) {
    const contrast=await page.evaluate(selectors=>{
      const rgb=s=>(s.match(/[\d.]+/g)||[]).slice(0,3).map(Number);
      const luma=cs=>cs.map(v=>v/255).map(v=>v<=.04045?v/12.92:((v+.055)/1.055)**2.4).reduce((s,v,i)=>s+v*[.2126,.7152,.0722][i],0);
      return selectors.flatMap(selector=>Array.from(document.querySelectorAll(selector)).filter(el=>el.getClientRects().length&&!el.disabled).map(el=>{
        let parent=el,bg='rgba(0, 0, 0, 0)';
        while(parent){bg=getComputedStyle(parent).backgroundColor;if(!bg.endsWith(', 0)')&&bg!=='transparent')break;parent=parent.parentElement;}
        const a=luma(rgb(getComputedStyle(el).color)),b=luma(rgb(bg));
        return {selector,text:el.textContent.trim().slice(0,60),ratio:(Math.max(a,b)+.05)/(Math.min(a,b)+.05),font:parseFloat(getComputedStyle(el).fontSize)};
      }));
    },selectors);
    for(const item of contrast) { assert.ok(item.ratio>=4.5,`${context}: insufficient text contrast ${JSON.stringify(item)}`); assert.ok(item.font>=12,`${context}: text too small ${JSON.stringify(item)}`); }
  }
  const studioThemes=['retro-space-age','atelier-oxide','draft-signal','bauhaus','ghibli','pixar','elden-ring'];
  const allThemes=studioThemes;
  for(const theme of allThemes) {
    await page.getByRole('button',{name:'Appearance',exact:true}).click();
    await page.locator(`[data-theme-choice="${theme}"]`).click();
    assert.equal(await page.locator(`[data-theme-choice="${theme}"]`).getAttribute('aria-pressed'),'true');
    assert.equal(await page.locator('[data-theme-choice]').count(),allThemes.length,'Existing and studio styles are available');
    await checkContrast(['.theme-option strong','.theme-option small'],'Appearance '+theme);
    await page.getByRole('button',{name:'Done',exact:true}).click();
    await page.reload();
    await page.getByRole('heading',{name:'Connected workstreams'}).waitFor();
    assert.equal(await page.locator('html').getAttribute('data-theme'),theme,'Theme survives a reload');
    await checkContrast(['.component-card>p','.metric-label','.metric-note','.chat-empty p','.project-status-copy p','.team-status-item .badge','.nav-item.selected','.button.primary'],theme);
    const nav=page.getByRole('button',{name:'Research',exact:true}); await nav.focus();
    assert.equal(await nav.evaluate(el=>getComputedStyle(el).outlineStyle),'solid');
    assert.ok(await nav.evaluate(el=>el.getBoundingClientRect().height>=40),'Navigation keeps a usable target size');
    const metricsRadius=await page.locator('.metrics').evaluate(el=>parseFloat(getComputedStyle(el).borderRadius));
    if(theme==='retro-space-age') assert.ok(metricsRadius>=12);
    else assert.ok(metricsRadius<=2);
    const action=page.getByRole('button',{name:'Open Research from team activity',exact:true});
    const actionShadow=await action.evaluate(el=>getComputedStyle(el).boxShadow);
    assert.equal(actionShadow,'none','Secondary actions use flat borders');
    assert.equal(await teamResearch.evaluate(el=>getComputedStyle(el).boxShadow),'none','Information stays flat');
    await page.screenshot({path:`/tmp/fabsync-web-qa/theme-${theme}.png`});
    if(theme==='retro-space-age') {
      await page.setViewportSize({width:1744,height:1000});
      await page.getByRole('button',{name:'Project framework',exact:true}).click();
      await page.getByRole('heading',{name:'Goals, requirements & validation',exact:true}).waitFor();
      assert.equal(await page.locator('.heading-art svg').count(),1);
      assert.equal(await page.locator('.agent-art svg').count(),1);
      await checkContrast(['.framework-copy','.framework-goal h4','.chat-heading h2'],'Retro framework');
      await page.screenshot({path:'/tmp/fabsync-web-qa/retro-framework-desktop.png',animations:'disabled'});
      for(const width of [390,320]) {
        await page.setViewportSize({width,height:844});
        assert.ok(await page.locator('#main').evaluate(el=>el.scrollWidth<=el.clientWidth+1),'Retro framework fits a narrow phone');
      }
      await page.screenshot({path:'/tmp/fabsync-web-qa/retro-framework-mobile.png',animations:'disabled'});
      await page.setViewportSize({width:1440,height:1000});
      await page.getByRole('button',{name:'Overview',exact:true}).click();
    }
    if(theme==='ghibli') {
      assert.equal(await page.locator('meta[name="theme-color"]').getAttribute('content'),'#faf8f0');
      await page.getByRole('button',{name:'Appearance',exact:true}).click();
      assert.equal(await page.locator('[data-theme-choice]').count(),allThemes.length,'All appearance options remain available');
      await page.screenshot({path:'/tmp/fabsync-web-qa/ghibli-appearance.png'});
      await page.getByRole('button',{name:'Done',exact:true}).click();
      await page.getByRole('button',{name:'Research',exact:true}).click();
      await page.screenshot({path:'/tmp/fabsync-web-qa/ghibli-research.png'});
      await page.getByRole('button',{name:'Overview',exact:true}).click();
      await page.getByLabel('Chat recipient').selectOption('orchestrator');
      await page.getByRole('button',{name:'Start project',exact:true}).click();
      await page.locator('.chat-task-status.running').waitFor();
      await checkContrast(['.team-status-item.running strong','.team-status-item.running .badge','.team-status-item.running .team-open','.chat-task-status.running strong','.chat-task-status.running p'],'Ghibli working state');
      await page.screenshot({path:'/tmp/fabsync-web-qa/ghibli-working.png'});
      await page.getByRole('button',{name:'Stop project',exact:true}).click();
      await page.locator('.project-status.stopped').waitFor();
    }
    if(theme==='elden-ring') {
      await page.getByRole('button',{name:'Requirements',exact:true}).click();
      await page.locator('.requirement').first().getByRole('button',{name:'Explore context',exact:true}).click();
      await page.getByRole('radio',{name:/Ask the team to prepare review/}).check();
      await page.screenshot({path:'/tmp/fabsync-web-qa/elden-ring-requirement-review.png'});
      await page.getByRole('button',{name:'Keep exploring later',exact:true}).click();
      await page.getByRole('button',{name:'Overview',exact:true}).click();
    }
  }
  // Applying a style must leave drafts and the current project/page intact.
  await page.getByRole('button',{name:'Your attention',exact:true}).click();
  await page.getByLabel('Response or additional context').fill('Keep the natural material direction.');
  await page.getByRole('button',{name:'Appearance',exact:true}).click();
  await page.locator('[data-theme-choice="pixar"]').click();
  await page.getByRole('button',{name:'Done',exact:true}).click();
  assert.equal(await page.getByLabel('Response or additional context').inputValue(),'Keep the natural material direction.');
  assert.ok(page.url().endsWith('#decisions'));
  assert.equal(await page.locator('.project-picker select').inputValue(),'studio-lamp');
  await page.getByRole('button',{name:'Save answers & continue',exact:false}).click();
  await page.locator('.decision-fields').waitFor({state:'hidden'});
  for(const theme of studioThemes) {
    await page.getByRole('button',{name:'Appearance',exact:true}).click();
    await page.locator(`[data-theme-choice="${theme}"]`).click();
    await page.getByRole('button',{name:'Done',exact:true}).click();
    await checkContrast(['.requirement-review-queue h2','.requirement-review-queue p'],'Empty state '+theme);
    assert.equal(await page.locator('.attention-art svg').count(),1,'The vector updates with the chosen style');
    assert.equal(await page.locator('html').getAttribute('data-design'),'studio');
    await page.screenshot({path:`/tmp/fabsync-web-qa/theme-${theme}-attention.png`});
  }
  // The full team grid belongs to Overview.
  await page.getByRole('button',{name:'Overview',exact:true}).click();
  // Keep a project-start fixture turn active while reviewing running colors.
  await page.getByRole('button',{name:'Start project',exact:true}).click();
  await page.locator('.project-status.running').waitFor();
  await page.getByRole('button',{name:'Pause after current tasks finish',exact:true}).click();
  await page.locator('.project-status.pausing').waitFor();
  for(const theme of studioThemes) {
    await page.getByRole('button',{name:'Appearance',exact:true}).click();
    await page.locator(`[data-theme-choice="${theme}"]`).click();
    await page.getByRole('button',{name:'Done',exact:true}).click();
    assert.ok(await page.locator('.team-status-item.running').count()>0,'A running card is present for contrast checks');
    await checkContrast(['.team-status-item.running strong','.team-status-item.running .badge','.team-status-item.running .team-open','.chat-task-status.running strong','.chat-task-status.running p'],'Running '+theme);
  }
  await page.getByRole('button',{name:'Stop project',exact:true}).click();
  await page.locator('.project-status.stopped').waitFor();
  await page.getByRole('button',{name:'Overview',exact:true}).click();
  for(const [oldTheme,newTheme] of [['clear','pixar'],['forest','ghibli'],['workshop','ghibli'],['midnight','elden-ring'],['nordic','elden-ring'],['atelier','ghibli'],['graphite','elden-ring'],['graphite-cobalt','pixar'],['graphite-brass','elden-ring'],['draft','draft-signal'],['unknown-theme','retro-space-age']]) {
    await page.evaluate(theme=>localStorage.setItem('fabsync-appearance-v1',JSON.stringify({theme,textSize:'large'})),oldTheme);
    await page.reload();
    await page.getByRole('heading',{name:'Connected workstreams'}).waitFor();
    assert.equal(await page.locator('html').getAttribute('data-theme'),newTheme,'Retired theme migrates to a similar available theme');
    assert.equal(await page.locator('html').getAttribute('data-text-size'),'large','Migration preserves text size');
    assert.equal(await page.evaluate(()=>JSON.parse(localStorage.getItem('fabsync-appearance-v1')).theme),newTheme,'Migration is saved');
  }
  await page.getByRole('button',{name:'Appearance',exact:true}).click();
  await page.getByLabel('Text size').selectOption('large');
  await page.getByRole('button',{name:'Done',exact:true}).click();
  await page.reload();
  await page.getByRole('heading',{name:'Connected workstreams'}).waitFor();
  assert.equal(await page.locator('html').evaluate(el=>getComputedStyle(el).fontSize),'18px');
  await page.getByRole('button',{name:'Library & resources',exact:true}).click();
  await page.getByRole('button',{name:'Skills & guidance',exact:true}).click();
  await page.getByRole('heading',{name:'Shared FabSync skills 1'}).waitFor();
  assert.ok(page.url().endsWith('#resources/skills'));
  await page.reload();
  await page.getByRole('heading',{name:'Shared FabSync skills 1'}).waitFor();
  assert.ok((await page.getByLabel('Skill locations').innerText()).includes('/fab_sync/skills/<skill-name>/SKILL.md'));
  assert.equal(await page.locator('.nav-item[aria-current="page"]').count(),1);
  const shared=page.locator('.skill-card').filter({has:page.getByRole('button',{name:'View order-workflow',exact:true})});
  assert.ok((await shared.innerText()).includes('Shared FabSync skill'));
  await shared.getByRole('button',{name:'Edit team guidance for order-workflow',exact:true}).click();
  await page.getByRole('button',{name:'Save team guidance',exact:true}).waitFor();
  await page.getByLabel('Skill type').selectOption('workflow');
  await page.getByLabel('Use for',{exact:true}).fill('A complete customer order from model to slicing.');
  await page.getByLabel('Avoid for',{exact:true}).fill('Isolated mesh changes.');
  const note='Review geometry before slicing. <script>window.untrusted = true</script>';
  await page.getByLabel('Team note',{exact:true}).fill(note);
  await page.getByLabel('model prep',{exact:true}).check();
  await page.getByRole('button',{name:'Save team guidance',exact:true}).click();
  await page.locator('.skill-body .skill-notice').waitFor();
  assert.ok((await page.locator('.skill-body').innerText()).includes(note));
  assert.equal(await page.evaluate(()=>window.untrusted),undefined);
  await page.getByRole('button',{name:'model prep',exact:true}).click();
  await page.getByRole('button',{name:'Read SKILL.md',exact:true}).click();
  assert.ok((await page.locator('.document-body').innerText()).includes('Fixture instructions'));
  await page.getByRole('button',{name:'Close dialog',exact:true}).click();
  // A separate browser user sees the same annotations, independent of project state.
  const other=await browser.newPage({viewport:{width:1440,height:1000}});
  await other.goto(url+'/#resources/skills');
  await other.getByRole('heading',{name:'Shared FabSync skills 1'}).waitFor();
  const card=other.locator('.skill-card').filter({has:other.getByRole('button',{name:'View order-workflow',exact:true})});
  assert.ok((await card.innerText()).includes(note));
  await other.getByRole('button',{name:'View order-workflow',exact:true}).click();
  await other.getByRole('button',{name:'Edit team guidance',exact:true}).click();
  await page.getByRole('button',{name:'View order-workflow',exact:true}).click();
  await page.getByRole('button',{name:'Edit team guidance',exact:true}).click();
  await page.getByLabel('Team note',{exact:true}).fill('Current shared notice.');
  await page.getByRole('button',{name:'Save team guidance',exact:true}).click();
  await page.locator('.skill-body').waitFor();
  await other.getByLabel('Team note',{exact:true}).fill('Stale edit');
  await other.getByRole('button',{name:'Save team guidance',exact:true}).click();
  await other.getByRole('alert').filter({hasText:'Someone updated'}).waitFor();
  assert.equal(await other.getByLabel('Team note',{exact:true}).inputValue(),'Stale edit','Keep a conflicting edit so it can be reviewed');
  await other.close();
  await page.getByRole('button',{name:'Close dialog',exact:true}).click();
  await page.screenshot({path:'/tmp/fabsync-web-qa/skills-elden-ring.png'});
  // Large text must remain usable on a narrow phone, including dialogs and guidance.
  await page.setViewportSize({width:375,height:812});
  await page.getByRole('button',{name:'Appearance',exact:true}).click();
  await page.screenshot({path:'/tmp/fabsync-web-qa/appearance-mobile.png'});
  await page.getByRole('button',{name:'Done',exact:true}).click();
  for(const theme of allThemes) {
    await page.getByRole('button',{name:'Appearance',exact:true}).click();
    await page.locator(`[data-theme-choice="${theme}"]`).click();
    assert.equal(await page.locator('#modal').evaluate(el=>el.scrollWidth<=el.clientWidth+1),true,'All choices fit the mobile dialog');
    await page.getByRole('button',{name:'Done',exact:true}).click();
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
    assert.equal(await page.locator('#main').evaluate(el=>el.scrollWidth<=el.clientWidth+1),true,'Main content fits phone width with large text');
    const controls=await page.locator('.project-run-buttons').evaluate(el=>({width:el.clientWidth,pause:el.querySelector('.pause-project').getBoundingClientRect().width}));
    assert.ok(controls.pause>=controls.width-2,'Pause control uses a full row on mobile');
    await page.screenshot({path:`/tmp/fabsync-web-qa/theme-${theme}-mobile.png`});
  }
  await page.goto(url+'/#decisions');
  await page.locator('.decision-fields').waitFor({state:'hidden'});
  for(const theme of studioThemes) {
    await page.getByRole('button',{name:'Appearance',exact:true}).click();
    await page.locator(`[data-theme-choice="${theme}"]`).click();
    await page.getByRole('button',{name:'Done',exact:true}).click();
    assert.equal(await page.locator('#main').evaluate(el=>el.scrollWidth<=el.clientWidth+1),true,'Empty attention state fits large text on mobile');
  }
  await page.goto(url+'/#resources/skills');
  await page.getByRole('heading',{name:'Shared FabSync skills 1'}).waitFor();
  await page.getByRole('button',{name:'View order-workflow',exact:true}).click();
  await page.locator('.skill-body').waitFor();
  assert.equal(await page.locator('#modal').evaluate(el=>el.scrollWidth<=el.clientWidth+1),true);
  await page.screenshot({path:'/tmp/fabsync-web-qa/skill-mobile.png'});
  await page.getByRole('button',{name:'Close dialog',exact:true}).click();
  await page.getByRole('button',{name:'Appearance',exact:true}).click();
  await page.locator('[data-theme-choice="ghibli"]').click();
  await page.getByRole('button',{name:'Done',exact:true}).click();
  await page.goto(url+'/#overview');
  await page.getByRole('heading',{name:'Connected workstreams'}).waitFor();
  for(const width of [375,320]) {
    await page.setViewportSize({width,height:812});
    assert.equal(await page.locator('#main').evaluate(el=>el.scrollWidth<=el.clientWidth+1),true,'Ghibli overview fits narrow screens with large text');
  }
  await page.setViewportSize({width:375,height:812});
  await page.screenshot({path:'/tmp/fabsync-web-qa/ghibli-overview-mobile.png'});
  await page.getByRole('button',{name:'Open agent chat',exact:true}).click();
  assert.equal(await page.locator('.chat-panel').evaluate(el=>el.scrollWidth<=el.clientWidth+1),true,'Ghibli chat fits a phone with large text');
  await page.screenshot({path:'/tmp/fabsync-web-qa/ghibli-chat-mobile.png'});
  await page.getByRole('button',{name:'Close chat',exact:true}).click();
  await page.locator('.project-brief').scrollIntoViewIfNeeded();
  await page.screenshot({path:'/tmp/fabsync-web-qa/ghibli-brief-mobile.png'});
  await page.goto(url+'/#requirements');
  await page.locator('.requirement').first().getByRole('button',{name:'Explore context',exact:true}).click();
  assert.equal(await page.locator('#modal').evaluate(el=>el.scrollWidth<=el.clientWidth+1),true,'Requirement choices fit a phone with large text');
  await page.getByRole('radio',{name:/Retire from active scope/}).check();
  await page.screenshot({path:'/tmp/fabsync-web-qa/ghibli-requirement-mobile.png'});
  await page.getByRole('button',{name:'Save review & continue',exact:true}).click();
  await page.locator('.requirement').first().getByText('Retired',{exact:true}).waitFor();
  assert.deepEqual(errors,[]);
  console.log('Appearance and skill checks passed: seven themes, four reference styles, retired theme migration, text contrast, keyboard focus, text sizing, persistence, draft preservation, empty-state vectors, running states, shared guidance, workflow links, edit conflicts, mobile layout.');
} catch(error) { if(page) { console.error(await page.locator('#modal').innerText()); console.error('Toast:',await page.locator('#toast').innerText()); await page.screenshot({path:'/tmp/fabsync-web-qa/appearance-failure.png'}); } throw error; } finally { await browser?.close(); fixture.kill('SIGINT'); }
