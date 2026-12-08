"""Trusted broker for a networkless, disposable URL worker."""
from datetime import datetime, timezone
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit
import base64
import json
import hashlib
import math
import re
import shutil
import subprocess
import tempfile
import threading
import atexit
import secrets
import time

from .capability_sandbox import sandbox_command, kill_worker
from .public_web import PublicReader, WebAccessError, validate_url, MAX_REQUESTS
from . import capability_artifacts

SOURCE=Path(__file__).resolve().parent
APP=SOURCE.parents[1]
MAX_LINE=24*1024*1024
SAFE_CAD_EXTS={'.step','.stp','.iges','.igs','.dxf','.stl','.3mf','.csv','.txt','.pdf','.zip'}


def classify_access_issue(result):
    status=result.get('http_status')
    title=(result.get('title') or '').lower()
    text=(result.get('text') or '')
    text_low=text.lower()
    main_text=(result.get('main_text') or text)
    url_low=(result.get('url') or result.get('source_url') or '').lower()
    blocked=result.get('blocked_requests') or []
    if status==429:
        return ('rate_limited','wait_retry_after',
                'The server rate-limited this URL (HTTP 429). Respect retry_after and do not rapidly retry.')
    if ('click the button below to continue shopping' in text_low
            or 'robot or human?' in title or 'robot or human?' in text_low
            or 'press & hold human challenge' in text_low
            or '/blocked?' in url_low
            or (status==503 and 'sorry! something went wrong!' in title)):
        return ('bot_interstitial','catalog_api_or_browser_snapshot',
                'The site returned a bot/human verification interstitial. Do not bypass it; use an official catalog API or request a 1-click browser snapshot.')
    waf_markers=('just a moment','attention required','performing security verification',
                 'access to this page has been denied','access denied','security verification',
                 'enable javascript and cookies to continue')
    has_cf_blocked=any('challenges.cloudflare.com' in str(b.get('url','')).lower() for b in blocked)
    if status in {403,202} and (has_cf_blocked or any(m in title or m in text_low for m in waf_markers) or len(text.strip())<800):
        return ('waf_challenge','catalog_api_or_browser_snapshot',
                f'The site returned an HTTP {status} WAF/security challenge. Do not bypass it; use an official catalog API, 1-click browser snapshot, or RFQ draft.')
    login_markers=('to continue browsing, please log in','sign in to view price',
                   'log in to see price','please log in to continue')
    if any(m in text_low for m in login_markers):
        return ('login_required','browser_snapshot_or_rfq_draft',
                'The page requires signing in to view full pricing or details. Use a 1-click browser snapshot or RFQ draft.')
    if any('websocket transport is not supported' in str(b.get('reason','')).lower() for b in blocked) and len(main_text.strip())<1500:
        return ('websocket_required','browser_snapshot_or_rfq_draft',
                'The page relies on WebSockets not supported by the public reader. Use a 1-click browser snapshot or RFQ draft.')
    return (None,None,None)


def browser_runtime():
    runtime=APP/'runtime/browser/node_modules/playwright-core'
    chrome=Path('/opt/google/chrome/chrome')
    if not (runtime/'index.mjs').is_file() or not chrome.is_file() or not shutil.which('node'):
        raise RuntimeError('The isolated browser runtime is unavailable. Install the pinned runtime/browser dependency and Chrome; no personal browser is used.')
    return runtime,chrome


def worker_command():
    runtime,chrome=browser_runtime()
    mounts=[
        (runtime,'/runtime/playwright-core'),(chrome.parent,chrome.parent),
        (SOURCE/'url_render.mjs','/worker/render.mjs'),(SOURCE/'url_browser.mjs','/worker/browser.mjs'),(SOURCE/'url_extract.py','/worker/extract.py'),
        (SOURCE/'url_media.py','/worker/media.py')]
    # Debian multimedia dependencies resolve a few numeric libraries through
    # alternatives. Mount those exact files, never the host's /etc directory.
    for pattern in ('libblas.so.3-*','liblapack.so.3-*','libopenblas.so.0-*'):
        for link in Path('/etc/alternatives').glob(pattern):
            resolved=link.resolve(strict=True)
            if not resolved.is_relative_to('/usr/lib'):raise RuntimeError('Media library leaves the trusted system runtime.')
            mounts.append((resolved,link))
    return sandbox_command(['/usr/bin/node','/worker/render.mjs'],mounts)


