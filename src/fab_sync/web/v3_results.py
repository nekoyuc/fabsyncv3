"""Evidence-pinned result evaluation and explicit, idempotent client feedback."""
from copy import deepcopy
from pathlib import Path
from functools import lru_cache

from .v3_policy import digest, initialize
from .workspace import identifier, now, safe_file, text


def evidence(state, references, project, *, independent=False):
    if not references:return []
    from .ownership import evidence as check
    from .documents import file_sha256, resolve
    check(state, references, project, independent=independent)
    pinned = []
    for ref in references:
        record = deepcopy(ref)
        if ref['kind'] == 'artifact':
            p = safe_file(project, ref['target'])
            record.update(file_path=ref['target'],sha256=file_sha256(p), bytes=p.stat().st_size)
        elif ref['kind'] == 'document':
            d,v = resolve(state, ref['target'])
            p=safe_file(project,v['path'])
            if file_sha256(p)!=v['sha256']:raise ValueError('Selected document version changed; restore its exact evidence before publishing.')
            record.update(file_path=v['path'],sha256=v['sha256'],bytes=p.stat().st_size,
                target=d['id']+'@'+str(v['version']),record_token=digest({'id':d['id'],'version':v}))
        elif ref['kind'] == 'requirement':
            from .requirement_amendments import token
            record['record_token'] = token(next(r for r in state['requirements'] if r['id'] == ref['target']))
        else:
            record['record_token'] = digest(ref)
        if record.get('file_path'):
            from .published_evidence import archive_path
            record['archived_path']=archive_path(record)
        pinned.append(record)
    return pinned


