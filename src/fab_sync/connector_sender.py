"""Trusted runner for one verified registered sender operation; no shell interface."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from fab_sync.web.platform_handoffs import SLUG, CONNECTOR, HELPER_SHA256, REMOTE_TASK, NATIVE_KEY, _plain_file


def _registered(project):
    helper=_plain_file(project,CONNECTOR+'remote_inbox.py');source=helper.read_bytes()
    if hashlib.sha256(source).hexdigest()!=HELPER_SHA256:
        raise ValueError('Registered sender bytes changed.')
    # Compile the verified in-memory bytes. Later edits cannot replace execution.
    ns={'__name__':'_registered_booth6_sender','__file__':str(helper)}
    exec(compile(source,str(helper),'exec'),ns)
    return ns


def run(project, payload):
    if set(payload)!={'submission_id','message','attachments','effort_seconds'}:
        raise ValueError('Unexpected sender payload.')
    if (not isinstance(payload['submission_id'],str) or not payload['submission_id']
        or not isinstance(payload['message'],str) or not 1<=len(payload['message'].strip())<=24000
        or type(payload['effort_seconds']) is not int or not 1<=payload['effort_seconds']<=10800):
        raise ValueError('Invalid bounded sender context.')
    project=Path(project).resolve()
    if project.name!=SLUG:raise ValueError('Sender is restricted to the registered Booth 6 project.')
    ns=_registered(project)
    attachments=payload['attachments']
    if not isinstance(attachments,list) or len(attachments)>8 or len({a['path'] for a in attachments})!=len(attachments):
        raise ValueError('Invalid pinned attachment set.')
    expected={a['path']:a for a in attachments}
    original_digest=ns['digest'];original_api=ns['api']
    def pinned_digest(path):
        relative=str(Path(path).relative_to(project));record=expected.get(relative)
        digest=original_digest(path)
        if not record or digest!=record['sha256'] or Path(path).stat().st_size!=record['size']:
            raise ValueError('Attachment changed after owner preparation.')
        return digest
    def contextual_api(path,data=None):
        if data is not None:
            if path!='/api/projects/'+SLUG+'/owner-communications' or data.get('operation')!='assign' or data.get('task_id')!=REMOTE_TASK:
                raise ValueError('Only the exact existing sender registration is permitted.')
            data={**data,'connector_submission_id':payload['submission_id']}
        result=original_api(path,data)
        if data is not None and result.get('reference_versions')!=[a['sha256'] for a in attachments]:
            raise ValueError('Registered attachment versions differ; reconcile without queueing work.')
        return result
    ns['digest']=pinned_digest;ns['api']=contextual_api
    body={'id':REMOTE_TASK,'host':'booth6-mac','route':'operations','outcome':'automated-capture',
          'scope_outcome':NATIVE_KEY,'effort_limit_seconds':payload['effort_seconds'],
          'message':payload['message'],'attachments':list(expected),'notify':True}
    db=ns['connect']()
    try:
        result=ns['submit'](db,body)
        ns['render'](db)
    finally:db.close()
    return {'task_id':REMOTE_TASK,'mailbox_status':result['status'],
            'assignment_token':result['communication']['assignment_token'],
            'delivery_id':REMOTE_TASK+'.initial','execution_confirmed':False}


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--project',required=True);args=parser.parse_args()
    raw=sys.stdin.buffer.read(256*1024+1)
    if len(raw)>256*1024:raise ValueError('Sender context exceeds the bound.')
    print(json.dumps(run(args.project,json.loads(raw))))


if __name__=='__main__':main()
