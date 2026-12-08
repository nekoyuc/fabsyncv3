"""Application-bound Booth 6 status, preparation and guarded owner submission."""
from pathlib import Path
import argparse
import json
import sys
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fab_sync.mcp_protocol import Tool, serve

STATUS_SCHEMA = {'type':'object','properties':{},'required':[],'additionalProperties':False}
PREPARE_SCHEMA = {'type':'object','properties':{
    'task_id':{'type':'string','enum':['MAC-BOOTH6-NATIVE-PHOTO-BUILD-20261030-01']},
    'message_path':{'type':'string'},'message_sha256':{'type':'string'},
    'attachments':{'type':'array','items':{'type':'string'},'maxItems':8},
    'effort_seconds':{'type':'integer','minimum':1,'maximum':10800},
    'expected_scope_revision':{'type':'integer'},'expected_account_revision':{'type':'integer'}},
    'required':['task_id','message_path','message_sha256','attachments','effort_seconds','expected_scope_revision','expected_account_revision'],
    'additionalProperties':False}
SUBMIT_SCHEMA = {'type':'object','properties':{**PREPARE_SCHEMA['properties'],
    'expected_submission_sha256':{'type':'string'},
    'integration_reserve_seconds':{'type':'integer','minimum':1},
    'dry_run':{'type':'boolean'}},
    'required':PREPARE_SCHEMA['required']+['expected_submission_sha256','integration_reserve_seconds','dry_run'],
    'additionalProperties':False}
SCHEMAS = {'status': STATUS_SCHEMA, 'prepare_dispatch': PREPARE_SCHEMA, 'submit_dispatch': SUBMIT_SCHEMA}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError('Application connector IPC never follows redirects.')


def invoke(actor_task_id, slug, operation, arguments, *, opener=None):
    if slug != 'auto-phone-booth-6' or operation not in {'status','prepare','submit'}:
        raise ValueError('Only Booth 6 status, preparation and guarded submission are supported.')
    required = set() if operation == 'status' else set((SUBMIT_SCHEMA if operation == 'submit' else PREPARE_SCHEMA)['required'])
    if not isinstance(arguments, dict) or set(arguments) != required:
        raise ValueError('Unexpected connector tool parameters.')
    opener = opener or build_opener(ProxyHandler({}), NoRedirect())
    def read(request):
        with opener.open(request, timeout=50) as response:
            raw = response.read(256 * 1024 + 1)
        if len(raw) > 256 * 1024:
            raise ValueError('Application response exceeds the IPC bound.')
        return json.loads(raw)
    base = 'http://127.0.0.1:8766'
    bootstrap = read(Request(base + '/api/bootstrap'))
    token = bootstrap.get('token')
    if not isinstance(token, str) or not token:
        raise ValueError('Application context token is unavailable.')
    body = {'operation':operation, 'actor_task_id':actor_task_id, **arguments}
    return read(Request(base + '/api/projects/auto-phone-booth-6/platform/connector',
        data=json.dumps(body).encode(), headers={'Content-Type':'application/json','X-FabSync-Token':token}))


def connector_tools(actor_task_id, slug, *, caller=invoke):
    if not actor_task_id or slug != 'auto-phone-booth-6':
        raise ValueError('A trusted application job and Booth 6 context are required.')
    return [Tool('status','Read the registered Booth 6 connector status projection through application-owned IPC. '
            'No helper execution, database access, task transmission or operating permission. A saved projection is not a queue/execution proof.',
            STATUS_SCHEMA, lambda args:caller(actor_task_id, slug, 'status', args),
            {'readOnlyHint':True,'destructiveHint':False,'openWorldHint':False}),
        Tool('prepare_dispatch','Prepare a source/context/funding-pinned Booth 6 native software delivery packet. '
            'Never registers or transmits it. Preserve human deferral; no new grant or Mac operation. '
            'Instructions must belong to this application job; existing tasks/receipts require reconciliation.',
            PREPARE_SCHEMA, lambda args:caller(actor_task_id, slug, 'prepare', args),
            {'readOnlyHint':True,'destructiveHint':False,'openWorldHint':False}),
        Tool('submit_dispatch','Submit the exact prepared software-only Mac task through the registered sender. '
            'Only the current native validation owner on its existing account can send, after orchestrator release. '
            'Use prepare_dispatch submission_sha256; retain a positive integration reserve. '
            'dry_run=true validates without registering, reserving or sending and can be used by orchestration. '
            'dry_run=false records intent once. Uncertain or repeated submissions never resend; reconcile status/receipts. '
            'No new funding, owner, operating permission or arbitrary command is granted.',
            SUBMIT_SCHEMA, lambda args:caller(actor_task_id,slug,'submit',args),
            {'readOnlyHint':False,'destructiveHint':False,'openWorldHint':True})]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--actor-task-id', required=True)
    parser.add_argument('--slug', choices=['auto-phone-booth-6'], required=True)
    args=parser.parse_args()
    serve(connector_tools(args.actor_task_id,args.slug), server_name='FabSync Booth 6 connector preparation', version='2')


if __name__=='__main__':main()
