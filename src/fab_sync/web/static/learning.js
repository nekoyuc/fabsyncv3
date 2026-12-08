// Human learning pairs. Replay only reads the latest completed snapshot.
export function createLearningUI(h) {
  const {esc, api, render, modal, mountModel, toast}=h;
  const richText=value=>h.renderText(value,record?'learning/reviews/'+record.lesson_id+'.json':'learning/README.md');
  let rows=null, record=null, mode='review', step=0, sources=null, busy=false, loadError='', request=0;
  const cacheKey=id=>'fabsync-learning-draft:'+id;
  const clone=v=>JSON.parse(JSON.stringify(v));
  const pretty=v=>String(v).replaceAll('_',' ').replace(/^./,c=>c.toUpperCase());
  const labels={accepted:'Use within this scope',provisional:'Keep provisional',rejected:'Do not adopt'};
  const steps=['Question','Evidence','Reasoning','Conclusion','Lesson'];
  let draft=null, stale=false, draftRevision=0;
  function cache() {
    if(!record || !draft)return;
    try {sessionStorage.setItem(cacheKey(record.lesson_id),JSON.stringify({revision:draftRevision,draft}));}catch{}
  }
  function restored() {
    draft=record.draft?clone(record.draft):null;stale=false;draftRevision=record.revision;
    if(!draft)return;
    try {
      const local=JSON.parse(sessionStorage.getItem(cacheKey(record.lesson_id))||'null');
      if(local){draft=local.draft;draftRevision=local.revision;stale=local.revision!==record.revision;}
    }catch{}
  }
  async function refreshList() {
    try {rows=await api('/api/learnings');loadError='';}catch(e){loadError=e.message;}
    render();
  }
  async function open(id, replay=false) {
    cache();const sequence=++request;
    const result=await api('/api/learnings/'+encodeURIComponent(id));
    if(sequence!==request)return;
    record=result;mode=replay?'replay':'review';step=0;restored();render();
  }
  const area=(label,name,value,rows=3)=>`<label for="learning-${name}">${label}</label><textarea id="learning-${name}" data-learning-field="${name}" name="${name}" rows="${rows}" maxlength="20000">${esc(value||'')}</textarea>`;
  const field=(label,name,value)=>`<label for="learning-${name}">${label}</label><input id="learning-${name}" data-learning-field="${name}" name="${name}" value="${esc(value||'')}" maxlength="500">`;
  function evidence(items,replay=false) {
    return `<div class="learning-evidence">${items.map((item,i)=>`<button type="button" class="button" data-learning-evidence="${i}" data-replay="${replay?'1':'0'}">${esc(item.label)}${item.available?'':' · unavailable or changed'}</button>`).join('')||'<p>No registered evidence attached.</p>'}</div>`;
  }
  function profile(assessments,editable=false) {
    return assessments.map((a,i)=>editable?`<fieldset class="learning-quality"><legend>${esc(pretty(a.dimension))}</legend><label>Assessment<input data-quality-index="${i}" data-quality-field="assessment" value="${esc(a.assessment)}" maxlength="12000"></label><label>Basis or uncertainty<textarea data-quality-index="${i}" data-quality-field="reason" rows="2" maxlength="12000">${esc(a.reason||a.basis&& (Array.isArray(a.basis)?a.basis.join('\n'):a.basis)||'')}</textarea></label></fieldset>`:`<div class="learning-quality"><h3>${esc(pretty(a.dimension))}</h3><p>${esc(a.assessment)}</p>${richText(a.reason|| (Array.isArray(a.basis)?a.basis.join('\n'):a.basis)||'Basis not recorded.')}</div>`).join('');
  }
  function summary(lesson) {
    return `<h3>${esc(lesson.title)}</h3>${richText(lesson.claim)}<h3>Next time</h3>${richText(lesson.future_action)}<h3>When to use</h3>${richText((lesson.applies_when||[]).map(v=>'- '+v).join('\n'))}<details><summary>Limitations & quality profile</summary>${richText(lesson.quality_statement||'Quality not assessed.')}<h3>Limits & exceptions</h3>${richText([...(lesson.does_not_establish||[]),...(lesson.known_exceptions||[])].map(v=>'- '+v).join('\n'))}${profile(lesson.quality_assessments||[])}</details>`;
  }
  function replay() {
    const completed=record.latest;
    if(!completed)return '<p>No completed learning exists. Earlier extracted records have not been turned into a human discussion.</p>';
    const bodies=[richText(completed.question),`${richText(completed.account)}${evidence(completed.evidence,true)}`,
      `${richText(completed.reasoning)}${completed.disagreements?'<h3>Unresolved disagreement</h3>'+richText(completed.disagreements):''}`,
      `<p>${esc(labels[completed.disposition])}</p>${richText(completed.conclusion)}`,summary(completed.lesson)];
    return `<p class="field-hint">Read-only replay · completed version ${completed.learning_version} · ${esc(completed.reviewer)}</p><div class="learning-progress" aria-label="Replay progress">${steps.map((name,i)=>`<button type="button" class="${i===step?'active':''}" data-learning-step="${i}" aria-current="${i===step?'step':'false'}">${i+1}. ${name}</button>`).join('')}</div><section class="panel learning-replay" aria-label="Read-only learning replay"><h2>${steps[step]}</h2>${bodies[step]}<div class="button-row"><button type="button" class="button" data-learning-step="${step-1}" ${step===0?'disabled':''}>Previous</button><button type="button" class="button primary" data-learning-step="${step+1}" ${step===4?'disabled':''}>Next</button></div></section>`;
  }
  function history() {
    return record.completions.length?`<details class="learning-history"><summary>Version history (${record.completions.length})</summary>${record.completions.map(c=>`<details><summary>Version ${c.learning_version} · ${esc(c.completed_at)} · ${esc(c.reviewer)}</summary><h3>Reason for review</h3>${richText(c.reason)}<h3>Question</h3>${richText(c.question)}<h3>Account</h3>${richText(c.account)}<h3>Reasoning</h3>${richText(c.reasoning)}<h3>Conclusion</h3><p>${esc(labels[c.disposition])}</p>${richText(c.conclusion)}${c.disagreements?richText(c.disagreements):''}${summary(c.lesson)}</details>`).join('')}</details>`:'';
  }
  function editor() {
    const d=draft;
    const selected=new Set(d.evidence.map(e=>JSON.stringify(e.reference)));
    return `<form id="learning-form" class="learning-form">
      ${stale?'<p class="notice" role="alert">A newer draft was saved elsewhere. Your browser draft is retained. Copy any needed text, then reload the saved learning.</p><button type="button" class="button" data-learning-action="reload">Reload saved learning</button>':''}
      ${record.canonical_changed?'<p class="notice" role="alert">The lesson changed outside this learning. Start from its updated version to reconcile the change. This draft will be retained in history.</p><button type="button" class="button" data-learning-action="restart">Use updated lesson</button>':''}
      ${area('Learning question','question',d.question,2)}
      ${area('Proposed lesson','lesson.claim',d.lesson.claim,3)}
      ${area('What should we do next time?','lesson.future_action',d.lesson.future_action,2)}
      ${area('When does it apply? (one condition per line)','lesson.applies_when',(d.lesson.applies_when||[]).join('\n'),2)}
      <h3>Evidence</h3>${evidence(d.evidence)}
      ${d.background?.length?`<details data-learning-detail="background"><summary>Documentary observations & cases</summary>${d.background.map(b=>`<h3>${esc(b.record.title||b.record.observation_id||b.record.case_id)}</h3>${richText(b.record.finding||b.record.observation||'')}<h3>Recorded interpretation</h3>${richText(b.record.interpretation||'Not recorded.')}<h3>Limits</h3>${richText((b.record.limitations||[]).map(v=>'- '+v).join('\n'))}`).join('')}</details>`:''}
      ${area('What happened? Include corrections to the account.','account',d.account,3)}
      ${area('Reasoning: what supports the lesson, and what remains uncertain?','reasoning',d.reasoning,3)}
      <details data-learning-detail="sources"><summary>Attach registered evidence</summary><p class="field-hint">Choose exact preserved source versions. New originals can be registered through the source import workflow.</p>${sources?`<label>Source versions<select data-learning-sources multiple size="6">${sources.map((s,i)=>`<option value="${i}" ${selected.has(JSON.stringify(s.reference))?'selected':''}>${esc(s.reference.source_id+' · '+s.label+' · '+s.sha256.slice(0,8))}</option>`).join('')}</select></label><div class="button-row"><button type="button" class="button" data-learning-action="attach">Attach selected sources</button><button type="button" class="button" data-learning-action="sources">Refresh source list</button></div>`:'<button type="button" class="button" data-learning-action="sources">Choose sources</button>'}</details>
      <details data-learning-detail="guidance"><summary>Lesson details & quality profile</summary>
      ${field('Lesson title','lesson.title',d.lesson.title)}
      ${area('What does the evidence not establish? (one limit per line)','lesson.does_not_establish',(d.lesson.does_not_establish||[]).join('\n'),2)}
      ${area('Known exceptions (one per line)','lesson.known_exceptions',(d.lesson.known_exceptions||[]).join('\n'),2)}
      ${area('Quality summary','lesson.quality_statement',d.lesson.quality_statement,3)}
      <p class="field-hint">Assess each dimension in words. Unknown is allowed. Acceptance does not increase evidence quality.</p>${profile(d.quality_assessments,true)}</details>
      <details data-learning-detail="disagreements"><summary>Disagreement & revisit reason</summary>${area('Unresolved disagreement','disagreements',d.disagreements,2)}<p>${esc(d.reason)}</p></details>
      ${area('Conclusion and rationale','conclusion',d.conclusion,3)}
      <div class="form-grid"><label for="learning-disposition">Disposition</label><select id="learning-disposition" data-learning-field="disposition" name="disposition">${Object.entries(labels).map(([v,l])=>`<option value="${v}" ${v===d.disposition?'selected':''}>${l}</option>`).join('')}</select>${field('Reviewed by','reviewer',d.reviewer)}</div>
      <p class="field-hint">Completing records your review of the lesson wording, scope and quality profile. Unassessed dimensions may stay unknown.</p>
      <div class="form-error" role="alert"></div><div class="button-row"><button type="submit" class="button" name="operation" value="save" ${busy||stale?'disabled':''}>Save draft</button><button type="submit" class="button primary" name="operation" value="complete" ${busy||stale?'disabled':''}>Complete learning</button></div>
      </form>`;
  }
  function page() {
    if(!rows&&!record){if(!loadError)refreshList();return loadError?`<p role="alert">${esc(loadError)}</p><button class="button" data-learning-action="list">Retry</button>`:'<p>Opening learnings…</p>';}
    if(!record)return `<div class="section-heading"><div><h2>Learning</h2><p>Review one lesson, revisit it as understanding changes, or replay a completed learning.</p></div><button class="button" data-learning-action="new">New learning</button></div><div class="resource-list">${rows.map(r=>`<article class="resource-card"><div><h3>${esc(r.title)}</h3><p>${r.state==='not_started'?'Not reviewed':r.state==='in_progress'?'In progress':'Completed'}${r.disposition?' · '+esc(labels[r.disposition]):''}</p></div><div class="button-row"><button class="button" data-learning-open="${r.lesson_id}">${r.state==='in_progress'?'Continue':'Review'}</button>${r.completion_count?`<button class="button" data-learning-replay="${r.lesson_id}">Replay</button>`:''}</div></article>`).join('')||'<p>No lessons yet. Start a new learning.</p>'}</div>`;
    const editing=mode!=='replay'&&draft;
    return `<div class="section-heading"><div><button class="text-button" data-learning-action="list">← All learnings</button><h2>${esc(editing?draft.lesson.title:record.lesson.title)}</h2><p>${editing?'In progress':mode==='replay'?'Replay':record.latest?'Completed learning':'Not yet reviewed'}</p></div><div class="button-row">${record.latest&&mode!=='replay'?`<button class="button" data-learning-replay="${record.lesson_id}">Replay</button>`:''}${mode==='replay'?`<button class="button" data-learning-open="${record.lesson_id}">Back to review</button>`:''}</div></div>${mode==='replay'?replay():editing?editor():`<section class="panel learning-summary">${record.latest?`<h3>Conclusion</h3><p>${esc(labels[record.latest.disposition])}</p>${richText(record.latest.conclusion)}`:''}${summary(record.lesson)}${record.latest?`<form id="learning-revisit" class="learning-form"><label>Why revisit?<textarea name="reason" required rows="2" maxlength="12000" placeholder="New evidence, a correction, or changed reasoning…"></textarea></label><div class="form-error" role="alert"></div><button class="button primary" type="submit">Revisit learning</button></form>`:'<button class="button primary" data-learning-action="start">Start learning</button>'}</section>`}${history()}`;
  }
  async function action(action,extra={}) {
    const result=await api('/api/learnings/'+record.lesson_id,{action,expected_revision:record.revision,...extra});
    record=result;restored();render();
  }
  async function click(el) {
    if(el.dataset.learningOpen){await open(el.dataset.learningOpen);return true;}
    if(el.dataset.learningReplay){await open(el.dataset.learningReplay,true);return true;}
    if(el.dataset.learningStep!==undefined){step=Math.max(0,Math.min(4,Number(el.dataset.learningStep)));render();return true;}
    if(el.dataset.learningEvidence!==undefined){await showEvidence(Number(el.dataset.learningEvidence),el.dataset.replay==='1');return true;}
    if(!el.dataset.learningAction)return false;
    const op=el.dataset.learningAction;
    if(op==='list'){cache();record=null;draft=null;rows=null;loadError='';request++;await refreshList();}
    else if(op==='start')await action('start');
    else if(op==='restart') {sessionStorage.removeItem(cacheKey(record.lesson_id));await action('restart',{reason:'Reconciled with an externally updated canonical lesson; prior draft preserved.'});}
    else if(op==='reload'){sessionStorage.removeItem(cacheKey(record.lesson_id));await open(record.lesson_id);}
    else if(op==='new'){modal('New learning',`<form id="new-learning-form" class="modal-form"><label>Lesson title<input name="title" required maxlength="500"></label><div class="form-error" role="alert"></div><button type="submit" class="button primary">Start learning</button></form>`);}
    else if(op==='sources'){sources=await api('/api/learnings/sources');render();document.querySelector('[data-learning-detail=sources]').open=true;}
    else if(op==='attach'){
      const selected=[...document.querySelector('[data-learning-sources]').selectedOptions].map(o=>sources[Number(o.value)]);
      // Preserve unresolvable legacy evidence unless explicitly removed in a future review tool.
      draft.evidence=[...draft.evidence.filter(e=>!sources.some(s=>JSON.stringify(s.reference)===JSON.stringify(e.reference))),...clone(selected)];
      cache();await save('save');
    }
    return true;
  }
  function onInput(target) {
    if(!draft||!target.closest('#learning-form'))return;
    if(target.dataset.learningField){const [parent,child]=target.dataset.learningField.split('.');let value=target.value;
      if(child&&['applies_when','does_not_establish','known_exceptions'].includes(child))value=value.split('\n').map(v=>v.trim()).filter(Boolean);
      if(child)draft[parent][child]=value;else draft[parent]=value;
    } else if(target.dataset.qualityIndex!==undefined){
      const a=draft.quality_assessments[Number(target.dataset.qualityIndex)];a[target.dataset.qualityField]=target.value;
    }
    cache();
  }
  async function save(operation) {
    if(stale)throw Error('Reload the saved learning before saving. Your browser draft is retained.');
    if(busy)throw Error('A learning save is already in progress.');
    busy=true;
    document.querySelectorAll('#learning-form button[type=submit]').forEach(button=>button.disabled=true);
    try {
      const body=clone(draft);body.source_references=body.evidence.map(e=>e.reference);
      const result=await api('/api/learnings/'+record.lesson_id,{action:operation,expected_revision:record.revision,draft:body});
      sessionStorage.removeItem(cacheKey(record.lesson_id));record=result;restored();
      toast(operation==='complete'?'Learning completed; lesson and quality profile updated.':'Learning draft saved.');
    }finally{
      busy=false;
      document.querySelectorAll('#learning-form button[type=submit]').forEach(button=>button.disabled=stale);
    }
    render();
  }
  async function submit(form,data,submitter) {
    if(form.id==='new-learning-form'){
      record=await api('/api/learnings',{title:data.title});restored();mode='review';h.closeModal();render();return true;
    }
    if(form.id==='learning-revisit'){await action('revisit',{reason:data.reason});return true;}
    if(form.id!=='learning-form')return false;
    if(stale)throw Error('Reload the saved learning before editing. Your browser draft is retained.');
    await save(submitter?.value||'save');return true;
  }
  async function showEvidence(index,replayMode) {
    const item=(replayMode?record.latest.evidence:draft?.evidence||[])[index];
    const url=`/api/learnings/${record.lesson_id}/evidence/${index}${replayMode?'?replay=1':''}`;
    const suffix=(item.snapshot_path||'').split('.').pop().toLowerCase();
    modal(item.label,`<div class="context-body"><div id="learning-evidence-preview">Opening evidence…</div><p class="field-hint">${esc(item.reference.source_id)} · exact preserved version${item.reference.locator?' · '+esc(item.reference.locator):''}</p></div>`);
    const target=document.getElementById('learning-evidence-preview');
    try {
      const response=await fetch(url);
      if(!response.ok){const error=await response.json();throw Error(error.error);}
      if(['png','jpg','jpeg','webp','svg'].includes(suffix))target.innerHTML=`<img class="full-preview" src="${url}" alt="${esc(item.label)}">`;
      else if(suffix==='pdf')target.innerHTML=`<iframe class="learning-pdf" sandbox src="${url}" title="${esc(item.label)}"></iframe>`;
      else if(['stl','obj','glb','3mf'].includes(suffix)){
        target.className='model-preview';h.setDispose(await mountModel(target,await response.arrayBuffer(),suffix,()=>target.isConnected));
      }else if(['md','txt','json','jsonl','log','py','sh','js','csv','html'].includes(suffix)){
        const body=await response.text();target.innerHTML=['md','txt'].includes(suffix)?h.renderText(body,item.snapshot_path):`<pre class="document-source">${esc(body)}</pre>`;
      }else target.innerHTML=`<p>This format opens in its native application.</p><a class="button" href="${url}" download>Download preserved file</a>`;
    }catch(error){target.innerHTML=`<p role="alert">${esc(error.message)}</p>`;}
  }
  return {page,click,submit,onInput};
}
