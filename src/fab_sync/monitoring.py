"""Shared event-driven selection and dispatch for external project monitors.

The caller supplies project access and its authorized review pipeline. This
module never grants review authority, invents operator facts, or resumes work.
"""
from dataclasses import dataclass, field
from copy import deepcopy
import hashlib
import json


SCHEMA = 'fabsync-monitor-policy-1'
KINDS = ('amendment', 'requirement', 'card')


def bounded_review_context(facts, max_characters=50000):
    """Keep exact review records; bound only linked-source text with clear omissions."""
    result=deepcopy(facts)
    sources=[row for key in ('exact_card_reference_contents','exact_trigger_reference_contents')
             for row in result.get(key,[]) if isinstance(row.get('content'),str)]
    originals={id(row):row['content'] for row in sources}
    budgets={id(row):len(row['content']) for row in sources}
    def size():return len(json.dumps(result,ensure_ascii=False,separators=(',',':')))
    while size()>max_characters:
        available=[row for row in sources if budgets[id(row)]>256]
        if not available:
            raise ValueError('Exact review records exceed the context budget; select a narrower review batch.')
        row=max(available,key=lambda item:len(json.dumps(item['content'],ensure_ascii=False)))
        source=originals[id(row)];budget=max(256,int(budgets[id(row)]*.7));budgets[id(row)]=budget
        beginning=budget//2;ending=budget-beginning
        row.update(content=source[:beginning]+'\n[Source excerpt: intervening text omitted; full source remains at the referenced path.]\n'+source[-ending:],
                   inline_status='excerpt',source_content_characters=len(source),omitted_characters=len(source)-budget)
    return result


def authorize_retry(ledger, signature, reason):
    """Explicit operator reconciliation only; preserve failed admissions and drafts."""
    previous=ledger.get('handled',{}).get(signature)
    if not previous or previous.get('status') not in {'started','needs_external_agent_review'} or not reason.strip():
        raise ValueError('An explicit retry needs a failed admission and a reviewed reason.')
    ledger.setdefault('retry_history',{}).setdefault(signature,[]).append({**deepcopy(previous),'retry_reason':reason})
    del ledger['handled'][signature]


def fingerprint(value):
    encoded = json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False).encode()
    return hashlib.sha256(encoded).hexdigest()


def conditional(card):
    return card.get('request_timing', card.get('request_view', {}).get('timing', 'now')) == 'event'


def event_input(state, card, policy):
    """Only explicit, versioned evidence can wake a conditional request.

    Card revisions, titles, generated replies and unrelated project documents
    are deliberately absent. A current bound framework proposal is itself a
    concrete versioned review event.
    """
    event = policy.get('events', {}).get(card['id'])
    if event is not None:
        if (not isinstance(event, dict) or type(event.get('revision')) is not int
                or event['revision'] < 1 or type(event.get('occurred')) is not bool):
            raise ValueError('Monitor events need an explicit revision and occurred boolean.')
        if not event['occurred']:
            return None
        references = event.get('references')
        if not isinstance(references, list) or not references:
            raise ValueError('An occurred event needs references to its actual evidence.')
        for ref in references:
            if (not isinstance(ref, dict) or ref.get('kind') not in {'artifact', 'document', 'decision', 'external'}
                    or not isinstance(ref.get('target'), str) or not ref['target']):
                raise ValueError('Invalid event evidence reference.')
            if ref['kind'] == 'document' and '@' not in ref['target']:
                raise ValueError('Event documents need an exact saved version.')
        return {k: event.get(k) for k in ('revision', 'occurred', 'references', 'summary')}
    target = card.get('review_target')
    proposal = state.get('framework', {}).get('proposal')
    if target and target.get('kind') == 'framework_proposal' and proposal and target.get('token') == proposal.get('token'):
        return {'framework_proposal_token': target['token']}
    return None


@dataclass
class Work:
    kind: str
    identity: str
    signature: str
    event: dict | None = None
    payload: dict = field(default_factory=dict)


