// Evidence-backed exchanges with outside parties, shared by every channel.
const fields={fulfillment_status:'Delivery / transfer',payment_status:'Payment',status:'Record state',
  amount:'Documented total',paid_amount:'Separate paid amount',currency:'Currency',title:'Title',
  kind:'Exchange type',direction:'Direction',counterparty:'Outside party',external_reference:'Order / transfer reference',
  occurred_on:'Exchange date',summary:'Summary',payment_basis:'Payment confirmation',related_record_id:'Related exchange',
  evidence:'Evidence',items:'Items',key:'Record key',cost_breakdown:'Purchase cost breakdown',supply:'Supply tracking'};
const values={fulfillment_status:{unknown:'Unconfirmed',ordered:'Ordered',dispatched:'Dispatched',received:'Received',returned:'Returned',not_applicable:'Not applicable'},
  payment_status:{unknown:'Unconfirmed',unpaid:'Unpaid',partial:'Partially paid',paid:'Paid',not_applicable:'Not applicable'},
  status:{needs_review:'Needs details',recorded:'Recorded',void:'Voided'},
  kind:{purchase:'Purchase / invoice',payment:'Payment',file_transfer:'File transfer',delivery:'Delivery / return',refund:'Refund',other:'Other exchange',supply:'Supply evidence'},
  direction:{incoming:'Incoming',outgoing:'Outgoing'}};
const fieldLabel=key=>fields[key] || key.replaceAll('_',' ');
const canonical=value=>JSON.stringify(value && typeof value==='object'
  ? Array.isArray(value)?value.map(item=>JSON.parse(canonical(item))):Object.fromEntries(Object.keys(value).sort().map(key=>[key,JSON.parse(canonical(value[key]))]))
  : value??null);
export function externalChanges(before,after) {
  const value=(row,field)=>field==='cost_breakdown'
    ? Object.fromEntries(['shipping','tax','other_fees','discount'].map(k=>[k,row?.[field]?.[k]??null]))
    : row?.[field];
  return [...new Set([...Object.keys(fields),...Object.keys(before || {}),...Object.keys(after || {})])]
    .filter(field=>canonical(value(before,field))!==canonical(value(after,field)))
    .map(field=>({field,before:before?.[field],after:after?.[field]}));
}
function valueText(field,value,snapshot={}) {
  if(field==='paid_amount' && value==null)return 'Not separately recorded';
  if(value==null || value==='')return 'Unknown';
  if(values[field])return values[field][value] || String(value);
  if(['amount','paid_amount'].includes(field))return `${snapshot.currency || 'Currency unconfirmed'} ${Number(value).toLocaleString(undefined,{minimumFractionDigits:2,maximumFractionDigits:4})}`;
  return String(value);
}
export function externalChangeSummary(before,after) {
  if(!before)return 'Record created';
  const changes=externalChanges(before,after);
  return changes.map(({field,before:old,after:next})=>['evidence','items','summary','payment_basis','cost_breakdown','supply'].includes(field)
    ? `${fieldLabel(field)} updated`:`${fieldLabel(field)}: ${valueText(field,old,before)} → ${valueText(field,next,after)}`).join('; ') || 'No field changes';
}
function revisionBefore(history,entry) {
  return history.find(e=>e.revision===entry.revision-1)?.fields;
}
// Old activity records have no explicit revision link. Associate only one contemporaneous match.
export function externalActivity(activity,records) {
  let candidates=[];
  if(activity.external_record_id) {
    const record=records[activity.external_record_id],entry=record?.history.find(e=>e.revision===activity.external_revision);
    if(entry)candidates=[{record,entry}];
  } else if(['External record updated','External evidence recorded'].includes(activity.title)) {
    for(const record of Object.values(records)) {
      if(!(activity.detail || '').includes(` · ${record.id} · `))continue;
      for(const entry of record.history)if(Math.abs(Date.parse(entry.at)-Date.parse(activity.at))<2000)candidates.push({record,entry});
    }
  }
  if(candidates.length!==1)return null;
  const {record,entry}=candidates[0],before=revisionBefore(record.history,entry);
  if(!entry.fields || (entry.revision!==1 && !before))return null;
  const changes=before?externalChanges(before,entry.fields):[];
  const delivery=changes.some(c=>c.field==='fulfillment_status') && changes.every(c=>['fulfillment_status','evidence'].includes(c.field));
  return {...activity,title:delivery?'Delivery / transfer updated':activity.title,
    detail:`${entry.fields.title || record.title} · ${record.id} · revision ${entry.revision} · ${externalChangeSummary(before,entry.fields)}`};
}

