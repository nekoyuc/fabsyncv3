"""Trusted broker for a networkless, disposable URL worker."""
from datetime import datetime, timezone
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import base64
import json
import hashlib
import math
import shutil
import subprocess
import tempfile
import threading

from .capability_sandbox import sandbox_command, kill_worker
from .public_web import PublicReader, WebAccessError, validate_url
from . import capability_artifacts

SOURCE=Path(__file__).resolve().parent
APP=SOURCE.parents[1]
MAX_LINE=24*1024*1024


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
        (SOURCE/'url_render.mjs','/worker/render.mjs'),(SOURCE/'url_extract.py','/worker/extract.py'),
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
        if original is not None and result.get('kind') in {'image','svg','pdf','video'}:
            kind=result['kind'];mime=result.get('content_type','').split(';')[0]
            extension={'image/jpeg':'jpg','image/png':'png','image/gif':'gif','image/webp':'webp',
                       'video/mp4':'mp4','video/webm':'webm','video/quicktime':'mov'}.get(mime,{'svg':'svg','pdf':'pdf'}.get(kind,'bin'))
            name='original.'+extension;capability_artifacts.write(descriptor,name,original)
            result['original_path']=str(folder/name)
        result['evidence_path']=str(folder/'source.json')
        evidence={k:v for k,v in result.items() if k not in {'screenshot_base64','visuals'}}
        evidence['visuals']=[{k:v for k,v in image.items() if k!='image_base64'} for image in result.get('visuals',[])]
        capability_artifacts.write(descriptor,'source.json',(json.dumps(evidence,indent=2,ensure_ascii=False)+'\n').encode())
    return folder


def options(arguments):
    allowed={'url','render','screenshot','scroll_y','zoom','selector','region','full_page','pages','timestamps'}
    if not isinstance(arguments,dict) or set(arguments)-allowed:raise ValueError('Unsupported public-reader operation or argument.')
    validate_url(arguments.get('url'))
    render=arguments.get('render','auto')
    screenshot=arguments.get('screenshot',render!='never')
    if render not in {'auto','always','never'} or type(screenshot) is not bool:
        raise ValueError('render must be auto, always or never; screenshot must be boolean.')
    if render=='never' and screenshot:raise ValueError('Screenshots require rendering.')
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
    return value


def open_url(arguments,*,output_root=None,reader_factory=PublicReader):
    arguments=options(arguments);url=arguments['url']
    broker=reader_factory(timeout=75);original={};cache={}
    with tempfile.TemporaryFile() as errors:
        process=subprocess.Popen(worker_command(),stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=errors,
            env={'PATH':'/usr/bin:/bin'},start_new_session=True)
        watchdog=threading.Timer(100,lambda:kill_worker(process));watchdog.daemon=True;watchdog.start()
        pool=ThreadPoolExecutor(max_workers=8)
        write_lock=threading.Lock()
        def respond(message):
            reply={'id':message.get('id')}
            try:
                key=(message.get('url'),message.get('method'))
                response=cache.get(key)
                if response is None:
                    response=broker.fetch(message.get('url'),message.get('method'),follow_redirects=message.get('redirects') is True)
                    cache[key]=response
                    # Render the same root bytes that were hashed, including
                    # when the requested URL redirected to a different URL.
                    cache[(response.url,message.get('method'))]=response
                if message.get('id')==1:original['body']=response.body
                reply['response']=response.wire()
            except WebAccessError as exc:
                broker.blocked.append({'url':str(message.get('url',''))[:8192],'reason':str(exc)})
                reply['error']=str(exc)
            except Exception:
                reply['error']='Public resource retrieval failed.'
            try:
                with write_lock:
                    process.stdin.write((json.dumps(reply)+'\n').encode());process.stdin.flush()
            except (BrokenPipeError,OSError,ValueError):pass
        result=None;messages=0
        try:
            process.stdin.write((json.dumps({'op':'open_url',**arguments})+'\n').encode());process.stdin.flush()
            while True:
                line=process.stdout.readline(MAX_LINE+1)
                if not line:break
                if len(line)>MAX_LINE:raise WebAccessError('Worker output exceeded its size limit.')
                message=json.loads(line)
                if message.get('op')=='fetch':
                    messages+=1
                    if messages>128:raise WebAccessError('The worker exceeded its network-request limit.')
                    pool.submit(respond,message)
                elif message.get('op')=='result':result=message['result'];break
                elif message.get('op')=='error':raise WebAccessError(str(message.get('error','Worker failed.'))[:1000])
                else:raise WebAccessError('Unexpected worker request.')
            if result is None:
                errors.seek(0);detail=errors.read(1000).decode('utf8','replace')
                raise WebAccessError('The isolated page worker failed or timed out. '+detail)
            process.wait(timeout=5)
            if process.returncode:raise WebAccessError('The isolated page worker exited unsuccessfully.')
        finally:
            watchdog.cancel();kill_worker(process)
            pool.shutdown(wait=True,cancel_futures=True)
            process.stdin.close();process.stdout.close()
    result.update(retrieved_at=datetime.now(timezone.utc).isoformat(),fetches=broker.visits,
        isolation={'filesystem':'runtime only; temporary storage','network':'no direct network; public GET/HEAD broker'},
        blocked_requests=(result.get('blocked_requests',[])+broker.blocked)[:30])
    if original.get('body') is not None:result.update(source_sha256=hashlib.sha256(original['body']).hexdigest(),source_bytes=len(original['body']))
    save_evidence(output_root,result,original.get('body'))
    return result
