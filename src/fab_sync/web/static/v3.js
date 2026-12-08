export function createV3UI(h) {
  const s = () => h.state(), esc = h.esc;
  const endpoint = path => `/api/projects/${encodeURIComponent(s().slug)}/${path}`;
  const drafts = new Map();
  const submissionIds = new Map();
  const key = form => `${form.dataset.v3Project || s().slug}:${form.id}`;
  function remember() {
    for (const form of document.querySelectorAll('form[data-v3-form]'))
      drafts.set(key(form), Object.fromEntries(new FormData(form)));
  }
  function restore() {
    for (const form of document.querySelectorAll('form[data-v3-form]')) {
      const draft = drafts.get(key(form));
      if (draft) for (const [name, value] of Object.entries(draft)) {
        const field = form.elements.namedItem(name);
        if (field) {
          if(field.tagName==='SELECT' && [...field.options].some(o=>o.value===value && o.disabled))
            field.value=[...field.options].find(o=>!o.disabled)?.value || '';
          else field.value = value;
        }
      }
    }
  }
  const field = (name, label, type='textarea', value='') => `<label>${esc(label)}${type==='textarea' ? `<textarea name="${name}" rows="4" required>${esc(value)}</textarea>` : `<input name="${name}" type="${type}" value="${esc(value)}">`}</label>`;
  function refs(result) {
    const seen=new Set(), evidence=[...result.pinned_evidence,...result.criteria.flatMap(c=>c.pinned_evidence || [])].filter(r=>{const k=r.kind+':'+r.target;if(seen.has(k))return false;seen.add(k);return true;});
    return evidence.map(ref => {
      if(ref.kind==='knowledge' && /^K-[a-f0-9]{16}@[1-9][0-9]*$/.test(ref.target)) return `<li><button type="button" class="context-reference" data-context-ref="${esc(JSON.stringify(ref))}">${esc(ref.label || ref.target)}<small>Knowledge · ${esc(ref.target)}</small></button></li>`;
      if (!ref.archived_path && ref.kind !== 'artifact') return `<li>${esc(ref.label || ref.target)} <small>${esc(ref.kind)} · ${esc(ref.target)}</small></li>`;
      const path=ref.archived_path || ref.target;
      const url = endpoint(`file?path=${encodeURIComponent(path)}&sha256=${encodeURIComponent(ref.sha256)}`);
      return `<li><a href="${url}" data-context-ref="${esc(JSON.stringify({kind:'artifact',target:path,label:ref.label,sha256:ref.sha256}))}">${esc(ref.label || ref.target)}</a>${ref.kind==='document' ? `<small>Document · ${esc(ref.target)}</small>` : ''}<small>SHA-256 ${esc((ref.sha256 || '').slice(0,16))}…</small>${/\.(png|jpe?g|webp)$/i.test(path) ? `<img class="v3-result-image" src="${url}" alt="${esc(ref.label)} — saved published evidence">` : ''}</li>`;
    }).join('');
  }
  function results() {
    const packages = s().result_views || Object.values(s().result_packages || {}).reverse();
    return `<div class="v3-intro"><span class="v3-tag">CLIENT WORKSPACE</span><h2>Evaluate what the team made.</h2><p>Review the evidence, describe what works, and request changes. The team owns the execution details.</p></div>${packages.length ? packages.map(r => {
      const feedback = Object.values(s().result_feedback || {}).filter(f => f.result_id===r.id);
      return `<article class="v3-card" data-result-id="${esc(r.id)}"><div class="v3-card-heading"><h2>${esc(r.title)}</h2><span class="v3-tag">${esc(r.client_evaluation.replaceAll('_',' '))}</span></div><p>${esc(r.summary)}</p>${r.stale_reason ? `<p class="v3-error" role="status">Earlier result: ${esc(r.stale_reason)} Saved evidence remains available. You can comment on this version.</p>` : ''}<ul class="v3-evidence">${refs(r)}</ul><div class="v3-table-wrap"><table><thead><tr><th>Criterion</th><th>Evidence assessment</th><th>Finding</th></tr></thead><tbody>${r.criteria.map(c=>`<tr><th>${esc(c.criterion)}</th><td>${esc(c.assessment.replaceAll('_',' '))}</td><td>${esc(c.finding)}</td></tr>`).join('')}</tbody></table></div>${r.limitations.length ? `<h3>What remains uncertain</h3><ul>${r.limitations.map(l=>`<li>${esc(l)}</li>`).join('')}</ul>` : ''}<details><summary>Evidence and review record</summary><p>Published ${esc(r.at)} · ${esc(r.independent_check_task_ids.length)} independent check tasks</p><p>Result token <code>${esc(r.token)}</code></p><p>Scope versions: ${r.outcome_keys.map(k=>`${esc(k)} · ${esc(r.scope_bindings[k].revision)}`).join(', ')}</p></details>${feedback.length ? `<div class="v3-feedback-history"><h3>Your evaluations</h3>${feedback.map(f=>`<blockquote><strong>${esc(f.kind.replaceAll('_',' '))}</strong><p>${esc(f.comment)}</p><small>${esc(f.at)}</small></blockquote>`).join('')}</div>` : ''}<form id="v3-feedback-${esc(r.id)}" data-v3-project="${esc(s().slug)}" data-v3-form="feedback" data-result="${esc(r.id)}" data-token="${esc(r.token)}"><fieldset ${s().is_example?'disabled':''}><h3>Your evaluation</h3>${s().is_example?'<p>This frozen example is read-only. Create a project to send actual result feedback.</p>':''}<label>Response<select name="kind"><option value="request_changes" ${r.stale_reason?'disabled':''}>Request changes</option><option value="accept" ${r.stale_reason?'disabled':''}>Accept this result</option><option value="comment" ${r.stale_reason?'selected':''}>Save an evaluation comment</option></select></label>${field('comment','What meets your goals, and what should change?')}<p class="v3-note">Submitting sends an explicit evaluation to the team. Acceptance records your judgment of this result; it does not change requirements or technical evidence.</p><button class="button primary" type="submit">Send evaluation</button></fieldset></form></article>`;
    }).join('') : `<section class="v3-card"><h3>No result package yet</h3><p>Start a project with your desired outcomes. The team will prepare a readable result package when there is useful evidence for you to evaluate.</p><button class="button" data-action="chat-orchestrator">Discuss project goals</button></section>`}`;
  }
  function readings() {
    const jobs = (s().guide_jobs || []).filter(j=>j.trigger==='reading_document').reverse();
    return `<div class="v3-intro"><span class="v3-tag">PROJECT GUIDE · READ ONLY</span><h2>Understand the process when you want to.</h2><p>Ask for a readable document using existing evidence and illustrations. Reading requests use the Guide’s separate queue and leave project execution unchanged.</p></div><section class="v3-card"><form id="v3-reading-request" data-v3-project="${esc(s().slug)}" data-v3-form="reading">${field('question','What would you like explained?','textarea','Explain the current design, the alternatives considered, the evidence behind the choices, and what remains uncertain. Use existing illustrations where available.')}<button class="button primary" type="submit">Prepare reading document</button></form></section><div class="v3-document-grid">${jobs.map(j=>`<article class="v3-card"><span class="v3-tag">${esc(j.status)}</span><h3>${esc(j.headline || 'Reading document')}</h3><p>${esc(j.summary || j.prompt)}</p><small>Requested ${esc(j.created_at)}</small>${j.error ? `<p class="v3-error">${esc(j.error)}</p>` : ''}${j.status==='complete' ? `<div class="v3-actions"><a class="button" href="${endpoint(`readings/${j.id}/html`)}" target="_blank" rel="noopener">Read document</a><a class="button" href="${endpoint(`readings/${j.id}/html?download=1`)}">Download HTML</a></div><p class="v3-note">Saved snapshot. Refresh by requesting a new document.</p>` : ['queued','running'].includes(j.status) ? `<button class="button" data-v3-cancel="${esc(j.id)}">Cancel request</button>` : ''}</article>`).join('')}</div>`;
  }
  function autonomy() {
    const a=s().authority, r=s().v3_resources;
    const fmt=v=>v==null?'Unknown':Math.round(v).toLocaleString();
    return `<div class="v3-intro"><span class="v3-tag">DELEGATION & RESOURCES</span><h2>Set the boundaries. Let the team work.</h2><p>You own outcomes, preferences, material scope changes and commitments outside existing delegation. The orchestrator chooses plans and internal effort; each owner carries its work through local corrections and checks.</p></div><section class="v3-card"><h3>Client boundaries</h3><p>There is no client time limit unless you set one here. Internal working allowances can be revised by the orchestrator without asking you for funding approval.</p><form id="v3-authority" data-v3-project="${esc(s().slug)}" data-v3-form="authority" data-revision="${a.revision}"><fieldset ${s().is_example?'disabled':''}><label>Optional cumulative agent-session time limit (minutes)<input name="effort_minutes" type="number" min="1" step="1" value="${a.hard_effort_seconds==null?'':a.hard_effort_seconds/60}"></label><p class="v3-note">This sums execution sessions, including concurrent owners. It is not a dollar budget, calendar duration, child usage or human labor. Leave blank for no client limit.</p><label>Optional stop time (ISO 8601 with time zone)<input name="stop_at" placeholder="2026-12-01T18:00:00-08:00" value="${esc(a.stop_at || '')}"></label><label>Explicit delegated external commitments (one per line)<textarea name="external_commitments" rows="3">${esc(a.external_commitments.join('\n'))}</textarea></label><p class="v3-note">Stage 1 supports digital research and design. Recording a delegation does not add purchasing, fabrication or device control tools.</p><button class="button" type="submit">Save client boundaries</button></fieldset></form></section><section class="v3-card"><h3>Resource record</h3><div class="v3-stat-grid"><div><strong>${fmt(r.elapsed_session_seconds/60)}</strong><span>Execution session minutes</span></div><div><strong>${fmt(r.known_turn_tokens)}</strong><span>Known turn tokens</span></div><div><strong>${r.observed_child_count}</strong><span>Observed child agents</span></div><div><strong>Unknown</strong><span>Billed cost</span></div></div><p>${esc(r.elapsed_definition)}</p><p>Turn usage received for ${r.token_coverage.sessions_with_turn_usage} of ${r.token_coverage.sessions_total} execution sessions. Child usage and billing coverage remain unknown. Guide: ${r.guide.sessions} separate sessions.</p><div class="v3-table-wrap"><table><thead><tr><th>Owner</th><th>Session minutes</th><th>Sessions</th><th>Known tokens</th></tr></thead><tbody>${Object.entries(r.owners).map(([k,o])=>`<tr><th>${esc(o.owner)}</th><td>${fmt(o.elapsed_seconds/60)}</td><td>${o.sessions}</td><td>${o.token_sessions ? fmt(o.tokens) : 'Unknown'}</td></tr>`).join('')}</tbody></table></div><details><summary>Event receipts and internal allocations</summary><pre>${esc(JSON.stringify({events:s().v3_events,allocations:s().effort_accounts},null,2))}</pre></details></section>`;
  }
  async function submit(form,data) {
    const kind=form.dataset.v3Form;
    if(!kind)return false;
    if(form.dataset.v3Project!==s().slug)throw new Error('The selected project changed. Reopen the form before sending.');
    remember();
    const formKey=key(form), signature=JSON.stringify(data);
    let submission=submissionIds.get(formKey);
    if(!submission || submission.signature!==signature) {
      submission={id:crypto.randomUUID(),signature}; submissionIds.set(formKey,submission);
    }
    if(kind==='feedback') await h.api(endpoint('result-feedback'),{request_id:submission.id,result_id:form.dataset.result,expected_token:form.dataset.token,...data});
    if(kind==='reading') await h.api(endpoint('readings'),{request_id:submission.id,...data});
    if(kind==='authority') await h.api(endpoint('authority'),{expected_revision:Number(form.dataset.revision),hard_effort_seconds:data.effort_minutes ? Number(data.effort_minutes)*60 : null,stop_at:data.stop_at || null,external_commitments:data.external_commitments.split('\n').map(v=>v.trim()).filter(Boolean)});
    form.reset();
    drafts.delete(formKey);
    submissionIds.delete(formKey);
    h.toast(kind==='reading'?'Reading request saved in the Guide queue.':kind==='feedback'?'Your evaluation was saved for the team.':'Client boundaries saved.');
    await h.refresh(true);
    return true;
  }
  async function click(el) {
    if(!el.dataset.v3Cancel)return false;
    await h.api(endpoint('stop'),{id:el.dataset.v3Cancel});
    await h.refresh(true);return true;
  }
  return {page:route=>route==='results'?results():route==='readings'?readings():autonomy(),submit,click,remember,restore};
}
