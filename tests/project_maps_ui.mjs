// Real shipped map renderer and interactions in a DOM; never runs project agents.
import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {readFileSync,writeFileSync} from 'node:fs';
const require=createRequire(import.meta.url),{JSDOM}=require(process.env.FABSYNC_DOM_MODULE||'jsdom');
const dom=new JSDOM('<!doctype html><html><head></head><body></body></html>',{url:'http://fixture.invalid/'});
globalThis.document=dom.window.document;globalThis.window=dom.window;
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const source=readFileSync(new URL('../src/fab_sync/web/static/project_maps.js',import.meta.url),'utf8');
const {createProjectMapUI,layoutMap}=await import('data:text/javascript;base64,'+Buffer.from(source).toString('base64'));
const node=(id,title,kind,column,extra={})=>({id,title,kind,column,parent_id:'',summary:'An explanation with captured evidence.',detail:'The recorded result is distinct from physical verification.',basis:'recorded',source_ids:['scope'],...extra});
const map={title:'From light to saved photographs',summary:'Explore the intended result, its design and the remaining evidence gap.',
 nodes:[node('intent','Recognizable photographs','goal',0),node('capture','Lighting & capture','design',1,{basis:'interpretation'}),
 node('delivery','Project delivery','result',2),node('gap','Physical proof remains open','question',3),
 node('lighting','Selected illumination presets','design',0,{parent_id:'capture'}),
 node('camera','Eight horizontal views','result',1,{parent_id:'capture',source_ids:['evidence']})],
 edges:[{from:'intent',to:'capture',label:'advanced by',basis:'recorded',source_ids:['scope']},
 {from:'capture',to:'delivery',label:'produces',basis:'interpretation',source_ids:['scope']},
 {from:'delivery',to:'gap',label:'needs real validation',basis:'interpretation',source_ids:['scope']},
 {from:'lighting',to:'camera',label:'illuminates',basis:'interpretation',source_ids:['evidence']}],
 walkthrough:[{title:'Start with the useful result',body:'The intended photographs define what matters.',node_ids:['intent']},
 {title:'Inspect a design detail',body:'The camera and lighting support the useful result.',node_ids:['camera']}],
 limitations:['Digital evidence does not establish physical performance.']};
const snapshot={project:'Fixture',slug:'fixture',as_of:'2026-10-29T22:00:00Z',question:'How does the booth fit together?',omitted_records:0,
 sources:{scope:{id:'scope',kind:'requirement',target:'r1',label:'Accepted photograph scope',record:{text:'Eight horizontal viewpoints',status:'accepted'},reference:{kind:'requirement',target:'r1',label:'Accepted scope'}},
 evidence:{id:'evidence',kind:'artifact',target:'artifacts/diagram.svg',label:'Digital capture layout',record:{summary:'Captured digital design only.'},
 reference:{kind:'artifact',target:'artifacts/diagram.svg',label:'Digital capture layout'},file:{path:'artifacts/diagram.svg',bytes:1000,sha256:'abc',state:'fingerprinted'}}}};
let selected='map-one',currentView={id:selected,status:'complete',snapshot,map,project_changed:false,file_changes:[]},renders=0,opened=null,sent=null;
const state={slug:'fixture',version:1,jobs:[{id:'work',status:'running'}],guide_jobs:[{id:selected,trigger:'project_map',status:'complete',map_snapshot:snapshot,project_map:map,prompt:snapshot.question}]};
const api=async(path,body)=>{if(body){sent={path,body};return {job:{id:'map-two'}};}return structuredClone(currentView);};
const ui=createProjectMapUI({state:()=>state,mapId:()=>selected,esc,timestamp:v=>v,available:()=>true,api,
 render:()=>{renders++;},refresh:async()=>{},navigate:route=>{selected=route.split('/')[1]||'map-one';},
 openContext:async ref=>{opened=ref;},openOutcome:id=>{opened=id;}});
