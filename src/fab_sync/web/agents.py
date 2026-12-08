"""Codex sessions with project file access, durable coordination and human decisions.

The CLI's fabrication/approval pipeline remains the execution boundary. Web agents
research, coordinate and create project artifacts; fabrication MCP tools remain disabled.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import json
import os
import signal
import math
from pathlib import Path
import threading
import time
import sys

from fab_sync.app_server import AppServerClient, AppServerError
from fab_sync.project_registry import default_projects_root, external_directory, read_json
from .context import DEFAULT_CONTEXT_MAX_CHARS
from .coordination import MAX_OPEN_PREREQUISITES, MAX_WORKSTREAMS
from .workspace import CHANNELS, Workspace, channel, event, identifier, now, text, project_status
from .isolation import effective_integration_inventory, isolation_overrides, catalog_diagnostic, approved_tools, validate_catalog


def obj(properties):
    return {'type': 'object', 'properties': properties, 'required': list(properties), 'additionalProperties': False}


def array(items):
    return {'type': 'array', 'items': items}


STRING = {'type': 'string'}
DEFAULT_MAX_AGENT_SESSIONS = 3
FILE_ACCESS_PROBE = '''import os, pathlib, sys, tempfile
for value in sys.argv[1:]:
    root = pathlib.Path(value)
    with os.scandir(root) as entries:
        next(entries, None)
    with tempfile.TemporaryDirectory(prefix=".fabsync-access-", dir=root) as scratch:
        probe = pathlib.Path(scratch) / "probe.txt"
        probe.write_text("FabSync file access verified")
        assert probe.read_text() == "FabSync file access verified"
    print("Read/write access verified: " + str(root))
'''


def project_sandbox(root: Path, project: Path) -> dict:
    project = external_directory(root, project)
    collection = default_projects_root(root)
    roots = list(dict.fromkeys([str(project)] + ([str(collection)] if collection.is_dir() else [])))
    return {'type': 'workspaceWrite', 'writableRoots': roots, 'networkAccess': False,
            'excludeTmpdirEnvVar': True, 'excludeSlashTmp': True}


def verify_project_access(client, project: Path, policy: dict):
    """Test the actual Codex sandbox before spending a model turn on blocked work."""
    result = client.request('command/exec', {
        'command': [sys.executable, '-c', FILE_ACCESS_PROBE, *policy['writableRoots']],
        'cwd': str(project), 'timeoutMs': 15000, 'sandboxPolicy': policy,
    }, deadline=time.monotonic() + 30)
    if result.get('exitCode') != 0:
        detail = (result.get('stderr', '') + result.get('stdout', '')).strip()
        raise AppServerError(f'Project file access failed for {project}. '
                             f'No agent turn was started. {detail[:2000]}')
    return result.get('stdout', '').strip()


def verify_owner_boundary(client,project,directory,policy):
    """Test actual denial outside the owner's folder using a disposable owner-boundary canary."""
    probe='''import pathlib,sys,uuid,errno
project=pathlib.Path(sys.argv[1])
assert project.is_dir()
list(project.iterdir())
probe=project/('.fabsync-boundary-'+uuid.uuid4().hex)
try:
    with probe.open('x') as f:f.write('boundary check')
except OSError as error:
    if error.errno not in {errno.EACCES,errno.EPERM,errno.EROFS}:raise
    print('Shared project context readable; writes outside the owner directory denied.')
else:
    probe.unlink()
    raise SystemExit('Owner sandbox unexpectedly allowed an outside write.')
'''
    result=client.request('command/exec',{'command':[sys.executable,'-c',probe,str(project)],
        'cwd':str(directory),'timeoutMs':15000,'sandboxPolicy':policy},deadline=time.monotonic()+30)
    if result.get('exitCode')!=0:raise AppServerError('Outcome sandbox boundary verification failed. No model turn started. '+str(result.get('stderr',''))[:1600])
    return result.get('stdout','').strip()


REFERENCE_SCHEMA = obj({'kind': {'type': 'string', 'enum': ['requirement', 'decision', 'artifact', 'knowledge', 'method', 'document', 'external', 'web'],
                               'description':'Use web for an HTTP(S) URL; external means a saved exchange record ID, never a website.'},
                        'target': STRING, 'label': STRING})
ARTIFACT_SCHEMA = obj({'path': STRING, 'title': STRING, 'summary': STRING, 'collections': array(STRING),
                       'subjects': array(STRING), 'objects': array(STRING), 'questions': array(STRING),
                       'role': {'type':'string','enum':['evidence','supporting','generated','history']},
                       'parent_report': STRING, 'bundle': STRING,
                       'design_set': STRING,
                       'labels': array(obj({'dimension': {'type':'string','enum':['domain','problem','look','function','phase']}, 'value':STRING})),
                       'relationships': array(obj({**REFERENCE_SCHEMA['properties'],
                                                  'relation': {'type':'string','enum':['derived_from','supports','depends_on','supersedes']},
                                                  'scope': STRING, 'reason': STRING, 'whole_artifact': {'type':'boolean'},
                                                  'target_sha256': STRING}))})
METHOD_SCHEMA = obj({**{key: STRING for key in ['key', 'title', 'purpose', 'when_to_use', 'tools', 'inputs', 'steps',
                                               'outputs', 'findings', 'limitations', 'candidate_reason']},
                     'category': {'type':'string','enum':['process','software','skill','script','standard','rendering','estimation','knowledge_consulting']},
                     'outcome': {'type':'string','enum':['success','partial','failure','unverified']},
                     'references': array(REFERENCE_SCHEMA)})
METHOD_REVISION_SCHEMA = obj({**{k:STRING for k in ('project_slug','method_id','publication_id','published_hash',
                            'reason','change_summary','proposed_body')},
    'trigger':{'type':'string','enum':['contradiction','missing_condition','exception','improvement','evidence_quality','human_request']},
    'references':array(REFERENCE_SCHEMA)})
REVIEW_SCHEMA_FIELDS = {'readiness': {'type': 'string', 'enum': ['draft', 'ready']},
                       'review_reason': STRING, 'open_questions': STRING, 'references': array(REFERENCE_SCHEMA)}
EXTERNAL_SCHEMA = obj({
    **{k:STRING for k in ('id','key','title','counterparty','external_reference','occurred_on','summary','currency','payment_basis','related_record_id')},
    'expected_revision':{'type':'integer','minimum':0},
    'kind':{'type':'string','enum':['purchase','payment','file_transfer','delivery','refund','other']},
    'direction':{'type':'string','enum':['incoming','outgoing']},
    'status':{'type':'string','enum':['needs_review','recorded','void']},
    'amount':{'type':['string','null']}, 'paid_amount':{'type':['string','null']},
    'cost_breakdown':obj({k:{'type':['string','null']} for k in ('shipping','tax','other_fees','discount')}),
    'payment_status':{'type':'string','enum':['unknown','unpaid','partial','paid','not_applicable']},
    'fulfillment_status':{'type':'string','enum':['unknown','ordered','dispatched','received','returned','not_applicable']},
    'evidence':array(obj({'kind':{'type':'string','enum':['document','artifact']},'target':STRING,'label':STRING})),
    'items':array(obj({'part_id':STRING,'name':STRING,'specification':STRING,'url':STRING,
                       'quantity':{'type':'number'},'unit_price':{'type':['string','null']}})),
})
FRAMEWORK_CONTENT_SCHEMA = obj({
    **{k: STRING for k in ('purpose', 'scope', 'priorities', 'resources', 'checkpoint')},
    'source_note': STRING,
    'goals': array(obj({'id': STRING, 'title': STRING, 'outcome': STRING,
                        'validation': STRING, 'requirement_ids': array(STRING)})),
    'sources': array(REFERENCE_SCHEMA),
})
FRAMEWORK_REVIEW_SCHEMA = obj({
    'expected_revision': {'type': 'integer'},
    **{k: STRING for k in ('focus', 'rationale', 'progress', 'resource_note', 'checkpoint')},
    'held_tasks': array(obj({'id': STRING, 'action': {'type': 'string', 'enum': ['continue', 'defer', 'cancel']}, 'reason': STRING})),
})
ATTENTION_EMPHASIS_SCHEMA = array(obj({'field':{'type':'string','enum':['summary','completion','when','reason']}, 'text':STRING}))
REVIEW_TARGET_SCHEMA = {'anyOf': [obj({'kind': {'type':'string','enum':['framework_proposal']}, 'token':STRING}), {'type':'null'}]}
COORDINATION_SCHEMA = obj({
    'expected_revision':{'type':'integer'}, 'summary':STRING,
    'prerequisites':{**array(obj({**{k:STRING for k in ('key','title','owner','action','completion','when')},
        'timing':{'type':'string','enum':['now','next_access','event']},
        'owner_type':{'type':'string','enum':['human','team','external']},
        'status':{'type':'string','enum':['open','resolved']}, 'instruction_targets':array(STRING), 'attention_emphasis':ATTENTION_EMPHASIS_SCHEMA, 'references':array(REFERENCE_SCHEMA), 'review_target':REVIEW_TARGET_SCHEMA})),
        'description':f'The merged plan may contain at most {MAX_OPEN_PREREQUISITES} open prerequisites. Resolved entries do not count toward this limit.'},
    'workstreams':{**array(obj({**{k:STRING for k in ('key','title','reason','next_step')},
        'status':{'type':'string','enum':['ready','active','blocked','deferred','complete']},
        'prerequisite_keys':array(STRING)})), 'minItems':1,'maxItems':MAX_WORKSTREAMS},
})
REQUEST_UPDATE_SCHEMA = obj({
    **{k: STRING for k in ('id', 'expected_response_at', 'reason', 'headline', 'summary', 'detail', 'when')},
    'expected_revision': {'type':'integer', 'minimum':1},
    'action': {'type':'string', 'enum':['refresh','defer','resolve','withdraw']},
    'timing': {'type':'string', 'enum':['now','next_access','event']},
    'options': array(STRING), 'references': array(REFERENCE_SCHEMA), 'instruction_targets':array(STRING), 'attention_emphasis':ATTENTION_EMPHASIS_SCHEMA, 'review_target':REVIEW_TARGET_SCHEMA,
})
RESULT_SCHEMA = obj({
    'headline': STRING, 'summary': STRING, 'detail': STRING,
    'status': {'type': 'string', 'enum': ['active', 'needs_input', 'complete', 'blocked']},
    'decisions': array(obj({'headline': STRING, 'summary': STRING, 'detail': STRING, 'options': array(STRING),
                            'timing':{'type':'string','enum':['now','next_access','event']}, 'when':STRING,
                            'references': array(REFERENCE_SCHEMA), 'instruction_targets':array(STRING), 'attention_emphasis':ATTENTION_EMPHASIS_SCHEMA, 'review_target':REVIEW_TARGET_SCHEMA})),
    'requirements': array(obj({'record_type': {'type': 'string', 'enum': ['product_requirement']},
                               'text': STRING, 'verification': STRING, **REVIEW_SCHEMA_FIELDS})),
    'requirement_reviews': array(obj({'id': STRING, **REVIEW_SCHEMA_FIELDS})),
    'progress_notes': array(STRING),
    'framework_proposals': array(obj({'expected_revision': {'type': 'integer'}, 'expected_proposal':STRING, 'reason': STRING,
                                     'content': FRAMEWORK_CONTENT_SCHEMA})),
    'framework_reviews': array(FRAMEWORK_REVIEW_SCHEMA),
    'coordination_plans': array(COORDINATION_SCHEMA),
    'request_updates': array(REQUEST_UPDATE_SCHEMA),
    'external_updates': array(EXTERNAL_SCHEMA),
    'artifact_descriptions': array(ARTIFACT_SCHEMA),
    'method_observations': array(METHOD_SCHEMA),
    'method_revisions': array(METHOD_REVISION_SCHEMA),
    'sketchbook_notes': {**array(obj({'key': STRING, 'text': {**STRING, 'maxLength': 500},
                                    'subject': {**STRING, 'maxLength': 120}, 'url': STRING,
                                    'references': array(REFERENCE_SCHEMA)})), 'maxItems': 3},
    'suggestions': array(obj({'title': STRING, 'reason': STRING, 'reference': STRING})),
    'assignments': array(obj({'task': STRING,
                              'model': STRING, 'model_reason': STRING, 'workstream_keys':{**array(STRING),'maxItems':MAX_WORKSTREAMS}})),
})


