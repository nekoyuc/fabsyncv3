import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';

const {JSDOM}=createRequire(import.meta.url)(process.env.FABSYNC_DOM_MODULE||'jsdom');
const dom=new JSDOM('<button id="origin">Open outcome</button><dialog id="modal"></dialog>',{url:'http://fixture.invalid/'});
globalThis.window=dom.window;globalThis.document=window.document;globalThis.sessionStorage=window.sessionStorage;
const root=new URL('../src/fab_sync/web/static/',import.meta.url);
const source=name=>readFileSync(new URL(name,root),'utf8'),app=source('app.js');
const {createOutcomeUI}=await import('data:text/javascript;base64,'+Buffer.from(source('outcomes.js')).toString('base64'));
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const refs=[{kind:'artifact',target:'FILE-1192',label:'FILE-1192'}];
const outcome={key:'physical-booth',title:'Freestanding booth hardware',owner:'Physical booth owner',
  status:'review',live_tasks:[],goal_ids:[],requirement_ids:[],references:[],uncertainties:[],
  assessments:[],success_criteria:'A freestanding booth.',exists:'Printed parts reviewed.',scope_revision:1,
  completion_review:{label:'Review complete',owner:'Orchestrator',source_job_id:'finished',job_id:'review',references:[]}};
const state={slug:'fixture',framework:{revision:1,content:{goals:[]}},requirements:[],decisions:[],
  outcome_views:[outcome],jobs:[{id:'finished',outcome_key:outcome.key,channel:'owner',status:'complete',
    headline:'Completed hardware task',summary:'Saved findings.',prompt:'Assess the hardware.',completion_result:{references:refs}},
    {id:'review',channel:'orchestrator',status:'complete',headline:'Checkpoint review',review_for:'finished'}]};
const artifacts=['report','nested','slow','missing'].map((name,i)=>({path:`artifacts/${name}.md`,name:`${name}.md`,type:'md',
  title:name==='report'?'FILE-1192':name,file_key:`FILE-${1192+i}`,size:100}));
const dialog=document.querySelector('#modal');
dialog.showModal=()=>dialog.setAttribute('open','');dialog.close=()=>dialog.removeAttribute('open');
let releaseSlow,missing=true,lookups=0;
const referenceLinks=(rows=[])=>rows.map(ref=>`<button data-context-ref="${esc(JSON.stringify(ref))}">${esc(ref.label||ref.target)}</button>`).join('');
const context=vm.createContext({window,document,FormData:window.FormData,createOutcomeUI,state,artifacts,
  $:selector=>document.querySelector(selector),esc,richText:v=>`<p>${esc(v)}</p>`,referenceLinks,
  timestamp:v=>v,icon:()=>'',disposePreview:null,contextTrail:[],contextSequence:0,contextOrigin:null,
  expandedSections:new Set(),requirementDrafts:new Map(),rememberDisclosures:()=>{},
  readableFileKey:/^(?:DOC|IMG|MODEL|FILE)-[0-9]{3,}(?:@[1-9][0-9]*)?$/i,
  fileReference:ref=>ref,fileURL:path=>'/file/'+path,fileTitle:artifact=>artifact.title,
  recordCurrencyNotice:()=>'',artifactDates:()=>'',disclosure:()=>'',relatedVisuals:()=>'',
  contextRelated:()=>[],projectScope:path=>({kind:'project',path}),renderMarkdown:body=>`<p>${esc(body)}</p>`,
  filesUI:{provenance:()=>''},designUI:{artifactContext:()=>''},
  api:async path=>{
    assert.equal(path,'/api/projects/fixture/file-references/FILE-1192');lookups++;
    return {kind:'artifact',target:'artifacts/report.md',file_key:'FILE-1192'};
  },
  serverFetch:async url=>{
    if(url.endsWith('/slow.md'))return new Promise(resolve=>{releaseSlow=()=>resolve({ok:true,text:async()=>'Late preview'});});
    if(url.endsWith('/missing.md')&&missing)return {ok:false};
    return {ok:true,text:async()=>url.endsWith('/report.md')?'Original report':'Nested report'};
  },
  refresh:()=>{},render:()=>{},formModal:()=>{},toast:()=>{},openChat:()=>{}});

