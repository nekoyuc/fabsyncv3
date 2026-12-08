// Exercise the actual application functions with delayed and reordered requests.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
const source=fs.readFileSync(new URL('../../src/fab_sync/web/static/app.js',import.meta.url),'utf8');
const functions=source.slice(source.indexOf('async function loadProject('),source.indexOf('function renderIndicators()'));
const requests=[], pending=new Map(), elements=new Map();
let modalOpen=false,editing=false,renders=0,indicators=0;
function node(selector){if(!elements.has(selector))elements.set(selector,{textContent:'',hidden:true,inert:false,setAttribute(){},focus(){},open:false});if(selector==='#modal')elements.get(selector).open=modalOpen;return elements.get(selector);}
const full=slug=>({slug,version:1,jobs:[{id:'task',status:'running'}],guide_jobs:[],activity:[],result_views:[{id:'result',stale_reason:''}],sync:{epoch:'server',progress_revision:0,activity_cursor:0},work_pool:{running:1},project_status:{state:'running'}});
let update={version:1,sync:{epoch:'server',progress_revision:0,activity_cursor:0},catalog_revision:'cat',work_pool:{running:1}};
const context=vm.createContext({console,URL,Map,Set,Promise,
  document:{activeElement:{tagName:'BODY'},querySelector:()=>editing?{}:null},
  location:{href:'http://localhost/?project=alpha'},history:{replaceState(){}},localStorage:{setItem(){}},
  api:async path=>{requests.push(path);if(path.includes('/catalog'))return new Promise((resolve,reject)=>pending.set(path,{resolve,reject}));if(path.includes('/updates'))return structuredClone(update);return full(path.split('/').pop());},
  $:node,closeModal:()=>{modalOpen=false;},rememberDraft(){},reconcileAnswerDrafts(){},render:()=>{renders++;vm.runInContext('renderedVersion=state.version;resultViewRefreshPending=false;',context);},renderIndicators:()=>{indicators++;},
  discussionUI:{poll(){}},knowledgeUI:{poll(){}},activityUI:{refresh(){}},applyBootstrap(){},esc:x=>x,
});
vm.runInContext(`let state=null,artifacts=[],loadSequence=0,projectLoading=false,pollBusy=false,connected=true,renderedVersion=-1,route='files',resourceTab='knowledge',documentRoute=null,externalRoute=null;let catalogState={slug:null,revision:null};const catalogFlights=new Map();${functions}`,context);
const get=x=>vm.runInContext(x,context),run=x=>vm.runInContext(x,context);
const flush=async()=>{for(let n=0;n<10;n++)await Promise.resolve();};
const resolve=(path,value)=>{assert(pending.has(path),path);const item=pending.get(path);pending.delete(path);item.resolve(value);};
const file=slug=>({revision:'cat',files:[{path:slug+'-output.txt'}]});
await run('loadProject("alpha")');
assert.equal(get('state.slug'),'alpha');assert.equal(renders,1);assert.equal(get('projectLoading'),false);assert.equal(get('artifacts.length'),0);
await run('loadProject("beta")');
resolve('/api/projects/alpha/catalog',file('alpha'));await flush();assert.equal(get('artifacts.length'),0);
modalOpen=true;const priorRenders=renders;
resolve('/api/projects/beta/catalog',file('beta'));await flush();
assert.equal(get('artifacts[0].path'),'beta-output.txt');assert.equal(renders,priorRenders);assert.equal(get('catalogState.pendingRender'),true);
modalOpen=false;await run('refresh()');assert(renders>priorRenders);
const fullReads=requests.filter(p=>/^\/api\/projects\/[^/]+$/.test(p)).length;
update={...update,progress:[{channel:'jobs',id:'task',fields:{usage:{last:{totalTokens:17}},turn_usage:{turn:{last:{totalTokens:17}}}}}],activity:[{id:'activity-1',title:'Command completed'}],sync:{epoch:'server',progress_revision:1,activity_cursor:1},result_freshness:[{id:'result',stale_reason:'File changed'}]};
await run('refresh()');
assert.equal(requests.filter(p=>/^\/api\/projects\/[^/]+$/.test(p)).length,fullReads);
assert.equal(get('state.jobs[0].usage.last.totalTokens'),17);assert.equal(get('state.activity.length'),1);assert.equal(get('state.result_views[0].stale_reason'),'File changed');
await run('refresh()');assert.equal(get('state.activity.length'),1);
const force1=run('requestCatalog()'),force2=run('requestCatalog(true)'),force3=run('requestCatalog(true)');
resolve('/api/projects/beta/catalog',file('old'));await flush();
assert(pending.has('/api/projects/beta/catalog?force=1'));assert.equal(get('artifacts[0].path'),'beta-output.txt');
resolve('/api/projects/beta/catalog?force=1',file('fresh'));await Promise.all([force1,force2,force3]);
assert.equal(get('artifacts[0].path'),'fresh-output.txt');
const failure=run('requestCatalog()');pending.get('/api/projects/beta/catalog').reject(new Error('isolated catalog failure'));pending.delete('/api/projects/beta/catalog');
await assert.rejects(failure);assert.equal(get('connected'),true);assert(get('catalogState.error').includes('Retrying'));
const retry=run('requestCatalog()');resolve('/api/projects/beta/catalog',file('retry'));await retry;assert.equal(get('catalogState.error'),'');
editing=true;update={...update,version:2};const beforeContentRender=renders;await run('refresh()');assert.equal(renders,beforeContentRender);editing=false;
assert(indicators>0);
console.log(JSON.stringify({passed:true,checks:['status before catalog','navigation response guards','modal preservation','deferred rendering','no full reload for progress','activity deduplication','file freshness updates','coalesced forced refresh','catalog error isolation and retry','editing preservation'],requests:requests.length}));