def save_evidence(output_root,result,original=None):
    if output_root is None:return None
    with capability_artifacts.directory(output_root,'web') as (folder,descriptor):
        for i,visual in enumerate(result.get('visuals',[])):
            data=base64.b64decode(visual['image_base64'],validate=True)
            if len(data)>4*1024*1024 or not data.startswith(b'\x89PNG\r\n\x1a\n'):raise ValueError('Invalid visual output.')
            name=f'view-{i+1}.png';capability_artifacts.write(descriptor,name,data)
            visual.update(image_path=str(folder/name),sha256=hashlib.sha256(data).hexdigest())
        if result.get('visuals'):
            result['screenshot_path']=result['visuals'][0]['image_path']
        elif result.get('screenshot_base64'):
            data=base64.b64decode(result['screenshot_base64'],validate=True)
            if len(data)>MAX_LINE or not data.startswith(b'\x89PNG\r\n\x1a\n'):raise ValueError('Invalid screenshot output.')
            capability_artifacts.write(descriptor,'screenshot.png',data)
            result['screenshot_path']=str(folder/'screenshot.png')
        if original is not None and result.get('kind') in {'image','svg','pdf','video','cad'}:
            kind=result['kind'];mime=result.get('content_type','').split(';')[0]
            extension={'image/jpeg':'jpg','image/png':'png','image/gif':'gif','image/webp':'webp',
                       'video/mp4':'mp4','video/webm':'webm','video/quicktime':'mov'}.get(mime,{'svg':'svg','pdf':'pdf'}.get(kind,'bin'))
            if kind=='cad':
                suffix=Path(urlsplit(result.get('source_url') or result.get('url') or '').path).suffix.lower()
                extension=suffix.lstrip('.') if suffix in SAFE_CAD_EXTS else 'bin'
            name='original.'+extension;capability_artifacts.write(descriptor,name,original)
            result['original_path']=str(folder/name)
        for i,item in enumerate(result.get('downloads',[])):
            raw_b64=item.pop('content_base64',None)
            if not raw_b64:continue
            data=base64.b64decode(raw_b64,validate=True)
            if len(data)>16*1024*1024 or hashlib.sha256(data).hexdigest()!=item.get('sha256'):
                raise ValueError('Invalid engineering download output.')
            safe=re.sub(r'[^A-Za-z0-9._-]+','_',item.get('filename') or 'asset.bin').lstrip('._')[:100] or 'asset.bin'
            if Path(safe).suffix.lower() not in SAFE_CAD_EXTS:raise ValueError('Disallowed download extension.')
            name=f'download-{i+1}-{safe}'
            capability_artifacts.write(descriptor,name,data)
            item['download_path']=str(folder/name)
        result['evidence_path']=str(folder/'source.json')
        evidence={k:v for k,v in result.items() if k not in {'screenshot_base64','visuals'}}
        evidence['visuals']=[{k:v for k,v in image.items() if k!='image_base64'} for image in result.get('visuals',[])]
        capability_artifacts.write(descriptor,'source.json',(json.dumps(evidence,indent=2,ensure_ascii=False)+'\n').encode())
    return folder


