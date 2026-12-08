"""Dependency-free loopback HTTP API and static UI."""
from __future__ import annotations

import argparse
import fcntl
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
import math
import os
import re
from pathlib import Path
import secrets
import shutil
import threading
from urllib.parse import parse_qs, unquote, urlsplit, quote

from .agents import AgentRuntime, CodexProvider, DEFAULT_MAX_AGENT_SESSIONS
from .context import DEFAULT_CONTEXT_MAX_CHARS, validate_budget
from .workspace import ARTIFACT_EXTENSIONS, Workspace, safe_file, text

STATIC = Path(__file__).with_name('static')
MAX_BODY = 128 * 1024


class WebServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address, workspace, runtime=None):
        self.workspace = workspace
        if not workspace.v3:raise ValueError('Start the dedicated FabSync v3 workspace; older project modes are not supported.')
        if runtime is None:
            from .v3_runtime import V3Runtime
            runtime=V3Runtime(workspace)
        self.runtime=runtime
        self.token = secrets.token_urlsafe(32)
        self.upload_slots = threading.BoundedSemaphore(2)
        super().__init__(address, Handler)


class Handler(BaseHTTPRequestHandler):
    server: WebServer

    def log_message(self, format, *args):
        # Avoid logging chat text, query strings and project paths.
        if args and str(args[1:2]) != "('200',)":
            super().log_message(format, *args)

    def _guard(self, write=False):
        port = self.server.server_address[1]
        allowed = {f'localhost:{port}', f'127.0.0.1:{port}'}
        host = self.headers.get('Host', '')
        if host not in allowed:
            raise PermissionError('Only the loopback workspace origin is allowed')
        origin = self.headers.get('Origin')
        if origin and origin != f'http://{host}':
            raise PermissionError('Cross-origin requests are not allowed')
        if self.headers.get('Sec-Fetch-Site') == 'cross-site':
            raise PermissionError('Cross-site requests are not allowed')
        if write and not secrets.compare_digest(self.headers.get('X-FabSync-Token', ''), self.server.token):
            raise PermissionError('Reload the workspace before making changes')

    def _send(self, status, body, content_type='application/json; charset=utf-8', *, artifact=False, attachment=None, native_pdf=False, inline_name=None, native_media=False, headers=None, body_length=None):
        if body_length is None and not isinstance(body, bytes):
            body = json.dumps(body, ensure_ascii=False, allow_nan=False).encode()
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(body) if body_length is None else body_length))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('Cross-Origin-Resource-Policy', 'same-origin')
        if native_media:
            csp = "default-src 'none'; media-src 'self'; frame-ancestors 'self'; base-uri 'none'; form-action 'none'"
        elif native_pdf:
            # Native PDF viewers cannot run in an HTML/CSP sandbox. Only the checked
            # application/pdf file response uses this policy; HTML stays sandboxed.
            csp = "frame-ancestors 'self'; base-uri 'none'; form-action 'none'"
        else:
            csp = "sandbox; default-src 'none'; img-src 'self' data:; style-src 'unsafe-inline'" if artifact else "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data: blob:; connect-src 'self' data: blob:; object-src 'none'; frame-src 'self'; base-uri 'none'; frame-ancestors 'self'; form-action 'self'"
        self.send_header('Content-Security-Policy', csp)
        for key,value in (headers or {}).items():self.send_header(key,value)
        if attachment:
            self.send_header('Content-Disposition', "attachment; filename=\"download\"; filename*=UTF-8''"+quote(attachment,safe=''))
        elif inline_name:
            self.send_header('Content-Disposition', "inline; filename*=UTF-8''"+quote(inline_name,safe=''))
        self.end_headers()
        if body_length is None:
            self.wfile.write(body)
        else:
            remaining=body_length
            while remaining:
                chunk=body.read(min(1024*1024,remaining))
                if not chunk:break
                self.wfile.write(chunk)
                remaining-=len(chunk)

    def _upload(self, slug, document_id=None):
        from .documents import MAX_UPLOAD, _filename, receive_upload, save, upload_limit_label
        if self.headers.get_content_type() != 'application/octet-stream':
            raise ValueError('Use application/octet-stream for file uploads')
        if self.headers.get('Transfer-Encoding'):
            raise ValueError('File uploads require Content-Length')
        length=int(self.headers.get('Content-Length','0'))
        if length > MAX_UPLOAD:
            self._send(413,{'error':f'Each file must be at most {upload_limit_label()}'});return
        if length <= 0:
            raise ValueError('Choose a nonempty file')
        raw=self.headers.get('X-FabSync-Upload','')
        if not raw or len(raw)>60000:
            raise ValueError('Upload details are missing or too large')
        data=json.loads(unquote(raw))
        if not isinstance(data,dict) or data.get('operation')!='upload' or 'content_base64' in data:
            raise ValueError('Expected file upload details')
        _filename(data.get('filename'))
        self.server.workspace.location(slug)
        if not self.server.upload_slots.acquire(blocking=False):
            self._send(429,{'error':'Two files are uploading. Wait for one to finish and retry.'});return
        previous_timeout=self.connection.gettimeout()
        try:
            self.connection.settimeout(120)  # Idle timeout, independent of total transfer time.
            with receive_upload(self.rfile,length) as uploaded:
                result=save(self.server.workspace,slug,data,document_id,uploaded=uploaded)
            self._send(201,result)
        finally:
            self.connection.settimeout(previous_timeout)
            self.server.upload_slots.release()

    def do_GET(self):
        self._route(False)

    def do_POST(self):
        self._route(True)

    def _route(self, write):
        try:
            self._guard(write)
            url = urlsplit(self.path)
            parts = [unquote(p) for p in url.path.strip('/').split('/')]
            if write and parts[:2]==['api','projects'] and (
                    len(parts)==5 and parts[3:]==['documents','upload'] or
                    len(parts)==6 and parts[3]=='documents' and parts[5]=='upload'):
                self._upload(parts[2],parts[4] if len(parts)==6 else None)
                return
            data = None
            if write:
                if self.headers.get_content_type() != 'application/json':
                    raise ValueError('Use application/json')
                length = int(self.headers.get('Content-Length', '0'))
                from .documents import MAX_DOCUMENT_BODY
                from .discussion_files import MAX_ATTACHMENT_BODY
                from .design import MAX_METHOD_PUBLICATION_BODY
                document_write = len(parts)>=4 and parts[:2]==['api','projects'] and parts[3]=='documents'
                method_publication = len(parts)==6 and parts[:2]==['api','projects'] and parts[3]=='methods' and parts[5]=='publication'
                discussion_message = len(parts)==6 and parts[:2]==['api','projects'] and parts[3]=='discussions' and parts[5]=='messages'
                limit = (MAX_DOCUMENT_BODY if document_write else MAX_METHOD_PUBLICATION_BODY if method_publication
                         else MAX_ATTACHMENT_BODY if discussion_message else MAX_BODY)
                if length <= 0 or length > limit:
                    raise ValueError('Request body is missing or too large')
                data = json.loads(self.rfile.read(length))
                if not isinstance(data, dict):
                    raise ValueError('Expected a JSON object')
            w = self.server.workspace
            if w.v3 and (parts[:2]==['api','learnings'] or (len(parts)>3 and parts[:2]==['api','projects'] and parts[3] in {'methods','method-revisions'})):
                raise ValueError('The old Learning/Methods workflow is retired. Use native Knowledge and physical-content review.')
            if parts == ['api', 'bootstrap'] and not write:
                from .documents import MAX_UPLOAD, upload_limit_label
                from .discussion_files import MAX_ATTACHMENTS, MAX_ATTACHMENT_BYTES
                self._send(200, {'token': self.server.token, 'projects': w.projects(),
                                 'uploads':{'max_file_bytes':MAX_UPLOAD,'max_files':20,'limit_label':upload_limit_label(),'streaming':True},
                                 'discussion_uploads':{'max_files':MAX_ATTACHMENTS,'max_bytes':MAX_ATTACHMENT_BYTES},
                                 'agent_available': bool(shutil.which(getattr(self.server.runtime.provider, 'binary', 'codex'))),
                                 'mode': 'local', 'max_agent_sessions': self.server.runtime.max_sessions,
                                 'max_project_agent_sessions':self.server.runtime.max_project_sessions,
                                 'model_turn_limit_seconds':getattr(self.server.runtime.provider,'timeout',10800),
                                 'max_account_effort_seconds':getattr(self.server.runtime.provider,'max_account_effort_seconds',86400),
                                 'version':3,'execution_model':'outcomes','ownership_model':'outcome_owners',
                                 'workshop_reply_intake':w.v3,
                                 'workshop_message_intake':w.v3,
                                 'features': {'stage_1': w.v3, 'result_evaluation': w.v3, 'reading_documents': w.v3, 'autonomous_effort': w.v3, 'project_intake': w.v3, 'workshop_mcp': w.v3, 'runtime_custody_evidence': w.v3, 'precise_session_wait_dependencies': w.v3, 'separate_account_turn_limits': w.v3, 'guide_message_queue': True, 'discussion_channel': True, 'discussion_agent_slots': self.server.runtime.discussion.limit, 'verified_administrative_actions': False, 'recoverable_runtime_contention': w.v3, 'booth6_owner_submission': False, 'booth6_platform_handoffs': False, 'bounded_effort_revisions': w.v3, 'work_based_effort_estimates': w.v3, 'delegation_portfolios': w.v3, 'precise_dependencies': w.v3, 'owner_acceptance': w.v3, 'exact_handoff_dispositions': w.v3, 'delivery_metrics': w.v3, 'single_current_project_map': True, 'map_terminal_states': True, 'owner_communication_contract': w.v3, 'external_owner_receipts': False, 'project_maps': True, 'guide_map_slot': True, 'focused_owner_context': w.v3, 'canonical_requirement_reviews': w.v3, 'scoped_artifact_supersession': True, 'stable_outcome_boundaries': w.v3, 'owner_workflows': w.v3, 'assigner_goal_reviews': w.v3, 'sketchbook': True, 'method_workshop': not w.v3, 'method_revisions': not w.v3, 'human_learning': not w.v3, 'native_knowledge':w.v3, 'coordination_actions': True, 'project_framework': True, 'framework_proposal_versions': True, 'requirement_reviews': True, 'design_learning': True, 'owner_continuation': True, 'artifact_collections': True, 'project_documents': True, 'external_records': True}})
            elif parts[:3]==['api','knowledge','v3']:
                if not w.v3:raise ValueError('Native knowledge requires v3.')
                from .knowledge import KnowledgeLibrary
                from fab_sync.project_registry import read_json
                library=KnowledgeLibrary(w.root)
                if len(parts)==4 and parts[3]=='records':
                    if write:
                        if set(data)-{'request_id','project_slug','value'} or not {'request_id','value'}<=set(data):raise ValueError('Supply a native record and submission ID.')
                        slug=data.get('project_slug');source=w.snapshot(slug) if slug else None
                        manifest=read_json(w.location(slug)/'.fabsync-project.json',{}) if slug else {}
                        origin={'actor':'Human','project_slug':slug,'project_id':manifest.get('project_id'),'task_id':None,'outcome_key':None,'app_version':'3'}
                        receipt=library.apply('knowledge_update',data['value'],origin,'human:'+text(data['request_id'],'Submission ID',120),state=source,project=w.location(slug) if slug else None)
                        self._send(201,receipt)
                    else:
                        q=parse_qs(url.query)
                        conditions=json.loads(q.get('conditions',['[]'])[0])
                        self._send(200,{'records':library.search(q.get('q',[''])[0],conditions,limit=20,include_retired=q.get('retired')==['1'],subject=q.get('subject',[''])[0]),
                            'format':'fabsync-knowledge-v3-1','legacy_imported':False})
                elif len(parts)==5 and parts[3]=='records' and not write:
                    version=parse_qs(url.query).get('version',[None])[0]
                    self._send(200,library.get(parts[4],int(version) if version else None))
                elif len(parts)==6 and parts[3]=='records' and parts[5]=='review' and write:
                    self._send(200,library.review(parts[4],data))
                elif len(parts)==6 and parts[3]=='evidence' and not write:
                    p=library.evidence_file(parts[4],parts[5])
                    mime=mimetypes.guess_type(p.name)[0] or 'application/octet-stream'
                    if p.suffix.lower() in {'.py','.sh','.js','.json','.jsonl','.log','.txt','.md','.csv'}:mime='text/plain; charset=utf-8'
                    self._send(200,p.read_bytes(),mime,artifact=True)
                else:raise FileNotFoundError('Knowledge route not found.')
            elif parts == ['api', 'resources'] and not write:
                self._send(200, w.resources())
            elif parts[:2] == ['api', 'learnings']:
                from .learning import LearningLibrary
                library = LearningLibrary(w.root)
                if len(parts) == 2:
                    self._send(201 if write else 200, library.create(data) if write else library.list())
                elif parts[2:] == ['sources'] and not write:
                    self._send(200, library.sources())
                elif len(parts) == 3:
                    self._send(200, library.act(parts[2], data) if write else library.get(parts[2]))
                elif len(parts) == 4 and parts[3] == 'replay' and not write:
                    latest = library.get(parts[2])['latest']
                    if not latest:
                        raise FileNotFoundError('No completed learning to replay')
                    self._send(200, latest)
                elif len(parts) == 5 and parts[3] == 'evidence' and not write:
                    path = library.evidence(parts[2], int(parts[4]),
                                            replay=parse_qs(url.query).get('replay') == ['1'])
                    if path.suffix.lower() not in ARTIFACT_EXTENSIONS | {'.log', '.jsonl'} or path.stat().st_size > 80_000_000:
                        raise ValueError('Evidence is unsupported or exceeds the 80 MB preview limit')
                    mime = mimetypes.guess_type(path.name)[0] or 'application/octet-stream'
                    if path.suffix.lower() in {'.json', '.md', '.txt', '.log', '.jsonl', '.py', '.sh', '.js', '.csv'}:
                        mime = 'text/plain; charset=utf-8'
                    self._send(200, path.read_bytes(), mime, artifact=True)
                else:
                    raise FileNotFoundError('Learning route not found')
            elif len(parts) == 3 and parts[:2] == ['api', 'skills'] and not write:
                self._send(200, w.skills.get(parts[2]))
            elif len(parts) == 4 and parts[:2] == ['api', 'skills'] and parts[3] == 'guidance' and write:
                self._send(200, w.skills.save(parts[2], data))
            elif parts == ['api', 'knowledge'] and not write:
                relative = parse_qs(url.query).get('path', [''])[0]
                path = safe_file(w.root / 'knowledge', relative)
                if path.suffix not in {'.md', '.json', '.txt'} or path.stat().st_size > 2_000_000:
                    raise ValueError('This knowledge record cannot be previewed')
                self._send(200, {'body': path.read_text(errors='replace'), 'path': relative})
            elif parts == ['api', 'projects'] and write:
                slug = text(data.get('slug'), 'Project name', 80)
                self._send(201, w.create(slug, data.get('brief')))
            elif len(parts) >= 3 and parts[:2] == ['api', 'projects']:
                slug = parts[2]
                if w.v3 and write and w.snapshot(slug).get('is_example'):
                    reading=parts[3:] in (['readings'],['project-maps']) or parts[3:]==['chat'] and data.get('channel')=='guide' or len(parts)>=4 and parts[3]=='discussions' and parts[5:]!=['reports','send']
                    cancel_guide=parts[3:]==['stop'] and any(j['id']==data.get('id') for j in w.snapshot(slug).get('guide_jobs',[]))
                    if not reading and not cancel_guide:raise ValueError('This frozen sample is read-only. Create a project to execute work or record client decisions.')
                if w.v3 and len(parts)>3 and parts[3] in {'platform','administrative-actions','owner-communications'}:
                    raise ValueError('Legacy project maintenance and external owner submission are outside the v3 Stage 1 capability surface.')
                if w.v3 and parts[3:]==['authority']:
                    if write:self._send(200,self.server.runtime.set_authority(slug,data))
                    else:self._send(200,w.snapshot(slug)['authority'])
                elif w.v3 and parts[3:]==['results'] and not write:
                    from .v3_results import listing
                    self._send(200,{'results':listing(w.snapshot(slug),w.location(slug))})
                elif w.v3 and parts[3:]==['result-feedback'] and write:
                    self._send(202,self.server.runtime.evaluate_result(slug,data))
                elif w.v3 and len(parts)>=4 and parts[3]=='discussions':
                    discussion=self.server.runtime.discussion
                    if len(parts)==4:
                        self._send(201 if write else 200,discussion.create(slug,data) if write else discussion.listing(slug))
                    elif len(parts)==5 and not write:
                        self._send(200,discussion.get(slug,parts[4]))
                    elif parts[5:]==['messages'] and write:
                        self._send(202,discussion.submit(slug,parts[4],data))
                    elif parts[5:]==['reports','draft'] and write:
                        self._send(202,discussion.submit(slug,parts[4],data,kind='report'))
                    elif parts[5:]==['reports','revise'] and write:
                        self._send(202,discussion.submit(slug,parts[4],data,kind='revision'))
                    elif parts[5:]==['reports','save'] and write:
                        self._send(200,discussion.save_report(slug,parts[4],data))
                    elif parts[5:]==['reports','send'] and write:
                        if w.snapshot(slug).get('is_example'):raise ValueError('This project is read-only; discussion cannot send instructions.')
                        self._send(202,discussion.send_report(slug,parts[4],data))
                    elif parts[5:]==['cancel'] and write:
                        self._send(200,discussion.cancel(slug,parts[4],data))
                    elif len(parts)==7 and parts[5]=='attachments' and not write:
                        attachment,body=discussion.download_attachment(slug,parts[4],parts[6])
                        self._send(200,body,attachment['mime'],artifact=True,attachment=attachment['filename'])
                    elif len(parts)==7 and parts[5]=='images' and not write:
                        query=parse_qs(url.query);body,mime=discussion.source(slug,parts[4],parts[6],query.get('source',[''])[0])
                        self._send(200,body,mime,artifact=True)
                    elif len(parts)==8 and parts[5]=='reports' and parts[7]=='html' and not write:
                        self._send(200,discussion.export(slug,parts[4],int(parts[6])),'text/html; charset=utf-8',artifact=True,
                            attachment='Discussion-report.html' if parse_qs(url.query).get('download') else None)
                    else:raise FileNotFoundError('Discussion operation not found.')
                elif w.v3 and parts[3:]==['readings']:
                    if write:
                        job=self.server.runtime.guide.submit(slug,data.get('question') or 'Explain the current project, its results, evidence and open questions with existing illustrations.',kind='reading_document',request_id=data.get('request_id'))
                        self._send(202,{'job':job})
                    else:
                        from .v3_reading import listing
                        self._send(200,{'documents':listing(w.snapshot(slug))})
                elif w.v3 and len(parts)==6 and parts[3]=='readings' and parts[5]=='html' and not write:
                    from .v3_reading import render
                    self._send(200,render(w.snapshot(slug,include_reading_data=True),parts[4]),'text/html; charset=utf-8',artifact=True,attachment='FabSync-reading-'+parts[4]+'.html' if parse_qs(url.query).get('download') else None)
                elif len(parts) == 3 and not write:
                    snapshot=w.snapshot(slug)
                    if w.v3:
                        from .v3_results import listing
                        snapshot['work_pool']=self.server.runtime.work_pool()
                        snapshot['result_views']=listing(snapshot,w.location(slug))
                    self._send(200,snapshot)
                elif w.v3 and slug == 'auto-photo-booth-9' and parts[3:] == ['booth9-requests'] and not write:
                    from .booth9_feed import response
                    self._send(200, response(w, slug, parse_qs(url.query, keep_blank_values=True, max_num_fields=4)))
                elif parts[3:]==['updates'] and not write:
                    query=parse_qs(url.query)
                    def integer(name, default):
                        try:return int(query.get(name,[default])[0])
                        except (ValueError,TypeError):raise ValueError('Invalid update cursor')
                    update=w.updates(slug,version=integer('version',-1),after_activity=max(0,integer('after_activity',0)))
                    update['work_pool']=self.server.runtime.work_pool()
                    self._send(200,update)
                elif parts[3:]==['catalog'] and not write:
                    self._send(200,w.catalog_cache.get(slug,force=parse_qs(url.query).get('force')==['1']))
                elif parts[3:]==['intake'] and not write:
                    if not w.v3:raise ValueError('Project intake requires v3.')
                    from .project_intake import status
                    self._send(200,status(w.snapshot(slug),self.server.runtime.work_pool()))
                elif parts[3:]==['intake','messages'] and write:
                    if not w.v3:raise ValueError('Project intake requires v3.')
                    self._send(202,self.server.runtime.intake_message(slug,data))
                elif parts[3:]==['intake','workshop-replies'] and write:
                    if not w.v3:raise ValueError('Workshop reply intake requires v3.')
                    from .project_intake import workshop_reply
                    self._send(202,workshop_reply(self.server.runtime,slug,data))
                elif parts[3:]==['intake','answers'] and write:
                    if not w.v3:raise ValueError('Project intake requires v3.')
                    if set(data)!={'submission_id','answers'}:raise ValueError('Supply only submission_id and authorized answers.')
                    from .project_intake import answers
                    answers(data['answers'])
                    self._send(202,self.server.runtime.answer_decisions(slug,data['answers'],data['submission_id'],preserve_control=True))
                elif parts[3:]==['runtime-observations'] and write:
                    if not w.v3:raise ValueError('Runtime observations require v3.')
                    self._send(200,self.server.runtime.record_runtime_observation(slug,data))
                elif parts[3:]==['administrative-actions'] and write:
                    if not w.v3:raise ValueError('Administrative actions require v3.')
                    from .administrative_actions import prepare
                    from .effort import account_maximum
                    with self.server.runtime.lock:
                        result=w.mutate(slug,lambda state:prepare(state,data,w.location(slug),allow_prior_approval=True,
                            maximum=account_maximum(self.server.runtime.provider)))
                    self._send(200,result)
                elif len(parts)==5 and parts[3]=='administrative-actions' and not write:
                    from .administrative_actions import read
                    self._send(200,read(w.snapshot(slug),parts[4]))
                elif len(parts)==6 and parts[3]=='administrative-actions' and parts[5]=='apply' and write:
                    if not w.v3:raise ValueError('Administrative actions require v3.')
                    self._send(200,self.server.runtime.apply_administrative_action(slug,parts[4],data))
                elif parts[3:]==['platform','effort-context']:
                    if not w.v3:raise ValueError('Context maintenance requires v3.')
                    from . import effort_context
                    with self.server.runtime.lock:
                        result=(w.mutate(slug,lambda state:effort_context.prepare(state,data,w.location(slug))) if write
                                else effort_context.preview(w.snapshot(slug),parse_qs(url.query).get('account_id',[''])[0]))
                    self._send(200,result)
                elif len(parts)==6 and parts[3:5]==['platform','effort-context'] and not write:
                    from .effort_context import read
                    self._send(200,read(w.snapshot(slug),parts[5]))
                elif len(parts)==7 and parts[3:5]==['platform','effort-context'] and parts[6]=='apply' and write:
                    if not w.v3:raise ValueError('Context maintenance requires v3.')
                    from . import effort_context
                    with self.server.runtime.lock:
                        result=w.mutate(slug,lambda state:effort_context.apply(state,parts[5],data,w.location(slug)))
                    self._send(200,result)
                elif parts[3:]==['platform','motion-work-grant']:
                    if not w.v3:raise ValueError('Platform maintenance requires v3.')
                    from . import motion_work_funding
                    with self.server.runtime.lock:
                        if write:
                            result=w.mutate(slug,lambda state:motion_work_funding.apply(
                                state,data,maximum=getattr(self.server.runtime.provider,'timeout',10800)))
                        else:
                            result=motion_work_funding.read(w.snapshot(slug))
                    self._send(200,result)
                elif parts[3:]==['platform','legacy-estimate'] and write:
                    if not w.v3:raise ValueError('Platform maintenance requires v3.')
                    from .platform_handoffs import reconcile_legacy_estimate
                    with self.server.runtime.lock:
                        result=w.mutate(slug,lambda state:reconcile_legacy_estimate(state,data,maximum=getattr(self.server.runtime.provider,'timeout',10800)))
                    self._send(200,result)
                elif parts[3:]==['platform','connector-route'] and not write:
                    if not w.v3:raise ValueError('Connector route requires v3.')
                    from .connector_submission import route
                    self._send(200,route(w.snapshot(slug),w.location(slug)))
                elif parts[3:]==['platform','connector'] and write:
                    if not w.v3:raise ValueError('Connector preparation requires v3.')
                    from .platform_handoffs import connector_request
                    if data.get('operation')=='submit':
                        from .connector_submission import request as submit_connector
                        result=submit_connector(self.server.runtime,slug,data)
                    else:
                        with self.server.runtime.lock:
                            result=connector_request(w.snapshot(slug),data,w.location(slug))
                    self._send(200,result)
                elif parts[3:]==['owner-communications']:
                    if not w.v3:raise ValueError('Owner communications require v3 execution.')
                    if write:self._send(200,self.server.runtime.external_owner_event(slug,data))
                    else:
                        from .communications import context
                        self._send(200,context(w.snapshot(slug)))
                elif parts[3:]==['project-maps']:
                    from .project_maps import listing
                    if write:
                        question=data.get('question') or 'Explain how this project fits together, what exists, what the evidence establishes, and what remains unresolved.'
                        job=self.server.runtime.guide.submit(slug,question,kind='project_map',request_id=data.get('request_id'))
                        self._send(202,{'job':job})
                    else:self._send(200,{'maps':listing(w.snapshot(slug))})
                elif len(parts)==5 and parts[3]=='project-maps' and not write:
                    from .project_maps import detail
                    self._send(200,detail(w.snapshot(slug),parts[4]))
                elif len(parts)==7 and parts[3]=='project-maps' and parts[5]=='preview' and not write:
                    from .project_maps import preview
                    path,body=preview(w.snapshot(slug),parts[4],parts[6],w.location(slug))
                    self._send(200,body,mimetypes.guess_type(path.name)[0] or 'application/octet-stream',artifact=True)
                elif len(parts) == 5 and parts[3] == 'file-references' and not write:
                    from .file_keys import resolve
                    self._send(200, resolve(w, slug, parts[4]))
                elif len(parts) == 6 and parts[3] == 'blender-models' and not write:
                    from ..blender_packages import BlenderPackages
                    owner,model=parts[4:]
                    if not re.fullmatch(r'[a-z0-9][a-z0-9_-]{0,79}',owner):
                        raise ValueError('Choose a saved outcome owner.')
                    service=BlenderPackages(w,slug,w.location(slug)/'artifacts/outcomes'/owner)
                    scene=service.get(model=model)['scene']
                    href=f'/api/projects/{slug}/file?path={quote(scene["path"],safe="")}&sha256={scene["sha256"]}'
                    self._send(302,{'target':scene['path']},headers={'Location':href})
                elif len(parts) == 4 and parts[3] == 'artifacts' and not write:
                    self._send(200, w.artifacts(slug))
                elif parts[3:]==['external-records'] and write:
                    from .external import save
                    self._send(200, save(w,slug,data))
                elif len(parts)==5 and parts[3]=='external-records' and not write:
                    self._send(200, w.snapshot(slug).get('external_records',{})[parts[4]])
                elif parts[3:]==['documents'] and write:
                    from .documents import save
                    self._send(201, save(w,slug,data))
                elif parts[3:]==['documents','notify'] and write:
                    self._send(202, {'job':self.server.runtime.notify_documents(slug,data)})
                elif parts[3:]==['documents','attach'] and write:
                    from .documents import attach_existing
                    self._send(200, attach_existing(w,slug,data))
                elif len(parts)==5 and parts[3]=='documents':
                    from .documents import save, detail
                    self._send(200, save(w,slug,data,parts[4]) if write else
                               detail(w,slug,parts[4],parse_qs(url.query).get('version',[None])[0]))
                elif len(parts) == 6 and parts[3] == 'methods' and parts[5] == 'publication':
                    self._send(200, w.method_publication(slug, parts[4], data if write else None,
                               candidate_id=parse_qs(url.query).get('candidate_id',[None])[0]))
                elif len(parts) == 5 and parts[3] == 'methods' and not write:
                    from .design import get_method
                    self._send(200, get_method(w.snapshot(slug), parts[4]))
                elif parts[3:] == ['method-revisions','retry'] and write:
                    w.deliver_method_revisions(slug)
                    self._send(200, {'ok':True})
                elif len(parts) == 4 and parts[3] == 'file' and not write:
                    query=parse_qs(url.query)
                    if query.get('document'):
                        from .documents import resolve
                        _, version=resolve(w.snapshot(slug),query['document'][0],query.get('version',[None])[0])
                        relative=version['path']
                    else:
                        relative=query.get('path',[''])[0]
                    path = safe_file(w.location(slug), relative)
                    if path.suffix.lower()=='.blend':
                        from ..blender_packages import validate_reference
                        validate_reference(w.location(slug),path)
                    if query.get('sha256'):
                        from .documents import file_sha256
                        if file_sha256(path)!=query['sha256'][0]:raise ValueError('The evidence file changed. This result refers to its earlier hash.')
                    if path.suffix.lower() not in ARTIFACT_EXTENSIONS:
                        raise ValueError('Unsupported file type')
                    mime = mimetypes.guess_type(path.name)[0] or 'application/octet-stream'
                    download = query.get('download')==['1'] or path.suffix.lower() in {'.blend', '.3mf', '.zip', '.obj', '.glb', '.docx', '.xlsx', '.pptx', '.heic', '.tif', '.tiff', '.step', '.stp', '.igs', '.iges', '.bin', '.mov'}
                    if path.suffix.lower() in {'.json', '.md', '.txt', '.py', '.sh', '.js', '.csv'}:
                        mime = 'text/plain; charset=utf-8'
                    # Stream originals and byte ranges; file size never becomes a RAM allocation.
                    with path.open('rb') as stream:
                        total=os.fstat(stream.fileno()).st_size
                        head=stream.read(32)
                        media=path.suffix.lower() in {'.mp4','.webm'}
                        if path.suffix.lower()=='.mp4' and (len(head)<32 or head[4:8]!=b'ftyp'):
                            raise ValueError('This file does not have an MP4 header.')
                        if path.suffix.lower()=='.webm' and not head.startswith(b'\x1aE\xdf\xa3'):
                            raise ValueError('This file does not have a WebM header.')
                        if media:mime='video/webm' if path.suffix.lower()=='.webm' else 'video/mp4'
                        pdf=path.suffix.lower()=='.pdf' and head.startswith(b'%PDF-')
                        if path.suffix.lower()=='.pdf':
                            if not pdf and not download:
                                raise ValueError('This file does not have a PDF header. Download the original to inspect it.')
                            mime='application/pdf' if pdf else 'application/octet-stream'
                        if total>80_000_000 and not (download or media or pdf):
                            raise ValueError('This file exceeds the 80 MB preview limit. Download the original instead.')
                        status=200;start=0;end=total-1;headers={'Accept-Ranges':'bytes'}
                        requested=self.headers.get('Range')
                        if requested:
                            match=re.fullmatch(r'bytes=(\d*)-(\d*)',requested)
                            if not match or not any(match.groups()):
                                self._send(416,b'',mime,artifact=True,native_media=media,headers={'Content-Range':f'bytes */{total}'});return
                            first,last=match.groups()
                            start=int(first) if first else max(0,total-int(last))
                            end=min(total-1,int(last)) if first and last else total-1
                            if start>=total or end<start or (not first and int(last)==0):
                                self._send(416,b'',mime,artifact=True,native_media=media,headers={'Content-Range':f'bytes */{total}'});return
                            headers['Content-Range']=f'bytes {start}-{end}/{total}';status=206
                        stream.seek(start)
                        self._send(status,stream,mime,artifact=True,body_length=max(0,end-start+1),
                                   attachment=path.name if download else None,native_media=media,
                                   native_pdf=pdf and not download,
                                   inline_name=path.name if pdf and not download else None,headers=headers)
                elif len(parts) == 4 and parts[3] == 'review-requirement' and write:
                    job = self.server.runtime.review_requirement(slug, data)
                    self._send(202, {'job': job})
                elif len(parts) == 4 and parts[3] == 'answers' and write:
                    job = self.server.runtime.answer_decisions(slug, data.get('answers'), data.get('request_id'))
                    if w.v3:
                        from .requests import submission_delivery
                        # job is a deprecated receipt alias for already-open clients.
                        self._send(202,{'submission':job,'delivery':submission_delivery(w.snapshot(slug),job),'job':job})
                    else:self._send(202, {'job': job})
                elif len(parts) == 4 and parts[3] == 'continue-task' and write:
                    job = self.server.runtime.continue_task(slug, data.get('id'))
                    self._send(202, {'job': job})
                elif len(parts) == 4 and parts[3] == 'recover-context-reviews' and write:
                    job = self.server.runtime.recover_context_reviews(slug)
                    self._send(202, {'job': job})
                elif len(parts) == 4 and parts[3] == 'chat' and write:
                    extra={'outcome_key':data.get('outcome_key'),'on_completion':data.get('on_completion')} if w.v3 else {}
                    if data.get('outcome_key') and w.v3:
                        from .v3_runtime import V3Runtime
                        if isinstance(self.server.runtime, V3Runtime):
                            extra['owner_milestone'] = True
                            if data.get('on_completion') is not None:
                                raise ValueError('Use the owner outcome and an activity-specific prerequisite for any planned decision.')
                    if 'component' in data or 'channel' in data:raise ValueError('Choose an outcome key or the orchestrator/Guide role, not a department.')
                    role='owner' if data.get('outcome_key') else data.get('role','orchestrator')
                    job = self.server.runtime.submit(slug, role, data.get('message'),**extra)
                    self._send(202, {'job': job})
                elif parts[3:]==['outcome-deliveries','retry'] and write and w.v3:
                    self.server.runtime._deliver_outcome_followups(slug)
                    self._send(200,{'ok':True})
                elif parts[3:]==['checkpoint','reassess'] and write and w.v3:
                    delivery=self.server.runtime.reassess_checkpoint(slug,data.get('id'))
                    self._send(202,{'delivery':delivery})
                elif len(parts) == 4 and parts[3] == 'start-project' and write:
                    job = self.server.runtime.start_project(slug)
                    self._send(202, {'job': job})
                elif len(parts) == 4 and parts[3] == 'stop-project' and write:
                    stopped = self.server.runtime.stop_project(slug)
                    self._send(200, {'ok': True, 'stopped_job_ids': stopped})
                elif len(parts) == 4 and parts[3] == 'pause-project' and write:
                    held = self.server.runtime.pause_project(slug)
                    self._send(200, {'ok': True, 'held_job_ids': held})
                elif len(parts) == 4 and parts[3] == 'resume-project' and write:
                    jobs = self.server.runtime.resume_project(slug)
                    self._send(202, {'jobs': jobs})
                elif len(parts) == 4 and parts[3] == 'stop' and write:
                    self.server.runtime.cancel(slug, data.get('id'))
                    self._send(200, {'ok': True})
                elif len(parts) == 4 and parts[3] == 'actions' and write:
                    result = w.action(slug, data.get('action'), data)
                    if w.v3 and data.get('action')=='framework':self.server.runtime._deliver_outcome_followups(slug)
                    if w.v3 and data.get('action') in {'requirement.amend','outcome.amendment.review'}:self.server.runtime._deliver_outcome_followups(slug)
                    self._send(200, {'ok': True, 'result': result})
                else:
                    raise FileNotFoundError('Route not found')
            elif not write and parts in [['vendor', 'markdown-it.min.js'], ['vendor', 'highlight.min.js'], ['vendor', 'model-viewer.min.js']]:
                self._send(200, (STATIC / 'vendor' / parts[1]).read_bytes(), 'text/javascript; charset=utf-8')
            elif not write and (parts == [''] or (len(parts) == 1 and parts[0] in {'discussion.js','knowledge.js','v3.js','v3.css','project_maps.js','project_maps.css','execution.js','requirement_amendments.js','outcomes.js','outcomes.css','app.js', 'sketchbook.js', 'learning.js', 'attention.js', 'coordination.js', 'framework.js', 'external.js', 'markdown.js', 'style.css', 'appearance.css', 'viewer.js', 'icon.svg'})):
                path = STATIC / ('index.html' if parts == [''] else parts[0])
                self._send(200, path.read_bytes(), mimetypes.guess_type(path.name)[0] or 'text/plain')
            else:
                raise FileNotFoundError('Route not found')
        except PermissionError as exc:
            self._send(403, {'error': str(exc)})
        except (ValueError, KeyError, TypeError, StopIteration) as exc:
            self._send(400, {'error': str(exc) or 'Record not found or invalid request',
                **({'context_diagnostics':exc.diagnostics} if getattr(exc,'diagnostics',None) else {})})
        except FileNotFoundError as exc:
            self._send(404, {'error': str(exc)})
        except TimeoutError:
            self._send(408, {'error':'The upload connection was idle too long. Retry the file.'})
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception:
            import traceback
            traceback.print_exc()
            self._send(500, {'error': 'The workspace could not complete this request. Check the server terminal.'})


