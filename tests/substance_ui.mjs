import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';
const require=createRequire(import.meta.url),{JSDOM}=require(process.env.FABSYNC_DOM_MODULE||'jsdom');
const dom=new JSDOM('<!doctype html><body></body>',{url:'http://fixture.invalid/'});
globalThis.window=dom.window;globalThis.document=window.document;
globalThis.sessionStorage=window.sessionStorage;globalThis.Event=window.Event;
const root=new URL('../src/fab_sync/web/static/',import.meta.url);
const source=name=>readFileSync(new URL(name,root),'utf8');
const load=name=>import('data:text/javascript;base64,'+Buffer.from(source(name)).toString('base64'));
const {createOutcomeUI,projectNavigation,projectRoute}=await load('outcomes.js');
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const node=html=>{const el=document.createElement('div');el.innerHTML=html;return el;};
const o={key:'capture',title:'A usable capture',owner:'Designing manager',component:'designing',status:'complete',
  purpose:'Explain the capture arrangement.',exists:'A drawing and a tested capture package.',changed:'The package now preserves original files.',
  uncertainties:['Native camera operation remains unverified.'],next_step:'Assess the camera evidence.',
  success_criteria:'One usable capture and an explicit failure result.',tags:['Design','Software'],
  goal_ids:['G1'],requirement_ids:['R1'],scope_revision:3,work_kind:'delivery',live_tasks:[],assessments:[],
  references:[{kind:'artifact',target:'artifacts/capture/diagram.png',label:'Capture drawing'},
    {kind:'artifact',target:'artifacts/capture/movie.mp4',label:'Workflow demonstration'},
    {kind:'artifact',target:'artifacts/capture/report.md',label:'Capture report'}]};
const state={slug:'fixture',name:'Fixture',framework:{revision:1,content:{goals:[{id:'G1',title:'Useful imagery',outcome:'Useful photos.'}]}},
  requirements:[{id:'R1',text:'Keep the originals',status:'accepted'}],outcomes:{capture:o},outcome_views:[o],
  jobs:[{id:'first',outcome_key:'capture',component:'designing',created_at:'2026-10-28T10:00:00Z',finished_at:'2026-10-28T10:05:00Z',status:'complete',headline:'Drawing prepared',prompt:'Prepare drawing'},
    {id:'second',outcome_key:'capture',component:'designing',created_at:'2026-10-28T11:00:00Z',status:'complete',headline:'Package checked',prompt:'Check package'}],
  decisions:[],chats:{designing:[{outcome_key:'capture',role:'assistant',at:'2026-10-28T11:00:00Z',headline:'Package ready',text:'A useful result.'}]},
  project_control:{},components:{designing:{}},is_example:false};
let modal='',modalTitle='',submitted=null,guide=false;
const h={state:()=>state,esc,richText:v=>`<p>${esc(v)}</p>`,timestamp:v=>v||'',icon:()=>'',
  artifacts:()=>[{path:'artifacts/unrelated.png',type:'png',title:'Unrelated visual'}],
  referenceLinks:(refs,heading='Related context')=>refs.length?`<section><h3>${heading}</h3>${refs.map(r=>`<button data-context-ref="${esc(JSON.stringify(r))}">${esc(r.label)}</button>`).join('')}</section>`:'',
  modal:(title,body)=>{modalTitle=title;modal=body;},formModal:()=>{},api:async(path,data)=>{submitted={path,data};},
  closeModal:()=>{},refresh:async()=>{},toast:()=>{},render:()=>{},openChat:c=>{guide=c==='guide';document.body.innerHTML='<textarea id="chat-input"></textarea>';}};
