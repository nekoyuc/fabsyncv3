#!/usr/bin/env python3
"""One disposable native task verifies successive public reading through MCP."""
from pathlib import Path
import json
import sys
import tempfile
import time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from fab_sync.project_registry import write_json
from fab_sync.web.workspace import Workspace
from fab_sync.web.agents import CodexProvider
from fab_sync.web.v3_runtime import V3Runtime


def main():
    result={'passed':False,'native':True,'disposable_project':True,'started_at':time.time()}
    with tempfile.TemporaryDirectory(prefix='fabsync-interactive-reader-') as directory:
        base=Path(directory);app=base/'app';(app/'state').mkdir(parents=True);(app/'knowledge').mkdir()
        write_json(app/'state/v3.json',{})
        write_json(app/'state/project-locations.json',{'projects':{},'default_projects_root':str(base/'projects')})
        w=Workspace(app);w.create('reader-probe','Bounded digital verification of public interactive reading.')
        runtime=V3Runtime(w,CodexProvider(ROOT,timeout=180,context_max_chars=32000),max_sessions=1,max_project_sessions=1)
        try:
            runtime.intake_message('reader-probe',{'submission_id':'reader-probe','message':
                'Perform one bounded integration check using ONLY fabsync_web.open_url for browsing. '
                'Open https://example.org/ with keep_open=true, screenshot=false, retain=false. '
                'Find the actual returned element for its Learn more link. Continue using the same session_id and click '
                'the returned current element_id. Observe the destination. Use action kind back to return, observe the '
                'original page, then close the session with only session_id and close_session=true. '
                'Save artifacts/coordination/interactive-check.json with keys initial_title, initial_url, followed_url, '
                'back_url, had_elements, session_reused, close_status. Use actual tool observations. '
                'No native web search, other browser, delegation, questions, Knowledge or real project work. '
                'Finish with dispose_project deferred, goal_ids=[], wait_for=[], reference the saved check, and economic_stop '
                'explaining this disposable integration check is complete and repetition adds no value.'})
            deadline=time.monotonic()+240
            while time.monotonic()<deadline:
                s=w.snapshot('reader-probe')
                if s['jobs'] and all(j['status'] in {'complete','failed'} and not j.get('execution_unsettled') for j in s['jobs']):break
                time.sleep(.5)
            else:raise TimeoutError('Native interactive-reader check did not settle.')
            assert len(s['jobs'])==1 and s['jobs'][0]['status']=='complete',[(j['status'],j.get('error')) for j in s['jobs']]
            actual=json.loads((w.location('reader-probe')/'artifacts/coordination/interactive-check.json').read_text())
            assert actual['initial_title']=='Example Domain',actual
            assert actual['initial_url'].rstrip('/')=='https://example.org',actual
            assert actual['followed_url'].startswith('https://www.iana.org/'),actual
            assert actual['back_url'].rstrip('/')=='https://example.org',actual
            assert actual['had_elements'] and actual['session_reused'] and actual['close_status']=='closed',actual
            assert not s['decisions']
            result.update(passed=True,actual=actual,native_model_tasks=1,client_questions=0,
                model=s['jobs'][0].get('model'),context_stats=s['jobs'][0].get('context_stats'))
        except Exception as exc:result['error']=str(exc)
        finally:runtime.close()
    result['finished_at']=time.time();write_json(ROOT/'validation/interactive-reader/native.json',result)
    print(json.dumps({k:v for k,v in result.items() if k in {'passed','error','native_model_tasks','client_questions'}},indent=2),flush=True)
    return 0 if result['passed'] else 1


if __name__=='__main__':raise SystemExit(main())
