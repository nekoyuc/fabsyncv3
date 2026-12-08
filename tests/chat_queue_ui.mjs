import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createRequire} from 'node:module';
import vm from 'node:vm';
const {JSDOM}=createRequire(import.meta.url)(process.env.FABSYNC_DOM_MODULE||'jsdom');
const dom=new JSDOM('<body></body>');
const document=dom.window.document;
const app=readFileSync(new URL('../src/fab_sync/web/static/app.js',import.meta.url),'utf8');
const state={slug:'fixture',chats:{orchestrator:[],guide:[]},components:{},outcome_views:[],
  jobs:[{id:'active',component:'orchestrator',status:'running'}],guide_jobs:[]};
const drafts=new Map([['fixture:orchestrator','Next instruction']]);
const context=vm.createContext({state,document,chatChannel:'orchestrator',drafts,guideQueueAvailable:true,
  chatSends:new Set(),agentAvailable:true,maxAgentSessions:6,names:{},themeArtwork:()=>'',icon:()=>'',
  taskState:()=>({state:'running',label:'Working',detail:'Current task'}),timestamp:()=>'',disclosure:()=>'',
  richText:v=>v,esc:v=>String(v??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('"','&quot;'),
  chatJobs:c=>c==='guide'?state.guide_jobs:state.jobs,paused:()=>false,$:s=>document.querySelector(s),
  activeJob:c=>(c==='guide'?state.guide_jobs:state.jobs).find(j=>j.component===c&&['queued','running','stopping'].includes(j.status)),
  messageJob:(m,c)=>(c==='guide'?state.guide_jobs:state.jobs).find(j=>j.id===m.job_id),
  taskTitle:j=>j.component,taskOrigin:()=>({direction:'You → Orchestrator',label:'Human message'}),
  refresh:async()=>{},toast:()=>{},render:()=>{document.body.innerHTML=context.renderChat();}});
for(const name of ['chatSendBlocked','messageTitle','renderChat','sendChat']){
 const start=app.indexOf((name==='sendChat'?'async ':'')+'function '+name+'(');
 const next=app.indexOf('\nfunction ',start+10),asyncNext=app.indexOf('\nasync function ',start+10);
 const end=name==='sendChat'?app.indexOf("\ndocument.addEventListener('click'",start):Math.min(...[next,asyncNext].filter(n=>n>=0));
 vm.runInContext(app.slice(start,end),context);
}
context.render();
assert.equal(document.querySelector('.send-button').disabled,false,'Busy orchestrator accepts queued messages');
assert.equal(document.querySelector('.send-button').getAttribute('aria-label'),'Queue message');
assert.match(document.querySelector('#chat-input').placeholder,/queue/);
state.jobs.push({id:'queued',component:'orchestrator',status:'queued'});
state.chats.orchestrator.push({role:'human',job_id:'queued',text:'Saved instruction'});
context.render();assert.match(document.querySelector('.message-kind').textContent,/Queued/);
const keyboard=app.split('\n').find(line=>line.includes("e.key==='Enter'")&&line.includes("e.target.id==='chat-input'"));
let submitted=0;document.querySelector('#chat-form').requestSubmit=()=>submitted++;
context.e={key:'Enter',shiftKey:false,isComposing:false,target:document.querySelector('#chat-input'),preventDefault(){}};
vm.runInContext(keyboard,context);assert.equal(submitted,1,'Enter queues while busy');
context.e.shiftKey=true;vm.runInContext(keyboard,context);assert.equal(submitted,1,'Shift+Enter is a newline');
let release,calls=0;
context.api=()=>{calls++;return new Promise(resolve=>release=resolve);};
const sending=context.sendChat('Next instruction');
await context.sendChat('Next instruction');assert.equal(calls,1,'Only one submission per in-flight send');
assert(context.chatSendBlocked());
drafts.set('fixture:orchestrator','New draft typed during send');
document.querySelector('#chat-input').value='New draft typed during send';
release({job:{status:'queued'}});await sending;
assert.equal(document.querySelector('#chat-input').value,'New draft typed during send','A newer draft survives the earlier receipt');
context.api=async()=>{throw new Error('Offline');};
await assert.rejects(context.sendChat('New draft typed during send'),/Offline/);
assert.equal(drafts.get('fixture:orchestrator'),'New draft typed during send');
assert.equal(context.chatSends.size,0);
context.paused=()=>true;assert(context.chatSendBlocked());context.paused=()=>false;
context.agentAvailable=false;assert(context.chatSendBlocked());context.agentAvailable=true;
context.chatChannel='guide';state.guide_jobs.push({id:'guide-active',component:'guide',status:'running'});
context.render();assert.equal(document.querySelector('.send-button').disabled,false,'Guide queue enabled when advertised');
context.guideQueueAvailable=false;context.render();assert.equal(document.querySelector('.send-button').disabled,true,'Old servers retain their Guide restriction until activation');
console.log('Passed: busy composer and Enter queueing, queue labels, duplicate-submit protection, new/failed drafts, pause/unavailable guards and Guide compatibility.');