const ui=createOutcomeUI(h);
let el=node(ui.card(o));
assert(!el.textContent.includes(o.owner));assert(!el.textContent.includes('Discipline'));
assert(el.textContent.includes(o.exists));assert(el.querySelector('img').src.includes('diagram.png'));
assert(!el.querySelector('img').src.includes('unrelated'));
ui.open('capture');el=node(modal);
assert.equal(modalTitle,o.title);assert.equal(el.querySelector('h3').textContent,'Assigned goal');
assert(el.querySelector('.outcome-target').textContent.includes(o.success_criteria));
assert(el.querySelector('.outcome-current').textContent.includes(o.exists));
assert.equal(el.querySelectorAll('img').length,1);assert.equal(el.querySelectorAll('video').length,1);
assert.equal(el.querySelector('video').preload,'none');assert(!el.querySelector('video').autoplay);
assert(el.textContent.includes('Capture report'));assert(el.textContent.includes(o.uncertainties[0]));
assert.equal(el.querySelector('[data-outcome-chat]').textContent,'Give direction');
assert.equal(el.querySelector('[data-outcome-ask]').textContent,'Ask about this outcome');
const operations=el.querySelector('details.outcome-operations');assert(operations&&!operations.open);
assert(operations.textContent.includes(o.owner));assert(operations.textContent.includes('2 task entries'));
assert.equal(operations.querySelector('[data-outcome-task]').dataset.outcomeTask,'second');
const main=el.cloneNode(true);main.querySelectorAll('details').forEach(d=>d.remove());assert(!main.textContent.includes(o.owner));
assert.equal(submitted,null,'Rendering must never submit work or alter scope');
state.jobs[0].communication_receipt={state:'context_checked'};
state.owner_returns={'return:first':{task_id:'first',status:'assessed',assessed_by:'second',disposition:'The next owner has the saved result.'}};
await ui.click(el.querySelector('[data-outcome-task="first"]'));
let communication=node(modal).querySelector('.task-communication');
assert(communication.textContent.includes('Assignment context checked by the application'));
assert(communication.textContent.includes('Assessed by the orchestrator'));
assert.equal(communication.querySelector('[data-outcome-task]').dataset.outcomeTask,'second');
assert.equal(submitted,null,'Inspecting receipts must never start work');
state.jobs[0].hard_limit_reached=true;state.jobs[0].execution_unsettled=true;
await ui.click(el.querySelector('[data-outcome-task="first"]'));
assert(node(modal).querySelector('.task-communication').textContent.includes('execution exit is not yet confirmed'));
state.jobs[0].execution_unsettled=false;
await ui.click(el.querySelector('[data-outcome-task="first"]'));
assert(node(modal).querySelector('.task-communication').textContent.includes('Execution has now exited'));
ui.open('capture');el=node(modal);
await ui.click(el.querySelector('[data-outcome-ask]'));assert(guide);assert(document.querySelector('#chat-input').value.includes('capture'));
await ui.click(el.querySelector('[data-outcome-chat]'));el=node(modal);
assert(!el.textContent.includes(o.owner));assert.equal(modalTitle,'A usable capture · conversation');
await ui.submit({id:'outcome-chat-form',dataset:{outcomeKey:'capture'}},{message:'Refine this capture arrangement.'});
assert.deepEqual(submitted,{path:'/api/projects/fixture/chat',data:{component:'designing',outcome_key:'capture',message:'Refine this capture arrangement.'}});
o.references.push({kind:'artifact',target:'artifacts/capture/unsafe.svg',label:'<script>unsafe</script>'});
ui.open('capture');assert(!node(modal).querySelector('script'));assert(node(modal).textContent.includes('<script>unsafe</script>'));
el=node(ui.page());assert(el.querySelector('#outcome-tag'));assert(!el.textContent.includes('clear ownership'));
assert(!el.textContent.includes(o.owner));

// Owner workflow and amendment explanations never replace the assigned target.
o.workflow={revision:1,independent_work:'Software proceeds while the drawing is missing.',activities:[
  {key:'drawing',title:'Resolve <motor> dimensions',status:'blocked',depends_on:[],waiting_for:'Exact mounting drawing',references:[]},
  {key:'software',title:'Check session software',status:'complete',depends_on:[],waiting_for:'',references:[]}]};
o.amendment_proposals=[{id:'proposal-1',status:'pending',reason:'Tested options cannot meet the current goal.',
  base:{success_criteria:o.success_criteria,constraints:'Original limit'},
  proposed:{success_criteria:'A different proposed result.',constraints:'Revised limit'},
  alternatives:[{option:'Original arrangement',conclusion:'Recorded test failed the criterion.',references:[]}]}];