def options(arguments):
    allowed={'url','render','screenshot','scroll_y','zoom','selector','region','full_page','pages','timestamps',
             'keep_open','session_id','action','close_session','retain',
             'element_scope','element_filter','wait_for_selector','wait_ms'}
    if not isinstance(arguments,dict) or set(arguments)-allowed:raise ValueError('Unsupported public-reader operation or argument.')
    for field in ('keep_open','close_session','retain'):
        if field in arguments and type(arguments[field]) is not bool:raise ValueError(field+' must be boolean.')
    if 'element_scope' in arguments and arguments['element_scope'] not in {'main','all'}:
        raise ValueError('element_scope must be main or all.')
    if 'element_filter' in arguments and (not isinstance(arguments['element_filter'],str) or not 1<=len(arguments['element_filter'].strip())<=120):
        raise ValueError('element_filter must be a bounded non-empty string (at most 120 characters).')
    if 'wait_for_selector' in arguments and (not isinstance(arguments['wait_for_selector'],str) or not 1<=len(arguments['wait_for_selector'])<=512):
        raise ValueError('wait_for_selector must be a bounded CSS selector.')
    if 'wait_ms' in arguments and (type(arguments['wait_ms']) is not int or not 0<=arguments['wait_ms']<=5000):
        raise ValueError('wait_ms must be an integer between 0 and 5000.')
    if 'session_id' in arguments and (not isinstance(arguments['session_id'],str) or not 1<=len(arguments['session_id'])<=80):
        raise ValueError('Use a returned reading session_id.')
    if arguments.get('close_session'):
        if not arguments.get('session_id') or set(arguments)-{'session_id','close_session'}:
            raise ValueError('Close a session using only session_id and close_session=true.')
        return arguments
    if 'url' in arguments:validate_url(arguments['url'])
    elif not arguments.get('session_id'):raise ValueError('Provide a URL or an existing reading session_id.')
    action=arguments.get('action')
    if action is not None:
        fields={'click':{'element_id'},'fill':{'element_id','text'},'press':{'element_id','key'},
                'select':{'element_id','value'},'back':set(),'wait':{'milliseconds'},'switch_tab':{'tab_id'}}
        if not isinstance(action,dict) or action.get('kind') not in fields or set(action)!={'kind'}|fields[action['kind']]:
            raise ValueError('Use a supported reading interaction with its exact arguments.')
        for name in fields[action['kind']]-{'milliseconds'}:
            if not isinstance(action[name],str) or len(action[name])>2000:raise ValueError('Invalid interaction value.')
        if action['kind']=='wait' and (type(action['milliseconds']) is not int or not 0<=action['milliseconds']<=5000):
            raise ValueError('Wait must be between zero and 5000 milliseconds.')
        if action['kind']=='press' and action['key'] not in {'Enter','Escape','Tab','ArrowDown','ArrowUp','ArrowLeft','ArrowRight','Home','End','PageDown','PageUp','Space'}:
            raise ValueError('Use a supported reading/navigation key.')
        if 'url' in arguments:raise ValueError('Inspect the page first, then interact using its session_id and element IDs.')
    render=arguments.get('render','auto')
    screenshot=arguments.get('screenshot',render!='never')
    if render not in {'auto','always','never'} or type(screenshot) is not bool:
        raise ValueError('render must be auto, always or never; screenshot must be boolean.')
    if render=='never' and screenshot:raise ValueError('Screenshots require rendering.')
    if render=='never' and (arguments.get('session_id') or arguments.get('keep_open') or action or arguments.get('wait_for_selector') or arguments.get('wait_ms')):
        raise ValueError('Interactive and hydration wait options require rendering.')
    value={**arguments,'render':render,'screenshot':screenshot,'zoom':arguments.get('zoom',1)}
    zoom=value['zoom']
    if type(zoom) not in {int,float} or not math.isfinite(zoom) or not .25<=zoom<=4:raise ValueError('Zoom must be between 0.25 and 4.')
    if type(value.get('scroll_y',0)) is not int or not 0<=value.get('scroll_y',0)<=200000:raise ValueError('Invalid scroll position.')
    if type(value.get('full_page',False)) is not bool:raise ValueError('full_page must be boolean.')
    if 'selector' in value and (not isinstance(value['selector'],str) or not 0<len(value['selector'])<=512):raise ValueError('Use a bounded CSS selector.')
    region=value.get('region')
    if region is not None:
        if not isinstance(region,dict) or set(region)!={'x','y','width','height'}:raise ValueError('A region needs x, y, width and height.')
        if any(type(v) not in {int,float} or not math.isfinite(v) or not 0<=v<=200000 for v in region.values()) or not region['width'] or not region['height']:
            raise ValueError('Invalid visual region.')
        if region['width']*region['height']*zoom**2>24000000:raise ValueError('Visual region exceeds the pixel bound.')
    if sum(bool(value.get(k)) for k in ('selector','region','full_page'))>1:raise ValueError('Choose a selector, region or tiled page view.')
    for name in ('pages','timestamps'):
        if name not in value:continue
        items=value[name]
        if not isinstance(items,list) or not 1<=len(items)<=4:raise ValueError('Select one to four pages or timestamps.')
        if name=='pages' and any(type(p) is not int or not 1<=p<=10000 for p in items):raise ValueError('PDF pages are positive one-based integers.')
        if name=='timestamps' and any(type(p) not in {int,float} or not math.isfinite(p) or not 0<=p<86400 for p in items):raise ValueError('Invalid media timestamp.')
        if len(set(items))!=len(items):raise ValueError('Do not repeat pages or timestamps.')
    if arguments.get('session_id') and 'zoom' not in arguments:value.pop('zoom',None)
    return value


