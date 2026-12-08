"""Evidence-linked proposals against exact human-published method versions."""
from copy import deepcopy
import hashlib
import json
import re

from .design import MAX_KNOWLEDGE_NOTE_CHARS, get_method
from .reviews import validate_references
from .workspace import event, identifier, now, text

TRIGGERS = ('contradiction', 'missing_condition', 'exception', 'improvement', 'evidence_quality', 'human_request')


def validate(proposal, *, human=False):
    if not isinstance(proposal, dict):
        raise ValueError('Invalid method revision proposal')
    text(proposal.get('project_slug'), 'Method owning project', 80)
    if not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', str(proposal.get('project_slug', ''))):
        raise ValueError('Identify the method owning project')
    if not re.fullmatch(r'[a-f0-9]{16}', str(proposal.get('method_id', ''))):
        raise ValueError('Identify the published method')
    text(proposal.get('publication_id'), 'Published version identifier', 100)
    if not re.fullmatch(r'[a-f0-9]{64}', str(proposal.get('published_hash', ''))):
        raise ValueError('Identify the exact published note hash')
    if proposal.get('trigger') not in TRIGGERS:
        raise ValueError('Identify why the guidance needs reconsideration')
    text(proposal.get('reason'), 'Revision reason', 4000)
    text(proposal.get('change_summary'), 'Proposed change', 4000)
    body = proposal.get('proposed_body', '')
    if not isinstance(body, str) or len(body) > MAX_KNOWLEDGE_NOTE_CHARS:
        raise ValueError('Proposed guidance must contain at most 20,000 characters')
    validate_references(proposal.get('references', []))
    if not human and proposal['trigger']!='human_request' and not proposal.get('references'):
        raise ValueError('Link the evidence that warrants a method revision')


def candidates(method, *, pending=False):
    rows = method.get('revision_candidates', [])
    if pending:
        current = method.get('publication', {}).get('request_id')
        return [r for r in rows if r['status']=='pending' and r['base_publication_id']==current]
    return rows


def propose(state, proposal, *, source_slug, actor, job_id, proposal_id, human=False):
    validate(proposal, human=human)
    if proposal['project_slug'] != state['slug']:
        raise ValueError('Revision proposal belongs to another project')
    method = get_method(state, proposal['method_id'])
    # An exact ID must never silently follow a merge to a different published method.
    if method['id'] != proposal['method_id']:
        raise ValueError('The method was consolidated; review its destination before proposing a revision')
    published = method.get('publication')
    versions = method.get('publication_history', [])
    base = next((p for p in [published, *versions] if p and p['request_id']==proposal['publication_id']
                 and p['body_hash']==proposal['published_hash']), None)
    if not base:
        raise ValueError('The cited published method version is unavailable')
    rows = method.setdefault('revision_candidates', [])
    payload_hash = hashlib.sha256(json.dumps(proposal,sort_keys=True).encode()).hexdigest()
    for row in rows:
        for previous in row['proposals']:
            if previous['id']==proposal_id:
                if previous.get('payload_hash',payload_hash)!=payload_hash:
                    raise ValueError('This revision proposal identifier was used for different content')
                return row
    current = bool(published and published['request_id']==base['request_id'])
    row = next((r for r in rows if r['base_publication_id']==base['request_id'] and r['status']!='published'), None)
    if row is None:
        row = {'id':identifier(), 'base_publication_id':base['request_id'], 'base_hash':base['body_hash'],
               'base_body':base['body'], 'base_published_at':base['at'], 'created_at':now(),
               'revision':0, 'proposals':[], 'history':[]}
        rows.append(row)
    previous = row.get('status')
    row.update(status='pending' if current else 'outdated', revision=row['revision']+1, updated_at=now())
    row['history'].append({'at':now(),'actor':actor,'operation':'proposal','previous_status':previous})
    row['proposals'].append({'id':proposal_id, 'payload_hash':payload_hash, 'at':now(), 'actor':actor, 'job_id':job_id,
                            'source_slug':source_slug, **deepcopy(proposal),
                            'references':[{**ref,'slug':(ref.get('slug') or source_slug) if human else source_slug}
                                          for ref in proposal.get('references',[])]})
    method.update(revision=method['revision']+1, updated_at=now())
    event(state, 'designing', 'Method revision needs review' if current else 'Method revision cites an older version',
          f"{method['title']}\n{proposal['reason']}", 'decision')
    return row


