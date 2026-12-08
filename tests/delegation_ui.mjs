import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {readFileSync} from 'node:fs';
const require=createRequire(import.meta.url),{JSDOM}=require(process.env.FABSYNC_DOM_MODULE||'jsdom');
const dom=new JSDOM('<!doctype html><body></body>');
const source=readFileSync(new URL('../src/fab_sync/web/static/execution.js',import.meta.url),'utf8');
const {createExecutionUI}=await import('data:text/javascript;base64,'+Buffer.from(source).toString('base64'));
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const state={slug:'fixture',jobs:[],outcome_views:[{key:'light',title:'Lighting result'},{key:'mechanics',title:'Mechanical result'}],
  work_pool:{limit:6,project_limit:3,running:[{id:'owner',project_slug:'fixture',owner_label:'Lighting owner',status:'running',
    owner_acceptance:{state:'accepted',summary:'Own the full <lighting> result.'}}],queued:[]},
  delegation_status:{ready_unassigned:['mechanics'],plan:{revision:1,rationale:'Independent coherent results.',quality:'Evidence against criteria.',
    cost:'Reduce coordination.',elapsed_time:'Start parts preparation early.',decisions:{mechanics:{reason:'A specific resource conflict.',wake_on:'The fixture becomes free.'}},
    capabilities:{capture:{provider:'light',consumers:['mechanics'],contract:'Pinned finalized-file contract.'}},
    dependencies:{one:{consumer:'mechanics',provider:'light',activity:'integrate',required_output:'Agreed interface',acceptance:'Consumer can implement the contract.',status:'open'},
      old:{consumer:'mechanics',provider:'light',status:'superseded',required_output:'obsolete input'}}}},
  delivery_metrics:{owner_elapsed_seconds:120,coordination_elapsed_seconds:60,central_checkpoints:1,local_continuations:2,measurement_limits:'Unknown cost remains unknown.'}};
const ui=createExecutionUI({state:()=>state,esc});
const node=dom.window.document.createElement('div');node.innerHTML=ui.panel();
assert(node.textContent.includes('Owner accepted the assignment'));assert(node.textContent.includes('Own the full <lighting> result.'));
assert(!node.querySelector('lighting'));assert(!node.querySelector('details').open);
assert(node.textContent.includes('Mechanical result'));assert(node.textContent.includes('specific resource conflict'));
assert(node.textContent.includes('finalized-file contract'));assert(node.textContent.includes('Agreed interface'));
assert(!node.textContent.includes('obsolete input'));assert(node.textContent.includes('2.0 owner minutes'));
assert(node.textContent.includes('Unknown cost remains unknown'));
console.log('PASS delegation visibility, owner acceptance, exact activity inputs, serialization reasons, escaped text and honest metrics. DOM verification.');