def publish(state, data, job, project, *, archive=True):
    initialize(state)
    if job.get('outcome_key') or job['channel'] != 'orchestrator':
        raise ValueError('The orchestrator prepares client result packages.')
    keys = data.get('outcome_keys')
    if not isinstance(keys, list) or not keys or len(keys) != len(set(keys)) or any(k not in state['outcomes'] for k in keys):
        raise ValueError('A result package names existing, distinct outcomes.')
    title = text(data.get('title'), 'Result title', 300)
    summary = text(data.get('summary'), 'Result summary', 10000)
    refs = data.get('references', [])
    if not any(r.get('kind') in {'artifact','document'} for r in refs):
        raise ValueError('A client result package needs inspectable saved evidence.')
    pinned = evidence(state, refs, project, independent=True)
    checks = data.get('independent_check_task_ids', [])
    if not isinstance(checks, list) or len(checks) > 16:
        raise ValueError('List at most 16 independent checks.')
    checked_refs=set();check_scopes={}
    for identity in checks:
        check = next((j for j in state['jobs'] if j['id'] == identity), None)
        if not check or check['status'] != 'complete' or not check.get('outcome_key') or check['outcome_key'] in keys:
            raise ValueError('Independent checks must be completed tasks of a separate outcome owner.')
        row=state['outcomes'][check['outcome_key']]
        from .requirement_amendments import check_bindings
        from .communications import reference_versions
        from .scope import check as check_scope
        check_scope(state,check,row)
        if (check.get('outcome_scope_revision')!=row['scope_revision']
                or not row.get('assessments') or row['assessments'][-1]['job_id']!=check['id']):
            raise ValueError('Use the current independent check and its unchanged scope.')
        check_bindings(state,check.get('requirement_tokens'))
        check_scopes[identity]={'outcome_key':row['key'],'scope_revision':row['scope_revision'],
            'scope_binding':check_scope(state,check,row),'requirement_tokens':deepcopy(check.get('requirement_tokens',{}))}
        check_refs=check.get('completion_result',{}).get('references',[])
        if not check_refs or reference_versions(state,check_refs,project)!=check.get('v3_evidence_versions'):
            raise ValueError('The independent check evidence changed or lacks a recorded version.')
        checked_refs.update((r['kind'],r['target']) for r in check_refs)
        checked_refs.add(('artifact','artifacts/webui/reports/'+check['id']+'.json'))
    criteria = data.get('criteria', [])
    if not isinstance(criteria, list) or not 1 <= len(criteria) <= 24:
        raise ValueError('State the applicable result criteria and their evidence limits.')
    for c in criteria:
        text(c.get('criterion'), 'Criterion', 500)
        text(c.get('finding'), 'Criterion finding', 4000)
        if c.get('assessment') not in {'verified', 'provisional', 'unverified', 'not_applicable'}:
            raise ValueError('Use an explicit evidence assessment.')
        if c['assessment'] == 'verified' and (not checks or not c.get('references')):
            raise ValueError('Verified result criteria need saved evidence and an independent completed check.')
        if c['assessment']=='verified' and any((r['kind'],r['target']) not in checked_refs for r in c['references']):
            raise ValueError('Verified criterion evidence must belong to a named current independent check.')
        c['pinned_evidence'] = evidence(state, c.get('references', []), project, independent=True)
    limitations = data.get('limitations', [])
    if not isinstance(limitations, list) or any(not isinstance(v, str) for v in limitations):
        raise ValueError('Result limitations must be explicit text.')
    scopes = {k: {'revision': state['outcomes'][k]['scope_revision'],
        'success_criteria': state['outcomes'][k]['success_criteria'],
        'requirement_ids': state['outcomes'][k]['requirement_ids']} for k in keys}
    from .requirement_amendments import token
    reqs = {r['id']: token(r) for r in state['requirements'] if any(r['id'] in scopes[k]['requirement_ids'] for k in keys)}
    body = {'title': title, 'summary': summary, 'outcome_keys': keys, 'criteria': criteria,
        'references': refs, 'pinned_evidence': pinned, 'independent_check_task_ids': checks,
        'limitations': limitations, 'scope_bindings': scopes, 'requirement_tokens': reqs,
        'framework_revision': state['framework']['revision'],
        'independent_check_bindings':check_scopes,
        'project_scope_bindings':{k:__import__('fab_sync.web.scope',fromlist=['binding']).binding(state,state['outcomes'][k]) for k in keys}}
    milestone = data.get('delivery_milestone')
    if milestone is not None:
        plan = state.get('coordination_plan', {}).get('delivery') or {}
        if not isinstance(milestone, str) or not milestone.strip() or milestone != plan.get('milestone'):
            raise ValueError('Link the result to the exact current delivery milestone.')
        verified = {criterion['criterion'].strip().casefold() for criterion in criteria
                    if criterion['assessment'] == 'verified'}
        required = {criterion.strip().casefold() for criterion in plan.get('acceptance', [])}
        if not required or not required <= verified:
            raise ValueError('Verify each planned milestone acceptance criterion before marking the usable result.')
        body['delivery_milestone'] = milestone
    token = digest(body)
    existing = next((r for r in state['result_packages'].values() if r['token'] == token), None)
    if existing:
        return existing
    if archive:
        from .published_evidence import preserve
        for ref in pinned+[r for c in criteria for r in c.get('pinned_evidence',[])]:
            if ref.get('archived_path'):preserve(project,ref)
    row = {**deepcopy(body), 'id': identifier(), 'token': token, 'revision': 1,
        'at': now(), 'published_by': job['id'], 'client_evaluation': 'pending'}
    state['result_packages'][row['id']] = row
    return row


@lru_cache(maxsize=512)
def _display_hash(path, signature):
    from .documents import file_sha256
    return file_sha256(Path(path))