// Exercise the shipped history, popup renderers and application wiring together.
for(const name of ['modal','closeModal','saveContextPosition','contextShell','renderContextDocument','openContext']){
  const pattern=new RegExp('^(?:async )?function '+name+'\\(','m'),match=pattern.exec(app);
  assert(match,`Find the shipped ${name}`);
  const start=match.index,next=/\n(?:async )?function /.exec(app.slice(start+match[0].length));
  assert(next,`Find the end of ${name}`);
  vm.runInContext(app.slice(start,start+match[0].length+next.index),context);
}
const wiring=app.split('\n').find(line=>line.startsWith('const outcomeUI=createOutcomeUI('));
assert(wiring,'Exercise the actual outcome popup integration');
vm.runInContext(wiring+'\nglobalThis.ui=outcomeUI;',context);
for(const action of ['context-back','retry-context']){
  const line=app.split('\n').find(line=>line.trim().startsWith(`case '${action}':`));
  assert(line);
  vm.runInContext(`async function ${action==='context-back'?'back':'retry'}(){${line.slice(line.indexOf(':')+1).replace(/break;\s*$/,'')}}`,context);
}
async function click(selector){
  const el=dialog.querySelector(selector);assert(el,`Find ${selector}`);
  if(await context.ui.click(el))return;
  if(el.dataset.contextRef)return context.openContext(JSON.parse(el.dataset.contextRef));
  if(el.dataset.action==='context-back')return context.back();
  throw new Error('Unexpected test control');
}
const title=()=>dialog.getAttribute('aria-label'),back=()=>dialog.querySelector('[data-action="context-back"]');

document.querySelector('#origin').focus();
await context.ui.open(outcome.key);
assert.equal(title(),outcome.title,dialog.textContent);assert(back().disabled);assert(dialog.classList.contains('outcome-modal'));
dialog.scrollTop=120;
await click('[data-outcome-task="finished"]');
assert.equal(title(),'Completed hardware task');assert(!back().disabled);dialog.scrollTop=230;
await click('[data-context-ref]');
assert.equal(title(),'FILE-1192');assert.equal(lookups,1);assert(!back().disabled);
assert(dialog.textContent.includes('Original report'));dialog.scrollTop=340;
await context.openContext({kind:'artifact',target:'artifacts/nested.md'});
assert.equal(title(),'nested');
await click('[data-action="context-back"]');
assert.equal(title(),'FILE-1192');assert.equal(dialog.scrollTop,340,'Nested file returns to its original file position');
await click('[data-action="context-back"]');
assert.equal(title(),'Completed hardware task');assert.equal(dialog.scrollTop,230,'File returns to the completed task');
await click('[data-action="context-back"]');
assert.equal(title(),outcome.title);assert.equal(dialog.scrollTop,120,'Task returns to the outcome');assert(back().disabled);

await click('[data-outcome-task="review"]');assert.equal(title(),'Checkpoint review');dialog.scrollTop=80;
await click('[data-outcome-task="finished"]');assert.equal(title(),'Completed hardware task');
await context.back();assert.equal(title(),'Checkpoint review');assert.equal(dialog.scrollTop,80);
await context.back();assert.equal(title(),outcome.title);

await click('[data-outcome-task="finished"]');dialog.scrollTop=150;
await context.openContext({kind:'artifact',target:'artifacts/missing.md'});
assert.equal(title(),'Context unavailable');assert(!back().disabled);
missing=false;await context.retry();assert.equal(title(),'missing');
await context.back();assert.equal(title(),'Completed hardware task');assert.equal(dialog.scrollTop,150,'Retry does not add a history entry');
const pending=context.openContext({kind:'artifact',target:'artifacts/slow.md'});
assert.equal(title(),'Loading context');assert(releaseSlow);
await context.back();assert.equal(title(),'Completed hardware task');
releaseSlow();await pending;assert.equal(title(),'Completed hardware task','Late file response cannot overwrite a task restored by Back');
context.closeModal();assert.equal(document.activeElement.id,'origin');
await context.openContext({kind:'artifact',target:'artifacts/report.md'});
assert(back().disabled,'Closing the popup clears its navigation history');
context.closeModal();
console.log('PASS outcome → completed task → FILE-1192, nested files/tasks, scroll restoration, failed preview/retry, late response cancellation and close/reset.');
