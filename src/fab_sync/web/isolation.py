"""V2 integration denial and value-free MCP inventory diagnostics."""
import hashlib
import re
import time
from pathlib import Path

from ..app_server import AppServerError
from ..bambu_tools import NAMES as BAMBU_TOOLS
from ..capability_mcp import BLENDER_PACKAGE_TOOLS

SECTIONS = ('mcp_servers', 'plugins', 'apps')
WEB_TOOLS=('open_url','assignment_status')
PROJECT_WAIT_TOOL='project_wait_review'
CAPABILITIES={'fabsync_resources':('search_resources','read_resource'),'fabsync_knowledge':('search_knowledge','read_knowledge'),'fabsync_web':(*WEB_TOOLS,PROJECT_WAIT_TOOL),
              'fabsync_bambu':BAMBU_TOOLS,
              'workshop':('list_capabilities','read_workshop_state','search_resources','request_tool_search','submit_print_request','submit_assembly_request','submit_purchase_request','send_message','get_request','get_updates'),
              'fabsync_connector':('status','prepare_dispatch','submit_dispatch'),
              'fabsync_blender':('create_model','create_scene','render_scene','encode_video',*BLENDER_PACKAGE_TOOLS)}


def approved_tools(job,project_slug=None):
    """Public reading for agents; digital modeling only for an outcome owner."""
    if job.get('channel')=='discussion':
        if job.get('phase')=='report':return {}
        return {'fabsync_web':('open_url',),'fabsync_knowledge':CAPABILITIES['fabsync_knowledge'],'fabsync_resources':CAPABILITIES['fabsync_resources']}
    if job.get('channel')=='guide' and job.get('trigger') in {'project_map','reading_document'}:return {}
    result={'fabsync_web':WEB_TOOLS}
    if job.get('v3') and job.get('channel')!='guide':
        if job.get('channel')=='orchestrator' and not job.get('outcome_key'):
            result['fabsync_web']+= (PROJECT_WAIT_TOOL,)
        result['fabsync_knowledge']=CAPABILITIES['fabsync_knowledge']
        result['fabsync_resources']=CAPABILITIES['fabsync_resources']
        result['workshop']=CAPABILITIES['workshop']
    if not job.get('v3') and project_slug=='auto-phone-booth-6' and (job.get('channel')=='orchestrator' or job.get('outcome_key')=='native-photo-mac-validation'):
        result['fabsync_connector']=CAPABILITIES['fabsync_connector']
    if job.get('outcome_key') and job.get('channel') not in {'guide','orchestrator'}:
        result['fabsync_blender']=tuple(tool for tool in CAPABILITIES['fabsync_blender']
                                        if job.get('v3') or tool not in BLENDER_PACKAGE_TOOLS)
        if job.get('v3'):result['fabsync_bambu']=CAPABILITIES['fabsync_bambu']
    return result


def capability_overrides(allowed,output_root=None,capability_context=None):
    result={}
    script=Path(__file__).resolve().parents[1]/'capability_mcp.py'
    for server,tools in (allowed or {}).items():
        if not tools or len(set(tools))!=len(tools) or not set(tools).issubset(CAPABILITIES.get(server, ())):
            raise ValueError('Unknown approved capability.')
        if server in {'fabsync_blender','fabsync_bambu'} and output_root is None:
            raise ValueError('Digital editing needs an outcome-owner output directory.')
        args=['-i','PATH=/usr/bin:/bin','HOME=/nonexistent','/usr/bin/python3','-I',str(script),
              '--kind','web' if server=='fabsync_web' else 'blender']
        if server=='fabsync_bambu':
            args=['-i','PATH=/usr/bin:/bin','HOME=/nonexistent','/usr/bin/python3','-I',str(script.with_name('bambu_launcher.py')),
                  '--output-root',str(Path(output_root).resolve())]
        elif server=='workshop':
            context=capability_context or {}
            if not context.get('slug') or not context.get('actor_task_id') or not context.get('project_path'):
                raise ValueError('Workshop requires an application-bound project, task and project path.')
            args=['-i','PATH=/usr/bin:/bin','HOME=/nonexistent','/usr/bin/python3','-I',str(script.with_name('workshop_mcp.py')),
                '--project',context['slug'],'--task',context['actor_task_id'],'--project-root',context['project_path']]
            if context.get('workshop_pilot') is True:
                args.append('--recipient-pilot')
        elif server in {'fabsync_knowledge','fabsync_resources'}:
            context=capability_context or {}
            if not context.get('knowledge_root'):raise ValueError('Read-only shared data access requires an application-bound root.')
            args=['-i','PATH=/usr/bin:/bin','HOME=/nonexistent','/usr/bin/python3','-I',str(script.with_name('knowledge_mcp.py' if server=='fabsync_knowledge' else 'resource_mcp.py')),
                '--root',str(Path(context['knowledge_root']).resolve())]
        elif server=='fabsync_connector':
            context=capability_context or {}
            if context.get('slug')!='auto-phone-booth-6' or not context.get('actor_task_id'):
                raise ValueError('Connector capability requires an application-bound Booth 6 job.')
            args=['-i','PATH=/usr/bin:/bin','HOME=/nonexistent','/usr/bin/python3','-I',str(script.with_name('connector_mcp.py')),
                  '--slug',context['slug'],'--actor-task-id',context['actor_task_id']]
        elif output_root is not None:args+=['--output-root',str(Path(output_root).resolve())]
        if server=='fabsync_blender' and set(tools).intersection(BLENDER_PACKAGE_TOOLS):
            context=capability_context or {}
            if not all(context.get(k) for k in ('slug','project_path','knowledge_root')):
                raise ValueError('Blender revisions require an application-bound project and outcome owner.')
            args+=['--project-root',context['project_path'],'--project-slug',context['slug'],
                   '--app-root',context['knowledge_root']]
        if server=='fabsync_web' and PROJECT_WAIT_TOOL in tools:
            context=capability_context or {}
            if not context.get('project_path') or not context.get('actor_task_id'):
                raise ValueError('Project wait review requires an application-bound project and task.')
            args+=['--project-root',context['project_path'],'--orchestrator-task',context['actor_task_id']]
        prefix='mcp_servers.'+server+'.'
        result.update({prefix+'enabled':True,prefix+'command':'/usr/bin/env',prefix+'args':args,
            prefix+'cwd':str(script.parent),prefix+'enabled_tools':list(tools),prefix+'disabled_tools':[],
            prefix+'required':True,prefix+'startup_timeout_sec':30,
            prefix+'tool_timeout_sec':120 if server=='fabsync_web' else 200,
            prefix+'default_tools_approval_mode':'approve'})
    return result


