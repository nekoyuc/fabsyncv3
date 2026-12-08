"""Live, task-bound evidence for an orchestrator considering a project-wide wait."""
from contextlib import closing
from copy import deepcopy
from pathlib import Path
import json
import sqlite3

from .v3_policy import digest
from .workspace import now


QUESTION = (
    'What can we advance now toward finishing the project? Scan every workstream for important unfinished work '
    'against the agreed end state, including work beyond the next milestone. Use the latest results to look '
    'past finished steps. Find the big open items and any small steps that could unlock them. '
    'Check actual dependencies, available authority and capacity, then assign worthwhile work that can move now. '
    'Run independent activities in parallel when it helps. Leave the whole project waiting only when the '
    'remaining work is genuinely blocked or offers too little value now. Explain which material items you '
    'considered, why they should wait, and what will bring you back.'
)


def _excerpt(value, limit=220):
    text = ' '.join(str(value or '').split())
    return text if len(text) <= limit else text[:limit - 1] + '…'


def snapshot(state, task_id):
    from .delivery_readiness import snapshot as readiness
    from .effort import elapsed
    from .framework import working_baseline

    task = next((j for j in state['jobs'] if j['id'] == task_id), None)
    if (not task or task['channel'] != 'orchestrator' or task.get('outcome_key')
            or task['status'] != 'running' or not task.get('v3')):
        raise ValueError('The project wait view needs the current execution orchestrator task.')

    project = readiness(state, include_metrics=False)
    baseline = working_baseline(state) or state['framework']
    goals = baseline['content'].get('goals', [])
    last_by_owner = {j['outcome_key']: j for j in state['jobs']
                     if j.get('outcome_key') and j.get('finished_at')}
    lanes = []
    for row in project['rows']:
        owner = state['outcomes'][row['key']]
        unfinished = [a for a in row['activities'] if a['status'] != 'complete']
        unfinished.sort(key=lambda a: not a['runnable'])
        recent = last_by_owner.get(row['key'], {})
        lane = {
            'key': row['key'], 'owner': _excerpt(row['owner'], 100),
            'outcome': _excerpt(row['title'], 140), 'status': row['status'],
            'standing_goal': owner.get('goal_attainment'),
            'saved_next_step': _excerpt(row['next_step']),
            'reason': _excerpt(row['reason']),
            'outcome_gates': [_excerpt(item['need'] or item['title'], 140) for item in row['inputs'][:2]],
            'other_outcome_gates': max(0, len(row['inputs']) - 2),
            'activities': [{'key': a['key'], 'status': a['status'], 'runnable': a['runnable'],
                            'blocker': _excerpt(a['reason'] or ', '.join(a['predecessors']) or
                                                ', '.join(i['title'] for i in a['inputs']), 150),
                            'next_check_date': a['next_check_date']}
                           for a in unfinished[:2]],
            'other_open_activities': max(0, len(unfinished) - 2),
        }
        if recent:
            lane['latest_return'] = {
                'task_id': recent['id'], 'status': recent['status'],
                'summary': _excerpt(recent.get('summary') or recent.get('error'), 180),
                'exit_pending': bool(recent.get('execution_unsettled')),
            }
            if recent.get('result_status'):
                lane['latest_return']['report'] = 'artifacts/webui/reports/' + recent['id'] + '.json'
            account = state.get('effort_accounts', {}).get(recent.get('effort_account_id'), {})
            limit = account.get('authorized_total_seconds', recent.get('effort_limit_seconds'))
            if limit is not None:
                lane['remaining_account_seconds'] = int(max(0, limit - recent.get('budget_used', 0) - elapsed(recent)))
        lanes.append(lane)
    plan = project['plan'] or {}
    disposition = state.get('coordination_disposition', {})
    view = {
        'task_id': task_id, 'framework_revision': baseline['revision'],
        'end_state': [{'id': g['id'], 'outcome': _excerpt(g.get('outcome') or g.get('title'))} for g in goals],
        'next_milestone': _excerpt(plan.get('milestone')), 'project_hold': project['hold'],
        'workstreams': lanes, 'previous_wait_events': disposition.get('wait_for', []),
        'planned_rechecks': [{'outcome': d['outcome_key'], 'activity': d['activity'], 'date': d['next_check_date']}
                             for d in plan.get('date_drivers', []) if d.get('next_check_date')],
    }
    return {**view, 'fingerprint': digest(view), 'as_of': now(), 'question': QUESTION,
            'reading_note': 'Recorded workflow is a starting point. Consider useful bounded contributions '
                            'even where a standing goal is achieved or a separate activity is held. '
                            'Planned dates describe the plan. Use exact wait records for wake-up events. '
                            'The view grants no new authority. Open referenced project records for details.'}


def read(project, task_id):
    project = Path(project).resolve(strict=True)
    path = (project / 'artifacts/webui/workspace.sqlite3').resolve(strict=True)
    if not path.is_relative_to(project):
        raise ValueError('Workspace storage must remain inside the project.')
    with closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True, timeout=5)) as db:
        row = db.execute('SELECT body FROM workspace WHERE id=1').fetchone()
    if row is None:
        raise ValueError('The current project record is unavailable.')
    return snapshot(json.loads(row[0]), task_id)


def requires_review(disposition):
    if not isinstance(disposition, dict):
        return False
    state = disposition.get('state')
    return state == 'waiting' or (state == 'deferred' and bool(disposition.get('wait_for')))


def draft_wait(result):
    for action in result.get('actions', ()):
        if isinstance(action, dict) and action.get('kind') == 'dispose_project':
            value = action.get('value')
            if requires_review(value):
                return value
    return None


def decision_fingerprint(disposition):
    from .reviews import normalize_web_references
    value = deepcopy(disposition)
    normalize_web_references(value)
    return digest(value)


def verified_review(job, disposition):
    reviewed = job.get('project_wait_review') or {}
    if (not reviewed.get('fingerprint') or reviewed.get('turn_id') != job.get('codex_turn_id')
            or reviewed.get('decision') != decision_fingerprint(disposition)):
        raise ValueError('Review the current project view before saving a project-wide wait.')
    return reviewed
