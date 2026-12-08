// Discussion has separate records and polling; it never posts to execution chat.
export function createDiscussionUI(h) {
  let slug=null,selected=null,threads=[],current=null,pool={limit:3,running:0,queued:0},loading=false,error='',dirty=false;
  let focus=null,scroll=null;
  const drafts=new Map(),requests=new Map(),busy=new Set();
  const esc=h.esc,terminal=new Set(['complete','failed','cancelled','interrupted']);
  const labels={summary:'Discussion summary',requested_changes:'Requested outcomes and changes',preferences:'Client preferences',suggestions:'Suggestions for the team to assess',open_questions:'Open questions',evidence:'Evidence and limitations'};
  const base=(id=selected)=>`/api/projects/${encodeURIComponent(slug)}/discussions${id?'/'+encodeURIComponent(id):''}`;
  const key=()=>`${slug}:${selected}`;
  const request=(name,payload)=>{
    const signature=JSON.stringify(payload),old=requests.get(name);
    const value=old?.signature===signature?old:{signature,id:crypto.randomUUID()};requests.set(name,value);
    return {...payload,request_id:value.id};
  };
  function project(){
    if(slug===h.state()?.slug)return;
    slug=h.state()?.slug;threads=[];current=null;error='';dirty=false;
    try{selected=sessionStorage.getItem('fabsync-discussion:'+slug);}catch{selected=null;}
  }
  function remember(){try{sessionStorage.setItem('fabsync-discussion:'+slug,selected||'');}catch{}}
  async function load(force=false){
    project();if(!slug||loading)return;loading=true;const at=slug,id=selected;
    try{
      const listing=await h.api(base(null));if(slug!==at||h.state()?.slug!==at)return;
      threads=listing.discussions;pool=listing.pool;
      if(!threads.some(t=>t.id===selected)){selected=threads[0]?.id||null;remember();}
      const next=selected?await h.api(base()):null;
      if(slug!==at||h.state()?.slug!==at||id&&id!==selected&&threads.some(t=>t.id===id))return;
      const signature=JSON.stringify({current,pool}),changed=signature!==JSON.stringify({current:next,pool:next?.pool||pool});
      current=next;pool=next?.pool||pool;error='';dirty ||=changed||force;
      if(dirty&&!document.querySelector('#modal[open]')&&h.active()){dirty=false;h.render();}
    }catch(e){if(slug===at){error=e.message;if(h.active())h.render();}}
    finally{loading=false;}
  }
  function beforeRender(){
    const input=document.querySelector('#discussion-message');
    focus=input&&document.activeElement===input?{start:input.selectionStart,end:input.selectionEnd}:null;
    const list=document.querySelector('.discussion-messages');
    scroll=list?{top:list.scrollTop,bottom:list.scrollHeight-list.clientHeight-list.scrollTop<70}:null;
  }
  function afterRender(){
    const input=document.querySelector('#discussion-message');
    if(focus&&input){input.focus({preventScroll:true});input.setSelectionRange(focus.start,focus.end);}
    const list=document.querySelector('.discussion-messages');
    if(list)list.scrollTop=!scroll||scroll.bottom?list.scrollHeight:scroll.top;
  }
  const duration=seconds=>seconds<60?`${Math.round(seconds)}s`:`${Math.floor(seconds/60)}m ${Math.round(seconds%60)}s`;
  function usage(){
    const u=current?.usage;if(!u)return '';
    return `<details class="discussion-usage" ${h.disclosure("discussion-usage",key())}><summary>Discussion resources</summary><p>${esc(duration(u.agent_seconds))} of agent time · ${u.recorded_tokens==null?'Token usage unavailable':`${u.recorded_tokens.toLocaleString()} recorded tokens (${u.turns_reported}/${u.turns_started} turns reported)`} · Dollar cost unavailable</p><p>Recorded separately from project execution. Concurrent participants each occupy a Discussion slot.</p></details>`;
  }
  function sources(m){
    const items=m.sources||[];
    return items.length?`<details class="discussion-sources" ${h.disclosure("discussion-source",key()+":"+m.id)}><summary>Evidence used · snapshot ${esc(h.timestamp(m.snapshot_at))}</summary>${items.map(s=>{
      const image=s.available_image?`<a href="${base()}/images/${encodeURIComponent(m.job_id)}?source=${encodeURIComponent(s.id)}" target="_blank" rel="noopener"><img loading="lazy" src="${base()}/images/${encodeURIComponent(m.job_id)}?source=${encodeURIComponent(s.id)}" alt="${esc(s.label)}"></a>`:'';
      return `<figure>${image}<figcaption>${esc(s.label||s.id)}</figcaption>${s.file?.sha256?`<small>Captured file · ${esc(s.file.sha256.slice(0,12))}</small>`:''}</figure>`;
    }).join('')}</details>`:'';
  }
  function messages(){
    if(!current?.messages.length)return `<div class="chat-empty"><h2>Think it through with the orchestrator.</h2><p>Explore ideas, inspect evidence, challenge assumptions and discuss alternatives. The orchestrator can bring in an owner when their expertise helps.</p><p>This conversation has no project authority. Use a reviewed report when you want to give the team instructions.</p></div>`;
    return current.messages.map(m=>`<article class="message ${m.role}" data-discussion-message="${esc(m.id)}"><div class="message-meta"><strong>${m.role==='human'?'You':esc(m.participant_label||'Orchestrator')} ${m.role==='assistant'?'<small>· Discussion</small>':''}</strong><time>${esc(h.timestamp(m.at))}</time></div>${m.headline?`<h3>${esc(m.headline)}</h3>`:''}<div class="message-body">${h.richText(m.text)}</div>${sources(m)}</article>`).join('');
  }
  function progress(){
    return (current?.rounds||[]).filter(r=>!terminal.has(r.status)).map(r=>{
      const jobs=current.jobs.filter(j=>j.round_id===r.id&&['queued','running','stopping'].includes(j.status));
      return `<div class="discussion-progress" role="status"><span>${r.status==='queued'?'Queued for Discussion':jobs.map(j=>`${esc(j.participant==='orchestrator'?'Orchestrator':current.participants[j.participant]||j.participant)} · ${j.phase==='report'?'drafting report':j.status}`).join(' · ')||'Gathering owner replies'}</span><button class="text-button" data-discussion-cancel="${esc(r.id)}">Stop reply</button></div>`;
    }).join('')+(current?.jobs||[]).filter(j=>['failed','interrupted'].includes(j.status)).slice(-2).map(j=>`<details class="chat-error"><summary>${esc(j.participant==='orchestrator'?'Orchestrator':current.participants[j.participant]||j.participant)} · ${esc(j.status)}</summary><p>${esc(j.error||'This discussion reply did not complete.')}</p><p>Send a follow-up to continue the discussion.</p></details>`).join('');
  }
  function reports(){
    const latest=current?.reports.at(-1);if(!latest)return '';
    const newer=current.messages.some(m=>m.round>latest.basis_round);
    const pending=current.reports.filter(r=>r.status==='sending'&&r.version!==latest.version);
    return `<section class="panel discussion-report" aria-label="Discussion report"><div><span class="badge">${latest.status==='sent'?'Sent to team':latest.status==='sending'?'Delivery needs reconciliation':'Draft · not sent'}</span><h3>${esc(latest.report.title)}</h3><p>Version ${latest.version} · ${esc(h.timestamp(latest.created_at))}${newer?' · Discussion has continued since this draft.':''}</p>${latest.receipt?`<p>Saved intake: ${esc(latest.receipt.status)}. The execution scheduler controls when the team acts.</p>`:''}</div><div class="button-row"><button class="button" data-discussion-review="${latest.version}">${latest.status==='sent'?'View sent report':'Review report'}</button><a class="button" href="${base()}/reports/${latest.version}/html?download=1" download>Download</a>${pending.map(r=>`<button class="button" data-discussion-review="${r.version}">Reconcile delivery of version ${r.version}</button>`).join('')}</div><details><summary>Report versions · ${current.reports.length}</summary>${current.reports.map(r=>`<button class="text-button" data-discussion-review="${r.version}">Version ${r.version} · ${esc(r.status)}</button>`).join('')}</details></section>`;
  }
  function page(){
    project();if(!current&&!loading)queueMicrotask(()=>load());
    const active=current?.rounds.some(r=>!terminal.has(r.status));
    return `<section class="discussion-page"><div class="discussion-toolbar"><label>Discussion<select id="discussion-select" aria-label="Choose discussion">${threads.map(t=>`<option value="${t.id}" ${t.id===selected?'selected':''}>${esc(t.title)}</option>`).join('')||'<option>No discussions yet</option>'}</select></label><button class="button" data-discussion-new>New discussion</button></div><p class="discussion-boundary">Exploration only · Orchestrator hosts · Owners join when needed · Send a reviewed report to instruct the team.</p><div class="discussion-pool" aria-label="Discussion agent slots">${pool.running} of ${pool.limit} reserved Discussion slots in use${pool.queued?` · ${pool.queued} queued`:''}. Project execution and Guide slots are separate.</div>${error?`<p class="notice" role="alert">${esc(error)} <button class="text-button" data-discussion-retry>Retry</button></p>`:''}${current?`<div class="discussion-participants">${Object.entries(current.participants).map(([k,v])=>`<span class="badge">${esc(v)}${k==='orchestrator'?' · Host':''}</span>`).join('')}</div><div class="discussion-messages" aria-live="polite" aria-label="Discussion messages">${messages()}${progress()}</div><form id="discussion-message-form"><label class="sr-only" for="discussion-message">Message the discussion</label><textarea id="discussion-message" name="message" rows="3" maxlength="12000" placeholder="Explore a question with the orchestrator…" ${!h.available()?'disabled':''}>${esc(drafts.get(key())||'')}</textarea><div class="button-row"><small>${active?'Messages queue in order within this discussion.':'Enter sends · Shift+Enter adds a line'}</small><button class="button primary" type="submit" ${!h.available()||busy.has('message')?'disabled':''}>${active?'Queue message':'Send message'}</button></div></form><div class="discussion-report-actions"><button class="button" data-discussion-draft ${!h.available()||!current.messages.some(m=>m.role==='assistant')||busy.has('draft')?'disabled':''}>Prepare instruction report</button><small>Creates a private draft for your review.</small></div>${reports()}${usage()}`:`<div class="chat-empty"><h2>A separate space for discussion.</h2><p>Start with the orchestrator. Invite other expertise through the conversation as needed.</p><button class="button primary" data-discussion-new>Start a discussion</button></div>`}</section>`;
  }
  function review(version){
    const report=current?.reports.find(r=>r.version===Number(version));if(!report)return;
    const r=report.report,latest=current.reports.at(-1).version===report.version;
    h.modal('Review discussion report',`<div class="discussion-report-preview"><p class="notice">${report.status==='sent'?'This exact version was sent to the team.':'Only Send this version to team creates project instructions.'}</p><p>Version ${report.version} · Based on discussion through round ${report.basis_round}</p><h3>${esc(r.title)}</h3>${Object.entries(labels).filter(([k])=>r[k]).map(([k,label])=>`<section><h4>${label}</h4><div>${h.richText(r[k])}</div></section>`).join('')}${(report.source_refs||[]).length?`<section><h4>Selected evidence included on Send</h4>${report.source_refs.map(source=>`<figure>${source.available_image?`<img class="full-preview" src="${base()}/images/${encodeURIComponent(source.job_id)}?source=${encodeURIComponent(source.source_id)}" alt="${esc(source.label)}">`:''}<figcaption>${esc(source.label)}</figcaption><small>${esc(source.source_id)}</small>${source.captured_record_excerpt?`<details><summary>Captured source record</summary><pre style="white-space:pre-wrap">${esc(source.captured_record_excerpt)}</pre></details>`:""}</figure>`).join('')}</section>`:''}<div class="button-row">${latest&&report.status!=='sending'?`<button class="button" data-discussion-edit="${report.version}">Edit draft</button>`:''}${report.status!=='sent'&&(latest||report.status==='sending')?`<button class="button primary" data-discussion-send="${report.version}">${report.status==='sending'?'Reconcile saved delivery':'Send this version to team'}</button>`:''}<a class="button" href="${base()}/reports/${report.version}/html?download=1" download>Download report</a></div></div>`);
  }
  async function action(name,fn){if(busy.has(name))return;busy.add(name);try{return await fn();}finally{busy.delete(name);}}
  async function click(el){
    if(el.hasAttribute('data-discussion-new')){
      project();h.formModal('New discussion','discussion-create-form',h.input('Title','title','Project discussion','text','maxlength="200" required'),'Start discussion');return true;
    }
    if(el.hasAttribute('data-discussion-retry')){await load(true);return true;}
    if(el.dataset.discussionReview){review(el.dataset.discussionReview);return true;}
    if(el.dataset.discussionEdit){
      const r=current.reports.find(r=>r.version===Number(el.dataset.discussionEdit));
      h.formModal('Edit discussion report','discussion-report-form',`<input type="hidden" name="version" value="${r.version}">${h.input('Title','title',r.report.title,'text','required maxlength="300"')}${Object.entries(labels).map(([k,label])=>`<label>${label}<textarea name="${k}" rows="4" maxlength="12000">${esc(r.report[k])}</textarea></label>`).join('')}`,'Save draft');return true;
    }
    if(el.dataset.discussionCancel){await action('cancel',()=>h.api(base()+'/cancel',{round_id:el.dataset.discussionCancel}));await load(true);return true;}
    if(el.hasAttribute('data-discussion-draft')){
      await action('draft',()=>h.api(base()+'/reports/draft',request(key()+':draft',{})));requests.delete(key()+':draft');await load(true);h.toast('Draft report queued. Nothing has been sent to the team.');return true;
    }
    if(el.dataset.discussionSend){
      const version=Number(el.dataset.discussionSend),receipt=await action('send',()=>h.api(base()+'/reports/send',request(key()+':send:'+version,{expected_version:version})));
      if(!receipt)return true;h.closeModal();await load(true);h.toast(`Report saved for the team · ${receipt.status}.`);return true;
    }
    return false;
  }
  async function submit(form,data){
    if(form.id==='discussion-create-form'){
      const r=await h.api(base(null),request(slug+':create',{title:data.title}));requests.delete(slug+':create');
      selected=r.id;remember();current=null;h.closeModal();await load(true);return true;
    }
    if(form.id==='discussion-message-form'){
      const message=data.message.trim();if(!message)return true;
      await action('message',()=>h.api(base()+'/messages',request(key()+':message',{message})));
      if(drafts.get(key())?.trim()===message)drafts.delete(key());requests.delete(key()+':message');await load(true);return true;
    }
    if(form.id==='discussion-report-form'){
      const report=Object.fromEntries(['title',...Object.keys(labels)].map(k=>[k,data[k]]));
      const result=await h.api(base()+'/reports/save',request(key()+':edit',{expected_version:Number(data.version),report}));
      requests.delete(key()+':edit');h.closeModal();await load(true);review(result.version);return true;
    }
    return false;
  }
  async function change(el){
    if(el.id!=='discussion-select')return false;
    selected=el.value;current=null;remember();await load(true);return true;
  }
  function input(el){if(el.id==='discussion-message')drafts.set(key(),el.value);}
  function keydown(e){
    if(e.target.id==='discussion-message'&&e.key==='Enter'&&!e.shiftKey&&!e.isComposing){e.preventDefault();e.target.form.requestSubmit();return true;}return false;
  }
  return {page,click,submit,change,input,keydown,beforeRender,afterRender,poll:()=>load()};
}