def main(argv=None):
    parser = argparse.ArgumentParser(description='FabSync local design-team workspace')
    parser.add_argument('--fabsync-root', type=Path, default=Path.cwd())
    parser.add_argument('--port', type=int, default=8766)
    parser.add_argument('--codex-binary', default='codex')
    parser.add_argument('--model', help='Available Codex model for initial chats; otherwise use the account default')
    parser.add_argument('--max-agent-sessions', type=int,
                        help='Concurrent work sessions across the app (default 6); native subagents use Codex session limits')
    parser.add_argument('--max-project-agent-sessions',type=int,
                        help='Concurrent work sessions per project (default 3); Project Guide runs separately')
    parser.add_argument('--agent-timeout', type=float, default=10800, help='Hard model-turn limit in seconds, excluding queue time (default 10800 / 3 hours)')
    parser.add_argument('--max-account-effort-seconds',type=int,default=86400,
                        help='Maximum reviewed cumulative owner-account funding, independent of model-turn duration (default86400 /24 hours; does not grant effort)')
    parser.add_argument('--agent-long-task-after', type=float, default=1800, help='Warn after this many running seconds; continue until the hard limit (default 1800)')
    parser.add_argument('--agent-idle-warning-after', type=float, default=600, help='Warn after this many seconds without events; does not stop work (default 600)')
    parser.add_argument('--agent-context-max-chars', type=int, default=DEFAULT_CONTEXT_MAX_CHARS,
                        help='Maximum serialized starting context characters (16000–800000; default 200000); full records stay in project files')
    args = parser.parse_args(argv)
    if args.max_agent_sessions is not None and args.max_agent_sessions < 1:
        parser.error('--max-agent-sessions must be a positive integer')
    if args.max_project_agent_sessions is not None and args.max_project_agent_sessions<1:
        parser.error('--max-project-agent-sessions must be a positive integer')
    if not 1<=args.max_account_effort_seconds<=2**53-1:
        parser.error('--max-account-effort-seconds must be a positive integer')
    try:
        validate_budget(args.agent_context_max_chars)
    except ValueError as exc:
        parser.error(str(exc))
    if not (args.fabsync_root / 'knowledge').is_dir():
        parser.error('--fabsync-root must point to the FabSync repository')
    if not 1 <= args.port <= 65535 or any(not math.isfinite(v) or v <= 0 for v in (args.agent_timeout, args.agent_idle_warning_after, args.agent_long_task_after)):
        parser.error('Use a valid port and positive agent timeout')
    workspace = Workspace(args.fabsync_root)
    lock_path = workspace.root / 'state/webui-server.lock'
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    lock = lock_path.open('a')
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        parser.error('A FabSync web server is already running for this repository')
    from .v3_runtime import V3Runtime
    from .outcome_runtime import DEFAULT_MAX_WORK_SESSIONS,DEFAULT_MAX_PROJECT_SESSIONS
    runtime_class=V3Runtime
    limits={'max_sessions':args.max_agent_sessions if args.max_agent_sessions is not None else DEFAULT_MAX_WORK_SESSIONS,
            'max_project_sessions':args.max_project_agent_sessions if args.max_project_agent_sessions is not None else DEFAULT_MAX_PROJECT_SESSIONS}
    runtime = runtime_class(workspace, CodexProvider(workspace.root, args.codex_binary, args.model, args.agent_timeout, args.agent_idle_warning_after, args.agent_long_task_after,
                                                 context_max_chars=args.agent_context_max_chars,max_account_effort_seconds=args.max_account_effort_seconds),
                           **limits)
    runtime.recover()
    server = WebServer(('127.0.0.1', args.port), workspace, runtime)
    print(f'FabSync workspace: http://127.0.0.1:{args.port}', flush=True)
    print('Local access · agents research and coordinate · purchases are performed by humans', flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        runtime.close()
        lock.close()


if __name__ == '__main__':
    main()
