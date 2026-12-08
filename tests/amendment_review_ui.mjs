import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {readFileSync} from 'node:fs';
const require=createRequire(import.meta.url),{JSDOM}=require(process.env.FABSYNC_DOM_MODULE||'jsdom');
const dom=new JSDOM('<!doctype html><body></body>',{url:'http://fixture.invalid/'}),document=dom.window.document;
const source=readFileSync(new URL('../src/fab_sync/web/static/requirement_amendments.js',import.meta.url),'utf8');
const {createRequirementAmendmentUI}=await import('data:text/javascript;base64,'+Buffer.from(source).toString('base64'));
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const requirement={id:'r1',text:'Eight photographs and one video.',verification:'Inspect photographs and video.',status:'accepted',content_token:'current-token'};
const proposal={id:'p1',requirement_id:'r1',text:'Eight photographs; video is excluded.',verification:'Inspect eight photograph viewpoints.',
  reason:'Record the photos-only direction.',status:'pending',readiness:'ready',references:[]};
const decisions=Array.from({length:220},(_,i)=>({id:'record-'+i,headline:'Earlier decision '+i,status:'answered',answer:'A saved response '+i}));
decisions[1]={id:'accept-photos',headline:'Authorize 0.1.5 installation and one test—or defer',status:'answered',answer:'I directly request photos-only product scope.'};
const state={slug:'fixture',execution_model:'outcomes',requirements:[requirement],decisions,
  requirement_amendments:{p1:proposal},file_references:{file:{file_key:'DOC-444',kind:'artifact',target:'artifacts/lighting/README.md',title:'Lighting source <script>unsafe</script>'},
    doc:{kind:'document',document_id:'document-1',document_version:2,title:'Accepted lighting record'}}};
let title='',calls=[],toast='';
const ui=createRequirementAmendmentUI({state:()=>state,esc,richText:v=>`<p>${esc(v)}</p>`,referenceLinks:()=>'',timestamp:v=>v,
  formModal:(t,id,body)=>{title=t;document.body.innerHTML=`<form id="${id}">${body}</form>`;},
  api:async(path,payload)=>{calls.push({path,payload});},closeModal:()=>{},refresh:async()=>{},toast:v=>{toast=v;}});
const form=()=>document.querySelector('form');
const data=()=>Object.fromEntries(new dom.window.FormData(form()));
const field=name=>form().querySelector(`[name="${name}"]`);
const search=()=>form().querySelector('[data-amendment-reference-search]');
const kind=()=>form().querySelector('[data-amendment-reference-kind]');
const counter=()=>form().querySelector('[data-amendment-reference-count]').textContent;

// The requirement's generic action must load an available prepared correction.
assert(ui.action(requirement,state).includes('Review prepared amendment'));
ui.click({dataset:{requirementAmend:'r1'}});
assert.equal(title,'Review requirement amendment');assert.equal(field('amendment_id').value,'p1');
assert.equal(field('text').value,proposal.text);assert(field('text').readOnly);assert(field('reason').readOnly);
assert.equal(field('verification').value,proposal.verification);
field('mode').value='preserve_acceptance';ui.change(field('mode'));
assert(field('acceptance_reference').required);assert(field('acceptance_note').required);
assert(!search().required&&!kind().required);assert.equal(field('acceptance_reference').value,'');
assert(field('acceptance_reference').options.length<=101);assert(counter().includes('first 100'));

// The correct acceptance is discoverable by its saved answer even with a different title.
search().value='PHOTOS ONLY';assert(ui.input(search()));
assert.equal(field('acceptance_reference').options.length,2);
const accepted=field('acceptance_reference').options[1].value;
assert.equal(JSON.parse(accepted).target,'accept-photos');
// Chromium form named access can shadow form.id with the hidden name="id" input.
Object.defineProperty(form(),'id',{value:field('id'),configurable:true});
field('acceptance_reference').value=accepted;ui.change(field('acceptance_reference'));
assert(!form().querySelector('[data-amendment-evidence-preview]').hidden);
assert(form().querySelector('[data-amendment-evidence-text]').textContent.includes('photos-only'));
field('acceptance_note').value='The saved response already accepted this exact photos-only change.';

// Searching or narrowing the kind cannot silently discard an explicit selection or typed note.
search().value='no such record';ui.input(search());assert(counter().includes('0 matching'));
assert(counter().includes('selected record is kept'));assert.equal(field('acceptance_reference').value,accepted);
kind().value='artifact';ui.change(kind());assert.equal(field('acceptance_reference').value,accepted);
assert.equal(field('acceptance_note').value,'The saved response already accepted this exact photos-only change.');
assert(form().checkValidity(),'Optional search/type controls cannot block a valid acceptance submission');
await ui.submit(form(),data());
assert.equal(calls.length,1);const payload=calls[0].payload;
assert.equal(payload.amendment_id,'p1');assert.equal(payload.expected_content_token,'current-token');
assert.equal(payload.mode,'preserve_acceptance');assert.equal(payload.text,proposal.text);
assert.deepEqual(payload.acceptance_references,[{kind:'decision',target:'accept-photos',label:decisions[1].headline}]);
assert(!Object.keys(payload).some(k=>k.includes('search')));

// Titles, exact IDs and paths remain searchable beyond the initially bounded list.
search().value='';kind().value='';ui.input(search());field('acceptance_reference').value='';
search().value='record-0';ui.input(search());assert.equal(JSON.parse(field('acceptance_reference').options[1].value).target,'record-0');
search().value='DOC-444';kind().value='artifact';ui.change(kind());
assert.equal(JSON.parse(field('acceptance_reference').options[1].value).target,'artifacts/lighting/README.md');
search().value='artifacts/lighting/README.md';ui.input(search());assert(counter().startsWith('1 matching'));
assert.equal(document.querySelectorAll('script,img').length,0);
search().value='Accepted lighting';kind().value='document';ui.change(kind());
assert.equal(JSON.parse(field('acceptance_reference').options[1].value).target,'document-1@2');

// A deliberately new amendment remains editable, but an unchanged one never posts.
ui.click({dataset:{requirementNew:'r1'}});assert.equal(title,'Amend requirement wording');
assert(!field('text').readOnly);assert.equal(field('amendment_id').value,'');
field('reason').value='A reason alone does not change the requirement.';
await assert.rejects(ui.submit(form(),data()),/Review prepared amendment/);assert.equal(calls.length,1);

// Multiple proposals are never selected implicitly.
state.requirement_amendments.p2={...proposal,id:'p2',text:'A different prepared result.'};
ui.click({dataset:{requirementAmend:'r1'}});assert.equal(form().id,'requirement-amendment-choice-form');
form().querySelector('[value="p2"]').checked=true;
await ui.submit(form(),data());assert.equal(field('amendment_id').value,'p2');assert.equal(calls.length,1);
state.requirement_amendments.p2.stale=true;ui.click({dataset:{requirementAmend:'r1',amendmentId:'p2'}});
assert(!form().querySelector('[name="mode"] option[value="preserve_acceptance"]'));
assert(!form().querySelector('[name="mode"] option[value="accept"]'));
ui.click({dataset:{requirementAmend:'other',amendmentId:'p1'}});assert.equal(calls.length,1);
console.log('PASS prepared-review routing, exact acceptance payload, searchable/bounded evidence, kind filters, saved-answer preview, retained selection/note, no-op guard, explicit multi-proposal choice, stale guards and escaping.');
