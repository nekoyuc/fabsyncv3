"""Explicit effort estimates, bounded grants and revisions on one owner outcome.

Allowances are cumulative elapsed work, not billed/model or human labor. Running
turns retain their original hard limit. Revisions fund a later continuation only.
"""
from copy import deepcopy
from datetime import datetime

from .workspace import now, text

LIVE = {'running','queued','held','stopping'}
DEFAULT_MAX_ACCOUNT_SECONDS = 86400


def account_maximum(provider):
    return getattr(provider,'max_account_effort_seconds',DEFAULT_MAX_ACCOUNT_SECONDS)


def estimate(data):
    if not isinstance(data,dict):raise ValueError('Provide a work-based effort estimate.')
    low,high=data.get('remaining_min_seconds'),data.get('remaining_max_seconds')
    if type(low) is not int or type(high) is not int or not 0<=low<=high<=86400:
        raise ValueError('Estimate a nonnegative remaining range up to one day; an estimate is not authority.')
    confidence=data.get('confidence')
    if confidence not in {'low','medium','high'}:raise ValueError('State estimate confidence.')
    return {'remaining_min_seconds':low,'remaining_max_seconds':high,'confidence':confidence,
            'basis':text(data.get('basis'),'Work/uncertainty basis',4000)}


def policy(data,limit,maximum):
    if not isinstance(data,dict):raise ValueError('Describe the initial effort allowance.')
    purpose=data.get('purpose')
    if purpose not in {'initial_allowance','completion_estimate'}:
        raise ValueError('Distinguish an initial spending allowance from a completion estimate.')
    ceiling=data.get('revision_ceiling_seconds');checkpoint=data.get('review_after_seconds')
    if type(limit) is not int or type(ceiling) is not int or not 1<=limit<=ceiling<=maximum:
        raise ValueError('The funded allowance and explicit revision ceiling must fit the cumulative account limit.')
    if type(checkpoint) is not int or not 0<=checkpoint<limit:
        raise ValueError('An optional review point must precede the funded hard limit; zero means none.')
    return {'purpose':purpose,'reason':text(data.get('reason'),'Effort allocation rationale',4000),
            'estimate':estimate(data.get('estimate')),'revision_ceiling_seconds':ceiling,
            'review_after_seconds':checkpoint}


def initialize(state,job,data,maximum):
    if data is None:return
    if not job.get('outcome_key'):raise ValueError('Effort plans belong to outcome owners.')
    if any(j.get('outcome_key')==job['outcome_key'] and j.get('effort_limit_seconds')
           and j.get('outcome_scope_revision')==job['outcome_scope_revision'] for j in state['jobs']):
        raise ValueError('This unchanged outcome already has a grant. Carry its consumed effort; do not reset it with a new plan.')
    p=policy(data,job.get('effort_limit_seconds'),maximum)
    account={'id':job['id'],'outcome_key':job['outcome_key'],'scope_revision':job['outcome_scope_revision'],
             'framework_revision':state['framework']['revision'],'assigned_boundary':deepcopy(job['assigned_boundary']),
             'requirement_tokens':deepcopy(job['requirement_tokens']),'scope_binding':__import__('fab_sync.web.scope',fromlist=['binding']).binding(state,state['outcomes'][job['outcome_key']]),'revision':1,
             'authorized_total_seconds':job['effort_limit_seconds'],'policy':p,'created_at':now(),'history':[]}
    state.setdefault('effort_accounts',{})[job['id']]=account
    job.update(effort_account_id=job['id'],effort_account_revision=1,effort_plan=deepcopy(p))


def elapsed(job):
    if not job.get('started_at'):return 0
    if not job.get('finished_at'):raise ValueError('An effort continuation must follow a settled ended task.')
    return max(0,(datetime.fromisoformat(job['finished_at'])-datetime.fromisoformat(job['started_at'])).total_seconds())


def latest(state,account):
    return next((j for j in reversed(state['jobs']) if j.get('effort_account_id')==account['id'] or j['id']==account.get('legacy_task_id')),None)