def validate_catalog(catalog,allowed,disabled=(),*,workshop_pilot=False):
    """Exact server/tool/schema inventory; unexpected or missing tools stop work."""
    from ..capability_mcp import WEB_SCHEMA,ASSIGNMENT_STATUS_SCHEMA,PROJECT_WAIT_REVIEW_SCHEMA,blender_tools
    from ..bambu_tools import SCHEMAS as BAMBU_SCHEMAS
    from ..connector_mcp import SCHEMAS as CONNECTOR_SCHEMAS
    from .knowledge_contract import SEARCH,READ
    from .physical_resources import SEARCH as RESOURCE_SEARCH,READ as RESOURCE_READ
    from ..workshop_contract import PILOT_SCHEMAS, SCHEMAS as WORKSHOP_SCHEMAS
    schemas={'fabsync_bambu':BAMBU_SCHEMAS,'workshop':PILOT_SCHEMAS if workshop_pilot else WORKSHOP_SCHEMAS,'fabsync_knowledge':{'search_knowledge':SEARCH,'read_knowledge':READ},'fabsync_connector':CONNECTOR_SCHEMAS,'fabsync_web':{'open_url':WEB_SCHEMA,'assignment_status':ASSIGNMENT_STATUS_SCHEMA,PROJECT_WAIT_TOOL:PROJECT_WAIT_REVIEW_SCHEMA},
             'fabsync_resources':{'search_resources':RESOURCE_SEARCH,'read_resource':RESOURCE_READ},
             'fabsync_blender':{tool.name:tool.input_schema for tool in blender_tools(None)}}
    error='The approved MCP capability inventory is missing, malformed or unexpectedly changed; no model turn was started.'
    if not isinstance(catalog,dict) or catalog.get('nextCursor') or not isinstance(catalog.get('data'),list):
        raise AppServerError(error)
    seen=set()
    for server in catalog['data']:
        if not isinstance(server,dict):raise AppServerError(error)
        name=server.get('name');tools=server.get('tools')
        # Codex can retain status rows for explicitly disabled inherited
        # servers after resume. They must be known denied names with zero tools;
        # an unknown server or any exposed capability still fails closed.
        if name in disabled and name not in allowed and tools=={}:
            if name in seen:raise AppServerError(error)
            seen.add(name);continue
        if name not in allowed or name in seen or not isinstance(tools,dict) or set(tools)!=set(allowed[name]):
            raise AppServerError(error)
        for tool,definition in tools.items():
            if not isinstance(definition,dict) or definition.get('inputSchema')!=schemas[name][tool]:
                raise AppServerError(error)
        seen.add(name)
    if not set(allowed).issubset(seen):raise AppServerError(error)


def integration_inventory(config, prior=None, installed_plugins=(), plugin_mcp_servers=()):
    result = {section: set((prior or {}).get(section, [])) for section in SECTIONS}
    for section in SECTIONS:
        result[section].update((config.get(section) or {}).keys())
    result['plugins'].update(installed_plugins)
    result['mcp_servers'].add('codex_apps')
    result['apps'].add('_default')
    result = {section: sorted(names) for section, names in result.items()}
    servers = set((prior or {}).get('plugin_mcp_servers', [])) | set(plugin_mcp_servers)
    for plugin in (config.get('plugins') or {}).values():
        servers.update((plugin.get('mcp_servers') or {}).keys())
    result['plugin_mcp_servers'] = sorted(servers)
    return result


