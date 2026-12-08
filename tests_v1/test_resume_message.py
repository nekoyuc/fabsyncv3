import io
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from fab_sync.app_server import AppServerClient, AppServerError, ExecutionLogger, run
from fab_sync.cli import main
from fab_sync.progress import TurnProgress


REQUEST = json.loads((Path(__file__).parent / 'fixtures' / 'mcp_tool_approval.json').read_text())


class ResumeMessageTests(unittest.TestCase):
    def test_cli_resume_delivers_new_instruction_preserves_history_and_still_prompts(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / 'fab_sync'
            root.mkdir()
            run_directory = root.parent / 'projects' / 'example' / 'artifacts' / 'runs' / 'interrupted'
            run_directory.mkdir(parents=True)
            original = {
                'request.txt': 'make a lamp\n',
                'plan-r1.json': json.dumps({'revision': 1, 'plan_title': 'Approved lamp', 'bom': []}),
                'client-review-r1.json': json.dumps({'decision': 'approved', 'plan_revision': 1}),
            }
            for name, value in original.items():
                (run_directory / name).write_text(value)
            blocked = {'summary': 'Quotation was declined.', 'ready_for_final_review': False}
            (run_directory / 'execution-cycle-1.json').write_text(json.dumps(blocked))
            approvals_path = run_directory / 'tool-approvals.jsonl'
            old_decision = json.dumps({'decision': 'declined', 'recorded_at': '2026-01-01'}) + '\n'
            approvals_path.write_text(old_decision)
            first_message = 'Keep the design and price. Resubmit the quote for fresh approval.'
            second_message = 'Pause the quoted work and explain its remaining dependencies.'

            for message in (first_message, None, second_message):
                def turn(client, **kwargs):
                    prompt = kwargs['prompt']
                    self.assertTrue(kwargs['stage'].startswith('APPROVED PLAN EXECUTION'))
                    self.assertIn('Quotation was declined.', prompt)
                    if message is not None:
                        self.assertIn(message, prompt)
                        self.assertGreater(prompt.index(message), prompt.index('Quotation was declined.'))
                    else:
                        self.assertNotIn(first_message, prompt)
                        self.assertNotIn('New human instruction', prompt)
                    if message == second_message:
                        self.assertNotIn(first_message, prompt)
                    if message == first_message:
                        # A tool requested after the new instruction must still reach the human.
                        progress = TurnProgress('thread', now=time.monotonic(), inactivity=60, maximum=180)
                        progress.turn_id = 'turn'
                        client._answer_server_request(REQUEST, logger=kwargs['logger'], progress=progress)
                    return json.dumps(blocked)

                args = [
                    '--project-root', str(root), '--projects-root', str(root.parent / 'projects'), '--project', 'example',
                    '--resume-run', str(run_directory), 'make a lamp',
                ]
                if message is not None:
                    args += ['--resume-message', message]
                with (
                    mock.patch.object(AppServerClient, '__enter__', lambda client: client),
                    mock.patch.object(AppServerClient, '__exit__', return_value=None),
                    mock.patch.object(AppServerClient, 'initialize'),
                    mock.patch.object(AppServerClient, 'start_thread', return_value='thread'),
                    mock.patch.object(AppServerClient, 'run_turn', autospec=True, side_effect=turn),
                    mock.patch.object(AppServerClient, '_send') as send,
                    mock.patch('fab_sync.cli._console_tool_approval', return_value='declined') as approval,
                    mock.patch('fab_sync.cli._console_design_review') as design_review,
                    mock.patch('sys.stderr', new_callable=io.StringIO),
                    self.assertRaises(SystemExit) as stopped,
                ):
                    main(args)
                self.assertEqual(stopped.exception.code, 1)
                design_review.assert_not_called()
                if message == first_message:
                    approval.assert_called_once()
                    send.assert_called_once_with({'id': 0, 'result': {'action': 'decline', 'content': None}})
                else:
                    approval.assert_not_called()
                for name, value in original.items():
                    self.assertEqual((run_directory / name).read_text(), value)

            self.assertTrue(approvals_path.read_text().startswith(old_decision))
            self.assertEqual([json.loads(line)['decision'] for line in approvals_path.read_text().splitlines()],
                             ['declined', 'declined'])
            messages = [json.loads(line) for line in (run_directory / 'resume-messages.jsonl').read_text().splitlines()]
            self.assertEqual([entry['message'] for entry in messages], [first_message, second_message])
            self.assertTrue(all(entry['recorded_at'] for entry in messages))
            logs = '\n'.join(p.read_text() for p in (root.parent / 'projects' / 'example' / 'logs').glob('*.log'))
            self.assertIn(first_message, logs)
            self.assertIn(second_message, logs)
            log_directory = root.parent / 'projects' / 'example' / 'logs'
            self.assertEqual({p.name for p in log_directory.iterdir()}, {'execution.log', 'execution.html'})
            self.assertEqual(logs.count('FabSync attempt:'), 3)
            html = (log_directory / 'execution.html').read_text()
            self.assertIn(first_message, html)
            self.assertIn(second_message, html)
            self.assertIn('id="attempt-3"', html)

    def test_invalid_message_does_not_start_app_server(self):
        for resume_directory, message in ((None, 'retry'), (Path('/unused'), '  ')):
            with self.subTest(message=message), mock.patch('fab_sync.app_server.AppServerClient') as client:
                with self.assertRaisesRegex(AppServerError, '--resume-message'):
                    run('make a lamp', project_root=Path.cwd(), resume_directory=resume_directory,
                        resume_message=message, client_design_review=mock.Mock())
                client.assert_not_called()

    def test_changed_original_request_cannot_be_smuggled_in_with_resume_message(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            run_directory = root / 'artifacts' / 'runs' / 'interrupted'
            run_directory.mkdir(parents=True)
            (run_directory / 'request.txt').write_text('make a lamp\n')
            client = AppServerClient(project_root=root)
            with mock.patch.object(client, 'initialize'), self.assertRaisesRegex(AppServerError, 'does not match'):
                client.execute('make a chair', ExecutionLogger(io.StringIO()),
                               client_design_review=mock.Mock(), resume_directory=run_directory,
                               resume_message='Retry the quote.')
            self.assertFalse((run_directory / 'resume-messages.jsonl').exists())
            self.assertEqual((run_directory / 'request.txt').read_text(), 'make a lamp\n')


if __name__ == '__main__':
    unittest.main()
