// DOM-level checks of the shipped review renderer and answer-draft code. No browser or agents.
import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {readFileSync} from 'node:fs';
import {fileURLToPath} from 'node:url';
import vm from 'node:vm';

const require=createRequire(import.meta.url);
const {JSDOM}=require(process.env.FABSYNC_DOM_MODULE||'jsdom');
const root=fileURLToPath(new URL('../',import.meta.url));
const staticRoot=root+'src/fab_sync/web/static/';
const dom=new JSDOM('<!doctype html><html><head></head><body></body></html>',{url:'http://fixture.invalid/'});
globalThis.window=dom.window;globalThis.document=window.document;globalThis.location=window.location;
globalThis.NodeFilter=window.NodeFilter;
globalThis.FormData=window.FormData;
window.markdownit=require(staticRoot+'vendor/markdown-it.min.js');
window.hljs=require(staticRoot+'vendor/highlight.min.js');
const module=name=>import('data:text/javascript;base64,'+Buffer.from(readFileSync(staticRoot+name,'utf8')).toString('base64'));
const {renderMarkdown}=await module('markdown.js');
const {createAttentionUI}=await module('attention.js');
const {createFrameworkUI}=await module('framework.js');
const {createOutcomeUI}=await module('outcomes.js');
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const richText=v=>renderMarkdown(v,{kind:'project',slug:'fixture'});
const state={slug:'fixture',jobs:[],decisions:[],outcomes:{},requirements:[],information_reviews:[],
  framework:{revision:0,content:{goals:[]},proposal:{token:'proposal@1:exact'}}};
const request=d=>({...{state:'needs_input',label:'Your input needed',revision:1,timing:'now',when:''},...d.request_view});
const app=readFileSync(staticRoot+'app.js','utf8');
const extract=(from,to)=>app.slice(app.indexOf(from),app.indexOf(to,app.indexOf(from)));
const context=vm.createContext({document,sessionStorage:window.sessionStorage,state,esc,richText,
  answerDrafts:{},answerDraftKey:'review-test',answerSaving:new Set(),answerErrors:new Map(),names:{orchestrator:'Orchestrator'},
  prettyDate:()=>'',paused:()=>false,icon:()=>'',coordinationUI:{request},
  fileReference:r=>r,fileTitle:r=>r.canonical_title||r.label,
  $:(selector,el=document)=>el.querySelector(selector)});
vm.runInContext(extract('function attentionLinks(', 'function referenceLinks('),context);
const framework=createFrameworkUI({state:()=>state,esc});
const h={state:()=>state,esc,richText,request,disclosure:()=>'',timestamp:v=>v,related:d=>d.related||[],
  uploadLimits:()=>({streaming:true,max_files:20,max_file_bytes:25*1024*1024,limit_label:'25 MB'}),
  referenceLinks:context.attentionLinks,attentionLinks:context.attentionLinks,
  instructionActions:context.instructionActions,reviewRequest:d=>framework.requestReview(d)};
const ui=createAttentionUI(h);context.attentionUI=ui;
vm.runInContext(extract('function rememberAnswers()', 'function reconcileAnswerDrafts('),context);
vm.runInContext(extract('function responseDeliveryLabel(', 'function clearSubmittedAnswers('),context);
vm.runInContext(extract('function decisionCard(d)', 'function decisions()'),context);
const start=app.indexOf('      rememberAnswers();\n      const slug=state.slug, drafts=');
const end=app.indexOf("      if(!answers.length)",start);
assert(start>0&&end>start);
vm.runInContext('function collectAnswers(){'+app.slice(start,end)+'return answers;}',context);
const node=html=>{const holder=document.createElement('div');holder.innerHTML=html;return holder;};
const question=(id,extra={})=>({id,component:'orchestrator',status:'pending',headline:'Choose the useful next step',
  summary:'Choose a direction for the next useful result.',detail:'',options:[],references:[],instruction_targets:[],...extra});
