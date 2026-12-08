import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {readFileSync} from 'node:fs';
const require=createRequire(import.meta.url),{JSDOM}=require(process.env.FABSYNC_DOM_MODULE||'jsdom');
const dom=new JSDOM('<!doctype html><body></body>');
globalThis.window=dom.window;globalThis.document=window.document;
const root=new URL('../src/fab_sync/web/static/',import.meta.url);
const load=name=>import('data:text/javascript;base64,'+Buffer.from(readFileSync(new URL(name,root),'utf8')).toString('base64'));
const {createExecutionUI}=await load('execution.js'),{createOutcomeUI}=await load('outcomes.js');
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const job={id:'same-task',component:'designing',outcome_key:'alpha',owner_label:'Original owner',status:'queued',
  project_slug:'fixture',prompt:'Complete unchanged authorized work.',runtime_wait:{state:'backoff',retry_at:'2026-10-31T05:00:00Z'},
  queue_reason:'Another runtime holds the owner session. <Untrusted metadata>',
  communication_receipt:{state:'runtime_wait'}};
const state={slug:'fixture',jobs:[job],work_pool:{limit:6,project_limit:3,running:[],queued:[job]}};
let modal='';
const h={state:()=>state,esc,richText:v=>`<p>${esc(v)}</p>`,timestamp:v=>'LOCAL '+v,
  modal:(_title,body)=>{modal=body;}};
const node=html=>{const el=document.createElement('div');el.innerHTML=html;return el;};
let el=node(createExecutionUI(h).panel());
assert(el.textContent.includes('Waiting for session access'));
assert(el.textContent.includes('0 running'));
assert(!el.querySelector('untrusted'));
assert.equal(el.querySelector('[data-outcome-task]').dataset.outcomeTask,'same-task');
const ui=createOutcomeUI(h);
await ui.click(el.querySelector('[data-outcome-task]'));
el=node(modal);
assert(el.textContent.includes('No model turn has started'));
assert(el.textContent.includes('remaining effort are preserved'));
assert(el.textContent.includes('LOCAL 2026-10-31T05:00:00Z'));
assert(!el.querySelector('[data-continue-task]'));
job.runtime_wait.state='attention';job.runtime_wait.retry_at=null;
await ui.click(node('<button data-outcome-task="same-task"></button>').firstChild);
el=node(modal);
assert.equal(el.querySelector('[data-continue-task]').dataset.continueTask,'same-task');
assert.equal(el.querySelector('[data-continue-task]').textContent,'Retry session access');
assert(el.textContent.includes('Automatic retries are paused'));
job.runtime_wait.observation={status:'idle',source:'Supported status <untrusted>',observed_at:new Date().toISOString(),
  turn_tracking:'outside_recorded_application_execution'};
await ui.click(node('<button data-outcome-task="same-task"></button>').firstChild);
el=node(modal);assert(el.textContent.includes('Reported session status'));
assert(el.textContent.includes('Holder identity and writer release remain unverified'));
assert(el.textContent.includes('outside recorded application execution'));
assert(!el.querySelector('untrusted'));
job.runtime_wait.observation.observed_at='2000-01-01T00:00:00Z';
await ui.click(node('<button data-outcome-task="same-task"></button>').firstChild);
assert(node(modal).textContent.includes('Historical session observation'));
const later={id:'later-task',component:'orchestrator',status:'queued',prompt:'Assess the saved input.',
  blocked_by_task_id:'same-task',queue_reason:'Waiting behind task same-task for this owner’s session access.'};
state.jobs.push(later);state.work_pool.queued.push(later);
await ui.click(node('<button data-outcome-task="later-task"></button>').firstChild);
el=node(modal);assert(el.textContent.includes('Waiting behind an earlier assignment'));
assert.equal(el.querySelector('[data-outcome-task]').dataset.outcomeTask,'same-task');
assert(el.textContent.includes('Waiting behind task same-task'));
job.status='complete';job.runtime_wait.state='resolved';
await ui.click(node('<button data-outcome-task="same-task"></button>').firstChild);
assert(!node(modal).textContent.includes('Another runtime holds'));
assert(!node(modal).querySelector('[data-continue-task]'));
console.log('PASS runtime wait label, escaped metadata, local retry time, same-job retry control and resolved-state rendering.');
