// A derived Guide view. All graph text is escaped; source targets come from its frozen manifest.
export function layoutMap(nodes,maximumColumns=4) {
  const columns=[...new Set(nodes.map(n=>n.column))].sort((a,b)=>a-b),counts=new Map(),positions=new Map(),bands=new Map();
  for(const col of columns){const band=Math.floor(columns.indexOf(col)/maximumColumns),count=nodes.filter(n=>n.column===col).length;bands.set(band,Math.max(bands.get(band)||0,count));}
  for(const n of nodes){const row=counts.get(n.column)||0;counts.set(n.column,row+1);const index=columns.indexOf(n.column),band=Math.floor(index/maximumColumns),offset=[...bands].filter(([b])=>b<band).reduce((n,[,rows])=>n+rows,0);positions.set(n.id,{x:45+(index%maximumColumns)*300,y:55+(offset+row)*185,w:240,h:125});}
  return {positions,width:Math.max(360,Math.min(maximumColumns,columns.length)*300),height:Math.max(330,[...bands.values()].reduce((n,r)=>n+r,0)*185+80)};
}

export function createProjectMapUI(h) {
  const esc=h.esc,s=()=>h.state(),views=new Map(),checks=new Map(),pending=new Set(),preferences=new Map(),drafts=new Map();
  let focusMemory=null,resizeObserver=null;
  const key=id=>s().slug+':'+id;
  const jobs=()=>[...(s().guide_jobs||[])].filter(j=>j.trigger==='project_map').reverse();
  const pref=id=>{const k=key(id);if(!preferences.has(k))preferences.set(k,{parent:'',selected:null,edge:null,step:-1,zoom:1,panX:0,panY:0,columns:typeof window!=='undefined'&&window.innerWidth<700?2:4});return preferences.get(k);};
  const saved=()=>jobs().find(j=>j.status==='complete'&&j.project_map&&!j.map_replaced_by);
  const chosen=()=>saved()?.id||jobs()[0]?.id;
  const button=(label,data,kind='')=>`<button type="button" class="button ${kind}" ${data}>${esc(label)}</button>`;
  const sourceURL=(id,sid)=>`/api/projects/${encodeURIComponent(s().slug)}/project-maps/${encodeURIComponent(id)}/preview/${encodeURIComponent(sid)}`;
  const readable=k=>k.replaceAll('_',' ').replace(/^./,c=>c.toUpperCase());
  function ensure(id){
    const slug=s().slug,k=key(id),version=s().version;
    if(pending.has(k)||checks.get(k)===version)return;
    pending.add(k);checks.set(k,version);
    h.api(`/api/projects/${encodeURIComponent(slug)}/project-maps/${encodeURIComponent(id)}`).then(view=>{
      views.set(k,view);if(s().slug===slug&&chosen()===id&&!document.activeElement?.matches('[data-map-question]'))h.render();
    }).catch(error=>{views.set(k,{error:error.message});if(s().slug===slug&&chosen()===id&&!document.activeElement?.matches('[data-map-question]'))h.render();}).finally(()=>pending.delete(k));
  }
  function current(id){
    const cached=views.get(key(id)),job=jobs().find(j=>j.id===id);
    if(cached?.snapshot&&job&&cached.status===job.status&&Boolean(cached.map)===Boolean(job.project_map))return cached;
    if(job)return {id,status:job.status,error:job.error,snapshot:job.map_snapshot,map:job.project_map,project_changed:false};
    return cached||null;
  }
  function getNode(view,id){return view.map.nodes.find(n=>n.id===id);}
  function ancestors(view,id){const result=[];let n=getNode(view,id);while(n){result.unshift(n);n=n.parent_id?getNode(view,n.parent_id):null;}return result;}
  function resetView(p){p.zoom=1;p.panX=0;p.panY=0;}
  function select(view,id){const p=pref(view.id),node=getNode(view,id);if(!node)return;p.parent=node.parent_id;p.selected=id;p.edge=null;resetView(p);}
  function wrapped(value,max=27,limit=3){const lines=[];let line='';for(const word of String(value).split(/\s+/).map(w=>w.length>max?w.slice(0,max-1)+'…':w)){if(line&&(line+' '+word).length>max){lines.push(line);line=word;}else line+=(line?' ':'')+word;}if(line)lines.push(line);if(lines.length>limit){lines.length=limit;lines[limit-1]=lines[limit-1].slice(0,max-1)+'…';}return lines;}
  function graph(view){
    const map=view.map,p=pref(view.id),visible=map.nodes.filter(n=>n.parent_id===p.parent),ids=new Set(visible.map(n=>n.id));
    const {positions,width,height}=layoutMap(visible,p.columns);
    const resolve=id=>{let n=getNode(view,id);while(n&&!ids.has(n.id))n=n.parent_id?getNode(view,n.parent_id):null;return n?.id;};
    let edges=map.edges.map((e,index)=>({...e,index,a:resolve(e.from),b:resolve(e.to)})).filter(e=>e.a&&e.b&&e.a!==e.b);
    const allCount=edges.length;
    if(edges.length>12){const selected=p.selected&&ids.has(p.selected)?p.selected:visible[0]?.id;edges=edges.filter(e=>e.a===selected||e.b===selected);}
    const dedup=new Map();for(const e of edges){const k=[e.a,e.b,e.label,e.basis].join('|');if(!dedup.has(k))dedup.set(k,e);}edges=[...dedup.values()];
    const step=p.step>=0?map.walkthrough[p.step]:null,highlight=new Set(step?.node_ids.map(resolve)||[]);
    const lines=edges.map(e=>{
      const a=positions.get(e.a),b=positions.get(e.b),right=b.x>=a.x;
      const vertical=a.x===b.x,down=b.y>a.y;
      const x1=vertical?a.x+a.w/2:a.x+(right?a.w:0),y1=vertical?a.y+(down?a.h:0):a.y+a.h/2;
      const x2=vertical?b.x+b.w/2:b.x+(right?0:b.w),y2=vertical?b.y+(down?0:b.h):b.y+b.h/2;
      const bend=Math.max(35,Math.abs(x2-x1)*.3),sameRow=a.y===b.y,routeY=Math.min(y1,y2)-105-(e.index%3)*14;
      const midX=(x1+x2)/2,midY=sameRow?(y1+y2)/8+routeY*.75:(y1+y2)/2;
      const curve=vertical?`M${x1},${y1} C${x1},${y1+(down?35:-35)} ${x2},${y2+(down?-35:35)} ${x2},${y2}`:
        `M${x1},${y1} C${x1+(right?bend:-bend)},${sameRow?routeY:y1} ${x2+(right?-bend:bend)},${sameRow?routeY:y2} ${x2},${y2}`;
      return `<g class="map-edge ${e.basis} ${p.edge===e.index?'selected':''}" role="button" tabindex="0" data-map-edge="${e.index}" aria-label="${esc(getNode(view,e.from).title+' '+e.label+' '+getNode(view,e.to).title)}"><title>${esc(getNode(view,e.from).title+' → '+e.label+' → '+getNode(view,e.to).title)}${e.a!==e.from||e.b!==e.to?' (connection between contained details)':''}</title><path class="map-edge-hit" d="${curve}"/><path class="map-edge-line" marker-end="url(#map-arrow)" d="${curve}"/><rect class="map-edge-label-bg" x="${midX-54}" y="${midY-12}" width="108" height="24" rx="8"/><text class="map-edge-label" x="${midX}" y="${midY+4}" text-anchor="middle">${esc(e.label.length>18?e.label.slice(0,17)+'…':e.label)}</text></g>`;
    }).join('');
    const nodes=visible.map(n=>{const r=positions.get(n.id),children=map.nodes.filter(c=>c.parent_id===n.id).length;
      return `<g class="map-node ${n.kind} ${n.basis} ${p.selected===n.id?'selected':''} ${highlight.has(n.id)?'walk-highlight':''}" transform="translate(${r.x},${r.y})" role="button" tabindex="0" data-map-node="${esc(n.id)}" aria-pressed="${p.selected===n.id}" aria-label="${esc(n.title+(children?', '+children+' details':''))}"><title>${esc(n.summary)}</title><rect class="map-node-shadow" x="0" y="5" width="${r.w}" height="${r.h}" rx="14"/><rect class="map-node-bg" width="${r.w}" height="${r.h}" rx="14"/><rect class="map-kind-mark" width="5" height="${r.h-30}" x="0" y="15" rx="2"/><text class="map-node-kind" x="18" y="25">${esc(n.kind.toUpperCase())}${children?'  ·  '+children+' DETAILS':''}</text>${wrapped(n.title,23,2).map((line,i)=>`<text class="map-node-title" x="18" y="${50+i*20}">${esc(line)}</text>`).join('')}<text class="map-node-caption" x="18" y="${r.h-15}">${n.basis==='interpretation'?'Guide interpretation':'Captured records'} · ${n.source_ids.length} source${n.source_ids.length===1?'':'s'}</text></g>`;
    }).join('');
    const vb=[p.panX,p.panY,width/p.zoom,height/p.zoom];
    return `<div class="map-canvas-tools"><p>${p.parent?esc(getNode(view,p.parent).title):'Project overview'} · ${visible.length} connected ideas</p><div>${button('Zoom out','data-map-action="zoom-out"')}${button('Fit','data-map-action="fit"')}${button('Zoom in','data-map-action="zoom-in"')}</div></div><div class="map-canvas"><svg class="project-map-svg" viewBox="${vb.join(' ')}" data-base-width="${width}" data-base-height="${height}" role="group" aria-label="Interactive project map"><defs><marker id="map-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M0 0L10 5L0 10Z"/></marker></defs>${lines}${nodes}</svg></div><div class="map-legend"><span><i></i>Recorded connection</span><span><i class="interpretation"></i>Guide interpretation</span><span>Drag the background to pan · Select a node or connection</span></div>${allCount>12?'<p class="field-hint">Connections are focused on the selected idea to keep this view readable. Select another node to follow its links.</p>':''}`;
  }
  function sourceCard(view,sid){
    const source=view.snapshot.sources[sid];if(!source)return '';
    const f=source.file,changed=view.file_changes?.includes(sid)||f?.state==='changed';
    const image=f?.state==='fingerprinted'&&!changed&&/\.(png|jpe?g|webp|svg)$/i.test(f.path)&&f.bytes<=10*1024*1024;
    const record=Object.entries(source.record||{}).filter(([,v])=>v!==null&&v!==undefined&&v!=='');
    return `<article class="map-source"><span class="small-label">CAPTURED ${esc(source.kind)}</span><h4>${esc(source.label)}</h4>${image?`<img class="map-source-preview" src="${sourceURL(view.id,sid)}" alt="${esc(source.label)}" loading="lazy">`:''}${f?.state==='unavailable'?'<p class="field-hint">The linked file was unavailable when this record was captured.</p>':''}${changed?'<p class="map-source-change">This file changed after the snapshot. The captured record below is preserved; the link opens the current file.</p>':''}<details><summary>Inspect captured record</summary><dl>${record.map(([k,v])=>`<dt>${esc(readable(k))}</dt><dd>${esc(typeof v==='string'?v:JSON.stringify(v,null,2))}</dd>`).join('')}</dl>${f?.sha256?`<p class="map-fingerprint">File SHA-256: ${esc(f.sha256)}</p>`:''}</details>${button(source.reference?(f?(changed?'Open current file':source.kind==='document'?'Open saved document version':'Open linked file'):'Open current project record'):source.kind==='outcome'?'Open current outcome':'Open project framework',`data-map-source="${esc(sid)}"`,'quiet')}</article>`;
  }
  function inspection(view){
    const p=pref(view.id),node=p.selected?getNode(view,p.selected):null;
    if(p.edge!==null){const e=view.map.edges[p.edge];return `<aside class="map-inspector" aria-label="Connection details"><span class="map-basis ${e.basis}">${e.basis==='recorded'?'Recorded relationship':'Guide interpretation'}</span><h2>${esc(e.label)}</h2><p>${esc(getNode(view,e.from).title)} → ${esc(getNode(view,e.to).title)}</p>${e.basis==='interpretation'?'<p class="field-hint">An explanatory reading of the sources; this does not assign a dependency or change project scope.</p>':''}<div class="map-neighbors">${button(getNode(view,e.from).title,`data-map-jump="${esc(e.from)}"`)}${button(getNode(view,e.to).title,`data-map-jump="${esc(e.to)}"`)}</div><h3>Sources behind this connection</h3>${e.source_ids.map(id=>sourceCard(view,id)).join('')}</aside>`;}
    if(!node)return '<aside class="map-inspector map-inspector-empty"><span class="small-label">EXPLORE THE CONNECTIONS</span><h2>Select an idea</h2><p>See its explanation, connected ideas and the exact records behind it.</p></aside>';
    const children=view.map.nodes.filter(n=>n.parent_id===node.id),edges=view.map.edges.filter(e=>e.from===node.id||e.to===node.id);
    return `<aside class="map-inspector" aria-label="Idea details"><span class="map-basis ${node.basis}">${node.basis==='recorded'?'From captured records':'Guide interpretation'}</span><h2>${esc(node.title)}</h2><p class="map-node-summary">${esc(node.summary)}</p><div class="map-explanation">${node.detail.split(/\n\s*\n/).map(p=>`<p>${esc(p)}</p>`).join('')}</div>${children.length?button('Explore '+children.length+' details',`data-map-expand="${esc(node.id)}"`,'primary'):''}${edges.length?`<section class="map-neighbors"><h3>Connected ideas</h3>${edges.map(e=>{const next=e.from===node.id?e.to:e.from;return `<button class="map-neighbor" data-map-jump="${esc(next)}"><small>${esc(e.from===node.id?e.label:'← '+e.label)}</small><strong>${esc(getNode(view,next).title)}</strong>${e.basis==='interpretation'?'<span>Interpretation</span>':''}</button>`;}).join('')}</section>`:''}<section><h3>Sources behind this idea</h3>${node.source_ids.map(id=>sourceCard(view,id)).join('')}</section></aside>`;
  }
  function walkthrough(view){
    const p=pref(view.id),steps=view.map.walkthrough;
    if(p.step<0)return `<section class="map-walkthrough"><div><span class="small-label">A GUIDED PATH</span><h2>Walk through the explanation</h2><p>${steps.length} stops, with room to explore along the way.</p></div>${button('Start walkthrough','data-map-action="walk-start"','primary')}</section>`;
    const step=steps[p.step];return `<section class="map-walkthrough active" aria-label="Guided walkthrough"><div><span class="small-label">${p.step+1} OF ${steps.length}</span><h2>${esc(step.title)}</h2><p>${esc(step.body)}</p></div><div class="map-walk-controls">${button('Previous','data-map-action="walk-prev"'+(p.step===0?' disabled':''))}${button(p.step===steps.length-1?'Finish walkthrough':'Next','data-map-action="walk-next"','primary')}${button('Explore freely','data-map-action="walk-end"','quiet')}</div></section>`;
  }
  function form(){
    const busy=(s().guide_jobs||[]).some(j=>['running','queued','stopping'].includes(j.status)),exists=!!saved();
    return `<details class="map-create" ${exists?'':'open'}><summary>${exists?'Update project map':'Create project map'}</summary><form id="project-map-form"><label>What would you like to understand?<textarea name="question" data-map-question rows="3" maxlength="12000" placeholder="How does this project fit together? What is established, and what is still unresolved?">${esc(drafts.get(s().slug)||'')}</textarea></label><p class="field-hint">Project Guide uses its separate Q&amp;A slot. A completed update replaces this project's dated map.</p><div class="form-error" role="alert"></div><button class="button primary" type="submit" ${busy||h.available?.()===false?'disabled':''}>${exists?'Update project map':'Create project map'}</button>${busy?'<p class="field-hint">The Q&amp;A slot is busy. Wait for the Guide reply or stop it in the Guide conversation.</p>':''}</form></details>`;
  }
  function generation(job,exists){
    if(!job)return '';
    const states={queued:['New map queued','Project Guide will create the map in its Q&A slot.'],
      running:['Project Guide is composing your map','Project work continues independently.'],
      stopping:['Stopping map creation','Waiting for Project Guide to stop.'],
      cancelled:['Map creation stopped','You can create a map whenever you are ready.'],
      interrupted:['Map creation was interrupted','You can create a map whenever you are ready.'],
      failed:['Map could not be created',job.error||'Please try creating the map again.'],
      complete:['No project map available','Create an updated map from the current project.']};
    const [title,detail]=states[job.status]||['Map status unavailable','Refresh the page to check its status.'];
    return `<section class="map-generation" role="status"><h2>${esc(title)}</h2><p>${esc(detail)}${exists?' Your current dated map is kept until an update completes.':''}</p>${['queued','running'].includes(job.status)?button('Stop map generation',`data-stop="${esc(job.id)}"`):''}</section>`;
  }
  function page(){
    const id=chosen(),job=jobs().find(j=>j.id===id),latest=jobs()[0];if(id)ensure(id);
    const view=id?current(id):null,exists=!!view?.map;
    const notice=latest&&(!exists||latest.id!==id)?generation(latest,exists):'';
    const intro=`${exists?'':'<div class="map-intro"><span class="small-label">PROJECT GUIDE · VISUAL EXPLANATION</span><h2>See how the project fits together.</h2><p>A map of ideas, results and evidence. Follow a story or choose a connection to explore.</p></div>'}<div class="map-toolbar">${form()}</div>${notice}`;
    if(!view)return `<section class="project-map-page">${intro}<div class="map-empty-art" aria-hidden="true"><span>Intent</span><i>→</i><span>Design</span><i>→</i><span>Evidence</span></div></section>`;
    if(!exists)return `<section class="project-map-page">${intro}</section>`;
    const p=pref(id),breadcrumbs=p.parent?ancestors(view,p.parent):[];
    return `<section class="project-map-page" data-map-id="${esc(id)}">${intro}<header class="map-heading"><div><span class="small-label">PROJECT MAP · ${esc(h.timestamp(view.snapshot.as_of))}</span><h2>${esc(view.map.title)}</h2><p>${esc(view.map.summary)}</p></div><span class="map-readonly">Guide view · Project records unchanged</span></header>${view.project_changed?'<p class="map-stale" role="status">The project has changed since this snapshot. This map stays as captured until you update it.</p>':''}${walkthrough(view)}<nav class="map-breadcrumbs" aria-label="Map detail level">${button('Project overview','data-map-level=""','quiet')}${breadcrumbs.map(n=>`<span>›</span>${button(n.title,`data-map-level="${esc(n.id)}"`,'quiet')}`).join('')}</nav><div class="map-explorer"><div class="map-graph-panel">${graph(view)}</div>${inspection(view)}</div>${view.map.limitations.length?`<details class="map-limits"><summary>What this explanation does not establish</summary><ul>${view.map.limitations.map(l=>`<li>${esc(l)}</li>`).join('')}</ul><p>This explanation uses ${Object.keys(view.snapshot.sources).length} selected captured records. Other project records remain available.</p></details>`:''}</section>`;
  }
  async function click(el){
    if(el.dataset.projectMap!==undefined){h.navigate('project-map'+(el.dataset.projectMap?'/'+el.dataset.projectMap:''));return true;}
    if(!el.hasAttribute('data-map-action')&&!el.hasAttribute('data-map-level')&&!el.dataset.mapExpand&&!el.dataset.mapJump&&!el.dataset.mapSource)return false;
    const id=chosen(),view=current(id);if(!view?.map)return true;const p=pref(id);
    if(el.dataset.mapSource){const source=view.snapshot.sources[el.dataset.mapSource];if(source.reference)await h.openContext({...source.reference,slug:s().slug});else if(source.kind==='outcome')h.openOutcome(source.target);else h.navigate('framework');return true;}
    if(el.dataset.mapExpand){p.parent=el.dataset.mapExpand;p.selected=null;p.edge=null;resetView(p);}
    else if(el.dataset.mapJump){select(view,el.dataset.mapJump);}
    else if(el.hasAttribute('data-map-level')){p.parent=el.dataset.mapLevel;p.selected=null;p.edge=null;p.step=-1;resetView(p);}
    else {const action=el.dataset.mapAction;
      if(action==='fit')resetView(p);
      if(action==='zoom-in'||action==='zoom-out')p.zoom=Math.max(.6,Math.min(2.8,p.zoom*(action==='zoom-in'?1.25:.8)));
      if(action==='walk-end')p.step=-1;
      if(action==='walk-start')p.step=0;
      if(action==='walk-prev')p.step=Math.max(0,p.step-1);
      if(action==='walk-next')p.step=p.step+1>=view.map.walkthrough.length?-1:p.step+1;
      if(action.startsWith('walk-')&&p.step>=0){const step=p.step;select(view,view.map.walkthrough[step].node_ids[0]);p.step=step;}
    }
    h.render();return true;
  }
  async function submit(form,data){
    if(form.id!=='project-map-form')return false;const slug=s().slug;
    const question=data.question?.trim()||'Explain how this project fits together, what exists, what the evidence establishes, and what remains unresolved.';
    const signature=slug+':'+question;let request=form.dataset.requestId;if(form.dataset.signature!==signature||!request){request=crypto.randomUUID();form.dataset.requestId=request;form.dataset.signature=signature;}
    const result=await h.api(`/api/projects/${encodeURIComponent(slug)}/project-maps`,{question,request_id:request});
    if(s().slug===slug){drafts.delete(slug);await h.refresh(true);h.navigate('project-map/'+result.job.id);}return true;
  }
  function input(el){if(!el.hasAttribute('data-map-question'))return false;drafts.set(s().slug,el.value);return true;}
  function change(){return false;}
  function beforeRender(){
    resizeObserver?.disconnect();resizeObserver=null;
    const el=document.activeElement;
    if(el?.closest('.project-map-page'))focusMemory={slug:s().slug,id:chosen(),node:el.dataset.mapNode,edge:el.dataset.mapEdge,action:el.dataset.mapAction};
    else focusMemory=null;
  }
  function afterRender(){
    if(focusMemory&&focusMemory.slug===s().slug&&focusMemory.id===chosen()){
      const m=focusMemory;focusMemory=null;
      const selector=m.node?`[data-map-node="${m.node}"]`:m.edge!==undefined?`[data-map-edge="${m.edge}"]`:m.action?`[data-map-action="${m.action}"]`:null;
      if(selector)document.querySelector(selector)?.focus({preventScroll:true});
    }
    const svg=document.querySelector('.project-map-svg');if(!svg||svg.dataset.bound)return;svg.dataset.bound='true';
    const id=chosen(),view=current(id),p=pref(id);
    const panel=document.querySelector('.map-graph-panel');
    const resize=()=>{const width=panel?.clientWidth;if(!width)return;const columns=width<850?2:4;if(p.columns!==columns){p.columns=columns;resetView(p);h.render();}};
    if(typeof ResizeObserver!=='undefined'){resizeObserver=new ResizeObserver(resize);resizeObserver.observe(panel);}
    resize();
    function activate(el){if(el.dataset.mapNode){p.selected=el.dataset.mapNode;p.edge=null;}else if(el.dataset.mapEdge!==undefined)p.edge=Number(el.dataset.mapEdge);h.render();}
    svg.addEventListener('click',event=>{const el=event.target.closest('[data-map-node],[data-map-edge]');if(el)activate(el);});
    svg.addEventListener('keydown',event=>{if((event.key==='Enter'||event.key===' ')&&event.target.matches('[data-map-node],[data-map-edge]')){event.preventDefault();activate(event.target);}});
    let drag=null;
    svg.addEventListener('pointerdown',event=>{if(event.target.closest('[data-map-node],[data-map-edge]'))return;const box=svg.getBoundingClientRect();drag={x:event.clientX,y:event.clientY,px:p.panX,py:p.panY,scale:Number(svg.dataset.baseWidth)/p.zoom/Math.max(1,box.width)};svg.setPointerCapture?.(event.pointerId);});
    svg.addEventListener('pointermove',event=>{if(!drag)return;p.panX=drag.px-(event.clientX-drag.x)*drag.scale;p.panY=drag.py-(event.clientY-drag.y)*drag.scale;svg.setAttribute('viewBox',[p.panX,p.panY,Number(svg.dataset.baseWidth)/p.zoom,Number(svg.dataset.baseHeight)/p.zoom].join(' '));});
    const finish=()=>{drag=null;};svg.addEventListener('pointerup',finish);svg.addEventListener('pointercancel',finish);
    // Retain selected sources and viewport in memory across ordinary project polls.
    return view;
  }
  return {page,click,submit,input,change,beforeRender,afterRender};
}
