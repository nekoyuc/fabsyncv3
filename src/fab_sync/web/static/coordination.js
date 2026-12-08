export const COORDINATION_TITLE = 'Next actions & owners';

export function createCoordinationUI(h) {
  const current=()=>{const p=h.state().coordination_plan;if(!p)return p;return {...p,workstreams:p.workstreams.map(w=>{const o=h.state().outcome_views?.find(o=>o.key===w.key)||h.state().outcomes?.[w.key];return o?{...w,status:o.status,title:o.title,next_step:o.next_step||w.next_step,owner:o.owner,completion_review:o.completion_review}:w;})};};
  const state=()=>h.state();
  const filters={all:'All',unfinished:'Unfinished',ready:'Ready',active:'Active',waiting:'Needs input',review:'Awaiting review',blocked:'Blocked',deferred:'Deferred',complete:'Completed'};
  const storage='fabsync-workstream-status-v1';
  let preferences={};try {const saved=JSON.parse(sessionStorage.getItem(storage));if(saved&&typeof saved==='object'&&!Array.isArray(saved))preferences=saved;} catch {}
  const selected=()=>Object.hasOwn(filters,preferences[state().slug])?preferences[state().slug]:'all';
  const matches=(w,value)=>value==='all'||value==='unfinished'&&w.status!=='complete'||w.status===value;
  const request=d=>d?.request_view || {state:d?.status==='pending'?'needs_input':'resolved', label:d?.status==='pending'?'Your input needed':'Resolved', revision:d?.request_revision||1, timing:d?.request_timing||'now', when:d?.request_when||'', assessment_needed:false};
  const text=v=>`<div class="coordination-copy">${h.richText(v)}</div>`;
  const activeJobs=w=>state().jobs.filter(j=>(j.outcome_key===w.key||(j.workstream_keys||[]).includes(w.key))&&['queued','running','held','stopping'].includes(j.status)&&!j.framework_deferred);
  function card(p) {
    const decision=p.owner_type==='human'?state().decisions.find(d=>d.id===p.decision_id):null;
    const affected=current().workstreams.filter(w=>w.prerequisite_keys.includes(p.key)).map(w=>w.title);
    for(const t of p.applies_to||[]){const w=current().workstreams.find(w=>w.key===t.outcome_key);affected.push((w?.title||t.outcome_key)+' / '+t.activity+' (later activity)');}
    return `<article class="panel prerequisite-card"><div class="review-labels"><span class="readiness">${h.esc(p.status==='resolved'?'Resolved':decision?request(decision).label:p.owner_type==='human'?'Team must publish a human request':p.owner_type==='team'?'Awaiting team deliverable':'Waiting for an external event')}</span><span>${h.esc(p.owner_type==='human'?'Human assignment':p.owner_type==='team'?'Team deliverable':'External dependency')}</span></div><h3>${h.esc(decision&&p.owner_type==='human'?decision.headline:p.title)}</h3><dl><dt>Owner</dt><dd>${h.esc(p.owner)}</dd><dt>${decision&&request(decision).state!=='needs_input'?'Submitted request':'Action'}</dt><dd>${text(decision&&p.owner_type==='human'?decision.summary:p.action)}</dd><dt>When</dt><dd>${h.esc(decision?request(decision).when||p.when:p.when)}</dd><dt>Completion / evidence needed</dt><dd>${text(p.completion)}</dd><dt>Affected work</dt><dd>${affected.map(h.esc).join(' · ')}</dd></dl>${h.referenceLinks(p.references)}${decision&&request(decision).state==='needs_input'?`<button class="button primary" data-route="decisions" data-focus-decision="${h.esc(decision.id)}">Report an update</button>`:decision?`<button class="button" data-route="decisions" data-focus-decision="${h.esc(decision.id)}">View request & response</button>`:''}</article>`;
  }
  function workStatus(w) {
    if(w.completion_review)return w.completion_review.label+' · '+w.completion_review.owner;
    const jobs=activeJobs(w);
    if(['ready','active'].includes(w.status)&&jobs.length)return 'Assigned · '+[...new Set(jobs.map(j=>j.status))].join(', ');
    if(w.status==='active')return 'Reported active; no task currently running';
    return {waiting:'Needs a response',ready:'Ready · awaiting assignment',blocked:'Blocked by named input',deferred:'Deferred by priority decision',complete:'Reported complete in this scope'}[w.status];
  }
  const deliveryLabels={ready:'Ready to assign',active:'Active',running:'Running',queued:'Queued',stopping:'Stopping',
    dispatch_pending:'Authorized · awaiting dispatch',held:'Held',waiting:'Waiting',blocked:'Blocked',
    review:'Awaiting review',deferred:'Deferred',complete:'Complete'};
  function deliveryInputs(inputs) {
    if(!inputs.length)return '';
    return `<ul>${inputs.map(input=>`<li><strong>${h.esc(input.title)}</strong> · ${h.esc(input.owner)}
      ${input.need?`<div>${h.esc(input.need)}</div>`:''}${input.next_check?`<small>Next check: ${h.esc(input.next_check)}</small>`:''}
      ${input.request_id?`<button class="text-button" data-route="decisions" data-focus-decision="${h.esc(input.request_id)}">View request</button>`:''}</li>`).join('')}</ul>`;
  }
  function deliveryActivity(activity) {
    const status=activity.runnable?'Ready':deliveryLabels[activity.status]||activity.status;
    return `<li><strong>${h.esc(activity.title)}</strong> · ${h.esc(status)}
      ${activity.reason?`<div>${h.esc(activity.reason)}</div>`:''}
      ${activity.predecessors.length?`<div>After ${activity.predecessors.map(h.esc).join(', ')}</div>`:''}
      ${activity.next_check_date?`<small>Next check: ${h.esc(activity.next_check_date)}</small>`:''}${deliveryInputs(activity.inputs)}</li>`;
  }
  function deliveryRow(row) {
    const unfinished=row.activities.filter(activity=>activity.status!=='complete');
    return `<article class="coordination-brief"><div class="review-labels"><span class="readiness">${h.esc(deliveryLabels[row.status]||row.status)}</span></div>
      <h4>${row.priority?`${row.priority}. `:''}${h.esc(row.title)}</h4>
      ${row.owner?`<p>${h.esc(row.owner)}</p>`:''}${row.reason?`<p>${h.esc(row.reason)}</p>`:''}
      ${row.next_step?`<p>${h.esc(row.next_step)}</p>`:''}
      ${row.next_check_date?`<small>Next check: ${h.esc(row.next_check_date)}</small>`:''}
      ${deliveryInputs(row.inputs)}${unfinished.length?`<ul>${unfinished.map(deliveryActivity).join('')}</ul>`:''}
      <button class="text-button" data-outcome-open="${h.esc(row.key)}">View outcome ${h.icon('arrow')}</button></article>`;
  }
  function nextUsableResult() {
    const view=state().delivery_readiness;
    if(!view)return '';
    const {plan,rows,hold,metrics}=view;
    const byOutcome=new Map(rows.map(row=>[row.key,row]));
    const accountable=byOutcome.get(plan?.owner_key);
    const open=rows.filter(row=>row.status!=='complete');
    const forecast=plan?.forecast_date ? `${plan.forecast_date}${plan.forecast_end_date&&plan.forecast_end_date!==plan.forecast_date?' to '+plan.forecast_end_date:''}` : 'No forecast recorded';
    const dateDrivers=(plan?.date_drivers||[]).map(driver=>{
      const owner=byOutcome.get(driver.outcome_key);
      const activity=owner?.activities.find(item=>item.key===driver.activity);
      const work=[owner?.title||driver.outcome_key,activity?.title||driver.activity].filter(Boolean).join(' / ');
      return `<li><strong>${h.esc(work)}</strong>${activity||owner?` · ${h.esc(deliveryLabels[activity?.status||owner.status]||activity?.status||owner.status)}`:''}
        <div>${h.esc(driver.reason)}</div>${driver.need_by_date?`<small>Needed by ${h.esc(driver.need_by_date)}. </small>`:''}
        ${driver.next_check_date?`<small>Next check: ${h.esc(driver.next_check_date)}</small>`:''}
        ${deliveryInputs(activity?.inputs||owner?.inputs||[])}</li>`;
    }).join('');
    const duration=seconds=>seconds<60?'under a minute':seconds<3600?`${Math.floor(seconds/60)} min`:
      seconds<86400?`${(seconds/3600).toFixed(1)} hr`:`${(seconds/86400).toFixed(1)} days`;
    const measurement=metrics ? [
      metrics.first_verified_result?.elapsed_seconds!=null?`First verified result in ${duration(metrics.first_verified_result.elapsed_seconds)}`:'',
      metrics.recorded_driver_wait_seconds>0?`${duration(metrics.recorded_driver_wait_seconds)} of recorded date-driving waits`:'',
      metrics.orchestrator_jobs_started>0?`${metrics.orchestrator_jobs_started} coordinator tasks`:'',
      metrics.client_decisions_answered>0?`${metrics.client_decisions_answered} client decisions`:'',
      metrics.print_packages_assessed>0?`${metrics.print_packages_accepted_first_version} of ${metrics.print_packages_assessed} Workshop print packages accepted on the first version`:'',
    ].filter(Boolean).join(' · ') : '';
    return `<section class="panel" aria-labelledby="next-usable-result"><h2 id="next-usable-result">Next usable result</h2>
      ${plan?`<p><strong>${h.esc(plan.milestone)}</strong></p><p><strong>Forecast</strong> ${h.esc(forecast)}</p>
        ${accountable?`<p><strong>Accountable owner</strong> ${h.esc(accountable.owner||accountable.title)} <button class="text-button" data-outcome-open="${h.esc(accountable.key)}">View outcome</button></p>`:''}
        ${plan.budget?`<p><strong>Planning budget</strong> ${h.esc(plan.budget)}</p>`:''}
        <details><summary>Acceptance tests</summary><ul>${plan.acceptance.map(test=>`<li>${h.esc(test)}</li>`).join('')}</ul></details>
        ${dateDrivers?`<h3>What sets the date</h3><ul>${dateDrivers}</ul>`:''}${measurement?`<p><small>${h.esc(measurement)}</small></p>`:''}`:
        '<p>The orchestrator has not recorded a delivery milestone yet.</p><button class="button" data-action="chat-orchestrator">Open Orchestrator</button>'}
      ${hold?`<p role="status">${h.esc(hold)}</p>`:''}
      <h3>Current work in priority order</h3>${open.length?open.map(deliveryRow).join(''):'<p>No unfinished outcome is recorded.</p>'}</section>`;
  }
  function summary() {
    const p=current();if(!p)return '';
    const open=p.prerequisites.filter(r=>r.status==='open');
    const ready=state().delivery_readiness?.rows.filter(row=>row.status==='ready')
      ||p.workstreams.filter(w=>w.status==='ready'&&!activeJobs(w).length);
    return `<section class="panel coordination-summary"><div class="section-heading"><div><div class="eyebrow">COORDINATION NOW</div><h2>${h.esc(COORDINATION_TITLE)}</h2></div><button class="button" data-route="coordination">Review assignments ${h.icon('arrow')}</button></div>${text(p.summary)}${p.workstreams.filter(w=>w.completion_review).map(w=>`<div class="coordination-brief"><strong>Orchestrator — ${h.esc(w.title)}</strong><p>${h.esc(w.completion_review.label)}</p>${text(w.completion_review.reason)}<button class="text-button" data-outcome-open="${h.esc(w.key)}">View checkpoint</button></div>`).join('')}${open.map(r=>`<div class="coordination-brief"><strong>${h.esc(r.owner)} — ${h.esc(r.title)}</strong>${(()=>{const d=state().decisions.find(d=>d.id===r.decision_id);return d?`<p>${h.esc(request(d).label)}</p>${request(d).state==='needs_input'?text(d.summary):''}<small>When: ${h.esc(request(d).when||r.when)}</small>`:`${text(r.action)}<small>When: ${h.esc(r.when)}</small>`;})()}</div>`).join('')}${ready.length?`<p><strong>Ready work awaiting the orchestrator:</strong> ${ready.map(w=>h.esc(w.title)).join(' · ')}</p>`:''}<small>Dependency review: ${h.esc(h.timestamp(p.at))}. Live task status is shown separately.</small></section>`;
  }
  function workResults() {
    const p=current(),value=selected(),rows=p.workstreams.filter(w=>matches(w,value));
    return `<p class="workstream-count" role="status">Showing ${rows.length} of ${p.workstreams.length} workstreams${value==='all'?'':' · '+filters[value]}</p><div class="coordination-work">${rows.map(w=>`<article class="panel workstream-card" data-workstream-status="${h.esc(w.status)}"><div class="review-labels"><span class="readiness workstream-status">${h.esc(workStatus(w))}</span></div><h3>${h.esc(w.title)}</h3><h4>Why / dependency judgment</h4>${text(w.reason)}<h4>Next action or review condition</h4>${w.completion_review?`<p><strong>Next owner: ${h.esc(w.completion_review.owner)}</strong></p>${text(w.completion_review.reason)}${w.completion_review.error?text(w.completion_review.error):''}${h.referenceLinks(w.completion_review.references)}`:text(w.next_step)}${w.prerequisite_keys.length?`<p><strong>Relevant inputs:</strong> ${w.prerequisite_keys.map(k=>h.esc(p.prerequisites.find(r=>r.key===k)?.title||k)).join(' · ')}</p>`:''}<button class="text-button" data-outcome-open="${h.esc(w.key)}">Explore outcome ${h.icon('arrow')}</button></article>`).join('')||'<p class="workstream-empty">No workstreams match this status. Choose another status or clear the filter.</p>'}</div>`;
  }
  function workFilter() {
    const p=current(),value=selected();
    return `<div class="workstream-toolbar"><label for="workstream-status">Workstream status<select id="workstream-status" data-workstream-filter>${Object.entries(filters).map(([key,label])=>`<option value="${key}" ${key===value?'selected':''}>${label} (${p.workstreams.filter(w=>matches(w,key)).length})</option>`).join('')}</select></label><button class="button" data-workstream-reset ${value==='all'?'disabled':''}>Clear filter</button><p>Filters use the saved plan. Live task activity is shown on each card.</p></div><div id="workstream-results">${workResults()}</div>`;
  }
  function refresh() {
    const value=selected();
    const results=document.getElementById('workstream-results');if(results)results.innerHTML=workResults();
    const select=document.getElementById('workstream-status');if(select){select.value=value;for(const option of select.options)option.textContent=`${filters[option.value]} (${current().workstreams.filter(w=>matches(w,option.value)).length})`;}
    const reset=document.querySelector('[data-workstream-reset]');if(reset)reset.disabled=value==='all';
  }
  function filter(value) {
    if(!Object.hasOwn(filters,value))return;
    preferences[state().slug]=value;try {sessionStorage.setItem(storage,JSON.stringify(preferences));} catch {}
    refresh();
  }
  function change(el) {if(!el.hasAttribute('data-workstream-filter'))return false;filter(el.value);return true;}
  function click(el) {if(!el.hasAttribute('data-workstream-reset'))return false;filter('all');document.getElementById('workstream-status')?.focus();return true;}
  function page() {
    const p=current();
    if(!p)return nextUsableResult()||`<section class="panel"><h2>A dependency review has not been recorded yet</h2><p>The orchestrator needs to identify prerequisite owners, concrete next actions and independent work.</p><button class="button" data-action="chat-orchestrator">Open Orchestrator</button></section>`;
    return `<section class="coordination-page">${nextUsableResult()}<div class="section-heading"><div><h2>Current work and dependencies</h2><p>Revision ${p.revision} · ${h.esc(h.timestamp(p.at))} · Owner: Orchestrator</p></div></div>${text(p.summary)}<h2>Prerequisites & accountable owners</h2><p>Each action identifies who should act, what to provide and which work it releases. Reporting an update starts an orchestrator assessment; it does not itself prove completion.</p>${p.prerequisites.filter(r=>r.status==='open').map(card).join('')||'<p>No open prerequisite is recorded.</p>'}<h2>Work that can proceed, wait or be deferred</h2><p>Blocked means a named input is necessary. Deferred means the orchestrator chose another priority; its reason and review condition are visible.</p>${workFilter()}${p.prerequisites.some(r=>r.status==='resolved')?`<details class="panel"><summary>Resolved prerequisites</summary>${p.prerequisites.filter(r=>r.status==='resolved').map(card).join('')}</details>`:''}</section>`;
  }
  function humanDetails(d) {
    const a=d.human_action;
    return a?`<div class="human-assignment"><strong>Assignment for ${h.esc(a.owner)}</strong><p><strong>When:</strong> ${h.esc(a.when)}</p><p><strong>Provide:</strong> ${h.esc(a.completion)}</p><p><strong>Unblocks:</strong> ${a.affected_work.map(h.esc).join(' · ')}</p><p>${request(d).state==='needs_input'?'Use the response below to provide evidence or explain what prevents this action. The orchestrator will assess it and coordinate the affected work.':request(d).state==='submitted'?'Your reply is saved. The team owns the next assessment; any remaining human action must be requested explicitly.':'This request is closed; previous instructions and replies are retained below.'}</p></div>`:'';
  }
  return {page,summary,humanDetails,request,change,click,refresh};
}
