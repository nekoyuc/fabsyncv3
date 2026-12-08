"""Configurable app-wide session limits and per-channel serialization."""
import threading

from fab_sync.project_registry import register_project
from fab_sync.web.agents import AgentRuntime
from test_web import WebFixture, response


class SessionLimitTests(WebFixture):
    def test_default_runs_three_sessions_across_projects_and_queues_the_fourth(self):
        other = self.base / 'projects/chair'
        other.mkdir()
        register_project(self.repo, other, 'chair')
        release = threading.Event()
        def provider(state, job, emit, stop):
            release.wait(4)
            return response(decisions=[])
        runtime = self.runtime(provider)
        self.addCleanup(release.set)
        self.assertEqual(runtime.max_sessions, 3)
        runtime.submit('lamp', 'owner', 'Read lamp evidence')
        runtime.submit('lamp', 'owner', 'Plan lamp')
        runtime.submit('chair', 'owner', 'Read chair evidence')
        queued = runtime.submit('lamp', 'owner', 'Wait for a slot')
        state = self.wait_for(lambda s: s['project_status']['running']==2 and
                             self.workspace.snapshot('chair')['project_status']['running']==1)
        self.assertEqual(next(j for j in state['jobs'] if j['id']==queued['id'])['status'], 'queued')
        release.set()
        self.wait_for(lambda s: all(j['status']=='complete' for j in s['jobs']) and
                      self.workspace.snapshot('chair')['jobs'][0]['status']=='complete')

    def test_configured_limit_is_used_by_dispatcher_and_executor(self):
        for limit in [1, 2, 4]:
            with self.subTest(limit=limit):
                release = threading.Event()
                def provider(state, job, emit, stop):
                    release.wait(4)
                    return response(decisions=[])
                runtime = self.runtime(provider, max_sessions=limit)
                self.addCleanup(release.set)
                jobs = [runtime.submit('lamp', c, 'Check configured concurrency') for c in
                        ['research', 'planning', 'designing', 'procuring', 'discovery']]
                ids = {j['id'] for j in jobs}
                state = self.wait_for(lambda s: sum(j['status']=='running' for j in s['jobs'])==limit)
                current = [j for j in state['jobs'] if j['id'] in ids]
                self.assertEqual(sum(j['status']=='queued' for j in current), 5-limit)
                release.set()
                self.wait_for(lambda s: all(j['status']=='complete' for j in s['jobs'] if j['id'] in ids))
                runtime.close()

    def test_session_limit_rejects_nonpositive_or_noninteger_values(self):
        for value in [0, -1, 1.5, True, '3']:
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, 'positive integer'):
                AgentRuntime(self.workspace, max_sessions=value)
