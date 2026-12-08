"""Fresh native knowledge stores; no historical records, paid calls or imports."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tests_v1'))
import test_web as fixture
import test_v3_stage1 as stage1
from fab_sync.web.knowledge import KnowledgeLibrary,FIELDS,FORMAT,selection
from fab_sync.web.knowledge_actions import stage
from fab_sync.web.v3_protocol import normalize,schema
from fab_sync.web.v3_runtime import V3Runtime
from fab_sync.web.server import WebServer


def content(**changes):
    return dict(kind='lesson',title='Sentinel decoder input',content='A saved observation about sentinel decoding.',
        subjects=['software execution'],physical_content='',applies_when='When decoding sentinel fixtures.',
        conditions=[],exclusions='One synthetic fixture; transfer is untested.',quality=[],evidence=[],state='active',**{})|changes


def value(record,**changes):
    body={k:deepcopy(record[k]) for k in FIELDS}
    body['evidence']=[e.get('reuse_reference') or {k:e[k] for k in ('kind','target','label','physical')} for e in body['evidence']]
    return body|{'id':record['id'],'expected_version':record['version']}|changes


class LibraryTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.lib=KnowledgeLibrary(self.root)
        self.origin={'actor':'Agent','project_id':'first-uuid','project_slug':'first','task_id':'J1','app_version':'3'}

    def save(self,data=None,request='one',**kw):
        receipt=self.lib.apply('knowledge_update',data or content(),self.origin,request,**kw)
        return self.lib.get(receipt['id'])

    def review(self,r,request='review'):
        return self.lib.review(r['id'],{'request_id':request,'expected_version':r['version'],
            'expected_physical_token':r['physical_token'],'status':'confirmed','comment':'Physical content checked for this synthetic test only.'})

    def test_empty_reads_ignore_legacy_and_do_not_create_store(self):
        old=self.root/'knowledge/lessons';old.mkdir(parents=True);(old/'wrong.md').write_text('Sentinel: outdated content.')
        self.assertEqual(self.lib.search('sentinel'),[]);self.assertFalse(self.lib.directory.exists())
        for role in ('memory','observation','case','lesson'):
            r=self.save(content(kind=role),role);self.assertEqual(r['format'],FORMAT)
            self.assertEqual(r['quality'],[]);self.assertEqual(r['physical_review']['status'],'not_applicable')

    def test_pinned_evidence_versions_cas_and_receipt_replay_without_original(self):
        project=self.root/'project';project.mkdir();p=project/'proof.txt';p.write_text('exact evidence v1')
        data=content(evidence=[{'kind':'artifact','target':'proof.txt','label':'Trial output','physical':False}])
        r=self.save(data,project=project);e=r['evidence'][0];p.write_text('changed original');p.unlink()
        self.assertEqual(self.lib.evidence_file(e['sha256'],'proof.txt').read_text(),'exact evidence v1')
        self.assertEqual(self.lib.apply('knowledge_update',data,self.origin,'one',project=project)['version'],1)
        second=self.save(value(r,content='A revised explanation.'),'two',project=None)
        self.assertEqual(second['version'],2);self.assertEqual(second['versions'],[1,2])
        self.assertEqual(self.lib.get(r['id'],1)['content'],r['content'])
        with self.assertRaises(ValueError):self.save(value(r,content='Stale edit.'),'stale')
        with self.assertRaises(ValueError):self.save(content(content='Different content under same receipt.'))

    def test_concurrent_revision_has_one_winner_and_same_receipt_is_idempotent(self):
        r=self.save()
        def revise(n):
            try:return self.save(value(r,content='Revision '+str(n)),str(n))['version']
            except ValueError:return 'conflict'
        with ThreadPoolExecutor(2) as pool:results=list(pool.map(revise,(2,3)))
        self.assertCountEqual(results,[2,'conflict'])
        d=content(title='Parallel identical receipt')
        with ThreadPoolExecutor(2) as pool:rs=list(pool.map(lambda _:self.save(d,'same')['id'],(1,2)))
        self.assertEqual(rs[0],rs[1]);self.assertEqual(self.lib.get(rs[0])['versions'],[1])

    def test_cross_project_applicability_independent_of_origin_and_physical_review(self):
        r=self.save(content(physical_content='Physical measurement is tentative.',conditions=[{'name':'platform','value':sys.platform}]))
        self.assertEqual(r['physical_review']['status'],'pending')
        state={'slug':'other','outcomes':{}};job={'channel':'orchestrator','prompt':'Sentinel decoder'}
        selected=selection(self.root,state,job);self.assertEqual(selected[0]['id'],r['id'])
        self.assertEqual(selected[0]['physical_review']['status'],'pending')
        self.assertNotIn('origin',selected[0]);self.assertEqual(self.lib.get(r['id'])['origin']['project_slug'],'first')
        mismatch=[{'name':'platform','value':'impossible-platform'}]
        self.assertEqual(self.lib.search('sentinel',mismatch,automatic=True),[])
        self.assertEqual(self.lib.search('sentinel',mismatch)[0]['match']['mismatched'],['platform'])
        self.assertEqual(self.lib.search('sentinel')[0]['match']['unknown'],['platform'])
        self.assertEqual(selection(self.root,state,job|{'channel':'guide'}),[])
        self.save(value(r,state='retired'),'retire')
        self.assertEqual(self.lib.search('sentinel'),[])
        self.assertEqual(len(self.lib.search('sentinel',include_retired=True)),1)

    def test_scoped_review_survives_software_edit_but_not_physical_edit(self):
        r=self.save(content(physical_content='A reported physical observation; unverified.'))
        review=self.review(r);self.assertEqual(review['status'],'confirmed')
        second=self.save(value(r,content='Changed software interpretation.'),'two')
        self.assertEqual(second['physical_token'],r['physical_token'])
        self.assertEqual(second['physical_review']['reviewed_version'],1)
        third=self.save(value(second,physical_content='Changed physical observation.'),'three')
        self.assertNotEqual(third['physical_token'],r['physical_token'])
        self.assertEqual(third['physical_review']['status'],'pending')
        self.assertEqual(self.lib.get(r['id'],1)['physical_review']['status'],'confirmed')
        with self.assertRaises(ValueError):self.review(second,'stale-review')
        digital=self.save(content(),'digital')
        with self.assertRaises(ValueError):self.review(digital,'invalid-review')
        with self.assertRaises(ValueError):self.save(content(physical_review={'status':'confirmed'}),'forged')
        self.assertEqual(third['quality'],[])

    def test_use_is_a_version_linked_observation_and_does_not_boost_quality(self):
        r=self.save(content(title='x'*240))
        data={'record_id':r['id'],'record_version':1,'mode':'not_used','decision':'The fixture differs; use a local check instead.',
            'outcome':'unknown','finding':'No measured benefit; the recommendation did not fit.','physical_content':'','evidence':[]}
        receipt=self.lib.apply('knowledge_use',data,self.origin|{'project_slug':'second'},'use')
        use=self.lib.get(receipt['id']);self.assertEqual(use['kind'],'observation')
        self.assertEqual(use['use_of']['record_version'],1);self.assertEqual(use['use_of']['mode'],'not_used')
        self.assertEqual(use['physical_review']['status'],'not_applicable')
        self.assertEqual(self.lib.get(r['id'])['uses'][0]['id'],use['id'])
        self.assertEqual(self.lib.get(r['id'])['quality'],[])

    def test_evidence_boundary_and_guide_exclusion(self):
        project=self.root/'project';project.mkdir();outside=self.root/'secret.txt';outside.write_text('private')
        refs=lambda kind,target:[{'kind':kind,'target':target,'label':'Proof','physical':False}]
        for data,kw in [(content(evidence=refs('artifact','../secret.txt')),{'project':project}),
                        (content(evidence=refs('task','guide-1')),{'state':{'jobs':[],'guide_jobs':[{'id':'guide-1'}]}}),
                        (content(evidence=refs('artifact','artifacts/webui/readings/private.txt')),{'project':project})]:
            with self.assertRaises((ValueError,FileNotFoundError)):self.save(data,'bad',**kw)
        self.assertEqual(self.lib.list(),[])

    def test_read_only_mcp_protocol(self):
        r=self.save()
        script=Path(__file__).resolve().parents[1]/'src/fab_sync/knowledge_mcp.py'
        messages=[{'jsonrpc':'2.0','id':1,'method':'initialize','params':{'protocolVersion':'2024-11-05','capabilities':{},'clientInfo':{'name':'test','version':'1'}}},
            {'jsonrpc':'2.0','id':2,'method':'tools/list','params':{}},
            {'jsonrpc':'2.0','id':3,'method':'tools/call','params':{'name':'search_knowledge','arguments':{'query':'sentinel','conditions':[],'limit':3}}},
            {'jsonrpc':'2.0','id':4,'method':'tools/call','params':{'name':'read_knowledge','arguments':{'id':r['id'],'version':1}}}]
        run=subprocess.run([sys.executable,'-I',str(script),'--root',str(self.root)],input='\n'.join(json.dumps(m) for m in messages)+'\n',
            text=True,capture_output=True,timeout=10)
        self.assertEqual(run.returncode,0,run.stderr)
        replies={r['id']:r for r in map(json.loads,run.stdout.splitlines())}
        self.assertEqual({t['name'] for t in replies[2]['result']['tools']},{'search_knowledge','read_knowledge'})
        self.assertIn(r['id'],json.dumps(replies[3]));self.assertIn(r['id'],json.dumps(replies[4]))
        self.assertEqual(self.lib.get(r['id'])['versions'],[1])


class KnowledgeRuntimeTests(fixture.WebFixture):
    def setUp(self):
        super().setUp();self.lib=KnowledgeLibrary(self.repo)

    def run_report(self,actions,*,bad=False):
        calls=[]
        def provider(s,j,emit,stop):
            calls.append(j['id'])
            if bad:return stage1.report(*actions,stage1.action('publish_result',title='Invalid publication',summary='No such owner.',
                outcome_keys=['missing-owner'],references=[],criteria=[],independent_check_task_ids=[],limitations=[]))
            return stage1.report(*actions,stage1.action('dispose_project',state='deferred',reason='No execution needed for this isolated fixture.',
                wake_on='A useful next test request.',wait_for=[],references=[{'kind':'artifact',
                    'target':self.plan_path.relative_to(self.project).as_posix(),'label':'Bounded synthetic fixture'}],
                goal_ids=[],economic_stop=stage1.economic_stop()))
        runtime=V3Runtime(self.workspace,provider);self.addCleanup(runtime.close)
        if bad:runtime._queue_manager_review=lambda s:None  # Isolate failed delivery from general manager recovery.
        runtime.submit('lamp','orchestrator','Retain only a useful sentinel decoder finding; no extra work.')
        state=self.wait_for(lambda s:s['jobs'] and all(j['status'] in {'complete','failed'} for j in s['jobs']) and
            all(r['status']!='pending' for r in s.get('knowledge_outbox',{}).values()))
        return state,calls

    def test_normal_report_retains_knowledge_with_one_turn_and_no_client_requests(self):
        a={'kind':'knowledge_update','value':{'id':None,'expected_version':0,**content()}}
        state,calls=self.run_report([a]);self.assertEqual(len(calls),1)
        self.assertEqual(state['jobs'][0]['status'],'complete');self.assertEqual(state['decisions'],[])
        self.assertEqual(len(self.lib.list()),1);self.assertEqual(next(iter(state['knowledge_outbox'].values()))['status'],'saved')
        self.assertTrue(self.lib.list()[0]['origin']['project_id'])

    def test_invalid_knowledge_does_not_fail_project_or_request_correction_turn(self):
        a={'kind':'knowledge_update','value':{'id':None,'expected_version':0,**content(subjects=[])}}
        state,calls=self.run_report([a]);self.assertEqual(len(calls),1)
        self.assertEqual(state['jobs'][0]['status'],'complete')
        self.assertEqual(next(iter(state['knowledge_outbox'].values()))['status'],'needs_revision')
        self.assertEqual(self.lib.list(),[]);self.assertEqual(state['decisions'],[])

    def test_failed_central_delivery_still_retains_a_valid_discovery(self):
        a={'kind':'knowledge_update','value':{'id':None,'expected_version':0,**content()}}
        state,calls=self.run_report([a],bad=True)
        self.assertEqual(state['jobs'][0]['status'],'failed');self.assertEqual(len(self.lib.list()),1)
        self.assertEqual(self.lib.list()[0]['origin']['task_id'],state['jobs'][0]['id'])

    def test_outbox_replay_after_global_commit_and_missing_local_ack(self):
        a={'kind':'knowledge_update','value':{'id':None,'expected_version':0,**content()}}
        job={'id':'finished-task','status':'failed','channel':'orchestrator','source_project_id':'test-project'}
        def seed(s):s['jobs'].append(job);stage(s,[a],job)
        self.workspace.mutate('lamp',seed)
        with patch.object(self.workspace,'mutate',side_effect=OSError('Simulated local acknowledgment failure')):
            self.workspace.deliver_knowledge('lamp')
        self.assertEqual(len(self.lib.list()),1)
        self.workspace.deliver_knowledge('lamp');self.workspace.deliver_knowledge('lamp')
        self.assertEqual(len(self.lib.list()),1);self.assertEqual(self.lib.list()[0]['version'],1)
        self.assertEqual(next(iter(self.workspace.snapshot('lamp')['knowledge_outbox'].values()))['status'],'saved')

    def test_snapshot_file_labels_do_not_mutate_durable_knowledge_payload(self):
        p=self.project/'artifacts/proof.txt';p.write_text('Exact task evidence.')
        a={'kind':'knowledge_update','value':{'id':None,'expected_version':0,**content(evidence=[
            {'kind':'artifact','target':'artifacts/proof.txt','label':'Checked output','physical':False}])}}
        job={'id':'finished-evidence-task','status':'complete','channel':'orchestrator','source_project_id':'uuid'}
        def seed(s):s['jobs'].append(job);stage(s,[a],job)
        self.workspace.mutate('lamp',seed)
        snapshot=self.workspace.snapshot('lamp')
        self.assertEqual(next(iter(snapshot['knowledge_outbox'].values()))['value'],a['value'])
        self.workspace.deliver_knowledge('lamp')
        r=self.lib.list()[0]
        self.assertEqual(self.lib.evidence_file(r['evidence'][0]['sha256'],'proof.txt').read_text(),'Exact task evidence.')

    def test_http_native_review_and_retired_workflows(self):
        runtime=V3Runtime(self.workspace,lambda *a:None);self.addCleanup(runtime.close)
        server=WebServer(('127.0.0.1',0),self.workspace,runtime)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        self.addCleanup(server.server_close);self.addCleanup(server.shutdown)
        url='http://127.0.0.1:'+str(server.server_address[1])
        def api(path,data=None,token=True):
            headers={'Content-Type':'application/json','Origin':url}
            if token:headers['X-FabSync-Token']=server.token
            request=Request(url+path,json.dumps(data).encode() if data else None,headers=headers)
            with urlopen(request,timeout=5) as f:return json.load(f)
        self.assertEqual(api('/api/knowledge/v3/records')['records'],[])
        with self.assertRaises(HTTPError) as error:api('/api/knowledge/v3/records',{'request_id':'x','value':content()},False)
        self.assertEqual(error.exception.code,403)
        receipt=api('/api/knowledge/v3/records',{'request_id':'http-create','value':content(physical_content='A tentative physical observation.')})
        r=api('/api/knowledge/v3/records/'+receipt['id']);before=self.workspace.snapshot('lamp')
        result=api('/api/knowledge/v3/records/'+r['id']+'/review',{'request_id':'http-review','expected_version':1,
            'expected_physical_token':r['physical_token'],'status':'needs_correction','comment':'Observation needs source evidence.'})
        self.assertEqual(result['status'],'needs_correction');self.assertEqual({k:before[k] for k in ('jobs','decisions','outcomes','framework')},{k:self.workspace.snapshot('lamp')[k] for k in ('jobs','decisions','outcomes','framework')})
        self.assertEqual(len(self.lib.search('sentinel')),1)
        for path in ('/api/learnings','/api/projects/lamp/methods','/api/projects/lamp/method-revisions/retry'):
            with self.assertRaises(HTTPError) as error:api(path)
            self.assertEqual(error.exception.code,400)
        self.assertFalse(api('/api/bootstrap')['features']['human_learning'])
        self.assertTrue(api('/api/bootstrap')['features']['native_knowledge'])


if __name__=='__main__':unittest.main()
