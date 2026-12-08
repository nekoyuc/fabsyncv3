// A shared pool and spatial board. Scraps need no title, conclusion or approval.
export function createSketchbookUI(h) {
  const {esc,icon,api,modal,closeModal,toast,render,openContext,referenceLinks,timestamp}=h;
  let editor=null, drag=null, observer=null, drawing=null;
  const views=new Map(), scrolls=new Map();
  const state=()=>h.state(), book=()=>state().sketchbook||{fragments:[],connections:[]};
  const pref=()=>{if(!views.has(state().slug)){let saved={};try{saved=JSON.parse(sessionStorage.getItem('sketchbook-view:'+state().slug)||'{}');}catch{}views.set(state().slug,{mode:'pool',subject:'',...saved});}return views.get(state().slug);};
  const remember=()=>{try{sessionStorage.setItem('sketchbook-view:'+state().slug,JSON.stringify(pref()));}catch{}};
  const rows=()=>book().fragments.filter(f=>!f.archived&&(!pref().subject||f.subject===pref().subject));
  const cacheKey=()=>`sketchbook-draft:${editor.slug}:${editor.id||'new'}`;
  function cache(){if(!editor)return;try{sessionStorage.setItem(cacheKey(),JSON.stringify({id:editor.id,text:editor.text,subject:editor.subject,url:editor.url,references:editor.references,sketch:editor.sketch,picker:editor.picker,expected_revision:editor.expected_revision,request_id:editor.request_id}));}catch{}}
  function vector(sketch){
    if(!sketch?.strokes?.length)return '';
    const paths=sketch.strokes.map(points=>{const d=points.map((point,i)=>(i?'L':'M')+point[0]+' '+point[1]).join(' ')+(points.length===1?' l.2 .2':'');return `<path d="${d}"/>`;}).join('');
    return `<svg class="scrap-vector" viewBox="0 0 800 520" role="img" aria-label="Vector doodle">${paths}</svg>`;
  }
  function scrap(f,canvas=false){
    const refs=f.references||[];
    return `<article class="sketch-scrap" data-scrap-id="${f.id}" aria-label="${esc(f.text.slice(0,65)||'Visual scrap')}">
      <div class="scrap-top">${canvas?`<button type="button" class="scrap-handle" data-scrap-drag="${f.id}" aria-label="Move scrap: ${esc(f.text.slice(0,40)||'Visual')}" title="Drag to arrange; arrow keys move this scrap">⠿</button>`:''}${f.subject?`<button type="button" class="scrap-subject" data-scrap-subject="${esc(f.subject)}">${esc(f.subject)}</button>`:'<span></span>'}<details class="scrap-menu"><summary aria-label="Scrap options">•••</summary><div><button type="button" data-scrap-edit="${f.id}">Edit</button><button type="button" data-scrap-connect="${f.id}">Connect…</button><button type="button" data-scrap-archive="${f.id}">Put away</button></div></details></div>
      ${f.sketch?`<button type="button" class="scrap-visual" data-scrap-doodle="${f.id}" aria-label="Edit vector doodle">${vector(f.sketch)}</button>`:''}
      ${f.text?`<p class="scrap-text">${esc(f.text)}</p>`:''}
      ${f.url?`<a class="scrap-url" href="${esc(f.url)}" target="_blank" rel="noopener noreferrer">${esc(new URL(f.url).hostname)} ${icon('arrow')}</a>`:''}
      ${referenceLinks(refs.map(r=>({...r,slug:state().slug})))}
      <footer>${esc(f.actor)} · ${esc(timestamp(f.created_at))}${f.edited_by?' · edited':''}</footer>
      </article>`;
  }
  function page(){
    const p=pref(),fragments=rows(),subjects=[...new Set(book().fragments.filter(f=>!f.archived&&f.subject).map(f=>f.subject))];
    const hidden=book().fragments.filter(f=>f.archived),ids=new Set(fragments.map(f=>f.id));
    const links=book().connections.filter(c=>ids.has(c.source)&&ids.has(c.target));
    const width=Math.max(1500,...fragments.map(f=>(f.position?.x||0)+340)),height=Math.max(1000,...fragments.map(f=>(f.position?.y||0)+650));
    return `<section class="sketchbook" data-sketch-project="${esc(state().slug)}" aria-label="Shared design sketchbook"><div class="section-heading"><div><h2>Sketchbook</h2><p>A scrap, a sketch, a passing thought. Leave room for what it might become.</p></div><div class="button-row"><button type="button" class="button primary" data-sketch-action="add">${icon('plus')} Add a scrap</button><button type="button" class="button" data-sketch-action="draw">Doodle</button></div></div>
      <div class="sketch-toolbar"><div class="tabs" aria-label="Sketchbook arrangement">${['pool','canvas'].map(v=>`<button type="button" data-sketch-view="${v}" class="${p.mode===v?'active':''}" aria-pressed="${p.mode===v}">${v==='pool'?'Pool':'Canvas'}</button>`).join('')}</div>${subjects.length?`<label>Subject<select data-sketch-subject><option value="">Everything together</option>${subjects.map(s=>`<option ${p.subject===s?'selected':''}>${esc(s)}</option>`).join('')}</select></label>`:''}</div>
      ${!fragments.length?`<div class="sketch-empty"><p>${p.subject?'Nothing in this subject yet.':'Nothing has to be settled here.'}</p><p>A note, a doodle, a question, an association. Humans and agents can both leave short scraps.</p></div>`:p.mode==='canvas'?`<p class="field-hint">Drag the grip to arrange. Focus a grip and use arrow keys to move it. Scroll across the canvas.</p><div class="sketch-viewport" role="region" aria-label="Spatial sketchbook"><div class="sketch-sheet" data-sheet-width="${width}" data-sheet-height="${height}"><svg class="scrap-lines" width="${width}" height="${height}" aria-label="Loose connections" role="img"></svg>${fragments.map(f=>scrap(f,true)).join('')}</div></div>`:`<div class="sketch-pool">${fragments.map(f=>scrap(f)).join('')}</div>`}
      ${links.length?`<details class="sketch-connections"><summary>Connections (${links.length})</summary>${links.map(c=>{const a=fragments.find(f=>f.id===c.source),b=fragments.find(f=>f.id===c.target);return `<div><span>${esc(a.text.slice(0,50)||'Visual')} ↔ ${esc(b.text.slice(0,50)||'Visual')}${c.label?' · '+esc(c.label):''}</span><button type="button" class="text-button" data-scrap-disconnect="${c.id}">Remove connection</button></div>`;}).join('')}</details>`:''}
      ${hidden.length?`<details class="sketch-put-away"><summary>Put away (${hidden.length})</summary>${hidden.map(f=>`<div><span>${esc(f.text.slice(0,100)||'Visual scrap')}</span><button type="button" class="button" data-scrap-restore="${f.id}">Restore</button></div>`).join('')}</details>`:''}</section>`;
  }
  async function post(data,slug=state().slug){const result=await api(`/api/projects/${slug}/actions`,{action:'sketchbook',...data});if(state().slug===slug)await h.refresh(true);return result.result;}
  function startEditor(id=null){
    const f=id?book().fragments.find(f=>f.id===id):null;
    editor={slug:state().slug,id,text:f?.text||'',subject:f?.subject||pref().subject||'',url:f?.url||'',references:structuredClone(f?.references||[]),sketch:structuredClone(f?.sketch||null),picker:{query:'',number:'',type:'all',filtersOpen:false},expected_revision:f?.revision||0,request_id:crypto.randomUUID()};
    try{const local=JSON.parse(sessionStorage.getItem(cacheKey())||'null');if(local)Object.assign(editor,local);}catch{}
    showEditor();
  }
  function showEditor(){
    const e=editor;editor.picker||={query:'',number:'',type:'all',filtersOpen:false};
    modal(e.id?'Edit scrap':'Leave a scrap',`<form id="sketch-scrap-form" class="modal-form" data-slug="${esc(e.slug)}"><label for="scrap-note">A thought, question, observation…</label><textarea id="scrap-note" name="text" rows="4" maxlength="1200" placeholder="It can be unfinished.">${esc(e.text)}</textarea>
      ${e.sketch?vector(e.sketch):''}
      <div class="button-row"><button type="button" class="button" data-sketch-action="draw-in-editor">${e.sketch?'Edit doodle':'Doodle'}</button>${e.sketch?'<button type="button" class="text-button" data-sketch-action="remove-sketch">Remove doodle</button>':''}</div>
      <details ${e.subject||e.url||e.references.length||e.picker.query||e.picker.number?'open':''}><summary>A subject or reference, if useful</summary><label>Subject (optional)<input name="subject" maxlength="120" value="${esc(e.subject)}" placeholder="A loose thread, not a category"></label><label>Web reference (optional)<input name="url" type="url" maxlength="2000" value="${esc(e.url)}"></label>${filePicker()}</details><div class="form-error" role="alert"></div><button type="submit" class="button primary">${e.id?'Save scrap':'Leave scrap'}</button></form>`);
  }
  function fileRef(file){return {kind:file.document_id?'document':'artifact',target:file.document_id?`${file.document_id}@${file.document_version}`:file.path,label:file.canonical_title||file.title||file.name||file.path};}
  function fileLabel(file){return [file.file_key, file.document_version?'v'+file.document_version:'',file.canonical_title||file.title||file.name||file.path].filter(Boolean).join(' — ');}
  function matchedFiles(){
    const p=editor.picker,q=p.query.trim().toLowerCase(),number=p.number.trim().toUpperCase();
    const fullKey=/^(?:DOC|IMG|MODEL|FILE)-[0-9]{3,}(?:@[1-9][0-9]*)?$/i;
    function keyMatch(file,value){const [key,version]=value.toUpperCase().split('@');return file.file_key===key&&(!version||file.document_version===Number(version));}
    return h.artifacts().filter(file=>(p.type==='all'||file.type===p.type)&&
      (!q||(fullKey.test(q)?keyMatch(file,q):[file.file_key,file.document_id,file.canonical_title,file.title,file.name,file.path,file.summary,...(file.subjects||[]),...(file.objects||[])].join(' ').toLowerCase().includes(q)))&&
      (!number||(fullKey.test(number)?keyMatch(file,number):/^\d+$/.test(number)?!!file.file_key&&Number(file.file_key.split('-')[1])===Number(number):(file.file_key||'').toUpperCase().startsWith(number)||(file.document_id||'').toUpperCase()===number)));
  }
  function fileOptions(files){return `<option value="">${editor.references.length?'Keep current references':'Choose a project file'}</option>${editor.references.length?'<option value="clear">Remove current references</option>':''}${files.map(file=>`<option value="${esc(JSON.stringify(fileRef(file)))}">${esc(fileLabel(file))}</option>`).join('')}${files.length?'':'<option disabled>No matching files</option>'}`;}
  const pickerFilterCount=()=>[!!editor.picker.number.trim(),editor.picker.type!=='all'].filter(Boolean).length;
  function currentReferences(){return editor.references.length?'Linked: '+editor.references.map(ref=>{const file=h.artifacts().find(f=>{const r=fileRef(f);return r.kind===ref.kind&&r.target===ref.target;});return file?fileLabel(file):ref.label;}).join(' · '):'';}
  function filePicker(){
    const p=editor.picker,files=matchedFiles(),types=[...new Set(h.artifacts().map(f=>f.type))].sort(),count=pickerFilterCount();
    return `<div class="scrap-file-picker"><label>Search project files<input type="search" data-scrap-file-query value="${esc(p.query)}" placeholder="Title, filename or DOC-001" aria-controls="scrap-project-files"></label>
      <details data-scrap-file-filters ${p.filtersOpen?'open':''}><summary>Filters<span data-scrap-filter-count>${count?' ('+count+')':''}</span></summary><div class="scrap-file-filters"><label>Document number (optional)<input type="search" data-scrap-file-number value="${esc(p.number)}" placeholder="DOC-001, IMG-002 or 001" aria-controls="scrap-project-files"></label><label>File type<select data-scrap-file-type aria-label="File type"><option value="all">All file types</option>${types.map(t=>`<option value="${esc(t)}" ${t===p.type?'selected':''}>${esc(t.toUpperCase())}</option>`).join('')}</select></label></div><button type="button" class="text-button" data-sketch-action="clear-file-search">Clear search & filters</button></details>
      <label>Link an existing project file<select id="scrap-project-files" name="reference" aria-label="Link an existing project file">${fileOptions(files)}</select></label><p class="field-hint" role="status" data-scrap-file-count>${files.length} matching files</p><p class="field-hint" data-scrap-current-references>${esc(currentReferences())}</p></div>`;
  }
  function updateFileOptions(){
    const files=matchedFiles(),select=document.getElementById('scrap-project-files');if(!select)return;
    select.innerHTML=fileOptions(files);
    document.querySelector('[data-scrap-file-count]').textContent=`${files.length} matching files`;
    document.querySelector('[data-scrap-current-references]').textContent=currentReferences();
    const count=pickerFilterCount();document.querySelector('[data-scrap-filter-count]').textContent=count?' ('+count+')':'';
  }
  document.addEventListener('keydown',event=>{if(event.key==='Enter'&&event.target.matches('[data-scrap-file-query],[data-scrap-file-number]'))event.preventDefault();});
  function showDrawing(){
    modal('A doodle',`<div class="modal-form"><canvas id="scrap-drawing" width="800" height="520" aria-label="Doodle drawing surface"></canvas><div class="button-row"><button type="button" class="button" data-sketch-action="undo">Undo stroke</button><button type="button" class="button" data-sketch-action="clear-drawing">Clear</button><button type="button" class="button primary" data-sketch-action="use-drawing">Use sketch</button><button type="button" class="text-button" data-sketch-action="cancel-drawing">Back to note</button></div></div>`);
    const canvas=document.getElementById('scrap-drawing'),ctx=canvas.getContext('2d');drawing={canvas,ctx,strokes:structuredClone(editor.sketch?.strokes||[]),current:null};paintDrawing();
    const point=event=>{const r=canvas.getBoundingClientRect();return [Math.round(Math.max(0,Math.min(800,(event.clientX-r.left)*canvas.width/r.width))*10)/10,Math.round(Math.max(0,Math.min(520,(event.clientY-r.top)*canvas.height/r.height))*10)/10];};
    canvas.addEventListener('pointerdown',event=>{event.preventDefault();if(drawing.strokes.length>=160||drawing.strokes.reduce((n,s)=>n+s.length,0)>=6000){toast('This sketch is full. Undo a stroke to continue.',true);return;}canvas.setPointerCapture(event.pointerId);drawing.current=[point(event)];drawing.strokes.push(drawing.current);paintDrawing();});
    canvas.addEventListener('pointermove',event=>{if(!drawing.current)return;event.preventDefault();if(drawing.current.length<2000&&drawing.strokes.reduce((n,s)=>n+s.length,0)<6000)drawing.current.push(point(event));paintDrawing();});
    const end=()=>{if(drawing)drawing.current=null;};canvas.addEventListener('pointerup',end);canvas.addEventListener('pointercancel',end);
  }
  function paintDrawing(){if(!drawing)return;const {ctx,canvas,strokes}=drawing;ctx.fillStyle='#fff';ctx.fillRect(0,0,canvas.width,canvas.height);ctx.strokeStyle='#242424';ctx.lineWidth=3;ctx.lineCap='round';ctx.lineJoin='round';for(const points of strokes){if(!points.length)continue;ctx.beginPath();ctx.moveTo(points[0][0],points[0][1]);if(points.length===1)ctx.lineTo(points[0][0]+.2,points[0][1]+.2);for(const p of points.slice(1))ctx.lineTo(p[0],p[1]);ctx.stroke();}}
  function captureEditor(form){if(!editor||!form)return;const d=new FormData(form);for(const key of ['text','subject','url'])editor[key]=d.get(key)||'';const picker=editor.picker;picker.query=form.querySelector('[data-scrap-file-query]').value;picker.number=form.querySelector('[data-scrap-file-number]').value;picker.type=form.querySelector('[data-scrap-file-type]').value;picker.filtersOpen=form.querySelector('[data-scrap-file-filters]').open;const ref=d.get('reference');if(ref==='clear')editor.references=[];else if(ref)editor.references=[JSON.parse(ref)];cache();}
  async function click(el){
    if(el.dataset.sketchView){pref().mode=el.dataset.sketchView;remember();render();return true;}
    if(el.dataset.scrapSubject){pref().subject=el.dataset.scrapSubject;remember();render();return true;}
    if(el.dataset.scrapDoodle){startEditor(el.dataset.scrapDoodle);showDrawing();return true;}
    if(el.dataset.scrapEdit){startEditor(el.dataset.scrapEdit);return true;}
    if(el.dataset.scrapArchive||el.dataset.scrapRestore){const id=el.dataset.scrapArchive||el.dataset.scrapRestore,f=book().fragments.find(f=>f.id===id);await post({operation:el.dataset.scrapArchive?'archive':'restore',id,expected_revision:f.revision});return true;}
    if(el.dataset.scrapConnect){const source=el.dataset.scrapConnect;modal('Place a connection',`<form id="sketch-connect-form" class="modal-form" data-slug="${state().slug}"><input type="hidden" name="source" value="${source}"><label>Put this beside…<select name="target" required>${book().fragments.filter(f=>!f.archived&&f.id!==source).map(f=>`<option value="${f.id}">${esc(f.text.slice(0,90)||f.references?.[0]?.label||'Visual scrap')}</option>`).join('')}</select></label><label>A word about the connection (optional)<input name="label" maxlength="160"></label><div class="form-error" role="alert"></div><button class="button primary" type="submit">Connect</button></form>`);return true;}
    if(el.dataset.scrapDisconnect){await post({operation:'disconnect',id:el.dataset.scrapDisconnect});return true;}
    if(!el.dataset.sketchAction)return false;
    const op=el.dataset.sketchAction;
    if(op==='add')startEditor();
    else if(op==='clear-file-search'){captureEditor(document.getElementById('sketch-scrap-form'));Object.assign(editor.picker,{query:'',number:'',type:'all'});document.querySelector('[data-scrap-file-query]').value='';document.querySelector('[data-scrap-file-number]').value='';document.querySelector('[data-scrap-file-type]').value='all';updateFileOptions();cache();}
    else if(op==='draw'){startEditor();showDrawing();}
    else if(op==='draw-in-editor'){captureEditor(document.getElementById('sketch-scrap-form'));showDrawing();}
    else if(op==='cancel-drawing')showEditor();
    else if(op==='remove-sketch'){captureEditor(document.getElementById('sketch-scrap-form'));editor.sketch=null;cache();showEditor();}
    else if(op==='undo'){drawing.strokes.pop();paintDrawing();}
    else if(op==='clear-drawing'){drawing.strokes=[];paintDrawing();}
    else if(op==='use-drawing'){editor.sketch=drawing.strokes.length?{width:800,height:520,strokes:structuredClone(drawing.strokes)}:null;cache();showEditor();}
    return true;
  }
  async function change(target){
    if(target.closest('#sketch-scrap-form')&&(target.name==='reference'||target.hasAttribute('data-scrap-file-type'))){captureEditor(target.closest('form'));updateFileOptions();return true;}
    if(target.hasAttribute('data-sketch-subject')){pref().subject=target.value;remember();render();return true;}

    return false;
  }
  function onInput(target){if(!target.closest('#sketch-scrap-form'))return;captureEditor(target.closest('form'));if(target.hasAttribute('data-scrap-file-query')||target.hasAttribute('data-scrap-file-number'))updateFileOptions();}
  async function submit(form,data){
    if(form.id==='sketch-connect-form'){await post({operation:'connect',source:data.source,target:data.target,label:data.label},form.dataset.slug);closeModal();return true;}
    if(form.id!=='sketch-scrap-form')return false;
    captureEditor(form);const e=editor;
    if(!e.text.trim()&&!e.url.trim()&&!e.references.length&&!e.sketch)throw Error('Leave a thought, a vector sketch or a reference.');

    await post({operation:e.id?'edit':'add',id:e.id,expected_revision:e.expected_revision,request_id:e.request_id,text:e.text,subject:e.subject,url:e.url,references:e.references,sketch:e.sketch},e.slug);
    try{sessionStorage.removeItem(cacheKey());}catch{}closeModal();editor=null;toast('Scrap saved.');return true;
  }
  function beforeRender(){const viewport=document.querySelector('.sketch-viewport');if(viewport)scrolls.set(viewport.closest('[data-sketch-project]').dataset.sketchProject,{left:viewport.scrollLeft,top:viewport.scrollTop});observer?.disconnect();}
  function lines(){const sheet=document.querySelector('.sketch-sheet'),svg=sheet?.querySelector('.scrap-lines');if(!svg)return;const ids=new Set(rows().map(f=>f.id));svg.innerHTML=book().connections.filter(c=>ids.has(c.source)&&ids.has(c.target)).map(c=>{const a=sheet.querySelector(`[data-scrap-id="${c.source}"]`),b=sheet.querySelector(`[data-scrap-id="${c.target}"]`);if(!a||!b)return '';const x1=a.offsetLeft+a.offsetWidth/2,y1=a.offsetTop+a.offsetHeight/2,x2=b.offsetLeft+b.offsetWidth/2,y2=b.offsetTop+b.offsetHeight/2;return `<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}"/>${c.label?`<text x="${(x1+x2)/2}" y="${(y1+y2)/2-8}" text-anchor="middle">${esc(c.label)}</text>`:''}`;}).join('');}
  function afterRender(){const sheet=document.querySelector('.sketch-sheet');if(sheet){sheet.style.width=sheet.dataset.sheetWidth+'px';sheet.style.height=sheet.dataset.sheetHeight+'px';for(const f of rows()){const el=sheet.querySelector(`[data-scrap-id="${f.id}"]`);if(el){el.style.left=f.position.x+'px';el.style.top=f.position.y+'px';}}}const viewport=document.querySelector('.sketch-viewport'),saved=scrolls.get(state().slug);if(viewport&&saved){viewport.scrollLeft=saved.left;viewport.scrollTop=saved.top;}lines();observer=new ResizeObserver(lines);document.querySelectorAll('.sketch-sheet .sketch-scrap').forEach(el=>observer.observe(el));}
  document.addEventListener('pointerdown',event=>{const handle=event.target.closest('[data-scrap-drag]');if(!handle||event.button!==0)return;const f=book().fragments.find(f=>f.id===handle.dataset.scrapDrag);event.preventDefault();handle.setPointerCapture(event.pointerId);drag={id:f.id,slug:state().slug,revision:f.revision,x:f.position.x,y:f.position.y,startX:event.clientX,startY:event.clientY,element:handle.closest('.sketch-scrap')};});
  document.addEventListener('pointermove',event=>{if(!drag)return;event.preventDefault();drag.position={x:Math.max(0,Math.min(10000,drag.x+event.clientX-drag.startX)),y:Math.max(0,Math.min(10000,drag.y+event.clientY-drag.startY))};drag.element.style.left=drag.position.x+'px';drag.element.style.top=drag.position.y+'px';lines();});
  async function endDrag(cancel=false){if(!drag)return;const d=drag;drag=null;try{if(d.position&&!cancel)await post({operation:'move',id:d.id,expected_revision:d.revision,position:d.position},d.slug);else render();}catch(error){render();toast(error.message,true);}}
  document.addEventListener('pointerup',()=>endDrag());document.addEventListener('pointercancel',()=>endDrag(true));
  document.addEventListener('keydown',async event=>{const handle=event.target.closest('[data-scrap-drag]'),delta={ArrowLeft:[-1,0],ArrowRight:[1,0],ArrowUp:[0,-1],ArrowDown:[0,1]}[event.key];if(!handle||!delta)return;event.preventDefault();const f=book().fragments.find(f=>f.id===handle.dataset.scrapDrag),step=event.shiftKey?64:16;try{await post({operation:'move',id:f.id,expected_revision:f.revision,position:{x:Math.max(0,Math.min(10000,f.position.x+delta[0]*step)),y:Math.max(0,Math.min(10000,f.position.y+delta[1]*step))}});document.querySelector(`[data-scrap-drag="${f.id}"]`)?.focus();}catch(error){toast(error.message,true);}});
  return {page,click,change,onInput,submit,beforeRender,afterRender,isDragging:()=>Boolean(drag)};
}