let checks=0;
function check(name,fn){fn();checks++;console.log('PASS '+name);}
async function checkAsync(name,fn){await fn();checks++;console.log('PASS '+name);}

check('A self-contained input has no required context disclosure, empty facts block or choice selector',()=>{
  const d=question('simple'),body=node(ui.instructions(d)+ui.responseFields(d));
  assert.equal(body.querySelectorAll('details,fieldset,select,.human-assignment').length,0);
  assert.equal(body.querySelectorAll('textarea').length,1);
  assert(!body.textContent.includes('Read the full context'));
  assert(!body.textContent.includes('When you can provide'));
});
check('Relevant explanation, comparisons, conditions and visuals remain inline',()=>{
  const d=question('compare',{detail:'### Compare the options\n\n| Choice | Consequence |\n| --- | --- |\n| Reuse | Lower cost |\n| Replace | More capacity |\n\n![Existing layout](artifacts/layout.svg)\n\nStop if the saved output is unavailable.'});
  const body=node(ui.instructions(d));
  assert(body.querySelector('.attention-explanation table'));
  assert(body.querySelector('.attention-explanation img'));
  assert(body.textContent.includes('Stop if the saved output is unavailable.'));
  assert(!body.querySelector('.attention-explanation').closest('details'));
});
check('Exact duplicate copy is suppressed while an additional qualification is preserved',()=>{
  const summary='Use the saved output.';
  assert(!node(ui.instructions(question('same',{summary,detail:'Use the **saved output**.'}))).querySelector('.attention-explanation'));
  assert(node(ui.instructions(question('different',{summary,detail:'Use the saved output only if the original session is available.'}))).querySelector('.attention-explanation'));
});
check('Known legacy app filler adds no context gate or repeated instruction',()=>{
  const d=question('legacy',{detail:'Provide an update when the completion criteria are met, or explain what prevents the action.',
    human_action:{completion:'Return the existing saved output or an unavailable report.'}});
  const body=node(ui.instructions(d));
  assert(!body.querySelector('.attention-explanation'));
  assert(body.textContent.includes('or an unavailable report.'));
  assert(d.detail.includes('Provide an update'),'Stored text is unchanged');
});
check('Timing and essential emphasis are optional and preserved when meaningful',()=>{
  const d=question('timed',{summary:'Provide saved results or an unavailable report.',
    attention_emphasis:[{field:'summary',text:'saved results'}],request_view:{timing:'next_access',when:'At your next access.'}});
  const body=node(ui.instructions(d));
  assert.equal(body.querySelectorAll('.attention-core').length,1);
  assert(body.textContent.includes('or an unavailable report.'));
  assert.equal((body.textContent.match(/At your next access\./g)||[]).length,1);
});
check('Direct instructions are optional, specifically named and retain their exact reference',()=>{
  const ref={kind:'document',target:'0123456789abcdef@3',file_key:'DOC-225',label:'Display the saved results',canonical_title:'Mac inspection instructions'};
  const body=node(ui.instructions(question('docs',{references:[ref],instruction_targets:[ref.target]})));
  const link=body.querySelector('[data-context-ref]');
  assert(link.textContent.includes('Display the saved results'));
  assert(link.textContent.includes('DOC-225'));
  assert.equal(JSON.parse(link.dataset.contextRef).target,ref.target);
  assert.equal(body.querySelectorAll('[data-context-ref]').length,1);
});
check('Document review is a specific primary action bound to the saved proposal',()=>{
  const d=question('approval',{review_target:{kind:'framework_proposal',token:'proposal@1:exact'},review_target_status:'current'});
  const body=node(ui.instructions(d));
  const button=body.querySelector('[data-framework-action="review-proposal"]');
  assert.equal(button.textContent,'Review proposed framework');
  assert.equal(button.dataset.frameworkToken,'proposal@1:exact');
  assert(button.classList.contains('primary'));
});
check('Preference choices are visible, groups are independent and blank cards stay out of partial submissions',()=>{
  const a=question('a',{action_type:'preference',options:['Reuse','Replace']}),b=question('b',{action_type:'input'});
  state.decisions=[a,b];document.body.innerHTML=context.decisionBatch(state.decisions);
  const first=document.querySelector('[data-decision-id="a"]');
  first.querySelector('[data-answer-choice][value="Reuse"]').checked=true;
  first.querySelector('textarea').value='Use the existing part if it fits.';
  context.rememberAnswers();
  const answers=JSON.parse(JSON.stringify(context.collectAnswers()));
  assert.deepEqual(answers,[{id:'a',revision:1,answer:'Reuse\n\nUse the existing part if it fits.'}]);
  assert(!document.querySelector('[data-decision-id="b"] fieldset'));
  const c=question('c',{action_type:'preference',options:['Reuse','Replace']});
  state.decisions=[a,c];document.body.innerHTML=context.decisionBatch(state.decisions);
  document.querySelector('[data-decision-id="c"] [value="Replace"]').checked=true;
  assert(document.querySelector('[data-decision-id="a"] [value="Reuse"]').checked);
  assert(document.querySelector('[data-decision-id="c"] [value="Replace"]').checked);
});
check('Draft choices survive rerendering, can be cleared and keep exact instruction revisions',()=>{
  context.answerDrafts={fixture:{a:{choice:'Reuse',answer:'Only with the existing mount.',revision:1}}};
  state.decisions=[question('a',{options:['Reuse','Replace']})];
  document.body.innerHTML=context.decisionBatch(state.decisions);
  assert(document.querySelector('[value="Reuse"]').checked);
  assert.equal(document.querySelector('textarea').value,'Only with the existing mount.');
  document.querySelector('[data-answer-choice][value=""]').checked=true;
  context.rememberAnswers();assert.equal(context.answerDrafts.fixture.a.choice,'');
  state.decisions[0].request_view={revision:2};
  assert.throws(()=>context.collectAnswers(),/Request instructions changed/);
  document.body.innerHTML=context.decisionBatch(state.decisions);
  assert(document.querySelector('.draft-conflict'));
  assert.equal(document.querySelector('.decision-fields').dataset.revision,'1');
});
check('Outdated approval targets disable every response control',()=>{
  const body=node(ui.responseFields(question('outdated',{options:['Agree','Revise'],review_target_status:'outdated'})));
  assert([...body.querySelectorAll('input,textarea')].every(el=>el.disabled));
});
check('Photo attachments use the exact saved version and display filenames as text',()=>{
  const fields=node(ui.responseFields(question('photo')));
  const picker=fields.querySelector('[data-answer-photos]');
  assert.equal(picker.type,'file');
  assert.equal(picker.multiple,true);
  const saved=ui.withPhotoLinks('Use the oak',[{file:{name:'Oak [front].png'},saved:{id:'0123456789abcdef',version:2}}],'fixture');
  assert(saved.startsWith('Use the oak\n\nAttached photos'));
  const link=node(richText(saved)).querySelector('a[data-context-ref]');
  assert.equal(link.textContent,'Oak [front].png');
  assert.deepEqual(JSON.parse(link.dataset.contextRef),{kind:'document',slug:'fixture',target:'0123456789abcdef@2'});
});
check('Backlinks and request history remain optional supporting material after the response',()=>{
  const d=question('history',{request_view:{revision:2},related:[{kind:'requirement',target:'r1',label:'Useful capture'}],
    instruction_history:[{revision:1,headline:'Earlier instructions',summary:'Send the old output.',detail:'',options:[]}],
    responses:[{revision:1,answer:'The old output is unavailable.',at:'2026-10-24'}]});
  state.decisions=[d];const body=node(context.decisionCard(d));
  assert(body.querySelector('.attention-provenance'));
  assert(body.querySelector('.attention-history'));
  assert(!body.querySelector('.attention-provenance').open);
  assert(!body.querySelector('.attention-history').open);
  assert([...body.querySelector('.decision-card').children].indexOf(body.querySelector('.decision-fields'))<
    [...body.querySelector('.decision-card').children].indexOf(body.querySelector('.attention-history')));
});
check('Information updates show their explanation without a response form or context gate',()=>{
  state.information_reviews=[{headline:'The sample exists',summary:'The sample is ready to inspect.',detail:'The physical behavior remains untested.',references:[],source:'Outcome owner'}];
  const outcomes=createOutcomeUI({state:()=>state,esc,richText,referenceLinks:()=>'',render:()=>{}});
  outcomes.click({dataset:{outcomeReview:'information'}});
  const body=node(outcomes.reviews(''));
  assert(body.textContent.includes('The physical behavior remains untested.'));
  assert.equal(body.querySelectorAll('form,textarea,details').length,0);
});
check('Raw HTML and option values remain inert',()=>{
  const body=node(ui.instructions(question('safe',{detail:'<script>bad()</script>'}))+ui.responseFields(question('safe',{options:['"><img src=x onerror=bad()>']})));
  assert.equal(body.querySelectorAll('script,img,[onerror]').length,0);
  assert(body.querySelector('input').value.includes('<img'));
});
vm.runInContext(extract('function documentPreviewFrame(', 'async function preview('),context);
check('PDF preview uses the native viewer while HTML and unknown types stay sandboxed',()=>{
  const url='/api/projects/fixture/file?document=0123456789abcdef&version=2';
  const pdf=node(context.documentPreviewFrame('pdf','Camera invoice',url)).querySelector('iframe');
  assert(!pdf.hasAttribute('sandbox'));assert.equal(pdf.getAttribute('src'),url);
  assert.equal(pdf.getAttribute('referrerpolicy'),'no-referrer');
  for(const type of ['html','unknown'])assert(node(context.documentPreviewFrame(type,'Saved content',url)).querySelector('iframe').hasAttribute('sandbox'));
});
check('Document frame titles and URLs cannot inject active HTML',()=>{
  const body=node(context.documentPreviewFrame('pdf','"><script>bad()</script>','/file?path=" onload="bad()'));
  assert.equal(body.querySelectorAll('script,[onload]').length,0);
  assert.equal(body.querySelectorAll('iframe').length,1);
});
const frameworkCalls=[];
context.modal=(title,html)=>{document.body.innerHTML=html;};
vm.runInContext(extract('function formModal(', 'function input('),context);
const fullContent={purpose:'Useful capture',scope:'A bounded capture workflow',priorities:'Useful output first',
  resources:'Budget unknown',checkpoint:'Review representative output',sources:[],
  goals:[{id:'g1',title:'Useful capture',outcome:'An inspectable capture',validation:'Review a representative output',requirement_ids:[]}]};
