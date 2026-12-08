"""Exercise the real runtime and MCP catalog without starting a model turn."""
from pathlib import Path
import json
import sys
import time

ROOT = Path('/home/yucblob/src/fab_sync_v3')
sys.path.insert(0, str(ROOT / 'src'))
from fab_sync.web.agents import GuideClient, CoordinationClient, verify_project_access, verify_owner_boundary
from fab_sync.web.isolation import effective_integration_inventory, approved_tools, isolation_overrides, validate_catalog, catalog_diagnostic


def main():
    project = Path('/home/yucblob/src/fab_sync_v3_projects/auto-photo-booth-9')
    directory = project / 'artifacts/coordination'
    binary = '/home/yucblob/.local/bin/codex'
    with GuideClient(project_root=ROOT, run_root=directory, codex_binary=binary, timeout=60) as discovery:
        discovery.initialize()
        config = discovery.request('config/read', {'includeLayers':False}, deadline=time.monotonic()+60).get('config', {})
        inventory = effective_integration_inventory(discovery, config, [ROOT, directory])
    allowed = approved_tools({'channel':'orchestrator','v3':True}, 'auto-photo-booth-9')
    context = {'slug':'auto-photo-booth-9','actor_task_id':'runtime-probe-no-model',
               'project_path':str(project),'knowledge_root':str(ROOT)}
    instance = CoordinationClient(project_root=ROOT, run_root=directory, codex_binary=binary, timeout=60)
    instance.disabled_integrations = inventory
    instance.approved_integrations = allowed
    instance.capability_output_root = str(directory)
    instance.capability_context = context
    policy = {'type':'workspaceWrite','writableRoots':[str(directory)],'networkAccess':False,'excludeTmpdirEnvVar':True,'excludeSlashTmp':True}
    with instance as client:
        client.initialize()
        access = verify_project_access(client, directory, policy)
        boundary = verify_owner_boundary(client, project, directory, policy)
        thread = client.request('thread/start', {'cwd':str(directory),'ephemeral':True,'approvalPolicy':'never','sandbox':'workspace-write','config':isolation_overrides(inventory, allowed, str(directory), context)}, deadline=time.monotonic()+90)
        catalog = client.request('mcpServerStatus/list', {'threadId':thread['thread']['id'],'detail':'toolsAndAuthOnly','limit':100}, deadline=time.monotonic()+60)
        validate_catalog(catalog, allowed, set(inventory['mcp_servers']) | set(inventory['plugin_mcp_servers']))
    result = {'passed':True,'binary':binary,'resolved_binary':str(Path(binary).resolve()),'model_turns_started':0,'access':access,'boundary':boundary,'catalog':catalog_diagnostic(catalog)}
    (Path(__file__).parent / 'native-verification.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps(result), flush=True)


if __name__ == '__main__':
    main()
