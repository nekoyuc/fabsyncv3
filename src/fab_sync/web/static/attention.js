// Presentation of human attention cards; stored instructions remain complete.
export function createAttentionUI(h) {
  const photosByProject=new Map();
  const photoTypes=/\.(?:jpe?g|png|heic|webp|gif|tiff?)$/i;
  const photos=(slug,id)=>photosByProject.get(slug)?.get(id)||[];
  function setPhotos(slug,id,items) {
    if(items.length){
      if(!photosByProject.has(slug))photosByProject.set(slug,new Map());
      photosByProject.get(slug).set(id,items);
      return;
    }
    const project=photosByProject.get(slug);
    project?.delete(id);
    if(project?.size===0)photosByProject.delete(slug);
  }
  function photoList(items,removable=true) {
    return items.length?`<ul class="attention-photo-list">${items.map(({file,id})=>`<li><span>${h.esc(file.name)}</span>${removable?`<button class="text-button" type="button" data-remove-answer-photo="${id}" aria-label="Remove ${h.esc(file.name)}">Remove</button>`:''}</li>`).join('')}</ul>`:'';
  }
  function changePhotos(input) {
    const fields=input.closest('.decision-fields'), slug=h.state().slug, id=fields.dataset.id;
    const added=[...input.files], current=photos(slug,id), limits=h.uploadLimits();
    input.value='';
    if(!added.length)return;
    if(current.length+added.length>limits.max_files)throw new Error(`Attach up to ${limits.max_files} photos per response.`);
    for(const file of added){
      if(!photoTypes.test(file.name))throw new Error(`${file.name}: choose a JPG, PNG, HEIC, WebP, GIF or TIFF photo.`);
      if(!file.size||file.size>limits.max_file_bytes)throw new Error(`${file.name}: choose a nonempty photo up to ${limits.limit_label}.`);
    }
    const items=[...current,...added.map(file=>({file,id:crypto.randomUUID()}))];
    setPhotos(slug,id,items);
    fields.querySelector('[data-answer-photo-list]').innerHTML=photoList(items);
  }
  function clearPhotos(slug,id,submitted=photos(slug,id)) {
    setPhotos(slug,id,photos(slug,id).filter(item=>!submitted.includes(item)));
  }
  function withPhotoLinks(answer,items,slug) {
    if(!items.length)return answer;
    const links=items.map(({file,saved})=>{
      const {id,version}=saved||{id:'0000000000000000',version:1};
      const label=file.name.replace(/[\\\u0060*_\[\]<>]/g,'\\$&');
      return `- [${label}](/api/projects/${encodeURIComponent(slug)}/file?document=${id}&version=${version})`;
    });
    return `${answer}\n\nAttached photos\n\n${links.join('\n')}`;
  }
  async function uploadPhotos(slug,items,progress) {
    for(const item of items){
      if(item.saved)continue;
      const {file,id}=item;
      progress(`Uploading ${file.name}…`);
      item.saved=await h.uploadProjectFile(`/api/projects/${encodeURIComponent(slug)}/documents/upload`,file,{
        operation:'upload',request_id:id,filename:file.name,title:file.name
      },percent=>progress(`Uploading ${file.name} · ${percent}%`));
    }
  }
  function actionStatus(d) {
    const previous=(d.historical_administrative_actions||[]).map(a=>`<p>Revision ${h.esc(a.request_revision)} · ${h.esc(a.stale?'outdated':a.status)} <button type="button" class="button" data-review-administrative="${h.esc(a.id)}">View previous action</button></p>`).join('');
    const history=previous?`<details class="attention-note"><summary>Previous actions</summary>${previous}</details>`:'';
    const a=d.administrative_action;if(!a)return history;
    const receipt=a.receipt;
    return `<section class="attention-note"><h4>${receipt?'Applied with verified receipt':'Proposed action'}</h4><p>${receipt?`Receipt ${h.esc(receipt.id)} · ${h.esc(h.timestamp(receipt.applied_at))}`:'Review the exact changes before applying. Sending a text response does not execute this action.'}</p><button type="button" class="button" data-review-administrative="${h.esc(a.id)}">${receipt?'View receipt and current record':'Review and apply'}</button></section>${history}`;
  }
  async function click(el) {
    if(el.dataset.removeAnswerPhoto){
      const fields=el.closest('.decision-fields'),slug=h.state().slug,id=fields.dataset.id;
      const items=photos(slug,id).filter(item=>item.id!==el.dataset.removeAnswerPhoto);
      setPhotos(slug,id,items);
      fields.querySelector('[data-answer-photo-list]').innerHTML=photoList(items);
      fields.querySelector('[data-answer-photos]').focus({preventScroll:true});
      h.rememberAnswers();
      return true;
    }
    const identity=el.dataset.reviewAdministrative;
    if(identity){
      const slug=h.state().slug,a=await h.api(`/api/projects/${slug}/administrative-actions/${identity}`),o=a.operation,r=a.receipt;
      const changes=o.kind==='effort_grant'?`<dl>${o.base_authorized_total_seconds!=null?`<dt>${o.grant_mode==='additional'?'Additional allowance':'Increase to absolute total'}</dt><dd>${h.esc(o.base_authorized_total_seconds)} + ${h.esc(o.additional_seconds)} = ${h.esc(o.authorized_total_seconds)} seconds</dd>`:''}<dt>Funded cumulative total</dt><dd>${h.esc(o.authorized_total_seconds)} seconds</dd><dt>Revision ceiling</dt><dd>${h.esc(o.revision_ceiling_seconds)} seconds</dd><dt>Consumed effort retained</dt><dd>${h.esc(a.guards.consumed_seconds)} seconds</dd><dt>Available after grant</dt><dd>${h.esc(o.authorized_total_seconds-a.guards.consumed_seconds)} seconds</dd></dl><p>Each model turn remains subject to its separate runtime limit and any narrower assignment restriction.</p>${h.richText(o.stage)}${o.clear_estimate_only?'<p>Explicitly release the estimate-only funding restriction for this approved work stage.</p>':''}`:`<h3>Current evidence assessment</h3>${h.richText(o.exists)}${h.richText(o.changed)}<ul>${o.uncertainties.map(v=>`<li>${h.esc(v)}</li>`).join('')}</ul>${o.workflow_notes.map(v=>`<p>${h.esc(v.activity_key)}: ${h.esc(v.waiting_for)}</p>`).join('')}<p>The original owner report, workflow state and assigned goal are preserved.</p>`;
      const current=r?`<h3>Verified receipt</h3><p>${h.esc(r.id)} · ${h.esc(h.timestamp(r.applied_at))}</p>${o.kind==='effort_grant'?`<p>Account revision ${h.esc(a.current_readback.revision)} · currently funded ${h.esc(a.current_readback.authorized_total_seconds)} seconds. At application: ${h.esc(r.effective_remaining_seconds)} seconds remaining.</p>`:`<p>${h.esc(a.current_readback.record_assessment?.current?'This assessment supplies the current view.':'A newer owner report supersedes this assessment.')}</p>`}`:'';
      const prior=a.prior_approval?`<h3>Existing approval</h3>${h.richText(a.prior_approval.response.answer)}${h.richText(a.prior_approval.instruction.detail)}<p>Applying confirms that these exact changes match this saved approval.</p>`:'';
      h.modal(r?'Applied action and current read-back':'Review action',`<div class="context-body">${h.richText(o.reason)}${changes}${h.referenceLinks(o.references)}${prior}${current}${!r&&a.status==='proposed'?a.stale?'<p class="notice">The request or source record changed. Ask for a fresh proposal before applying.</p>':`<p>Applying saves an audit receipt and a verified response for orchestrator assessment. It does not start the outcome owner.</p><button type="button" class="button primary" data-apply-administrative="${h.esc(identity)}" data-action-slug="${h.esc(slug)}" data-proposal-digest="${h.esc(a.proposal_digest)}" data-adopt-approval="${a.prior_approval?'true':'false'}">${a.prior_approval?'Apply existing approval':'Approve and apply'}</button>`:''}</div>`);
      return true;
    }
    if(el.dataset.applyAdministrative){
      el.disabled=true;
      try{
        const result=await h.api(`/api/projects/${el.dataset.actionSlug}/administrative-actions/${el.dataset.applyAdministrative}/apply`,
          {proposal_digest:el.dataset.proposalDigest,adopt_prior_approval:el.dataset.adoptApproval==='true'});
        h.closeModal();await h.refresh(true);h.toast('Applied and verified · receipt '+result.receipt.id);
      }finally{if(el.isConnected)el.disabled=false;}
      return true;
    }
    return false;
  }
  const plain=value=>{const el=document.createElement('template');el.innerHTML=h.richText(value||'');return (el.content.textContent||'').replace(/\s+/g,' ').trim();};
  const same=(a,b)=>!!plain(a)&&plain(a).toLocaleLowerCase()===plain(b).toLocaleLowerCase();
  function text(value,field,d) {
    const el=document.createElement('template');el.innerHTML=h.richText(value||'',[]);
    const phrases=[...new Set((d.attention_emphasis||[]).filter(p=>p&&p.field===field&&typeof p.text==='string'&&p.text&&String(value||'').includes(p.text)).map(p=>p.text))].slice(0,3);
    const finish=()=>{h.linkFileKeys?.(el.content,d.references||[]);return el.innerHTML;};
    if(!phrases.length)return finish();
    const walker=document.createTreeWalker(el.content,NodeFilter.SHOW_TEXT),nodes=[];
    while(walker.nextNode())if(!walker.currentNode.parentElement?.closest('strong,code,pre,a'))nodes.push(walker.currentNode);
    for(const node of nodes) {
      const source=node.textContent,ranges=[];
      for(const phrase of phrases)for(let at=source.indexOf(phrase);at!==-1;at=source.indexOf(phrase,at+phrase.length))ranges.push({start:at,end:at+phrase.length});
      ranges.sort((a,b)=>a.start-b.start||b.end-a.end);
      if(!ranges.length)continue;
      const fragment=document.createDocumentFragment();let end=0;
      for(const r of ranges) {
        if(r.start<end)continue;
        fragment.append(document.createTextNode(source.slice(end,r.start)));
        const strong=document.createElement('strong');strong.className='attention-core';strong.textContent=source.slice(r.start,r.end);fragment.append(strong);end=r.end;
      }
      fragment.append(document.createTextNode(source.slice(end)));node.replaceWith(fragment);
    }
    return finish();
  }
  function instructions(d) {
    const r=h.request(d),a=d.human_action;
    const when=r.when||a?.when||({next_access:'At your next access.',event:'When the specified event occurs.'}[r.timing])||'';
    const hasReply=!!(d.answer||d.responses?.length);
    const reason=d.followup_reason&&!same(d.followup_reason,d.summary)?`<div class="request-followup"><h4>${hasReply?'Why this follow-up is needed':'What changed'}</h4>${text(d.followup_reason,'reason',d)}</div>`:'';
    // Earlier app-generated assignments used this exact filler when no detail existed.
    const legacyFiller=!!a&&d.detail==='Provide an update when the completion criteria are met, or explain what prevents the action.';
    const fullDetail=d.detail&&!legacyFiller&&![d.summary,d.followup_reason,a?.completion,when].some(v=>same(d.detail,v))?h.richText(d.detail,d.references||[]):'';
    const note=(label,body)=>`<section class="attention-note"><h4>${label}</h4>${body}</section>`;
    const completion=a?.completion&&![d.summary,d.detail,d.followup_reason].some(v=>same(a.completion,v))?note('What completes this request',text(a.completion,'completion',d)):'';
    const timing=when&&![d.summary,d.detail,d.followup_reason,a?.completion].some(v=>same(when,v))?note('Timing',text(when,'when',d)):'';
    const affectedWork=r.affected_work?.length?r.affected_work:a?.affected_work||[];
    const affected=affectedWork.length?note('Used for',`<ul>${affectedWork.map(w=>`<li>${h.esc(w)}</li>`).join('')}</ul>`):'';
    const notes=completion||timing||affected?`<div class="attention-notes">${completion}${timing}${affected}</div>`:'';
    const sources=(d.references||[]).filter(ref=>!(d.instruction_targets||[]).includes(ref.target));
    const links=h.attentionLinks||h.referenceLinks;
    return `<section class="attention-instructions" aria-label="Latest instructions">${r.revision>1?'<div class="eyebrow">Updated request</div>':''}<h3>${h.esc(d.headline)}</h3><div class="attention-lead">${text(d.summary,'summary',d)}</div>${reason}${fullDetail?`<div class="attention-explanation">${fullDetail}</div>`:''}${notes}${h.instructionActions?.(d)||''}${h.reviewRequest?.(d)||''}${actionStatus(d)}${sources.length?`<div class="attention-resources">${links(sources,'Supporting sources')}</div>`:''}</section>`;
  }
  function responseFields(d,draft={}) {
    const disabled=d.review_target_status==='outdated'?'disabled':'';
    const options=d.options||[],previous=draft.choice&&!options.includes(draft.choice)?[draft.choice]:[];
    const names={preference:'Your preference',judgment:'Your assessment',decision:'Your choice',approval:'Your response',input:'Your response'};
    const choices=options.length||previous.length?`<fieldset class="attention-choices"><legend>${names[d.action_type]||'Your choice'}</legend><div class="attention-choice-grid">${[...previous,...options,''].map(option=>`<label class="attention-choice"><input type="radio" name="attention-choice-${h.esc(d.id)}" data-answer-choice value="${h.esc(option)}" ${(draft.choice||'')===option?'checked':''} ${disabled}><span>${previous.includes(option)?'<small>Previous choice</small>':''}${h.esc(option||'Write my own response')}</span></label>`).join('')}</div></fieldset>`:'';
    const reporting=!d.administrative_action&&options.some(v=>/^applied/i.test(v))?'<p class="field-hint">These choices report an action already performed. Sending a response does not execute it.</p>':'';
    const photoField=h.uploadLimits?.().streaming?`<label class="attention-photo-picker">Attach photos<input data-answer-photos type="file" accept="image/*,.heic" multiple ${disabled}></label><div data-answer-photo-list aria-live="polite">${photoList(photos(h.state().slug,d.id),!disabled)}</div>`:'';
    return `${choices}${reporting}<label class="attention-response-label">${choices?'Anything to add? (optional)':'Your response'}<textarea name="answer" rows="4" maxlength="12000" ${disabled} placeholder="${choices?'Add any conditions, questions or context…':'Share the requested input, your judgment, or what prevents you from answering…'}">${h.esc(draft.answer||'')}</textarea></label>${photoField}`;
  }
  function responseValue(fields) {
    return {choice:fields.querySelector('[data-answer-choice]:checked')?.value||fields.querySelector('select[name="choice"]')?.value||'',
      answer:fields.querySelector('textarea[name="answer"]')?.value||''};
  }
  function history(d) {
    const r=h.request(d),groups=new Map(),put=(revision,kind,item)=>{const key=Number(revision)||1;if(!groups.has(key))groups.set(key,{instructions:[],responses:[],assessments:[]});groups.get(key)[kind].push(item);};
    const responses=d.responses||(d.answer?[{revision:1,answer:d.answer,at:d.answered_at}]:[]);
    for(const i of d.instruction_history||[])if(i.revision<r.revision)put(i.revision,'instructions',i);
    for(const response of responses)if(!(r.state!=='needs_input'&&response===responses.at(-1)))put(response.revision,'responses',response);
    for(const a of d.assessments||[])if(!(a.revision===r.revision&&same(a.reason,d.followup_reason)))put(a.revision,'assessments',a);
    if(!groups.size)return '';
    const newest=items=>items.slice().sort((a,b)=>String(b.at||'').localeCompare(String(a.at||'')));
    const renderInstruction=i=>{
      const sameWords=same(i.headline,d.headline)&&same(i.summary,d.summary)&&same(i.detail,d.detail)&&JSON.stringify(i.options||[])===JSON.stringify(d.options||[])&&JSON.stringify(i.human_action||{})===JSON.stringify(d.human_action||{})&&(i.request_when||'')===(d.request_when||'');
      return `<div class="history-instructions">${sameWords?'<p>The instruction wording matches the latest revision.</p>':`<strong>${h.esc(i.headline)}</strong>${h.richText(i.summary,i.references||[])}${i.detail&&!same(i.detail,i.summary)?h.richText(i.detail,i.references||[]):''}${i.options?.length?`<p><b>Options:</b> ${i.options.map(h.esc).join(' · ')}</p>`:''}${i.request_when?`<p><b>When:</b> ${h.esc(i.request_when)}</p>`:''}${i.human_action?.completion?`<p><b>Provide:</b> ${h.esc(i.human_action.completion)}</p>`:''}`}${i.reason&&!same(i.reason,d.followup_reason)?`<p>Reason: ${h.esc(i.reason)}</p>`:''}${h.referenceLinks(i.references)}</div>`;
    };
    const body=[...groups].sort(([a],[b])=>b-a).map(([revision,g])=>`<section data-history-revision="${revision}"><h4>Revision ${revision}</h4>${g.instructions[0]?.at?`<time>${h.esc(h.timestamp(g.instructions[0].at))}</time>`:''}${newest(g.instructions).map(renderInstruction).join('')}${newest(g.responses).map(a=>`<div class="history-response"><h5>Your response</h5><time>${h.esc(h.timestamp(a.at))}</time>${h.richText(a.answer)}</div>`).join('')}${newest(g.assessments).map(a=>`<div class="history-assessment"><h5>${h.esc({resolve:'Resolved',withdraw:'Withdrawn',refresh:'Follow-up requested',defer:'Deferred request'}[a.action]||a.action)}</h5><time>${h.esc(h.timestamp(a.at))}</time>${!g.instructions.some(i=>same(i.reason,a.reason))&&!same(a.reason,d.followup_reason)?h.richText(a.reason):''}${h.referenceLinks(a.references)}</div>`).join('')}</section>`).join('');
    return `<details class="request-history attention-history" ${h.disclosure('attention-history',d.id)}><summary>Request history</summary>${body}</details>`;
  }
  function support(d) {
    const related=h.related(d);
    return related?.length?`<details class="attention-provenance" ${h.disclosure('attention-provenance',d.id)}><summary>Where this request is used · ${related.length}</summary>${(h.attentionLinks||h.referenceLinks)(related,'Linked records')}</details>`:'';
  }
  return {instructions,responseFields,responseValue,history,support,click,photos,photoList,changePhotos,clearPhotos,withPhotoLinks,uploadPhotos};
}
