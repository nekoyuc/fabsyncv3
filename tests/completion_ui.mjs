// Shipped outcome/coordination renderers retain the exact task and handoff identities.
import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {readFileSync} from 'node:fs';
const require=createRequire(import.meta.url);
const {JSDOM}=require(process.env.FABSYNC_DOM_MODULE||'jsdom');
const dom=new JSDOM('<!doctype html><body></body>',{url:'http://fixture.invalid/'});
globalThis.window=dom.window;globalThis.document=window.document;globalThis.sessionStorage=window.sessionStorage;
const root=new URL('../src/fab_sync/web/static/',import.meta.url);
const load=name=>import('data:text/javascript;base64,'+Buffer.from(readFileSync(new URL(name,root),'utf8')+'\n//# sourceURL=fabsync-'+name).toString('base64'));
const {createOutcomeUI}=await load('outcomes.js');
const {createCoordinationUI}=await load('coordination.js');
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const review={owner:'Orchestrator',status:'failed',label:'Checkpoint review needs attention',
  reason:'Assess the saved candidate before choosing another stage.',error:'Selected model is at capacity.',
  source_job_id:'saved-owner',job_id:'failed-review',references:[{kind:'artifact',
    target:'artifacts/webui/reports/saved-owner.json',label:'Completed task report'}]};
const outcome={key:'candidate',title:'A useful candidate',owner:'Candidate owner',status:'review',purpose:'Prepare the candidate.',
  exists:'A saved result exists.',changed:'A candidate is ready.',uncertainties:[],next_step:'Review the result.',
  success_criteria:'A useful candidate and its checks.',tags:[],goal_ids:[],requirement_ids:[],live_tasks:[],
  scope_revision:1,work_kind:'exploration',assessments:[],completion_review:review};
const state={slug:'fixture',framework:{revision:1,content:{goals:[]}},outcomes:{candidate:outcome},outcome_views:[outcome],
  requirements:[],jobs:[{id:"saved-owner",outcome_key:"candidate",component:"designing",status:"complete",headline:"Saved candidate assessment",summary:"The bounded assessment is finished.",prompt:"Prepare the candidate."}],decisions:[],coordination_plan:{revision:1,at:'2026-01-01T00:00:00Z',summary:'Review the candidate.',
  prerequisites:[],workstreams:[{key:'candidate',status:'complete',title:'A useful candidate',component:'designing',
    prerequisite_keys:[],reason:'Prepare a candidate.',next_step:'Review the candidate.'}]}};
let modal='';
const h={state:()=>state,esc,richText:v=>`<p>${esc(v)}</p>`,icon:()=>'',timestamp:v=>v,
  referenceLinks:refs=>refs.map(r=>`<a href="${esc(r.target)}">${esc(r.label)}</a>`).join(''),
  modal:(_title,body)=>{modal=body;}};
const node=html=>{const el=document.createElement('div');el.innerHTML=html;return el;};
const ui=createOutcomeUI(h),coordination=createCoordinationUI(h);
let el=node(ui.card(outcome));
assert.equal(el.querySelector('.outcome-card').dataset.outcomeStatus,'review');
assert(el.textContent.includes('Next owner: Orchestrator'));
assert(el.textContent.includes('Selected model is at capacity.'));
assert.equal(el.querySelector('[data-outcome-task="saved-owner"]').textContent,'View completed task');
assert.equal(el.querySelector('[data-outcome-task="failed-review"]').textContent,'View review task');
assert(el.querySelector('[data-continue-task="failed-review"]'));
assert.equal(el.querySelector('a').getAttribute('href'),'artifacts/webui/reports/saved-owner.json');
assert.equal(el.querySelectorAll('textarea,form').length,0);
ui.open('candidate');assert(node(modal).textContent.includes('Next owner: Orchestrator'));
await ui.click(el.querySelector('[data-outcome-task="saved-owner"]'));assert(node(modal).textContent.includes('The bounded assessment is finished.'));assert(!node(modal).querySelector('textarea'));
el=node(ui.page());assert(el.querySelector('option[value="review"]'));
el=node(coordination.page());
assert.equal(el.querySelector('[data-workstream-status]').dataset.workstreamStatus,'review');
assert(el.textContent.includes('Next owner: Orchestrator'));
assert(el.querySelector('option[value="review"]'));
review.status='queued';review.error='';review.label='Review queued';
el=node(ui.card(outcome));assert(el.textContent.includes('Review queued'));
assert.equal(el.querySelectorAll('[data-continue-task]').length,0);
review.status='cancelled';review.error='Cancelled by the human project stop.';
el=node(ui.card(outcome));assert(el.querySelector('[data-continue-task="failed-review"]'));assert.equal(el.querySelectorAll('[data-outcome-action="retry"]').length,0);
review.status='pending';review.job_id=null;review.error='The outcome scope changed.';
el=node(ui.card(outcome));assert(el.querySelector('[data-outcome-reassess="saved-owner"]'));
delete outcome.completion_review;outcome.status='complete';
el=node(ui.card(outcome));assert.equal(el.querySelectorAll('.outcome-handoff').length,0);
assert(el.textContent.includes('Reported complete'));
console.log('PASS completion ownership, exact result/review links, filters, recovery and routine completion');
