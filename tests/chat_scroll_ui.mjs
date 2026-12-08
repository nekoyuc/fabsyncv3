import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';

const require=createRequire(import.meta.url),{JSDOM}=require(process.env.FABSYNC_DOM_MODULE||'jsdom');
const dom=new JSDOM('<!doctype html><body><main></main><dialog id="modal"></dialog></body>',{url:'http://fixture.invalid/'});
globalThis.window=dom.window;globalThis.document=window.document;globalThis.sessionStorage=window.sessionStorage;
const root=new URL('../src/fab_sync/web/static/',import.meta.url);
const source=name=>readFileSync(new URL(name,root),'utf8');
const app=source('app.js');
const state={slug:'fixture',chats:{guide:[],orchestrator:[]},components:{},outcome_views:[],jobs:[]};
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const context=vm.createContext({state,chatChannel:'guide',$:s=>document.querySelector(s),
  names:{},activeJob:()=>null,paused:()=>false,taskState:()=>({state:'idle',label:'Idle'}),
  icon:()=>'',themeArtwork:()=>'',chatJobs:()=>[],drafts:new Map(),agentAvailable:true,
  guideQueueAvailable:true,chatSendBlocked:()=>false});
const chatStart=app.indexOf('function renderChat()');
vm.runInContext(app.slice(chatStart,app.indexOf('\nfunction ',chatStart+10)),context);
const captureStart=app.indexOf('  const chatKey =');
const capture=app.slice(captureStart,app.indexOf("  $('#app').innerHTML",captureStart));
const restore=app.split('\n').find(line=>line.includes('scrollTop = chatBottom'));
assert(captureStart>=0&&restore,'Exercise the shipped scroll capture and restoration');
vm.runInContext(`function refreshChat(){${capture}
  renderMessages();
  ${restore}
}`,context);
// JSDOM has no layout; model a long transcript's scroll geometry explicitly.
let transcriptHeight=2400;
context.renderMessages=()=>{
  document.querySelector('main').innerHTML=context.renderChat();
  Object.defineProperties(document.querySelector('.messages'),{
    scrollHeight:{value:transcriptHeight},clientHeight:{value:400}});
};
context.esc=esc;
const messages=()=>document.querySelector('.messages');
context.refreshChat();
assert.equal(messages().dataset.chatKey,'fixture:guide');
assert.equal(messages().scrollTop,2400,'Initial conversation opens at latest message');
messages().scrollTop=120;
context.refreshChat();
assert.equal(messages().scrollTop,120,'Refreshing the same chat preserves reading position');
context.chatChannel='orchestrator';context.refreshChat();
assert.equal(messages().scrollTop,2400,'Switching recipients opens at latest message');
messages().scrollTop=75;
context.chatChannel='guide';context.refreshChat();
assert.equal(messages().scrollTop,2400,'Switching back also opens at latest message');
messages().scrollTop=1950;
transcriptHeight=3100;
context.refreshChat();
assert.equal(messages().scrollTop,3100,'A reader near the bottom follows new replies');
transcriptHeight=2400;
messages().scrollTop=100;
state.slug='another-project';context.refreshChat();
assert.equal(messages().scrollTop,2400,'A different project has its own conversation');

const {createOutcomeUI}=await import('data:text/javascript;base64,'+Buffer.from(source('outcomes.js')).toString('base64'));
state.outcome_views=[{key:'one',title:'First owner',component:'designing'},{key:'two',title:'Second owner',component:'designing'}];
state.chats.designing=state.outcome_views.map(o=>({outcome_key:o.key,role:'human',at:'2026-10-29T12:00:00Z',text:o.title}));
// Use the actual app hook so returning from an owner's modal is also covered.
const callback=app.match(/conversationOpened:(\(\)=>[^\n]+?)\}\);/)[1];
const conversationOpened=vm.runInContext(callback,context);
const dialog=document.querySelector('#modal');
Object.defineProperty(dialog,'scrollHeight',{get:()=>dialog.querySelectorAll('.message').length*400+500});
const ui=createOutcomeUI({state:()=>state,esc,richText:v=>`<p>${esc(v)}</p>`,timestamp:v=>v,
  conversationOpened,modal:(_,html)=>{dialog.innerHTML=html;dialog.scrollTop=0;}});
for(const key of ['one','two']){
  messages().dataset.chatKey='another-project:guide';messages().scrollTop=50;
  ui.conversation(key);
  assert(dialog.querySelector('.outcome-conversation'));
  assert.equal(dialog.scrollTop,dialog.scrollHeight,'Each owner conversation opens at its latest message');
  assert.equal(messages().dataset.chatKey,undefined,'Opening an owner changes the active conversation');
  context.refreshChat();
  assert.equal(messages().scrollTop,2400,'Returning from an owner opens the main chat at its latest message');
}
console.log('Chat scrolling: recipient/project switches, refresh, follow replies and owner conversations passed.');