function draw(){ui.beforeRender();document.body.innerHTML=ui.page();ui.afterRender();}
const click=async selector=>{const el=document.querySelector(selector);assert(el,'Missing '+selector);await ui.click(el);draw();};
let checks=0;const check=(name,fn)=>{fn();checks++;console.log('PASS '+name);};
draw();await new Promise(resolve=>setTimeout(resolve,0));draw();
check('A separate execution job does not disable map generation',()=>assert(!document.querySelector('#project-map-form button[type="submit"]').disabled));
check('The overview is a labeled network of root ideas, with optional details hidden',()=>{
 assert.equal(document.querySelectorAll('[data-map-node]').length,4);assert.equal(document.querySelectorAll('.map-edge').length,3);
 assert(document.querySelector('.map-edge.interpretation .map-edge-line'));assert(!document.querySelector('[data-map-node="camera"]'));
 assert(document.querySelector('.map-legend').textContent.includes('Guide interpretation'));
});
// Preserve a production SVG for independent layout inspection.
if(process.env.FABSYNC_MAP_SVG)writeFileSync(process.env.FABSYNC_MAP_SVG,document.querySelector('svg').outerHTML);
const capture=document.querySelector('[data-map-node="capture"]');capture.dispatchEvent(new dom.window.KeyboardEvent('keydown',{key:'Enter',bubbles:true}));draw();
check('Keyboard selection opens an explanatory inspector',()=>assert(document.querySelector('.map-inspector').textContent.includes('Lighting & capture')));
await click('[data-map-expand="capture"]');
check('Zooming into a group changes granularity and retains a return path',()=>{
 assert.equal(document.querySelectorAll('[data-map-node]').length,2);assert(document.querySelector('[data-map-node="camera"]'));
 assert(document.querySelector('.map-breadcrumbs').textContent.includes('Lighting & capture'));
});
const camera=document.querySelector('[data-map-node="camera"]');camera.dispatchEvent(new dom.window.MouseEvent('click',{bubbles:true}));draw();
check('Captured sources and pinned diagram previews are available from a node',()=>{
 assert(document.querySelector('.map-source').textContent.includes('Digital capture layout'));
 assert(document.querySelector('.map-source-preview').getAttribute('src').endsWith('/project-maps/map-one/preview/evidence'));
 assert(document.querySelector('.map-source').textContent.includes('Captured digital design only.'));
});
await click('[data-map-source="evidence"]');assert.equal(opened.target,'artifacts/diagram.svg');assert.equal(opened.slug,'fixture');
await click('[data-map-action="zoom-in"]');const zoomed=document.querySelector('svg').getAttribute('viewBox');
draw();check('Viewport survives ordinary re-rendering',()=>assert.equal(document.querySelector('svg').getAttribute('viewBox'),zoomed));
await click('[data-map-level=""]');await click('[data-map-action="walk-start"]');
check('Walkthrough highlights the relevant idea',()=>{assert(document.querySelector('.map-walkthrough.active').textContent.includes('Start with the useful result'));assert(document.querySelector('[data-map-node="intent"]').classList.contains('walk-highlight'));});
await click('[data-map-action="walk-next"]');
check('A narrative step can open the appropriate detail level',()=>{assert(document.querySelector('[data-map-node="camera"]'));assert(document.querySelector('.map-inspector').textContent.includes('Eight horizontal views'));});
await click('[data-map-action="walk-end"]');await click('[data-map-level=""]');
const edge=document.querySelector('[data-map-edge="1"]');edge.dispatchEvent(new dom.window.MouseEvent('click',{bubbles:true}));draw();
check('Connections expose their reasoning and source basis',()=>{
 assert(document.querySelector('.map-inspector').textContent.includes('Guide interpretation'));
 assert(document.querySelector('.map-inspector').textContent.includes('does not assign a dependency'));
});
map.nodes[0].title='<script>unsafe()</script>';map.nodes[0].detail='<img src=x onerror=unsafe()>';
state.version++;currentView={...currentView,project_changed:true,file_changes:['evidence']};draw();await new Promise(resolve=>setTimeout(resolve,0));draw();
const intent=document.querySelector('[data-map-node="intent"]');intent.dispatchEvent(new dom.window.MouseEvent('click',{bubbles:true}));draw();
check('Model text is inert and later project changes do not replace the captured explanation',()=>{
 assert.equal(document.querySelectorAll('script,.map-inspector img:not(.map-source-preview)').length,0);
 assert(document.querySelector('.map-stale').textContent.includes('stays as captured'));
 assert(document.querySelector('.map-inspector').textContent.includes('<script>unsafe()</script>'));
});
const form=document.querySelector('#project-map-form');form.querySelector('textarea').value='What remains unverified?';
await ui.submit(form,{question:'What remains unverified?'});
check('Generation submits only an idempotent Q&A map request',()=>{
 assert.equal(sent.path,'/api/projects/fixture/project-maps');assert.equal(sent.body.question,'What remains unverified?');
 assert(sent.body.request_id);assert.equal(selected,'map-two');assert(!Object.hasOwn(sent.body,'assignments'));
});
const layout=layoutMap(map.nodes.filter(n=>!n.parent_id));
check('Overview node rectangles do not overlap',()=>{
 const points=[...layout.positions.values()];for(let i=0;i<points.length;i++)for(let j=i+1;j<points.length;j++){
  const a=points[i],b=points[j];assert(a.x+a.w<=b.x||b.x+b.w<=a.x||a.y+a.h<=b.y||b.y+b.h<=a.y);
 }
});
const app=readFileSync(process.env.FABSYNC_MAP_APP||new URL('../src/fab_sync/web/static/app.js',import.meta.url),'utf8');
check('The entry UI exposes the map beside Project Guide and routes exact snapshot IDs',()=>{
 assert(app.includes('data-project-map=""'));assert(app.includes('guide-map-actions'));
 assert(app.includes("mapRoute=page==='project-map'?tab:null"));assert(app.includes('projectMapUI.submit(form,data)'));
});