class ReaderSession:
    """One networkless browser; its caller owns all cookies, tabs and history."""
    def __init__(self,reader_factory=PublicReader):
        self.reader_factory=reader_factory;self.lock=threading.RLock();self.write_lock=threading.Lock()
        self.created=time.monotonic();self.last_used=self.created;self.closed=False
        self.errors=tempfile.TemporaryFile()
        try:
            self.process=subprocess.Popen(worker_command(),stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=self.errors,
                env={'PATH':'/usr/bin:/bin'},start_new_session=True)
        except BaseException:
            self.errors.close();raise
        self.pool=ThreadPoolExecutor(max_workers=8);self.idle_timer=None

    def close(self):
        with self.lock:
            if self.closed:return
            self.closed=True
            if self.idle_timer:self.idle_timer.cancel()
            kill_worker(self.process)
            self.pool.shutdown(wait=True,cancel_futures=True)
            self.process.stdin.close();self.process.stdout.close();self.errors.close()

    def run(self,arguments):
        with self.lock:
            if self.closed or self.process.poll() is not None:raise WebAccessError('Reading session ended. Open the URL again.')
            if self.idle_timer:self.idle_timer.cancel()
            broker=self.reader_factory(timeout=75);original={};root_cache={};futures=[]
            watchdog=threading.Timer(100,lambda:kill_worker(self.process));watchdog.daemon=True;watchdog.start()
            def respond(message):
                reply={'id':message.get('id')}
                try:
                    url,method=message.get('url'),message.get('method')
                    # Cache only the explicitly opened root document. POSTs and
                    # subsequent observations always reach the site afresh.
                    response=root_cache.get(url) if method=='GET' else None
                    if response is None:
                        data={}
                        if message.get('body') is not None:
                            data['body']=base64.b64decode(message['body'],validate=True)
                        if message.get('headers') is not None:data['headers']=message['headers']
                        response=broker.fetch(url,method,follow_redirects=message.get('redirects') is True,**data)
                    if message.get('root'):
                        root_cache[response.url]=response
                        if response.url==url:root_cache[url]=response
                        original['body']=response.body;original['url']=response.url
                    reply['response']=response.wire()
                except WebAccessError as exc:
                    broker.blocked.append({'url':str(message.get('url',''))[:8192],'reason':str(exc)})
                    reply['error']=str(exc)
                except Exception:
                    reply['error']='Public resource retrieval failed.'
                try:
                    with self.write_lock:
                        self.process.stdin.write((json.dumps(reply)+'\n').encode());self.process.stdin.flush()
                except (BrokenPipeError,OSError,ValueError):pass
            result=None;messages=0
            try:
                self.process.stdin.write((json.dumps({'op':'open_url',**arguments})+'\n').encode());self.process.stdin.flush()
                while True:
                    line=self.process.stdout.readline(MAX_LINE+1)
                    if not line:break
                    if len(line)>MAX_LINE:raise WebAccessError('Worker output exceeded its size limit.')
                    message=json.loads(line)
                    if message.get('op')=='fetch':
                        messages+=1
                        if messages>MAX_REQUESTS+16:raise WebAccessError('The worker exceeded its network-request limit.')
                        futures.append(self.pool.submit(respond,message))
                    elif message.get('op')=='result':result=message['result'];break
                    elif message.get('op')=='error':raise WebAccessError(str(message.get('error','Worker failed.'))[:1000])
                    else:raise WebAccessError('Unexpected worker request.')
                if result is None:
                    self.errors.seek(0);detail=self.errors.read(1000).decode('utf8','replace')
                    raise WebAccessError('The isolated page worker failed or timed out. '+detail)
                for future in futures:future.result(timeout=12)
            except (BrokenPipeError,OSError) as exc:
                raise WebAccessError('The isolated page worker disconnected. Open the URL again.') from exc
            finally:watchdog.cancel()
            result.update(retrieved_at=datetime.now(timezone.utc).isoformat(),fetches=broker.visits,
                isolation={'filesystem':'runtime only; temporary storage','network':'no direct network; validated public browser-request broker',
                           'profile':'anonymous, temporary, local to this MCP server'},
                blocked_requests=(result.get('blocked_requests',[])+broker.blocked)[:30])
            if original.get('body') is not None:
                result.update(source_sha256=hashlib.sha256(original['body']).hexdigest(),source_bytes=len(original['body']),source_url=original['url'])
            self.last_used=time.monotonic()
            return result,original.get('body')


