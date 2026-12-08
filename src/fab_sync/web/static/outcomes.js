// Project views are independent of owner responsibilities.
export const projectNavigation = [
  ['results', 'check'], ['discussion', 'chat'], ['readings', 'book'], ['autonomy', 'planning'],
  ['overview', 'grid'], ['outcomes', 'grid'], ['coordination', 'planning'],
  ['framework', 'requirements'], ['files', 'book'], ['costs', 'procuring'],
  ['decisions', 'bell'],
];

export function projectRoute(value) {
  const [page, tab] = value.split('/');
  return {page, tab};
}

export function createOutcomeUI(h) {
  const s=()=>h.state(),esc=h.esc,rich=h.richText;
  let view='exists',filter='all',tag='all',query='',reviewMode='action',preferenceProject=null;
  function preferences(){if(preferenceProject===s().slug)return;preferenceProject=s().slug;let p={};try{p=JSON.parse(sessionStorage.getItem('fabsync-v3-outcome-filters:'+s().slug)||'{}');}catch{}filter=p.filter||'all';tag=p.tag||'all';query=p.query||'';}
  function savePreferences(){try{sessionStorage.setItem('fabsync-v3-outcome-filters:'+s().slug,JSON.stringify({filter,tag,query}));}catch{}}
  const labels={ready:'Ready',active:'In progress',waiting:'Needs input',review:'Awaiting review',blocked:'Blocked',deferred:'Deferred',complete:'Reported complete'};
  const rows=()=>s().outcome_views||[];
  const goals=()=>{const f=s().framework,p=f.proposal,proposed=p?.based_on_revision===f.revision?(p.content.goals||[]).map(g=>({...g,proposal_pending:true})):[];return [...new Map([...proposed,...(f.content.goals||[]),...(s().framework_baseline?.content.goals||[])].map(g=>[g.id,g])).values()];};
  const row=k=>rows().find(o=>o.key===k);
  const status=o=>o.live_tasks.some(j=>j.status==='running')?'active':o.status;
  const pill=o=>`<span class="outcome-status ${esc(status(o))}">${esc(labels[status(o)]||status(o))}</span>`;
  const para=t=>`<div class="outcome-copy">${rich(t||'No result has been recorded yet.')}</div>`;
  const links=refs=>h.referenceLinks(refs||[]);
  const contextModal=h.contextModal||h.modal;
  const button=(label,attr,style='')=>`<button class="button ${style}" ${attr}>${label}</button>`;
  // Preview only explicitly linked outputs. Never infer relevance from nearby
  // files, newer timestamps, matching names or another outcome's history.
  function media(o) {
    const files=h.artifacts?.()||[], seen=new Set(), output=[];
    for(const raw of o.references||[]) {
      if(!['artifact','document'].includes(raw.kind))continue;
      const slug=raw.slug||s().slug,ref=h.fileReference?.(raw,slug)||raw;
      const file=slug===s().slug?files.find(f=>raw.kind==='artifact'
        ? f.path===ref.target||f.file_key===ref.target
        : `${f.document_id}@${f.document_version}`===ref.target):null;
      const path=file?.path||(raw.kind==='artifact'?ref.target:'');
      const type=(file?.type||path.split('.').pop()||'').toLowerCase();
      if(!['png','jpg','jpeg','webp','gif','svg','mp4','webm'].includes(type)||!path)continue;
      const identity=slug+':'+path;if(seen.has(identity))continue;seen.add(identity);
      output.push({raw,ref,path,slug,type,title:ref.canonical_title||ref.label||file?.title||path.split('/').pop(),
        url:h.fileURL?.(path,slug)||`/api/projects/${encodeURIComponent(slug)}/file?path=${encodeURIComponent(path)}`});
    }
    return output;
  }
  function outputPreview(m,compact=false) {
    const video=['mp4','webm'].includes(m.type),reference=esc(JSON.stringify({...m.raw,slug:m.slug}));
    return `<figure class="outcome-visual ${compact?'outcome-visual-compact':''}">${video
      ? `<video controls preload="none" aria-label="${esc(m.title)}" src="${esc(m.url)}"></video>`
      : `<button type="button" class="outcome-image" data-context-ref="${reference}" aria-label="Open ${esc(m.title)}"><img loading="lazy" src="${esc(m.url)}" alt="${esc(m.title)}"></button>`}
      ${compact?'':`<figcaption>${esc(m.title)} <button class="text-button" data-context-ref="${reference}">Open file</button></figcaption>`}</figure>`;
  }
  function evidence(o) {
    const previews=media(o).slice(0,4),others=(o.references||[]).filter(r=>!previews.some(m=>m.raw===r));
    if(!previews.length&&!others.length)return '';
    return `<section class="outcome-evidence" aria-label="Linked outputs and evidence">${previews.length?`<h3>Drawings & outputs</h3><div class="outcome-visuals">${previews.map(m=>outputPreview(m)).join('')}</div>`:''}${h.referenceLinks(others,'Files & evidence')}</section>`;
  }
  function workflow(o) {
    const w=o.workflow;if(!w)return '';
    const names={ready:'Ready',active:'In progress',blocked:'Waiting for an input',complete:'Step complete',deferred:'Deferred'};
    return `<section class="outcome-workflow"><h3>How the work is progressing</h3><p class="field-hint">The workflow can change as the owner learns. Its steps are separate from the assigned goal.</p><ol>${w.activities.map(a=>`<li><strong>${esc(a.title)}</strong><span>${esc(names[a.status]||a.status)}</span>${a.depends_on.length?`<p>Needs: ${a.depends_on.map(k=>esc(w.activities.find(x=>x.key===k)?.title||k)).join(' · ')}</p>`:''}${a.waiting_for?`<p>${esc(a.waiting_for)}</p>`:''}${links(a.references)}</li>`).join('')}</ol><details><summary>Independent work considered</summary>${para(w.independent_work)}</details></section>`;
  }
  function goalDecision(p) {
    if(p.status!=='pending')return para(p.disposition?.reason);
    if(p.assigner!=='human')return button('Discuss with the assigner',`data-goal-review="${esc(p.id)}"`);
    return `<form class="goal-amendment-form" data-goal-amendment="${esc(p.id)}" data-goal-scope="${p.expected_scope_revision}"><p>You assigned this goal. Review the comparison and evidence before deciding.</p><label>Your decision<select name="decision" required><option value="">Choose a decision</option><option value="accept">Accept the proposed goal change</option><option value="dismiss">Dismiss and retain the assigned goal</option></select></label><label>Reason<textarea name="reason" rows="3" required></textarea></label><div class="form-error" role="alert"></div><button class="button primary" type="submit">Record decision</button></form>`;
  }
  function amendments(o) {
    const proposals=o.amendment_proposals||[];if(!proposals.length)return '';
    return `<section><h3>Proposed goal changes</h3><p>The assigned goal stays in effect until its assigner accepts a change.</p>${proposals.map(p=>`<details class="outcome-amendment" ${p.status==='pending'?'open':''}><summary>${esc(p.status==='pending'?'Awaiting assigner review':p.status)}</summary>${para(p.reason)}<h4>Current assigned result</h4>${para(p.base.success_criteria)}<h4>Proposed result</h4>${para(p.proposed.success_criteria)}<details><summary>Full boundary comparison</summary>${Object.keys(p.base).filter(k=>JSON.stringify(p.base[k])!==JSON.stringify(p.proposed[k])).map(k=>`<p><strong>${esc(k.replaceAll('_',' '))}</strong></p>${para(Array.isArray(p.base[k])?p.base[k].join(', '):p.base[k])}${para(Array.isArray(p.proposed[k])?p.proposed[k].join(', '):p.proposed[k])}`).join('')}</details><h4>Alternatives assessed</h4>${p.alternatives.map(a=>`<h4>${esc(a.option)}</h4>${para(a.conclusion)}${links(a.references)}`).join('')}${goalDecision(p)}</details>`).join('')}</section>`;
  }
  function workActivity(o) {
    const jobs=s().jobs.filter(j=>j.outcome_key===o.key);
    if(!jobs.length)return '';
    return `<details class="outcome-operations"><summary>Work activity · ${jobs.length} task ${jobs.length===1?'entry':'entries'}</summary><p class="field-hint">Execution context: ${esc(o.owner)}. Entries can be successive turns in the same session.</p><ol class="outcome-task-history">${jobs.slice().reverse().map(j=>`<li><button type="button" class="text-button" data-outcome-task="${esc(j.id)}">${esc(j.headline||'Task '+j.id)}</button><span>${esc(j.status)} · ${esc(h.timestamp(j.finished_at||j.created_at))}</span></li>`).join('')}</ol></details>`;
  }
  function handoff(o){const r=o.completion_review;if(!r)return '';return `<div class="outcome-handoff"><strong>${esc(r.label)}</strong><p>Next owner: ${esc(r.owner)}</p>${para(r.reason)}${r.error?`<p class="notice">${esc(r.error)}</p>`:''}${links(r.references)}<div class="button-row">${button('View completed task',`data-outcome-task="${esc(r.source_job_id)}"`)}${r.job_id?button('View review task',`data-outcome-task="${esc(r.job_id)}"`):''}${r.error&&r.job_id?button('Review saved work & continue',`data-continue-task="${esc(r.job_id)}"`):r.error&&!r.job_id&&r.status!=='cancelled'?button('Reassess checkpoint',`data-outcome-reassess="${esc(r.source_job_id)}"`):''}</div></div>`;}
  function recordAssessment(o){const a=o.record_assessment;if(!a?.current)return '';return `<details><summary>Evidence assessment · original owner report retained</summary>${para(a.reason)}<p>Recorded ${esc(h.timestamp(a.at))}</p><button class="button" data-review-administrative="${esc(a.action_id)}">View assessment receipt</button>${o.owner_report?`<h4>Original owner report</h4>${para(o.owner_report.exists)}${para(o.owner_report.changed)}${links(o.owner_report.references)}`:''}</details>`;}
  function card(o){const image=media(o).find(m=>!['mp4','webm'].includes(m.type));return `<article class="panel outcome-card" data-outcome-status="${esc(status(o))}"><div class="outcome-meta">${pill(o)}</div><h3>${esc(o.title)}</h3>${image?outputPreview(image,true):''}${para(o.exists||o.purpose)}${recordAssessment(o)}<div class="outcome-next"><strong>Next useful step</strong>${o.completion_review?handoff(o):para(o.next_step||o.success_criteria)}</div>${button('Explore outcome',`data-outcome-open="${esc(o.key)}"`)}</article>`;}
  function toolbar(){const tags=[...new Set(rows().flatMap(o=>o.tags))];return `<div class="outcome-toolbar"><label>Find an outcome<input type="search" id="outcome-search" value="${esc(query)}" placeholder="Title or current result"></label><label>Stage<select id="outcome-status"><option value="all">All stages</option>${Object.entries(labels).map(([k,v])=>`<option value="${k}" ${filter===k?'selected':''}>${v}</option>`).join('')}</select></label><label>Tag<select id="outcome-tag"><option value="all">All tags</option>${tags.map(t=>`<option ${tag===t?'selected':''}>${esc(t)}</option>`).join('')}</select></label>${button('Add an outcome','data-outcome-action="create"','primary')}</div>`;}
  function results(){const q=query.toLowerCase(),selected=rows().filter(o=>(filter==='all'||status(o)===filter)&&(tag==='all'||o.tags.includes(tag))&&(!q||[o.title,o.exists,o.purpose].join(' ').toLowerCase().includes(q)));return `<p class="field-hint" role="status">${selected.length} of ${rows().length} outcomes</p><div class="outcome-grid">${selected.map(card).join('')||'<section class="panel"><h3>A useful result starts here.</h3><p>Add an outcome or ask the orchestrator to establish a small set of useful results within the project framework.</p></section>'}</div>`;}
  function page(){preferences();return `<section class="outcomes-page"><div class="section-heading"><div><h2>The work and its results</h2><p>Explore what exists, the evidence behind it and what happens next.</p></div></div>${toolbar()}<div id="outcome-results">${results()}</div></section>`;}
  function questions(){const tabs=[['exists','What exists'],['changed','What changed'],['uncertain','What’s uncertain'],['judgment','Needs my judgment'],['next','What happens next']];return `<div class="outcome-questions" role="tablist" aria-label="Project questions">${tabs.map(([k,v])=>`<button role="tab" aria-selected="${view===k}" data-outcome-view="${k}">${v}</button>`).join('')}</div>`;}
  function overview(){const info=s().information_reviews||[],pending=s().decisions.filter(d=>d.status==='pending');let body='';
    if(view==='exists')body=`<div class="section-heading"><div><h2>What you can inspect today</h2><p>Current explanations lead to the outputs and their evidence.</p></div>${button('All outcomes','data-route="outcomes"')}</div><div class="outcome-grid">${rows().slice(0,6).map(card).join('')||'<section class="panel"><h3>Start from the project framework.</h3><p>The orchestrator will identify useful outcomes and missing deliverables. Bounded exploration can clarify open requirements before dependent delivery work begins.</p><button class="button" data-action="chat-orchestrator">Talk with the orchestrator</button></section>'}</div>`;
    if(view==='changed')body=`<div class="outcome-reading">${rows().filter(o=>o.changed).map(o=>`<section class="panel"><h3>${esc(o.title)}</h3>${para(o.changed)}${button('Inspect the result',`data-outcome-open="${esc(o.key)}"`)}</section>`).join('')||'<section class="panel"><p>No outcome changes have been recorded yet. The activity record remains available.</p></section>'}${info.slice(-4).reverse().map(i=>`<section class="panel"><span class="outcome-kicker">For information</span><h3>${esc(i.headline)}</h3>${para(i.summary)}${links(i.references)}</section>`).join('')}</div>`;
    if(view==='uncertain')body=`<div class="outcome-reading">${rows().filter(o=>o.uncertainties.length).map(o=>`<section class="panel"><h3>${esc(o.title)}</h3><ul>${o.uncertainties.map(u=>`<li>${esc(u)}</li>`).join('')}</ul>${button('See the context',`data-outcome-open="${esc(o.key)}"`)}</section>`).join('')||'<section class="panel"><p>No uncertainties are recorded yet. That does not establish that the design or results are verified.</p></section>'}</div>`;
    if(view==='judgment')body=`<div class="outcome-reading"><section class="panel"><h3>${pending.length?`${pending.length} request${pending.length===1?'':'s'} need your perspective`:'No response is currently requested'}</h3><p>Prepared requirement reviews and framework proposals remain in Your attention.</p>${button('Open Your attention','data-route="decisions"','primary')}</section>${pending.slice(0,5).map(d=>`<section class="panel"><span class="outcome-kicker">${esc(d.action_type||'Input')} requested</span><h3>${esc(d.headline)}</h3>${para(d.summary)}<button class="button" data-route="decisions" data-focus-decision="${esc(d.id)}">Respond</button></section>`).join('')}</div>`;
    if(view==='next')body=`<div class="outcome-grid">${rows().filter(o=>o.status!=='complete').map(card).join('')||'<section class="panel"><p>No unfinished outcome is recorded. Ask the orchestrator to assess the complete project goal before treating that as project completion.</p></section>'}</div>`;
    const example=s().is_example?'<p class="outcome-example">EXAMPLE PROJECT · Illustrative records and files for exploring v3. Create your own project to run real work.</p>':'';
    const pendingDelivery=(s().outcome_outbox||[]).filter(d=>d.status==='pending'&&d.error);
    const failures=s().jobs.filter(j=>(j.status==='failed'||j.status==='interrupted'||j.outcome_delivery_error)&&!j.recovery_job_id);
    return `${example}${pendingDelivery.length?`<section class="notice"><strong>${pendingDelivery.length} saved follow-up${pendingDelivery.length===1?' is':'s are'} waiting.</strong><p>${esc(pendingDelivery[0].error)}</p>${button('Retry delivery','data-outcome-action="retry"')}</section>`:''}${failures.length?`<section class="notice"><strong>${failures.length} task${failures.length===1?' needs':'s need'} attention.</strong><p>Saved outputs and reports remain available.</p>${button('Review task activity','data-route="activity"')}</section>`:''}${questions()}${body}`;
  }
  function open(k) {
    if(!row(k))return;
    if(h.openContext)return h.openContext({kind:'outcome',target:k});
    return renderOutcome(k);
  }
  function task(k) {
    if(!s().jobs.some(j=>j.id===k))return;
    if(h.openContext)return h.openContext({kind:'task',target:k});
    return renderTask(k);
  }
  function renderContext(ref) {
    if(ref.kind==='outcome'&&row(ref.target))return renderOutcome(ref.target);
    if(ref.kind==='task'&&s().jobs.some(j=>j.id===ref.target))return renderTask(ref.target);
    throw new Error('This outcome or task is no longer available in this project.');
  }
  function renderOutcome(k) {
    const o=row(k);if(!o)return;
    const linkedGoals=goals().filter(g=>o.goal_ids.includes(g.id));
    const requirements=s().requirements.filter(r=>o.requirement_ids.includes(r.id));
    contextModal(o.title,`<div class="context-body outcome-context">
      <div class="outcome-meta">${pill(o)}</div>
      <section class="outcome-target"><h3>Assigned goal</h3>${para(o.success_criteria)}<p class="field-hint">${o.goal_attainment==='achieved'?'Reported achieved with evidence':o.goal_attainment==='unachievable'?'Owner proposes a change; assigned goal remains in effect':'Progress and intermediate steps are shown separately below.'}</p></section>
      <section class="outcome-current"><h3>Current result</h3>${para(o.exists)}${recordAssessment(o)}</section>
      ${evidence(o)}
      ${o.changed&&o.changed!==o.exists?`<section><h3>Latest change</h3>${para(o.changed)}</section>`:''}
      ${o.uncertainties.length?`<section><h3>Open questions</h3><ul>${o.uncertainties.map(u=>`<li>${esc(u)}</li>`).join('')}</ul></section>`:''}
      <section><h3>Next useful step</h3>${o.completion_review?handoff(o):para(o.next_step||o.success_criteria)}</section>
      <div class="button-row outcome-actions">${button('Ask about this outcome',`data-outcome-ask="${esc(k)}"`)}${button('Give direction',`data-outcome-chat="${esc(k)}"`,'primary')}</div>
      ${amendments(o)}${workflow(o)}
      <section class="outcome-scope"><h3>Purpose & boundaries</h3>${o.purpose&&o.purpose!==o.exists?para(o.purpose):''}${o.constraints?`<h4>Constraints</h4>${para(o.constraints)}`:''}${o.interfaces?`<h4>Interfaces with other work</h4>${para(o.interfaces)}`:''}<p class="field-hint">${o.work_kind==='exploration'?'Bounded exploration of an open question':'Delivery within agreed working requirements'} · Scope revision ${o.scope_revision}</p>
      ${o.scope_note?`<p class="notice">${esc(o.scope_note)}</p>${o.assessment_job_id?button('Review assessment task',`data-open-job="${esc(o.assessment_job_id)}"`):''}`:''}
      ${linkedGoals.length?`<div class="outcome-goals">${linkedGoals.map(g=>`<p><strong>${esc(g.title)}</strong>${g.proposal_pending?' <span class="field-hint">(Proposed · awaiting agreement)</span>':''} · ${esc(g.outcome)}</p>`).join('')}</div>`:''}
      ${requirements.length?links(requirements.map(r=>({kind:'requirement',target:r.id,label:r.text}))):''}
      ${button('Edit outcome',`data-outcome-edit="${esc(k)}"`,'quiet')}</section>
      ${workActivity(o)}
      ${o.assessments.length?`<details class="outcome-operations"><summary>Earlier reports & evidence · ${o.assessments.length}</summary>${o.assessments.slice().reverse().map(r=>`<section><h4>${esc(h.timestamp(r.at))}</h4>${para(r.summary)}${r.detail?para(r.detail):''}${links(r.references)}</section>`).join('')}</details>`:''}
      </div>`,'context-modal outcome-modal');
  }
  function communication(j) {
    const receipt=j.communication_receipt,m=Object.values(s().owner_returns||{}).find(m=>m.task_id===j.id);
    if(!receipt&&!m&&!j.communication_error)return '';
    const labels={pending:'Awaiting orchestrator assessment',assessed:'Assessed by the orchestrator',recorded:'Next action already owned',needs_attention:'Needs human attention'};
    return `<section class="task-communication"><h3>Assignment communication</h3>${receipt?`<p>${receipt.state==='runtime_wait'?'Waiting for owner session access':receipt.state==='context_checked'?'Assignment context checked by the application':'Assignment saved in the queue'}${j.turn_started_at?' · model turn started':''}.</p>`:''}${j.hard_limit_reached?`<p>${j.execution_unsettled?'Stop requested; execution exit is not yet confirmed.':'Execution has now exited after the time limit.'}</p>`:''}${m?`<p>${esc(labels[m.status]||m.status)}.</p>${m.disposition?para(m.disposition):''}${m.assessed_by?button('View coordination',`data-outcome-task="${esc(m.assessed_by)}"`):''}`:''}${j.communication_error?`<p class="notice">${esc(j.communication_error)}</p>`:''}</section>`;
  }
  function runtimeWait(j){
    const queue=s().work_pool?.queued?.find(q=>q.id===j.id),w=j.runtime_wait;
    if(queue?.blocked_by_task_id)return `<section class="notice"><h3>Waiting behind an earlier assignment</h3><p>${esc(queue.queue_reason)}</p>${button('View blocking task',`data-outcome-task="${esc(queue.blocked_by_task_id)}"`)}</section>`;
    if(!['queued','held'].includes(j.status)||!w)return '';
    const o=w.observation,age=o?Date.now()-Date.parse(o.observed_at):NaN;
    const observation=o?`<section><h4>${age>=0&&age<=300000?'Reported session status':'Historical session observation'}</h4><p>${esc(o.status)} · ${esc(h.timestamp(o.observed_at))}</p><p>Source: ${esc(o.source)}. Holder identity and writer release remain unverified.</p>${o.turn_tracking==='outside_recorded_application_execution'?'<p>The reported turn occurred outside recorded application execution. Its result has not been applied by this observation.</p>':''}</section>`:'<p>The holding runtime’s current activity and identity are unknown. An idle conversation alone does not establish writer release.</p>';
    return `<section class="notice"><h3>Waiting for session access</h3><p>Another runtime holds this owner’s session. No model turn has started. The same assignment and remaining effort are preserved; independent work can continue.</p>${observation}${w.state==='attention'?`<p>Automatic retries are paused pending runtime maintenance. Reconcile session ownership before retrying this same assignment.</p>${button('Retry session access',`data-continue-task="${esc(j.id)}"`)}`:w.retry_at?`<p>Next access check: ${esc(h.timestamp(w.retry_at))}</p>`:''}</section>`;
  }
  function runtimeEvidence(j){
    if(!j.runtime_instance&&!j.codex_turn_id&&!j.runtime_release)return '';
    const r=j.runtime_instance,x=j.runtime_release;
    return `<details class="outcome-operations"><summary>Application runtime evidence</summary>${r?`<p>Application runtime ${esc(r.id)}${r.pid!=null?' · process '+esc(r.pid):''}</p>`:''}${j.codex_turn_id?`<p>Recorded Codex turn: ${esc(j.codex_turn_id)}</p>`:''}${x?`<p>${x.process_exit_confirmed?'Application process exit confirmed':'Application process exit unconfirmed'} · ${esc(h.timestamp(x.at))}. This does not establish release by another runtime.</p>`:''}</details>`;
  }
  function renderTask(k){const j=s().jobs.find(j=>j.id===k);if(!j)return;const owner=j.owner_label||(j.channel==='orchestrator'?'Orchestrator':row(j.outcome_key)?.owner)||j.channel;contextModal(j.headline||owner+' · task',`<div class="context-body outcome-context"><p><strong>${esc(owner)}</strong> · ${esc(j.status)}</p><p class="field-hint">Task ${esc(j.id)} · ${esc(j.model||'Model selected at start')}</p>${runtimeWait(j)}${communication(j)}${runtimeEvidence(j)}${j.subagents?.length?`<section><h3>Delegated agents</h3>${j.subagents.map(a=>`<p><strong>${esc(a.agent_path||a.id)}</strong> · ${esc(a.status||'Status unavailable')}${a.model?' · '+esc(a.model):''}</p>`).join('')}</section>`:''}${j.summary?para(j.summary):''}${j.detail?para(j.detail):''}${j.error?`<p class="notice">${esc(j.error)}</p>`:''}${j.checkpoint_review_error?`<p class="notice">${esc(j.checkpoint_review_error)}</p>`:''}${j.on_completion?.action==='orchestrator_review'?`<section><h3>Completion checkpoint</h3>${para(j.on_completion.reason)}</section>`:''}${j.completion_result?links(j.completion_result.references):''}${j.review_for?`<button class="button" data-outcome-task="${esc(j.review_for)}">View completed task</button>`:''}<details><summary>Task instructions</summary>${para(j.prompt)}</details>${(j.status==='failed'||j.status==='interrupted'||j.status==='cancelled'&&j.review_for||j.checkpoint_review_error)&&!j.recovery_job_id?button('Review saved work & continue',`data-continue-task="${esc(j.id)}"`):''}${j.outcome_key?button('Outcome conversation',`data-outcome-chat="${esc(j.outcome_key)}"`):''}</div>`,'context-modal outcome-modal');}
  function edit(k){const o=k?row(k):null,availableGoals=goals(),requirements=s().requirements.filter(r=>r.status!=='retired');const input=(name,label,value='',type='text')=>`<label>${label}<input name="${name}" type="${type}" value="${esc(value)}" required></label>`;
    h.formModal(o?'Shape this outcome':'Name a useful outcome','outcome-form',`<input type="hidden" name="key" value="${esc(o?.key||'')}"><input type="hidden" name="expected_revision" value="${o?.scope_revision||''}">${input('title','Useful result',o?.title)}<label>Why it matters<textarea name="purpose" rows="3" required>${esc(o?.purpose||'')}</textarea></label><label>Expected result and how to check it<textarea name="success_criteria" rows="3" required>${esc(o?.success_criteria||'')}</textarea></label><label>Constraints<textarea name="constraints" rows="3">${esc(o?.constraints||'')}</textarea></label><label>Interfaces with other work<textarea name="interfaces" rows="3">${esc(o?.interfaces||'')}</textarea></label><p class="field-hint">Editing the assigned goal or boundaries creates a scope revision. Use Give direction for routine workflow changes.</p><details class="outcome-operations"><summary>Execution settings</summary>${input('owner','Execution owner',o?.owner||'Outcome owner')}</details><label>Work basis<select name="work_kind"><option value="delivery" ${o?.work_kind==='delivery'?'selected':''}>Delivery under accepted requirements</option><option value="exploration" ${o?.work_kind==='exploration'?'selected':''}>Bounded exploration of a named question</option></select></label><label>Optional tags<input name="tags" value="${esc(o?.tags.join(', ')||'')}" placeholder="Any useful labels, separated by commas"></label><fieldset><legend>Project goals</legend>${availableGoals.map(g=>`<label class="check"><input type="checkbox" name="goal_ids" value="${esc(g.id)}" ${o?.goal_ids.includes(g.id)?'checked':''}>${esc(g.title)}${g.proposal_pending?' · Proposed':''}</label>`).join('')||'<p class="field-hint">Goals are established in the project framework.</p>'}</fieldset><fieldset><legend>Working requirements for this scope</legend>${requirements.map(r=>`<label class="check"><input type="checkbox" name="requirement_ids" value="${esc(r.id)}" ${o?.requirement_ids.includes(r.id)?'checked':''}>${esc(r.text)} · ${esc(r.status)}</label>`).join('')||'<p class="field-hint">Prepare requirements before dependent delivery work.</p>'}</fieldset><p class="field-hint">This form defines an intended outcome. It does not accept requirements or claim verified completion.</p>`,'Save outcome');
  }
  function conversation(k){const o=row(k);if(!o)return;const jobs=s().jobs.filter(j=>j.outcome_key===k);const messages=Object.values(s().chats).flat().filter(m=>m.outcome_key===k).sort((a,b)=>a.at.localeCompare(b.at));const draft=sessionStorage.getItem('fabsync-v3-owner:'+s().slug+':'+k)||'';
    h.modal(o.title+' · conversation',`<div class="context-body outcome-conversation"><p>Discuss the current result or give direction within this outcome’s agreed scope. ${button('Ask for information only',`data-outcome-ask="${esc(k)}"`)}</p>${messages.map(m=>`<article class="message ${esc(m.role)}"><div class="message-meta"><strong>${m.role==='assistant'?'Project work':m.role==='assignment'?'Work instruction':'You'}</strong><time>${esc(h.timestamp(m.at))}</time></div>${m.headline?`<h3>${esc(m.headline)}</h3>`:''}${para(m.text)}${m.detail?`<details><summary>Evidence & report</summary>${para(m.detail)}</details>`:''}</article>`).join('')||'<p>This outcome’s conversation will appear here.</p>'}${jobs.filter(j=>['running','queued','held'].includes(j.status)).map(j=>`<p class="notice">${esc(j.status)} · ${esc(j.model||'Model selected at start')} <button class="text-button" data-stop="${esc(j.id)}">Stop task</button></p>`).join('')}<form id="outcome-chat-form" data-outcome-key="${esc(k)}"><label>Your direction<textarea name="message" data-owner-draft="${esc(k)}" rows="4" required>${esc(draft)}</textarea></label><p class="field-hint">New direction waits for the current task. ${s().project_control?.last_action==='pause'?'It will stay held until Resume.':''}</p><div class="form-error" role="alert"></div><button class="button primary" type="submit">Send direction</button></form></div>`,'context-modal outcome-modal');h.conversationOpened?.(k);const dialog=document.getElementById('modal');if(dialog?.querySelector('.outcome-conversation'))dialog.scrollTop=dialog.scrollHeight;}
  function information(){const info=s().information_reviews||[];return `<div class="outcome-reading">${info.slice().reverse().map(i=>`<section class="panel attention-information"><span class="outcome-kicker">For information · ${esc(i.source)}</span><h3>${esc(i.headline)}</h3>${para(i.summary)}${i.detail&&i.detail.trim()!==i.summary.trim()?`<div class="attention-explanation">${para(i.detail)}</div>`:''}${links(i.references)}</section>`).join('')||'<section class="panel"><h3>No information updates yet.</h3><p>These updates explain meaningful results without requiring a response.</p></section>'}</div>`;}
  function reviews(actionPage){return `<div class="outcome-review-tabs" role="tablist" aria-label="Review purpose"><button role="tab" aria-selected="${reviewMode==='action'}" data-outcome-review="action">Action & judgment</button><button role="tab" aria-selected="${reviewMode==='information'}" data-outcome-review="information">For information <span>${(s().information_reviews||[]).length}</span></button></div>${reviewMode==='information'?information():actionPage}`;}
  async function click(el){if(el.dataset.goalReview){h.closeModal();h.openChat('orchestrator');const input=document.querySelector('#chat-input');input.value='Review the owner goal-amendment proposal '+el.dataset.goalReview+' against its saved base and exhausted alternatives. Keep the current goal until you explicitly accept a change.';input.dispatchEvent(new Event('input',{bubbles:true}));return true;}if(el.dataset.outcomeReassess){await h.api(`/api/projects/${s().slug}/checkpoint/reassess`,{id:el.dataset.outcomeReassess});await h.refresh(true);h.toast("Current-scope assessment requested.");return true;}if(el.dataset.outcomeTask){await task(el.dataset.outcomeTask);return true;}if(el.dataset.outcomeView){view=el.dataset.outcomeView;h.render();return true;}if(el.dataset.outcomeReview){reviewMode=el.dataset.outcomeReview;h.render();return true;}if(el.dataset.outcomeOpen){await open(el.dataset.outcomeOpen);return true;}if(el.dataset.outcomeChat){conversation(el.dataset.outcomeChat);return true;}if(el.dataset.outcomeEdit){edit(el.dataset.outcomeEdit);return true;}if(el.dataset.outcomeAsk){const o=row(el.dataset.outcomeAsk);h.closeModal();h.openChat('guide');const input=document.querySelector('#chat-input');input.value=`Explain the current result, evidence and next step for outcome ${o.key}: ${o.title}.`;input.dispatchEvent(new Event('input',{bubbles:true}));return true;}if(el.dataset.outcomeAction==='create'){edit();return true;}if(el.dataset.outcomeAction==='retry'){await h.api(`/api/projects/${s().slug}/outcome-deliveries/retry`,{});await h.refresh(true);h.toast('Saved follow-ups checked.');return true;}return false;}
  function change(el){if(el.id==='outcome-status'){filter=el.value;savePreferences();h.render();return true;}if(el.id==='outcome-tag'){tag=el.value;savePreferences();h.render();return true;}return false;}
  function input(el){if(el.dataset.ownerDraft){sessionStorage.setItem('fabsync-v3-owner:'+s().slug+':'+el.dataset.ownerDraft,el.value);return true;}if(el.id==='outcome-search'){query=el.value;savePreferences();document.getElementById('outcome-results').innerHTML=results();return true;}return false;}
  async function submit(form,data){if(form.classList?.contains('goal-amendment-form')){await h.api(`/api/projects/${s().slug}/actions`,{action:'outcome.amendment.review',id:form.dataset.goalAmendment,expected_scope_revision:Number(form.dataset.goalScope),decision:data.decision,reason:data.reason});h.closeModal();await h.refresh(true);h.toast('Goal-amendment decision recorded.');return true;}if(form.id==='outcome-form'){await h.api(`/api/projects/${s().slug}/actions`,{action:data.key?'outcome.edit':'outcome.create',...data,expected_revision:Number(data.expected_revision),tags:data.tags.split(',').map(v=>v.trim()).filter(Boolean),goal_ids:new FormData(form).getAll('goal_ids'),requirement_ids:new FormData(form).getAll('requirement_ids')});h.closeModal();await h.refresh(true);h.toast('Outcome saved.');return true;}if(form.id==='outcome-chat-form'){const k=form.dataset.outcomeKey;await h.api(`/api/projects/${s().slug}/chat`,{outcome_key:k,message:data.message});sessionStorage.removeItem('fabsync-v3-owner:'+s().slug+':'+k);await h.refresh(true);conversation(k);return true;}return false;}
  return {overview,page,open,card,conversation,reviews,renderContext,click,change,input,submit};
}