// A stale running response must never hide a newer terminal job state.
const stoppedState={slug:'stopped',version:1,jobs:[],guide_jobs:[{id:'attempt',trigger:'project_map',status:'running',map_snapshot:snapshot}]};
const stale={id:'attempt',status:'running',snapshot,map:null};
const stoppedUI=createProjectMapUI({state:()=>stoppedState,esc,timestamp:v=>v,available:()=>true,
 api:async()=>structuredClone(stale),render:()=>{}});
const drawStopped=()=>{document.body.innerHTML=stoppedUI.page();};
drawStopped();await new Promise(resolve=>setTimeout(resolve,0));drawStopped();
stoppedState.guide_jobs[0].status='cancelled';delete stoppedState.guide_jobs[0].map_snapshot;stoppedState.version++;
drawStopped();await new Promise(resolve=>setTimeout(resolve,0));drawStopped();
check('Stopped creation clears cached loading state and enables a new map',()=>{
 assert(document.querySelector('.map-generation').textContent.includes('Map creation stopped'));
 assert(!document.body.textContent.includes('Loading snapshot'));
 assert(!document.querySelector('#project-map-form button[type="submit"]').disabled);
 assert(!document.querySelector('[data-stop]'));assert(!document.querySelector('[data-map-snapshot]'));
});
stoppedState.guide_jobs[0].status='stopping';stoppedState.version++;drawStopped();
check('Stopping has an explicit state while the Guide exits',()=>{
 assert(document.querySelector('.map-generation').textContent.includes('Stopping map creation'));
 assert(document.querySelector('#project-map-form button[type="submit"]').disabled);
});
stoppedState.guide_jobs[0].status='failed';stoppedState.guide_jobs[0].error='Response failed';stoppedState.version++;drawStopped();
check('Failed creation explains the failure instead of loading forever',()=>{
 assert(document.querySelector('.map-generation').textContent.includes('Response failed'));
 assert(!document.querySelector('#project-map-form button[type="submit"]').disabled);
});

// One current map remains useful while its replacement is being composed.
const first={id:'first',trigger:'project_map',status:'complete',map_snapshot:snapshot,project_map:map};
const update={id:'updated',trigger:'project_map',status:'running',map_snapshot:{...snapshot,as_of:'2026-10-30T03:00:00Z'}};
const updateState={slug:'updating',version:1,jobs:[],guide_jobs:[first,update]};
const updateUI=createProjectMapUI({state:()=>updateState,mapId:()=>first.id,esc,timestamp:v=>v,available:()=>true,
 api:async path=>{const j=updateState.guide_jobs.find(j=>path.endsWith('/'+j.id));return {id:j.id,status:j.status,snapshot:j.map_snapshot,map:j.project_map};},render:()=>{}});
const drawUpdate=()=>{document.body.innerHTML=updateUI.page();};
drawUpdate();await new Promise(resolve=>setTimeout(resolve,0));drawUpdate();
check('An in-progress update keeps the existing dated map visible',()=>{
 assert.equal(document.querySelector('[data-map-id]').dataset.mapId,'first');
 assert.equal(document.querySelector('[data-stop]').dataset.stop,'updated');
 assert(!document.querySelector('[data-map-snapshot]'));
 assert(document.querySelector('.map-heading').textContent.includes(snapshot.as_of));
});
update.status='cancelled';delete update.map_snapshot;updateState.version++;drawUpdate();
check('Stopping an update keeps the existing map',()=>{
 assert.equal(document.querySelector('[data-map-id]').dataset.mapId,'first');
 assert(document.querySelector('.map-generation').textContent.includes('Map creation stopped'));
});
update.status='complete';update.map_snapshot={...snapshot,as_of:'2026-10-30T04:00:00Z'};
update.project_map={...map,title:'Updated project explanation'};
delete first.map_snapshot;delete first.project_map;first.map_replaced_by=update.id;
updateState.version++;drawUpdate();await new Promise(resolve=>setTimeout(resolve,0));drawUpdate();
check('A completed update replaces the old map even on an older bookmarked route',()=>{
 assert.equal(document.querySelector('[data-map-id]').dataset.mapId,'updated');
 assert(document.querySelector('.map-heading').textContent.includes('Updated project explanation'));
 assert(document.querySelector('.map-heading').textContent.includes(update.map_snapshot.as_of));
 assert(!document.querySelector('.map-generation'));assert(!document.querySelector('[data-map-snapshot]'));
});
console.log(`${checks} project-map DOM checks passed. These are not visual browser verification.`);
