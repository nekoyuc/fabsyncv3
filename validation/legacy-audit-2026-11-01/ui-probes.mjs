import fs from 'node:fs';
const source=fs.readFileSync('src/fab_sync/web/static/v3.js','utf8');
const {createV3UI}=await import('data:text/javascript;base64,'+Buffer.from(source).toString('base64'));
const stale='A referenced file changed; this evaluation belongs to its earlier hash.';
const result={id:'result1',title:'Document result',summary:'An exact document version.',client_evaluation:'pending',
 pinned_evidence:[{kind:'document',target:'1234567890abcdef@1',label:'Proposal document',record_token:'hash'}],
 criteria:[{criterion:'Digital output',assessment:'provisional',finding:'Versioned evidence.',pinned_evidence:[]}],
 limitations:[],independent_check_task_ids:[],token:'test-token',at:'2026-11-01T00:00:00Z',outcome_keys:['design'],
 scope_bindings:{design:{revision:1}},stale_reason:stale};
const state={slug:'test',result_packages:{result1:result},result_feedback:{}};
const ui=createV3UI({state:()=>state,esc:v=>String(v??''),api:async()=>{},refresh:async()=>{},toast:()=>{}});
const html=ui.page('results');
const observations={probe:'result_ui_document_and_staleness',document_reference_displayed:html.includes('1234567890abcdef@1'),
 document_links:(html.match(/<a\b/g)||[]).length,stale_notice_displayed:html.includes(stale),
 accept_option_still_present:html.includes('value="accept"')};
fs.writeFileSync('validation/legacy-audit-2026-11-01/ui-probe-results.json',JSON.stringify(observations,null,2)+'\n');
console.log(JSON.stringify(observations));