ui.open('capture');el=node(modal);
assert(el.querySelector('.outcome-target').textContent.includes(o.success_criteria));
assert(!el.querySelector('.outcome-target').textContent.includes('A different proposed result.'));
assert(el.querySelector('.outcome-workflow').textContent.includes('Exact mounting drawing'));
assert(el.querySelector('.outcome-workflow').textContent.includes('Check session software'));
assert(!el.querySelector('motor'));
assert(el.querySelector('.outcome-amendment').textContent.includes('Awaiting assigner review'));
assert(el.querySelector('.outcome-amendment').textContent.includes('Original limit'));
const previousSubmission=submitted;
await ui.click(el.querySelector('[data-goal-review]'));
assert(document.querySelector('#chat-input').value.includes('proposal-1'));
assert.equal(submitted,previousSubmission,'Opening amendment discussion must not submit or approve anything');
o.amendment_proposals[0].assigner='human';o.amendment_proposals[0].expected_scope_revision=3;
ui.open('capture');el=node(modal);
const goalForm=el.querySelector('.goal-amendment-form');assert(goalForm);
assert.equal(goalForm.querySelector('select').value,'');
assert.equal(submitted,previousSubmission,'Rendering a human amendment decision must not approve it');
await ui.submit(goalForm,{decision:'accept',reason:'I accept this exact proposal.'});
assert.deepEqual(submitted,{path:'/api/projects/fixture/actions',data:{action:'outcome.amendment.review',id:'proposal-1',expected_scope_revision:3,decision:'accept',reason:'I accept this exact proposal.'}});
delete o.workflow;delete o.amendment_proposals;

// Exercise the shipped app's actual route/nav/page functions with inert helpers.
const app=source('app.js');
const extract=(name,next='function ')=>{const a=app.indexOf('function '+name+'(');assert(a>=0,name);const b=app.indexOf('\n'+next,a+10);return app.slice(a,b<0?undefined:b);};
const scope={projectRoute,projectNavigation,esc,icon:()=>'',reviewCount:()=>0,taskState:()=>({state:'idle',label:'Idle'}),
  state,names:{overview:'Workspace',outcomes:'Outcomes',coordination:'Next actions & work',framework:'Project framework',files:'Project files',costs:'Costs & purchases',sketchbook:'Sketchbook',decisions:'Your attention',resources:'Library & resources',activity:'Activity'},
  resourceTabs:['knowledge','methods','skills','inventory'],resourceTab:'knowledge',designTab:'evidence',route:'overview',documentRoute:null,externalRoute:null,
  outcomeUI:{overview:()=>'<p>Current results</p>',page:()=>'<p>Outcomes</p>',reviews:()=>''},frameworkUI:{page:()=>'<p>Framework</p>'},
  coordinationUI:{page:()=>'<p>Next work</p>'},executionUI:{panel:()=>'<p>Execution details</p>'},activityUI:{page:()=>'<p>Saved activity</p>'},
  filesUI:{page:()=>'<p>Project files</p>'},designUI:{page:t=>`<p>${t}</p>`},partsPage:()=>'<p>Parts, payments and deliveries</p>',resourcesPage:()=>'',decisions:()=>[],componentPage:()=>{throw Error('Discipline page should not be reached');}};
vm.createContext(scope);
for(const name of ['readRoute','navItem','renderPage'])vm.runInContext(extract(name),scope);
scope.attentionUI={instructions:()=>'<p>Review the exact proposal</p>',history:()=>''};
vm.runInContext(extract('decisionCard'),scope);
const amendmentCard=node(scope.decisionCard({id:'goal-card',goal_amendment_id:'proposal-1',outcome_key:'capture',status:'pending'}));
assert.equal(amendmentCard.querySelector('[data-outcome-open]').dataset.outcomeOpen,'capture');
assert(!amendmentCard.querySelector('.decision-fields'),'Goal amendments use their exact decision form');

