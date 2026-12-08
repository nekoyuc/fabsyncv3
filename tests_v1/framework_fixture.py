"""Existing workflow regressions begin after a human has aligned the fixture project."""
from fab_sync.web.framework import initial


def aligned_fixture(state):
    f = initial(state['brief'])
    f.update(revision=1, aligned_revision=1, aligned_at='2026-01-01T00:00:00Z',
             aligned_by='Human fixture', needs_coordination_review=False)
    f['content'].update(purpose='Make a useful reading lamp.', scope='A small studio lamp.',
        priorities='Useful lighting and simple assembly.', resources='Fixture budget and dates are unknown.',
        checkpoint='Review a representative design.', goals=[{
            'id':'g1', 'title':'Useful studio lighting', 'outcome':'A practical reading light.',
            'validation':'Human review in the intended room.',
            'requirement_ids':[r['id'] for r in state['requirements'] if r['status']!='retired']}])
    state['framework'] = f


def readability_fixture(state):
    from copy import deepcopy
    f=state['framework']
    f['content']['purpose']='Make **reading comfortable** with useful, low-cost lighting.'
    f['content']['source_note']='Reconciled from the original brief and recorded human direction.'
    r=state['requirements'][0]
    r.update(status='accepted',text='The lamp should feel at home in the room.')
    r['editorial_history']=[{'at':'2026-01-02T00:00:00Z','actor':'Human-authorized editorial correction (Codex)',
        'reason':'Remove an outdated proposal label; scope is unchanged.',
        'before':'Proposal—not accepted: '+r['text'],'after':r['text']}]
    proposed=deepcopy(r);proposed.update(id='1234567890abcdef',status='proposed',text='A proposed assembly outcome.')
    proposed.pop('editorial_history');state['requirements'].append(proposed)
    f['content']['goals'][0]['requirement_ids'].append(proposed['id'])
    f['content']['goals'][0]['outcome']='A **practical reading light** with simple controls.'
    f['content']['goals'][0]['validation']='- Review the light in its intended room.\n\n##### Current evidence\n\nNo physical test yet.'
    f['content']['resources']='''#### Budget & timing

- **Not agreed:** budget ceiling and completion date.
- Reuse equipment before proposing new purchases.

#### Recorded spending

- No verified fixture spending.
- Refer to the saved external records for payment evidence.

#### Available resources

- A studio workbench and an existing lamp.
- Compatibility of the proposed LED is **unverified**.

#### Effort limits

- Agent/token allowance is **unknown**.
- Bound the next study before beginning it.

#### Authorization

- Framework alignment does not authorize purchases or physical operations.'''
    f['editorial_history']=[{'revision':1,'at':'2026-01-02T00:00:00Z','actor':'Human-authorized editorial correction (Codex)',
        'reason':'Separate provenance from purpose.','prompt':'Please improve readability.',
        'changes':[{'label':'Purpose','before':'Old purpose with provenance.','after':f['content']['purpose']}]}]
    f['reviews']=[{'framework_revision':1,'at':f'2026-01-0{day}T00:00:00Z','job_id':f'review-{day}',
        'focus':f'Review {day} focus','checkpoint':f'Review {day} checkpoint',
        'progress':'No physical test yet.','rationale':'Useful light first.','resource_note':'Unknown budget.'} for day in (2,3)]
    f['tracking']=deepcopy(f['reviews'][-1])