def check_scope(state,account):
    from .ownership import boundary
    from .requirement_amendments import check_bindings
    row=state['outcomes'].get(account['outcome_key'])
    if (not row or row['scope_revision']!=account['scope_revision'] or boundary(row)!=account['assigned_boundary']
        ):
        raise ValueError('The effort account boundary or framework changed; reconcile scope before further funding.')
    from .scope import check
    expected=check(state,account,row)
    account.setdefault('scope_binding',expected)
    check_bindings(state,account['requirement_tokens'])
    return row


def carry(state,job,prior):
    legacy=state.get('legacy_estimate_funding',{}).get(prior['id'],{})
    account=state.get('effort_accounts',{}).get(prior.get('effort_account_id') or legacy.get('account_id'))
    if not account:return False  # Historical grants keep their original hard-cap semantics.
    check_scope(state,account)
    if latest(state,account)['id']!=prior['id'] or prior.get('execution_unsettled'):
        raise ValueError('Continue the latest settled task in this effort account, never an older branch.')
    from .connector_submission import carry_reservation
    carry_reservation(state,job,prior,account)
    job.update(effort_account_id=account['id'],effort_account_revision=account['revision'],
        effort_plan=deepcopy(account['policy']),effort_limit_seconds=account['authorized_total_seconds'])
    if account.get('restricted_stage')=='estimate_only':
        job.update(restricted_stage='estimate_only',
            restricted_cumulative_limit_seconds=account['restricted_cumulative_limit_seconds'])
        job['turn_limit_seconds']=min(job.get('turn_limit_seconds',180),account['max_turn_seconds'])
    return True


def request(state,data,job,project):
    if data is None:return None
    if not job.get('outcome_key'):raise ValueError('An owner requests effort for its own unchanged goal.')
    from .ownership import evidence
    refs=data.get('references',[]);evidence(state,refs,project)
    additional=data.get('additional_seconds')
    if type(additional) is not int or not 1<=additional<=86400:raise ValueError('Request a positive additional allowance.')
    missing=data.get('missing_inputs',[])
    if not isinstance(missing,list) or len(missing)>16:raise ValueError('Name at most 16 precise missing inputs.')
    body={'task_id':job['id'],'outcome_key':job['outcome_key'],'account_id':job.get('effort_account_id'),
          'scope_revision':job['outcome_scope_revision'],'framework_revision':job['framework_revision'],
          'additional_seconds':additional,'estimate':estimate(data.get('estimate')),
          'remaining_work':text(data.get('remaining_work'),'Remaining independent work',6000),
          'expected_value':text(data.get('expected_value'),'Expected benefit of more effort',4000),
          'missing_inputs':[text(v,'Missing input',2000) for v in missing],'references':deepcopy(refs),
          'status':'pending','at':now()}
    catalog=state.setdefault('effort_requests',{})
    if job['id'] in catalog:return catalog[job['id']]
    catalog[job['id']]=body
    from .outcomes import stage
    delivery=stage(state,'Assess the owner effort request for task '+job['id']+'. Read its saved result and effort context. '
        +('Separate missing inputs from useful independent remaining work. The recorded allowance and ceiling are internal allocations; revise them autonomously when the remaining value justifies it, respecting separate client hard bounds. '
         if state.get('app_version')==3 else 'Separate missing inputs from useful independent remaining work. Explicitly revise effort within the recorded ceiling ')
        +'and assign a same-account continuation, or disposition the request with a concrete wait/deferral. '
        'Preserve consumed effort and the goal; never reset an ended grant or infer new physical authority.',
        trigger='effort_review',parent=job['id'],identity='effort-review-'+job['id'])
    job['effort_review_delivery_id']=delivery['id']
    return body


