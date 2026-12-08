export function createRequirementAmendmentUI(h) {
  const s=()=>h.state(),esc=h.esc;
  const row=id=>s().requirements.find(r=>r.id===id);
  let pickerRecords=[];
  const pending=id=>Object.values(s().requirement_amendments||{}).filter(p=>p.requirement_id===id&&p.status==='pending');
  const referenceKey=r=>r.kind+':'+r.target;
  const kindName=k=>({decision:'Decision',document:'Document',artifact:'File'}[k]||k);
  function references(){
    const items=[...(s().decisions||[]).filter(d=>d.status==='answered').slice().reverse().map(d=>({
      ref:{kind:'decision',target:d.id,label:d.headline},search:[d.headline,d.id,d.answer,d.summary,d.answered_at].join(' '),
      detail:d.answer||d.summary||''})),
      ...Object.entries(s().file_references||{}).map(([key,r])=>({ref:{kind:r.kind||(r.document_id?'document':'artifact'),
        target:r.target||(r.document_id?r.document_id+'@'+r.document_version:r.path),
        label:[r.file_key,r.canonical_title||r.title||r.path].filter(Boolean).join(' · ')},
        search:[key,r.file_key,r.canonical_title,r.title,r.path,r.target,r.document_id].join(' '),detail:r.path||r.target||''}))];
    return [...new Map(items.filter(x=>x.ref.target&&['decision','artifact','document'].includes(x.ref.kind))
      .map(x=>[referenceKey(x.ref),x])).values()];
  }
  function options(items,selected=''){
    return '<option value="">Choose the saved record</option>'+items.map(x=>{
      const value=JSON.stringify(x.ref);return `<option value="${esc(value)}" ${value===selected?'selected':''}>${esc(kindName(x.ref.kind)+' · '+x.ref.label+' · '+x.ref.target)}</option>`;
    }).join('');
  }
  function filterReferences(form){
    const select=form.querySelector('[name="acceptance_reference"]'),selected=select.value;
    const words=form.querySelector('[data-amendment-reference-search]').value.trim().toLocaleLowerCase().split(/\s+/).filter(Boolean);
    const kind=form.querySelector('[data-amendment-reference-kind]').value;
    const matches=pickerRecords.filter(x=>(!kind||x.ref.kind===kind)&&words.every(w=>(x.search+' '+x.ref.target+' '+x.ref.label).toLocaleLowerCase().includes(w)));
    const visible=matches.slice(0,100),retained=selected&&pickerRecords.find(x=>JSON.stringify(x.ref)===selected);
    if(retained&&!visible.includes(retained))visible.unshift(retained);
    select.innerHTML=options(visible,selected);
    if(!selected)select.value='';
    form.querySelector('[data-amendment-reference-count]').textContent=
      `${matches.length} matching record${matches.length===1?'':'s'}.`+(matches.length>100?' Showing the first 100; refine your search.':'')+
      (retained&&!matches.slice(0,100).includes(retained)?' Your selected record is kept.':'');
  }
  function previewReference(form){
    const selected=form.querySelector('[name="acceptance_reference"]').value;
    const item=pickerRecords.find(x=>JSON.stringify(x.ref)===selected),preview=form.querySelector('[data-amendment-evidence-preview]');
    preview.hidden=!item;
    preview.querySelector('[data-amendment-evidence-title]').textContent=item?kindName(item.ref.kind)+' · '+item.ref.label+' · '+item.ref.target:'';
    preview.querySelector('[data-amendment-evidence-text]').textContent=item?.detail||'';
  }
  function open(id,proposalId,fresh=false){const r=row(id);if(!r)return;
    const proposals=pending(id);
    if(!proposalId&&!fresh){
      if(proposals.length===1)proposalId=proposals[0].id;
      else if(proposals.length>1){
        h.formModal('Choose a prepared amendment','requirement-amendment-choice-form',`
          <input type="hidden" name="id" value="${esc(id)}"><p>There are several prepared changes. Choose the exact amendment to review.</p>
          ${proposals.map(p=>`<label><input type="radio" name="amendment_id" value="${esc(p.id)}" required><span>${esc(p.text)} — ${esc(p.reason)}</span></label>`).join('')}
          <button type="button" class="button" data-requirement-new="${esc(id)}">Prepare a different change</button>`,'Review selected amendment');
        return;
      }
    }
    const p=s().requirement_amendments?.[proposalId];
    if(proposalId&&(!p||p.requirement_id!==id||p.status!=='pending')){h.toast('This prepared amendment is no longer available. Reopen the current requirement.',true);return;}
    pickerRecords=references();
    const preferred=new Set((p?.references||[]).map(referenceKey));
    pickerRecords.sort((a,b)=>Number(preferred.has(referenceKey(b.ref)))-Number(preferred.has(referenceKey(a.ref))));
    const refs=pickerRecords;
    const existing=r.status==='accepted',ready=p?.readiness==='ready'&&!p?.stale;
    h.formModal(p?'Review requirement amendment':'Amend requirement wording','requirement-amendment-form',`
      <input type="hidden" name="id" value="${esc(id)}"><input type="hidden" name="expected_content_token" value="${esc(r.content_token)}"><input type="hidden" name="amendment_id" value="${esc(p?.id||'')}"><input type="hidden" name="request_id" value="${crypto.randomUUID()}">
      <p>Accepting records the reviewed wording in the current requirement under the same ID and preserves its previous version.</p>${p?.stale?'<p class="notice">The canonical requirement changed. Compare this earlier proposal with the current wording before preparing a fresh amendment.</p>':''}
      ${p?'<p class="notice">The prepared amendment is loaded below. Review its revised wording and verification before recording it.</p>':''}
      ${!p&&proposals.length?`<p>A prepared amendment already exists for this requirement.</p><button type="button" class="button" data-requirement-amend="${esc(id)}">Review prepared amendment${proposals.length>1?'s':''}</button>`:''}
      <details><summary>Current wording and verification</summary>${h.richText(r.text)}<p><strong>Verification</strong></p>${h.richText(r.verification)}</details>
      <label>Revised requirement<textarea name="text" rows="5" required ${p?'readonly':''}>${esc(p?.text||r.text)}</textarea></label>
      <label>How completion is verified<textarea name="verification" rows="4" required ${p?'readonly':''}>${esc(p?.verification||r.verification)}</textarea></label>
      <label>Reason for this amendment<textarea name="reason" rows="3" required ${p?'readonly':''}>${esc(p?.reason||'')}</textarea></label>
      ${p?h.referenceLinks(p.references):''}${p?`<button type="button" class="button" data-requirement-dismiss="${esc(p.id)}">Retain current requirement</button><button type="button" class="button" data-requirement-new="${esc(id)}">Prepare a different change</button>`:''}${p?.open_questions?`<p class="notice">${esc(p.open_questions)}</p>`:''}
      <label>Scope status<select name="mode" data-amendment-mode><option value="needs_review">Save revised wording for scope review</option>${ready?'<option value="accept">Accept this reviewed amendment as agreed scope</option>':''}${existing&&!p?.stale?'<option value="preserve_acceptance">Record wording that was already accepted</option>':''}</select></label>
      <fieldset data-amendment-acceptance hidden><legend>Existing acceptance</legend><p>Use this only to record the wording already covered by a saved acceptance.</p><label>Acceptance note<textarea name="acceptance_note" rows="3">${esc(r.review_note||'')}</textarea></label>
        <label>Search saved acceptance or evidence<input type="search" data-amendment-reference-search placeholder="Title, record ID, file path, or saved answer" autocomplete="off"></label>
        <label>Record type<select data-amendment-reference-kind><option value="">All records</option><option value="decision">Decisions</option><option value="document">Documents</option><option value="artifact">Files</option></select></label>
        <p class="field-hint" data-amendment-reference-count role="status" aria-live="polite">${refs.length} matching records.${refs.length>100?' Showing the first 100; refine your search.':''}</p>
        <label>Saved acceptance or evidence<select name="acceptance_reference">${options(refs.slice(0,100))}</select></label>
        <details data-amendment-evidence-preview hidden><summary>Inspect selected saved record</summary><p data-amendment-evidence-title></p><p data-amendment-evidence-text style="white-space:pre-wrap"></p></details>
      </fieldset>
      <p class="field-hint">Scope acceptance and demonstrated performance remain separate. Saving coordinates affected work; it does not start equipment or tests.</p>`,'Record amendment');
  }
  function panel(){const items=Object.values(s().requirement_amendments||{}).filter(p=>p.status==='pending');if(!items.length)return '';
    return `<section class="requirement-amendments"><h2>Proposed requirement amendments</h2>${items.map(p=>`<article class="panel"><p class="field-hint">Existing requirement · ${esc(row(p.requirement_id)?.status||'Unavailable')} · ${p.stale?'A newer saved version needs reassessment':esc(p.readiness)}</p><h3>${esc(p.text)}</h3><p><strong>Verification</strong></p>${h.richText(p.verification)}${h.richText(p.reason)}${h.referenceLinks(p.references)}<button class="button" data-requirement-amend="${esc(p.requirement_id)}" data-amendment-id="${esc(p.id)}" ${p.stale?'disabled':''}>Review amendment</button></article>`).join('')}</section>`;}
  function action(r,snapshot){if(snapshot.execution_model!=='outcomes'||snapshot.slug!==s().slug)return '';
    const prepared=pending(r.id).length;
    return `<button class="button" data-requirement-amend="${esc(r.id)}">${prepared?'Review prepared amendment'+(prepared>1?'s':''):'Amend wording or verification'}</button>${prepared?`<button class="text-button" data-requirement-new="${esc(r.id)}">Prepare a different change</button>`:''}`;}
  function history(r){return r.content_history?.length?`<details><summary>Requirement wording history · ${r.content_history.length}</summary>${r.content_history.slice().reverse().map(v=>`<section><p class="field-hint">${esc(h.timestamp(v.amended_at))} · ${esc(v.amended_by)}</p>${h.richText(v.reason)}<h4>Earlier wording</h4>${h.richText(v.text)}<h4>Earlier verification</h4>${h.richText(v.verification)}<p>Scope status: ${esc(v.status)}</p>${v.review_note?h.richText(v.review_note):''}</section>`).join('')}</details>`:'';}
  function input(el){if(!el.hasAttribute('data-amendment-reference-search'))return false;filterReferences(el.form);return true;}
  function change(el){
    if(el.hasAttribute('data-amendment-reference-kind')){filterReferences(el.form);return true;}
    if(el.name==='acceptance_reference'&&el.form?.getAttribute('id')==='requirement-amendment-form'){previewReference(el.form);return true;}
    if(!el.hasAttribute('data-amendment-mode'))return false;
    const fields=el.form.querySelector('[data-amendment-acceptance]'),active=el.value==='preserve_acceptance';fields.hidden=!active;
    for(const control of fields.querySelectorAll('[name="acceptance_note"],[name="acceptance_reference"]'))control.required=active;
    if(active){filterReferences(el.form);previewReference(el.form);}return true;
  }
  function click(el){if(el.dataset.requirementNew){open(el.dataset.requirementNew,undefined,true);return true;}if(el.dataset.requirementDismiss){const p=s().requirement_amendments[el.dataset.requirementDismiss],r=row(p.requirement_id);h.formModal('Retain current requirement','requirement-dismiss-form',`<input type="hidden" name="amendment_id" value="${esc(p.id)}"><input type="hidden" name="expected_content_token" value="${esc(r.content_token)}"><label>Reason<textarea name="reason" required rows="3"></textarea></label>`,'Retain current requirement');return true;}if(!el.dataset.requirementAmend)return false;open(el.dataset.requirementAmend,el.dataset.amendmentId);return true;}
  async function submit(form,data){if(form.getAttribute('id')==='requirement-amendment-choice-form'){open(data.id,data.amendment_id);return true;}if(form.getAttribute('id')==='requirement-dismiss-form'){await h.api(`/api/projects/${s().slug}/actions`,{...data,action:'requirement.amendment.dismiss'});h.closeModal();await h.refresh(true);return true;}if(form.getAttribute('id')!=='requirement-amendment-form')return false;
    const current=row(data.id);
    if(current&&data.text?.trim()===current.text.trim()&&data.verification?.trim()===current.verification.trim()){
      throw new Error(pending(data.id).length?'This form still contains the current requirement. Open Review prepared amendment to load the proposed wording.':'Change the requirement wording or verification before recording an amendment.');
    }
    const payload={action:'requirement.amend',id:data.id,request_id:data.request_id,expected_content_token:data.expected_content_token,
      text:data.text,verification:data.verification,reason:data.reason,mode:data.mode,acceptance_note:data.acceptance_note,
      acceptance_references:data.acceptance_reference?[JSON.parse(data.acceptance_reference)]:[]};
    if(data.amendment_id)payload.amendment_id=data.amendment_id;
    await h.api(`/api/projects/${s().slug}/actions`,payload);h.closeModal();await h.refresh(true);h.toast('Requirement wording and history saved.');return true;}
  return {panel,action,history,input,change,click,submit};
}
