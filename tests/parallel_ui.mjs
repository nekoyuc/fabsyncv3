import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {readFileSync} from 'node:fs';
const require=createRequire(import.meta.url),{JSDOM}=require(process.env.FABSYNC_DOM_MODULE||'jsdom');
const dom=new JSDOM('<!doctype html><body></body>',{url:'http://fixture.invalid/'});
globalThis.document=dom.window.document;
const root=new URL('../src/fab_sync/web/static/',import.meta.url);
const load=name=>import('data:text/javascript;base64,'+Buffer.from(readFileSync(new URL(name,root),'utf8')).toString('base64'));
const {createExecutionUI}=await load('execution.js'),{createRequirementAmendmentUI}=await load('requirement_amendments.js');
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const state={slug:'fixture',execution_model:'outcomes',jobs:[],decisions:[],requirements:[{id:'R1',text:'Current scope',verification:'Current check',status:'accepted',content_token:'current-token',review_note:'Saved acceptance'}],
  requirement_amendments:{proposal:{id:'proposal',requirement_id:'R1',text:'Revised scope',verification:'Revised check',reason:'Explain the agreed result.',readiness:'ready',status:'pending',references:[],stale:false}},
  work_pool:{limit:6,project_limit:3,running:[{id:'parent',project_slug:'fixture',owner_label:'Capture owner',outcome_title:'Capture result',status:'running',model:'Owner model',subagents:[{id:'child-identity',agent_path:'/root/framing',status:'running',model:'Child model',purpose:'Check framing.'}]}],
    queued:[{id:'other',project_slug:'another-project',owner_label:'Lighting owner',status:'queued',queue_reason:'All shared work-session slots are occupied.'}]}};
let formHTML='',submitted=null,closed=false,refreshed=false;
const h={state:()=>state,esc,richText:v=>`<p>${esc(v)}</p>`,referenceLinks:()=>'',timestamp:v=>v,
  formModal:(_title,id,body)=>{formHTML=`<form id="${id}">${body}</form>`;},
  api:async(path,data)=>{submitted={path,data};},closeModal:()=>{closed=true;},refresh:async()=>{refreshed=true;},toast:()=>{}};
const node=html=>{const el=document.createElement('div');el.innerHTML=html;return el;};
const execution=createExecutionUI(h),amendment=createRequirementAmendmentUI(h);
let el=node(execution.panel());
assert(el.textContent.includes('1 running · 1 queued · 6 work sessions shared across projects · Up to 3 per project'));
assert(el.textContent.includes('Capture owner'));assert(el.textContent.includes('framing'));assert(el.textContent.includes('child-identity'));
assert(el.textContent.includes('another-project'));assert(el.textContent.includes('All shared work-session slots are occupied.'));
assert.equal(el.querySelectorAll('[data-outcome-task]').length,1);
el=node(amendment.panel());assert(!el.querySelector('button').disabled);
assert(amendment.click(el.querySelector('button')));let form=node(formHTML).querySelector('form');
assert.equal(form.elements.expected_content_token.value,'current-token');assert.equal(form.elements.text.value,'Revised scope');assert(form.elements.text.readOnly);
assert.equal(form.elements.mode.value,'needs_review');assert(form.querySelector('[data-amendment-acceptance]').hidden);
form.elements.mode.value='preserve_acceptance';amendment.change(form.elements.mode);
assert(!form.querySelector('[data-amendment-acceptance]').hidden);assert(form.elements.acceptance_note.required);assert(form.elements.acceptance_reference.required);
form.elements.mode.value='accept';amendment.change(form.elements.mode);assert(!form.elements.acceptance_note.required);
const data=Object.fromEntries([...form.elements].filter(x=>x.name).map(x=>[x.name,x.value]));
// Chromium exposes a named "id" control through form.id. Use the attribute.
Object.defineProperty(form,'id',{value:form.elements.namedItem('id')});
await amendment.submit(form,data);
assert.equal(submitted.path,'/api/projects/fixture/actions');assert.equal(submitted.data.amendment_id,'proposal');assert.equal(submitted.data.mode,'accept');assert.equal(submitted.data.expected_content_token,'current-token');assert(closed&&refreshed);
state.requirement_amendments.proposal.stale=true;assert(node(amendment.panel()).querySelector('button').disabled);
state.requirements[0].content_history=[{text:'Earlier <script>wording</script>',verification:'Old check',status:'accepted',reason:'An agreed update',amended_at:'today',amended_by:'Human',review_note:'Prior acceptance'}];
el=node(amendment.history(state.requirements[0]));assert(el.textContent.includes('Earlier <script>wording</script>'));assert(!el.querySelector('script'));assert(el.textContent.includes('Prior acceptance'));
console.log('PASS shared pool, child identities, queue reasons, exact amendment payload, acceptance controls, stale proposals and escaped history');
