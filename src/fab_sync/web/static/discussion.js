// Discussion has separate records and polling; it never posts to execution chat.
export function createDiscussionUI(h) {
  let slug=null,selected=null,threads=[],current=null,pool={limit:3,running:0,queued:0},loading=false,error='',dirty=false;
  let focus=null,scroll=null;
  const drafts=new Map(),requests=new Map(),busy=new Set();
  const attachmentDrafts=new Map(),messageSends=new Set();
  const attachmentTypes='.pdf,.docx,.txt,.md,.csv';
  const esc=h.esc,terminal=new Set(['complete','failed','cancelled','interrupted']);
  const labels={summary:'Discussion summary',requested_changes:'Requested outcomes and changes',preferences:'Client preferences',suggestions:'Suggestions for the team to assess',open_questions:'Open questions',evidence:'Evidence and limitations'};
  const base=(id=selected)=>`/api/projects/${encodeURIComponent(slug)}/discussions${id?'/'+encodeURIComponent(id):''}`;
  const key=()=>`${slug}:${selected}`;
  const visible=draftKey=>h.active()&&h.state()?.slug===slug&&key()===draftKey;
  const attachmentLink=(id,label)=>`<a href="${base()}/attachments/${encodeURIComponent(id)}" download>${esc(label)}</a>`;
  const attachmentLimit=({max_files,max_bytes})=>`${max_files} ${max_files===1?'file':'files'}, ${max_bytes/1024**2} MiB total`;
  const request=(name,payload,signature=JSON.stringify(payload))=>{
    const old=requests.get(name);
    const value=old?.signature===signature?old:{signature,id:crypto.randomUUID()};requests.set(name,value);
    return {...payload,request_id:value.id};
  };
  function chooseAttachments(draftKey){
    // The workspace replaces the composer during polling. Keep the picker outside it.
    const picker=document.createElement('input');
    picker.type='file';picker.accept=attachmentTypes;picker.multiple=true;picker.hidden=true;
    picker.addEventListener('cancel',()=>picker.remove(),{once:true});
    picker.addEventListener('change',()=>{
      const files=Array.from(picker.files);
      picker.remove();
      if(!files.length||messageSends.has(draftKey))return;
      const limits=h.uploadLimits();
      if(!limits){h.toast('Document attachments are unavailable in this FabSync session.',true);return;}
      const prior=attachmentDrafts.get(draftKey)||[];
      if(files.some(file=>!/(?:\.pdf|\.docx|\.txt|\.md|\.csv)$/i.test(file.name)||!file.size)){
        h.toast('Choose nonempty PDF, DOCX, TXT, MD, or CSV documents.',true);return;
      }
      const next=[...prior,...files.map(file=>({id:crypto.randomUUID(),file}))];
      if(next.length>limits.max_files||next.reduce((bytes,item)=>bytes+item.file.size,0)>limits.max_bytes){
        h.toast(`Discussion attachment limit is ${attachmentLimit(limits)}.`,true);return;
      }
      attachmentDrafts.set(draftKey,next);
      if(visible(draftKey)){
        h.render();
        document.querySelector('[data-discussion-attach]')?.focus({preventScroll:true});
      }
    },{once:true});
    document.body.append(picker);
    picker.click();
  }
  function encodeAttachment(file){
    return new Promise((resolve,reject)=>{
      const reader=new FileReader();
      reader.onload=()=>resolve({filename:file.name,content_base64:reader.result.split(',',2)[1]});
      reader.onerror=reader.onabort=()=>reject(new Error(`Could not read ${file.name}. Select the document again.`));
      reader.readAsDataURL(file);
    });
  }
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
    const main=list?.closest('main');
    scroll=main?{key:list.dataset.discussionKey,distance:list.getBoundingClientRect().bottom-main.getBoundingClientRect().bottom}:null;
  }
  function afterRender(){
    const list=document.querySelector('.discussion-messages');
    const main=list?.closest('main');
    if(!main)return;
    const input=document.querySelector('#discussion-message');
    const viewportBottom=main.getBoundingClientRect().bottom;
    if(scroll?.key!==list.dataset.discussionKey){
      main.scrollTop+=input.form.getBoundingClientRect().bottom-viewportBottom;
      return;
    }
    if(scroll.distance<70)main.scrollTop+=list.getBoundingClientRect().bottom-viewportBottom-scroll.distance;
    if(focus){input.focus({preventScroll:true});input.setSelectionRange(focus.start,focus.end);}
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
      const caption=s.attachment_id?attachmentLink(s.attachment_id,s.label||s.id):esc(s.label||s.id);
      return `<figure>${image}<figcaption>${caption}</figcaption>${s.file?.sha256?`<small>Captured file · ${esc(s.file.sha256.slice(0,12))}</small>`:''}</figure>`;
    }).join('')}</details>`:'';
  }
  function messages(){
    if(!current?.messages.length)return `<div class="chat-empty"><h2>Think it through with the orchestrator.</h2><p>Explore ideas, inspect evidence, challenge assumptions and discuss alternatives. The orchestrator can bring in an owner when their expertise helps.</p><p>This conversation has no project authority. Use a reviewed report when you want to give the team instructions.</p></div>`;
    return current.messages.map(m=>{
      const attachments=m.attachments?.length?`<ul class="discussion-attachments" aria-label="Attached documents">${m.attachments.map(item=>`<li>${attachmentLink(item.id,item.filename)}</li>`).join('')}</ul>`:'';
      return `<article class="message ${m.role}" data-discussion-message="${esc(m.id)}"><div class="message-meta"><strong>${m.role==='human'?'You':esc(m.participant_label||'Orchestrator')} ${m.role==='assistant'?'<small>· Discussion</small>':''}</strong><time>${esc(h.timestamp(m.at))}</time></div>${m.headline?`<h3>${esc(m.headline)}</h3>`:''}${m.text?`<div class="message-body">${h.richText(m.text)}</div>`:''}${attachments}${sources(m)}</article>`;
    }).join('');
  }
  function progress(){
    if(!current)return '';
    const pending=current.rounds.filter(r=>!terminal.has(r.status)).map(r=>{
      const jobs=current.jobs.filter(j=>j.round_id===r.id&&['queued','running','stopping'].includes(j.status));
      return `<div class="discussion-progress" role="status"><span>${r.status==='queued'?'Queued for Discussion':jobs.map(j=>`${esc(j.participant==='orchestrator'?'Orchestrator':current.participants[j.participant]||j.participant)} · ${j.phase==='report'?(j.report_operation==='revise'?'revising draft':'drafting report'):j.status}`).join(' · ')||'Gathering owner replies'}</span><button class="text-button" data-discussion-cancel="${esc(r.id)}">Stop reply</button></div>`;
    }).join('');
    const latestReply=current.rounds.findLast(r=>r.kind==='message');
    const latestReport=current.rounds.findLast(r=>r.kind!=='message');
    const latestErrors=[],earlierErrors=[];
    for(const job of current.jobs){
      if(job.status!=='failed'&&job.status!=='interrupted')continue;
      const isReport=job.phase==='report';
      const latest=isReport?latestReport:latestReply;
      const name=current.participants[job.participant]||job.participant;
      const operation=isReport?'report':'reply';
      const summary=`${name} · ${operation} ${job.status}`;
      const detail=esc(job.error||'This attempt did not complete.');
      if(job.round_id===latest?.id){
        latestErrors.push(`<details class="chat-error"><summary>${esc(summary)}</summary><p>${detail}</p></details>`);
      }else{
        const time=esc(h.timestamp(job.finished_at||job.created_at));
        earlierErrors.push(`<p><strong>${esc(summary)}</strong> · ${time}<br>${detail}</p>`);
      }
    }
    const history=earlierErrors.length?`<details class="discussion-usage" ${h.disclosure('discussion-error-history',key())}><summary>Earlier discussion errors</summary>${earlierErrors.join('')}</details>`:'';
    return pending+latestErrors.join('')+history;
  }
  function reports(){
    const latest=current?.reports.at(-1);if(!latest)return '';
    const newer=current.messages.some(m=>m.round>latest.basis_round);
    const pending=current.reports.filter(r=>r.status==='sending'&&r.version!==latest.version);
    return `<section class="panel discussion-report" aria-label="Discussion report"><div><span class="badge">${latest.status==='sent'?'Sent to team':latest.status==='sending'?'Delivery needs reconciliation':'Draft · not sent'}</span><h3>${esc(latest.report.title)}</h3><p>Version ${latest.version}${latest.operation==='revise'?` · Revised from version ${latest.based_on_version}`:''} · ${esc(h.timestamp(latest.created_at))}${newer?' · Discussion has continued since this draft.':''}</p>${latest.receipt?`<p>Saved intake: ${esc(latest.receipt.status)}. The execution scheduler controls when the team acts.</p>`:''}</div><div class="button-row"><button class="button" data-discussion-review="${latest.version}">${latest.status==='sent'?'View sent report':'Review report'}</button><a class="button" href="${base()}/reports/${latest.version}/html?download=1" download>Download</a>${pending.map(r=>`<button class="button" data-discussion-review="${r.version}">Reconcile delivery of version ${r.version}</button>`).join('')}</div><details><summary>Report versions · ${current.reports.length}</summary>${current.reports.map(r=>`<button class="text-button" data-discussion-review="${r.version}">Version ${r.version} · ${esc(r.status)}</button>`).join('')}</details></section>`;
  }
  function draftAction(){
    const latest=current?.reports.at(-1),pending=current?.jobs.some(j=>j.phase==='report'&&!terminal.has(j.status));
    if(latest)return `<button class="button" data-discussion-revise="${latest.version}" ${!h.available()||pending||latest.status==='sending'?'disabled':''}>${latest.status==='sent'?'Create revised draft':'Revise draft'}</button><small>Optional instructions · Creates a new private version.</small>`;
    return `<button class="button" data-discussion-draft ${!h.available()||!current.messages.some(m=>m.role==='assistant')||pending||busy.has('draft')?'disabled':''}>Prepare instruction report</button><small>Creates a private draft for your review.</small>`;
  }
  function composer(active){
    const pending=messageSends.has(key()),disabled=pending||!h.available();
    const files=attachmentDrafts.get(key())||[];
    const selectedFiles=files.length?`<ul class="discussion-attachments" aria-label="Documents to attach">${files.map(({id,file})=>`<li><span>${esc(file.name)}</span><button class="text-button" type="button" data-discussion-remove="${id}" aria-label="Remove ${esc(file.name)}" ${disabled?'disabled':''}>Remove</button></li>`).join('')}</ul>`:'';
    const limits=h.uploadLimits();
    const attachControls=limits?`<div class="discussion-attachment-controls"><button class="button" type="button" data-discussion-attach aria-describedby="discussion-attachment-hint" ${disabled||files.length>=limits.max_files?'disabled':''}>Attach documents</button><small id="discussion-attachment-hint">PDF, DOCX, TXT, MD, CSV · ${esc(attachmentLimit(limits))}</small></div>`:`<small>${active?'Messages queue in order within this discussion.':'Enter sends · Shift+Enter adds a line'}</small>`;
    return `<form id="discussion-message-form" data-discussion-key="${esc(key())}"><label class="sr-only" for="discussion-message">Message the discussion</label><textarea id="discussion-message" name="message" rows="3" maxlength="12000" placeholder="Explore a question with the orchestrator…" ${!h.available()?'disabled':pending?'readonly':''}>${esc(drafts.get(key())||'')}</textarea>${selectedFiles}<div class="button-row">${attachControls}<button class="button primary" type="submit" ${disabled?'disabled':''}>${active?'Queue message':'Send message'}</button></div>${pending?`<small role="status">${files.length?'Uploading documents…':'Sending message…'}</small>`:''}</form>`;
  }
  function page(){
    project();if(!current&&!loading)queueMicrotask(()=>load());
    const active=current?.rounds.some(r=>!terminal.has(r.status));
    return `<section class="discussion-page"><div class="discussion-toolbar"><label>Discussion<select id="discussion-select" aria-label="Choose discussion">${threads.map(t=>`<option value="${t.id}" ${t.id===selected?'selected':''}>${esc(t.title)}</option>`).join('')||'<option>No discussions yet</option>'}</select></label><button class="button" data-discussion-new>New discussion</button></div><p class="discussion-boundary">Exploration only · Orchestrator hosts · Owners join when needed · Send a reviewed report to instruct the team.</p><div class="discussion-pool" aria-label="Discussion agent slots">${pool.running} of ${pool.limit} reserved Discussion slots in use${pool.queued?` · ${pool.queued} queued`:''}. Project execution and Guide slots are separate.</div>${error?`<p class="notice" role="alert">${esc(error)} <button class="text-button" data-discussion-retry>Retry</button></p>`:''}${current?`<div class="discussion-participants">${Object.entries(current.participants).map(([k,v])=>`<span class="badge">${esc(v)}${k==='orchestrator'?' · Host':''}</span>`).join('')}</div><div class="discussion-messages" data-discussion-key="${esc(key())}" aria-live="polite" aria-label="Discussion messages">${messages()}${progress()}</div>${composer(active)}<div class="discussion-report-actions">${draftAction()}</div>${reports()}${usage()}`:`<div class="chat-empty"><h2>A separate space for discussion.</h2><p>Start with the orchestrator. Invite other expertise through the conversation as needed.</p><button class="button primary" data-discussion-new>Start a discussion</button></div>`}</section>`;
  }
  function review(version){
    const report=current?.reports.find(r=>r.version===Number(version));if(!report)return;
    const r=report.report,latest=current.reports.at(-1).version===report.version;
    h.modal('Review discussion report',`<div class="discussion-report-preview"><p class="notice">${report.status==='sent'?'This exact version was sent to the team.':'Only Send this version to team creates project instructions.'}</p><p>Version ${report.version} · Based on discussion through round ${report.basis_round}</p><h3>${esc(r.title)}</h3>${Object.entries(labels).filter(([k])=>r[k]).map(([k,label])=>`<section><h4>${label}</h4><div>${h.richText(r[k])}</div></section>`).join('')}${(report.source_refs||[]).length?`<section><h4>Selected evidence included on Send</h4>${report.source_refs.map(source=>`<figure>${source.available_image?`<img class="full-preview" src="${base()}/images/${encodeURIComponent(source.job_id)}?source=${encodeURIComponent(source.source_id)}" alt="${esc(source.label)}">`:''}<figcaption>${source.attachment_id?attachmentLink(source.attachment_id,source.label):esc(source.label)}</figcaption><small>${esc(source.source_id)}</small>${source.captured_record_excerpt?`<details><summary>Captured source record</summary><pre style="white-space:pre-wrap">${esc(source.captured_record_excerpt)}</pre></details>`:""}</figure>`).join('')}</section>`:''}<div class="button-row">${latest&&report.status!=='sending'?`<button class="button" data-discussion-revise="${report.version}">Revise draft</button><button class="button" data-discussion-edit="${report.version}">Edit text directly</button>`:''}${report.status!=='sent'&&(latest||report.status==='sending')?`<button class="button primary" data-discussion-send="${report.version}">${report.status==='sending'?'Reconcile saved delivery':'Send this version to team'}</button>`:''}<a class="button" href="${base()}/reports/${report.version}/html?download=1" download>Download report</a></div></div>`);
  }
  async function action(name,fn){if(busy.has(name))return;busy.add(name);try{return await fn();}finally{busy.delete(name);}}
  async function click(el){
    if(el.hasAttribute('data-discussion-attach')){
      if(visible(key())&&h.uploadLimits()&&!messageSends.has(key()))chooseAttachments(key());
      return true;
    }
    if(el.dataset.discussionRemove){
      const at=key();
      if(visible(at)&&!messageSends.has(at)){
        const remaining=(attachmentDrafts.get(at)||[]).filter(file=>file.id!==el.dataset.discussionRemove);
        if(remaining.length)attachmentDrafts.set(at,remaining);else attachmentDrafts.delete(at);
        h.render();
        document.querySelector('[data-discussion-attach]')?.focus({preventScroll:true});
      }
      return true;
    }
    if(el.hasAttribute('data-discussion-new')){
      project();h.formModal('New discussion','discussion-create-form',h.input('Title','title','Project discussion','text','maxlength="200" required'),'Start discussion');return true;
    }
    if(el.hasAttribute('data-discussion-retry')){await load(true);return true;}
    if(el.dataset.discussionReview){review(el.dataset.discussionReview);return true;}
    if(el.dataset.discussionRevise){
      const version=Number(el.dataset.discussionRevise);
      h.formModal('Revise draft','discussion-revision-form',`<input type="hidden" name="version" value="${version}"><p>Revise version ${version} as a new private draft. Earlier versions are preserved. Sending to the team is a separate step.</p><label>Revision instructions (optional)<textarea name="instructions" rows="5" maxlength="12000" placeholder="For example: include the reasoning from our discussion. Leave blank to update the draft from the discussion so far."></textarea></label>`,'Revise draft');return true;
    }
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
      const at=key(),endpoint=base()+'/messages',name=at+':message';
      if(form.dataset.discussionKey!==at||!visible(at)||messageSends.has(at))return true;
      const message=(data.message||'').trim(),files=attachmentDrafts.get(at)||[];
      if(!message&&!files.length)return true;
      if(files.length&&!h.uploadLimits())throw new Error('Document attachments are unavailable in this FabSync session.');
      messageSends.add(at);h.render();
      try{
        const attachments=await Promise.all(files.map(async item=>{
          item.encoded ??= await encodeAttachment(item.file);
          return item.encoded;
        }));
        const signature=JSON.stringify([message,files.map(file=>file.id)]);
        await h.api(endpoint,request(name,attachments.length?{message,attachments}:{message},signature));
        if((drafts.get(at)||'').trim()===message)drafts.delete(at);
        if(attachmentDrafts.get(at)===files)attachmentDrafts.delete(at);
        requests.delete(name);
      }finally{
        messageSends.delete(at);
        if(visible(at))h.render();
      }
      if(visible(at))await load(true);
      return true;
    }
    if(form.id==='discussion-revision-form'){
      await action('revise',()=>h.api(base()+'/reports/revise',request(key()+':revise',{expected_version:Number(data.version),instructions:data.instructions||''})));
      requests.delete(key()+':revise');h.closeModal();await load(true);h.toast('Draft revision queued. The revised version will appear here for review.');return true;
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
