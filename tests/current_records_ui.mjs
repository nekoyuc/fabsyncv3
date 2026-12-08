// Shipped UI behavior under a DOM: scoped replacement, current discovery and exact review.
import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';
const require=createRequire(import.meta.url),{JSDOM}=require(process.env.FABSYNC_DOM_MODULE||'jsdom');
const dom=new JSDOM('<!doctype html><body></body>',{url:'http://fixture.invalid/'}),document=dom.window.document;
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const app=readFileSync(new URL('../src/fab_sync/web/static/app.js',import.meta.url),'utf8');
const extract=(from,to)=>app.slice(app.indexOf(from),app.indexOf(to,app.indexOf(from)));
const artifact=(name,extra={})=>({path:`artifacts/${name}.md`,name:name+'.md',title:name,type:'md',role:'evidence',modified:1,...extra});
const rows=[artifact('old',{currency:'superseded'}),artifact('current'),artifact('partial',{currency:'partially_superseded'}),artifact('history',{role:'history'}),artifact('independent-child',{parent_report:'artifacts/old.md'})];
const state={slug:'fixture',name:'Fixture',methods:[],suggestions:[],parts:[],decisions:[],requirements:[],jobs:[],documents:{},requirement_amendments:{}};
let mutation;
const noop=()=>{},links=(refs)=>refs.map(r=>`<a data-target="${esc(r.target)}">${esc(r.label)}</a>`).join('');
const formModal=(title,id,body)=>{document.body.innerHTML=`<form id="${id}">${body}</form>`;};
const h={esc,icon:()=>'',api:noop,modal:noop,formModal,input:(label,name,value='')=>`<label>${esc(label)}<input name="${name}" value="${esc(value)}"></label>`,
 richText:esc,referenceLinks:links,openContext:noop,toast:noop,state:()=>state,artifacts:()=>rows,resources:()=>({}),records:()=>[],
 available:()=>true,collectionsAvailable:()=>true,render:noop,refresh:noop,loadResources:noop,closeModal:noop,
 reloadArtifacts:noop,mutate:async(action,payload)=>{mutation={action,payload};},fileURL:p=>'/file?path='+p,disclosure:()=>''};
const context=vm.createContext({document,sessionStorage:dom.window.sessionStorage,state,artifacts:rows,esc,crypto:globalThis.crypto,
 referenceLinks:links,fileTitle:a=>a.title,fileTitleHTML:a=>esc(a.title),referenceKindLabel:r=>r.kind,
 matchesFileQuery:(a,q,text)=>text.toLowerCase().includes(q),projectDocumentsAvailable:true,icon:()=>'',uploadLimits:{},h});