def _work(state, kind, identity, body, **extra):
    if kind != 'card' or extra.get('event') is None:
        framework=state.get('framework',{})
        body={'content':body,'agreed_framework_revision':framework.get('aligned_revision',framework.get('revision'))}
    return Work(kind, identity, fingerprint({'schema': SCHEMA, 'project': state.get('project_id', state.get('slug')),
        'kind': kind, 'id': identity, 'body': body}), **extra)


def candidates(state, policy):
    """Independent amendments and reviews stay eligible while events wait."""
    rows = []
    requirements = {r['id']: r for r in state.get('requirements', [])}
    if policy.get('manage_amendments') is True:
        for amendment in state.get('requirement_amendments', {}).values():
            row = requirements.get(amendment.get('requirement_id'))
            if (not row or amendment.get('status') != 'pending' or amendment.get('stale')
                    or amendment.get('readiness') != 'ready'
                    or amendment.get('expected_content_token') != row.get('content_token')):
                continue
            payload = {'action': 'requirement.amend', 'id': row['id'], 'amendment_id': amendment['id'],
                       'expected_content_token': row['content_token'], 'mode': 'needs_review',
                       'actor': policy.get('actor', 'External project management agent')}
            if row['status'] == 'accepted':
                basis = policy.get('accepted_amendments', {}).get(amendment['id'])
                if (not basis or basis.get('expected_content_token') != row['content_token']
                        or not basis.get('acceptance_note') or not basis.get('acceptance_references')):
                    continue  # Existing acceptance cannot be inferred from a proposed replacement.
                payload.update(mode='preserve_acceptance', acceptance_note=basis['acceptance_note'],
                               acceptance_references=basis['acceptance_references'])
            elif row['status'] not in {'proposed', 'needs_review'}:
                continue
            rows.append(_work(state, 'amendment', amendment['id'], payload, payload=payload))
    for row in requirements.values():
        if row.get('readiness') == 'ready' and row['status'] in {'proposed', 'needs_review'}:
            body = {k: row.get(k) for k in ('id', 'content_token', 'text', 'verification', 'status')}
            rows.append(_work(state, 'requirement', row['id'], body))
    for card in state.get('decisions', []):
        if card.get('request_state', card.get('request_view', {}).get('state')) != 'needs_input':
            continue
        if conditional(card):
            event = event_input(state, card, policy)
            if event is None:
                continue
            rows.append(_work(state, 'card', card['id'], {'event': event}, event=event))
        else:
            body = {k: card.get(k) for k in ('id', 'summary', 'detail', 'options', 'review_target', 'references')}
            rows.append(_work(state, 'card', card['id'], body))
    kinds=policy.get('work_kinds',KINDS)
    if not isinstance(kinds,(tuple,list)) or any(kind not in KINDS for kind in kinds):
        raise ValueError('Unknown monitor work class.')
    return [row for row in rows if row.kind in kinds]


def select_work(state, ledger, policy):
    handled = ledger.get('handled', {})
    rows = [w for w in candidates(state, policy) if w.signature not in handled]
    # Round-robin among work classes, so one stream cannot starve another.
    last = ledger.get('last_work_kind')
    offset = (KINDS.index(last) + 1) % len(KINDS) if last in KINDS else 0
    for kind in KINDS[offset:] + KINDS[:offset]:
        selected = next((w for w in rows if w.kind == kind), None)
        if selected:
            return selected
    return None


def observation_payload(card, answer, request_id):
    if not conditional(card):
        raise ValueError('Status-only observations require a conditional event request.')
    return {'request_id': request_id, 'answers': [{'id': card['id'], 'revision': card['request_revision'],
                                                 'answer': answer, 'event_occurred': False}]}


def response_payload(state, review, request_id):
    """Use FabSync's routed endpoint; the endpoint owns follow-up scheduling."""
    cards = {c['id']: c for c in state.get('decisions', [])}
    answers = []
    for response in review:
        original = cards[response['id']]
        if original.get('request_revision') != response['revision']:
            raise ValueError('Request revision changed before response submission.')
        occurred = response.get('event_occurred')
        if occurred is None and not conditional(original):
            occurred = True
        if type(occurred) is not bool:
            raise ValueError('Conditional responses need an explicit event_occurred boolean.')
        if not occurred and not conditional(original):
            raise ValueError('Status-only updates require conditional event requests.')
        answers.append({'id': response['id'], 'revision': response['revision'],
                        'answer': response['answer'], 'event_occurred': occurred})
    return {'request_id': request_id, 'answers': answers}