def stale_reason(state, result, project, *, display_cache=False):
    from .requirement_amendments import token
    from .scope import binding, record_binding
    for key in result['outcome_keys']:
        row=state['outcomes'].get(key)
        if not row or (result['project_scope_bindings'][key] if key in result.get('project_scope_bindings',{}) else record_binding(state,result,row))!=binding(state,row):
            return 'An affected project boundary or goal changed since this result was prepared.'
    for key, scope_record in result['scope_bindings'].items():
        if state['outcomes'].get(key, {}).get('scope_revision') != scope_record['revision']:
            return 'An outcome scope changed since this result was prepared.'
    reqs = {r['id']: token(r) for r in state['requirements']}
    if any(reqs.get(k) != v for k, v in result['requirement_tokens'].items()):
        return 'An affected requirement changed since this result was prepared.'
    for identity,expected in result.get('independent_check_bindings',{}).items():
        row=state['outcomes'].get(expected['outcome_key'],{})
        if (row.get('scope_revision')!=expected['scope_revision'] or binding(state,row)!=expected['scope_binding']
                or any(reqs.get(k)!=v for k,v in expected['requirement_tokens'].items())
                or not row.get('assessments') or row['assessments'][-1]['job_id']!=identity):
            return 'An affected independent check changed since this result was prepared.'
    from .documents import file_sha256
    def checksum(relative):
        path=safe_file(project,relative)
        if not display_cache:return file_sha256(path)
        st=path.stat()
        return _display_hash(str(path),(st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns))
    for ref in result['pinned_evidence'] + [r for c in result['criteria'] for r in c.get('pinned_evidence', [])]:
        if ref.get('file_path') or ref['kind']=='artifact':
            try:
                relative=ref.get('file_path',ref['target'])
                if checksum(relative) != ref['sha256']:
                    return 'A referenced file changed; this evaluation belongs to its earlier hash.'
                if ref.get('archived_path') and checksum(ref['archived_path'])!=ref['sha256']:
                    return 'The preserved published evidence needs restoration before current evaluation.'
                from ..blender_packages import validate_reference
                validate_reference(project,safe_file(project,relative))
            except (OSError, ValueError):
                return 'A referenced file is unavailable.'
    return ''


def feedback(state, data, project):
    if state.get('is_example'):raise ValueError('This frozen example is read-only. Create a project to send actual result feedback.')
    initialize(state)
    request_id = text(data.get('request_id'), 'Feedback submission ID', 100)
    signature = digest(data)
    old = state['feedback_submissions'].get(request_id)
    if old:
        if old['signature'] != signature:
            raise ValueError('This feedback submission ID was already used with different contents.')
        return old['receipt']
    result = state['result_packages'].get(data.get('result_id'))
    if not result or data.get('expected_token') != result['token']:
        raise ValueError('Reload the exact result package before evaluating it.')
    if data.get('kind') not in {'accept', 'request_changes', 'comment'}:
        raise ValueError('Choose acceptance, requested changes or a saved evaluation comment.')
    comment = text(data.get('comment'), 'Result evaluation', 12000)
    stale = stale_reason(state, result, project)
    if stale and data['kind'] != 'comment':
        raise ValueError(stale + ' A comment can still be saved against the earlier result.')
    identity = identifier()
    row = {'id': identity, 'result_id': result['id'], 'result_token': result['token'],
        'kind': data['kind'], 'comment': comment, 'at': now(), 'stale_at_submission': stale}
    state['result_feedback'][identity] = row
    result['client_evaluation'] = {'accept': 'accepted', 'request_changes': 'changes_requested', 'comment': result['client_evaluation']}[data['kind']]
    # Explicit evaluation is an execution input; private Guide conversation never is.
    from .outcomes import stage
    delivery = stage(state, 'Explicit client result evaluation '+identity+' for result '+result['id']+
        ' (token '+result['token']+'): '+data['kind']+'.\n'+comment+
        '\nAssess the saved evidence and current scope. Carry in-scope corrections autonomously. '
        'If this materially changes agreed outcomes, prepare the precise client scope decision. '
        'Do not repeat completed work or treat client acceptance as technical proof.',
        trigger='result_feedback', identity='feedback:'+identity)
    row['delivery_id'] = delivery['id']
    receipt = {'feedback_id': identity, 'result_id': result['id'], 'delivery_id': delivery['id'],
        'status': 'saved', 'meaning': 'Evaluation saved once for team assessment; execution respects pause and stop.'}
    state['feedback_submissions'][request_id] = {'signature': signature, 'receipt': receipt}
    return receipt


def listing(state, project):
    return [{**deepcopy(r), 'stale_reason': stale_reason(state, r, project,display_cache=True),
        'feedback': [deepcopy(f) for f in state.get('result_feedback', {}).values() if f['result_id'] == r['id']]}
        for r in reversed(list(state.get('result_packages', {}).values()))]
