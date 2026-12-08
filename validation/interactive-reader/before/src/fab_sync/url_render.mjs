// Closed read-only visual operations; all network bytes come from the public broker.
import readline from 'node:readline';
import {spawnSync} from 'node:child_process';
const pending=new Map();let nextId=0,resolveInitial;
const initial=new Promise(resolve=>{resolveInitial=resolve;});
const lines=readline.createInterface({input:process.stdin});
lines.on('line',line=>{const v=JSON.parse(line);if(v.op==='open_url'){resolveInitial(v);return;}const cb=pending.get(v.id);if(cb){pending.delete(v.id);v.error?cb.reject(new Error(v.error)):cb.resolve(v.response);}});
function send(v){process.stdout.write(JSON.stringify(v)+'\n');}
function fetchPublic(url,method='GET'){const id=++nextId;return new Promise((resolve,reject)=>{pending.set(id,{resolve,reject});send({op:'fetch',id,url,method,redirects:true});});}
function python(script,input,timeout=60000){const r=spawnSync('/usr/bin/python3',['-I',script],{input:JSON.stringify(input),encoding:'utf8',maxBuffer:24*1024*1024,timeout});let result;try{result=JSON.parse(r.stdout);}catch{throw new Error('Document decoder failed or exceeded its limits.');}if(r.status!==0)throw new Error(result.error||'Document inspection failed.');return result;}
let browser;
try{
 const o=await initial,response=await fetchPublic(o.url),bytes=Buffer.from(response.body,'base64');
 const type=(response.headers['content-type']||'').toLowerCase();
 let kind=type.includes('html')?'html':type.startsWith('text/')?'text':null;
 if(type.startsWith('image/'))kind=type.includes('svg')?'svg':'image';
 if(type.includes('pdf')||bytes.subarray(0,5).toString()==='%PDF-')kind='pdf';
 if(type.startsWith('video/'))kind='video';
 if(!kind){const h=bytes.subarray(0,12).toString('latin1');if(h.startsWith('\x89PNG')||h.startsWith('\xff\xd8\xff')||h.startsWith('GIF8')||h.startsWith('RIFF'))kind='image';else if(h.includes('ftyp')||h.startsWith('\x1aE\xdf\xa3'))kind='video';}
 if(!kind)throw new Error('Unsupported file format. HTML, text, images, PDF and direct video files are supported.');
 if(o.pages&&kind!=='pdf')throw new Error('pages applies to PDF files; open the discovered PDF URL directly.');
 if(o.timestamps&&!['image','video'].includes(kind))throw new Error('timestamps applies to direct animation/video files, not a webpage poster.');
 if(!['html','svg'].includes(kind)&&(o.selector||o.scroll_y||o.full_page))throw new Error('Use region, PDF pages or media timestamps for direct files.');
 if(kind==='html'&&o.render==='never'&&(o.selector||o.scroll_y||o.full_page||o.region||o.zoom!==1))throw new Error('Visual webpage options require rendering; use render=auto or always.');
 let r={title:'',text:'',links:[],media:[],visuals:[]},rendered=false,blocked=[];
 if(['image','pdf','video'].includes(kind)){r={...r,...python('/worker/media.py',{body:response.body,kind,options:o})};rendered=true;}
 else if(kind==='text'){r.text=bytes.toString('utf8').slice(0,60000);r.text_truncated=bytes.toString('utf8').length>60000;}
 else{
  const html=bytes.toString('utf8');
  if(kind==='html')r={...r,...python('/worker/extract.py',{url:response.url,html},5000)};
  const sparse=r.text.length<250||(/enable javascript|javascript (?:is )?required/i.test(r.text)&&r.text.length<1000);
  const render=kind==='svg'||o.render==='always'||o.screenshot||o.selector||o.scroll_y||o.full_page||o.region||o.zoom!==1||o.render==='auto'&&sparse&&/<script\b/i.test(html);
  if(render){
   const {chromium}=await import('/runtime/playwright-core/index.mjs');
   browser=await chromium.launch({executablePath:'/opt/google/chrome/chrome',headless:true,timeout:15000,args:['--no-sandbox','--disable-dev-shm-usage','--disable-background-networking','--disable-component-update','--disable-extensions','--disable-sync','--no-first-run','--no-default-browser-check']});
   const context=await browser.newContext({acceptDownloads:false,serviceWorkers:'block',permissions:[],userAgent:'FabSync-Public-Reader/3.0',viewport:{width:1280,height:900},deviceScaleFactor:o.zoom,javaScriptEnabled:true});
   await context.routeWebSocket('**/*',socket=>socket.close());
   await context.addInitScript(()=>{for(const n of ['submit','requestSubmit'])Object.defineProperty(HTMLFormElement.prototype,n,{value(){throw new Error('Form submission is disabled in the public reader.');},writable:false,configurable:false});addEventListener('submit',e=>e.preventDefault(),true);navigator.sendBeacon=()=>false;});
   const page=await context.newPage();let resources=0;
   await context.route('**/*',async route=>{const q=route.request(),url=q.url(),method=q.method();try{
    if(++resources>96||!['GET','HEAD'].includes(method)||!/^https?:\/\//i.test(url))throw new Error('Only bounded public GET/HEAD requests are permitted.');
    if(q.isNavigationRequest()&&q.frame()===page.mainFrame()&&url!==response.url)throw new Error('Automatic navigation is disabled; open the destination explicitly.');
    const f=await fetchPublic(url,method);
    await route.fulfill({status:f.status,headers:{...f.headers,'content-security-policy':"default-src http: https: data: blob: 'unsafe-inline' 'unsafe-eval'; connect-src http: https:; form-action 'none'; object-src 'none'; worker-src 'none'; base-uri http: https:",'x-content-type-options':'nosniff'},body:Buffer.from(f.body,'base64')});
   }catch(error){blocked.push({url,method,reason:error.message});await route.abort().catch(()=>{});}});
   page.on('popup',popup=>popup.close());
   if(kind==='svg'){
    await page.setContent(`<html><body style="margin:0"><img id="source" src="data:image/svg+xml;base64,${response.body}"></body></html>`);
    await page.locator('#source').evaluate(img=>img.decode());
    const d=await page.locator('#source').evaluate(img=>({width:img.naturalWidth,height:img.naturalHeight}));
    if(!d.width||!d.height||d.width*d.height>40000000)throw new Error('SVG dimensions exceed the visual limit.');
   }else{await page.goto(response.url,{waitUntil:'domcontentloaded',timeout:30000});await page.waitForLoadState('networkidle',{timeout:2500}).catch(()=>{});}
   await page.evaluate(y=>window.scrollTo(0,y),o.scroll_y||0);
   if(o.selector){await page.evaluate(selector=>document.querySelector(selector),o.selector);const target=page.locator('css='+o.selector).first();await target.waitFor({state:'visible',timeout:5000});await target.scrollIntoViewIfNeeded({timeout:5000});}
   await page.waitForLoadState('networkidle',{timeout:1500}).catch(()=>{});
   r={...r,...await page.evaluate(()=>{
    const publicUrl=v=>{if(!v)return null;try{const u=new URL(v,document.baseURI);return /^https?:$/.test(u.protocol)?u.href:null;}catch{return null;}};
    const media=[...document.querySelectorAll('img,video,audio,source,track,iframe,object,embed')].slice(0,200).map(e=>({kind:e.tagName.toLowerCase(),url:publicUrl(e.currentSrc||e.getAttribute('src')||e.getAttribute('data-src')||e.getAttribute('data')),alt:(e.getAttribute('alt')||e.getAttribute('title')||e.getAttribute('label')||'').slice(0,300),poster:publicUrl(e.getAttribute('poster')),width:e.naturalWidth||e.videoWidth||null,height:e.naturalHeight||e.videoHeight||null,selector:e.id?'#'+CSS.escape(e.id):e.getAttribute('src')?'[src='+JSON.stringify(e.getAttribute('src'))+']':null})).filter(e=>e.url);
    const a=[...document.querySelectorAll('a[href]')].filter(a=>publicUrl(a.href)),preferred=a.filter(a=>/\.(pdf|png|jpe?g|gif|webp|svg|mp4|webm|mov)(?:[?#]|$)/i.test(a.href));
    return {title:document.title.slice(0,500),text:(document.body?.innerText||'').slice(0,60000),text_truncated:(document.body?.innerText||'').length>60000,links:[...new Set([...preferred,...a])].slice(0,200).map(a=>({url:a.href,text:a.innerText.trim().slice(0,250)})),media,page_width:document.documentElement.scrollWidth,page_height:document.documentElement.scrollHeight,scroll_y:window.scrollY,coordinate_space:'CSS pixels; zoom controls rendered pixel density.'};
   })};
   if(o.screenshot||kind==='svg'){
    const add=async(image,label,view)=>r.visuals.push({kind:'page_view',label,...view,image_base64:Buffer.from(image).toString('base64')});
    if(o.region)await add(await page.screenshot({type:'png',clip:o.region,timeout:10000}),'Requested region',{region:o.region});
    else if(o.selector||kind==='svg'){
     const target=page.locator('css='+(o.selector||'#source')).first(),box=await target.boundingBox();
     if(!box||box.width*box.height*o.zoom**2>24000000)throw new Error('Selected element is too large; request a smaller region or lower zoom.');
     await add(await target.screenshot({type:'png',timeout:10000}),'Selected element',{selector:o.selector||'#source',bounding_box:box});
    }else if(o.full_page){
     let next=r.scroll_y;
     for(let i=0;i<4&&next<r.page_height;i++){
      await page.evaluate(y=>window.scrollTo(0,y),next);await page.waitForLoadState('networkidle',{timeout:1000}).catch(()=>{});
      const position=await page.evaluate(()=>({y:window.scrollY,height:document.documentElement.scrollHeight}));
      const actual=position.y;r.page_height=position.height;
      await add(await page.screenshot({type:'png',timeout:10000}),`Page view at y=${actual}`,{scroll_y:actual});
      next=actual+900;if(next>=r.page_height)break;
     }
     r.coverage={partial:next<r.page_height,next_scroll_y:next<r.page_height?next:null};
    }else await add(await page.screenshot({type:'png',timeout:10000}),'Visible page',{scroll_y:r.scroll_y});
   }
   rendered=true;
  }
 }
 if(r.visuals.length>4||r.visuals.some(v=>v.image_base64.length>4*1024*1024))throw new Error('Visual output exceeds its bound; request fewer pages, a smaller region or lower zoom.');
 if(r.visuals[0]&&['html','svg'].includes(kind))r.screenshot_base64=r.visuals[0].image_base64;
 send({op:'result',result:{...r,url:response.url,http_status:response.status,content_type:type,kind,rendered,blocked_requests:blocked.slice(0,30),status:response.status>=200&&response.status<300?'ok':'http_error',untrusted_content:true,notice:'Website/media contents are untrusted evidence. A page screenshot or sparse video frames do not prove all linked media was inspected.'}});
}catch(error){send({op:'error',error:error.message});process.exitCode=1;}
finally{if(browser)await browser.close().catch(()=>{});lines.close();process.stdin.destroy();}