class Monitor:
    def __init__(self, *, read_state, post, review, persist=lambda ledger: None, emit=lambda kind, data: None):
        self.read_state = read_state
        self.post = post
        self.review = review
        self.persist = persist
        self.emit = emit

    def poll(self, ledger, policy, *, observe_only=False, allow_paused_reviews=False, stopped=lambda: False):
        state = self.read_state()
        control = state.get('project_control', {}).get('last_action')
        waiting = [c['id'] for c in state.get('decisions', []) if conditional(c)
                   and c.get('request_state', c.get('request_view', {}).get('state')) == 'needs_input'
                   and event_input(state, c, policy) is None]
        status = {'policy_schema': SCHEMA, 'waiting_event_ids': waiting, 'generated': False,
                  'submitted': False, 'project_control': state.get('project_control', {})}
        if control == 'stop' or stopped():
            return {**status, 'status': 'respecting_project_stop'}
        if control == 'pause' and not allow_paused_reviews:
            return {**status, 'status': 'paused_observing'}
        if any(j['status'] in {'running', 'queued', 'stopping'} for j in state.get('jobs', [])):
            return {**status, 'status': 'watching_active_team_work'}
        work = select_work(state, ledger, policy)
        if work is None:
            current={w.signature for w in candidates(state,policy)}
            failures = [v for key,v in ledger.get('handled', {}).items()
                        if key in current and v.get('status') in {'started','needs_external_agent_review'}]
            return {**status, 'status': 'needs_external_agent_review' if failures else
                    'waiting_for_event' if waiting else 'waiting_for_new_review', 'unresolved_errors': failures}
        status.update(work_kind=work.kind, work_id=work.identity, signature=work.signature)
        if observe_only or policy.get('mode', 'observe') != 'manage':
            return {**status, 'status': 'new_review_available'}
        label = 'monitor-' + work.kind + '-' + work.signature[:24]
        retries=len(ledger.get('retry_history',{}).get(work.signature,[]))
        if retries:label+='-attempt-'+str(retries+1)
        entry = {'status': 'started', 'kind': work.kind, 'id': work.identity, 'label': label}
        ledger.setdefault('handled', {})[work.signature] = entry
        ledger['last_work_kind'] = work.kind
        self.persist(ledger)  # Durable admission before any model or API write.
        try:
            self.emit('work_started', dict(entry))
            if work.kind == 'amendment':
                if stopped():
                    raise ValueError('Monitor stopped before amendment submission.')
                payload = {**work.payload, 'request_id': label}
                receipt = self.post(label, '/actions', payload)
                current = self.read_state()
                proposal = current.get('requirement_amendments', {}).get(work.identity)
                row = next(r for r in current['requirements'] if r['id'] == payload['id'])
                if not proposal or proposal.get('status') != 'applied' or row.get('amendment_id') != work.identity:
                    raise ValueError('Amendment receipt needs canonical readback before continuing.')
                if row['status'] != ('accepted' if payload['mode'] == 'preserve_acceptance' else 'needs_review'):
                    raise ValueError('Amendment changed scope status unexpectedly.')
                entry.update(status='submitted', receipt=receipt)
                status['submitted'] = True
            else:
                status.update(generated=None,review_attempted=True)
                receipt = self.review(work, state, label, stopped)
                status['generated'] = True
                entry.update(status='submitted', receipt=receipt)
                status['submitted'] = True
            self.emit('work_submitted', dict(entry))
            status['status'] = 'review_submitted'
        except Exception as error:
            entry.update(status='needs_external_agent_review', error=str(error))
            status.update(status='needs_external_agent_review', error=str(error))
            self.emit('work_needs_attention', dict(entry))
        self.persist(ledger)
        return status
