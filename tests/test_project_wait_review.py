import json
import threading
import unittest
from unittest.mock import patch

from capability_fixture import catalog
from fab_sync.capability_mcp import project_wait_review_tool
from fab_sync.web import communications, project_wait_review
from fab_sync.web.agents import CodexProvider
from fab_sync.web.isolation import approved_tools
from fab_sync.web.v3_policy import digest
from fab_sync.web.workspace import Workspace
from framework_fixture import aligned_fixture
from test_v3_stage1 import action, assign, report
import test_web
from test_web import WebFixture


class ProjectWaitReviewTests(WebFixture):
    task = 'project-review'
    wait = action('dispose_project', state='waiting', reason='Still awaiting the authorized scope decision.',
                  wake_on='A response to the decision.', wait_for=[{'kind': 'human_response', 'id': 'choice'}],
                  references=[], goal_ids=['g1'], economic_stop=None)

    def setUp(self):
        super().setUp()
        (self.repo/'state/v3.json').write_text('{}')
        self.workspace=Workspace(self.repo)
        self.workspace.mutate('lamp',aligned_fixture)
        self.workspace.action('lamp','outcome.create', {
            'key':'digital','title':'Image delivery','owner':'Image owner','work_kind':'exploration',
            'purpose':'Verify usable local output.','success_criteria':'A tested local receipt.',
            'goal_ids':['g1'],'requirement_ids':[]})
        def setup(state):
            state['jobs'].append({'id':self.task,'channel':'orchestrator','status':'running','v3':True})
            state['outcomes']['digital'].update(goal_attainment='achieved',status='active',
                next_step='Join the automatic offline handoff in one fixture.')
        self.workspace.mutate('lamp',setup)

    def client(self, turns):
        client=test_web.AgentAccessTests.fake_client(self)
        client.messages=iter(turns)
        request=client.request
        def respond(method, params, **kwargs):
            if method=='plugin/list':
                return {'marketplaces':[]}
            if method=='mcpServerStatus/list' and params.get('threadId'):
                return catalog('fabsync_web','fabsync_knowledge','fabsync_resources','workshop',project_wait=True)
            return request(method,params,**kwargs)
        client.request=respond
        return client

    @staticmethod
    def reply(result):
        return [
            {'method':'item/completed','params':{'item':{'type':'agentMessage','text':json.dumps(result)}}},
            {'method':'turn/completed','params':{'turn':{'status':'completed'}}},
        ]

    def run_turns(self, turns):
        client=self.client(turns)
        events=[]
        job={'id':self.task,'channel':'orchestrator','role':'orchestrator','prompt':'Coordinate.',
             'v3':True,'writable_directory':str(self.project/'artifacts/coordination')}
        result=CodexProvider(self.repo)._turn(client,self.workspace.execution_snapshot('lamp'),job,
            lambda kind,data:events.append((kind,data)),threading.Event())
        return result,[params for method,params in client.calls if method=='turn/start'],events

    def test_view_is_read_only_and_includes_bounded_work_beyond_achieved_goals(self):
        before=self.workspace.state_snapshot('lamp')
        view=project_wait_review_tool(self.project,self.task).handler({})['project_wait_review']
        self.assertEqual(view['end_state'][0]['id'],'g1')
        lane=next(row for row in view['workstreams'] if row['key']=='digital')
        self.assertEqual(lane['standing_goal'],'achieved')
        self.assertIn('automatic offline handoff',lane['saved_next_step'])
        self.assertEqual(before['version'],self.workspace.state_snapshot('lamp')['version'])
        self.assertIn('project_wait_review',approved_tools({'v3':True,'channel':'orchestrator'})['fabsync_web'])
        for role in ('owner','discussion','guide'):
            self.assertNotIn('project_wait_review',approved_tools({'v3':True,'channel':role})['fabsync_web'])
        with self.assertRaisesRegex(ValueError,'current execution orchestrator'):
            project_wait_review_tool(self.project,'wrong-task').handler({})

    def test_ordinary_assignment_uses_one_turn_and_never_reads_the_view(self):
        assignment=report(assign('digital'))
        with patch('fab_sync.web.project_wait_review.read') as read:
            result,turns,_=self.run_turns(self.reply(assignment))
        self.assertEqual(result,assignment)
        self.assertEqual(len(turns),1)
        read.assert_not_called()

    def test_unreviewed_wait_gets_live_view_and_can_turn_into_an_assignment(self):
        result,turns,events=self.run_turns(self.reply(report(self.wait))+self.reply(report(assign('digital'))))
        self.assertEqual(result,report(assign('digital')))
        self.assertEqual(len(turns),2)
        self.assertNotIn(project_wait_review.QUESTION,turns[0]['input'][0]['text'])
        self.assertIn(project_wait_review.QUESTION,turns[1]['input'][0]['text'])
        self.assertIn('Join the automatic offline handoff',turns[1]['input'][0]['text'])
        self.assertFalse(any('project_wait_review' in value for _,value in events))

    def test_tool_review_allows_a_wait_in_one_turn_and_is_bound_to_the_decision(self):
        view=project_wait_review.read(self.project,self.task)
        observation={'method':'item/completed','params':{'item':{'type':'mcpToolCall','server':'fabsync_web',
            'tool':'project_wait_review','status':'completed','result':{'structuredContent':{'project_wait_review':view}}}}}
        result,turns,events=self.run_turns([observation]+self.reply(report(self.wait)))
        self.assertEqual(result,report(self.wait))
        self.assertEqual(len(turns),1)
        review=next(value['project_wait_review'] for _,value in events if 'project_wait_review' in value)
        self.assertEqual(review['source'],'on_demand')
        self.assertEqual(review['decision'],digest(self.wait['value']))

        state=self.workspace.state_snapshot('lamp')
        state['decisions'].append({'id':'choice','status':'pending','headline':'A scope decision','summary':'Choose scope.'})
        job={'id':self.task,'channel':'orchestrator','execution_contract_version':3,
             'runtime_instance':{'id':'native'},'codex_turn_id':review['turn_id']}
        normalized={'coordination_disposition':self.wait['value'],'assignments':[]}
        with self.assertRaisesRegex(ValueError,'Review the current project view'):
            communications.finish(state,normalized,job)
        self.assertNotIn('coordination_disposition',state)
        communications.finish(state,normalized,{**job,'project_wait_review':review})
        self.assertEqual(state['coordination_disposition']['state'],'waiting')

    def test_stale_or_failed_tool_review_requires_a_refresh(self):
        view=project_wait_review.read(self.project,self.task)
        self.workspace.mutate('lamp',lambda state: state['outcomes']['digital'].update(
            next_step='A more current independent action.'))
        for status,observed in (('completed',view),('failed',project_wait_review.read(self.project,self.task))):
            with self.subTest(status=status):
                observation={'method':'item/completed','params':{'item':{'type':'mcpToolCall','server':'fabsync_web',
                    'tool':'project_wait_review','status':status,'result':{'structuredContent':{'project_wait_review':observed}}}}}
                _,turns,events=self.run_turns([observation]+self.reply(report(self.wait))+self.reply(report(self.wait)))
                self.assertEqual(len(turns),2)
                self.assertIn('A more current independent action.',turns[1]['input'][0]['text'])
                review=next(value['project_wait_review'] for _,value in events if 'project_wait_review' in value)
                self.assertEqual(review['source'],'before_save')


if __name__ == '__main__':
    unittest.main()
