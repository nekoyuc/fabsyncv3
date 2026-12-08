import copy
import json

from test_web import WebFixture
from fab_sync.web.collections import import_catalog, organization_for, validate_organization
from fab_sync.web.design import save_artifact
from fab_sync.web.agents import ARTIFACT_SCHEMA


class ArtifactCollectionTests(WebFixture):
    def put(self, path, contents='# Study\n'):
        f=self.project/path
        f.parent.mkdir(parents=True,exist_ok=True)
        f.write_text(contents)
        return path

    def document(self):
        report=self.put('artifacts/filing/README.md')
        run=self.put('artifacts/filing/sandbox/run-abc/test-results.json','{"tests_run":65}')
        event=self.put('artifacts/filing/sandbox/run-abc-case/events/001.json','{}')
        other=self.put('artifacts/filing/sandbox/run-abcd-case/events/001.json','{}')
        return {'project':'lamp','organization':{'rules':[
            {'prefix':'artifacts/filing','subjects':['File handling'],'questions':['Does recovery work?'],'parent_report':report,'role':'supporting'},
            {'prefix':'artifacts/filing/sandbox','role':'generated'},
            {'prefix':'artifacts/filing/sandbox','child_prefix':'run-abc','parent_report':run},
        ],'descriptions':{'subjects':{'File handling':'Synthetic recovery evidence.'}}},'artifacts':[
            {'path':report,'title':'Filing prototype','summary':'Synthetic checks, not real media.','parent_report':'','role':'evidence'},
            {'path':run,'title':'Full suite — 65 synthetic checks','parent_report':report,'role':'supporting'},
        ]},report,run,event,other

    def test_inherited_subjects_and_run_boundaries_keep_all_files_accessible(self):
        doc,report,run,event,other=self.document()
        import_catalog(self.workspace,'lamp',doc,True)
        files={r['path']:r for r in self.workspace.artifacts('lamp')}
        self.assertEqual(files[report]['parent_report'],'')
        self.assertEqual(files[run]['parent_report'],report)
        self.assertEqual(files[event]['parent_report'],run)
        self.assertEqual(files[event]['role'],'generated')
        self.assertEqual(files[other]['parent_report'],report)
        self.assertEqual(files[event]['subjects'],['File handling'])
        self.assertEqual(files[event]['collections'],[])
        override=organization_for(event,doc['organization'],{'subjects':['Reviewed topic'],'objects':['Lamp']})
        self.assertEqual(override['subjects'],['Reviewed topic'])
        self.assertEqual(override['questions'],['Does recovery work?'])

    def test_bundles_exports_but_not_variants_or_revisions(self):
        for directory in ['artifacts/study','artifacts/study/revision-1']:
            for ext in ['png','svg','pdf']:self.put(directory+'/layout.'+ext,'fixture')
        for name in ['variant-A.3mf','variant-B.3mf','different.png']:self.put('artifacts/study/'+name,'fixture')
        files={r['path']:r for r in self.workspace.artifacts('lamp')}
        self.assertEqual(files['artifacts/study/layout.png']['bundle_id'],files['artifacts/study/layout.pdf']['bundle_id'])
        self.assertNotEqual(files['artifacts/study/layout.png']['bundle_id'],files['artifacts/study/revision-1/layout.png']['bundle_id'])
        for name in ['variant-A.3mf','variant-B.3mf','different.png']:self.assertNotIn('bundle_id',files['artifacts/study/'+name])

    def test_missing_or_cyclic_parents_cannot_hide_evidence(self):
        a=self.put('artifacts/a.md');b=self.put('artifacts/b.md');c=self.put('artifacts/c.md')
        def update(s):
            for child,parent in [(a,b),(b,a),(c,'artifacts/missing.md')]:
                save_artifact(s,{'path':child,'title':child,'parent_report':parent},'designing')
        self.workspace.mutate('lamp',update)
        files={r['path']:r for r in self.workspace.artifacts('lamp')}
        self.assertFalse(files[c]['parent_report'])
        for child in [a,b]:
            visited=set()
            while child:
                self.assertNotIn(child,visited);visited.add(child);child=files[child]['parent_report']
        self.assertEqual(len(files),4)

    def test_development_history_uses_existing_reports_without_saved_metadata(self):
        report=self.put('artifacts/study/README.md')
        retained=self.put('artifacts/study/development-first/README.md')
        old_model=self.put('artifacts/study/development-first/model.obj','v 0 0 0')
        old_check=self.put('artifacts/study/history-first-check/check.json','{}')
        orphan=self.put('artifacts/standalone/revisions/r1/model.obj','v 0 0 0')
        current=self.put('artifacts/study/baseline.obj','v 0 0 0')
        before=self.workspace.snapshot('lamp')
        files={r['path']:r for r in self.workspace.artifacts('lamp')}
        self.assertEqual(files[retained]['parent_report'],report)
        self.assertEqual(files[old_model]['parent_report'],retained)
        self.assertEqual(files[old_check]['parent_report'],report)
        self.assertEqual(files[orphan]['parent_report'],'')
        for path in [retained,old_model,old_check,orphan]:self.assertEqual(files[path]['role'],'history')
        self.assertEqual(files[current]['role'],'evidence')
        self.assertEqual(files[current]['parent_report'],'')
        after=self.workspace.snapshot('lamp')
        self.assertEqual(after.get('artifact_metadata',{}),before.get('artifact_metadata',{}))
        self.assertEqual(after.get('artifact_organization'),before.get('artifact_organization'))
        self.assertEqual((self.project/old_model).read_text(),'v 0 0 0')

    def test_explicit_history_organization_overrides_folder_defaults(self):
        report=self.put('artifacts/study/README.md')
        independent=self.put('artifacts/study/development-current/model.obj','v 0 0 0')
        linked=self.put('artifacts/study/revisions/independent.md')
        def update(s):
            save_artifact(s,{'path':independent,'title':'Independent review output','role':'evidence'},'designing')
            save_artifact(s,{'path':linked,'title':'Independent history','role':'history','parent_report':''},'designing')
        self.workspace.mutate('lamp',update)
        files={r['path']:r for r in self.workspace.artifacts('lamp')}
        self.assertEqual(files[independent]['role'],'evidence')
        self.assertEqual(files[independent]['parent_report'],'')
        self.assertEqual(files[linked]['role'],'history')
        self.assertEqual(files[linked]['parent_report'],'')
        self.workspace.mutate('lamp',lambda s:s.update(artifact_organization={'rules':[
            {'prefix':'artifacts/study/development-current','role':'generated','parent_report':report}]}))
        files={r['path']:r for r in self.workspace.artifacts('lamp')}
        self.assertEqual(files[independent]['role'],'evidence')
        self.assertEqual(files[independent]['parent_report'],report)

    def test_legacy_manager_updates_preserve_facets_and_human_descriptions(self):
        path=str(self.plan_path.relative_to(self.project))
        self.workspace.mutate('lamp',lambda s:save_artifact(s,{'path':path,'title':'Manager plan','subjects':['Lighting'],'parent_report':'','role':'evidence'},'designing'))
        self.workspace.action('lamp','artifact-metadata',{'path':path,'title':'Human title','summary':'Reviewed context','expected_revision':1})
        self.workspace.mutate('lamp',lambda s:save_artifact(s,{'path':path,'title':'Legacy overwrite','summary':'New manager text'},'designing'))
        row=self.workspace.artifacts('lamp')[0]
        self.assertEqual(row['title'],'Human title');self.assertEqual(row['summary'],'Reviewed context')
        self.assertEqual(row['subjects'],['Lighting'])

    def test_catalog_import_is_previewable_atomic_and_preserves_workflow(self):
        doc,report,run,event,other=self.document()
        before=self.workspace.snapshot('lamp')
        original={p:(self.project/p).read_bytes() for p in [report,run,event,other]}
        preview=import_catalog(self.workspace,'lamp',doc)
        self.assertEqual(preview['descriptions_changed'],2)
        self.assertEqual(before,self.workspace.snapshot('lamp'))
        invalid=copy.deepcopy(doc);invalid['artifacts'].append({'path':'../outside.md','title':'Outside'})
        with self.assertRaises(ValueError):import_catalog(self.workspace,'lamp',invalid,True)
        self.assertEqual(before,self.workspace.snapshot('lamp'))
        import_catalog(self.workspace,'lamp',doc,True)
        after=self.workspace.snapshot('lamp')
        for key in before:
            if key not in {'artifact_metadata','artifact_organization','activity','version','updated_at','file_references'}:self.assertEqual(before[key],after[key],key)
        self.assertEqual(original,{p:(self.project/p).read_bytes() for p in original})
        self.assertEqual(import_catalog(self.workspace,'lamp',doc)['descriptions_changed'],0)
        self.workspace.action('lamp','artifact-metadata',{'path':report,'title':'Reviewed filing report','expected_revision':1})
        import_catalog(self.workspace,'lamp',doc,True)
        self.assertEqual(self.workspace.snapshot('lamp')['artifact_metadata'][report]['title'],'Reviewed filing report')

    def test_invalid_organization_rejected_and_agent_schema_supports_facets(self):
        for rule in [{'prefix':'../elsewhere'},{'prefix':'artifacts','child_prefix':'../run'},
                     {'prefix':'artifacts','subjects':'not an array'},{'prefix':'artifacts','role':'approved'},
                     {'prefix':'artifacts','parent_report':'/etc/passwd'}]:
            with self.assertRaises(ValueError):validate_organization({'rules':[rule]})
        for key in ['subjects','objects','questions','role','parent_report','bundle']:
            self.assertIn(key,ARTIFACT_SCHEMA['properties'])

