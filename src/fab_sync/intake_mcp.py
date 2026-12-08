"""Scoped administrator connector for ordinary FabSync project intake.

Runs as a local stdio MCP server. It is intentionally not part of an outcome
owner's capability catalog. Never opens or resumes a Codex thread.
"""
import argparse
import json
import re
from pathlib import Path
import sys
from urllib.request import Request,build_opener,ProxyHandler
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from fab_sync.connector_mcp import NoRedirect
from fab_sync.mcp_protocol import Tool,serve

STRING={'type':'string','minLength':1}
ANSWER={'type':'object','properties':{'id':STRING,'revision':{'type':'integer','minimum':1},
    'answer':STRING,'event_occurred':{'type':'boolean'},'action_receipt_id':STRING},
    'required':['id','revision','answer'],'additionalProperties':False}
SCHEMAS={
    'project_status':{'type':'object','properties':{},'required':[],'additionalProperties':False},
    'submit_message':{'type':'object','properties':{'submission_id':STRING,'message':STRING,
        'attachments':{'type':'array','items':{'type':'string','pattern':r'^[a-f0-9]{16}@[1-9][0-9]*$'},'maxItems':20}},
        'required':['submission_id','message'],'additionalProperties':False},
    'submit_answers':{'type':'object','properties':{'submission_id':STRING,
        'answers':{'type':'array','items':ANSWER,'minItems':1,'maxItems':32}},
        'required':['submission_id','answers'],'additionalProperties':False}}


def project_slug(slug):
    if not isinstance(slug,str) or not re.fullmatch(r'[a-z0-9][a-z0-9_-]{0,79}',slug):
        raise ValueError('Bind the connector to one exact project slug.')
    return slug


def invoke(slug,operation,arguments,*,opener=None):
    project_slug(slug)
    if operation not in SCHEMAS:raise ValueError('Unsupported project intake operation.')
    if (not isinstance(arguments,dict) or not set(SCHEMAS[operation]['required'])<=set(arguments)
            or set(arguments)-set(SCHEMAS[operation]['properties'])):
        raise ValueError('Unexpected project intake parameters.')
    from fab_sync.web.project_intake import message,answers
    if operation=='submit_message':message(arguments)
    if operation=='submit_answers':answers(arguments['answers'])
    opener=opener or build_opener(ProxyHandler({}),NoRedirect())
    base='http://127.0.0.1:8767'
    def read(request):
        with opener.open(request,timeout=30) as response:raw=response.read(1024*1024+1)
        if len(raw)>1024*1024:raise ValueError('Application response exceeds the intake bound.')
        return json.loads(raw)
    route=base+'/api/projects/'+slug+'/intake'
    if operation=='project_status':return read(Request(route))
    boot=read(Request(base+'/api/bootstrap'))
    token=boot.get('token')
    if not isinstance(token,str) or not token:raise ValueError('Application context token is unavailable.')
    return read(Request(route+('/messages' if operation=='submit_message' else '/answers'),
        data=json.dumps(arguments).encode(),headers={'Content-Type':'application/json','Origin':base,'X-FabSync-Token':token}))


def intake_tools(slug,*,caller=invoke):
    project_slug(slug)
    descriptions={
        'project_status':'Read only this project’s application queue, maintenance waits and response requests. Does not load or resume a native Codex conversation.',
        'submit_message':'Submit a user-authorized message to this project’s ordinary orchestrator queue. Use a stable submission_id; an uncertain retry must reuse it and the identical message. Receipt proves saved intake, not model execution. Preserves pause/stop/maintenance gates and grants no operating authority.',
        'submit_answers':'Save user-authorized answers against exact existing request IDs/revisions. Reuse submission_id and identical answers after uncertainty. Actual action claims require their existing verified receipt. Preserves project control gates; no native thread, funding, restart, release, retry or direct owner dispatch.'}
    return [Tool(name,description,SCHEMAS[name],lambda args,name=name:caller(slug,name,args),
        {'readOnlyHint':name=='project_status','destructiveHint':False,'openWorldHint':False,'idempotentHint':True})
        for name,description in descriptions.items()]


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--slug',required=True)
    parser.add_argument('--operation',choices=tuple(SCHEMAS),help='Use the same connector as a one-shot CLI; write arguments are JSON on stdin.')
    args=parser.parse_args()
    if args.operation:
        arguments={} if args.operation=='project_status' else json.load(sys.stdin)
        print(json.dumps(invoke(args.slug,args.operation,arguments),indent=2));return
    serve(intake_tools(args.slug),server_name='FabSync project intake',version='1')


if __name__=='__main__':main()