const reviewUI=createFrameworkUI({state:()=>state,esc,richText,icon:()=>'',referenceLinks:()=>'',timestamp:v=>v,
  available:()=>true,disclosure:()=>'',metrics:()=>'',modal:context.modal,formModal:context.formModal,
  mutate:async(kind,payload)=>frameworkCalls.push(payload),save:async(slug,payload)=>frameworkCalls.push(payload),
  closeModal:()=>{},toast:()=>{}});
await checkAsync('Proposal approval is one exact-version action with an explicit Save as draft alternative',async()=>{
  state.framework={revision:0,aligned_revision:null,content:{...fullContent,goals:[]},history:[],reviews:[],
    proposal:{content:fullContent,token:'exact-proposal',based_on_revision:0,reason:'Establish useful direction'}};
  await reviewUI.click({dataset:{frameworkAction:'review-proposal',frameworkToken:'exact-proposal'}});
  const approve=document.querySelector('[data-framework-action="approve-proposal"]');
  const draft=document.querySelector('[data-framework-action="adopt-proposal"]');
  assert.equal(approve.textContent,'Approve proposed framework');
  assert.equal(draft.textContent,'Save as draft');
  assert(approve.classList.contains('primary'));assert(!draft.classList.contains('primary'));
  frameworkCalls.length=0;await reviewUI.click(approve);
  assert.equal(frameworkCalls.length,1);assert.equal(frameworkCalls[0].operation,'approve-proposal');
  assert.equal(frameworkCalls[0].expected_proposal,'exact-proposal');
  frameworkCalls.length=0;await reviewUI.click(draft);
  assert.equal(frameworkCalls.length,1);assert.equal(frameworkCalls[0].operation,'adopt-proposal');
});
await checkAsync('A saved draft has a direct exact-content approval action and no team-alignment task',async()=>{
  state.framework={revision:1,aligned_revision:null,content:fullContent,content_hash:'exact-current-hash',
    proposal:null,history:[],reviews:[]};
  document.body.innerHTML=reviewUI.page();
  const approve=document.querySelector('[data-framework-action="approve"]');
  assert.equal(approve.textContent,'Approve framework');
  assert(!document.body.textContent.includes('Team alignment'));
  assert(!document.body.textContent.includes('Record alignment'));
  frameworkCalls.length=0;await reviewUI.click(approve);
  assert.equal(frameworkCalls[0].expected_content_hash,'exact-current-hash');
  assert.equal(frameworkCalls[0].operation,'approve');
});
await checkAsync('The editor supports Save draft and an explicit Save and approve without implicit approval on Enter',async()=>{
  await reviewUI.click({dataset:{frameworkAction:'edit'}});
  const form=document.querySelector('#framework-form');
  const approve=form.querySelector('[data-framework-save="approve"]');
  const draft=form.querySelector('.button-row button[type="submit"]');
  assert.equal(draft.textContent,'Save draft');assert.notEqual(draft,approve);
  assert.equal(approve.textContent,'Save & approve');
  const data=Object.fromEntries(new window.FormData(form));
  frameworkCalls.length=0;await reviewUI.submit(form,data);
  assert.equal(frameworkCalls[0].operation,'save');
  await reviewUI.submit(form,data,approve);
  assert.equal(frameworkCalls[1].operation,'save-and-approve');
});
check('Run controls explain initial review and keep Resume available for existing approved scope',()=>{
  context.connected=true;context.agentAvailable=true;context.projectRequests=new Map();
  state.project_status={state:'idle',label:'Not running',detail:'Saved work',can_start:true,can_resume:false};
  state.framework_baseline=null;state.jobs=[];
  vm.runInContext(extract('function renderProjectStatus()', 'async function controlProject('),context);
  document.body.innerHTML='<div id="project-status"></div>';
  context.renderProjectStatus();assert.equal(document.querySelector('.primary').textContent.trim(),'Review framework');
  state.framework.aligned_revision=state.framework.revision;context.renderProjectStatus();
  assert.equal(document.querySelector('.primary').dataset.action,'start-project');
  state.framework.revision=2;state.framework.aligned_revision=null;state.framework_baseline={revision:1};
  state.project_status={...state.project_status,state:'paused',can_resume:true};context.renderProjectStatus();
  assert.equal(document.querySelector('.primary').dataset.action,'resume-project');
});
if(process.env.FABSYNC_REVIEW_CHECK_URL) {
  const boot=await(await fetch(process.env.FABSYNC_REVIEW_CHECK_URL+'/api/bootstrap')).json();
  let reviewed=0;
  for(const p of boot.projects.filter(p=>p.available)) {
    const snapshot=await(await fetch(process.env.FABSYNC_REVIEW_CHECK_URL+'/api/projects/'+p.slug)).json();
    Object.assign(state,snapshot);
    for(const d of state.decisions.filter(d=>d.status==='pending')) {
      const body=node(context.decisionCard(d));
      assert(body.querySelector('.attention-lead'));
      assert(body.querySelector('textarea'));
      assert(!body.querySelector('select'));
      assert(!body.textContent.includes('Read the full context'));
      reviewed++;
    }
  }
  console.log(`PASS read-only rendering of ${reviewed} current requests from the live API; no submission or project action.`);
}
console.log(`${checks} attention UI checks passed. These are DOM tests, not visual browser verification.`);
dom.window.close();
