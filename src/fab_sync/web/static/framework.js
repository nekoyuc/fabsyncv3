// One shared baseline for humans and agents; progress and agreement stay separate.
export function createFrameworkUI(h) {
  const fields = {purpose:'Why this project matters', scope:'Scope, boundaries & unresolved choices',
    priorities:'Priorities & tradeoffs', resources:'Resource limits & effort policy', checkpoint:'Next review checkpoint'};
  const get = () => h.state().framework || {revision:0,content:{goals:[],sources:[]}};
  const agreed = () => !!get().revision && get().aligned_revision === get().revision;
  const status = () => agreed() ? `Approved · revision ${get().revision}` : get().revision ? `Draft · revision ${get().revision}` : 'Framework not agreed';
  const copy = text => `<div class="framework-copy">${h.richText(text || 'Not recorded yet.')}</div>`;
  const disclosure = key => h.disclosure('framework', key);
  const scopeLabel = value => ({accepted:'accepted',proposed:'proposed',needs_review:'needs clarification',retired:'retired'}[value] || value.replaceAll('_',' '));
  const proposalActions = p => `<div class="button-row"><button class="button primary" data-framework-action="approve-proposal" data-framework-revision="${p.based_on_revision}" data-framework-token="${h.esc(p.token)}" ${p.token?'':'disabled'}>Approve proposed framework</button><button class="button" data-framework-action="adopt-proposal" data-framework-revision="${p.based_on_revision}" data-framework-token="${h.esc(p.token)}" ${p.token?'':'disabled'}>Save as draft</button><button class="button" data-framework-action="dismiss-proposal" data-framework-revision="${p.based_on_revision}" data-framework-token="${h.esc(p.token)}" ${p.token?'':'disabled'}>Dismiss proposal</button></div>`;
  function requestReview(d) {
    if(!d.review_target)return '';
    const status=d.review_target_status;
    if(status==='current')return `<div class="review-effect"><button class="button primary" data-framework-action="review-proposal" data-framework-token="${h.esc(d.review_target.token)}">Review proposed framework</button></div>`;
    if(status==='adopted')return agreed()?'<p class="notice">This framework version is approved.</p>':'<div class="review-effect"><button class="button" data-route="framework">Review saved framework</button></div>';
    return '<p class="notice">The proposal linked to these instructions has changed. The team needs to refresh this request before it can be answered.</p>';
  }
  function deliveryNotice() {
    const d=get().review_delivery;
    if(d?.status!=='blocked')return '';
    return `<section class="panel notice" role="status"><h3>Framework review could not be delivered</h3><p>${h.esc(d.error)}</p><p>Completed work and the proposed review are saved. The updated proposal and its human requests were not issued together.</p><div class="button-row"><button class="button" data-framework-action="retry-review" data-framework-delivery="${h.esc(d.id)}" data-framework-revision="${get().revision}">Retry saved review</button><button class="button" data-action="chat-orchestrator">Open orchestrator</button></div></section>`;
  }
  function draftApproval() {
    const f=get();
    if(agreed()||f.proposal||!f.revision)return '';
    return `<section class="panel framework-approval"><h2>Approve this draft</h2><p>Approve this version as the project’s working direction, or edit it first.</p><button class="button primary" data-framework-action="approve" data-framework-revision="${f.revision}" data-framework-hash="${h.esc(f.content_hash)}" ${h.available()?'':'disabled'}>Approve framework</button></section>`;
  }
  function proposalHistory() {
    const rows=get().proposal_history||[];
    return rows.length?`<details class="panel"><summary>Proposal history · ${rows.length}</summary>${[...rows].reverse().map(p=>`<details><summary>${h.esc(p.status.replaceAll('_',' '))} · ${h.esc(h.timestamp(p.resolved_at))}</summary>${copy(p.reason)}${content(p.content,false,'proposal:'+p.token)}</details>`).join('')}</details>`:'';
  }
  function banner() {
    return `<section class="framework-banner" aria-label="Shared project direction"><div><strong>Project framework</strong><span>${h.esc(status())}${agreed()&&get().needs_coordination_review?' · Priority review due':''} · Maintained by the orchestrator</span></div><button class="button" data-route="framework">Review framework ${h.icon('arrow')}</button></section>`;
  }
  function summary() {
    const f=get(), c=f.content;
    return `<section class="panel framework-summary" aria-label="Project purpose and goals"><div class="section-heading"><div><div class="eyebrow">SHARED PROJECT FRAMEWORK</div><h2>Why we’re doing this</h2></div><span class="readiness">${h.esc(status())}</span></div>${copy(c.purpose)}${c.goals.length?`<ol class="framework-goal-index">${c.goals.map(g=>`<li><strong>${h.esc(g.title)}</strong></li>`).join('')}</ol>`:'<p>Establish the purpose, outcomes, validation and resource priorities before starting channel work.</p>'}<div class="framework-checkpoint"><strong>Next checkpoint</strong>${copy((c.checkpoint||'').split('\n')[0])}</div><div class="button-row"><button class="button primary" data-route="framework">Review goals, requirements & validation ${h.icon('arrow')}</button><small>Maintained by the orchestrator · ${agreed()?'Scope acceptance and validation are recorded separately.':'This draft needs your approval before dependent delivery work.'}</small></div></section>`;
  }
  function goal(g, live) {
    const reqs=g.requirement_ids.map(id=>h.state().requirements.find(r=>r.id===id)).filter(Boolean);
    return `<article class="panel framework-goal"><div class="framework-meta">Goal ${h.esc(g.id)}</div><h3>${h.esc(g.title)}</h3>${copy(g.outcome)}<div class="framework-goal-detail"><h4>How we will validate it</h4>${copy(g.validation)}<h4>Linked requirements</h4>${reqs.length?`${reqs.map(r=>`<div class="framework-requirement"><button class="text-button" data-context-ref="${h.esc(JSON.stringify({kind:'requirement',target:r.id}))}">${h.esc(r.text)}</button><span class="framework-scope">${live?'Scope':'Current scope'}: ${h.esc(scopeLabel(r.status))}</span><p><strong>Verification method:</strong> ${h.esc(r.verification)}</p></div>`).join('')}`:'<p>No requirement links yet.</p>'}</div></article>`;
  }
  function sources(c) {
    return `${c.source_note?copy(c.source_note):''}${h.referenceLinks(c.sources,'Source records')}`;
  }
  function content(c,live=false,key='current') {
    return `<section class="panel framework-purpose framework-section" data-section-number="01"><h2>Why this project matters</h2>${copy(c.purpose)}</section><section class="framework-goal-section framework-section" data-section-number="02" aria-label="Project goals"><h2>Goals, requirements & validation</h2><p class="framework-meta framework-scope-help">“Scope: accepted” means agreed work. Completion is verified separately.</p><div class="framework-goals">${c.goals.map(g=>goal(g,live)).join('') || '<p>No goals recorded yet.</p>'}</div></section><div class="framework-direction">${Object.entries(fields).filter(([k])=>k!=='purpose').map(([k,label],index)=>`<section class="panel framework-section" data-section-number="${String(index+3).padStart(2,'0')}"><h2>${label}</h2>${live&&k==='resources'?h.metrics():''}${copy(c[k])}</section>`).join('')}</div>${!live?`<details ${disclosure(key+':sources')}><summary>Sources for this version</summary>${sources(c)}</details>`:''}`;
  }
  function tracking(t) {
    if(!t)return '<section class="panel framework-tracking framework-section" data-section-number="07"><h2>Latest orchestrator review</h2><p>No review recorded yet.</p></section>';
    return `<section class="panel framework-tracking framework-section" data-section-number="07"><h2>Latest orchestrator review</h2><p class="framework-meta">${h.esc(h.timestamp(t.at))} · Framework revision ${t.framework_revision}${t.framework_revision!==get().revision?' · Earlier framework; reassessment needed':''}</p><h3>Current focus</h3>${copy(t.focus)}<h3>Next review / stop condition</h3>${copy(t.checkpoint)}<div class="framework-review-detail">${[['progress','Progress & missing evidence'],['rationale','Why this work comes next'],['resource_note','Resource assessment']].map(([k,l])=>`<h3>${l}</h3>${copy(t[k])}`).join('')}</div></section>`;
  }
  function editorial(entries) {
    return [...(entries||[])].reverse().map((e,i)=>`<details class="framework-editorial" ${disclosure('editorial:'+e.at+':'+i)}><summary>Editorial correction · ${h.esc(h.timestamp(e.at))}</summary><p class="framework-meta">${h.esc(e.actor)} · Framework revision ${e.revision}</p>${copy(e.reason)}${e.changes.map(change=>`<section><h4>${h.esc(change.label)}</h4><h5>Before</h5>${copy(change.before)}<h5>After</h5>${copy(change.after)}</section>`).join('')}${e.prompt?`<h4>Context prompt</h4>${copy(e.prompt)}`:''}</details>`).join('');
  }
  function page() {
    const f=get(), t=f.tracking, held=h.state().jobs.filter(j=>j.status==='held');
    return `<section class="framework-page">${deliveryNotice()}<div class="framework-tools"><p class="framework-meta">${h.esc(status())} · Maintained by the orchestrator</p><button class="button" data-framework-action="edit" ${h.available()?'':'disabled'}>Edit framework</button></div>${f.proposal?`<section class="panel framework-proposal"><h2>Orchestrator’s proposed revision</h2>${!f.proposal.token?'<p class="notice">This review is temporarily unavailable while the app update is pending. Your work is saved.</p>':''}${copy(f.proposal.reason)}<details ${disclosure('proposal')}><summary>Read the complete proposed framework</summary>${content(f.proposal.content,false,'proposal')}</details>${proposalActions(f.proposal)}</section>`:''}${proposalHistory()}${content(f.content,true)}${draftApproval()}${f.needs_coordination_review?'<p class="framework-meta">The orchestrator reviews the working direction when the project starts or resumes.</p>':''}${tracking(t)}${held.length?`<section class="panel framework-section" data-section-number="08"><h2>Held work awaiting coordination</h2><p>On Resume, the orchestrator reviews these tasks against the shared priorities.</p>${held.map(j=>`<details ${disclosure('held:'+j.id)}><summary>${h.esc(j.channel)} · ${h.esc(j.id)}${j.framework_deferred?' · Deferred':''}</summary>${copy(j.prompt)}</details>`).join('')}</section>`:''}<details class="panel framework-sources framework-section" data-section-number="${held.length?'09':'08'}" ${disclosure('sources')}><summary data-section-number="${held.length?'09':'08'}">Version & sources</summary><dl class="context-facts"><dt>Revision</dt><dd>${f.revision}</dd><dt>Last revised</dt><dd>${f.updated_at?h.esc(h.timestamp(f.updated_at)):'Not yet recorded'}${f.updated_by?' · '+h.esc(f.updated_by):''}</dd><dt>Human approval</dt><dd>${agreed()?h.esc(h.timestamp(f.aligned_at))+' · '+h.esc(f.aligned_by||'Human designer'):'Pending for this revision'}</dd>${f.editorial_history?.length?`<dt>Last editorial correction</dt><dd>${h.esc(h.timestamp(f.editorial_history.at(-1).at))} · Revision ${f.editorial_history.at(-1).revision}; details in history.</dd>`:''}</dl>${sources(f.content)}</details><details class="panel framework-history framework-section" data-section-number="${held.length?'10':'09'}" ${disclosure('history')}><summary data-section-number="${held.length?'10':'09'}">Original brief & framework history</summary><h3>Original brief</h3>${copy(h.state().brief)}${editorial(f.editorial_history)}${(f.history||[]).slice().reverse().map(r=>`<details ${disclosure('revision:'+r.revision)}><summary>Revision ${r.revision} · ${r.aligned_revision===r.revision?'Previously approved':'Draft'}</summary>${content(r.content,false,'revision:'+r.revision)}</details>`).join('')}${(f.reviews||[]).filter(r=>!t||r.at!==t.at||r.job_id!==t.job_id).slice().reverse().map(r=>`<details ${disclosure('review:'+r.at)}><summary>Orchestrator review · revision ${r.framework_revision} · ${h.esc(h.timestamp(r.at))}</summary><h3>${h.esc(r.focus)}</h3>${copy(r.rationale)}${copy(r.progress)}${copy(r.resource_note)}${copy(r.checkpoint)}</details>`).join('')}</details></section>`;
  }
  function goalFields(g,index) {
    return `<fieldset class="framework-goal-editor" data-goal-index="${index}"><legend>Goal</legend><input type="hidden" name="g${index}_id" value="${h.esc(g.id)}"><label>Goal title<input name="g${index}_title" value="${h.esc(g.title||'')}" required maxlength="200"></label><label>Valuable outcome<textarea aria-label="Valuable outcome" name="g${index}_outcome" rows="2" required maxlength="1500">${h.esc(g.outcome||'')}</textarea></label><label>Validation & current evidence gaps<textarea aria-label="Validation & current evidence gaps" name="g${index}_validation" rows="3" required maxlength="2000">${h.esc(g.validation||'')}</textarea></label><div class="framework-requirement-options"><strong>Link existing requirements</strong>${h.state().requirements.filter(r=>r.status!=='retired'||g.requirement_ids?.includes(r.id)).map(r=>`<label><input type="checkbox" name="g${index}_requirements" value="${h.esc(r.id)}" ${g.requirement_ids?.includes(r.id)?'checked':''}><span>${h.esc(r.text)} (${h.esc(r.status)})</span></label>`).join('') || '<p>Requirements can be added later.</p>'}</div><button type="button" class="text-button" data-framework-action="remove-goal">Remove goal</button></fieldset>`;
  }
  function edit() {
    const f=get(), c=f.content;
    h.formModal('Edit project framework','framework-form',`<input type="hidden" name="expected_revision" value="${f.revision}"><input type="hidden" name="expected_proposal" value="${h.esc(f.proposal?.token||'')}"><input type="hidden" name="project_slug" value="${h.esc(h.state().slug)}"><input type="hidden" name="sources" value="${h.esc(JSON.stringify(c.sources))}"><p>Save a draft while you are still editing, or save and approve when this version reflects your intended direction. Group related information with headings, short paragraphs and lists.</p>${Object.entries(fields).map(([k,l])=>`<label>${l}<textarea aria-label="${l}" name="${k}" rows="${k==='purpose'?3:5}" maxlength="3000" placeholder="Record the current direction; name unresolved questions and unknown limits.">${h.esc(c[k]||'')}</textarea></label>`).join('')}<label>Version & source note (optional)<textarea name="source_note" rows="2" maxlength="3000" placeholder="Where this direction came from; keep provenance out of the purpose.">${h.esc(c.source_note||'')}</textarea></label><div id="framework-goal-fields">${(c.goals.length?c.goals:[{id:'g1'}]).map(goalFields).join('')}</div><button type="button" class="button" data-framework-action="add-goal">Add goal</button>`, 'Save draft');
    const footer=document.querySelector('#framework-form .button-row');
    if(footer){footer.querySelector('[type=submit]')?.classList.remove('primary');footer.insertAdjacentHTML('beforeend','<button type="submit" class="button primary" data-framework-save="approve">Save &amp; approve</button>');}
  }
  async function click(el) {
    const op=el.dataset.frameworkAction;
    if(!op)return false;
    if(op==='edit')edit();
    else if(op==='review-proposal') {
      const p=get().proposal;
      if(!p||p.token!==el.dataset.frameworkToken)throw new Error('The proposal changed. Refresh and review the updated request.');
      h.modal('Review proposed framework',`<div class="context-body framework-page">${copy(p.reason)}${content(p.content,false,'review:'+p.token)}${proposalActions(p)}</div>`,'context-modal framework-review-modal');
    }
    else if(op==='add-goal') {
      const container=document.getElementById('framework-goal-fields');
      if(container.children.length>=8)throw new Error('Use at most eight high-level goals.');
      const index=Number(container.dataset.next||8);container.dataset.next=String(index+1);
      container.insertAdjacentHTML('beforeend',goalFields({id:'g-'+crypto.randomUUID().slice(0,8)},index));
    } else if(op==='remove-goal')el.closest('fieldset').remove();
    else {
      await h.mutate('framework',{operation:op,expected_revision:Number(el.dataset.frameworkRevision??get().revision),expected_proposal:el.dataset.frameworkToken,expected_content_hash:el.dataset.frameworkHash,delivery_id:el.dataset.frameworkDelivery});
      if(['approve-proposal','approve','adopt-proposal','dismiss-proposal'].includes(op))h.closeModal();
      h.toast(['approve-proposal','approve','align'].includes(op)?'Framework approved.':op==='adopt-proposal'?'Draft saved. Edit it or approve it when ready.':op==='retry-review'?'Saved review delivered.':'Framework updated.');
    }
    return true;
  }
  async function submit(form,data,submitter) {
    if(form.id!=='framework-form')return false;
    const fd=new FormData(form), c=Object.fromEntries(Object.keys(fields).map(k=>[k,data[k]]));
    c.source_note=data.source_note;c.sources=JSON.parse(data.sources);c.goals=[...form.querySelectorAll('[data-goal-index]')].map(el=>{
      const i=el.dataset.goalIndex;
      return {id:data[`g${i}_id`],title:data[`g${i}_title`],outcome:data[`g${i}_outcome`],validation:data[`g${i}_validation`],requirement_ids:fd.getAll(`g${i}_requirements`)};
    });
    const approve=submitter?.dataset.frameworkSave==='approve';
    await h.save(data.project_slug,{operation:approve?'save-and-approve':'save',expected_revision:Number(data.expected_revision),expected_proposal:data.expected_proposal,content:c});
    h.closeModal();h.toast(approve?'Framework saved and approved.':'Framework draft saved.');return true;
  }
  return {page,summary,banner,click,submit,requestReview,deliveryNotice};
}
