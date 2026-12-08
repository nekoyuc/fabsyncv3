import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {readFileSync} from 'node:fs';
const require=createRequire(import.meta.url),{JSDOM}=require(process.env.FABSYNC_DOM_MODULE||'jsdom');
const dom=new JSDOM('<!doctype html><body></body>',{url:'http://fixture.invalid/'});
globalThis.window=dom.window;globalThis.document=window.document;globalThis.NodeFilter=window.NodeFilter;
const root=new URL('../src/fab_sync/web/static/',import.meta.url);
const load=name=>import('data:text/javascript;base64,'+Buffer.from(readFileSync(new URL(name,root),'utf8')).toString('base64'));
const {createAttentionUI}=await load('attention.js'),{createOutcomeUI}=await load('outcomes.js');
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const node=html=>{const el=document.createElement('div');el.innerHTML=html;return el;};
let modal='',closed=false,refreshed=false,posts=[];
const action={id:'canonical-action',proposal_digest:'exact-digest',status:'proposed',stale:false,
  guards:{consumed_seconds:40},operation:{kind:'effort_grant',grant_mode:'additional',base_authorized_total_seconds:60,additional_seconds:120,authorized_total_seconds:180,revision_ceiling_seconds:180,
    stage:'Digital work only. No physical operation.',reason:'Saved <evidence> justifies this action.',references:[],clear_estimate_only:false},
  prior_approval:{response:{answer:'Approve the exact digital extension'},instruction:{detail:'The original approval conditions.'}}};
const receipt={id:action.id,applied_at:'2026-10-31T06:00:00Z',effective_remaining_seconds:140};
const state={slug:'fixture'};
const h={state:()=>state,esc,richText:v=>`<p>${esc(v)}</p>`,referenceLinks:()=>'',timestamp:v=>v,disclosure:()=>'',
  request:d=>({revision:1,state:'needs_input',timing:'now'}),
  modal:(_title,body)=>{modal=body;},closeModal:()=>{closed=true;},refresh:async()=>{refreshed=true;},toast:()=>{},
  api:async(url,data)=>{if(data){posts.push({url,data});return {receipt};}return action;}};
const ui=createAttentionUI(h),question={id:'question',headline:'Apply the approved extension',summary:'Review the saved operation.',
  administrative_action:action,references:[],options:[]};
let el=node(ui.instructions(question));
assert(el.textContent.includes('Sending a text response does not execute'));
assert(!el.querySelector('evidence'));
await ui.click(el.querySelector('[data-review-administrative]'));
assert.equal(posts.length,0);
el=node(modal);assert(el.textContent.includes('180 seconds'));assert(el.textContent.includes('40 seconds'));
assert(el.textContent.includes('The original approval conditions'));
assert(el.textContent.includes('60 + 120 = 180 seconds'));
assert(el.textContent.includes('140 seconds'));assert(el.textContent.includes('separate runtime limit'));
assert(!el.querySelector('evidence'));
await ui.click(el.querySelector('[data-apply-administrative]'));
assert.equal(posts.length,1);assert(posts[0].url.endsWith('/canonical-action/apply'));
assert.deepEqual(posts[0].data,{proposal_digest:'exact-digest',adopt_prior_approval:true});
assert(closed&&refreshed);
action.status='applied';action.receipt=receipt;action.current_readback={revision:2,authorized_total_seconds:180};
el=node(ui.instructions(question));assert(el.textContent.includes('Applied with verified receipt'));
await ui.click(el.querySelector('[data-review-administrative]'));
assert(!node(modal).querySelector('[data-apply-administrative]'));assert(node(modal).textContent.includes('Account revision 2'));
action.status='proposed';delete action.receipt;action.stale=true;
await ui.click(el.querySelector('[data-review-administrative]'));
assert(!node(modal).querySelector('[data-apply-administrative]'));assert(node(modal).textContent.includes('fresh proposal'));
delete question.administrative_action;
question.historical_administrative_actions=[{id:action.id,request_revision:1,status:'superseded',stale:false}];
el=node(ui.instructions(question));assert(el.textContent.includes('Previous actions'));
assert(!el.textContent.includes('Review and apply'));
action.status='superseded';action.stale=false;
await ui.click(el.querySelector('[data-review-administrative]'));
assert(!node(modal).querySelector('[data-apply-administrative]'));
el=node(ui.responseFields({id:'legacy',options:['Applied—read-back attached']}));
assert(el.textContent.includes('does not execute it or attach evidence'));

const outcome={key:'result',title:'Original result',owner:'Original owner',status:'deferred',purpose:'Deliver the goal.',
  exists:'The terminal result is received.',changed:'Environment-blocked evidence.',uncertainties:[],next_step:'Keep deferred.',
  success_criteria:'Original criteria.',tags:[],goal_ids:[],requirement_ids:[],live_tasks:[],scope_revision:1,work_kind:'exploration',assessments:[],
  references:[],record_assessment:{current:true,reason:'Use verified terminal evidence.',at:'today',action_id:'assessment-receipt'},
  owner_report:{exists:'Original queued report.',changed:'Awaiting return.',references:[]}};
Object.assign(state,{outcomes:{result:outcome},outcome_views:[outcome],framework:{revision:1,content:{goals:[]}},requirements:[],jobs:[],decisions:[]});
const outcomes=createOutcomeUI(h);outcomes.open('result');el=node(modal);
assert(el.querySelector('.outcome-current').textContent.includes('The terminal result is received.'));
assert(el.textContent.includes('Original owner report'));assert(el.textContent.includes('Original queued report.'));
assert.equal(el.querySelector('[data-review-administrative]').dataset.reviewAdministrative,'assessment-receipt');
assert(!el.querySelector('.outcome-current details').open);
console.log('PASS reviewed explicit application, pinned digest/prior approval, verified receipt/current read-back, stale refusal, reporting-only choices and retained owner provenance.');
