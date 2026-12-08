"""Trusted broker for a networkless, disposable URL worker."""
from datetime import datetime, timezone
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import base64
import json
import shutil
import subprocess
import tempfile
import threading

from .capability_sandbox import sandbox_command, kill_worker
from .public_web import PublicReader, WebAccessError, validate_url
from . import capability_artifacts

SOURCE=Path(__file__).resolve().parent
APP=SOURCE.parents[1]
MAX_LINE=4*1024*1024


def browser_runtime():
    runtime=APP/'runtime/browser/node_modules/playwright-core'
    chrome=Path('/opt/google/chrome/chrome')
    if not (runtime/'index.mjs').is_file() or not chrome.is_file() or not shutil.which('node'):
        raise RuntimeError('The isolated browser runtime is unavailable. Install the pinned runtime/browser dependency and Chrome; no personal browser is used.')
    return runtime,chrome


def worker_command():
    runtime,chrome=browser_runtime()
    return sandbox_command(['/usr/bin/node','/worker/render.mjs'],[
        (runtime,'/runtime/playwright-core'),(chrome.parent,chrome.parent),
        (SOURCE/'url_render.mjs','/worker/render.mjs'),(SOURCE/'url_extract.py','/worker/extract.py')])


def save_evidence(output_root,result):
    if output_root is None:return None
    with capability_artifacts.directory(output_root,'web') as (folder,descriptor):
        if result.get('screenshot_base64'):
            data=base64.b64decode(result['screenshot_base64'],validate=True)
            if len(data)>MAX_LINE or not data.startswith(b'\x89PNG\r\n\x1a\n'):raise ValueError('Invalid screenshot output.')
            capability_artifacts.write(descriptor,'screenshot.png',data)
            result['screenshot_path']=str(folder/'screenshot.png')
        result['evidence_path']=str(folder/'source.json')
        evidence={k:v for k,v in result.items() if k!='screenshot_base64'}
        capability_artifacts.write(descriptor,'source.json',(json.dumps(evidence,indent=2,ensure_ascii=False)+'\n').encode())
    return folder


def open_url(arguments,*,output_root=None,reader_factory=PublicReader):
    if not isinstance(arguments,dict) or set(arguments)-{'url','render','screenshot'}:
        raise ValueError('open_url accepts only url, render and screenshot.')
    url=arguments.get('url');validate_url(url)
    render=arguments.get('render','auto');screenshot=arguments.get('screenshot',False)
    if render not in {'auto','always','never'} or type(screenshot) is not bool:
        raise ValueError('render must be auto, always or never; screenshot must be boolean.')
    if render=='never' and screenshot:raise ValueError('Screenshots require rendering.')
    broker=reader_factory(timeout=40)
    with tempfile.TemporaryFile() as errors:
        process=subprocess.Popen(worker_command(),stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=errors,
            env={'PATH':'/usr/bin:/bin'},start_new_session=True)
        watchdog=threading.Timer(45,lambda:kill_worker(process));watchdog.daemon=True;watchdog.start()
        pool=ThreadPoolExecutor(max_workers=8)
        write_lock=threading.Lock()
        def respond(message):
            reply={'id':message.get('id')}
            try:
                response=broker.fetch(message.get('url'),message.get('method'),follow_redirects=message.get('redirects') is True)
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
            process.stdin.write((json.dumps({'op':'open_url','url':url,'render':render,'screenshot':screenshot})+'\n').encode());process.stdin.flush()
            while True:
                line=process.stdout.readline(MAX_LINE+1)
                if not line:break
                if len(line)>MAX_LINE:raise WebAccessError('Worker output exceeded its size limit.')
                message=json.loads(line)
                if message.get('op')=='fetch':
                    messages+=1
                    if messages>64:raise WebAccessError('The worker exceeded its network-request limit.')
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
    save_evidence(output_root,result)
    return result
