from copy import deepcopy
import json
import math
from pathlib import Path

from test_web import WebFixture, response
from fab_sync.web.sketchbook import add, action
from fab_sync.web.context import build_context
from fab_sync.web.workspace import Workspace


class SketchbookTests(WebFixture):
    def note(self, text='Maybe the folds are the interesting part.', **kwargs):
        return self.workspace.action('lamp','sketchbook',dict({'operation':'add','text':text,'request_id':'human-note'},**kwargs))

    def test_scraps_need_no_title_and_remain_project_owned(self):
        before=self.workspace.snapshot('lamp')
        row=self.note()
        after=Workspace(self.repo).snapshot('lamp')
        self.assertEqual(after['sketchbook']['fragments'][0]['id'],row['id'])
        self.assertNotIn('status',row)
        self.assertEqual(row['subject'],'')
        for key in ('requirements','jobs','decisions','metrics'):
            self.assertEqual(before[key],after[key])
        self.assertFalse((self.repo/'knowledge/lessons').exists())

    def test_retry_safe_add_and_concurrent_edits_preserve_history(self):
        row=self.note()
        self.assertEqual(self.note()['id'],row['id'])
        with self.assertRaises(ValueError):self.note('A different request under the same identifier')
        edited=self.workspace.action('lamp','sketchbook',dict(operation='edit',id=row['id'],expected_revision=1,text='More like a lantern.'))
        self.assertEqual(edited['actor'],'Human')
        self.assertEqual(edited['history'][0]['before']['text'],row['text'])
        with self.assertRaisesRegex(ValueError,'changed'):
            self.workspace.action('lamp','sketchbook',dict(operation='edit',id=row['id'],expected_revision=1,text='Overwrite'))

    def test_positions_connections_and_put_away_survive_restart(self):
        a=self.note();b=self.note('A second thought',request_id='another')
        link=self.workspace.action('lamp','sketchbook',dict(operation='connect',source=a['id'],target=b['id'],label='Maybe related'))
        again=self.workspace.action('lamp','sketchbook',dict(operation='connect',source=b['id'],target=a['id']))
        self.assertEqual(link['id'],again['id'])
        moved=self.workspace.action('lamp','sketchbook',dict(operation='move',id=a['id'],expected_revision=1,position={'x':680,'y':70}))
        for invalid in ({'x':math.nan,'y':1},{'x':True,'y':3},{'x':-1,'y':1}):
            with self.assertRaises(ValueError):
                self.workspace.action('lamp','sketchbook',dict(operation='move',id=a['id'],expected_revision=moved['revision'],position=invalid))
        hidden=self.workspace.action('lamp','sketchbook',dict(operation='archive',id=a['id'],expected_revision=moved['revision']))
        restored=self.workspace.action('lamp','sketchbook',dict(operation='restore',id=a['id'],expected_revision=hidden['revision']))
        self.assertFalse(restored['archived'])
        self.assertEqual(Workspace(self.repo).snapshot('lamp')['sketchbook']['connections'],[link])
        self.workspace.action('lamp','sketchbook',dict(operation='disconnect',id=link['id']))
        self.assertEqual(self.workspace.snapshot('lamp')['sketchbook']['connection_history'][0]['label'],'Maybe related')

    def test_agents_append_only_short_attributed_deduplicated_notes(self):
        human=self.note()
        def append(s,row):return add(s,row,self.project,actor='designing agent',job_id='task-1')
        data={'key':'folds','text':'Could the folds become part of the shade?','subject':'Light','url':'','references':[]}
        agent=self.workspace.mutate('lamp',lambda s:append(s,data))
        self.assertEqual(self.workspace.mutate('lamp',lambda s:append(s,data))['id'],agent['id'])
        self.workspace.mutate('lamp',lambda s:append(s,{**data,'key':'two'}))
        self.workspace.mutate('lamp',lambda s:append(s,{**data,'key':'three'}))
        with self.assertRaisesRegex(ValueError,'three'):
            self.workspace.mutate('lamp',lambda s:append(s,{**data,'key':'four'}))
        with self.assertRaises(ValueError):
            self.workspace.mutate('lamp',lambda s:add(s,{**data,'text':'x'*501},self.project,actor='agent',job_id='task-2'))
        saved=self.workspace.snapshot('lamp')['sketchbook']['fragments']
        self.assertEqual(saved[0],human)
        self.assertEqual(saved[1]['actor'],'designing agent')

    def test_empty_unsafe_and_missing_references_rejected(self):
        for kwargs in ({'text':''},{'text':'Maybe','url':'javascript:alert(1)'},
                       {'text':'Maybe','references':[{'kind':'artifact','target':'../outside','label':'Outside'}]},
                       {'text':'Maybe','references':[{'kind':'document','target':'1234567890123456@1','label':'Missing'}]}):
            with self.assertRaises((ValueError,FileNotFoundError)):
                self.workspace.action('lamp','sketchbook',dict(operation='add',request_id='unsafe',**kwargs))

    def test_vector_doodles_are_inline_editable_and_create_no_attachments(self):
        sketch={'width':800,'height':520,'strokes':[[[12,20],[200.5,180],[800,520]]]}
        before=self.workspace.snapshot('lamp')
        files=set(self.project.rglob('*'))
        row=self.note('',sketch=sketch)
        self.assertEqual(Workspace(self.repo).snapshot('lamp')['sketchbook']['fragments'][0]['sketch'],sketch)
        changed=self.workspace.action('lamp','sketchbook',dict(operation='edit',id=row['id'],expected_revision=1,text='A new thought',sketch=sketch))
        self.assertEqual(changed['history'][0]['before']['sketch'],sketch)
        self.assertEqual(self.workspace.snapshot('lamp').get('documents'),before.get('documents'))
        self.assertFalse(any(p.suffix.lower() in {'.png','.jpg','.webp','.svg'} for p in set(self.project.rglob('*'))-files))

    def test_only_bounded_numeric_vector_strokes_are_accepted(self):
        valid={'width':800,'height':520,'strokes':[[[0,0],[800,520]]]}
        invalid=['<svg onload="alert(1)"/>',{**valid,'svg':'<svg/>'},{**valid,'strokes':[]},
                 {**valid,'strokes':[[[math.nan,0]]]}, {**valid,'strokes':[[[True,0]]]},
                 {**valid,'strokes':[[[801,0]]]}, {**valid,'strokes':[[[0,-1]]]},
                 {**valid,'strokes':[[[0,0]]*2001]}, {**valid,'strokes':[[[0,0]]]*161},
                 {**valid,'strokes':[[[0,0]]*2000]*4}]
        for sketch in invalid:
            with self.subTest(sketch=str(sketch)[:80]),self.assertRaises(ValueError):
                self.note('',sketch=sketch)

    def test_agent_report_ingestion_and_bounded_context(self):
        note={'key':'texture','text':'This render suggests a softer surface.','subject':'Surface','url':'','references':[]}
        runtime=self.runtime(lambda *args:response(decisions=[],sketchbook_notes=[note]))
        runtime.submit('lamp','owner','Notice an interesting possibility')
        saved=self.wait_for(lambda s:s['jobs'][-1]['status']=='complete')
        self.assertEqual(saved['sketchbook']['fragments'][0]['text'],note['text'])
        context=build_context(saved,{'id':'next','channel':'owner','role':'manager','prompt':'Explore the surface'},writable_roots=[str(self.project)],local_skills=[],models=[])
        packet=json.loads(context.text)
        self.assertEqual(packet['sketchbook'][0]['text'],note['text'])
        full=self.project/packet['context_sources']['sketchbook']['path']
        self.assertEqual(json.loads(full.read_text())['fragments'][0]['job_id'],saved['jobs'][-1]['id'])
        self.assertNotIn('sketchbook',json.loads((self.project/packet['context_sources']['project']['path']).read_text()))

    def test_method_ideas_share_existing_pipeline_without_data_loss(self):
        idea=self.workspace.action('lamp','suggestion',dict(operation='create',title='A transform check',reason='Might catch mirrored exports.',reference='artifacts/check.py',request_id='idea-1'))
        repeated=self.workspace.action('lamp','suggestion',dict(operation='create',title='A transform check',reason='Might catch mirrored exports.',reference='artifacts/check.py',request_id='idea-1'))
        self.assertEqual(idea['id'],repeated['id'])
        method=self.workspace.action('lamp','method',dict(operation='from_suggestion',suggestion_id=idea['id']))
        self.assertEqual(method['status'],'candidate')
        original=self.workspace.snapshot('lamp')['suggestions'][0]
        self.assertEqual(original['reference'],'artifacts/check.py')
        self.assertEqual(original['method_id'],method['id'])
        with self.assertRaisesRegex(ValueError,'became a method'):
            self.workspace.action('lamp','suggestion',dict(operation='edit',id=idea['id'],expected_revision=1,title='Overwrite',reason='Changed'))