vm.runInContext(extract('function recordCurrencyNotice(', 'const activityUI=createActivityUI('),context);
const ui=vm.runInContext('createDesignUI(h)',context);
ui.change({dataset:{designFilter:'group'},value:'all'});
let holder=document.createElement('div');holder.innerHTML=ui.page();
assert(!holder.querySelector('.artifact-card .button[data-preview="artifacts/old.md"]'));
assert(!holder.querySelector('.artifact-card .button[data-preview="artifacts/history.md"]'));
assert(holder.querySelector('.artifact-card .button[data-preview="artifacts/current.md"]'));
assert(holder.querySelector('.artifact-card .button[data-preview="artifacts/partial.md"]'));assert(holder.querySelector('.artifact-card .button[data-preview="artifacts/independent-child.md"]'));
ui.change({dataset:{designFilter:'mode'},value:'all'});holder.innerHTML=ui.page();
assert(holder.querySelector('.artifact-card .button[data-preview="artifacts/old.md"]'));assert(holder.querySelector('.artifact-card .button[data-preview="artifacts/history.md"]'));
const info={currency:'partially_superseded',superseded_by:[{target:'artifacts/current.md',label:'Corrected study',scope:'Framing only',reason:'Closer front face <script>alert(1)</script>',applicable:true}]};
context.info=info;holder.innerHTML=vm.runInContext('recordCurrencyNotice(info)',context);
assert(holder.textContent.includes('Framing only'));assert(holder.textContent.includes('Closer front face'));
assert.equal(holder.querySelectorAll('script').length,0);assert.equal(holder.querySelector('a').dataset.target,'artifacts/current.md');
const editButton=document.createElement('button');editButton.dataset.editArtifact='artifacts/current.md';await ui.click(editButton);
const addButton=document.createElement('button');addButton.dataset.designAction='add-relationship';await ui.click(addButton);
const form=document.querySelector('form'),rel=form.querySelector('[name="relation"]');rel.value='supersedes';ui.change(rel);
assert(!form.querySelector('[data-supersession-fields]').hidden);assert(form.querySelector('[name="scope"]').required);
const ref=form.querySelector('[name="reference"]');ref.value=[...ref.options].find(o=>o.value&&JSON.parse(o.value).target==='artifacts/old.md').value;
form.querySelector('[name="scope"]').value='Whole-object framing inference';form.querySelector('[name="supersession_reason"]').value='Corrected perspective.';
await ui.submit(form,Object.fromEntries(new dom.window.FormData(form)));
assert.equal(mutation.payload.relationships[0].relation,'supersedes');assert.equal(mutation.payload.relationships[0].whole_artifact,false);
assert.equal(mutation.payload.relationships[0].scope,'Whole-object framing inference');
vm.runInContext(extract('function createFilesUI()', 'const learningUI=createLearningUI('),context);
const files=vm.runInContext('createFilesUI()',context);holder.innerHTML=files.page();
assert(!holder.querySelector('[data-preview="artifacts/old.md"]'));assert(holder.querySelector('[data-preview="artifacts/current.md"]'));assert(holder.querySelector('[data-preview="artifacts/independent-child.md"]'));
const source=readFileSync(new URL('../src/fab_sync/web/static/requirement_amendments.js',import.meta.url),'utf8');
const {createRequirementAmendmentUI}=await import('data:text/javascript;base64,'+Buffer.from(source).toString('base64'));
state.requirements=[{id:'r1',text:'Current canonical wording',verification:'Exact current check',status:'accepted',content_token:'exact-base'}];
state.requirement_amendments.p1={id:'p1',requirement_id:'r1',text:'Reviewed corrected wording',verification:'Reviewed check',reason:'Accepted direction correction',readiness:'ready',status:'pending',references:[]};
const amendment=createRequirementAmendmentUI({...h,timestamp:v=>v,api:async(path,payload)=>{mutation={path,payload};}});
amendment.click({dataset:{requirementAmend:'r1',amendmentId:'p1'}});
let review=document.querySelector('form');assert(review.querySelector('[name="text"]').readOnly);assert(review.textContent.includes('Current canonical wording'));
assert(review.querySelector('[name="mode"] option[value="accept"]'));assert(review.querySelector('[data-requirement-dismiss]'));
review.querySelector('[name="mode"]').value='accept';await amendment.submit(review,Object.fromEntries(new dom.window.FormData(review)));
assert.equal(mutation.payload.action,'requirement.amend');assert.equal(mutation.payload.amendment_id,'p1');assert.equal(mutation.payload.expected_content_token,'exact-base');
assert.equal(mutation.payload.text,'Reviewed corrected wording');
context.attentionUI={instructions:()=>'',history:()=>''};state.decisions=[{id:'decision',requirement_amendment_id:'p1'}];
vm.runInContext(extract('function decisionCard(d)', 'function decisions()'),context);
holder.innerHTML=vm.runInContext('decisionCard(state.decisions[0])',context);
assert(holder.querySelector('[data-amendment-id="p1"]'));assert.equal(holder.querySelectorAll('textarea,.decision-fields').length,0);
console.log('PASS current/history discovery, scoped replacement controls and payload, escaped incoming correction, exact canonical review and attention routing. DOM checks; no visual browser verification.');