const navStart=app.indexOf('<nav><button'),navEnd=app.indexOf('</nav>',navStart)+6;
const nav=node(vm.runInContext('`'+app.slice(navStart,navEnd)+'`',scope));
assert(nav.querySelector('[data-route="costs"]'));assert(nav.querySelector('[data-route="activity"]'));
assert(nav.querySelector('[data-route="resources/knowledge"]'));
assert(!nav.textContent.includes('DISCIPLINE VIEWS'));
for(const id of ['research','discovery','requirements','planning','designing','procuring','execution'])assert(!nav.querySelector(`[data-route="${id}"]`));
for(const [old,next] of [['research','outcomes'],['discovery','outcomes'],['requirements','framework'],['planning','coordination'],['designing','files'],['procuring','costs'],['execution','outcomes'],['designing/sketchbook','sketchbook'],['designing/methods','resources']]){
  scope.readRoute(old);assert.equal(scope.route,next);assert.doesNotThrow(()=>scope.renderPage());
}
scope.readRoute('document/DOC-1');assert.equal(scope.route,'files');assert.equal(scope.documentRoute,'DOC-1');
scope.readRoute('external/record-id');assert.equal(scope.route,'costs');assert.equal(scope.externalRoute,'record-id');
scope.readRoute('overview');assert(!scope.renderPage().includes('Execution details'));
scope.readRoute('coordination');assert(!scope.renderPage().includes('Execution details'));
scope.readRoute('activity');assert(scope.renderPage().includes('Execution details'));
scope.readRoute('files');assert(node(scope.renderPage()).querySelector('[data-route="sketchbook"]'));
// Costs/purchases uses the existing records and controls, without a discipline wrapper.
scope.filesUI.attachments=()=>'';scope.externalUI={page:()=>'<section>Payments and delivery records</section>',partCosts:()=>'<span>Not recorded</span>'};
scope.safeURL=v=>v;scope.disclosure=()=>'';scope.empty=(title,body)=>`<p>${title} ${body}</p>`;
scope.state.parts=[{id:'p1',name:'Existing camera',quantity:1,currency:'USD',unit_price:34.99,status:'purchased',url:'',specification:'Saved item'}];
vm.runInContext(extract('partsPage'),scope);scope.readRoute('costs');
const costs=node(scope.renderPage());assert(costs.textContent.includes('Existing camera'));
assert(costs.textContent.includes('Payments and delivery records'));assert(costs.querySelector('[data-part="p1"]'));
assert(!costs.querySelector('.component-intro,.manager-strip'));
console.log('PASS outcome substance, exact linked previews, escaped titles, operational history, unchanged direction routing, project navigation and legacy links');

if(process.env.FABSYNC_REVIEW_CHECK_URL){
  const base=process.env.FABSYNC_REVIEW_CHECK_URL;
  const bootstrap=await (await fetch(base+'/api/bootstrap')).json();
  const appReply=await fetch(base+'/app.js');assert(appReply.ok);
  const servedApp=await appReply.text();assert.equal(servedApp,app);
  // Check the real module graph, including relative imports, against the live
  // server's explicit static-file allowlist. A disk-only module test misses 404s.
  const visited=new Set();
  async function moduleGraph(path){
    if(visited.has(path))return;visited.add(path);
    const reply=await fetch(base+path);assert(reply.ok,`${path} must be served`);
    const body=await reply.text();
    for(const match of body.matchAll(/\bimport\s+(?:[^;]*?\sfrom\s+)?['"]([^'"]+)['"]/g)){
      const url=new URL(match[1],base+path);if(url.origin===base)await moduleGraph(url.pathname);
    }
  }
  await moduleGraph('/app.js');console.log('PASS live static module graph:',visited.size,'modules');
  for(const p of bootstrap.projects.filter(p=>p.available)){
    const live=await (await fetch(base+'/api/projects/'+p.slug)).json();
    const files=await (await fetch(base+'/api/projects/'+p.slug+'/artifacts')).json();
    const liveUI=createOutcomeUI({...h,state:()=>live,artifacts:()=>files});
    assert.doesNotThrow(()=>liveUI.page());
    for(const o of live.outcome_views){liveUI.open(o.key);const el=node(modal);assert(el.querySelector('.outcome-current'));assert(!el.querySelector('.outcome-meta').textContent.includes(o.owner));}
    console.log('PASS read-only live outcome rendering:',p.slug,live.outcome_views.length,'outcomes');
  }
}
