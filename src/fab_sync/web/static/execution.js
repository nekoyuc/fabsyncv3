// Shared scheduler and native child visibility; no execution controls are inferred.
export function createExecutionUI(h) {
  const esc=h.esc,s=()=>h.state();
  const label=status=>({complete:'Completed',running:'Running',queued:'Queued',held:'Held',starting:'Starting',
    failed:'Needs attention',interrupted:'Interrupted',closed:'Closed',session_ended:'Owner session ended'}[status]||status||'Status unavailable');
  function children(items){return (items||[]).length?`<ul class="execution-children">${items.map(a=>`<li><strong>${esc(a.agent_path?.split('/').at(-1)?.replaceAll('_',' ')||'Delegated agent')}</strong><span>${esc(label(a.status))}${a.model?' · '+esc(a.model):''} · ${esc(a.id)}</span>${a.purpose?`<p>${esc(a.purpose)}</p>`:''}</li>`).join('')}</ul>`:'';}
  function portfolio(){
    const d=s().delegation_status,m=s().delivery_metrics;if(!d&&!m)return '';
    const p=d?.plan||{},title=k=>(s().outcome_views||[]).find(o=>o.key===k)?.title||k;
    const dependencies=Object.values(p.dependencies||{}).filter(x=>x.status!=='superseded');
    return `<details class="execution-portfolio"><summary>Delegation & delivery</summary>
      ${p.revision?`<p>${esc(p.rationale)}</p><dl><dt>Quality</dt><dd>${esc(p.quality)}</dd><dt>Cost</dt><dd>${esc(p.cost)}</dd><dt>Completion time</dt><dd>${esc(p.elapsed_time)}</dd></dl>`:'<p>No delegation review has been recorded yet. Existing assignments retain their agreed scope.</p>'}
      ${(d?.ready_unassigned||[]).length?`<h3>Ready scope awaiting assignment</h3><ul>${d.ready_unassigned.map(k=>`<li><strong>${esc(title(k))}</strong>${p.decisions?.[k]?` — ${esc(p.decisions[k].reason)} ${esc(p.decisions[k].wake_on||'')}`:''}</li>`).join('')}</ul>`:''}
      ${Object.values(p.capabilities||{}).length?`<h3>Shared capabilities</h3><ul>${Object.values(p.capabilities).map(c=>`<li><strong>${esc(title(c.provider))}</strong> supplies ${esc(c.contract)} to ${c.consumers.map(k=>esc(title(k))).join(', ')}.</li>`).join('')}</ul>`:''}
      ${dependencies.length?`<h3>Specific inputs</h3><ul>${dependencies.map(x=>`<li><strong>${esc(title(x.consumer))}</strong>${x.activity?' · '+esc(x.activity):''}: ${esc(x.required_output)} from ${esc(title(x.provider))}. ${esc(x.status)} · ${esc(x.acceptance)}</li>`).join('')}</ul>`:''}
      ${m?`<p>Recorded task effort: ${(m.owner_elapsed_seconds/60).toFixed(1)} owner minutes · ${(m.coordination_elapsed_seconds/60).toFixed(1)} coordination minutes · ${esc(m.central_checkpoints)} central handoffs · ${esc(m.local_continuations)} local continuations.</p><p class="field-hint">${esc(m.measurement_limits)}</p>`:''}
    </details>`;
  }
  function panel(){const p=s().work_pool;if(!p)return '';const running=p.running||[],queued=p.queued||[];
    const recent=s().jobs.filter(j=>j.subagents?.length&&!['running','queued','held','stopping'].includes(j.status)).slice(-3);
    const card=j=>`<article class="execution-worker"><div><strong>${esc(j.owner_label||j.channel)}</strong><span>${esc(j.runtime_wait&&j.status==='queued'?'Waiting for session access':label(j.status))}${j.model?' · '+esc(j.model):''}</span></div><p class="field-hint">${esc(j.project_slug)}${j.outcome_title?' · '+esc(j.outcome_title):''}</p>${j.purpose?`<p>${esc(j.purpose)}</p>`:''}${j.queue_reason?`<p class="execution-wait">${esc(j.queue_reason)}</p>`:''}${j.owner_acceptance?`<p>${esc(j.owner_acceptance.state==='accepted'?'Owner accepted the assignment':'Owner rejected the assignment')}: ${esc(j.owner_acceptance.summary)}</p>`:''}${children(j.subagents)}${j.project_slug===s().slug?`<button class="text-button" data-outcome-task="${esc(j.id)}">View task</button>`:''}</article>`;
    return `<section class="panel execution-pool" aria-label="Team activity"><div class="section-heading"><div><h2>Team activity</h2><p>${running.length} running · ${queued.length} queued · ${p.limit} work sessions shared across projects${p.project_limit?' · Up to '+p.project_limit+' per project':''}</p></div></div><p class="field-hint">Project Guide runs separately. Delegated agents appear under their accountable owner.</p>${running.length||queued.length?`<div class="execution-workers">${[...running,...queued].map(card).join('')}</div>`:'<p>No work sessions are running or queued.</p>'}${portfolio()}${recent.length?`<details><summary>Recent delegated work</summary>${recent.map(j=>`<section><strong>${esc(j.owner_label||j.channel)}</strong>${children(j.subagents)}</section>`).join('')}</details>`:''}</section>`;
  }
  return {panel,children,portfolio};
}
