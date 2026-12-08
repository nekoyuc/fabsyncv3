// Trusted interactive reading controls. No agent JavaScript, host files or profile.
import crypto from 'node:crypto';
import fs from 'node:fs';

const SAFE_DOWNLOAD_EXT=/\.(pdf|step|stp|iges|igs|dxf|stl|3mf|csv|txt|zip)$/i;
const MAX_DOWNLOAD_BYTES=16*1024*1024;
const BROWSER_UA='Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/154.0.0.0 Safari/537.36';

export class ReadingBrowser {
 constructor(fetchPublic){
  this.fetchPublic=fetchPublic;this.blocked=[];this.downloads=[];this.pendingDownloads=[];
  this.active=false;this.references=new Map();this.snapshot=0;this.tabs=new Map();
  this.tabSequence=0;this.redirects=[];this.redirectResponses=new Map();
  this.pendingRequests=new Set();this.documents=new Map();
 }
 async start(zoom){
  const runtimePath=fs.existsSync('/runtime/playwright-core/index.mjs')
   ?'/runtime/playwright-core/index.mjs'
   :new URL('../../runtime/browser/node_modules/playwright-core/index.mjs',import.meta.url).href;
  const {chromium}=await import(runtimePath);
  this.browser=await chromium.launch({
   executablePath:'/opt/google/chrome/chrome',headless:true,timeout:15000,
   args:['--no-sandbox','--disable-dev-shm-usage','--disable-background-networking',
         '--disable-component-update','--disable-extensions','--disable-sync',
         '--no-first-run','--no-default-browser-check']
  });
  this.context=await this.browser.newContext({
   acceptDownloads:true,serviceWorkers:'block',permissions:[],
   viewport:{width:1280,height:900},deviceScaleFactor:zoom,javaScriptEnabled:true,
   userAgent:BROWSER_UA
  });
  await this.context.routeWebSocket('**/*',socket=>{
   this.blocked.push({reason:'WebSocket transport is not supported by the public broker.'});
   socket.close();
  });
  await this.context.route('**/*',async route=>{
   const request=route.request(),url=request.url(),method=request.method();
   this.pendingRequests.add(request);
   try{
    if(!this.active)throw new Error('Background networking is paused between reading calls.');
    if(!['GET','HEAD','POST','OPTIONS'].includes(method)||!/^https?:\/\//i.test(url))
     throw new Error('Unsupported public browsing transport.');
    const body=request.postDataBuffer();
    if(body?.length>2*1024*1024)throw new Error('Browser request body exceeds its limit.');
    let response=this.redirectResponses.get(url);
    if(response)this.redirectResponses.delete(url);
    else response=await this.fetchPublic(url,method,{headers:await request.allHeaders(),body:body?.toString('base64'),document:request.isNavigationRequest(),redirects:true});
    if(request.isNavigationRequest()&&response.url!==url){
     // Playwright only routes the first URL of a browser redirect chain. The
     // broker follows and validates every hop, then we navigate the frame to
     // the final public URL using those same bytes. No direct-network fallback.
     this.redirectResponses.set(response.url,response);
     this.redirects.push({frame:request.frame(),url:response.url});
     await route.fulfill({status:200,headers:{'content-type':'text/html'},body:'<!doctype html><title>Following public redirect</title>'});return;
    }
    await route.fulfill({status:response.status,headers:response.headers,body:Buffer.from(response.body,'base64')});
   }catch(error){this.blocked.push({url,method,reason:error.message});await route.abort().catch(()=>{});}
   finally{this.pendingRequests.delete(request);}
  });
  this.context.on('page',page=>{
   if(this.tabs.size>=4){page.close().catch(()=>{});return;}
   const id='tab-'+(++this.tabSequence);this.tabs.set(id,page);this.page=page;
   page.on('dialog',dialog=>dialog.dismiss().catch(()=>{}));
   page.on('response',response=>{
    if(response.request().isNavigationRequest()&&response.frame()===page.mainFrame())
     this.documents.set(page,{http_status:response.status(),content_type:response.headers()['content-type']||''});
   });
   page.on('download',download=>{
    const task=(async()=>{
     const suggested=(download.suggestedFilename()||'').trim();
     const url=download.url();
     if(!SAFE_DOWNLOAD_EXT.test(suggested)||this.downloads.length>=2){
      this.blocked.push({url,reason:'Blocked unsupported or excess download: '+suggested.slice(0,120)});
      await download.cancel().catch(()=>{});return;
     }
     try{
      let data=null;
      if(/^https?:\/\//i.test(url)){
       // Chromium's native download manager bypasses Playwright route handlers
       // in a networkless sandbox. Cancel the native download and fetch the
       // exact bytes through the validated public broker instead.
       await download.cancel().catch(()=>{});
       const cookies=(await this.context.cookies([url]).catch(()=>[])).map(c=>`${c.name}=${c.value}`).join('; ');
       const headers=cookies?{cookie:cookies}:{};
       const resp=await this.fetchPublic(url,'GET',{headers,redirects:true});
       if(resp.status<200||resp.status>=300){
        this.blocked.push({url,reason:`Download returned HTTP ${resp.status}.`});return;
       }
       data=Buffer.from(resp.body,'base64');
      }else{
       const tempPath=await download.path();
       if(!tempPath){this.blocked.push({url,reason:'Download did not complete.'});return;}
       const stat=fs.statSync(tempPath);
       if(!stat.size||stat.size>MAX_DOWNLOAD_BYTES){
        this.blocked.push({url,reason:'Download exceeds the 16 MiB engineering asset limit.'});
        fs.unlinkSync(tempPath);return;
       }
       data=fs.readFileSync(tempPath);
       try{fs.unlinkSync(tempPath);}catch{}
      }
      if(!data||!data.length||data.length>MAX_DOWNLOAD_BYTES){
       this.blocked.push({url,reason:'Download is empty or exceeds the 16 MiB engineering asset limit.'});return;
      }
      const safeName=suggested.replace(/[^A-Za-z0-9._-]+/g,'_').replace(/^[._]+/,'').slice(0,120)||'asset.bin';
      this.downloads.push({
       filename:safeName,suggested_filename:suggested.slice(0,200),url:url.slice(0,2048),
       bytes:data.length,sha256:crypto.createHash('sha256').update(data).digest('hex'),
       content_base64:data.toString('base64')
      });
     }catch(err){this.blocked.push({url,reason:'Download capture failed: '+String(err?.message||err).slice(0,200)});}
    })();
    this.pendingDownloads.push(task);
   });
   page.on('close',()=>{this.tabs.delete(id);this.documents.delete(page);if(this.page===page)this.page=[...this.tabs.values()].at(-1);});
  });
  await this.context.newPage();
 }
 async settle(o={}){
  let hops=0;
  while(this.redirects.length){
   if(++hops>12)throw new Error('Page navigation exceeded its redirect bound.');
   const {frame,url}=this.redirects.shift();
   if(!frame.isDetached())await Promise.all([
    frame.waitForURL(url,{waitUntil:'domcontentloaded',timeout:15000}),
    frame.evaluate(destination=>location.replace(destination),url)
   ]);
  }
  if(!this.page||this.page.isClosed())throw new Error('The reading tab closed. Open a new reading session.');
  await this.page.waitForLoadState('domcontentloaded',{timeout:10000}).catch(()=>{});
  const idleBudget=this.pendingRequests.size>0?3500:1800;
  await this.page.waitForLoadState('networkidle',{timeout:idleBudget}).catch(()=>{});
  let waitFound;
  if(o.wait_for_selector){
   try{
    await this.page.locator('css='+o.wait_for_selector).first().waitFor({state:'visible',timeout:5000});
    waitFound=true;
   }catch{waitFound=false;}
  }
  if(o.wait_ms){await this.page.waitForTimeout(o.wait_ms);}
  if(this.pendingDownloads.length){
   await Promise.allSettled(this.pendingDownloads);
   this.pendingDownloads=[];
  }
  return waitFound;
 }
 async interact(action){
  if(action.kind==='switch_tab'){
   const page=this.tabs.get(action.tab_id);if(!page)throw new Error('Unknown reading tab. Use a returned tab_id.');
   this.page=page;await page.bringToFront();return;
  }
  if(action.kind==='back'){await this.page.goBack({waitUntil:'domcontentloaded',timeout:15000});return;}
  if(action.kind==='wait'){await this.page.waitForTimeout(action.milliseconds);return;}
  const target=this.references.get(action.element_id);
  if(!target)throw new Error('Stale or unknown element_id. Inspect the current page and use a returned ID.');
  const sensitive=await target.evaluate(e=>e.matches('input[type=password],input[type=file]'));
  if(sensitive)throw new Error('Login and file-upload controls are outside public reading.');
  if(action.kind==='click'){
   const info=await target.evaluate(e=>({
    opensTab:e.tagName==='A'&&e.target==='_blank',
    mayDownload:e.hasAttribute('download')||(e.tagName==='A'&&/\.(pdf|step|stp|iges|igs|dxf|stl|3mf|csv|zip)(?:[?#]|$)/i.test(e.href||''))
   }));
   const popup=info.opensTab?this.page.waitForEvent('popup',{timeout:5000}).catch(()=>null):null;
   const dlWait=info.mayDownload?this.page.waitForEvent('download',{timeout:1500}).catch(()=>null):null;
   await target.click({timeout:10000});
   if(dlWait)await dlWait;
   if(popup){const opened=await popup;if(opened&&[...this.tabs.values()].includes(opened))this.page=opened;}
  }
  if(action.kind==='fill')await target.fill(action.text,{timeout:10000});
  if(action.kind==='press')await target.press(action.key,{timeout:10000});
  if(action.kind==='select')await target.selectOption(action.value,{timeout:10000});
 }
 async inspect(o){
  const waitFound=await this.settle(o);const page=this.page;
  if(o.region&&o.region.width*o.region.height*o.zoom**2>24000000)throw new Error('Visual region exceeds the pixel bound.');
  // Retain the prior viewport and zoom unless explicitly changed by the caller.
  if(o.scroll_y!==undefined)await page.evaluate(y=>window.scrollTo(0,y),o.scroll_y);
  if(o.selector){const target=page.locator('css='+o.selector).first();await target.waitFor({state:'visible',timeout:5000});await target.scrollIntoViewIfNeeded({timeout:5000});}
  await this.settle({});
  for(const target of this.references.values())await target.dispose().catch(()=>{});
  this.references.clear();this.snapshot++;
  const scope=o.element_scope||'main';
  const filterText=(o.element_filter||'').trim().toLowerCase();
  let r={title:await page.title(),text:'',links:[],media:[],visuals:[],frames:[],elements:[],elements_truncated:false};
  let mainTextParts=[];
  const productMerged={json_ld:[],meta:{},microdata:{},spec_tables:[],spec_lists:[],selected_variants:[]};
  const frames=page.frames().slice(0,12);r.frames_truncated=page.frames().length>12;
  for(let f=0;f<frames.length;f++){
   const frame=frames[f],frameId='frame-'+f;
   try{
    const data=await frame.evaluate(()=>{
     const clean=(v,n=400)=>String(v??'').replace(/\s+/g,' ').trim().slice(0,n);
     const publicUrl=v=>{if(!v)return null;try{const u=new URL(v,document.baseURI);return /^https?:$/.test(u.protocol)?u.href:null;}catch{return null;}};
     const collectRoots=root=>{
      const roots=[root],queue=[root];
      while(queue.length&&roots.length<40){
       const cur=queue.shift();
       for(const el of cur.querySelectorAll('*')){
        if(el.shadowRoot&&roots.length<40){roots.push(el.shadowRoot);queue.push(el.shadowRoot);}
       }
      }
      return roots;
     };
     const roots=collectRoots(document);
     const qAll=sel=>roots.flatMap(rt=>[...rt.querySelectorAll(sel)]);
     const media=qAll('img,video,audio,source,track,iframe,object,embed').slice(0,200).map(e=>({
      kind:e.tagName.toLowerCase(),
      url:publicUrl(e.currentSrc||e.getAttribute('src')||e.getAttribute('data-src')||e.getAttribute('data')),
      alt:(e.getAttribute('alt')||e.getAttribute('title')||e.getAttribute('label')||'').slice(0,300),
      poster:publicUrl(e.getAttribute('poster')),
      width:e.naturalWidth||e.videoWidth||null,height:e.naturalHeight||e.videoHeight||null,
      selector:e.id?'#'+CSS.escape(e.id):e.getAttribute('src')?'[src='+JSON.stringify(e.getAttribute('src'))+']':null
     })).filter(e=>e.url);
     const allLinks=qAll('a[href]').filter(a=>publicUrl(a.href));
     const preferred=allLinks.filter(a=>/\.(pdf|step|stp|iges|igs|dxf|stl|3mf|csv|png|jpe?g|gif|webp|svg|mp4|webm|mov)(?:[?#]|$)/i.test(a.href));
     const seenHref=new Set(),links=[];
     for(const a of [...preferred,...allLinks]){
      if(seenHref.has(a.href))continue;seenHref.add(a.href);
      links.push({url:a.href,text:(a.innerText||a.textContent||'').trim().slice(0,250)});
      if(links.length>=200)break;
     }
     let fullText=document.body?.innerText||'';
     if(roots.length>1){
      const shadowChunks=[];
      for(let i=1;i<roots.length;i++){
       const wrap=document.createElement('div');
       wrap.append(...[...roots[i].childNodes].map(n=>n.cloneNode(true)));
       for(const el of wrap.querySelectorAll('script,style,noscript,template,svg'))el.remove();
       const st=clean(wrap.textContent||'',10000);
       if(st&&!fullText.includes(st.slice(0,80)))shadowChunks.push(st);
      }
      if(shadowChunks.length)fullText=(fullText+'\n'+shadowChunks.join('\n')).trim();
     }
     // Extract main_text excluding navigation/header/footer chrome
     let mainText='';
     const mainRoot=document.querySelector('main,[role="main"],#dp,#ppd,#centerCol,#product-details');
     if(mainRoot){
      mainText=(mainRoot.innerText||'').trim();
     }else if(document.body){
      const clone=document.body.cloneNode(true);
      for(const el of clone.querySelectorAll('script,style,noscript,template,svg,header,nav,footer,aside,[role="navigation"],[role="banner"],[role="contentinfo"],#navbar,#nav-main'))el.remove();
      mainText=(clone.textContent||'').replace(/[ \t]+/g,' ').replace(/\n\s*\n+/g,'\n').trim();
     }
     // Structured product data: JSON-LD, OG/product meta, microdata, spec tables, <dl>, selected variants
     const jsonLd=[];
     const normOffers=raw=>{
      const arr=Array.isArray(raw)?raw:(raw&&typeof raw==='object'?[raw]:[]);
      return arr.slice(0,10).map(it=>{
       if(!it||typeof it!=='object')return null;
       const o={};
       for(const [s,d] of [['price','price'],['lowPrice','low_price'],['highPrice','high_price'],['priceCurrency','currency'],['availability','availability'],['sku','sku'],['url','url']]){
        if(it[s]!=null&&it[s]!=='')o[d]=clean(it[s],200);
       }
       const sel=it.seller;
       if(sel&&typeof sel==='object'&&sel.name)o.seller=clean(sel.name,120);
       else if(typeof sel==='string'&&sel.trim())o.seller=clean(sel,120);
       return Object.keys(o).length?o:null;
      }).filter(Boolean);
     };
     const walkLd=node=>{
      if(!node||jsonLd.length>=8)return;
      if(Array.isArray(node)){for(const x of node.slice(0,40))walkLd(x);return;}
      if(typeof node!=='object')return;
      if(node['@graph'])walkLd(node['@graph']);
      const types=(Array.isArray(node['@type'])?node['@type']:[node['@type']]).map(t=>String(t||'').toLowerCase());
      if(types.some(t=>['product','productgroup','individualproduct','productmodel'].includes(t))){
       const e={};
       for(const [s,d] of [['name','name'],['sku','sku'],['mpn','mpn'],['gtin','gtin'],['gtin13','gtin13'],['gtin12','gtin12'],['productID','product_id'],['model','model'],['color','color'],['material','material'],['size','size'],['description','description'],['url','url']]){
        if(node[s]!=null&&node[s]!=='')e[d]=clean(node[s],d==='description'?400:200);
       }
       if(node.brand&&typeof node.brand==='object'&&node.brand.name)e.brand=clean(node.brand.name,120);
       else if(typeof node.brand==='string'&&node.brand.trim())e.brand=clean(node.brand,120);
       for(const dim of ['width','height','depth','weight']){
        const v=node[dim];
        if(v&&typeof v==='object'&&v.value!=null)e[dim]=clean(`${v.value} ${v.unitText||v.unitCode||''}`,80);
        else if(v!=null&&v!=='')e[dim]=clean(v,80);
       }
       const offers=normOffers(node.offers);if(offers.length)e.offers=offers;
       if(Array.isArray(node.additionalProperty)){
        const props={};
        for(const p of node.additionalProperty.slice(0,30)){
         if(p&&p.name&&p.value!=null&&p.value!=='')props[clean(p.name,100)]=clean(p.value,200);
        }
        if(Object.keys(props).length)e.properties=props;
       }
       if(Object.keys(e).length)jsonLd.push(e);
      }
     };
     for(const s of document.querySelectorAll('script[type="application/ld+json"]')){
      try{walkLd(JSON.parse(s.textContent||''));}catch{}
     }
     const metaKeys=new Set(['og:title','og:description','og:type','product:price:amount','product:price:currency','product:availability','product:brand','product:retailer_item_id']);
     const meta={};
     for(const m of document.querySelectorAll('meta[property],meta[name]')){
      const k=(m.getAttribute('property')||m.getAttribute('name')||'').toLowerCase();
      const c=(m.getAttribute('content')||'').trim();
      if(metaKeys.has(k)&&c&&!meta[k])meta[k]=clean(c,300);
     }
     const microdata={};
     for(const el of qAll('[itemprop]')){
      const p=(el.getAttribute('itemprop')||'').trim();
      if(!['name','sku','mpn','gtin','brand','price','priceCurrency','availability'].includes(p))continue;
      const v=clean(el.getAttribute('content')||el.getAttribute('href')||el.innerText||el.textContent||'',200);
      if(v&&!microdata[p])microdata[p]=v;
     }
     const specTables=[];
     for(const tbl of qAll('table')){
      if(specTables.length>=8)break;
      if(tbl.closest('header,nav,footer'))continue;
      const trs=[...tbl.querySelectorAll('tr')].slice(0,60);
      const headers=[];const rows=[];
      for(const tr of trs){
       const cells=[...tr.children].filter(c=>c.tagName==='TH'||c.tagName==='TD').slice(0,12);
       if(!cells.length)continue;
       const vals=cells.map(c=>clean(c.innerText||c.textContent||'',240));
       if(!vals.some(Boolean))continue;
       if(!headers.length&&!rows.length&&cells.every(c=>c.tagName==='TH')&&vals.length>1)headers.push(...vals);
       else rows.push(vals);
      }
      if(rows.length)specTables.push({headers,rows});
     }
     const specLists=[];
     for(const dl of qAll('dl')){
      if(specLists.length>=8)break;
      if(dl.closest('header,nav,footer'))continue;
      const pairs={};let key=null;
      for(const child of dl.children){
       if(child.tagName==='DT')key=clean(child.innerText||child.textContent||'',160);
       else if(child.tagName==='DD'&&key){
        const val=clean(child.innerText||child.textContent||'',300);
        if(val)pairs[key]=pairs[key]?(pairs[key]+'; '+val).slice(0,300):val;
       }
       if(Object.keys(pairs).length>=40)break;
      }
      if(Object.keys(pairs).length)specLists.push(pairs);
     }
     const selectedVariants=[],seenVar=new Set();
     const pushVar=(control,value)=>{
      const c=clean(control,100),v=clean(value,160);
      if(!v)return;const k=c+'='+v;if(seenVar.has(k)||selectedVariants.length>=25)return;
      seenVar.add(k);selectedVariants.push({control:c||'variant',value:v});
     };
     for(const sel of qAll('select')){
      const opt=sel.selectedOptions?.[0];
      if(opt&&opt.label){
       const lbl=sel.getAttribute('aria-label')||sel.labels?.[0]?.innerText||sel.name||sel.id||'select';
       pushVar(lbl,opt.label);
      }
     }
     for(const inp of qAll('input[type=radio]:checked,input[type=checkbox]:checked')){
      const lbl=inp.getAttribute('aria-label')||inp.labels?.[0]?.innerText||inp.name||inp.id||'option';
      pushVar(lbl,inp.labels?.[0]?.innerText||inp.value||'checked');
     }
     for(const el of qAll('[aria-selected="true"],[aria-checked="true"],[aria-pressed="true"],[data-selected="true"],.swatchSelect')){
      if(el.closest('header,nav,footer'))continue;
      const group=el.closest('[role="radiogroup"],[role="tablist"],[id*="variation"],fieldset')?.getAttribute('aria-label')
       ||el.closest('[id*="variation"]')?.id||el.getAttribute('role')||'variant';
      const val=el.getAttribute('aria-label')||el.innerText||el.getAttribute('title')||el.getAttribute('value')||'';
      if(val)pushVar(group,val);
     }
     for(const el of qAll('[id^="variation_"] .selection,[data-variation-label] .selection')){
      const parent=el.closest('[id^="variation_"]');
      const lbl=parent?.querySelector('.a-form-label,label')?.innerText||parent?.id||'variant';
      pushVar(lbl,el.innerText||el.textContent||'');
     }
     return {
      text:fullText.slice(0,60000),text_truncated:fullText.length>60000,
      main_text:mainText.slice(0,60000),
      links,media,
      product_data:{json_ld:jsonLd,meta,microdata,spec_tables:specTables,spec_lists:specLists,selected_variants:selectedVariants}
     };
    });
    r.frames.push({frame_id:frameId,url:frame.url(),text_characters:data.text.length,text_truncated:data.text_truncated});
    const addition=(f?'\n[Embedded frame '+frameId+']\n':'')+data.text;
    if(r.text.length+addition.length>60000||data.text_truncated)r.text_truncated=true;
    r.text=(r.text+addition).slice(0,60000);
    if(data.main_text)mainTextParts.push((f?'\n[Embedded frame '+frameId+']\n':'')+data.main_text);
    r.links.push(...data.links.map(v=>({...v,frame_id:frameId})));
    r.media.push(...data.media.map(v=>({...v,frame_id:frameId})));
    const pd=data.product_data||{};
    if(pd.json_ld?.length)productMerged.json_ld.push(...pd.json_ld);
    Object.assign(productMerged.meta,pd.meta||{});
    Object.assign(productMerged.microdata,pd.microdata||{});
    if(pd.spec_tables?.length)productMerged.spec_tables.push(...pd.spec_tables);
    if(pd.spec_lists?.length)productMerged.spec_lists.push(...pd.spec_lists);
    if(pd.selected_variants?.length)productMerged.selected_variants.push(...pd.selected_variants);

    // Collect interactive elements across document + open Shadow DOM with main-content priority
    const controls=await frame.evaluateHandle(({scope,filterText})=>{
     const roots=[document],queue=[document];
     while(queue.length&&roots.length<40){
      const cur=queue.shift();
      for(const el of cur.querySelectorAll('*')){
       if(el.shadowRoot&&roots.length<40){roots.push(el.shadowRoot);queue.push(el.shadowRoot);}
      }
     }
     const sel='a[href],button,input:not([type=hidden]),textarea,select,[role=button],[role=tab],[role=link],[role=radio],[role=option],[role=checkbox],[contenteditable=true],summary';
     const raw=roots.flatMap(rt=>[...rt.querySelectorAll(sel)])
      .filter(e=>e.getClientRects().length&&getComputedStyle(e).visibility!=='hidden');
     const isChrome=e=>!!e.closest('header,nav,footer,aside,[role="navigation"],[role="banner"],[role="contentinfo"],#navbar,#nav-main,#nav-belt');
     const isMain=e=>!!e.closest('main,[role="main"],article,#dp,#ppd,#centerCol,#product-details')||!isChrome(e);
     const isPreferredAsset=e=>e.tagName==='A'&&/\.(pdf|step|stp|iges|igs|dxf|stl|3mf|csv|zip)(?:[?#]|$)/i.test(e.href||'');
     const labelOf=e=>(e.getAttribute('aria-label')||e.labels?.[0]?.innerText||e.innerText||e.getAttribute('placeholder')||e.getAttribute('name')||e.getAttribute('title')||'').trim();
     let list=raw;
     if(filterText){
      list=raw.filter(e=>{
       const hay=(labelOf(e)+' '+(e.href||'')+' '+(e.getAttribute('role')||'')+' '+e.tagName+' '+(e.tagName==='SELECT'?(e.selectedOptions?.[0]?.label||''):'')).toLowerCase();
       return hay.includes(filterText);
      });
     }
     if(scope==='main'){
      const b0=[],b1=[],b2=[];
      for(const e of list){
       if(isMain(e)){
        if(e.tagName!=='A'||isPreferredAsset(e))b0.push(e);
        else b1.push(e);
       }else b2.push(e);
      }
      list=[...b0,...b1,...b2];
     }
     return list.slice(0,151);
    },{scope,filterText});
    const properties=await controls.getProperties();await controls.dispose();
    for(const [key,handle] of properties){
     if(!/^\d+$/.test(key)){await handle.dispose();continue;}
     if(r.elements.length>=150){r.elements_truncated=true;await handle.dispose();continue;}
     const element=handle.asElement();if(!element){await handle.dispose();continue;}
     const description=await element.evaluate(e=>{
      const isChrome=!!e.closest('header,nav,footer,aside,[role="navigation"],[role="banner"],[role="contentinfo"],#navbar,#nav-main,#nav-belt');
      const inMain=!!e.closest('main,[role="main"],article,#dp,#ppd,#centerCol,#product-details')||!isChrome;
      const d={
       tag:e.tagName.toLowerCase(),role:e.getAttribute('role'),type:e.getAttribute('type'),
       name:(e.getAttribute('aria-label')||e.labels?.[0]?.innerText||e.innerText||e.getAttribute('placeholder')||e.getAttribute('name')||e.getAttribute('title')||'').trim().slice(0,250),
       disabled:!!e.disabled,href:e.tagName==='A'?e.href:null,
       value:e.matches('input[type=password],input[type=file]')?undefined:typeof e.value==='string'?e.value.slice(0,500):undefined,
       options:e.tagName==='SELECT'?[...e.options].slice(0,40).map(op=>({value:op.value,label:op.label,selected:!!op.selected})):undefined,
       in_main:inMain
      };
      if(e.tagName==='SELECT'&&e.selectedOptions?.[0])d.selected_label=e.selectedOptions[0].label;
      if(e.matches('input[type=radio],input[type=checkbox]'))d.checked=!!e.checked;
      for(const attr of ['aria-selected','aria-checked','aria-pressed','aria-expanded']){
       const val=e.getAttribute(attr);
       if(val!==null)d[attr.replace('-','_')]=val;
      }
      return d;
     });
     const id='s'+this.snapshot+'-e'+(r.elements.length+1);this.references.set(id,element);
     r.elements.push({element_id:id,frame_id:frameId,...description});
    }
   }catch(error){r.frames.push({frame_id:frameId,url:frame.url(),error:'Frame changed or could not be inspected.'});}
  }
  r.links=r.links.slice(0,200);r.media=r.media.slice(0,200);
  const mainCombined=mainTextParts.join('\n').trim().slice(0,60000);
  if(mainCombined&&mainCombined!==r.text.trim())r.main_text=mainCombined;
  const pdOut={};
  if(productMerged.json_ld.length)pdOut.json_ld=productMerged.json_ld.slice(0,8);
  if(Object.keys(productMerged.meta).length)pdOut.meta=productMerged.meta;
  if(Object.keys(productMerged.microdata).length)pdOut.microdata=productMerged.microdata;
  if(productMerged.spec_tables.length)pdOut.spec_tables=productMerged.spec_tables.slice(0,8);
  if(productMerged.spec_lists.length)pdOut.spec_lists=productMerged.spec_lists.slice(0,8);
  if(productMerged.selected_variants.length)pdOut.selected_variants=productMerged.selected_variants.slice(0,25);
  if(Object.keys(pdOut).length)r.product_data=pdOut;
  if(this.downloads.length){r.downloads=this.downloads.slice();this.downloads=[];}
  Object.assign(r,await page.evaluate(()=>({page_width:document.documentElement.scrollWidth,page_height:document.documentElement.scrollHeight,scroll_y:window.scrollY})));
  r.coordinate_space='CSS pixels; zoom controls rendered pixel density.';
  r.tabs=[...this.tabs].map(([tab_id,p])=>({tab_id,url:p.url(),active:p===page}));
  r.load_state={pending_requests:this.pendingRequests.size,notice:'If expected content is still loading, wait briefly and inspect this session again.'};
  if(waitFound!==undefined)r.load_state.wait_for_selector_found=waitFound;
  if(o.screenshot){
   const add=async(image,label,view)=>r.visuals.push({kind:'page_view',label,...view,image_base64:Buffer.from(image).toString('base64')});
   if(o.region)await add(await page.screenshot({type:'png',clip:o.region,timeout:10000}),'Requested region',{region:o.region});
   else if(o.selector){
    const target=page.locator('css='+o.selector).first(),box=await target.boundingBox();
    if(!box||box.width*box.height*o.zoom**2>24000000)throw new Error('Selected element is too large; request a smaller region or lower zoom.');
    await add(await target.screenshot({type:'png',timeout:10000}),'Selected element',{selector:o.selector,bounding_box:box});
   }else if(o.full_page){
    let next=r.scroll_y;
    for(let i=0;i<4&&next<r.page_height;i++){
     await page.evaluate(y=>window.scrollTo(0,y),next);await page.waitForLoadState('networkidle',{timeout:1000}).catch(()=>{});
     const position=await page.evaluate(()=>({y:window.scrollY,height:document.documentElement.scrollHeight}));
     r.page_height=position.height;await add(await page.screenshot({type:'png',timeout:10000}),`Page view at y=${position.y}`,{scroll_y:position.y});
     next=position.y+900;if(next>=r.page_height)break;
    }
    r.coverage={partial:next<r.page_height,next_scroll_y:next<r.page_height?next:null};
   }else await add(await page.screenshot({type:'png',timeout:10000}),'Visible page',{scroll_y:r.scroll_y});
  }
  return r;
 }
 async close(){if(this.browser)await this.browser.close().catch(()=>{});}
}
