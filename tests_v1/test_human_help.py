import io
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from fab_sync.app_server import (
    AppServerClient, AppServerError, ExecutionLogger, PREVIEW_INSTRUCTIONS, PLANNER_INSTRUCTIONS,
    EXECUTOR_INSTRUCTIONS, DESIGN_REVIEWER_INSTRUCTIONS, SHIPPER_INSTRUCTIONS, run,
)
from fab_sync.cli import _console_human_help, main
from fab_sync.human_help import HUMAN_HELP_TOOL, HumanHelpDeferred
from fab_sync.progress import TurnProgress
from test_app_server import PREVIEW
from test_progress import TimedMessages


QUESTION = {"question": "Where is the required source file?", "context": "Retrieval failed; human help is the last recovery attempt."}


class FakeModelClient(AppServerClient):
    """Exercise the real client event loop and workflow with an in-process model transport."""

    def __init__(self, *args, blocked_stage, revise_final=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.blocked_stage = blocked_stage
        self.revise_final = revise_final
        self.live_stages = []
        self.prompts = []
        self.thread_counter = 0

    def initialize(self):
        pass

    def start_thread(self, **kwargs):
        self.thread_counter += 1
        return f"thread-{self.thread_counter}"

    def run_turn(self, **kwargs):
        self.stage = kwargs['stage']
        return super().run_turn(**kwargs)

    def _finish_fake_turn(self):
        if self.stage.startswith('DESIGN PREVIEW'):
            result = json.dumps(PREVIEW)
        elif self.stage.startswith('MAKER PLAN'):
            result = json.dumps({'plan_title': 'Fixture', 'summary': 'Ready for review', 'bom': [], 'review_artifacts': []})
        elif self.stage.startswith('APPROVED PLAN EXECUTION'):
            result = json.dumps({'summary': 'Fixture complete', 'ready_for_final_review': True, 'purchases': [], 'fabrication': []})
        elif self.stage.startswith('INDEPENDENT DESIGN REVIEW'):
            result = json.dumps({'decision': 'revise' if self.revise_final and self.stage.endswith('1') else 'approved',
                                 'required_changes': ['Improve fixture']})
        else:
            result = 'Fixture fulfillment complete.'
        params = {'threadId': self.thread, 'turnId': self.turn}
        self._messages.put({'method': 'item/completed', 'params': {**params, 'item': {
            'id': 'answer', 'type': 'agentMessage', 'text': result,
        }}})
        self._messages.put({'method': 'turn/completed', 'params': {**params, 'turn': {
            'id': self.turn, 'status': 'completed',
        }}})

    def _send(self, message):
        if message.get('method') == 'turn/start':
            self.live_stages.append(self.stage)
            prompt = message['params']['input'][0]['text']
            self.prompts.append(prompt)
            self.thread = message['params']['threadId']
            self.turn = f"turn-{len(self.live_stages)}"
            self._messages.put({'id': message['id'], 'result': {'turn': {'id': self.turn}}})
            if self.stage == self.blocked_stage and 'Human-help exchanges restored' not in prompt:
                self._messages.put({'id': 'help-call', 'method': 'item/tool/call', 'params': {
                    'threadId': self.thread, 'turnId': self.turn, 'callId': 'help', 'namespace': None,
                    'tool': 'request_human_help', 'arguments': QUESTION,
                }})
            else:
                self._finish_fake_turn()
        elif message.get('id') == 'help-call':
            if not message['result']['success']:
                raise AssertionError(message)
            self._finish_fake_turn()


class HumanHelpTests(unittest.TestCase):
    def test_defer_and_resume_every_role_without_repeating_completed_stages_or_reviews(self):
        stages = [
            'DESIGN PREVIEW — REVISION 1', 'MAKER PLAN — REVISION 1',
            'APPROVED PLAN EXECUTION — CYCLE 1', 'INDEPENDENT DESIGN REVIEW — FINAL CYCLE 1',
            'PACKING AND SHIPPING — DESIGN APPROVED', 'MAKER PLAN — REVISION 2',
        ]
        for blocked_stage in stages:
            with self.subTest(stage=blocked_stage), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                revise = blocked_stage.endswith('REVISION 2')
                review = mock.Mock(return_value={'decision': 'approved'})
                first = FakeModelClient(project_root=root, blocked_stage=blocked_stage, revise_final=revise)
                with self.assertRaises(HumanHelpDeferred):
                    first.execute('make fixture', ExecutionLogger(io.StringIO()), client_design_review=review)
                run_directory = next((root / 'artifacts' / 'runs').iterdir())
                state = json.loads((run_directory / 'human-help-state.json').read_text())
                self.assertEqual(state['requests'][-1]['status'], 'pending')
                self.assertEqual(state['requests'][-1]['stage'], blocked_stage)
                old_reviews = {p.name: p.read_bytes() for p in run_directory.glob('client*review*')}
                self.assertFalse((run_directory / 'run-manifest.json').exists())

                # On restart, answer before any model turn; then reconstruct the interrupted work.
                def answer(request):
                    self.assertEqual(second.live_stages, [])
                    self.assertEqual(request['question'], QUESTION['question'])
                    return 'The required file is /tmp/fixture.stl.'

                second = FakeModelClient(project_root=root, blocked_stage=blocked_stage,
                                         revise_final=revise, client_human_help=answer)
                self.assertEqual(second.execute('make fixture', ExecutionLogger(io.StringIO()),
                                               client_design_review=review, resume_directory=run_directory),
                                 'Fixture fulfillment complete.')
                for stage in first.live_stages:
                    if stage != blocked_stage:
                        self.assertNotIn(stage, second.live_stages)
                self.assertEqual(second.live_stages[0], blocked_stage)
                self.assertIn('/tmp/fixture.stl', second.prompts[0])
                self.assertEqual(review.call_count, 3 if revise else 2)  # Preview plus each new detailed revision.
                for name, contents in old_reviews.items():
                    self.assertEqual((run_directory / name).read_bytes(), contents)
                state = json.loads((run_directory / 'human-help-state.json').read_text())
                self.assertEqual(state['status'], 'completed')
                self.assertEqual(state['requests'][0]['answer'], 'The required file is /tmp/fixture.stl.')
                self.assertTrue((run_directory / 'run-manifest.json').exists())

    def test_answer_is_saved_before_transport_failure_and_not_requested_twice(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            stage = 'MAKER PLAN — REVISION 1'
            answer = mock.Mock(return_value='Source is /tmp/provided.3mf')
            client = FakeModelClient(project_root=root, blocked_stage=stage, client_human_help=answer)
            original_send = client._send

            def broken_send(message):
                if message.get('id') == 'help-call':
                    raise OSError('transport closed')
                return original_send(message)

            with mock.patch.object(client, '_send', side_effect=broken_send), self.assertRaises(OSError):
                client.execute('make fixture', ExecutionLogger(io.StringIO()),
                               client_design_review=lambda *_: {'decision': 'approved'})
            run_directory = next((root / 'artifacts' / 'runs').iterdir())
            resumed_answer = mock.Mock(side_effect=AssertionError('Must not ask twice'))
            second = FakeModelClient(project_root=root, blocked_stage=stage, client_human_help=resumed_answer)
            second.execute('make fixture', ExecutionLogger(io.StringIO()), resume_directory=run_directory,
                           client_design_review=lambda *_: {'decision': 'approved'})
            answer.assert_called_once()
            resumed_answer.assert_not_called()
            self.assertIn('/tmp/provided.3mf', second.prompts[0])

    def test_unsuccessful_execution_is_not_replayed_as_a_completed_stage(self):
        class IncompleteClient(FakeModelClient):
            def _finish_fake_turn(self):
                if not self.stage.startswith('APPROVED PLAN EXECUTION'):
                    return super()._finish_fake_turn()
                params = {'threadId': self.thread, 'turnId': self.turn}
                self._messages.put({'method': 'item/completed', 'params': {**params, 'item': {
                    'id': 'answer', 'type': 'agentMessage', 'text': json.dumps({'ready_for_final_review': False}),
                }}})
                self._messages.put({'method': 'turn/completed', 'params': {**params, 'turn': {
                    'id': self.turn, 'status': 'completed',
                }}})
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            client = IncompleteClient(project_root=root, blocked_stage='MAKER PLAN — REVISION 1',
                                      client_human_help=lambda _: 'Source is /tmp/fixture.stl')
            review = mock.Mock(return_value={'decision': 'approved'})
            with self.assertRaisesRegex(AppServerError, 'ready for independent final'):
                client.execute('make fixture', ExecutionLogger(io.StringIO()), client_design_review=review)
            run_directory = next((root / 'artifacts' / 'runs').iterdir())
            second = FakeModelClient(project_root=root, blocked_stage='MAKER PLAN — REVISION 1')
            second.execute('make fixture', ExecutionLogger(io.StringIO()), resume_directory=run_directory,
                           client_design_review=review)
            self.assertEqual(second.live_stages[0], 'APPROVED PLAN EXECUTION — CYCLE 1')
            self.assertEqual(review.call_count, 2)

    def test_wait_excluded_from_inactivity_and_hard_limit_before_or_after_turn_start_reply(self):
        with tempfile.TemporaryDirectory() as directory:
            for before_reply in (True, False):
                with self.subTest(before_reply=before_reply):
                    request = {'id': 'help', 'method': 'item/tool/call', 'params': {
                        'threadId': 'thread', 'turnId': 'turn', 'namespace': None,
                        'tool': 'request_human_help', 'arguments': QUESTION,
                    }}
                    start = {'id': 1, 'result': {'turn': {'id': 'turn'}}}
                    finish = {'method': 'turn/completed', 'params': {
                        'threadId': 'thread', 'turnId': 'turn', 'turn': {'id': 'turn', 'status': 'completed'},
                    }}
                    messages = TimedMessages(([(10, request), (135, start)] if before_reply else [(0, start), (10, request)]) + [(140, finish)])
                    def answer(_):
                        messages.now += 120
                        return 'Human supplied the missing input'
                    client = AppServerClient(project_root=Path(directory), timeout=30, max_turn_seconds=40,
                                             client_human_help=answer)
                    client._messages = messages
                    logger = ExecutionLogger(io.StringIO())
                    logger.artifact_directory(Path(directory))
                    with mock.patch('fab_sync.app_server.time.monotonic', side_effect=lambda: messages.now), mock.patch.object(client, '_send') as send:
                        client.run_turn(thread_id='thread', prompt='test', logger=logger, stage='TEST')
                    self.assertEqual(send.call_args_list[1].args[0]['result']['success'], True)
                    self.assertEqual(messages.now, 140)

    def test_only_valid_active_help_tool_calls_reach_the_human(self):
        for mismatch in ('tool', 'namespace', 'threadId', 'turnId', 'arguments'):
            with self.subTest(mismatch=mismatch), tempfile.TemporaryDirectory() as directory:
                args = {'tool': 'request_human_help', 'namespace': None, 'threadId': 'thread',
                        'turnId': 'turn', 'arguments': QUESTION}
                args[mismatch] = 'invalid'
                callback = mock.Mock(return_value='answer')
                client = AppServerClient(project_root=Path(directory), client_human_help=callback)
                logger = ExecutionLogger(io.StringIO())
                logger.artifact_directory(Path(directory))
                progress = TurnProgress('thread', now=time.monotonic(), inactivity=60, maximum=180)
                progress.turn_id = 'turn'
                with mock.patch.object(client, '_send') as send:
                    client._answer_server_request({'id': 'help', 'method': 'item/tool/call', 'params': args}, logger=logger, progress=progress)
                callback.assert_not_called()
                self.assertFalse(send.call_args.args[0]['result']['success'])
                self.assertFalse((Path(directory) / 'human-help-state.json').exists())

    def test_every_role_exposes_help_and_final_recovery_guidance(self):
        for instructions in (PREVIEW_INSTRUCTIONS, PLANNER_INSTRUCTIONS, EXECUTOR_INSTRUCTIONS,
                             DESIGN_REVIEWER_INSTRUCTIONS, SHIPPER_INSTRUCTIONS):
            with self.subTest(role=instructions.splitlines()[0]):
                client = AppServerClient(project_root=Path.cwd())
                with mock.patch.object(client, 'request', side_effect=[{'thread': {'id': 't'}}, {'data': []}]) as request:
                    client.start_thread(instructions=instructions, fabsync_tools=set(), blender_tools=set())
                params = request.call_args_list[0].args[1]
                self.assertEqual(params['dynamicTools'], [HUMAN_HELP_TOOL])
                self.assertIn('before giving up', params['baseInstructions'])
                self.assertIn('do not have to know in advance', params['baseInstructions'])

    def test_cli_accepts_free_text_or_clean_deferral(self):
        for inputs, expected in ((['', '/later'], None), (['I cannot help with this'], 'I cannot help with this'), ([EOFError], None), ([KeyboardInterrupt], None)):
            with self.subTest(inputs=inputs), mock.patch('builtins.input', side_effect=inputs), mock.patch('sys.stderr', new_callable=io.StringIO):
                self.assertEqual(_console_human_help(QUESTION), expected)
        with mock.patch('fab_sync.cli.run') as launch:
            main(['--project', 'fixture', 'make fixture'])
        self.assertIs(launch.call_args.kwargs['client_human_help'], _console_human_help)

    def test_deferred_run_exits_cleanly_without_completion_or_approval(self):
        class DeferredClient(FakeModelClient):
            def __enter__(self):
                return self
            def __exit__(self, *_):
                pass
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            output = io.StringIO()
            review = mock.Mock(side_effect=AssertionError('No design should reach review'))
            fake = DeferredClient(project_root=root, blocked_stage='DESIGN PREVIEW — REVISION 1')
            with mock.patch('fab_sync.app_server.AppServerClient', return_value=fake):
                result = run('make fixture', project_root=root, output=output, client_design_review=review)
            self.assertIn('waiting for human help', result)
            self.assertNotIn('FabSync failed', output.getvalue())
            review.assert_not_called()
            self.assertFalse(list(root.rglob('run-manifest.json')))


if __name__ == '__main__':
    unittest.main()