export function createExternalUI(h) {
  const {esc,icon,input,formModal,referenceLinks,richText,timestamp,api,refresh,render,closeModal,openContext,toast}=h;
  const kinds=values.kind;
  const payments={unknown:'Payment unconfirmed',unpaid:'Unpaid',partial:'Partially paid',paid:'Paid',not_applicable:'Not applicable'};
  const fulfillments={unknown:'Delivery / transfer unconfirmed',ordered:'Ordered',dispatched:'Dispatched',received:'Received',returned:'Returned',not_applicable:'Not applicable'};
  const preferences=new Map(),rows=()=>Object.values(h.state().external_records||{});
  const pref=()=>{const slug=h.state().slug;if(!preferences.has(slug))preferences.set(slug,{query:'',kind:'all',page:1});return preferences.get(slug);};
  const ref=r=>({kind:'external',target:r.id,label:r.title});
  const amount=(v,c)=>v==null?'Unknown':`${esc(c||'Currency unconfirmed')} ${Number(v).toLocaleString(undefined,{maximumFractionDigits:4,minimumFractionDigits:2})}`;
  const costLabels={shipping:'Shipping',tax:'Tax',other_fees:'Other fees',discount:'Discount'};
  const supplyStages={need:'Need',listing:'Public listing',quote_requested:'Quote requested',quote:'Quote received',
    approved:'Basket approval',purchase:'Purchase / order',stock_count:'Physical stock count',received:'Physical receipt',
    allocated:'Stock allocation',reused:'Stock reused'};
  const supplyPrices=new Set(['listing','quote','approved','purchase']);
  const zeroAllowed=new Set(['stock_count','allocated']);
  const recordLink=row=>`<button class="text-button" data-context-ref="${esc(JSON.stringify(ref({id:row.record_id,title:row.title})))}">${esc(row.title)}</button>`;
  const quantity=(value,unit)=>value==null?'Unknown':`${esc(value)} ${esc(unit)}`;
  function stockStatus(stock){
    if(!stock)return 'No physical count';
    return `${quantity(stock.counted,stock.unit)} counted · ${quantity(stock.unallocated,stock.unit)} free${stock.recount_needed?' · recount after reuse':''}${stock.allocation_shortfall?` · ${quantity(stock.allocation_shortfall,stock.unit)} allocation shortfall`:''}`;
  }
  function supplyOptions(records){
    const options=records.filter(row=>supplyPrices.has(row.stage)||row.stage==='quote_requested');
    if(!options.length)return '';
    return `<details><summary>Supplier and order evidence · ${options.length}</summary><div class="table-wrap"><table>
      <thead><tr><th>Source</th><th>Stage</th><th>Amount recorded</th><th>Landed total</th><th>Dispatch</th><th>Arrival</th><th>Quote expires</th></tr></thead>
      <tbody>${options.map(row=>`<tr><td>${recordLink(row)}${row.counterparty?`<br><small>${esc(row.counterparty)}</small>`:''}</td>
        <td>${esc(supplyStages[row.stage])}${row.stage==='purchase'?`<br><small>${esc(fulfillments[row.fulfillment_status])} · ${esc(payments[row.payment_status])}</small>`:''}
        ${row.exact_match===false?'<br><small>Includes a different variant or unit</small>':''}</td>
        <td>${amount(row.amount,row.currency)}</td><td>${amount(row.landed_total,row.currency)}</td>
        <td>${esc(row.dispatch_on||'Unknown')}</td><td>${esc(row.arrival_on||'Unknown')}</td>
        <td>${esc(row.expires_on||'Unknown')}</td></tr>`).join('')}</tbody></table></div></details>`;
  }
  function supplyEvidence(row){
    return `<li>${recordLink(row)} · ${esc(supplyStages[row.stage])} · ${quantity(row.quantity,row.unit)}
      ${row.unit_price==null?'':` · ${amount(row.unit_price,row.currency)} per ${esc(row.unit)}`}
      ${row.exact_match?'':' · Variant differs from the required part'}${row.status==='needs_review'?' · Needs details':''}
      <br><small>${esc(row.name)} · ${esc(row.specification)}</small></li>`;
  }
  function supplyPage(){
    const {baskets=[],stock=[]}=h.state().supply_view||{};
    return `<section class="external-register"><div class="section-heading"><div><h2>Rolling supply</h2></div>
      <button class="button" data-external-new="supply">Record supply evidence</button></div>
      ${baskets.map(basket=>`<article class="panel external-card"><div class="job-top"><h3>${esc(basket.name)}</h3>
        <small>${esc([basket.milestone,basket.location,basket.needed_on?`Needed ${basket.needed_on}`:'',
          basket.forecast_on?`Forecast ${basket.forecast_on}`:'',basket.milestone_done?'Milestone complete':''].filter(Boolean).join(' · '))}</small></div>
        <div class="table-wrap"><table><thead><tr><th>Exact item</th><th>Needed</th><th>Ordered</th><th>Physically received</th>
        <th>Allocated here</th><th>Reused</th><th>Physical stock at location</th></tr></thead><tbody>
        ${basket.lines.map(line=>`<tr><td><strong>${esc(line.name)}</strong><br><small>${esc(line.specification)}</small>
          <details><summary>Line evidence</summary><ul>${line.records.map(supplyEvidence).join('')}</ul></details></td>
          <td>${quantity(line.need,line.unit)}${line.need_remaining==null?'':`<br><small>${quantity(line.need_remaining,line.unit)} still needed</small>`}
          ${line.beyond_unallocated_stock>0?`<br><small>${quantity(line.beyond_unallocated_stock,line.unit)} beyond unallocated stock here</small>`:''}</td>
          <td>${quantity(line.ordered,line.unit)}${line.in_flight?`<br><small>${quantity(line.in_flight,line.unit)} in flight</small>`:''}</td>
          <td>${quantity(line.received,line.unit)}</td><td>${quantity(line.allocated,line.unit)}
          ${line.allocated>0&&!line.allocation_verified?'<br><small>Needs stock verification</small>':''}</td>
          <td>${quantity(line.reused,line.unit)}</td><td>${stockStatus(line.stock)}
          ${line.stock?`<br>${recordLink(line.stock)}`:''}</td></tr>`).join('')}</tbody></table></div>${supplyOptions(basket.records)}</article>`).join('')}
      ${stock.length?`<details><summary>Verified stock by location · ${stock.length}</summary><ul>${stock.map(row=>
        `<li><strong>${esc(row.name)}</strong> · ${esc(row.location)} · ${stockStatus(row)} · ${esc(row.date)} · ${recordLink(row)}</li>`).join('')}</ul></details>`:''}
      ${baskets.length||stock.length?'':'<p class="field-hint">Record a basket need, quote, order or physical stock count to start tracking supply.</p>'}</section>`;
  }
  function supplyDetail(row){
    const data=row.supply;
    if(!data)return '';
    return `<section><h3>Supply evidence</h3><dl class="context-facts"><dt>Stage</dt><dd>${esc(supplyStages[data.stage])}</dd>
      <dt>Basket</dt><dd>${esc(data.basket||'Unassigned')}</dd><dt>Location</dt><dd>${esc(data.location)}</dd>
      <dt>Expected dispatch</dt><dd>${esc(data.dispatch_on||'Unknown')}</dd><dt>Expected arrival</dt><dd>${esc(data.arrival_on||'Unknown')}</dd>
      <dt>Quote expiry</dt><dd>${esc(data.expires_on||'Unknown')}</dd><dt>Confirmed landed total</dt><dd>${data.landed_total_confirmed?amount(row.amount,row.currency):'Unknown'}</dd>
      ${supplyPrices.has(data.stage)?Object.entries(costLabels).map(([key,label])=>`<dt>${esc(label)}</dt><dd>${amount(row.cost_breakdown?.[key],row.currency)}</dd>`).join(''):''}</dl></section>`;
  }
  function costSummary(r){
    if(r.kind!=='purchase')return '';
    const c=r.cost_summary;
    if(!c)return '<p class="field-hint">Full cost breakdown not yet recorded.</p>';
    return `<section class="purchase-cost-summary"><h3>Purchase cost breakdown</h3><dl class="context-facts"><dt>Items subtotal</dt><dd>${amount(c.item_subtotal,r.currency)}</dd>${Object.entries(costLabels).map(([key,label])=>`<dt>${label}${key==='discount'?' (subtracted)':''}</dt><dd>${amount(c.breakdown[key],r.currency)}</dd>`).join('')}<dt>Unallocated charges / discounts</dt><dd>${amount(c.unallocated,r.currency)}</dd><dt>Invoice total</dt><dd>${amount(c.invoice_total,r.currency)}</dd></dl>${!c.breakdown_complete?'<p class="field-hint">The charge breakdown is incomplete. Unknown categories are not assumed to be zero; any difference from the invoice total remains unallocated.</p>':''}${c.items.length?`<p class="field-hint">Shared charges, discounts and any unallocated difference are allocated by ${c.allocation_basis==='quantity'?'quantity because item values are zero':'item value'}. Allocations are estimates of each item’s share, not supplier-quoted item prices. Full costs reflect the invoice, not the amount paid so far. Line totals reconcile to the invoice; unit costs are rounded to four decimal places.</p><div class="table-wrap"><table><thead><tr><th>Item</th><th>Quantity</th><th>Invoice unit price</th><th>Full line cost</th><th>Full unit cost</th></tr></thead><tbody>${c.items.map(i=>`<tr><td>${esc(i.name)}<details><summary>Allocated charges</summary><dl class="context-facts">${Object.entries({...costLabels,unallocated:'Unallocated charges / discounts',rounding:'Allocation rounding'}).map(([key,label])=>`<dt>${label}</dt><dd>${amount(i[key],r.currency)}</dd>`).join('')}</dl></details></td><td>${esc(i.quantity)}</td><td>${amount(i.unit_price,r.currency)}</td><td>${amount(i.total,r.currency)}</td><td>${amount(i.unit_cost,r.currency)}</td></tr>`).join('')}</tbody></table></div>`:'<p class="field-hint">Full item costs need a documented total and known invoice prices for every item.</p>'}</section>`;
  }
  function partCosts(part){
    const costs=part.purchase_costs||[];
    if(!costs.length)return '<span class="field-hint">Not recorded</span>';
    return costs.map(i=>`<div class="part-purchase-cost"><strong>${amount(i.unit_cost,i.currency)} / unit</strong><small>${amount(i.total,i.currency)} for ${esc(i.quantity)} · includes allocated charges${i.breakdown_complete?'':' · breakdown incomplete'}</small><button class="text-button" data-context-ref="${esc(JSON.stringify({kind:'external',target:i.record_id,label:i.title}))}">${esc(i.title)}</button></div>`).join('');
  }
  const select=(label,name,value,choices,extra='')=>`<label>${label}<select name="${name}" aria-label="${esc(label)}" ${extra}>${Object.entries(choices).map(([v,n])=>`<option value="${v}" ${v===value?'selected':''}>${esc(n)}</option>`).join('')}</select></label>`;
  function fieldValue(field,value,snapshot,slug) {
    if(field==='cost_breakdown')return `<dl class="context-facts">${Object.entries(costLabels).map(([key,label])=>`<dt>${label}</dt><dd>${amount(value?.[key],snapshot.currency)}</dd>`).join('')}</dl>`;
    if(field==='evidence')return Array.isArray(value)&&value.length?referenceLinks(value.map(ref=>({...ref,slug})),'Saved evidence'):'None';
    if(field==='items')return Array.isArray(value)&&value.length?value.map(item=>`<dl class="context-facts">${Object.entries(item).map(([key,v])=>`<dt>${esc(({part_id:'Part ID',name:'Item',quantity:'Quantity',unit_price:'Unit price',specification:'Specification',url:'Supplier URL'})[key] || fieldLabel(key))}</dt><dd>${key==='unit_price'?amount(v,snapshot.currency):esc(v==null||v===''?'Not recorded':typeof v==='object'?JSON.stringify(v):String(v))}</dd>`).join('')}</dl>`).join(''):'None';
    if(['summary','payment_basis'].includes(field))return value?richText(String(value)):'Not recorded';
    if(value && typeof value==='object')return `<pre class="preserve">${esc(JSON.stringify(value,null,2))}</pre>`;
    return esc(valueText(field,value,snapshot));
  }
  function historyEntry(entry,history,slug,local) {
    const snapshot=entry.fields || {},before=revisionBefore(history,entry),created=entry.revision===1;
    const changes=before?externalChanges(before,snapshot):[];
    const summary=created?'<p>Record created.</p>':!before?'<p>Previous revision unavailable; inspect the full snapshot below.</p>':!changes.length?'<p>No recorded field changes.</p>':
      `<ul class="external-changes">${changes.map(({field,before:old,after:next})=>{
        if(['evidence','items','summary','payment_basis','cost_breakdown','supply'].includes(field) || (old && typeof old==='object') || (next && typeof next==='object'))return `<li><details><summary>${esc(fieldLabel(field))} updated</summary><div class="external-change-values"><h4>Before</h4>${fieldValue(field,old,before,slug)}<h4>After</h4>${fieldValue(field,next,snapshot,slug)}</div></details></li>`;
        return `<li><strong>${esc(fieldLabel(field))}:</strong> ${fieldValue(field,old,before,slug)} → ${fieldValue(field,next,snapshot,slug)}</li>`;
      }).join('')}</ul>`;
    return `<article class="document-history external-history" data-external-revision="${entry.revision}"><strong>${esc(entry.actor)} · revision ${entry.revision}</strong><small>${esc(timestamp(entry.at))} · Recorded update time</small>${summary}<details class="external-snapshot"><summary>Full record at revision ${entry.revision}</summary><dl class="context-facts">${Object.entries(snapshot).map(([key,value])=>`<dt>${esc(fieldLabel(key))}</dt><dd>${fieldValue(key,value,snapshot,slug)}</dd>`).join('')}</dl></details>${entry.job_id&&local?`<button class="text-button" data-open-job="${esc(entry.job_id)}">Open source task</button>`:''}</article>`;
  }
  function page(){
    const p=pref(),q=p.query.toLowerCase(),filtered=rows().filter(r=>(p.kind==='all'||p.kind===r.kind)&&[r.title,r.counterparty,r.external_reference,r.summary].join(' ').toLowerCase().includes(q)).sort((a,b)=>b.updated_at.localeCompare(a.updated_at));
    const pages=Math.max(1,Math.ceil(filtered.length/20));p.page=Math.min(p.page,pages);
    return `${supplyPage()}<section class="external-register"><div class="section-heading"><div><h2>External records</h2><p>Evidence of purchases, payments, files and deliveries exchanged with outside parties.</p></div><button class="button" data-external-new>Add external record</button></div><p class="field-hint">External evidence is registered when saved. Confirmed payments update recorded spending. Payment and physical receipt are separate facts.</p><div class="files-toolbar"><label>Search external records<input type="search" data-external-query value="${esc(p.query)}"></label>${select('Record type','external_kind',p.kind,{all:'All exchanges',...kinds},'data-external-filter')}</div><div class="external-list">${filtered.slice((p.page-1)*20,p.page*20).map(r=>`<article class="panel external-card" data-external-row="${r.id}"><div class="job-top"><strong>${esc(r.title)}</strong><span class="badge ${r.status==='needs_review'?'needs_input':r.status==='void'?'paused':'complete'}">${esc({needs_review:'Needs details',recorded:'Recorded',void:'Voided'}[r.status])}</span></div><p>${esc(kinds[r.kind])} · ${esc(r.counterparty||'Outside party not recorded')} · ${esc(r.direction)}</p>${r.kind==='purchase'||r.kind==='payment'||r.kind==='refund'?`<p><strong>${esc(payments[r.payment_status])}</strong> · ${amount(r.paid_amount??r.amount,r.currency)}${r.payment_status==='unknown'||r.payment_status==='unpaid'?' · not counted as paid spending':''}</p>`:''}<small>${esc(fulfillments[r.fulfillment_status])} · ${r.occurred_on?esc(r.occurred_on):'Exchange date unknown'} · ${r.evidence.length} evidence link(s)</small><button class="text-button" data-context-ref="${esc(JSON.stringify(ref(r)))}">Review record & evidence ${icon('arrow')}</button></article>`).join('')||'<div class="empty"><h3>No external records yet</h3><p>Upload outside-party evidence in Project files, or add a record linking existing evidence.</p></div>'}</div><div class="pagination"><button class="button" data-external-page="${p.page-1}" ${p.page<=1?'disabled':''}>Previous records</button><span>${filtered.length} records · Page ${p.page} of ${pages}</span><button class="button" data-external-page="${p.page+1}" ${p.page>=pages?'disabled':''}>Next records</button></div></section>`;
  }
  function context(r,slug){
    const local=slug===h.state().slug,history=[...r.history].sort((a,b)=>a.revision-b.revision);
    return `<section class="context-body external-detail"><p>${esc(kinds[r.kind])} · ${esc(r.status.replaceAll('_',' '))}</p><dl class="context-facts"><dt>Outside party</dt><dd>${esc(r.counterparty||'Unknown')}</dd><dt>Direction</dt><dd>${esc(r.direction)}</dd><dt>Order / transfer reference</dt><dd>${esc(r.external_reference||'Unknown')}</dd><dt>Exchange date</dt><dd>${esc(r.occurred_on||'Unknown')}</dd><dt>Recorded</dt><dd>${esc(timestamp(r.created_at))}</dd><dt>Payment</dt><dd>${esc(payments[r.payment_status])}</dd><dt>Documented total</dt><dd>${amount(r.amount,r.currency)}</dd><dt>Confirmed paid</dt><dd>${r.payment_status==='paid'||r.payment_status==='partial'?amount(r.paid_amount??r.amount,r.currency):'Not confirmed'}</dd><dt>Delivery / transfer</dt><dd>${esc(fulfillments[r.fulfillment_status])}</dd><dt>Record ID</dt><dd>${esc(r.id)} · revision ${r.revision}</dd></dl>${costSummary(r)}${supplyDetail(r)}${r.summary?richText(r.summary):''}${r.payment_basis?`<h3>Payment evidence / human confirmation</h3>${richText(r.payment_basis)}`:''}${referenceLinks(r.evidence.map(e=>({...e,slug})),'Original evidence')}${r.related_record_id?referenceLinks([{kind:'external',target:r.related_record_id,slug,label:'Related exchange'}]):''}${r.items.length?`<h3>Related parts</h3>${r.items.map(i=>`<p>${local?`<button class="text-button" data-document-part="${esc(i.part_id)}">${esc(i.name)}</button>`:esc(i.name)} · ${esc(i.quantity)}${i.unit?' '+esc(i.unit):""} · unit price ${amount(i.unit_price,r.currency)}</p>`).join('')}`:''}<div class="button-row">${local?`<button class="button" data-external-edit="${r.id}">Edit record</button>`:''}<button class="button" data-external-copy="${esc(JSON.stringify({...ref(r),slug}))}">Copy record link</button></div><details class="external-record-history"><summary>Record history · ${history.length}</summary>${history.slice().reverse().map(e=>historyEntry(e,history,slug,local)).join('')}</details><p class="field-hint">Corrections and voided records keep their history. These records do not execute payments or deliveries.</p></section>`;
  }
  function itemFields(item={}){
    return `<div class="external-item"><label>Existing part<select name="part_id" aria-label="Existing part" data-external-part><option value="">Create a new part</option>${h.state().parts.map(p=>`<option value="${esc(p.id)}" ${p.id===item.part_id?'selected':''}>${esc(p.name)}</option>`).join('')}</select></label>
      ${input('Item name','item_name',item.name||'')}${input('Quantity','quantity',item.quantity??1,'number','min="0.0001" step="any"')}
      ${input('Base unit','unit',item.unit||'each','text','maxlength="50"')}
      ${input('Item unit price','unit_price',item.unit_price??'','number','min="0" step="any"')}${input('Specification','specification',item.specification||'')}
      ${input('Supplier URL','url',item.url||'','url')}<button type="button" class="text-button" data-external-remove-item>Remove item</button></div>`;
  }
  function supplyFields(data){
    const milestones={...Object.fromEntries((h.state().milestones||[]).map(m=>[m.id,m.title])),
      ...Object.fromEntries((h.state().supply_view?.milestones||[]).map(m=>[m.id,m.title]))};
    return `<fieldset data-external-supply><legend>Supply tracking</legend>
      ${select('Supply stage','supply_stage',data?.stage||'',{'':'No supply tracking', ...supplyStages})}
      <div class="form-grid" data-external-supply-details>
        ${input('Rolling basket name','supply_basket',data?.basket||'','text','maxlength="160"')}
        ${input('Stock or delivery location','supply_location',data?.location||'','text','maxlength="160"')}
        ${select('Milestone','supply_milestone_id',data?.milestone_id||'',{'':'Unassigned',...milestones})}
        ${input('Expected dispatch date','supply_dispatch_on',data?.dispatch_on||'','date')}
        ${input('Expected arrival date','supply_arrival_on',data?.arrival_on||'','date')}
        ${input('Quote expiry date','supply_expires_on',data?.expires_on||'','date')}
        <label data-external-landed><input type="checkbox" name="supply_landed" ${data?.landed_total_confirmed?'checked':''}> Documented amount includes all landed costs</label>
      </div></fieldset>`;
  }
  function updateSupplyForm(form){
    const kind=form.elements.kind.value, stage=form.elements.supply_stage;
    const choices=kind==='supply'?Object.keys(supplyStages):kind==='purchase'?['','purchase']:[''];
    for(const option of stage.options){option.hidden=!choices.includes(option.value);option.disabled=option.hidden;}
    if(!choices.includes(stage.value))stage.value=choices[0];
    const hide=(element,hidden)=>{element.hidden=hidden;element.style.display=hidden?'none':'';};
    hide(form.querySelector('[data-external-supply]'),!['supply','purchase'].includes(kind));
    hide(form.querySelector('[data-external-supply-details]'),!stage.value);
    hide(form.querySelector('[data-external-landed]'),!supplyPrices.has(stage.value));
    hide(form.querySelector('[data-external-costs]'),kind!=='purchase'&&!supplyPrices.has(stage.value));
    hide(form.querySelector('[data-external-payment-hint]'),kind==='supply');
    for(const name of ['paid_amount','payment_status','payment_basis','fulfillment_status'])hide(form.elements[name].closest('label'),kind==='supply');
    for(const name of ['amount','currency'])hide(form.elements[name].closest('label'),kind==='supply'&&!supplyPrices.has(stage.value));
    form.elements.occurred_on.required=['received','stock_count','allocated','reused'].includes(stage.value);
    form.elements.external_reference.required=['purchase','received'].includes(stage.value);
    form.elements.related_record_id.required=stage.value==='received';
    form.elements.supply_location.required=Boolean(stage.value);
    form.elements.supply_basket.required=Boolean(stage.value&&stage.value!=='stock_count');
    form.querySelector('[data-external-add-item]').textContent=kind==='supply'?'Add supply item':'Add purchased item';
    for(const line of form.querySelectorAll('.external-item')){
      hide(line.querySelector('[name="unit"]').closest('label'),!stage.value);
      line.querySelector('[name="quantity"]').min=zeroAllowed.has(stage.value)?'0':'0.0001';
      hide(line.querySelector('[name="unit_price"]').closest('label'),Boolean(stage.value&&!supplyPrices.has(stage.value)));
    }
  }
  function form(r=null, initialKind='purchase'){
    const state=h.state(),selected=new Set((r?.evidence||[]).map(e=>e.kind+':'+e.target));
    const documents=Object.values(state.documents||{}),paths=new Set(documents.flatMap(d=>d.versions.map(v=>v.path)));
    const evidence=[...documents.flatMap(d=>d.versions.map(v=>({kind:'document',target:d.id+'@'+v.version,label:d.title+' · v'+v.version}))),...h.artifacts().filter(a=>!paths.has(a.path)).map(a=>({kind:'artifact',target:a.path,label:a.title||a.path}))];
    formModal(r?'Edit external record':'Add external record','external-record-form',`<input type="hidden" name="id" value="${esc(r?.id||'')}"><input type="hidden" name="key" value="${esc(r?.key||'')}"><input type="hidden" name="expected_revision" value="${r?.revision||0}">${input('Record title','title',r?.title||'','text','required maxlength="500"')}<div class="form-grid">${select('Exchange type','kind',r?.kind||initialKind,kinds)}${select('Direction','direction',r?.direction||(initialKind==='supply'?'incoming':'outgoing'),{incoming:'Incoming to the team',outgoing:'Outgoing from the team'})}${input('Outside party','counterparty',r?.counterparty||'')}${input('Order / transfer reference','external_reference',r?.external_reference||'')}${input('Exchange date (if known)','occurred_on',r?.occurred_on||'','date')}${select('Record state','status',r?.status||(initialKind==='supply'?'recorded':'needs_review'),{needs_review:'Needs details',recorded:'Recorded',void:'Void incorrect / duplicate record'})}${input('Documented total (including tax / shipping)','amount',r?.amount??'','number','min="0" step="any"')}${input('Amount actually paid (for partial payments)','paid_amount',r?.paid_amount??'','number','min="0" step="any"')}${input('Currency (three letters)','currency',r?.currency||'','text','maxlength="3"')}${select('Payment status','payment_status',r?.payment_status||'unknown',payments)}${select('Delivery / transfer status','fulfillment_status',r?.fulfillment_status||'unknown',fulfillments)}${select('Related exchange (optional)','related_record_id',r?.related_record_id||'',{'':'None',...Object.fromEntries(rows().filter(e=>e.id!==r?.id).map(e=>[e.id,e.title]))})}</div>${supplyFields(r?.supply)}<fieldset data-external-costs><legend>Purchase charges and discounts</legend><p class="field-hint">Record invoice charges separately. Blank means unknown; enter 0 only when confirmed. A complete breakdown must match the documented total. Shared costs are allocated to items by value.</p><div class="form-grid">${Object.entries(costLabels).map(([key,label])=>input(label,'cost_'+key,r?.cost_breakdown?.[key]??'','number','min="0" step="any"')).join('')}</div></fieldset><label>Payment evidence / human confirmation<textarea name="payment_basis" aria-label="Payment evidence / human confirmation" rows="3">${esc(r?.payment_basis||'')}</textarea></label><p class="field-hint" data-external-payment-hint>Mark paid only when evidence or an explicit human confirmation supports it. Unknown fields can stay blank. Paid spending is calculated from confirmed payments, once per exchange.</p><label>Summary<textarea name="summary" aria-label="Summary" rows="3">${esc(r?.summary||'')}</textarea></label><label>Evidence (select one or more; Ctrl/Cmd to select multiple)<select name="evidence" aria-label="Evidence" multiple size="6" required>${evidence.map(e=>`<option value="${esc(JSON.stringify(e))}" ${selected.has(e.kind+':'+e.target)?'selected':''}>${esc(e.label)}</option>`).join('')}</select></label><fieldset><legend>Linked items</legend><div id="external-items">${(r?.items||[]).map(itemFields).join('')}</div><button type="button" class="button" data-external-add-item>Add purchased item</button></fieldset>`);
    const f=document.getElementById('external-record-form');f.dataset.slug=state.slug;f._requestId=crypto.randomUUID();f._original=r?structuredClone(r):null;
    updateSupplyForm(f);
  }
  async function click(el){
    if(el.hasAttribute('data-external-new'))form(null,el.dataset.externalNew==='supply'?'supply':'purchase');
    else if(el.dataset.externalEdit){const r=await api(`/api/projects/${h.state().slug}/external-records/${el.dataset.externalEdit}`);form(r);}
    else if(el.hasAttribute('data-external-add-item')){
      const items=document.getElementById('external-items');items.insertAdjacentHTML('beforeend',itemFields());updateSupplyForm(items.closest('form'));
    }
    else if(el.hasAttribute('data-external-remove-item'))el.closest('.external-item').remove();
    else if(el.dataset.externalPage){pref().page=Number(el.dataset.externalPage);render();}
    else if(el.dataset.externalCopy){const r=JSON.parse(el.dataset.externalCopy),link=`${location.origin}/?project=${encodeURIComponent(r.slug)}#external/${r.target}`;try{await navigator.clipboard.writeText(link);toast('External record link copied');}catch{formModal('Copy external record link','copy-external-form',input('Record link','link',link,'text','readonly'));}}
    else return false;
    return true;
  }
  function change(el){
    if(el.name==='kind'&&el.closest('#external-record-form')){
      el.form.elements.direction.value=['purchase','payment'].includes(el.value)?'outgoing':'incoming';
      if(el.value==='supply'&&el.form.elements.supply_stage.value==='purchase')el.form.elements.supply_stage.value='need';
      updateSupplyForm(el.form);return true;
    }
    if(el.name==='supply_stage'&&el.closest('#external-record-form')){
      if(el.value==='purchase'){el.form.elements.kind.value='purchase';el.form.elements.direction.value='outgoing';}
      updateSupplyForm(el.form);return true;
    }
    if(el.hasAttribute('data-external-filter')){pref().kind=el.value;pref().page=1;render();return true;}
    if(el.hasAttribute('data-external-part')){
      const part=h.state().parts.find(p=>p.id===el.value),row=el.closest('.external-item');
      const stage=el.form.elements.supply_stage.value;
      if(part)for(const [field,value] of Object.entries({item_name:part.name,quantity:stage?'':part.quantity,
        unit_price:stage?'':part.unit_price,unit:part.unit||'each',specification:part.specification,url:part.url}))row.querySelector(`[name="${field}"]`).value=value??'';
      return true;
    }
    return false;
  }
  function onInput(el){if(!el.hasAttribute('data-external-query'))return;pref().query=el.value;pref().page=1;const pos=el.selectionStart;render();const next=document.querySelector('[data-external-query]');next.focus();next.setSelectionRange(pos,pos);}
  async function submit(f,data){
    if(f.getAttribute('id')!=='external-record-form')return false;
    const stage=data.supply_stage;
    const track=stage?{stage,basket:data.supply_basket,location:data.supply_location,milestone_id:data.supply_milestone_id,
      dispatch_on:data.supply_dispatch_on,arrival_on:data.supply_arrival_on,expires_on:data.supply_expires_on,
      landed_total_confirmed:supplyPrices.has(stage)&&f.elements.supply_landed.checked}:null;
    const pricing=data.kind!=='supply'||supplyPrices.has(stage);
    const payload={...data,expected_revision:Number(data.expected_revision),request_id:f._requestId,
      supply:track,amount:pricing?data.amount:null,
      cost_breakdown:Object.fromEntries(Object.keys(costLabels).map(key=>[key,pricing?data['cost_'+key]||null:null])),
      evidence:new FormData(f).getAll('evidence').map(v=>JSON.parse(v)),items:[...f.querySelectorAll('.external-item')].map(row=>{
        const get=n=>row.querySelector(`[name="${n}"]`).value;
        return {part_id:get('part_id'),name:get('item_name'),quantity:get('quantity'),unit_price:(!stage||supplyPrices.has(stage))?get('unit_price')||null:null,
          specification:get('specification'),url:get('url'),...(stage?{unit:get('unit')}:{})};
      })};
    for(const key of Object.keys(payload))if(key.startsWith('supply_'))delete payload[key];
    const signature=JSON.stringify(payload);if(f._signature&&f._signature!==signature){f._requestId=crypto.randomUUID();payload.request_id=f._requestId;}f._signature=JSON.stringify(payload);
    const row=await api(`/api/projects/${f.dataset.slug}/external-records`,payload);
    if(h.state().slug===f.dataset.slug){await refresh(true);closeModal();await openContext({...ref(row),slug:f.dataset.slug});}
    toast(f._original && row.revision===f._original.revision?'No changes to save.':`External record saved · ${externalChangeSummary(f._original?.history.at(-1)?.fields,row.history.at(-1)?.fields || row)}`);return true;
  }
  return {page,context,partCosts,click,change,onInput,submit,activity:a=>externalActivity(a,h.state().external_records || {})};
}