def result_schema(channel):
    # Only the orchestrator schedules more FabSync jobs. Managers finish their
    # native subagent work inside the current session and return one report.
    return {**RESULT_SCHEMA, 'properties': {**RESULT_SCHEMA['properties'], 'assignments': {
        **RESULT_SCHEMA['properties']['assignments'], 'maxItems': 7 if channel == 'orchestrator' else 0,
    }, 'framework_proposals': {**RESULT_SCHEMA['properties']['framework_proposals'],
                              'maxItems': 1 if channel == 'orchestrator' else 0},
        'framework_reviews': {**RESULT_SCHEMA['properties']['framework_reviews'],
                              'minItems': 1 if channel == 'orchestrator' else 0,
                              'maxItems': 1 if channel == 'orchestrator' else 0},
        'request_updates':{**RESULT_SCHEMA['properties']['request_updates'],
                           'maxItems':32 if channel=='orchestrator' else 0},
        'coordination_plans':{**RESULT_SCHEMA['properties']['coordination_plans'],
                              'minItems':1 if channel=='orchestrator' else 0,
                              'maxItems':1 if channel=='orchestrator' else 0}}}


class CoordinationClient(AppServerClient):
    # Keep each web task and its tool processes separate from the app's process group.
    isolate_process_group = os.name == 'posix'

    def terminate_task(self, force=False):
        if self._process is None:
            return
        try:
            if self.isolate_process_group:
                os.killpg(self._process.pid, signal.SIGKILL if force else signal.SIGTERM)
            elif self._process.poll() is None:
                self._process.kill() if force else self._process.terminate()
        except ProcessLookupError:
            pass

    def __exit__(self, *args):
        self.terminate_task()
        try:
            super().__exit__(*args)
        finally:
            self.terminate_task(force=True)

    def command(self):
        command = [self.codex_binary, 'app-server', '--strict-config']
        if (self.project_root/'state/v3.json').is_file():
            command += self._config('mcp_servers.codex_apps.command',sys.executable)
            for key,value in isolation_overrides(getattr(self,'disabled_integrations',{}),
                    getattr(self,'approved_integrations',None),getattr(self,'capability_output_root',None),getattr(self,'capability_context',None)).items():
                command += self._config(key,value)
            command += self._config('approval_policy','never')
            read_only=getattr(self,'information_only',False)
            command += self._config('sandbox_mode','read-only' if read_only else 'workspace-write')
            command += self._config('web_search','disabled' if read_only else 'live')
            command += self._config('features.multi_agent',not read_only)
            command += self._config('agents.enabled',not read_only)
            from .execution_policy import ROOT_MARKERS
            command += self._config('project_root_markers',ROOT_MARKERS)
            if not read_only:
                command += self._config('sandbox_workspace_write.writable_roots',[str(self.run_root)])
                command += self._config('sandbox_workspace_write.network_access',False)
                command += self._config('sandbox_workspace_write.exclude_tmpdir_env_var',True)
                command += self._config('sandbox_workspace_write.exclude_slash_tmp',True)
            return command
        command += self._config('approval_policy', 'never')
        if getattr(self, 'information_only', False):
            command += self._config('sandbox_mode', 'read-only')
            command += self._config('web_search', 'disabled')
            command += self._config('features.multi_agent', False)
            command += self._config('agents.enabled', False)
            for feature in ['apps', 'plugins', 'computer_use', 'browser_use', 'in_app_browser']:
                command += self._config(f'features.{feature}', False)
            return command
        command += self._config('sandbox_mode', 'workspace-write')
        policy = project_sandbox(self.project_root, self.run_root)
        command += self._config('sandbox_workspace_write.writable_roots', policy['writableRoots'])
        command += self._config('sandbox_workspace_write.network_access', False)
        command += self._config('sandbox_workspace_write.exclude_tmpdir_env_var', True)
        command += self._config('sandbox_workspace_write.exclude_slash_tmp', True)
        command += self._config('web_search', 'live')
        command += self._config('features.multi_agent', True)
        command += self._config('agents.enabled', True)
        for feature in ['apps', 'plugins', 'computer_use', 'browser_use', 'in_app_browser']:
            command += self._config(f'features.{feature}', False)
        return command


class AgentTimeout(AppServerError):
    def __init__(self, kind, message):
        self.kind = kind
        super().__init__(message)


class GuideClient(CoordinationClient):
    information_only = True


def workshop_pilot_enabled(root, slug):
    settings = read_json(root / 'state/v3.json', {})
    projects = settings.get('workshop_pilot_projects', []) if isinstance(settings, dict) else []
    return isinstance(projects, list) and slug in projects


