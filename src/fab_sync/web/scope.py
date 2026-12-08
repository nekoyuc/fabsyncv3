"""Affected-scope bindings, independent of unrelated framework revisions."""
from copy import deepcopy


def _content(state, row, revision=None):
    from .framework import working_baseline
    framework = state['framework']
    if revision is not None:
        saved = next((f for f in [framework, *framework.get('history', [])]
                      if f.get('revision') == revision), None)
        if saved is None:
            raise ValueError('The original framework binding is unavailable; reassess the affected scope.')
        return saved['content']
    baseline = working_baseline(state)
    if baseline and (not row or row.get('work_kind') != 'exploration'):
        return baseline['content']
    return framework['content']


def binding(state, row=None, *, revision=None):
    content = _content(state, row, revision)
    ids = set(row.get('goal_ids', [])) if row else None
    goals = {g['id']: deepcopy(g) for g in content.get('goals', [])
             if ids is None or g['id'] in ids}
    return {'project': {k: content.get(k, '') for k in ('purpose', 'scope')},
            'goals': goals}


def record_binding(state, record, row=None):
    expected = record.get('scope_binding')
    if expected is None:
        expected = binding(state, row, revision=record.get('framework_revision'))
    return expected


def check(state, record, row=None):
    expected = record_binding(state, record, row)
    if expected != binding(state, row):
        raise ValueError('An affected project boundary or goal changed; reassess that scope before continuing.')
    return expected


def check_plan(state, job, plan):
    """A plan binds the project boundary and the goals it actually coordinates."""
    for work in plan.get('workstreams',[]):
        row=state.get('outcomes',{}).get(work['key'],{})
        selected={**row,'goal_ids':work.get('goal_ids',row.get('goal_ids',[]))}
        expected=binding(state,selected,revision=job.get('framework_revision'))
        if expected!=binding(state,selected):
            raise ValueError('The affected framework scope changed during this plan; reassess its goals.')