def review(state,result,job,project):
    revisions=result.get('effort_revisions',[]);decisions=result.get('effort_decisions',[])
    if not isinstance(revisions,list) or not isinstance(decisions,list) or len(revisions)+len(decisions)>16:
        raise ValueError('Use at most 16 exact effort decisions.')
    if (revisions or decisions) and (job.get('outcome_key') or job['channel']!='orchestrator'):
        raise ValueError('The assigner decides effort; an owner cannot enlarge its own grant.')
    from .ownership import evidence
    seen=set()
    for revision in revisions:
        original=next((j for j in state['jobs'] if j['id']==revision.get('task_id')),None)
        account=state.get('effort_accounts',{}).get((original or {}).get('effort_account_id'))
        if not account:raise ValueError('This legacy grant has no revision envelope. Reconcile its original authority explicitly; do not reset it.')
        if account['id'] in seen:raise ValueError('One effort decision per account in a response.')
        seen.add(account['id'])
        if (latest(state,account)['id']!=original['id'] or original['status'] in LIVE or original.get('execution_unsettled')):
            raise ValueError('Revise only the latest settled owner return; a running turn keeps its original hard limit.')
        if revision.get('expected_revision')!=account['revision']:raise ValueError('The effort account changed; review its latest revision.')
        row=check_scope(state,account)
        if row.get('goal_attainment')=='achieved':raise ValueError('Do not fund more work against an already achieved goal.')
        total=revision.get('authorized_total_seconds')
        maximum=job.get('max_account_effort_seconds',DEFAULT_MAX_ACCOUNT_SECONDS)
        if type(total) is not int or not 1<=total<=maximum:
            raise ValueError('The internal allocation exceeds the configured platform account limit; use a total within that limit.')
        if state.get('app_version')==3 and type(total) is int and total>account['policy']['revision_ceiling_seconds']:
            account.setdefault('internal_ceiling_history',[]).append({'at':now(),'from':account['policy']['revision_ceiling_seconds'],'to':total,'by':job['id']})
            account['policy']['revision_ceiling_seconds']=total
        spent=original.get('budget_used',0)+elapsed(original)
        if (type(total) is not int or not account['authorized_total_seconds']<total<=account['policy']['revision_ceiling_seconds']
            or total<=spent):
            raise ValueError('The revised total must exceed consumed effort and stay inside the explicit revision ceiling.')
        evidence(state,revision.get('references',[]),project)
        reason=text(revision.get('reason'),'Effort decision rationale',4000)
        remaining=text(revision.get('remaining_work'),'Work funded by the revision',6000)
        account['history'].append({k:deepcopy(v) for k,v in account.items() if k!='history'})
        account.update(revision=account['revision']+1,authorized_total_seconds=total,reason=reason,
                       remaining_work=remaining,decided_by=job['id'],decided_at=now(),
                       consumed_at_decision=spent,references=deepcopy(revision['references']))
        pending=state.get('effort_requests',{}).get(original['id'])
        if pending:pending.update(status='revised',decided_by=job['id'],reason=reason)
    for decision in decisions:
        pending=state.get('effort_requests',{}).get(decision.get('task_id'))
        if not pending or pending['status']!='pending':raise ValueError('Choose an outstanding owner effort request.')
        if pending['account_id'] in seen:raise ValueError('Do not both revise and defer an effort request.')
        if pending['account_id']:seen.add(pending['account_id'])
        if decision.get('action') not in {'defer','decline','wait_for_input'}:raise ValueError('Choose defer, decline or wait_for_input.')
        pending.update(status=decision['action'],reason=text(decision.get('reason'),'Effort disposition',4000),
                       wake_on=text(decision.get('wake_on'),'Next useful review condition',2000),decided_by=job['id'],decided_at=now())


def context(state,job=None):
    def account_context(a):
        value={k:deepcopy(a.get(k)) for k in ('id','outcome_key','revision','framework_revision',
            'scope_revision','authorized_total_seconds','policy','consumed_at_decision')}
        if state.get('app_version')==3:
            from .effort_scope import preview
            try:
                view=preview(state,a['id'])
                value['scope_reconciliation']=view if view['changes_required'] else {'changes_required':False}
            except ValueError as exc:
                value['scope_reconciliation']={'available':False,'reason':str(exc)}
        return value
    account=state.get('effort_accounts',{}).get((job or {}).get('effort_account_id'))
    return {'account':{k:deepcopy(v) for k,v in account.items() if k!='history'} if account else None,
            'pending_requests':[deepcopy(r) for r in state.get('effort_requests',{}).values() if r['status']=='pending'
                                and (not (job or {}).get('outcome_key') or r['outcome_key']==job['outcome_key'])][-20:],
            'accounts':[account_context(a) for a in state.get('effort_accounts',{}).values()] if not (job or {}).get('outcome_key') else [],
            'policy':'Working allocations are internal economic decisions. The orchestrator may revise their totals and ceilings within configured platform limits and separate client hard bounds. Continuations preserve consumed effort and affected scope; each turn has its own technical watchdog.'}
