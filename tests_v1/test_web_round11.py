import copy
import hashlib
import json
import threading
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from test_web import WebFixture, response
from fab_sync.web.design import MAX_KNOWLEDGE_NOTE_CHARS, KNOWLEDGE_NOTE_WARNING_CHARS, MAX_METHOD_PUBLICATION_BODY, observe_method, save_artifact
from fab_sync.web.server import MAX_BODY, WebServer


def observation(**overrides):
    return {'key':'mesh-transform-check','title':'Check model transforms','category':'script',
            'purpose':'Catch mirrored geometry before rendering.', 'when_to_use':'Before a design review',
            'tools':'Python 3.12', 'inputs':'Model and transform matrix',
            'steps':'1. Read the matrix.\n2. Check determinant and bounds.', 'outputs':'Transform report',
            'limitations':'Does not verify fabrication tolerances.', 'outcome':'success',
            'findings':'Caught an inverted axis.', 'candidate_reason':'Reusable before render reviews.',
            'references':[{'kind':'artifact','target':'artifacts/check.py','label':'Transform check script'}], **overrides}


class DesignLearningTests(WebFixture):
    def record(self, job='task-1', **overrides):
        return self.workspace.mutate('lamp',lambda s:observe_method(s,observation(**overrides),'designing',job))

    def publish(self,m,**changes):
        draft=self.workspace.method_publication('lamp',m['id'])
        return self.workspace.method_publication('lamp',m['id'],{
            **draft, 'request_id':'review-'+str(m['revision']), **changes})

    def test_full_catalog_readable_titles_cache_and_safe_boundaries(self):
        folder=self.project/'artifacts/optic-study'
        folder.mkdir()
        for i in range(520):
            (folder/f'view-{i}.txt').write_text('view')
        readme=folder/'README.md'
        readme.write_text('# Beam distribution study\nEvidence')
        (folder/'.hidden.md').write_text('# Private')
        (folder/'escape.md').symlink_to(self.repo/'outside.md')
        (self.repo/'outside.md').write_text('# Outside')
        (self.project/'renders').mkdir()
        (self.project/'renders'/'view.svg').write_text('<svg/>')
        files=self.workspace.artifacts('lamp')
        self.assertEqual(len(files),523)
        row=next(a for a in files if a['name']=='README.md')
        self.assertEqual(row['title'],'Optic study — Beam distribution study')
        self.assertEqual(row['collections'],[])
        self.assertEqual(row['subjects'],[])
        readme.write_text('# Updated beam distribution evidence\n')
        self.assertIn('Updated beam',next(a for a in self.workspace.artifacts('lamp') if a['name']=='README.md')['title'])

    def test_human_artifact_descriptions_preserved_and_stale_rejected(self):
        row={'path':str(self.plan_path.relative_to(self.project)), 'title':'Lamp bill of materials',
             'summary':'A candidate plan.', 'collections':['Lighting','Installation'], 'design_set':'Reading lamp',
             'labels':[{'dimension':'phase','value':'Concept'}],
             'relationships':[{'kind':'requirement','target':'req','label':'Scope','relation':'supports'}]}
        first=self.workspace.action('lamp','artifact-metadata',row)
        self.workspace.mutate('lamp',lambda s:save_artifact(s,{**row,'title':'Manager overwrite'},'designing'))
        updated=self.workspace.artifacts('lamp')[0]
        self.assertEqual(updated['title'],row['title'])
        self.assertEqual(updated['collections'],row['collections'])
        with self.assertRaisesRegex(ValueError,'changed'):
            self.workspace.action('lamp','artifact-metadata',{**row,'expected_revision':first['revision']})
        for path in ['../outside.md','/etc/passwd','artifacts/.private.md']:
            with self.assertRaises(ValueError):
                self.workspace.action('lamp','artifact-metadata',{**row,'path':path})

    def test_dedup_human_definition_failure_history_and_merge_redirects(self):
        first=self.record()
        self.record(findings='Duplicate report')
        self.assertEqual(len(self.workspace.snapshot('lamp')['methods'][0]['uses']),1)
        edited={**first,'operation':'edit','expected_revision':first['revision'],'steps':'Human-reviewed procedure'}
        self.workspace.action('lamp','method',edited)
        self.record('task-2',outcome='failure',findings='Cannot parse the input',steps='Manager steps')
        m=self.workspace.snapshot('lamp')['methods'][0]
        self.assertEqual(m['steps'],'Human-reviewed procedure')
        self.assertEqual(m['uses'][-1]['outcome'],'failure')
        second=self.record('task-3',key='different-check',title='Geometry check')
        self.workspace.action('lamp','method',{'operation':'merge','id':second['id'],'expected_revision':second['revision'],
                                              'target_id':m['id'],'target_revision':m['revision']})
        self.record('task-4',key='different-check',title='Geometry check')
        methods=self.workspace.snapshot('lamp')['methods']
        self.assertEqual(len(methods),2)
        self.assertEqual(methods[1]['merged_into'],first['id'])
        self.assertEqual(len(methods[0]['uses']),4)
        with self.assertRaisesRegex(ValueError,'newer evidence'):
            self.workspace.action('lamp','method',edited)

    def test_publication_review_idempotence_versions_and_new_evidence(self):
        m=self.record()
        draft=self.workspace.method_publication('lamp',m['id'])
        request={**draft,'request_id':'publish-once'}
        record=self.workspace.method_publication('lamp',m['id'],request)
        self.assertEqual(record,self.workspace.method_publication('lamp',m['id'],request))
        path=self.repo/'knowledge'/record['path']
        self.assertIn('Transform check script',path.read_text())
        self.assertIn('/api/projects/lamp/file?path=',path.read_text())
        self.assertTrue(any(d['path']==record['path'] for d in self.workspace.resources()['knowledge']))
        old=path.read_text()
        m=self.record('task-2',outcome='failure',findings='Another format failed',steps='New unreviewed steps')
        self.assertEqual(m['status'],'accepted')
        self.assertEqual(m['steps'],observation()['steps'])
        self.assertEqual(path.read_text(),old)
        with self.assertRaisesRegex(ValueError,'changed'):
            self.workspace.method_publication('lamp',m['id'],{**request,'request_id':'stale'})
        self.publish(m,body=old+'\nHuman-reviewed addendum.\n')
        history=self.workspace.snapshot('lamp')['methods'][0]['publication_history']
        self.assertEqual(len(history),2)
        self.assertEqual(history[0]['body'],old)
        self.assertIn('Human-reviewed addendum',history[1]['body'])
        self.assertEqual(len(self.workspace.snapshot('lamp')['jobs']),0)

    def test_publication_requires_procedure_limits_and_unchanged_external_note(self):
        m=self.record(steps='')
        with self.assertRaisesRegex(ValueError,'procedure'):
            self.publish(m)
        m=self.workspace.action('lamp','method',{**observation(),'operation':'edit','id':m['id'],'expected_revision':m['revision']})
        draft=self.workspace.method_publication('lamp',m['id'])
        path=self.repo/'knowledge'/draft['path'];path.parent.mkdir(parents=True);path.write_text('# External edit\n')
        with self.assertRaisesRegex(ValueError,'changed'):
            self.workspace.method_publication('lamp',m['id'],{**draft,'request_id':'external'})
        self.assertEqual(path.read_text(),'# External edit\n')
        # A symlink cannot redirect publication outside the shared knowledge folder.
        path.unlink();path.parent.rmdir();path.parent.symlink_to(self.project,target_is_directory=True)
        with self.assertRaisesRegex(ValueError,'shared library'):
            self.workspace.method_publication('lamp',m['id'])

    def test_publication_separates_long_history_and_preserves_reviewed_evidence(self):
        def record_many(s):
            for i in range(86):
                method=observe_method(s,observation(findings=f'Observation {i}: '+('Saved result. '*65)),
                                      'designing',f'task-{i}')
            return method
        m=self.workspace.mutate('lamp',record_many)
        before=self.workspace.snapshot('lamp')
        draft=self.workspace.method_publication('lamp',m['id'])
        self.assertGreater(len(draft['evidence_body']),60000)
        self.assertLess(len(draft['body']),KNOWLEDGE_NOTE_WARNING_CHARS)
        self.assertLess(len(draft['body']),draft['max_body_chars'])
        self.assertEqual(draft['max_body_chars'],MAX_KNOWLEDGE_NOTE_CHARS)
        self.assertEqual(draft['warning_body_chars'],KNOWLEDGE_NOTE_WARNING_CHARS)
        self.assertIn('86 recorded tasks',draft['body'])
        self.assertNotIn('## Recorded uses',draft['body'])
        self.assertNotIn('Observation 85:',draft['body'])
        self.assertFalse((self.repo/'knowledge'/draft['evidence_path']).exists())
        self.assertEqual(before,self.workspace.snapshot('lamp'))
        request={**draft,'request_id':'full-history'}
        result=self.workspace.method_publication('lamp',m['id'],request)
        self.assertEqual(result['body'],draft['body'])
        self.assertEqual((self.repo/'knowledge'/result['path']).read_text(),draft['body'])
        evidence=self.repo/'knowledge'/result['evidence_path']
        reviewed=evidence.read_text()
        self.assertEqual(reviewed,draft['evidence_body'])
        self.assertIn('Observation 85:',reviewed)
        self.assertIn('Check determinant and bounds.',reviewed)
        self.assertIn('Observation: '+m['uses'][-1]['id'],reviewed)
        self.assertEqual(result['evidence_hash'],hashlib.sha256(reviewed.encode()).hexdigest())
        self.assertEqual(result['reviewed_fingerprint'],draft['fingerprint'])
        self.assertEqual(result['task_count'],86)
        self.assertFalse(any(d['path']==result['evidence_path'] for d in self.workspace.resources()['knowledge']))
        self.assertEqual(result,self.workspace.method_publication('lamp',m['id'],request))
        after=self.workspace.snapshot('lamp')
        self.assertEqual(after['methods'][0]['uses'],before['methods'][0]['uses'])
        self.assertEqual(result['use_count'],86)
        self.assertEqual(len(after['methods'][0]['publication_history']),1)
        self.assertEqual(after['jobs'],before['jobs'])
        self.record('later-task',findings='New evidence after publication.')
        latest=self.workspace.method_publication('lamp',m['id'])
        self.assertNotEqual(latest['evidence_path'],result['evidence_path'])
        self.assertIn('New evidence after publication.',latest['evidence_body'])
        self.assertEqual(evidence.read_text(),reviewed)
        self.assertNotIn('New evidence after publication.',reviewed)

    def test_publication_character_limit_is_atomic_and_counts_unicode(self):
        m=self.record()
        draft=self.workspace.method_publication('lamp',m['id'])
        before=self.workspace.snapshot('lamp')
        request={**draft,'request_id':'unicode-boundary'}
        for body in ['x'*(MAX_KNOWLEDGE_NOTE_CHARS+1),'😀'*(MAX_KNOWLEDGE_NOTE_CHARS+1)]:
            with self.assertRaisesRegex(ValueError,'20,001 characters; the limit is 20,000'):
                self.workspace.method_publication('lamp',m['id'],{**request,'body':body})
        for body in ['', ' \n ', None]:
            with self.assertRaisesRegex(ValueError,'Reviewed knowledge note'):
                self.workspace.method_publication('lamp',m['id'],{**request,'body':body})
        self.assertEqual(before,self.workspace.snapshot('lamp'))
        self.assertFalse((self.repo/'knowledge'/draft['path']).exists())
        body='😀'*MAX_KNOWLEDGE_NOTE_CHARS
        result=self.workspace.method_publication('lamp',m['id'],{**request,'body':body})
        self.assertEqual(result['body'],body)
        self.assertEqual(len(result['body']),MAX_KNOWLEDGE_NOTE_CHARS)
        self.assertEqual((self.repo/'knowledge'/draft['path']).read_text(),body)

    def test_publication_failures_sources_and_deduplicated_task_counts(self):
        m=self.record('same-task',key='first',findings='Successful finding.')
        other=self.record('same-task',key='second',title='Other method',outcome='failure',
                          findings='Failure needing review.',limitations='Unsupported format.')
        self.workspace.action('lamp','method',{'operation':'merge','id':other['id'],
            'expected_revision':other['revision'],'target_id':m['id'],'target_revision':m['revision']})
        draft=self.workspace.method_publication('lamp',m['id'])
        self.assertEqual(draft['task_count'],1)
        self.assertIn('1 recorded task:',draft['body'])
        self.assertIn('1 success; 0 partial; 1 failure',draft['body'])
        self.assertIn('not a count of independent trials',draft['body'])
        self.assertIn('Failure needing review.',draft['body'])
        self.assertIn('Unsupported format.',draft['body'])
        self.assertEqual(draft['body'].count('[Transform check script]'),1)
        self.assertIn('/api/projects/lamp/methods/'+m['id'],draft['body'])
        self.assertIn('Successful finding.',draft['evidence_body'])
        self.assertNotIn('Successful finding.',draft['body'])

    def test_publication_does_not_truncate_large_guidance(self):
        m=self.record(steps='x'*12000,purpose='y'*12000)
        draft=self.workspace.method_publication('lamp',m['id'])
        self.assertIn('x'*12000,draft['body'])
        self.assertIn('y'*12000,draft['body'])
        with self.assertRaisesRegex(ValueError,'the limit is 20,000'):
            self.workspace.method_publication('lamp',m['id'],{**draft,'request_id':'oversized-guidance'})
        self.assertFalse((self.repo/'knowledge'/draft['evidence_path']).exists())

    def test_publication_snapshot_is_immutable_and_rolls_back_on_note_write_failure(self):
        m=self.record()
        draft=self.workspace.method_publication('lamp',m['id'])
        before=self.workspace.snapshot('lamp')
        evidence=self.repo/'knowledge'/draft['evidence_path']
        with patch('os.replace',side_effect=OSError('write failed')):
            with self.assertRaisesRegex(OSError,'write failed'):
                self.workspace.method_publication('lamp',m['id'],{**draft,'request_id':'failed-write'})
        self.assertFalse(evidence.exists())
        self.assertFalse((self.repo/'knowledge'/draft['path']).exists())
        self.assertEqual(before,self.workspace.snapshot('lamp'))
        evidence.write_text('Conflicting review record.')
        with self.assertRaisesRegex(ValueError,'evidence snapshot changed'):
            self.workspace.method_publication('lamp',m['id'],{**draft,'request_id':'conflict'})
        self.assertEqual(evidence.read_text(),'Conflicting review record.')
        self.assertEqual(before,self.workspace.snapshot('lamp'))

    def test_publication_evidence_cannot_escape_shared_library(self):
        m=self.record()
        draft=self.workspace.method_publication('lamp',m['id'])
        parent=(self.repo/'knowledge'/draft['evidence_path']).parent
        parent.parent.mkdir(parents=True)
        parent.symlink_to(self.project,target_is_directory=True)
        with self.assertRaisesRegex(ValueError,'shared library'):
            self.workspace.method_publication('lamp',m['id'],{**draft,'request_id':'escape'})
        self.assertFalse((self.project/(draft['fingerprint']+'.md')).exists())

    def test_publication_http_budget_accepts_full_unicode_note_only_on_publication_route(self):
        m=self.record()
        runtime=self.runtime(lambda *args:response(decisions=[]))
        server=WebServer(('127.0.0.1',0),self.workspace,runtime)
        self.addCleanup(server.server_close);self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        url=f'http://127.0.0.1:{server.server_address[1]}'
        endpoint=url+f'/api/projects/lamp/methods/{m["id"]}/publication'
        with urlopen(endpoint) as r:draft=json.load(r)
        with urlopen(url+f'/api/projects/lamp/methods/{m["id"]}') as r:
            self.assertEqual(json.load(r)['id'],m['id'])
        body='😀'*MAX_KNOWLEDGE_NOTE_CHARS
        payload=json.dumps({'body':body,'fingerprint':draft['fingerprint'],
                            'previous_hash':draft['previous_hash'],'request_id':'http-unicode'}).encode()
        self.assertGreater(len(payload),MAX_BODY)
        self.assertLess(len(payload),MAX_METHOD_PUBLICATION_BODY)
        headers={'Content-Type':'application/json','X-FabSync-Token':server.token}
        # Other JSON endpoints retain the existing small request budget.
        req=Request(url+'/api/projects/lamp/actions',data=payload,headers=headers)
        with self.assertRaises(HTTPError) as caught:urlopen(req)
        self.assertEqual(caught.exception.code,400)
        self.assertIn('too large',json.load(caught.exception)['error'])
        req=Request(endpoint,data=b' '*(MAX_METHOD_PUBLICATION_BODY+1),headers=headers)
        with self.assertRaises(HTTPError) as caught:urlopen(req)
        self.assertEqual(caught.exception.code,400)
        self.assertIn('too large',json.load(caught.exception)['error'])
        with urlopen(Request(endpoint,data=payload,headers=headers)) as r:
            self.assertEqual(json.load(r)['body'],body)

    def test_existing_suggestion_import_is_unverified_and_idempotent(self):
        self.workspace.mutate('lamp',lambda s:s['suggestions'].append({'id':'suggestion','title':'Reusable render setup',
            'reason':'Worth reviewing','reference':'artifacts/check.py','channel':'owner','status':'pending'}))
        m=self.workspace.action('lamp','method',{'operation':'from_suggestion','suggestion_id':'suggestion'})
        again=self.workspace.action('lamp','method',{'operation':'from_suggestion','suggestion_id':'suggestion'})
        self.assertEqual(m['id'],again['id']);self.assertEqual(m['uses'][0]['outcome'],'unverified')
        self.assertEqual(len(m['uses']),1)
        self.assertFalse((self.repo/'knowledge/methods').exists())

    def test_agent_reports_ingest_methods_and_descriptions_without_interrupting_scope(self):
        original=copy.deepcopy(self.workspace.snapshot('lamp')['requirements'])
        runtime=self.runtime(lambda *args:response(decisions=[],method_observations=[observation()],
            artifact_descriptions=[{'path':str(self.plan_path.relative_to(self.project)),'title':'Lamp study package'}]))
        runtime.submit('lamp','owner','Review design practice')
        s=self.wait_for(lambda s: s['jobs'][0]['status']=='complete')
        self.assertEqual(s['requirements'],original)
        self.assertEqual(s['methods'][0]['title'],'Check model transforms')
        self.assertEqual(self.workspace.artifacts('lamp')[0]['title'],'Lamp study package')
        self.assertFalse((self.repo/'knowledge/methods').exists())

    def test_publication_api_csrf_and_script_preview_is_inert(self):
        (self.project/'artifacts/check.py').write_text('print("example")')
        m=self.record()
        runtime=self.runtime(lambda *args:response(decisions=[]))
        server=WebServer(('127.0.0.1',0),self.workspace,runtime)
        self.addCleanup(server.server_close);self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        url=f'http://127.0.0.1:{server.server_address[1]}'
        endpoint=url+f'/api/projects/lamp/methods/{m["id"]}/publication'
        with urlopen(endpoint) as r:draft=json.load(r)
        req=Request(endpoint,data=json.dumps({**draft,'request_id':'http'}).encode(),headers={'Content-Type':'application/json'})
        with self.assertRaises(HTTPError) as caught:urlopen(req)
        self.assertEqual(caught.exception.code,403)
        req.add_header('X-FabSync-Token',server.token)
        with urlopen(req) as r:self.assertEqual(r.status,200)
        with urlopen(url+'/api/projects/lamp/file?path=artifacts/check.py') as r:
            self.assertTrue(r.headers['Content-Type'].startswith('text/plain'))
            self.assertIn('sandbox',r.headers['Content-Security-Policy'])