class CodexProvider:
    def __init__(self, root, binary='codex', model=None, timeout=10800, idle_warning_after=600, long_task_after=1800,
                 context_max_chars=DEFAULT_CONTEXT_MAX_CHARS,max_account_effort_seconds=86400):
        self.root, self.binary, self.model, self.timeout = root, binary, model, timeout
        if any(not math.isfinite(v) or v <= 0 for v in (timeout, idle_warning_after, long_task_after)):
            raise ValueError('Task time settings must be positive finite seconds')
        self.idle_warning_after = idle_warning_after
        if type(max_account_effort_seconds) is not int or not 1<=max_account_effort_seconds<=2**53-1:
            raise ValueError('Maximum cumulative account effort must be a positive integer.')
        self.max_account_effort_seconds=max_account_effort_seconds
        self.long_task_after = long_task_after
        from .context import validate_budget
        self.context_max_chars = validate_budget(context_max_chars)

    def __call__(self, state, job, emit, stop):
        client_type = GuideClient if job['channel'] in {'guide','discussion'} else CoordinationClient
        directory=Path(job.get('writable_directory') or state['path'])
        v3=(self.root/'state/v3.json').is_file()
        if v3:
            with GuideClient(project_root=self.root,run_root=directory,codex_binary=self.binary,timeout=60) as discovery:
                discovery.initialize()
                config=discovery.request('config/read',{'includeLayers':False},deadline=time.monotonic()+60).get('config',{})
                inventory=effective_integration_inventory(discovery,config,[self.root,directory])
        instance=client_type(project_root=self.root,run_root=directory,codex_binary=self.binary,timeout=60)
        runtime_id=identifier()
        if v3:
            instance.disabled_integrations=inventory
            instance.approved_integrations=approved_tools(job,state.get('slug'))
            instance.capability_context = {
                'slug': state.get('slug'), 'actor_task_id': job.get('id'),
                'project_path': state['path'], 'knowledge_root': state.get('app_root') or str(self.root),
                'workshop_pilot': 'workshop' in instance.approved_integrations and workshop_pilot_enabled(self.root, state.get('slug')),
            }
            instance.capability_output_root=None if job['channel']=='guide' else directory
        try:
            return self._run_instance(instance,runtime_id,state,job,emit,stop)
        finally:
            process=getattr(instance,'_process',None)
            if process is not None:
                code=process.poll()
                emit('phase',{'runtime_release':{'instance_id':runtime_id,'at':now(),
                    'process_exit_confirmed':code is not None,'exit_code':code,
                    'meaning':'Exit evidence for this application-owned process only; no release of another runtime is implied.'}})

    def _run_instance(self,instance,runtime_id,state,job,emit,stop):
        with instance as client:
            process=getattr(client,'_process',None)
            emit('phase',{'runtime_instance':{'id':runtime_id,'managed_by':'FabSync',
                'transport':'isolated_stdio','pid':getattr(process,'pid',None),'started_at':now()}})
            # A cancelled job also unblocks startup/control requests.
            finished = threading.Event()
            def cancel_watch():
                while not finished.wait(.2):
                    if stop.is_set():
                        if client._process and client._process.poll() is None:
                            client.terminate_task()
                        return
            watcher = threading.Thread(target=cancel_watch, daemon=True)
            watcher.start()
            try:
                return self._turn(client, state, job, emit, stop)
            finally:
                finished.set()

    def _turn(self, client, state, job, emit, stop):
        try:
            return self._turn_impl(client, state, job, emit, stop)
        except AppServerError as exc:
            if 'Input exceeds the maximum length' in str(exc):
                from .context import ContextLimitError
                raise ContextLimitError(f'Codex rejected the task input size: {exc}. '
                                        'Inspect the task context statistics and reduce --agent-context-max-chars before continuing.') from exc
            if str(exc) == 'Timed out waiting for Codex App Server':
                raise AgentTimeout('startup_timeout', 'Codex startup or setup did not respond in time. No completed response was received; inspect saved files before continuing.') from exc
            raise

    def _turn_impl(self, client, state, job, emit, stop):
        if job.get('channel')=='discussion':
            from .discussion import discussion_turn
            return discussion_turn(self,client,state,job,emit,stop)
        if job.get('channel') == 'guide':
            from .guide import guide_turn
            return guide_turn(self, client, state, job, emit, stop)
        client.initialize()
        directory=job.get('writable_directory') or state['path']
        policy = project_sandbox(self.root, Path(state['path']))
        if job.get('v3'):policy['writableRoots']=[directory]
        if job.get('v3') and job.get('outcome_key'):
            from .execution_policy import ensure
            guidance=ensure(state['path'])
            emit('phase',{'owner_execution_policy':guidance})
        access = verify_project_access(client, Path(directory), policy)
        if job.get('v3'):access+='\n'+verify_owner_boundary(client,Path(state['path']),Path(directory),policy)
        emit('activity', {'title': 'Project file access verified', 'detail': access})
        configuration = client.request('config/read', {'includeLayers': False}, deadline=time.monotonic() + 60)
        # Discover effective config through Codex, including layered config, rather
        # than parsing one user's TOML file or accidentally creating invalid servers.
        c = job['channel']
        is_owner = bool(job.get('outcome_key'))
        thread_config = {'web_search': 'live',
                         'features.multi_agent': is_owner,
                         'agents.enabled': is_owner,
                         'sandbox_workspace_write.writable_roots': policy['writableRoots'],
                         'sandbox_workspace_write.network_access': False,
                         'sandbox_workspace_write.exclude_tmpdir_env_var': True,
                         'sandbox_workspace_write.exclude_slash_tmp': True}
        if job.get('v3'):
            from .execution_policy import ROOT_MARKERS
            thread_config['project_root_markers']=ROOT_MARKERS
        for name in configuration.get('config', {}).get('mcp_servers', {}):
            thread_config[f'mcp_servers.{name}.enabled'] = False
        if job.get('v3'):
            inventory = effective_integration_inventory(
                client, configuration.get('config', {}), [self.root, directory],
                getattr(client, 'disabled_integrations', {}))
            capability_context = getattr(client, 'capability_context', None) or {
                'slug': state.get('slug'), 'actor_task_id': job['id'],
                'project_path': state['path'], 'knowledge_root': state.get('app_root') or str(self.root),
            }
            thread_config.update(isolation_overrides(inventory, approved_tools(job, state.get('slug')),
                                                     directory, capability_context))
        models, cursor = [], None
        while True:
            params = {'limit': 100}
            if cursor:
                params['cursor'] = cursor
            page = client.request('model/list', params, deadline=time.monotonic() + 60)
            models.extend(page.get('data', []))
            cursor = page.get('nextCursor')
            if not cursor:
                break
        available = {m['model'] for m in models if m.get('model')}
        chosen = job.get('model') or self.model or next((m['model'] for m in models if m.get('isDefault')), None)
        if not chosen or chosen not in available:
            raise ValueError('Selected model is unavailable. Start the server with an available --model or use the account default.')
        emit('assignment', {'model': chosen, 'reason': job.get('model_reason') or 'Account default for initial coordination; delegations select from available models.'})
        from .v3_protocol import instructions as owner_instructions
        workshop_pilot = bool(job.get('v3') and capability_context.get('workshop_pilot') is True)
        instructions = owner_instructions(job, workshop_pilot=workshop_pilot)
        params={'cwd':directory,'approvalPolicy':'never','sandbox':'workspace-write',
            'baseInstructions':instructions,'model':chosen,'ephemeral':not job.get('v3'),'config':thread_config}
        if job.get('session_id'):
            try:
                start=client.request('thread/resume',{'threadId':job['session_id'],**{k:v for k,v in params.items() if k!='ephemeral'}},deadline=time.monotonic()+60)
            except AppServerError as exc:
                if str(exc).rstrip('.') == f"thread/resume failed: thread {job['session_id']} already has an active writer":
                    from .runtime_wait import ThreadWriterBusy
                    raise ThreadWriterBusy(job['session_id'], str(exc)) from exc
                if job.get('v3') and str(exc) == f"thread/resume failed: no rollout found for thread id {job['session_id']}":
                    # A thread rejected before its first turn has no persisted
                    # rollout. Rebuild it from canonical project context.
                    emit('activity', {'title': 'Agent session rebuilt',
                                      'detail': 'The previous thread has no saved rollout; starting a fresh session from project records.'})
                    start=client.request('thread/start',params,deadline=time.monotonic()+60)
                else:raise
        else:start=client.request('thread/start',params,deadline=time.monotonic()+60)
        thread_id = start['thread']['id']
        if job.get('v3'):emit('phase',{'thread_id':thread_id})
        servers = client.request('mcpServerStatus/list', {'threadId': thread_id, 'detail': 'toolsAndAuthOnly', 'limit': 100}, deadline=time.monotonic() + 60)
        if job.get('v3'):
            emit('phase', {'tool_isolation_diagnostic': catalog_diagnostic(servers)})
            validate_catalog(servers, approved_tools(job, state.get('slug')),
                             set(inventory['mcp_servers']) | set(inventory['plugin_mcp_servers']),
                             workshop_pilot=workshop_pilot)
        elif any(server.get('tools') for server in servers.get('data', [])) or servers.get('nextCursor'):
            raise AppServerError('Coordination session unexpectedly exposed MCP tools; no model turn was started.')
        from .context import build_context
        from .skills import SkillCatalog
        if not job.get('v3'):
            context = build_context(state, job, writable_roots=policy['writableRoots'],
                                    local_skills=SkillCatalog(self.root).list(), models=models,
                                    max_chars=self.context_max_chars)
        if job.get('v3'):
            from .context import build_v3_context,ContextLimitError
            try:
                context=build_v3_context(state,job,models=models,local_skills=SkillCatalog(self.root).list(),
                                         knowledge_root=str(self.root/'knowledge'),max_chars=self.context_max_chars)
            except ContextLimitError as exc:
                emit('phase',{'context_failure':exc.diagnostics})
                raise
        emit('phase', {'context_stats': context.stats, 'context_manifest': context.manifest_path})
        emit('activity', {'title': 'Task context prepared',
                          'detail': f'{context.stats["sent_chars"]:,} / {self.context_max_chars:,} characters prepared. '
                                    f'Complete starting records: {context.manifest_path}'})
        timeout=min(self.timeout,job.get('task_time_limit',self.timeout))
        deadline = time.monotonic() + timeout
        from .v3_protocol import schema
        output_schema = schema(c, owner_milestone=bool(job.get('owner_milestone')))
        native = job.get('v3')
        review_wait = native and c == 'orchestrator' and not is_owner
        viewed = {}

        def observe(kind, data):
            if kind == 'project_wait_view':
                if review_wait and data.get('task_id') == job['id']:
                    viewed.update(fingerprint=data.get('fingerprint'), as_of=data.get('as_of'),
                                  source='on_demand')
            else:
                emit(kind, data)

        prompt = context.text
        for attempt in range(2 if review_wait else 1):
            early = []
            turn = client.request('turn/start', {
                'threadId': thread_id, 'cwd': directory, 'approvalPolicy': 'never',
                'sandboxPolicy': policy, 'input': [{'type': 'text', 'text': prompt}],
                'outputSchema': output_schema,
            }, deadline=min(deadline, time.monotonic() + 60), on_event=early.append)
            turn_id = turn['turn']['id']
            if native:emit('phase',{'session_id':thread_id})
            result = self._await_turn(client, thread_id, turn_id, early, deadline, observe, stop, available,
                                      **({'work_limit':timeout} if native else {}))
            if not review_wait:
                return result
            from .project_wait_review import decision_fingerprint, draft_wait, read
            wait = draft_wait(result)
            if wait is None:
                return result
            current = read(state['path'], job['id'])
            if viewed.get('fingerprint') == current['fingerprint']:
                emit('phase', {'project_wait_review': {**viewed, 'turn_id': turn_id,
                                                        'decision': decision_fingerprint(wait)}})
                return result
            if attempt:
                raise AppServerError('The project changed during wait review. Review the current work before leaving it waiting.')
            viewed.update(fingerprint=current['fingerprint'], as_of=current['as_of'],
                          source='before_save')
            emit('activity', {'title': 'Reviewing the proposed project-wide wait',
                              'detail': 'Current workstreams supplied before any draft actions are saved.'})
            prompt = ('Your previous response proposed leaving the whole project waiting. '
                      'Its draft actions have no receipts. Before choosing the final actions, use the '
                      'current project view below. Answer its question through your actions and rationale. '
                      'Return the complete final action report, including any still-needed actions from your draft.\n\n'
                      + json.dumps(current, ensure_ascii=False))
        raise AssertionError('Unreachable project wait review.')

    def _await_turn(self, client, thread_id, turn_id, early, deadline, emit, stop, available=(), time_limit=None,work_limit=None):
        limit = work_limit if work_limit is not None else self.timeout if time_limit is None else time_limit
        emit('phase', {'codex_turn_id':turn_id,'turn_started_at': now(), 'time_limit_seconds': limit, 'long_task_after_seconds': self.long_task_after})
        turn_started = time.monotonic()
        warned_long = warned_quiet = False
        last_received = time.monotonic()
        answer = ''
        last_heartbeat = time.monotonic()
        while True:
            if stop.is_set():
                raise RuntimeError('Stopped by human designer')
            if not warned_long and time.monotonic() - turn_started >= self.long_task_after:
                warned_long = True
                emit('phase', {'long_running_at': now()})
                emit('activity', {'title': 'Task is running longer than expected', 'detail': f'The task has run for {self.long_task_after / 60:g} minutes and is continuing. Its hard limit is {self.timeout / 60:g} minutes; use Stop to intervene or Pause to let current work finish.'})
            if not warned_quiet and time.monotonic() - last_received >= self.idle_warning_after:
                warned_quiet = True
                emit('phase', {'quiet_since': now()})
                emit('activity', {'title': 'Waiting for new agent activity', 'detail': f'No Codex events received for {self.idle_warning_after / 60:g} minutes. The session remains running; silence alone does not stop it.'})
            try:
                message = early.pop(0) if early else client._receive(min(deadline, time.monotonic() + 15))
            except AppServerError as exc:
                if str(exc) == 'Timed out waiting for Codex App Server':
                    if time.monotonic() >= deadline:
                        message = (f'Question reached its {limit / 60:g}-minute limit. Ask a narrower question to try again.'
                                   if time_limit is not None else f'Task reached its {limit / 60:g}-minute hard limit. Files already written are kept; the final report was not completed. Continue unfinished task to review saved outputs and proceed.')
                        raise AgentTimeout('task_timeout', message) from exc
                    emit('heartbeat', {})
                    continue
                raise
            last_received = time.monotonic()
            if warned_quiet:
                emit('phase', {'quiet_since': None})
                warned_quiet = False
            params = message.get('params', {})
            if message.get('id') is not None and message.get('method'):
                client._answer_server_request(message)
                continue
            if params.get('threadId') not in (None, thread_id) or params.get('turnId') not in (None, turn_id):
                continue
            method, item = message.get('method', ''), params.get('item', {})
            if method == 'thread/tokenUsage/updated':
                usage=params.get('tokenUsage') or {}
                if isinstance(usage,dict):emit('phase', {'usage':usage,'usage_turn_id':turn_id})
            if method=='item/completed' and item.get('type') in {'subAgentActivity','collabAgentToolCall'}:
                from .agent_activity import observations
                emit('subagents',{'items':observations(item)})
            if method == 'item/started' and item.get('type') in {'commandExecution', 'webSearch', 'mcpToolCall'}:
                emit('activity', {'title': f"Started {item['type']}", 'detail': str(item.get('command') or item.get('action') or item.get('tool') or '')[:4000]})
            elif method == 'item/completed' and item.get('type') == 'subAgentActivity':
                if item.get('kind') in {'started', 'completed'}:
                    detail = ' · '.join(str(item[k]) for k in ['agentPath', 'model', 'reasoningEffort'] if item.get(k))
                    emit('activity', {'title': f"Subagent {item['kind']}", 'detail': detail[:4000]})
            elif method == 'item/completed' and item.get('type') == 'agentMessage':
                body = item.get('text', '')
                if item.get('phase') == 'commentary':
                    emit('activity', {'title': 'Manager update', 'detail': body[:6000]})
                else:
                    answer = body
            elif method == 'item/completed' and item.get('type') == 'commandExecution':
                failed = item.get('exitCode') not in (None, 0) or item.get('status') == 'failed'
                emit('activity', {'title': 'Command failed' if failed else 'Command completed',
                                  'detail': str(item.get('aggregatedOutput', ''))[:6000]})
            elif method == 'item/completed' and item.get('type') == 'mcpToolCall':
                if item.get('server') in {'fabsync_web','fabsync_blender','fabsync_bambu','fabsync_knowledge','fabsync_resources'}:
                    result=item.get('result') or {}
                    if not isinstance(result,dict):result={}
                    data=result.get('structuredContent') or {}
                    if not data:
                        for content in result.get('content',[]):
                            if content.get('type')=='text':
                                try:data=json.loads(content['text'])
                                except (ValueError,KeyError):pass
                    if not isinstance(data,dict):data={}
                    if item.get('tool')=='assignment_status' and data.get('owner_status'):
                        emit('owner_status',data['owner_status'])
                    if (item.get('server')=='fabsync_web' and item.get('tool')=='project_wait_review'
                            and item.get('status')=='completed' and not result.get('isError')
                            and isinstance(data.get('project_wait_review'),dict)):
                        emit('project_wait_view',data['project_wait_review'])
                    detail={k:data[k] for k in ('url','title','http_status','rendered','kind','source_sha256','source_bytes','original_path','coverage','page_count','pages_inspected','duration_seconds','timestamps_inspected','evidence_path','screenshot_path','model_path','file_bytes',
                        'status','scene_path','source_path','metadata_path','video_path','frame_numbers','remaining_frames',
                        'project_id','revision','slice_id','path','project_path','compatible','version') if k in data}
                    emit('activity',{'title':'Isolated capability completed' if item.get('status')=='completed' else 'Isolated capability failed',
                        'detail':json.dumps({'server':item.get('server'),'tool':item.get('tool'),**detail})[:4000]})
            elif method == 'turn/completed':
                completed = params.get('turn', {})
                if completed.get('id') not in (None, turn_id):
                    continue
                if completed.get('status') != 'completed':
                    raise AppServerError(str(completed.get('error') or completed.get('status')))
                emit('report_text',{'text':answer,'turn_id':turn_id})
                result = json.loads(answer)
                # Reject fabricated or unavailable model IDs before any assignment is saved.
                assignments=result.get('assignments', [])+[a['value'] for a in result.get('actions',[]) if isinstance(a,dict) and a.get('kind')=='assign']
                for assignment in assignments:
                    if assignment.get('model') not in available:
                        raise ValueError('Agent selected an unavailable model for an assignment')
                return result
            if time.monotonic() - last_heartbeat > 10:
                emit('heartbeat', {})
                last_heartbeat = time.monotonic()