def installed_plugin_ids(response):
    """Only installed effective IDs, never marketplace content/config/auth values.

    Discovery errors or incomplete shapes fail closed before any thread/turn.
    Include disabled installed plugins as well: this is a deny inventory.
    """
    error = 'Effective plugin inventory is incomplete; no model turn was started.'
    if not isinstance(response, dict) or response.get('marketplaceLoadErrors'):
        raise AppServerError(error)
    markets = response.get('marketplaces')
    if not isinstance(markets, list):
        raise AppServerError(error)
    ids = set()
    for market in markets:
        if not isinstance(market, dict) or not isinstance(market.get('plugins'), list):
            raise AppServerError(error)
        for plugin in market['plugins']:
            if not isinstance(plugin, dict) or type(plugin.get('installed')) is not bool:
                raise AppServerError(error)
            if plugin['installed']:
                name = plugin.get('id')
                if not isinstance(name, str) or not re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_.@+-]{0,199}', name):
                    raise AppServerError(error)
                ids.add(name)
    return sorted(ids)


def effective_integration_inventory(client, config, cwds, prior=None):
    """Refresh on each invocation and again before thread start/resume.

    Config keys alone omit installed remote plugins populated asynchronously.
    Catalog requests only read metadata; never invoke a tool.
    Do not retain the full remote catalog, descriptions or connection metadata.
    """
    response = client.request('plugin/list',
                              {'cwds': sorted({str(path) for path in cwds}), 'forceRefetch': False},
                              deadline=time.monotonic() + 60)
    plugins = installed_plugin_ids(response)
    # Remote/workspace-managed plugin enablement can ignore plugins.ID.enabled.
    # Enumerate the materialized server names as well, including servers that
    # currently have no callable tools (for example because auth is missing).
    # The catalog does not identify owning plugins. Deny every observed name
    # under every installed plugin; these are restrictive overrides only.
    servers = set()
    cursor = None
    seen = set()
    while True:
        params = {'detail': 'toolsAndAuthOnly', 'limit': 100}
        if cursor:
            params['cursor'] = cursor
        catalog = client.request('mcpServerStatus/list', params,
                                 deadline=time.monotonic() + 60)
        error = 'Effective MCP server inventory is incomplete; no model turn was started.'
        if not isinstance(catalog, dict) or not isinstance(catalog.get('data'), list):
            raise AppServerError(error)
        for server in catalog['data']:
            name = server.get('name') if isinstance(server, dict) else None
            if not isinstance(name, str) or not re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_-]{0,199}', name):
                raise AppServerError(error)
            servers.add(name)
        cursor = catalog.get('nextCursor')
        if not cursor:
            break
        if not isinstance(cursor, str) or cursor in seen or len(seen) >= 15:
            raise AppServerError(error)
        seen.add(cursor)
    return integration_inventory(config, prior, plugins, servers)


def isolation_overrides(inventory,allowed=None,output_root=None,capability_context=None):
    """Deny inherited integrations, then add only application-owned capabilities."""
    inventory = integration_inventory({}, inventory)
    result = {section + '.' + name + '.enabled': False
              for section in SECTIONS for name in inventory[section]}
    # Workspace-managed plugins can ignore per-plugin enablement. Disable their
    # runtime as well; the application-owned MCP servers remain available.
    for feature in ('apps', 'plugins', 'computer_use', 'browser_use', 'in_app_browser'):
        result[f'features.{feature}'] = False
    for plugin in inventory['plugins']:
        for server in inventory['plugin_mcp_servers']:
            result[f'plugins.{plugin}.mcp_servers.{server}.enabled'] = False
    result.update(capability_overrides(allowed,output_root,capability_context))
    return result


def _identifier(value):
    # Inventory identifiers only. Never emit URLs, auth/status payloads, schemas,
    # descriptions, configured commands, environment values, or cursor content.
    value = str(value)
    if re.fullmatch(r'[A-Za-z_][A-Za-z0-9_.@+-]{0,159}', value):
        return value
    return 'redacted-' + hashlib.sha256(value.encode()).hexdigest()[:16]


def catalog_diagnostic(catalog):
    result = {'schema': 'v2-mcp-inventory-1', 'servers': [],
              'has_next_cursor': bool(catalog.get('nextCursor'))}
    for server in catalog.get('data', []):
        tools = server.get('tools') or {}
        # The documented response is a map; unknown shapes remain blocked by the
        # existing guard and reveal only a count/type, never arbitrary values.
        names = sorted(_identifier(name) for name in tools) if isinstance(tools, dict) else []
        result['servers'].append({'name': _identifier(server.get('name', 'unknown')),
                                  'tool_count': len(tools), 'tool_names': names,
                                  'tool_shape': type(tools).__name__})
    result['server_count'] = len(result['servers'])
    return result