def get_candidate(method, candidate_id, *, publishable=False):
    row = next((r for r in candidates(method) if r['id']==candidate_id), None)
    if not row:
        raise ValueError('Method revision candidate not found')
    if publishable and row not in candidates(method, pending=True):
        raise ValueError('The published version or revision status changed. Reopen the current method before approval.')
    return row


def draft_body(candidate):
    if 'draft_body' in candidate:
        return candidate['draft_body']
    return next((p['proposed_body'] for p in reversed(candidate['proposals']) if p.get('proposed_body','').strip()),
                candidate['base_body'])


def human_action(state, method, data):
    operation = data['operation']
    if operation=='revision_request':
        published = method.get('publication')
        if not published:
            raise ValueError('Publish the initial method before requesting a revision')
        if data.get('publication_id')!=published['request_id']:
            raise ValueError('The published version changed. Reopen the method.')
        reason = text(data.get('reason'), 'Revision reason', 4000)
        earlier = get_candidate(method,data['reconsider_candidate_id']) if data.get('reconsider_candidate_id') else None
        result = propose(state, {'project_slug':state['slug'],'method_id':method['id'],
            'publication_id':published['request_id'],'published_hash':published['body_hash'],
            'trigger':'human_request','reason':reason,'change_summary':data.get('change_summary') or reason,
            'proposed_body':'','references':earlier['proposals'][-1]['references'] if earlier else []}, source_slug=state['slug'], actor='Human designer',
            job_id='', proposal_id='human:'+text(data.get('request_id'),'Request identifier',100), human=True)
        if earlier and earlier.get('reconsidered_as')!=result['id']:
            if earlier['status']!='outdated' or data.get('reconsider_candidate_revision')!=earlier['revision']:
                raise ValueError('The earlier proposal changed. Reopen it before reconsidering.')
            earlier.update(status='superseded',reconsidered_as=result['id'],revision=earlier['revision']+1)
            earlier['history'].append({'at':now(),'actor':'Human designer','operation':'reconsider_current_version',
                                       'candidate_id':result['id']})
        return result
    row = get_candidate(method, data.get('candidate_id'))
    if data.get('candidate_revision')!=row['revision']:
        raise ValueError('This revision has newer proposals. Reopen it before saving; your edited text is still here.')
    if operation=='revision_save':
        get_candidate(method, row['id'], publishable=True)
        row['draft_body'] = text(data.get('body'), 'Revised guidance', MAX_KNOWLEDGE_NOTE_CHARS)
    elif operation=='revision_dismiss':
        if row['status'] not in {'pending','outdated'}:
            raise ValueError('This revision is already resolved')
        row.update(status='dismissed', resolution=text(data.get('reason'), 'Dismissal reason', 4000))
    else:
        raise ValueError('Unknown revision action')
    row.update(revision=row['revision']+1, updated_at=now())
    row['history'].append({'at':now(),'actor':'Human designer','operation':operation})
    method.update(revision=method['revision']+1, updated_at=now())
    event(state,'designing','Method revision saved' if operation=='revision_save' else 'Method revision put aside',method['title'])
    return row


def complete(method, candidate, publication):
    candidate.update(status='published', published_as=publication['request_id'], resolved_at=now(),
                     revision=candidate['revision']+1)
    candidate['history'].append({'at':now(),'actor':'Human designer','operation':'published'})
    for other in candidates(method):
        if other is not candidate and other['status']=='pending':
            other.update(status='outdated', revision=other['revision']+1)