class AgentRuntime:
    def _enqueue_job(self,state,job):
        state['jobs'].append(job)
        return job
    def _check_result_context(self,state,job):pass
    def _prepare_outcome(self,state,job):pass
    def _after_outcome_result(self,state,result,job,blocked=False,previous_scopes=None):pass
    def _produce_result(self,state,job,emit,stop):
        return self.provider(state,job,emit,stop)
    def _deliver_outcome_followups(self,slug):pass
    def _defer_runtime_error(self,state,job,error):return False
    def _queue_runtime_wait(self,slug,job):pass
    def _ready_to_dispatch(self,slug,job):return True
    @staticmethod
    def _slot(slug,job):return (slug,job.get('outcome_key') or job['channel'])
    def __init__(self, workspace: Workspace, provider=None, *, max_sessions=DEFAULT_MAX_AGENT_SESSIONS,max_project_sessions=None):
        if type(max_sessions) is not int or max_sessions < 1:
            raise ValueError('Maximum agent sessions must be a positive integer')
        if max_project_sessions is not None and (type(max_project_sessions) is not int or max_project_sessions<1):
            raise ValueError('Maximum project agent sessions must be a positive integer')
        self.workspace = workspace
        self.provider = provider or CodexProvider(workspace.root)
        from .guide import GuideRuntime
        self.guide = GuideRuntime(workspace, self.provider)
        from .discussion import DiscussionRuntime
        self.discussion = DiscussionRuntime(workspace,self.provider,self.intake_message if hasattr(self,'intake_message') else None)
        self.max_sessions = max_sessions
        self.max_project_sessions = max_project_sessions
        self.pool = ThreadPoolExecutor(max_workers=max_sessions, thread_name_prefix='fabsync-web')
        self.lock = threading.RLock()
        self.stops = {}
        self.pending = []
        self.active_owners = set()
        self.running_jobs = {}
        self.closed = False

    def _project_active(self,slug):
        return sum(project==slug for project,_ in self.active_owners)

    def _session_wait_predecessor(self,slug,job):
        from .runtime_wait import waiting
        earlier=[other for project,other,stop in self.pending if project==slug and other['id']!=job['id']
            and not stop.is_set() and self._slot(slug,other)==self._slot(slug,job) and waiting(other)
            and (other.get('created_at',''),other['id'])<(job.get('created_at',''),job['id'])]
        return min(earlier,key=lambda j:(j.get('created_at',''),j['id'])) if earlier else None

    def work_pool(self):
        """Read the actual shared scheduler without scanning project databases."""
        with self.lock:
            def view(slug,j,queued=False):
                from .runtime_wait import reason
                predecessor=self._session_wait_predecessor(slug,j) if queued else None
                return {**{k:j.get(k) for k in ('id','channel','outcome_key','outcome_title','owner_label','model','started_at','created_at','subagents','owner_acceptance','runtime_wait')},
                    'project_slug':slug,'status':'queued' if queued else ('starting' if j.get('status')=='queued' else j.get('status','starting')),
                    'purpose':str(j.get('prompt','')).split('\n\n',1)[0][:500],
                    'blocked_by_task_id':predecessor['id'] if predecessor else None,
                    'queue_reason':(('Waiting behind task '+predecessor['id']+' for this owner’s session access. The earlier assignment retains priority.') if predecessor else reason(j) or ('This owner already has an active task.' if self._slot(slug,j) in self.active_owners
                        else f'All {self.max_project_sessions} work-session slots for this project are occupied.'
                            if self.max_project_sessions is not None and self._project_active(slug)>=self.max_project_sessions
                        else 'All shared work-session slots are occupied.' if len(self.active_owners)>=self.max_sessions
                        else 'Waiting for dispatch.')) if queued else ''}
            return {'limit':self.max_sessions,'project_limit':self.max_project_sessions,
                'running':[view(v['slug'],v['job']) for v in self.running_jobs.values()],
                'queued':[view(slug,j,True) for slug,j,stop in self.pending if not stop.is_set()]}

    def recover(self):
        self.discussion.recover()
        for project in self.workspace.projects():
            if not project['available']:
                continue
            db = self.workspace.location(project['slug']) / 'artifacts/webui/workspace.sqlite3'
            if not db.exists():
                continue
            def recover_state(s):
                for job in s.get('guide_jobs', []):
                    if job['status'] in {'queued', 'running', 'stopping'}:
                        job.update(status='interrupted', finished_at=now(), error='Q&A interrupted by server restart. Ask again to continue.')
                for job in s['jobs']:
                    if job['status'] in {'queued', 'running', 'stopping'}:
                        job.update(status='interrupted', finished_at=now())
                        from .agent_activity import finish as finish_children
                        finish_children(job)
                        event(s, job['channel'], 'Session interrupted by server restart', 'Send a new message to continue; no work was automatically replayed.', 'error')
                for job in s['jobs']:
                    if job.get('review_pending'):
                        children = [j for j in s['jobs'] if j.get('parent') == job['id']]
                        # A deliberate graceful pause retains the batch for Resume. Other
                        # interrupted batches must not resurrect on an unrelated future task.
                        if not (s.get('project_control', {}).get('last_action') == 'pause'
                                and job.get('assignment_dispatch_complete')
                                and children and all(j['status'] in {'held', 'complete', 'failed', 'cancelled'} for j in children)):
                            job.update(review_pending=False, review_suppressed='server_restart')
                self._finish_pause(s)
            self.workspace.mutate(project['slug'], recover_state)
        for project in self.workspace.projects():
            if project['available'] and (self.workspace.location(project['slug'])/'artifacts/webui/workspace.sqlite3').exists():
                self.workspace.deliver_method_revisions(project['slug'])

    def _queue_manager_review(self, state):
        """Persist each returned result once, atomically with its review marker.

        Caller holds the runtime lock and dispatches the returned job after commit.
        A queued review can absorb more results; a running review has a fixed snapshot.
        """
        if self.closed or state.get('project_control', {}).get('last_action') == 'stop':
            return None
        ready = []
        for parent in state['jobs']:
            if not parent.get('review_pending') or not parent.get('assignment_dispatch_complete'):
                continue
            children = [j for j in state['jobs'] if j.get('parent') == parent['id']]
            if not children:
                # Failed launches produced no new evidence. Re-reviewing immediately
                # would allow an unbounded loop of rejected assignments.
                parent.update(review_pending=False, review_suppressed='no_assignments_started')
                state['coordination_outcome'] = {
                    'job_id':parent['id'], 'at':now(), 'status':'blocked',
                    'headline':'Manager assignments could not start',
                    'summary':'No manager assignments could start. Review the assignment errors in Activity before continuing.'}
                continue
            continued = {j.get('resumes_job_id') for j in children}
            fresh = [j for j in children if j['status'] in {'complete', 'failed'}
                     and not j.get('review_job_id') and j['id'] not in continued]
            if fresh:
                ready.append((parent, fresh))
            elif not any(j['status'] in {'queued', 'running', 'held', 'stopping'} for j in children):
                parent['review_pending'] = False
        if not ready:
            return None
        review = next((j for j in state['jobs'] if j.get('trigger') == 'manager_results'
                       and j['status'] in {'queued', 'held'}), None)
        created = review is None
        if created:
            if sum(j['status'] in {'queued', 'running', 'held'} for j in state['jobs']) >= 16:
                return None  # Retry when another task releases queue capacity.
            paused = state.get('project_control', {}).get('last_action') == 'pause'
            review = {'id':identifier(), 'channel':'orchestrator', 'role':'orchestrator', 'depth':0,
                      'parent':None, 'trigger':'manager_results', 'review_batches':[], 'review_result_ids':[],
                      'prompt':'Review the newly returned manager results and their saved evidence. Reconcile newer '
                               'human direction and start useful authorized work whose dependencies are satisfied, '
                               'without waiting for unrelated managers. Do not duplicate active work. If no next '
                               'work can proceed yet, explain the specific prerequisite or needed human decision.',
                      'status':'held' if paused else 'queued', 'created_at':now(), 'model':'', 'model_reason':''}
            if paused:
                review['held_at'] = now()
            state['jobs'].append(review)
            state['chats']['orchestrator'].append({'id':identifier(), 'role':'assignment',
                                                 'text':review['prompt'], 'at':now(), 'job_id':review['id']})
        for parent, results in ready:
            if parent['id'] not in review['review_batches']:
                review['review_batches'].append(parent['id'])
            for result in results:
                review['review_result_ids'].append(result['id'])
                result['review_job_id'] = review['id']
            children = [j for j in state['jobs'] if j.get('parent') == parent['id']]
            parent.update(review_pending=any(j['status'] in {'queued', 'running', 'held', 'stopping'} for j in children),
                          review_job_id=review['id'])
        event(state, 'orchestrator', 'Manager results ready for coordination',
              f"{sum(len(results) for _, results in ready)} returned result(s) added to one {review['status']} orchestrator review. Other managers can continue.", 'assignment')
        return dict(review) if created else None

    @staticmethod
    def _finish_pause(state):
        control = state.get('project_control', {})
        if (control.get('last_action') == 'pause' and not control.get('paused_at')
                and not any(j['status'] in {'running', 'queued', 'stopping'} for j in state['jobs'])):
            control['paused_at'] = now()
            event(state, 'orchestrator', 'Project paused',
                  'Running tasks have ended and their results or errors are saved. Held work stays saved for resume; the app can now be updated.')

    def pause_project(self, slug):
        """Let running providers return; persist everything else without starting it."""
        with self.lock:
            def pause(s):
                if any(j['status'] == 'stopping' for j in s['jobs']):
                    raise ValueError('The project is stopping; wait for agents to exit.')
                if s.get('project_control', {}).get('last_action') == 'pause':
                    return []
                held = []
                s['project_control'] = {'last_action': 'pause', 'at': now()}
                for job in s['jobs']:
                    if job['status'] == 'queued':
                        job.update(status='held', held_at=now())
                        held.append(job['id'])
                event(s, 'orchestrator', 'Pause requested',
                      'Running tasks will finish and save results. Queued tasks and new assignments are held until resume.')
                self._finish_pause(s)
                return held
            held = self.workspace.mutate(slug, pause)
            # Only queued futures are signalled. Running providers keep working.
            for job_id in held:
                if job_id in self.stops:
                    self.stops[job_id].set()
            return held

    def resume_project(self, slug):
        with self.lock:
            if self.closed:
                raise ValueError('Server is shutting down')
            def resume(s):
                from .framework import aligned
                if project_status(s)['state'] != 'paused':
                    raise ValueError('Wait until the project is paused before resuming.')
                if not aligned(s):
                    raise ValueError('Review and align the project framework before resuming work.')
                s['project_control'] = {'last_action': 'resume', 'at': now()}
                if s['framework'].get('needs_coordination_review'):
                    event(s, 'orchestrator', 'Framework priority review required',
                          'Held work stays held until the orchestrator reviews it against the aligned framework.')
                    return None
                jobs = []
                for job in s['jobs']:
                    if job['status'] == 'held' and not job.get('framework_deferred'):
                        job.update(status='queued', resumed_at=now())
                        jobs.append(dict(job))
                event(s, 'orchestrator', 'Project resumed', f'{len(jobs)} held tasks returned to the queue.')
                return jobs
            jobs = self.workspace.mutate(slug, resume)
            if jobs is None:
                return [self.submit(slug, 'orchestrator',
                    'Review the aligned project framework before continuing work. Reconcile current evidence, '
                    'resources and priorities. Inspect all held task instructions and explicitly continue, defer '
                    'or cancel each in review_framework.value.held_tasks with its exact ID and rationale. '
                    'Do not replay completed work or duplicate held tasks. Track goal-level progress and the '
                    'next useful end-to-end checkpoint before assigning new work.', trigger='framework_alignment')]
            for job in jobs:
                self._dispatch(slug, job)
            if not jobs:
                jobs = [self.start_project(slug)]
            return jobs

    def start_project(self, slug):
        """Start one coordination round, reusing saved project context."""
        with self.lock:
            state = self.workspace.state_snapshot(slug)
            if not project_status(state)['can_start']:
                raise ValueError('This project already has active or queued work. Stop it before starting again.')
            return self.submit(slug, 'orchestrator',
                               'Start the next project coordination round. Review the project brief, saved progress, '
                               'costs, schedule, requirements and human decisions. Identify the next useful work '
                               'and assign the appropriate outcome owners with suitable models. Reuse completed '
                               'work and respect pending human decisions. Surface any missing inputs in the decision '
                               'inbox. Do not purchase, fabricate, or repeat completed actions.', trigger='project_start')

    def stop_project(self, slug):
        """Cancel every queued/running job atomically, including delegated work."""
        with self.lock:
            def stop_all(s):
                ids = []
                for job in s['jobs']:
                    if job['status'] in {'queued', 'running', 'held'}:
                        ids.append(job['id'])
                        self._mark_stopped(s, job)
                s['project_control'] = {'last_action': 'stop', 'at': now()}
                for job in s['jobs']:
                    if job.get('review_pending'):
                        job.update(review_pending=False, review_suppressed='project_stopped')
                event(s, 'orchestrator', 'Project stop requested',
                      f'{len(ids)} tasks stopped. Saved progress and decisions are retained.')
                return ids
            ids = self.workspace.mutate(slug, stop_all)
            for job_id in ids:
                if job_id in self.stops:
                    self.stops[job_id].set()
            return ids

    def _mark_stopped(self, state, job):
        if job.get('runtime_wait'):
            from .runtime_wait import cancelled
            cancelled(state,job)
        if job['status'] == 'running':
            job.update(status='stopping', stop_requested_at=now())
        else:
            job.update(status='cancelled', finished_at=now())

    def notify_documents(self, slug, data):
        """Queue a version-specific review; uploads already saved remain saved on queue failure."""
        from .documents import resolve, reference
        request_id=text(data.get('request_id'),'Submission identifier',100)
        targets=data.get('documents')
        if not isinstance(targets,list) or not 1<=len(targets)<=20 or any(not isinstance(t,str) for t in targets):
            raise ValueError('Choose 1–20 saved externally added doc versions')
        targets=sorted(set(targets))
        if any('@' not in target for target in targets):raise ValueError('Choose an exact saved externally added doc version')
        with self.lock:
            if self.closed:raise ValueError('Server is shutting down; files remain saved')
            def enqueue(s):
                from .coordination_inputs import receipt
                old,submission=receipt(s['jobs'],'document_request_id',request_id)
                if old:
                    if submission.get('document_targets')!=targets:raise ValueError('Submission identifier already used')
                    return dict(old),False
                already=next((j for j in reversed(s['jobs']) if j.get('document_targets')==targets and j['status'] in {'queued','running','held'}),None)
                if already:return dict(already),False
                if any(j['status']=='stopping' for j in s['jobs']):
                    raise ValueError('Externally added docs are saved. Wait for stopping tasks to exit before notifying the team.')
                if sum(j['status'] in {'queued','running','held'} for j in s['jobs'])>=16:
                    raise ValueError('Externally added docs are saved. The task queue is full; notify the team after a task finishes.')
                documents=[resolve(s,target) for target in targets]
                from .requests import input_hold
                paused=bool(input_hold(s)) if self.workspace.v3 else s.get('project_control',{}).get('last_action')=='pause'
                prompt=('Review these externally added docs (UI uploads or human notes) and their related purchases or design context. '
                        'Read the exact saved versions. Coordinate useful follow-up without interrupting or duplicating '
                        'active manager work. Preserve originals and cite source versions. Register external exchanges '
                        'and reconcile existing records through record_exchange actions, including payment facts already '
                        'confirmed by the human or evidence. Upload alone proves neither payment nor scope acceptance.\n\n'+
                        '\n\n'.join(f'{d["title"]} · externally added doc {d["id"]}@{v["version"]}\n{v["path"]}\n{d["summary"]}' for d,v in documents))
                job={'id':identifier(),'channel':'orchestrator','role':'orchestrator','depth':0,'parent':None,
                     'trigger':'project_documents','prompt':prompt,'status':'held' if paused else 'queued',
                     'created_at':now(),'model':'','model_reason':'','document_request_id':request_id,'document_targets':targets}
                if paused:job['held_at']=now()
                else:s['project_control']={'last_action':'message','at':now()}
                job=self._enqueue_job(s,job)
                for d,v in documents:
                    d['history'].append({'at':now(),'actor':'Human','operation':'notify','version':v['version'],'job_id':job['id']})
                s['chats']['orchestrator'].append({'id':identifier(),'role':'human','text':prompt,'at':now(),
                                                  'references':[reference(d,v['version']) for d,v in documents], 'job_id':job['id']})
                event(s,'orchestrator','Externally added docs ready for review',f'{len(documents)} saved externally added docs · {job["status"]} follow-up','assignment')
                return dict(job),True
            job,created=self.workspace.mutate(slug,enqueue)
            if created and job['status']=='queued':self._dispatch(slug,job)
            return job

    def answer_decisions(self, slug, answers, request_id):
        request_id = text(request_id, 'Submission identifier', 100)
        if not isinstance(answers, list) or not 1 <= len(answers) <= 32:
            raise ValueError('Write at least one answer before continuing (up to 32 at once).')
        cleaned = [{'id': text(a.get('id'), 'Decision identifier', 100),
                    'answer': text(a.get('answer'), 'Your response'),
                    **({'revision': a['revision']} if 'revision' in a else {})} for a in answers if isinstance(a, dict)]
        if len(cleaned) != len(answers) or len({a['id'] for a in cleaned}) != len(cleaned):
            raise ValueError('Each decision must appear exactly once.')
        if sum(len(a['answer']) for a in cleaned) > 60000:
            raise ValueError('Keep the combined answers below 60,000 characters.')
        with self.lock:
            if self.closed:
                raise ValueError('Server is shutting down; your drafts are kept.')
            def record(s):
                previous = next((j for j in s['jobs'] if j.get('answer_request_id') == request_id), None)
                if previous:
                    if previous.get('submitted_answers') != cleaned:
                        raise ValueError('This submission identifier was already used for different answers.')
                    return dict(previous), False
                if any(j['status'] == 'stopping' for j in s['jobs']):
                    raise ValueError('Wait for stopping tasks to exit; your answers have not been submitted.')
                if sum(j['status'] in {'queued', 'running', 'held'} for j in s['jobs']) >= 16:
                    raise ValueError('The project has 16 pending tasks. Your drafts are kept; try again when a task finishes.')
                rows = []
                for answer in cleaned:
                    row = next((d for d in s['decisions'] if d['id'] == answer['id']), None)
                    if not row or row['status'] != 'pending':
                        raise ValueError('A question was already answered or is unavailable. Review the saved decisions; your drafts are kept.')
                    from .requests import record_response
                    # Validate every revision before enqueuing a follow-up; the transaction is atomic.
                    current = row.get('request_revision', 1)
                    supplied = answer.get('revision')
                    if (supplied is None and current != 1) or (supplied is not None and (type(supplied) is not int or supplied != current)):
                        raise ValueError('Request instructions changed. Your drafts are kept; review the latest instructions before submitting again.')
                    rows.append(row)
                paused = s.get('project_control', {}).get('last_action') == 'pause'
                prompt = ('Review these human answers together, along with all current saved decisions and completed work. '
                          'Reconcile their combined direction and coordinate the affected managers. Do not repeat completed work '
                          'or assign a duplicate of an active task. Answers are scoped to their questions.\n\n' +
                          '\n\n'.join(f"{r['channel']}: {r['headline']}\n{a['answer']}" for r, a in zip(rows, cleaned)))
                job = {'id': identifier(), 'channel': 'orchestrator', 'prompt': prompt,
                       'status': 'held' if paused else 'queued', 'created_at': now(), 'model': '', 'model_reason': '',
                       'role': 'orchestrator', 'depth': 0, 'parent': None, 'trigger': 'decision_batch',
                       'answer_request_id': request_id, 'submitted_answers': cleaned}
                if paused:
                    job['held_at'] = now()
                else:
                    s['project_control'] = {'last_action': 'message', 'at': now()}
                for row, answer in zip(rows, cleaned):
                    record_response(s, row, answer['answer'], revision=answer.get('revision'), job_id=job['id'], submission_id=request_id)
                    event(s, row['channel'], 'Human decision recorded', answer['answer'], 'decision')
                s['jobs'].append(job)
                s['chats']['orchestrator'].append({'id': identifier(), 'role': 'human', 'text': prompt, 'at': now(), 'job_id':job['id']})
                event(s, 'orchestrator', 'Answers saved together', f"{len(rows)} answers saved with one {'held' if paused else 'queued'} follow-up.", 'decision')
                return dict(job), True
            job, created = self.workspace.mutate(slug, record)
            if created and job['status'] == 'queued':
                self._dispatch(slug, job)
            return job

    def review_requirement(self, slug, data):
        """Save a scope decision and queue reconciliation without stopping running work."""
        request_id = text(data.get('request_id'), 'Submission identifier', 100)
        record_id = text(data.get('id'), 'Requirement identifier', 100)
        choice = data.get('choice')
        if choice not in {'prepare', 'accepted', 'needs_review', 'retired'}:
            raise ValueError('Choose a requirement review action')
        note = str(data.get('note', '')).strip()[:12000]
        submitted = {'id': record_id, 'choice': choice, 'note': note}
        if self.workspace.v3:submitted['expected_content_token']=data.get('expected_content_token')
        with self.lock:
            if self.closed:
                raise ValueError('Server is shutting down; your review has not been saved.')
            def record(s):
                from .coordination_inputs import receipt
                previous,submission=receipt(s['jobs'],'requirement_request_id',request_id)
                if previous:
                    prior=submission.get('submitted_review')
                    comparable=submitted if 'expected_content_token' in (prior or {}) else {k:v for k,v in submitted.items() if k!='expected_content_token'}
                    if prior != comparable:
                        raise ValueError('This submission identifier was already used for a different review.')
                    return dict(previous), False
                row = next((r for r in s['requirements'] if r['id'] == record_id), None)
                if not row:
                    raise ValueError('This requirement is unavailable.')
                if data.get('expected_status') != row['status'] or data.get('expected_readiness_at', '') != row.get('readiness_at', ''):
                    raise ValueError('This proposal changed while you were reading. Reopen its context and review the latest version.')
                if self.workspace.v3 and choice!='prepare' and not data.get('expected_content_token'):
                    raise ValueError('Review the exact current requirement content token before recording a scope decision.')
                if data.get('expected_content_token'):
                    from .requirement_amendments import token
                    if data['expected_content_token']!=token(row):
                        raise ValueError('The requirement wording changed. Reopen its current version before reviewing it.')
                if choice == 'accepted' and (row.get('readiness') != 'ready' or row['status'] not in {'proposed', 'needs_review'}):
                    raise ValueError('The team has not prepared this proposal for acceptance. Request a review first.')
                if choice == 'prepare' and any(j['id'] == row.get('review_job_id') and j['status'] in {'queued', 'running', 'held'} for j in s['jobs']):
                    raise ValueError('A review preparation follow-up is already pending.')
                if any(j['status'] == 'stopping' for j in s['jobs']):
                    raise ValueError('Wait for stopping tasks to exit; your review has not been submitted.')
                if sum(j['status'] in {'queued', 'running', 'held'} for j in s['jobs']) >= 16:
                    raise ValueError('The project has 16 pending tasks. Try again when a task finishes.')
                from .requests import input_hold
                paused = bool(input_hold(s)) if self.workspace.v3 else s.get('project_control', {}).get('last_action') == 'pause'
                action = {'prepare': 'Prepare this proposal for human review; explain readiness, unresolved questions, evidence and effects on other work.',
                          'accepted': 'The human accepts this requirement as agreed scope, not as verified completion.',
                          'needs_review': 'The human requests clarification or revision before relying on this requirement.',
                          'retired': 'The human retires this requirement from active scope; preserve its history.'}[choice]
                prompt = (f"Requirement {row['id']}: {row['text']}\n{action}\nHuman note: {note or '(none)'}\n\n"
                          'Review newer human decisions and saved work. Coordinate affected managers after their current '
                          'tasks finish; do not interrupt or duplicate active work. Use review_requirement actions to explain '
                          'readiness. If a scope change needs a new question, explain its effect and supporting evidence.')
                job = {'id': identifier(), 'channel': 'orchestrator', 'prompt': prompt,
                       'status': 'held' if paused else 'queued', 'created_at': now(), 'model': '', 'model_reason': '',
                       'role': 'orchestrator', 'depth': 0, 'parent': None, 'trigger': 'requirement_review',
                       'requirement_request_id': request_id, 'submitted_review': submitted}
                if paused:
                    job['held_at'] = now()
                else:
                    s['project_control'] = {'last_action': 'message', 'at': now()}
                if choice != 'prepare':
                    from .requirement_amendments import remember
                    remember(row, 'Human designer', note or action, request_id)
                    row.update(status=choice, reviewed_at=now(), reviewed_by='Human designer', review_note=note)
                    if choice == 'needs_review':
                        row.update(readiness='draft', review_reason='The human requested clarification or revision.',
                                   open_questions=note, readiness_at=now(), readiness_by='Human designer')
                job=self._enqueue_job(s,job)
                row.update(review_requested_at=now(), review_job_id=job['id'])
                s['chats']['orchestrator'].append({'id': identifier(), 'role': 'human', 'text': prompt, 'at': now(), 'job_id':job['id']})
                event(s, 'requirements', 'Requirement review requested' if choice == 'prepare' else 'Requirement scope reviewed', prompt, 'decision')
                return dict(job), True
            job, created = self.workspace.mutate(slug, record)
            if created and job['status'] == 'queued':
                self._dispatch(slug, job)
            return job

    def recover_context_reviews(self, slug):
        """Explicitly retry unreviewed results after an input-size failure, once."""
        with self.lock:
            if self.closed:
                raise ValueError('Server is shutting down')
            def recover(s):
                if s.get('project_control', {}).get('last_action') == 'stop':
                    raise ValueError('Project was stopped. Start or resume it explicitly before recovering reviews.')
                if any(j['status'] == 'stopping' for j in s['jobs']):
                    raise ValueError('Wait for stopping tasks to exit before recovering reviews.')
                by_id = {j['id']: j for j in s['jobs']}
                failures = [j for j in s['jobs'] if j['channel'] == 'orchestrator'
                            and j['status'] == 'failed' and j.get('review_result_ids')
                            and (j.get('error_kind') == 'context_limit'
                                 or 'Input exceeds the maximum length' in j.get('error', ''))]
                pending = [(j, [by_id[r] for r in j['review_result_ids'] if r in by_id
                                and by_id[r].get('review_job_id') == j['id']
                                and by_id[r]['status'] in {'complete', 'failed'}])
                           for j in failures if not j.get('recovery_job_id')]
                pending = [(j, results) for j, results in pending if results]
                if not pending:
                    existing = next((by_id[j['recovery_job_id']] for j in reversed(failures)
                                     if j.get('recovery_job_id') in by_id), None)
                    if existing:
                        return dict(existing), False
                    raise ValueError('No unreviewed manager results have a context-size failure to recover.')
                for failure, results in pending:
                    for result in results:
                        parent = by_id.get(result.get('parent'))
                        if not parent or parent['channel'] != 'orchestrator':
                            raise ValueError('The saved manager result has no original assignment batch.')
                        result.pop('review_job_id', None)
                        parent.update(review_pending=True, assignment_dispatch_complete=True)
                created = self._queue_manager_review(s)
                first_result = pending[0][1][0]
                review = next((j for j in s['jobs'] if j['id'] == first_result.get('review_job_id')), None)
                if not review or any(result.get('review_job_id') != review['id']
                                     for _, results in pending for result in results):
                    raise ValueError('The review queue is full or these results cannot be recovered together.')
                recovered = review.setdefault('recovers_job_ids', [])
                for failure, _ in pending:
                    failure['recovery_job_id'] = review['id']
                    if failure['id'] not in recovered:
                        recovered.append(failure['id'])
                event(s, 'orchestrator', 'Context-size failures recovered',
                      f'{len(pending)} failed handoff(s) combined in review {review["id"]}. '
                      'Saved manager results are reused; failed reviews remain in history.', 'assignment')
                return dict(review), bool(created)
            review, created = self.workspace.mutate(slug, recover)
            if created and review['status'] == 'queued':
                self._dispatch(slug, review)
            return review

    def continue_task(self, slug, job_id):
        with self.lock:
            state = self.workspace.state_snapshot(slug)
            original = next((j for j in state['jobs'] if j['id'] == job_id), None)
            if not original or original['status'] not in {'failed', 'interrupted'}:
                raise ValueError('Only unfinished failed or interrupted tasks can be continued.')
            existing = next((j for j in state['jobs'] if j.get('resumes_job_id') == job_id), None)
            if existing:
                return existing
            return self.submit(slug, original['channel'],
                               'Continue the unfinished task below. First inspect existing project files and checkpoints. '
                               'Identify what was saved, verify it, and complete only the remaining work. Do not repeat '
                               'completed actions. Reconcile all newer human answers before proceeding.\n\n' + original['prompt'],
                               model=original.get('model', ''), model_reason=original.get('model_reason', ''),
                               role=original['role'], depth=original['depth'], parent=original.get('parent'),
                               trigger='task_continue', resumes_job_id=job_id)

    def submit(self, slug, channel, prompt, *, model='', model_reason='', role='owner', depth=0, parent=None, trigger='chat', resumes_job_id=None, workstream_keys=None):
        from .workspace import channel as validate_channel
        channel, prompt = validate_channel(channel), text(prompt, 'Message', 64000)
        if channel == 'guide':
            if parent or depth or trigger != 'chat':
                raise ValueError('Project Guide accepts independent questions only')
            return self.guide.submit(slug, prompt)
        if channel == 'orchestrator':
            role = 'orchestrator'
        with self.lock:
            if self.closed:
                raise ValueError('Server is shutting down')
            job = {'id': identifier(), 'channel': channel, 'prompt': prompt, 'status': 'queued',
                   'created_at': now(), 'model': model, 'model_reason': model_reason, 'role': role,
                   'depth': depth, 'parent': parent, 'trigger': trigger}
            if resumes_job_id:
                job['resumes_job_id'] = resumes_job_id
            if workstream_keys is not None:
                if not isinstance(workstream_keys,list) or len(workstream_keys)>MAX_WORKSTREAMS or any(not isinstance(k,str) for k in workstream_keys):
                    raise ValueError('Invalid assigned workstreams')
                job['workstream_keys']=list(dict.fromkeys(workstream_keys))
            def enqueue(s):
                from .framework import aligned
                if channel != 'orchestrator' and not aligned(s):
                    raise ValueError('Align the project framework with the orchestrator before starting channel work.')
                if channel != 'orchestrator' and s['framework'].get('needs_coordination_review'):
                    raise ValueError('The orchestrator must review priorities against the aligned framework before channel work starts.')
                if parent:
                    source_job = next((j for j in s['jobs'] if j['id'] == parent), {})
                    if source_job.get('framework_revision', s.get('framework', {}).get('revision')) != s.get('framework', {}).get('revision'):
                        raise ValueError('The project framework changed during this assignment. The orchestrator must review priorities again.')
                job['framework_revision'] = s.get('framework', {}).get('revision', 0)
                paused = s.get('project_control', {}).get('last_action') == 'pause'
                if paused and depth == 0 and trigger != 'task_continue':
                    raise ValueError('Project pause is active. Resume the project before starting a new conversation task; your draft is kept.')
                if any(j['status'] == 'stopping' for j in s['jobs']):
                    raise ValueError('This project is still stopping. Wait for active agents to exit before continuing.')
                if sum(j['status'] in {'queued', 'running', 'held'} for j in s['jobs']) >= 16:
                    raise ValueError('The project already has 16 pending tasks; wait or stop a task first')
                if role != 'worker' and any(j['channel'] == channel and j['status'] in {'queued', 'running'} for j in s['jobs']):
                    raise ValueError('This channel is working. Stop it before redirecting, or wait for its response.')
                if paused:
                    job.update(status='held', held_at=now())
                if resumes_job_id:
                    original = next(j for j in s['jobs'] if j['id'] == resumes_job_id)
                    if workstream_keys is None and 'workstream_keys' in original:
                        job['workstream_keys']=list(original['workstream_keys'])
                    for key in ['review_batches', 'review_result_ids']:
                        if key in original:
                            job[key] = list(original[key])
                    source = next((j for j in s['jobs'] if j['id'] == parent), None)
                    if source and source['channel'] == 'orchestrator':
                        # Explicit human continuation re-enables handoff for the new
                        # result, including after a restart interrupted the old batch.
                        source.update(review_pending=True, assignment_dispatch_complete=True)
                s['jobs'].append(job)
                if depth == 0 and not paused:
                    s['project_control'] = {'last_action': 'start' if trigger == 'project_start' else 'message', 'at': now()}
                s['chats'][channel].append({'id': identifier(), 'role': 'human' if depth == 0 else 'assignment',
                                              'text': 'Start project using our saved progress.' if trigger == 'project_start' else prompt, 'at': now(), 'job_id':job['id']})
                event(s, channel, 'Project started' if trigger == 'project_start' else 'Task assigned' if depth else 'Message sent', prompt, 'assignment')
            self.workspace.mutate(slug, enqueue)
            if job['status'] == 'queued':
                self._dispatch(slug, job)
            return job

    def _dispatch(self, slug, job):
        old=self.stops.get(job['id'])
        if old is not None and not old.is_set():
            for queued_slug,queued_job,_ in self.pending:
                if queued_slug==slug and queued_job['id']==job['id']:queued_job.update(job)
            self._pump()
            return
        stop = threading.Event()
        self.stops[job['id']] = stop
        self.pending.append((slug, job, stop))
        self._pump()

    def _pump(self):
        # A task waiting for its channel must not consume an executor slot.
        if self.closed:
            return
        for entry in list(self.pending):
            slug, job, stop = entry
            if stop.is_set() or self.stops.get(job['id']) is not stop:
                self.pending.remove(entry)
                if self.stops.get(job['id']) is stop:
                    self.stops.pop(job['id'], None)
                continue
        while len(self.active_owners)<self.max_sessions:
            candidates=[entry for entry in self.pending
                if self._slot(entry[0],entry[1]) not in self.active_owners
                and self._ready_to_dispatch(entry[0],entry[1])
                and (self.max_project_sessions is None or self._project_active(entry[0])<self.max_project_sessions)]
            if not candidates:break
            # Prefer projects with fewer occupied slots; equal loads retain queue order.
            entry=min(candidates,key=lambda e:self._project_active(e[0])) if self.max_project_sessions is not None else candidates[0]
            slug,job,stop=entry
            key=self._slot(slug,job)
            self.pending.remove(entry)
            self.active_owners.add(key)
            self.running_jobs[job['id']]={'slug':slug,'job':job}
            self.pool.submit(self._run, slug, job, stop)

    def _run(self, slug, job, stop):
        try:
            self._execute(slug, job, stop)
        finally:
            with self.lock:
                self.active_owners.discard(self._slot(slug,job))
                self.running_jobs.pop(job['id'],None)
                self._queue_runtime_wait(slug,job)
                self._pump()

    def _execute(self, slug, job, stop):
        c = job['channel']
        def update_job(s, **fields):
            next(j for j in s['jobs'] if j['id'] == job['id']).update(fields)
        def emit(kind, data):
            if kind=='report_text' and job.get('v3'):
                from fab_sync.project_registry import write_json
                from .v3_policy import digest
                path=self.workspace.location(slug)/'artifacts/webui/reports/raw'/(job['id']+'-native-'+digest(data['turn_id'])[:20]+'.json')
                write_json(path,{'job_id':job['id'],'turn_id':data['turn_id'],'raw_text':data['text'],'at':now()})
                return
            from .live_store import HOT_FIELDS
            if kind in {'heartbeat', 'activity'} or kind == 'phase' and data and set(data) <= HOT_FIELDS:
                with self.lock:
                    if not stop.is_set():
                        self.workspace.record_progress(slug, job, data if kind == 'phase' else None,
                                                       data if kind == 'activity' else None)
                return
            def write(s):
                update_job(s, last_activity=now())
                if kind == 'assignment':
                    update_job(s, model=data['model'], model_reason=data['reason'])
                    job.update(model=data['model'],model_reason=data['reason'])
                elif kind == 'phase':
                    update_job(s, **data)
                    job.update(data)
                    target=next(j for j in s['jobs'] if j['id']==job['id'])
                    if job.get('v3') and data.get('usage'):
                        target.setdefault('turn_usage',{})[data.get('usage_turn_id') or target.get('codex_turn_id') or 'unidentified']=deepcopy(data['usage'])
                    if job.get('v3') and data.get('codex_turn_id'):
                        if data['codex_turn_id'] not in target.setdefault('turn_ids',[]):target['turn_ids'].append(data['codex_turn_id'])
                    if data.get('runtime_instance'):
                        attempt=deepcopy(data['runtime_instance'])
                        if not any(r['id']==attempt['id'] for r in target.setdefault('runtime_attempts',[])):
                            target['runtime_attempts'].append(attempt)
                    if data.get('runtime_release'):
                        release=data['runtime_release']
                        attempt=next((r for r in target.get('runtime_attempts',[]) if r['id']==release['instance_id']),None)
                        if attempt is not None:attempt['release']=deepcopy(release)
                    if data.get('codex_turn_id'):
                        instance_id=target.get('runtime_instance',{}).get('id')
                        attempt=next((r for r in target.get('runtime_attempts',[]) if r['id']==instance_id),None)
                        if attempt is not None:attempt['codex_turn_id']=data['codex_turn_id']
                    if data.get('turn_started_at'):
                        from .runtime_wait import resolved
                        resolved(s,next(j for j in s['jobs'] if j['id']==job['id']))
                    if data.get('session_id') and job.get('v3'):
                        if job.get('outcome_key'):s['outcomes'][job['outcome_key']]['session_id']=data['session_id']
                        elif c=='orchestrator':s['orchestrator_session_id']=data['session_id']
                elif kind=='subagents':
                    from .agent_activity import record
                    target=next(j for j in s['jobs'] if j['id']==job['id'])
                    record(target,data['items']);job['subagents']=deepcopy(target['subagents'])
                elif kind=='owner_status':
                    from .communications import owner_status
                    target=next(j for j in s['jobs'] if j['id']==job['id'])
                    owner_status(s,target,data)
                    job['owner_acceptance']=deepcopy(target.get('owner_acceptance'))
                    if target.get('effort_estimate'):job['effort_estimate']=deepcopy(target['effort_estimate'])
                elif kind == 'activity':
                    event(s, c, data['title'], data.get('detail', ''))
            with self.lock:
                if not stop.is_set():
                    self.workspace.mutate(slug, write)
        try:
            if stop.is_set():
                return
            def start(s):
                from .framework import aligned
                record = next(j for j in s['jobs'] if j['id'] == job['id'])
                if record['status'] != 'queued':
                    return dict(record)
                control=s.get('project_control',{}).get('last_action')
                if record.get('v3') and control in {'pause','stop'}:
                    record.update(status='held' if control=='pause' else 'cancelled')
                    record['held_at' if control=='pause' else 'finished_at']=now()
                    return dict(record)
                if c != 'orchestrator' and not job.get('outcome_key') and not aligned(s):
                    raise ValueError('Project framework alignment is required before channel work can run.')
                record['framework_revision'] = s.get('framework', {}).get('revision', 0)
                self._prepare_outcome(s,record)
                update_job(s, status='running', started_at=now())
                event(s, c, 'Agent session started', f"{job['role'].title()} · project research, file work and coordination")
                return dict(record)
            with self.lock:
                if stop.is_set():
                    return
                job.update(self.workspace.mutate(slug, start))
            if job['status']!='running':return
            starting_state = self.workspace.execution_snapshot(slug) if job.get('v3') else self.workspace.snapshot(slug)
            starting_state['published_methods'] = self.workspace.published_methods()
            result = self._produce_result(starting_state, job, emit, stop)
            if stop.is_set():
                return
            if job.get('v3'):
                from fab_sync.project_registry import write_json
                write_json(self.workspace.location(slug)/'artifacts/webui/reports'/(job['id']+'.json'),result)
                from .reviews import normalize_web_references
                normalized=normalize_web_references(result)
                if normalized:emit('phase',{'reference_normalizations':normalized})
            self._validate(result, job)
            released_framework_jobs = []
            needs_dependency_review = False
            review_delivery_blocked = False
            def finish(s):
                nonlocal needs_dependency_review, review_delivery_blocked
                self._check_result_context(s,job)
                from .documents import resolve
                from .external import apply_record
                from .framework import review as review_framework, deliver_review
                for update in result.get('external_updates', []):
                    apply_record(s,update,self.workspace.location(slug),actor=f'{c} manager' if c!='orchestrator' else 'Orchestrator',job_id=job['id'])
                for key in ('decisions','request_updates','requirements','requirement_reviews','method_observations','method_revisions','artifact_descriptions'):
                    for item in result.get(key,[]):
                        for ref in item.get('references',[])+item.get('relationships',[]):
                            if ref['kind']=='document':resolve(s,ref['target'])
                update_job(s, status='complete', finished_at=now(), assignments=result['assignments'],
                           result_status=result['status'], headline=result['headline'],
                           summary=result['summary'], detail=result['detail'])
                from .agent_activity import finish as finish_children
                finish_children(next(j for j in s['jobs'] if j['id']==job['id']))
                if c == 'orchestrator':
                    if result['assignments']:
                        update_job(s, review_pending=not job.get('v3'), assignment_dispatch_complete=False, assignment_errors=[])
                    else:
                        s['coordination_outcome'] = {'job_id':job['id'], 'at':now(), 'status':result['status'],
                                                     'headline':result['headline'], 'summary':result['summary']}
                s['chats'][c].append({'id': identifier(), 'role': 'assistant', 'text': result['summary'],
                                      'headline': result['headline'], 'detail': result['detail'], 'at': now(), 'job_id':job['id']})
                from .reviews import is_progress_note, review_metadata
                for note in result.get('progress_notes', []):
                    event(s, c, 'Progress note', note)
                for requirement in result['requirements']:
                    if is_progress_note(requirement['text']):
                        event(s, c, 'Progress note', requirement['text'])
                        continue
                    if not any(r['text'] == requirement['text'] for r in s['requirements']):
                        at = now()
                        s['requirements'].append({**requirement, 'id': identifier(), 'status': 'proposed', 'source': c,
                                                  'created_at': at, **review_metadata(requirement, c, at),
                                                  'source_report': {k: result[k] for k in ['headline', 'summary', 'detail']}})
                for review in result.get('requirement_reviews', []):
                    row = next((r for r in s['requirements'] if r['id'] == review['id']), None)
                    if row and row['status'] in {'proposed', 'needs_review'}:
                        started = next(j for j in s['jobs'] if j['id'] == job['id']).get('started_at', job['created_at'])
                        if max(row.get('reviewed_at', ''), row.get('review_requested_at', '')) > started:
                            event(s, c, 'Readiness update deferred',
                                  f"{row['text']}\nNewer human feedback takes precedence. The queued follow-up will reassess readiness.")
                            continue
                        row.update(review_metadata(review, c, now()))
                        event(s, c, 'Requirement review prepared', f"{row['text']}\n{review['review_reason']}")
                for suggestion in result['suggestions']:
                    s['suggestions'].append({**suggestion, 'id': identifier(), 'status': 'pending', 'channel': c, 'at': now()})
                from .design import observe_method, save_artifact
                from .workspace import safe_file, ARTIFACT_EXTENSIONS
                for observation in result.get('method_observations', []):
                    observe_method(s, observation, c, job['id'])
                for index, proposal in enumerate(result.get('method_revisions', [])):
                    s.setdefault('method_revision_outbox', []).append({'id':f'{slug}:{job["id"]}:{index}',
                        'job_id':job['id'],'actor':f'{c} {job["role"]}' if c!='orchestrator' else 'Orchestrator',
                        'proposal':proposal,'status':'pending'})
                from .sketchbook import add as add_scrap
                for note in result.get('sketchbook_notes', []):
                    add_scrap(s, note, self.workspace.location(slug), actor=f'{c} agent', job_id=job['id'])
                for description in result.get('artifact_descriptions', []):
                    try:
                        path = safe_file(self.workspace.location(slug), description['path'])
                        if path.suffix.lower() not in ARTIFACT_EXTENSIONS:
                            raise ValueError('Unsupported artifact')
                    except (ValueError, OSError):
                        event(s, c, 'Artifact description needs a source file', description['path'])
                        continue
                    save_artifact(s, description, c, job_id=job['id'], project=self.workspace.location(slug))
                previous_scopes={k:r['scope_revision'] for k,r in s.get('outcomes',{}).items()}
                delivery = deliver_review(s, result, job, self.workspace.location(slug),retry=bool(job.get('v3')))
                if delivery:
                    update_job(s, framework_review_delivery=deepcopy(delivery))
                if delivery and delivery['status'] == 'blocked':
                    review_delivery_blocked = True
                    if result['assignments']:
                        update_job(s, assignment_dispatch_complete=True, assignment_errors=[
                            {'outcome_keys':a.get('workstream_keys',[]), 'error':'The framework review delivery is blocked.'}
                            for a in result['assignments']])
                    s['chats'][c].append({'id':identifier(), 'role':'assistant', 'at':now(), 'job_id':job['id'],
                        'headline':'Review delivery needs attention',
                        'text':'Completed work is saved, but the proposed framework and its review requests could not be saved together. '
                               + delivery['error']})
                    if c == 'orchestrator':
                        s['coordination_outcome'] = {'job_id':job['id'], 'at':now(), 'status':'blocked',
                        'headline':'Framework review delivery needs attention', 'summary':delivery['error']}
                elif result.get('coordination_plans') or result.get('coordination_patches') or result.get('outcome_amendment_reviews'):
                    from .coordination import ready_unassigned
                    unassigned = ready_unassigned(s, result['assignments'])
                    if unassigned:
                        detail = 'Ready work was not assigned: ' + '; '.join(w['title'] for w in unassigned)
                        s['coordination_outcome'] = {'job_id':job['id'],'at':now(),'status':'active',
                            'headline':'Dependency review needs an assignment', 'summary':detail}
                        event(s,'orchestrator','Ready work needs coordination',detail)
                        # V2 checkpoint and idle reconciliations already have a
                        # durable, bounded return path; don't create a second one.
                        needs_dependency_review = (job.get('trigger') not in {'dependency_review','execution_reconciliation'}
                            and not job.get('review_for'))
                if not review_delivery_blocked:
                    for tracking in result.get('framework_reviews', []):
                        try:
                            released_framework_jobs.extend(review_framework(s, tracking, job))
                        except ValueError as exc:
                            if job.get('v3'):raise
                            event(s, c, 'Framework review deferred', str(exc))
                from .requests import view as request_view
                missing = [d for d in s['decisions'] if request_view(s, d)['assessment_needed']]
                if c == 'orchestrator' and missing:
                    event(s, c, 'Human responses need team assessment', '; '.join(d['headline'] for d in missing), 'decision')
                event(s, c, result['headline'], result['summary'], 'decision' if result['decisions'] else 'update')
                self._after_outcome_result(s,result,job,review_delivery_blocked,previous_scopes)
                if job['parent']:
                    # Follow-up assessments report as the orchestrator; outcome
                    # owners are identified by their stable outcome key.
                    reporter = 'Orchestrator' if c == 'orchestrator' else job.get('owner_label') or 'Outcome owner'
                    event(s, 'orchestrator', f'{reporter} reported back', result['summary'])
                return self._queue_manager_review(s)
            with self.lock:
                # A held task may have been re-dispatched before its old queued
                # future exits. That old future must never alter the new session.
                if self.stops.get(job['id']) is not stop:
                    return
                if stop.is_set():
                    return
                review = self.workspace.mutate(slug, finish)
                if job.get('v3'):self.workspace.deliver_knowledge(slug)
                else:self.workspace.deliver_method_revisions(slug)
                self._deliver_outcome_followups(slug)
                for released in released_framework_jobs:
                    self._dispatch(slug, released)
                if review and review['status'] == 'queued':
                    self._dispatch(slug, review)
                for assignment in ([] if review_delivery_blocked or job.get('v3') else result['assignments']):
                    if stop.is_set() or self.closed:
                        break
                    try:
                        self.submit(slug, 'owner', assignment['task'], model=assignment['model'],
                                    model_reason=assignment['model_reason'], role='manager',
                                    depth=job['depth'] + 1, parent=job['id'],workstream_keys=assignment.get('workstream_keys'))
                    except ValueError as exc:
                        def assignment_failed(s):
                            row = next(j for j in s['jobs'] if j['id'] == job['id'])
                            row['assignment_errors'].append({'channel':'owner', 'error':str(exc)})
                            event(s, c, 'Assignment needs attention', str(exc), 'error')
                        self.workspace.mutate(slug, assignment_failed)
                if result['assignments']:
                    self.workspace.mutate(slug, lambda s:update_job(s, assignment_dispatch_complete=True))
                if needs_dependency_review and not stop.is_set() and not self.closed:
                    try:
                        self.submit(slug,'orchestrator',
                            'Correct the saved coordination plan: ready work was left unassigned. Review actual '
                            'dependencies and accepted scope, then assign useful independent work with bounded '
                            'outcomes or explicitly defer it with a goal/resource rationale and review condition. '
                            'Make every human prerequisite actionable. Do not repeat completed work or retry '
                            'stopped/timed-out tasks. This is one bounded repair, not an automatic retry loop.',
                            trigger='dependency_review',depth=1)
                    except ValueError as exc:
                        self.workspace.mutate(slug,lambda s:event(s,'orchestrator','Dependency review awaits coordination',str(exc)))
        except Exception as exc:
            with self.lock:
                if not stop.is_set():
                    def fail(s):
                        record=next(j for j in s['jobs'] if j['id']==job['id'])
                        if self._defer_runtime_error(s,record,exc):
                            return None
                        if record.get('runtime_wait'):
                            from .runtime_wait import cancelled
                            cancelled(s,record)
                            record['runtime_wait'].update(state='blocked',retry_at=None)
                        update_job(s, status='failed', error=str(exc)[:4000], error_kind=getattr(exc, 'kind', 'agent_error'), finished_at=now())
                        from .agent_activity import finish as finish_children
                        finish_children(next(j for j in s['jobs'] if j['id']==job['id']))
                        if job.get('outcome_key'):
                            s['outcomes'][job['outcome_key']]['status']='blocked'
                        event(s, c, 'Agent could not finish', str(exc)[:4000], 'error')
                        return self._queue_manager_review(s)
                    review = self.workspace.mutate(slug, fail)
                    if review and review['status'] == 'queued':
                        self._dispatch(slug, review)
        finally:
            with self.lock:
                if self.stops.get(job['id']) is stop:
                    self.stops.pop(job['id'], None)
                    def settle(s):
                        if stop.is_set():
                            job_record = next(j for j in s['jobs'] if j['id'] == job['id'])
                            if job_record['status'] == 'stopping':
                                job_record.update(status='cancelled', finished_at=now())
                                from .agent_activity import finish as finish_children
                                finish_children(job_record)
                                event(s, c, 'Agent stopped', 'The session has exited; no further work will be dispatched.')
                        review = self._queue_manager_review(s)
                        self._finish_pause(s)
                        return review
                    review = self.workspace.mutate(slug, settle)
                    if review and review['status'] == 'queued':
                        self._dispatch(slug, review)

    def _validate(self, result, job):
        if not isinstance(result, dict):
            raise ValueError('Agent response must be an object')
        for key in ['headline', 'summary', 'detail']:
            if not isinstance(result.get(key), str):
                raise ValueError(f'Agent response is missing {key}')
        if result.get('status') not in {'active', 'needs_input', 'complete', 'blocked'}:
            raise ValueError('Agent returned an invalid status')
        for key in ('framework_proposals', 'framework_reviews', 'coordination_plans', 'coordination_patches'):
            rows = result.get(key, [])
            if not isinstance(rows, list) or len(rows) > 1 or any(not isinstance(r, dict) for r in rows):
                raise ValueError('Invalid framework updates')
            if rows and job['channel'] != 'orchestrator':
                raise ValueError('Only the orchestrator maintains the project framework')
        from .requests import validate_update
        request_updates = result.get('request_updates', [])
        if not isinstance(request_updates, list) or len(request_updates) > 32:
            raise ValueError('Invalid human request assessments')
        if request_updates and job['channel'] != 'orchestrator' and not job.get('outcome_key'):
            raise ValueError('Only the orchestrator assesses human requests')
        for update in request_updates:
            validate_update(update)
        updates=result.get('external_updates',[])
        if not isinstance(updates,list) or len(updates)>20 or any(not isinstance(u,dict) for u in updates):
            raise ValueError('Invalid external record updates')
        for key, fields in [('decisions', ['headline', 'summary', 'detail']), ('requirements', ['text', 'verification']),
                            ('suggestions', ['title', 'reason', 'reference']), ('assignments', ['task', 'model', 'model_reason'])]:
            if not isinstance(result.get(key), list) or len(result[key]) > (32 if key=='assignments' and job.get('v3') else 20):
                raise ValueError(f'Invalid agent {key}')
            for row in result[key]:
                if not isinstance(row, dict):
                    raise ValueError(f'Invalid {key} entry')
                for field in fields:
                    if not isinstance(row.get(field), str):
                        raise ValueError(f'Invalid {key} field: {field}')
                if key == 'decisions' and (not isinstance(row.get('options'), list) or any(not isinstance(o, str) for o in row['options'])):
                    raise ValueError('Invalid decision options')
        from .reviews import validate_references, validate_review
        notes = result.get('progress_notes', [])
        if not isinstance(notes, list) or len(notes) > 30 or any(not isinstance(n, str) for n in notes):
            raise ValueError('Invalid progress notes')
        reviews = result.get('requirement_reviews', [])
        if not isinstance(reviews, list) or len(reviews) > 30:
            raise ValueError('Invalid requirement reviews')
        for row in reviews:
            if not isinstance(row, dict) or not isinstance(row.get('id'), str):
                raise ValueError('Invalid requirement review identifier')
            validate_review(row)
        for row in result['requirements']:
            if 'record_type' in row and row['record_type'] != 'product_requirement':
                raise ValueError('Requirements must describe product outcomes or constraints')
            if 'readiness' in row:
                validate_review(row)
        for row in result['decisions']:
            if row.get('timing', 'now') not in {'now','next_access','event'} or not isinstance(row.get('when',''),str):
                raise ValueError('Invalid human request timing')
            validate_references(row.get('references', []))
            from .requests import instruction_targets
            instruction_targets(row.get('instruction_targets',[]),row.get('references',[]))
        from .design import validate_artifact, validate_observation
        from .method_revisions import validate as validate_method_revision
        revisions = result.get('method_revisions', [])
        if not isinstance(revisions,list) or len(revisions)>40:
            raise ValueError('Invalid method_revisions')
        for proposal in revisions:
            validate_method_revision(proposal)
        from .sketchbook import validate_fragment
        notes = result.get('sketchbook_notes', [])
        if not isinstance(notes, list) or len(notes) > 3:
            raise ValueError('Use at most three short sketchbook notes')
        for note in notes:
            validate_fragment(note, agent=True)
        for key, validate in [('artifact_descriptions', validate_artifact), ('method_observations', validate_observation)]:
            rows = result.get(key, [])
            if not isinstance(rows, list) or len(rows) > 40:
                raise ValueError(f'Invalid {key}')
            for row in rows:
                if not isinstance(row, dict):
                    raise ValueError(f'Invalid {key} entry')
                validate(row)
        assignments = result['assignments']
        for assignment in assignments:
            if 'workstream_keys' in assignment and (not isinstance(assignment['workstream_keys'],list)
                    or len(assignment['workstream_keys'])>MAX_WORKSTREAMS or any(not isinstance(k,str) for k in assignment['workstream_keys'])):
                raise ValueError('Invalid assigned workstreams')
        if assignments and job['channel'] != 'orchestrator':
            raise ValueError('Only the orchestrator can queue outcome assignments; owners use native subagents within their session')
        if len(assignments) > 32:
            raise ValueError('Too many assignments')
        for a in assignments:
            text(a['task'], 'Assignment')
            text(a['model_reason'], 'Model selection reason')

    def cancel(self, slug, job_id):
        if any(j['id'] == job_id for j in self.workspace.state_snapshot(slug).get('guide_jobs', [])):
            return self.guide.cancel(slug, job_id)
        with self.lock:
            def mark(s):
                job = next(j for j in s['jobs'] if j['id'] == job_id)
                if job['status'] not in {'queued', 'running', 'held'}:
                    raise ValueError('This task is no longer running')
                self._mark_stopped(s, job)
                event(s, job['channel'], 'Task stopped by human designer', 'Send a new message to redirect the manager.')
                return self._queue_manager_review(s)
            review = self.workspace.mutate(slug, mark)
            if job_id in self.stops:
                self.stops[job_id].set()
            if review and review['status'] == 'queued':
                self._dispatch(slug, review)

    def close(self):
        self.discussion.close()
        self.guide.close()
        with self.lock:
            self.closed = True
            for stop in self.stops.values():
                stop.set()
        self.pool.shutdown(wait=True, cancel_futures=True)
