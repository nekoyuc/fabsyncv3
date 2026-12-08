"""Protocol-only catalogs; native worker execution is checked separately."""
from fab_sync.capability_mcp import BLENDER_PACKAGE_TOOLS, web_tool,blender_tools,assignment_status_tool,project_wait_review_tool
from fab_sync.bambu_tools import tools as bambu_tools
from fab_sync.knowledge_mcp import tools as knowledge_tools
from fab_sync.resource_mcp import tools as resource_tools
from fab_sync.workshop_mcp import tools as workshop_tools


def catalog(*servers, project_wait=False):
    definitions={'fabsync_bambu':bambu_tools(),'fabsync_web':[web_tool(),assignment_status_tool()],'fabsync_blender':blender_tools('/tmp'),
                 'fabsync_knowledge':knowledge_tools('/tmp'),'fabsync_resources':resource_tools('/tmp'),'workshop':workshop_tools()}
    if project_wait:
        definitions['fabsync_web'].append(project_wait_review_tool())
    if 'fabsync_bambu' not in servers:
        definitions['fabsync_blender']=[t for t in definitions['fabsync_blender'] if t.name not in BLENDER_PACKAGE_TOOLS]
    return {'data':[{'name':name,'tools':{tool.name:tool.definition() for tool in definitions[name]}} for name in servers]}


def with_catalog(client,*servers, project_wait=False):
    original=client.request
    def request(method,params,**kwargs):
        if method=='mcpServerStatus/list' and params.get('threadId'):
            client.calls.append((method,params));return catalog(*servers,project_wait=project_wait)
        return original(method,params,**kwargs)
    client.request=request
    return client
