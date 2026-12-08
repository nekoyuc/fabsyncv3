from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from hashlib import sha256
import json
import threading
from urllib.error import HTTPError
from urllib.request import urlopen

from test_web import WebFixture
from coordination_fixture import plan
from test_web_requests import update
from fab_sync.blend_aliases import MANIFEST
from fab_sync.project_registry import register_project
from fab_sync.web.coordination import apply_plan
from fab_sync.web.context import build_context
from fab_sync.web.documents import attach_existing, detail, save
from fab_sync.web.file_keys import register, resolve
from fab_sync.web.requests import apply_updates, create, instruction_targets
from fab_sync.web.server import WebServer
from fab_sync.web.workspace import Workspace, safe_file


class FileKeyTests(WebFixture):
    def write(self, name, body='Saved evidence'):
        path=self.project/'artifacts'/name
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(body)
        return path.relative_to(self.project).as_posix()

    def catalog(self):
        return {f['path']:f for f in self.workspace.artifacts('lamp')}

    def test_keys_survive_title_changes_reordering_restarts_and_deletion(self):
        path=self.write('guide.md','# Physical heading')
        first=self.catalog()[path]
        self.assertRegex(first['file_key'],r'^DOC-\d{3,}$')
        self.workspace.mutate('lamp',lambda s:s.setdefault('artifact_metadata',{}).update({path:{'title':'Canonical viewing instructions'}}))
        self.write('aaa.md','# A later file')
        self.workspace=Workspace(self.repo)
        current=self.catalog()[path]
        self.assertEqual(first['file_key'],current['file_key'])
        resolved=resolve(self.workspace,'lamp',first['file_key'].lower())
        self.assertEqual(resolved['target'],path)
        self.assertEqual(resolved['canonical_title'],'Canonical viewing instructions')
        (self.project/path).unlink()
        replacement=self.write('replacement.md')
        self.assertNotEqual(self.catalog()[replacement]['file_key'],first['file_key'])
        with self.assertRaises(FileNotFoundError):resolve(self.workspace,'lamp',first['file_key'])

    def test_blender_redirects_keep_old_ids_and_reject_changed_revisions(self):
        legacy = self.write('owner/tool-copy.blend')
        canonical = self.write('owner/retained.blend')
        before = self.catalog()
        old_key, new_key = (before[p]['file_key'] for p in (legacy, canonical))
        old_path, new_path = (self.project / p for p in (legacy, canonical))
        document_link = 'artifacts/webui/published/fixture/retained.blend'
        pin = {'target': canonical, 'sha256': sha256(new_path.read_bytes()).hexdigest()}
        (self.project / MANIFEST).write_text(json.dumps({
            'schema': 1,
            'aliases': {legacy: {**pin, 'canonical_file_key': new_key}},
            'document_links': {document_link: pin},
        }))
        old_path.unlink()
        old_path.symlink_to(new_path.name)

        self.assertEqual(resolve(self.workspace, 'lamp', old_key),
                         resolve(self.workspace, 'lamp', new_key))
        self.assertNotIn(legacy, self.catalog())
        self.assertEqual(safe_file(self.project, document_link), new_path)

        new_path.write_text('Different revision')
        for reference in (legacy, document_link):
            with self.subTest(reference=reference), self.assertRaisesRegex(ValueError, 'no longer matches'):
                safe_file(self.project, reference)

    def test_families_concurrent_registration_and_no_workflow_mutation(self):
        paths=[self.write(n) for n in ['guide.md','receipt.pdf','view.svg','part.3mf','data.csv']]
        before=self.workspace.snapshot('lamp')
        def enroll(_):return register(self.workspace,'lamp',before,[{'path':p} for p in paths])
        with ThreadPoolExecutor(max_workers=4) as pool:results=list(pool.map(enroll,range(8)))
        self.assertTrue(all(r==results[0] for r in results))
        keys=[results[0][p]['file_key'] for p in paths]
        self.assertEqual([k.split('-')[0] for k in keys],['DOC','DOC','IMG','MODEL','FILE'])
        self.assertEqual(len(keys),len(set(keys)))
        self.assertEqual(self.workspace.snapshot('lamp'),before)

    def test_managed_versions_share_key_and_resolve_exact_original(self):
        data={'operation':'note','request_id':'first','title':'Saved viewing guide','body':'# Original instructions'}
        first=save(self.workspace,'lamp',data)
        old=detail(self.workspace,'lamp',first['id'],1)
        key=old['document']['file_key']
        save(self.workspace,'lamp',{**data,'request_id':'second','expected_revision':1,'body':'# Revised instructions'},first['id'])
        latest=detail(self.workspace,'lamp',first['id'])
        self.assertEqual(latest['document']['file_key'],key)
        self.assertEqual(resolve(self.workspace,'lamp',key+'@1')['target'],first['id']+'@1')
        self.assertEqual(resolve(self.workspace,'lamp',key)['target'],first['id']+'@2')
        self.assertEqual((self.project/old['version']['path']).read_text(),'# Original instructions\n')
        self.assertEqual({f['file_key'] for f in self.catalog().values() if f.get('document_id')==first['id']},{key})
        save(self.workspace,'lamp',{'operation':'metadata','request_id':'rename','title':'Canonical renamed guide','expected_revision':2},first['id'])
        ref=resolve(self.workspace,'lamp',key+'@1')
        self.assertEqual(ref['file_key'],key)
        self.assertEqual(ref['canonical_title'],'Canonical renamed guide')
        self.assertEqual(ref['document_version'],1)
        with self.assertRaises(FileNotFoundError):resolve(self.workspace,'lamp',key+'@99')

    def test_attaching_cataloged_file_keeps_key_and_original_bytes(self):
        path=self.write('original.pdf','Original receipt bytes')
        key=self.catalog()[path]['file_key']
        part=self.workspace.snapshot('lamp')['parts'][0]['id']
        attach_existing(self.workspace,'lamp',{'part_id':part,'path':path})
        ref=resolve(self.workspace,'lamp',key)
        self.assertEqual(ref['kind'],'artifact')
        self.assertEqual(ref['target'],path)
        self.assertEqual(self.catalog()[path]['file_key'],key)
        self.assertEqual((self.project/path).read_text(),'Original receipt bytes')

    def test_snapshot_enriches_only_known_files_and_preserves_exact_targets(self):
        path=self.write('guide.md','# A physical heading')
        other=self.write('unreferenced.md')
        ref={'kind':'artifact','target':path,'label':'Different prose description'}
        def seed(s):
            s['artifact_metadata']={path:{'title':'Canonical guide'}}
            create(s,{'authority_area':'personal_preference','headline':'View saved evidence','summary':'Follow the guide.','detail':'Read only.','options':[],
                      'references':[ref],'instruction_targets':[path]},'orchestrator')
        self.workspace.mutate('lamp',seed)
        state=self.workspace.snapshot('lamp');enriched=state['decisions'][0]['references'][0]
        self.assertEqual(enriched['target'],path)
        self.assertEqual(enriched['label'],ref['label'])
        self.assertEqual(enriched['canonical_title'],'Canonical guide')
        self.assertEqual(state['file_references'][enriched['file_key']]['target'],path)
        self.catalog()
        self.assertNotIn(other,[r['target'] for r in self.workspace.snapshot('lamp')['file_references'].values()])
        db,_=self.workspace._connect('lamp')
        try:raw=json.loads(db.execute('SELECT body FROM workspace').fetchone()[0])
        finally:db.close()
        self.assertNotIn('file_references',raw)
        self.assertNotIn('file_key',raw['decisions'][0]['references'][0])

    def test_key_resolution_is_project_scoped_and_rejects_unsafe_files(self):
        path=self.write('guide.md');key=self.catalog()[path]['file_key']
        other=self.base/'projects/other';other.mkdir()
        register_project(self.repo,other,'other')
        with self.assertRaises(FileNotFoundError):resolve(self.workspace,'other',key)
        with self.assertRaises(ValueError):resolve(self.workspace,'lamp',key+'@1')
        with self.assertRaises(ValueError):resolve(self.workspace,'lamp','../../secret')
        outside=self.base/'outside.md';outside.write_text('Outside project')
        (self.project/path).unlink();(self.project/path).symlink_to(outside)
        with self.assertRaises(ValueError):resolve(self.workspace,'lamp',key)

    def test_instruction_target_validation_refresh_and_repeated_plan(self):
        path=self.write('guide.md')
        ref={'kind':'artifact','target':path,'label':'Instructions'}
        for invalid in [[path],['DOC-001'],[path]*4]:
            with self.assertRaises(ValueError):instruction_targets(invalid,[])
        self.assertEqual(instruction_targets([path,path],[ref]),[path])
        p=plan();p['prerequisites'][0].update(references=[ref],instruction_targets=[path])
        job={'id':'review','channel':'orchestrator'}
        self.workspace.mutate('lamp',lambda s:apply_plan(s,p,job))
        d=self.workspace.snapshot('lamp')['decisions'][0]
        self.assertEqual(d['instruction_targets'],[path])
        repeat=deepcopy(p);repeat['expected_revision']=1
        self.workspace.mutate('lamp',lambda s:apply_plan(s,repeat,job))
        d=self.workspace.snapshot('lamp')['decisions'][0]
        self.assertEqual(d['request_revision'],1)
        self.workspace.mutate('lamp',lambda s:apply_updates(s,[update(d,references=[ref])],job))
        self.assertEqual(self.workspace.snapshot('lamp')['decisions'][0]['instruction_targets'],[path])
        self.assertEqual(self.workspace.snapshot('lamp')['coordination_plan']['prerequisites'][0]['instruction_targets'],[path])
        # A legacy plan omitting presentation pointers preserves a valid primary file.
        current=deepcopy(self.workspace.snapshot('lamp')['coordination_plan'])
        current['expected_revision']=current.pop('revision')
        current['prerequisites'][0].pop('instruction_targets')
        self.workspace.mutate('lamp',lambda s:apply_plan(s,current,job))
        self.assertEqual(self.workspace.snapshot('lamp')['decisions'][0]['instruction_targets'],[path])
        # Removing the file reference also removes its primary action.
        current=deepcopy(self.workspace.snapshot('lamp')['coordination_plan'])
        current['expected_revision']=current.pop('revision')
        current['prerequisites'][0].pop('instruction_targets')
        current['prerequisites'][0]['references']=[]
        self.workspace.mutate('lamp',lambda s:apply_plan(s,current,job))
        self.assertEqual(self.workspace.snapshot('lamp')['decisions'][0]['instruction_targets'],[])

    def test_agent_context_exports_registered_keys_without_database_access(self):
        path=self.write('guide.md','# Existing instructions')
        self.workspace.mutate('lamp',lambda s:s.setdefault('artifact_metadata',{}).update({path:{'title':'Canonical guide'}}))
        state=self.workspace.snapshot('lamp');key=state['artifact_metadata'][path]['file_key']
        built=build_context(state,{'id':'keys','channel':'orchestrator','role':'orchestrator','prompt':f'Refer to {key}.'},
                            writable_roots=[str(self.project)],local_skills=[],models=[])
        context=json.loads(built.text)
        exported=json.loads((self.project/context['context_sources']['file_references']['path']).read_text())
        self.assertEqual(exported[key]['target'],path)
        self.assertEqual(exported[key]['canonical_title'],'Canonical guide')
        self.assertIn(key,context['file_references'])
        self.assertNotIn('workspace.sqlite3',json.dumps(context['context_sources']))

    def test_read_only_api_returns_pinned_version_and_unknown_key_404(self):
        doc=save(self.workspace,'lamp',{'operation':'note','request_id':'note','title':'Guide','body':'# Guide'})
        key=detail(self.workspace,'lamp',doc['id'])['document']['file_key']
        runtime=self.runtime(lambda *args:None)
        server=WebServer(('127.0.0.1',0),self.workspace,runtime)
        worker=threading.Thread(target=server.serve_forever,daemon=True);worker.start()
        self.addCleanup(server.server_close);self.addCleanup(server.shutdown)
        base=f'http://127.0.0.1:{server.server_address[1]}/api/projects/lamp/file-references/'
        with urlopen(base+key+'@1') as stream:ref=json.load(stream)
        self.assertEqual(ref['target'],doc['id']+'@1')
        with self.assertRaises(HTTPError) as error:urlopen(base+'DOC-999999')
        self.assertEqual(error.exception.code,404)
