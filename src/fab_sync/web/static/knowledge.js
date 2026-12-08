// One native knowledge view. Review addresses physical content, never agent use.
export function createKnowledgeUI(h) {
  const base='/api/knowledge/v3', esc=h.esc;
  let records=null, active=null, pinned=false, editing=null, query='', subject='', loading=false, lastLoad=0, error='';
  const ids=new Map();
  const submission=(key,body)=>{const signature=JSON.stringify(body);let item=ids.get(key);if(!item||item.signature!==signature){item={signature,id:crypto.randomUUID()};ids.set(key,item);}return item.id;};
  const lines=value=>(value||'').split('\n').map(s=>s.trim()).filter(Boolean);
  const field=(name,label,value='',rows=3)=>`<label>${esc(label)}<textarea name="${name}" rows="${rows}">${esc(value)}</textarea></label>`;
  async function load() {
    if(loading)return;loading=true;
    try {
      const result=await h.api(base+'/records?q='+encodeURIComponent(query)+'&subject='+encodeURIComponent(subject));
      records=result.records;
      const latest=active&&!pinned&&records.find(r=>r.id===active.id);
      if(latest&&(latest.version!==active.version||JSON.stringify(latest.physical_review)!==JSON.stringify(active.physical_review)))
        active=await h.api(base+'/records/'+encodeURIComponent(active.id));
      error='';lastLoad=Date.now();
    } catch(e){error=e.message;}
    finally{loading=false;h.render();}
  }
  async function open(id,version=null) {
    active=await h.api(base+'/records/'+encodeURIComponent(id)+(version?'?version='+version:''));pinned=Boolean(version);editing=null;
    if(!pinned&&records)records=records.map(r=>r.id===active.id?{...r,...active}:r);
    h.render();
  }
  function evidence(r) {
    return (r.evidence||[]).map(e=>{
      if(!e.saved_path)return `<li>${esc(e.label)} · ${esc(e.target)} <small>Version-bound record reference</small></li>`;
      const target=base+'/'+e.saved_path.split('/').map(encodeURIComponent).join('/');
      return `<li><a target="_blank" rel="noopener" href="${target}">${esc(e.label)}</a> <small>${e.physical?'Physical evidence':'Digital/recorded evidence'} · SHA-256 ${esc(e.sha256.slice(0,16))}…</small>${/\.(png|jpe?g|webp)$/i.test(e.saved_path)?`<img class="v3-result-image" src="${target}" alt="${esc(e.label)}">`:''}</li>`;
    }).join('');
  }
  function detail(r) {
    const review=r.physical_review;
    return `<article class="v3-card" data-knowledge-record="${esc(r.id)}"><span class="v3-tag">${esc(r.kind)} · v${r.version} · ${esc(r.state)}</span><h2>${esc(r.title)}</h2><p class="knowledge-prose">${esc(r.content)}</p><p><strong>Subjects:</strong> ${r.subjects.map(esc).join(', ')}</p>${r.applies_when?`<h3>Where it might help</h3><p class="knowledge-prose">${esc(r.applies_when)}</p>`:''}${r.conditions.length?`<ul>${r.conditions.map(c=>`<li>${esc(c.name)}: ${esc(c.value)}</li>`).join('')}</ul>`:''}${r.exclusions?`<p><strong>Limits:</strong> ${esc(r.exclusions)}</p>`:''}<h3>Support and uncertainty</h3>${r.quality.length?`<ul>${r.quality.map(q=>`<li><strong>${esc(q.dimension)}:</strong> ${esc(q.assessment)}${q.basis?' · '+esc(q.basis):''}</li>`).join('')}</ul>`:'<p>Unassessed support remains unknown.</p>'}${r.physical_content?`<section class="knowledge-physical"><h3>Physical content</h3><p class="knowledge-prose">${esc(r.physical_content)}</p><p><strong>Content review:</strong> ${esc(review.status.replaceAll('_',' '))}</p>${review.comment?`<blockquote>${esc(review.comment)}<small>Human review of the same physical content · v${review.reviewed_version}</small></blockquote>`:''}<p class="v3-note">Review covers physical memories, evidence, cases and lessons. It does not approve judgment, retrieval, applicability or use.</p><form data-knowledge-form="review" data-record="${esc(r.id)}" data-version="${r.version}" data-token="${esc(r.physical_token)}"><label>Physical content assessment<select name="status"><option value="confirmed" ${review.status==='confirmed'?'selected':''}>Physical content confirmed</option><option value="needs_correction" ${review.status==='needs_correction'?'selected':''}>Physical content needs correction</option></select></label>${field('comment','Physical content review notes',review.comment||'')}<button class="button" type="submit">Save physical content review</button></form></section>`:'<p class="v3-note">Digital/other knowledge is assessed and refined by agents. There is no human-review or publication step.</p>'}<h3>Evidence</h3><ul>${evidence(r)||'<li>No supporting evidence attached; this remains an attributed finding or hypothesis.</li>'}</ul>${r.use_of?`<h3>Decision and reported outcome</h3><p>${esc(r.use_of.mode)} ${esc(r.use_of.record_id)}@${r.use_of.record_version} · ${esc(r.use_of.outcome)}</p><p>${esc(r.use_of.decision)}</p>`:''}${r.uses.length?`<h3>Reported applications</h3><p class="v3-note">Applications are observations, not independent proof of benefit.</p>${r.uses.map(u=>`<button class="button" data-knowledge-open="${esc(u.id)}">${esc(u.use_of.mode)} · ${esc(u.use_of.outcome)} · ${esc(u.origin.project_slug||u.origin.actor)}</button>`).join('')}`:''}<details><summary>Origin and versions</summary><p>${esc(r.origin.actor)} · ${esc(r.origin.project_slug||'Shared context')} · ${esc(r.origin.task_id||'Direct contribution')}</p><p>Record ${esc(r.id)} · ${esc(r.at)}</p><div>${r.versions.map(v=>`<button class="button" data-knowledge-open="${esc(r.id)}" data-version="${v}">Version ${v}</button>`).join('')}</div></details><div class="v3-actions"><button class="button" data-knowledge-edit="${esc(r.id)}">Revise record</button><a class="button" href="${base}/records/${encodeURIComponent(r.id)}?version=${r.version}" target="_blank" rel="noopener">Read exact JSON version</a></div></article>`;
  }
  function editor(r) {
    const value=r||{kind:'observation',title:'',content:'',subjects:[],physical_content:'',applies_when:'',conditions:[],exclusions:'',quality:[],evidence:[],state:'active'};
    const refs=value.evidence.map(e=>e.reuse_reference||Object.fromEntries(['kind','target','label','physical'].map(k=>[k,e[k]])));
    return `<article class="v3-card"><h2>${r?'Revise knowledge':'Retain useful knowledge'}</h2><p>Keep the useful finding and conditions. No procedure or complete quality checklist is required.</p><form data-knowledge-form="record" data-record="${r?esc(r.id):''}" data-version="${r?r.version:0}" data-project="${esc(h.state()?.slug||'')}"><label>Record role<select name="kind">${['memory','observation','case','lesson'].map(k=>`<option ${k===value.kind?'selected':''} value="${k}">${k}</option>`).join('')}</select></label><label>Title<input name="title" value="${esc(value.title)}" maxlength="240" required></label>${field('content','Useful finding, context or claim',value.content,5)}<label>Subjects (comma separated)<input name="subjects" value="${esc(value.subjects.join(', '))}" required></label>${field('applies_when','Where it might help',value.applies_when)}${field('exclusions','Limitations or exclusions',value.exclusions)}${field('physical_content','Physical content for review (leave empty for digital/other claims)',value.physical_content)}<details><summary>Conditions, quality and evidence</summary>${field('conditions','Relevant conditions (one name=value per line)',value.conditions.map(c=>c.name+'='+c.value).join('\n'))}${field('quality','Quality assessments (JSON array; optional)',JSON.stringify(value.quality,null,2),5)}${field('evidence','Evidence references (JSON array; optional)',refs.length?JSON.stringify(refs,null,2):'[]',5)}<p class="v3-note">Use artifact, document, task, knowledge or retained evidence references. Physical evidence must have physical=true and corresponding physical content.</p></details><label>Availability<select name="state"><option value="active" ${value.state==='active'?'selected':''}>Active</option><option value="retired" ${value.state==='retired'?'selected':''}>Retired from normal retrieval</option></select></label><div class="v3-actions"><button class="button primary" type="submit">Save knowledge</button><button class="button" type="button" data-knowledge-cancel="">Cancel</button></div></form></article>`;
  }
  function page() {
    if(records===null&&!loading)queueMicrotask(load);
    return `<div class="v3-intro"><span class="v3-tag">ONE KNOWLEDGE SYSTEM</span><h2>Experience that helps the next assignment.</h2><p>Find useful discoveries, their conditions and evidence. Agents choose how to apply, adapt or ignore them. Human review addresses physical content only.</p></div><section class="v3-card"><form data-knowledge-form="search"><label>Find relevant knowledge<input name="query" value="${esc(query)}" placeholder="Problem, tool, discovery…"></label><label>Subject<input name="subject" value="${esc(subject)}" placeholder="Optional exact subject"></label><div class="v3-actions"><button class="button" type="submit">Search knowledge</button><button class="button" type="button" data-knowledge-new="">Retain knowledge</button></div></form>${error?`<p class="v3-error" role="alert">${esc(error)}</p>`:''}</section>${editing!==null?editor(editing||null):''}<div class="knowledge-layout"><div>${records?.length?records.map(r=>`<article class="v3-card"><span class="v3-tag">${esc(r.kind)} · v${r.version}</span><h3><button class="text-button" data-knowledge-open="${esc(r.id)}">${esc(r.title)}</button></h3><p>${esc(r.content.slice(0,250))}${r.content.length>250?'…':''}</p><small>${r.subjects.map(esc).join(' · ')} · origin: ${esc(r.origin.project_slug||r.origin.actor)}</small>${r.physical_token?`<p>Physical content review: ${esc(r.physical_review.status.replaceAll('_',' '))}</p>`:''}${r.match?.mismatched.length?`<p class="v3-error">Different conditions: ${r.match.mismatched.map(esc).join(', ')}</p>`:''}${r.match?.unknown.length?`<p class="v3-note">Unconfirmed conditions: ${r.match.unknown.map(esc).join(', ')}</p>`:''}</article>`).join(''):`<section class="v3-card"><h3>${loading?'Opening knowledge…':'No matching knowledge yet'}</h3><p>The native library starts independently of old knowledge and methods. Useful new discoveries can be retained during ordinary agent work.</p></section>`}</div><div>${active&&editing===null?detail(active):''}</div></div>`;
  }
  async function click(el) {
    if(el.hasAttribute('data-knowledge-new')){editing=false;h.render();return true;}
    if(el.hasAttribute('data-knowledge-cancel')){editing=null;h.render();return true;}
    if(el.dataset.knowledgeOpen){await open(el.dataset.knowledgeOpen,el.dataset.version);return true;}
    if(el.dataset.knowledgeEdit){editing=active;h.render();return true;}
    return false;
  }
  async function submit(form,data) {
    const kind=form.dataset.knowledgeForm;if(!kind)return false;
    if(kind==='search'){query=data.query;subject=data.subject;await load();return true;}
    if(kind==='review'){
      const body={expected_version:Number(form.dataset.version),expected_physical_token:form.dataset.token,status:data.status,comment:data.comment};
      await h.api(base+'/records/'+form.dataset.record+'/review',{...body,request_id:submission('review:'+form.dataset.record,body)});
      await open(form.dataset.record);await load();h.toast('Physical content review saved.');return true;
    }
    const conditions=lines(data.conditions).map(v=>{const n=v.indexOf('=');if(n<1)throw new Error('Each condition needs name=value.');return {name:v.slice(0,n).trim(),value:v.slice(n+1).trim()};});
    const value={id:form.dataset.record||null,expected_version:Number(form.dataset.version),kind:data.kind,title:data.title,content:data.content,
      physical_content:data.physical_content,subjects:data.subjects.split(',').map(v=>v.trim()).filter(Boolean),applies_when:data.applies_when,
      conditions,exclusions:data.exclusions,quality:JSON.parse(data.quality||'[]'),
      evidence:JSON.parse(data.evidence||'[]'),state:data.state};
    const body={project_slug:form.dataset.project||null,value};
    const receipt=await h.api(base+'/records',{...body,request_id:submission('record:'+form.dataset.record,body)});
    editing=null;await open(receipt.id);await load();h.toast('Knowledge saved.');return true;
  }
  function poll(){if(records!==null&&!loading&&editing===null&&Date.now()-lastLoad>6000&&!document.activeElement?.closest('[data-knowledge-form]'))load();}
  function reference(r){
    return `<article class="context-body"><p>${esc(r.kind)} · ${esc(r.id)}@${r.version} · ${r.subjects.map(esc).join(', ')}</p><p class="knowledge-prose">${esc(r.content)}</p><p><strong>Applicability:</strong> ${esc(r.applies_when||'Not assessed.')}</p>${r.conditions.length?`<ul>${r.conditions.map(c=>`<li>${esc(c.name)}: ${esc(c.value)}</li>`).join('')}</ul>`:''}<p><strong>Limits:</strong> ${esc(r.exclusions||'Not assessed.')}</p>${r.quality.length?`<h3>Support and uncertainty</h3><ul>${r.quality.map(q=>`<li>${esc(q.dimension)}: ${esc(q.assessment)} · ${esc(q.basis)}</li>`).join('')}</ul>`:''}${r.physical_content?`<h3>Physical content</h3><p class="knowledge-prose">${esc(r.physical_content)}</p><p>Content review: ${esc(r.physical_review.status)}</p>`:''}<h3>Evidence</h3><ul>${evidence(r)||'<li>No attached supporting evidence.</li>'}</ul><p>Origin: ${esc(r.origin.project_slug||r.origin.actor)} · ${esc(r.origin.task_id||'Direct contribution')}</p><p class="v3-note">This is the exact cited version. Knowledge is advisory; its review does not authorize execution.</p></article>`;
  }
  return {page,click,submit,poll,reference};
}
