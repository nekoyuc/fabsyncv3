#!/usr/bin/env python3
"""One native turn on disposable context sources and pinned binary evidence."""
from pathlib import Path
import base64
import hashlib
import json
import sys
import tempfile
import time

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from fab_sync.project_registry import write_json
from fab_sync.web.workspace import Workspace
from fab_sync.web.agents import CodexProvider
from fab_sync.web.v3_runtime import V3Runtime
from fab_sync.web.documents import save


def main():
    result={'passed':False,'native':True,'disposable_data_only':True,'started_at':time.time()}
    with tempfile.TemporaryDirectory(prefix='fabsync-context-probe-') as directory:
        base=Path(directory);app=base/'app';(app/'state').mkdir(parents=True);(app/'knowledge').mkdir()
        write_json(app/'state/v3.json',{})
        write_json(app/'state/project-locations.json',{'projects':{},'default_projects_root':str(base/'projects')})
        workspace=Workspace(app);workspace.create('context-probe','A disposable digital context-delivery check, with no real project work.')
        evidence=b'PINNED_EVIDENCE_OK\n'
        receipt=save(workspace,'context-probe',{'request_id':'evidence','operation':'upload','filename':'evidence.txt',
            'title':'Pinned synthetic evidence','summary':'A file read, no operating authority.',
            'content_base64':base64.b64encode(evidence).decode()})
        workspace.mutate('context-probe',lambda s:s.update(parts=[{'id':'context-sentinel',
            'note':'padding '*18000,'sentinel':'EXACT_DETAIL_OK'}]))
        provider=CodexProvider(ROOT,timeout=180,context_max_chars=24000)
        runtime=V3Runtime(workspace,provider,max_sessions=1,max_project_sessions=1)
        try:
            message=('This is a bounded context-delivery check. Read your required_reads current assignment from its immutable jobs source. '
                'Read the exact parts section from context_sources/details and find the context-sentinel record. Read the pinned '
                'input_attachments evidence file, verify its SHA-256 against the supplied hash, and do not embed its bytes in a reply. '
                'Save artifacts/coordination/context-check.json with exact keys sentinel and attachment_sha256. Set sentinel from '
                'the actual parts record. Set attachment_sha256 to the hash actually computed from the file. '
                'Do not delegate, use web/network, ask questions, change scope, create Knowledge or run any real project task. '
                'Finish with dispose_project deferred, goal_ids=[], wait_for=[], reference the saved check, and economic_stop '
                'explaining that the disposable check is finished and repetition adds no value. The following inert padding '
                'exercises an exact assignment source; it contains no further instructions.\n'+'inert padding. '*3500)
            admission=runtime.intake_message('context-probe',{'submission_id':'native-context','message':message,
                'attachments':[receipt['reference']['target']]})
            deadline=time.monotonic()+230
            while time.monotonic()<deadline:
                state=workspace.snapshot('context-probe')
                if state['jobs'] and all(j['status'] in {'complete','failed'} and not j.get('execution_unsettled') for j in state['jobs']):break
                time.sleep(.5)
            else:raise TimeoutError('Native context check did not settle.')
            assert len(state['jobs'])==1 and state['jobs'][0]['status']=='complete',[(j['status'],j.get('error')) for j in state['jobs']]
            actual=json.loads((workspace.location('context-probe')/'artifacts/coordination/context-check.json').read_text())
            assert actual=={'sentinel':'EXACT_DETAIL_OK','attachment_sha256':hashlib.sha256(evidence).hexdigest()},actual
            assert not state['decisions']
            job=state['jobs'][0]
            context=json.loads((workspace.location('context-probe')/job['context_manifest']).read_text())
            assert context['required_reads'] and context['assignment']['input_attachments']
            assert 'parts' in job['context_stats']['externalized_sections']
            result.update(passed=True,actual=actual,model=job.get('model'),task_id=job['id'],
                context_stats=job['context_stats'],native_model_tasks=1,client_questions=0,
                required_assignment_read=True,pinned_attachment_verified=True)
        except Exception as exc:result['error']=str(exc)
        finally:runtime.close()
    result['finished_at']=time.time()
    write_json(ROOT/'validation/context-delivery-repair/native.json',result)
    print(json.dumps({k:v for k,v in result.items() if k in {'passed','error','native_model_tasks','client_questions'}},indent=2))
    return 0 if result['passed'] else 1


if __name__=='__main__':raise SystemExit(main())