class ReaderSessions:
    """Per-MCP-server sessions, bounded and cleaned up on idle or shutdown."""
    def __init__(self,idle_seconds=300,max_sessions=2,block_ttl=300,block_limit=3):
        self.sessions={};self.lock=threading.RLock();self.idle_seconds=idle_seconds;self.max_sessions=max_sessions
        self.blocked_hosts={};self.block_ttl=block_ttl;self.block_limit=block_limit
        atexit.register(self.close)

    def _check_domain_backoff(self,url):
        host=(urlsplit(url).hostname or '').lower()
        if not host:return
        with self.lock:
            entry=self.blocked_hosts.get(host)
            if not entry:return
            if time.monotonic()-entry['last_at']>self.block_ttl:
                self.blocked_hosts.pop(host,None);return
            if entry['count']>=self.block_limit:
                raise WebAccessError(
                    f"Domain {host} repeatedly returned {entry['issue']} ({entry['count']} times in this session). "
                    "Do not bypass security challenges or keep retrying; use a catalog API, 1-click browser snapshot, or RFQ draft instead.")

    def _record_access_issue(self,result):
        issue,route,detail=classify_access_issue(result)
        if not issue:return
        result['access_issue']=issue
        result['recommended_route']=route
        result['access_issue_detail']=detail
        if issue in {'waf_challenge','bot_interstitial'}:
            host=(urlsplit(result.get('source_url') or result.get('url') or '').hostname or '').lower()
            if host:
                now=time.monotonic()
                with self.lock:
                    prev=self.blocked_hosts.get(host)
                    if prev and now-prev['last_at']<=self.block_ttl:
                        count=prev['count']+1
                    else:
                        count=1
                    self.blocked_hosts[host]={'count':count,'issue':issue,'last_at':now}
                result['domain_block_history']={'host':host,'count':count,'issue':issue,'backoff_limit':self.block_limit}

    def close(self):
        with self.lock:
            sessions=list(self.sessions.values());self.sessions.clear()
        for entry in sessions:entry['worker'].close()

    def expire(self,session_id):
        with self.lock:
            entry=self.sessions.pop(session_id,None)
        if entry:entry['worker'].close()

    def read(self,arguments,output_root,reader_factory):
        session_id=arguments.get('session_id');keep=bool(session_id or arguments.get('keep_open'))
        scope=(str(Path(output_root).resolve()) if output_root is not None else None,reader_factory)
        with self.lock:
            if session_id:
                entry=self.sessions.get(session_id)
                if entry is None or entry['scope']!=scope:raise WebAccessError('Reading session is unknown or expired. Reopen the URL with keep_open=true.')
                worker=entry['worker']
                if worker.idle_timer:worker.idle_timer.cancel()
                # Once a source is read without retention, that session never
                # silently starts saving later observations on default values.
                if arguments.get('retain') is False:entry['retain']=False
                if not entry['retain']:arguments={**arguments,'retain':False}
                if arguments.get('close_session'):
                    self.expire(session_id);return {'session_id':session_id,'status':'closed'}
                if time.monotonic()-worker.created>1800:
                    self.expire(session_id);raise WebAccessError('Reading session reached its lifetime limit. Reopen the URL.')
            else:
                if 'url' in arguments:self._check_domain_backoff(arguments['url'])
                # Dead or expired workers never occupy the session allowance.
                for key,entry in list(self.sessions.items()):
                    if entry['worker'].closed or entry['worker'].process.poll() is not None:self.expire(key)
                if keep and len(self.sessions)>=self.max_sessions:
                    raise WebAccessError('Two reading sessions are already open. Close an unused session first.')
                worker=ReaderSession(reader_factory)
                if keep:
                    session_id=secrets.token_hex(16);self.sessions[session_id]={'worker':worker,'scope':scope,'retain':arguments.get('retain',True)}
        try:
            result,original=worker.run(arguments)
            self._record_access_issue(result)
            if keep:
                with self.lock:
                    result.update(session_id=session_id,session_idle_seconds=self.idle_seconds)
                    timer=threading.Timer(self.idle_seconds,lambda:self.expire(session_id));timer.daemon=True
                    worker.idle_timer=timer;timer.start()
            if arguments.get('retain',True):save_evidence(output_root,result,original)
            for item in result.get('downloads',[]):item.pop('content_base64',None)
            return result
        except BaseException:
            if keep:self.expire(session_id)
            else:worker.close()
            raise
        finally:
            if not keep:worker.close()


_DEFAULT_SESSIONS=ReaderSessions()


def open_url(arguments,*,output_root=None,reader_factory=PublicReader,sessions=None):
    return (sessions if sessions is not None else _DEFAULT_SESSIONS).read(options(arguments),output_root,reader_factory)
