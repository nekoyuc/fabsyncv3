import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';
import {webcrypto} from 'node:crypto';
const require=createRequire(import.meta.url),{JSDOM}=require(process.env.FABSYNC_DOM_MODULE||'jsdom');
const dom=new JSDOM('<!doctype html><body></body>',{url:'http://fixture.invalid/'});
globalThis.window=dom.window;globalThis.document=window.document;globalThis.FormData=window.FormData;
globalThis.crypto??=webcrypto;
const root=new URL('../src/fab_sync/web/static/',import.meta.url);
const source=name=>readFileSync(new URL(name,root),'utf8');
const {createExternalUI,externalChangeSummary}=await import('data:text/javascript;base64,'+Buffer.from(source('external.js')).toString('base64'));
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const allocation={part_id:'board',name:'Board <kit>',quantity:2,unit_price:'10',item_subtotal:'20',
  shipping:'3',tax:'2',other_fees:'1',discount:'1',unallocated:'0',total:'25',unit_cost:'12.5',
  record_id:'invoice',title:'Paid <kit>',currency:'USD',allocation_basis:'item_value',breakdown_complete:true};
const record={id:'invoice',key:'invoice',title:'Paid <kit>',kind:'purchase',direction:'outgoing',status:'recorded',
  currency:'USD',amount:'25',paid_amount:'25',payment_status:'paid',fulfillment_status:'ordered',
  evidence:[{kind:'artifact',target:'artifacts/invoice.txt',label:'Invoice'}],items:[allocation],revision:2,history:[],
  cost_breakdown:{shipping:'3',tax:'2',other_fees:'1',discount:'1'},
  cost_summary:{item_subtotal:'20',invoice_total:'25',breakdown_complete:true,unallocated:'0',allocation_basis:'item_value',
    breakdown:{shipping:'3',tax:'2',other_fees:'1',discount:'1'},items:[allocation]}};
const state={slug:'fixture',documents:{},parts:[{id:'board',name:'Board <kit>',quantity:2,unit_price:10,currency:'USD',
  status:'purchased',price_source_record_id:'invoice',purchase_costs:[allocation]}],external_records:{invoice:record}};
let submitted;
const h={state:()=>state,esc,icon:()=>'',richText:esc,timestamp:v=>v||'',
  input:(label,name,value,type='text',extra='')=>`<label>${label}<input name="${name}" value="${esc(value)}" type="${type}" ${extra}></label>`,
  formModal:(_,id,body)=>{document.body.innerHTML=`<form id="${id}">${body}</form>`;},
  referenceLinks:()=>'',artifacts:()=>[{path:'artifacts/invoice.txt',title:'Invoice'}],
  api:async(path,data)=>{if(data)submitted={path,data};return record;},refresh:async()=>{},render:()=>{},
  closeModal:()=>{},openContext:async()=>{},toast:()=>{}};
const ui=createExternalUI(h);
const node=html=>{const n=document.createElement('div');n.innerHTML=html;return n;};
let view=node(ui.context(record,'fixture'));
assert(view.textContent.includes('Purchase cost breakdown'));
assert(view.textContent.includes('USD 12.50'));
assert(view.textContent.includes('Shipping'));
assert(view.textContent.includes('item value'));
assert(view.textContent.includes('not the amount paid so far'));
assert(!view.querySelector('kit'),'Invoice and item labels are escaped');
record.cost_summary.breakdown.tax=null;record.cost_summary.breakdown_complete=false;record.cost_summary.unallocated='2';
view=node(ui.context(record,'fixture'));
assert(view.textContent.includes('Unknown'));
assert(view.textContent.includes('breakdown is incomplete'));
assert(view.textContent.includes('Unallocated charges / discounts'));
assert(ui.partCosts(state.parts[0]).includes('USD 12.50 / unit'));
assert.equal(node(ui.partCosts(state.parts[0])).querySelector('[data-context-ref]').dataset.contextRef,
  JSON.stringify({kind:'external',target:'invoice',label:'Paid <kit>'}));

// Exercise the actual application table with the module's cost renderer.
const app=source('app.js'),start=app.indexOf('function partsPage()');
const context=vm.createContext({state,externalUI:ui,esc,icon:()=>'',disclosure:()=>'',safeURL:()=>'',filesUI:{attachments:()=>''}});
vm.runInContext(app.slice(start,app.indexOf('\nfunction ',start+10)),context);
view=node(context.partsPage());
assert(view.textContent.includes('Full purchase cost'));
assert(view.textContent.includes('From invoice'));
assert(view.textContent.includes('USD 12.50 / unit'));
assert(!view.textContent.includes('Unverified'));

await ui.click({hasAttribute:()=>false,dataset:{externalEdit:'invoice'}});
const form=document.getElementById('external-record-form');
assert.equal(form.elements.cost_shipping.value,'3');
assert.equal(form.elements.cost_tax.value,'2');
assert.equal(form.elements.cost_other_fees.value,'1');
assert.equal(form.elements.cost_discount.value,'1');
form.elements.cost_tax.value='';
const data=Object.fromEntries(new FormData(form));
await ui.submit(form,data);
assert.equal(submitted.path,'/api/projects/fixture/external-records');
assert.deepEqual(submitted.data.cost_breakdown,{shipping:'3',tax:null,other_fees:'1',discount:'1'});
assert.equal(submitted.data.items[0].part_id,'board');
assert.equal(submitted.data.items[0].unit_price,'10');
assert.deepEqual(submitted.data.evidence,record.evidence);
assert.equal(externalChangeSummary({cost_breakdown:{}},{cost_breakdown:{shipping:'3'}}),'Purchase cost breakdown updated');
assert.equal(externalChangeSummary({}, {cost_breakdown:{shipping:null,tax:null,other_fees:null,discount:null}}),'No field changes');
console.log('PASS invoice cost breakdown, allocated full item costs, source links, unknown charges, parts table and editor payload. DOM checks; no visual browser verification.');
