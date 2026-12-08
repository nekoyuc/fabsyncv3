"""Protocol-only catalogs; native worker execution is checked separately."""
from fab_sync.capability_mcp import web_tool,blender_tools,assignment_status_tool
from fab_sync.knowledge_mcp import tools as knowledge_tools
from fab_sync.resource_mcp import tools as resource_tools
from fab_sync.workshop_mcp import tools as workshop_tools


def catalog(*servers):
    definitions={'fabsync_web':[web_tool(),assignment_status_tool()],'fabsync_blender':blender_tools('/tmp'),
                 'fabsync_knowledge':knowledge_tools('/tmp'),'fabsync_resources':resource_tools('/tmp'),'workshop':workshop_tools()}
    return {'data':[{'name':name,'tools':{tool.name:tool.definition() for tool in definitions[name]}} for name in servers]}


def with_catalog(client,*servers):
    original=client.request
    def request(method,params,**kwargs):
        if method=='mcpServerStatus/list' and params.get('threadId'):
            client.calls.append((method,params));return catalog(*servers)
        return original(method,params,**kwargs)
    client.request=request
    return client
