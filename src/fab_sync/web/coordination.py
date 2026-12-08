"""Actionable prerequisite ownership and scoped work dispositions."""
from copy import deepcopy
import re

from .workspace import event, identifier, now
from .reviews import validate_references

MAX_WORKSTREAMS = 100
MAX_OPEN_PREREQUISITES = 16


def workstream_changes(result):
    return [w for p in [*result.get('coordination_plans',[]),*result.get('coordination_patches',[])]
            for w in p.get('workstreams',[])]


def expand_patch(state, patch):
    """Merge only named entries, then use the full plan's established validation."""
    current=state.get('coordination_plan')
    if not current:raise ValueError('Establish an initial coordination plan before applying a partial update.')
    if type(patch.get('expected_revision')) is not int or patch['expected_revision']!=current['revision']:
        raise ValueError('The coordination plan changed; review the newer plan before applying its partial update.')
    merged={'expected_revision':patch['expected_revision'],'summary':patch.get('summary')}
    if 'delivery' in patch:
        merged['delivery']=deepcopy(patch['delivery'])
    for field in ('prerequisites','workstreams'):
        updates=patch.get(field)
        if not isinstance(updates,list) or any(not isinstance(r,dict) for r in updates):
            raise ValueError('Partial coordination updates need lists of named entries.')
        keys=[r.get('key') for r in updates]
        if any(not isinstance(k,str) for k in keys) or len(set(keys))!=len(keys):
            raise ValueError('A partial coordination update must name each entry exactly once.')
        rows={r['key']:deepcopy(r) for r in current[field]}
        for update in updates:rows[update['key']]=deepcopy(update)
        merged[field]=list(rows.values())
    merged['_patch_workstream_keys']=[w['key'] for w in patch['workstreams']]
    return merged


def _text(value, name, limit=2500):
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError(f'{name} must contain 1–{limit} characters')
    return value.strip()


def _key(value):
    from .contracts import identifier
    return identifier(value,'Coordination key')


def affected(state,prerequisite):
    """Explain both whole-outcome and future-activity scopes with the same keys."""
    work=state.get('coordination_plan',{}).get('workstreams',[])
    titles={w['key']:w['title'] for w in work}
    result=[w['title'] for w in work if prerequisite['key'] in w.get('prerequisite_keys',[])]
    result.extend(titles.get(t['outcome_key'],t['outcome_key'])+' / '+t['activity'] for t in prerequisite.get('applies_to',[]))
    return list(dict.fromkeys(result))


def missing_inputs(state,outcome_key,activity=None,*,all_activities=False):
    row=state.get('outcomes',{}).get(outcome_key,{})
    return [p for p in state.get('coordination_plan',{}).get('prerequisites',[]) if p['status']=='open' and (
        p['key'] in row.get('prerequisite_keys',[]) or any(t['outcome_key']==outcome_key and
            (all_activities or t['activity']==activity) for t in p.get('applies_to',[])))]


def validate(plan, state):
    if not isinstance(plan, dict) or type(plan.get('expected_revision')) is not int:
        raise ValueError('A coordination review needs its expected revision')
    current = state.get('coordination_plan', {})
    if plan['expected_revision'] != current.get('revision', 0):
        raise ValueError('The coordination plan changed; review the newer plan')
    prerequisites, work = plan.get('prerequisites'), plan.get('workstreams')
    if not isinstance(work, list):raise ValueError('Coordination workstreams must be a list')
    if not 1 <= len(work) <= MAX_WORKSTREAMS:
        raise ValueError(f'Coordination plan contains {len(work)} workstreams; expected 1–{MAX_WORKSTREAMS}')
    if not isinstance(prerequisites, list):raise ValueError('Coordination prerequisites must be a list')
    clean = {'summary': _text(plan.get('summary'), 'Coordination summary'), 'prerequisites': [], 'workstreams': []}
    keys = set()
    for item in prerequisites:
        if not isinstance(item, dict):raise ValueError('Invalid prerequisite')
        key = _key(item.get('key'))
        if key in keys:raise ValueError('Duplicate prerequisite key')
        keys.add(key)
        row = {k:_text(item.get(k), k) for k in ('title','owner','action','completion','when')}
        if item.get('owner_type') not in {'human','team','external'} or item.get('status') not in {'open','resolved'}:
            raise ValueError('Invalid prerequisite owner or status')
        refs = item.get('references', [])
        validate_references(refs)
        if item['status']=='resolved' and not refs:
            raise ValueError('Resolve a prerequisite with a reference to its evidence or human disposition')
        timing = item.get('timing', 'now')
        if timing not in {'now', 'next_access', 'event'}:raise ValueError('Invalid action timing')
        row.update(key=key, owner_type=item['owner_type'], status=item['status'], timing=timing, references=deepcopy(refs))
        if 'review_target' in item:
            from .requests import validate_target
            validate_target(state, item['review_target'])
            row['review_target'] = deepcopy(item['review_target'])
        if 'attention_emphasis' in item:
            from .requests import clean_emphasis
            row['attention_emphasis'] = clean_emphasis(item['attention_emphasis'], {'summary':row['action'],'completion':row['completion'],'when':row['when']})
        if 'instruction_targets' in item:
            from .requests import instruction_targets
            row['instruction_targets'] = instruction_targets(item['instruction_targets'],refs)
        if item.get('authority_area'):row['authority_area']=item['authority_area']
        if state.get('app_version')==3 and item['owner_type']=='human':
            from .contracts import human_input
            row['request_kind']=human_input(item)
        targets=item.get('applies_to',[])
        if not isinstance(targets,list) or len(targets)>32:raise ValueError('Use at most 32 affected activities for a prerequisite.')
        row['applies_to']=[]
        from .contracts import identifier
        for target in targets:
            if not isinstance(target,dict) or set(target)!={'outcome_key','activity'}:
                raise ValueError('A future prerequisite needs its outcome_key and exact activity key.')
            clean_target={k:identifier(target[k],'Prerequisite '+key+' '+k) for k in ('outcome_key','activity')}
            if clean_target in row['applies_to']:raise ValueError('A prerequisite names the same affected activity twice.')
            row['applies_to'].append(clean_target)
        clean['prerequisites'].append(row)
    open_count=sum(p['status']=='open' for p in clean['prerequisites'])
    if open_count > MAX_OPEN_PREREQUISITES:
        raise ValueError(f'Coordination plan contains {open_count} open prerequisites; maximum is {MAX_OPEN_PREREQUISITES}')
    lookup = {p['key']:p for p in clean['prerequisites']}
    work_keys = set()
    for item in work:
        if not isinstance(item, dict):raise ValueError('Invalid workstream')
        if {'component','department','channel','primary_discipline'} & set(item):raise ValueError('Plan entries identify outcome owners, not departments.')
        key = _key(item.get('key'))
        if key in work_keys:raise ValueError('Duplicate workstream key')
        work_keys.add(key)
        if item.get('status') not in {'ready','active','blocked','deferred','complete'}:
            raise ValueError('Invalid workstream status')
        refs = item.get('prerequisite_keys')
        if not isinstance(refs, list) or any(not isinstance(k,str) or k not in lookup for k in refs):
            raise ValueError('Link existing prerequisites to the affected work only')
        missing = [lookup[k] for k in refs if lookup[k]['status']=='open']
        if item['status']=='blocked' and not missing:
            raise ValueError('Blocked work needs an explicit unresolved prerequisite')
        if item['status'] in {'ready','active'} and missing:
            raise ValueError('Ready work cannot depend on an unresolved prerequisite; split independent work')
        row = {k:_text(item.get(k), k) for k in ('title','reason','next_step')}
        row.update(key=key, status=item['status'], prerequisite_keys=list(dict.fromkeys(refs)))
        if state.get('execution_model')=='outcomes':
            from .outcomes import scope_fields
            extra=scope_fields({**item,'purpose':item['reason'],
                'success_criteria':item.get('success_criteria') or item['next_step']},state)
            row.update({k:v for k,v in extra.items() if k not in {'title','purpose'}})
            # Old plans have no explicit boundary strings. Preserve them when
            # carrying old entries through a current partial update.
            existing=state.get('outcomes',{}).get(key,{})
            for field in ('constraints','interfaces'):
                if field not in item:row[field]=existing.get(field,'')
            row['expected_scope_revision']=item.get('expected_scope_revision',0)
        clean['workstreams'].append(row)
    used = {k for w in clean['workstreams'] for k in w['prerequisite_keys']}
    for p in clean['prerequisites']:
        if any(t['outcome_key'] not in work_keys|set(state.get('outcomes',{})) for t in p['applies_to']):
            raise ValueError('A future prerequisite must name an established or proposed outcome.')
    if any(p['status']=='open' and p['key'] not in used and not p['applies_to'] for p in clean['prerequisites']):
        raise ValueError('An open prerequisite must identify the work it affects')
    retained_keys={p['key'] for p in clean['prerequisites']}
    if any(p['key'] not in retained_keys and p['status']=='open' for p in current.get('prerequisites',[])):
        raise ValueError('Resolve or retain open prerequisites explicitly before removing them')
    delivery = plan.get('delivery')
    if delivery is not None:
        from .delivery_readiness import validate as validate_delivery
        clean['delivery'] = validate_delivery(delivery, work_keys | set(state.get('outcomes', {})))
    elif 'delivery' in current:
        clean['delivery'] = deepcopy(current['delivery'])
    return clean


def apply_plan(state, plan, job, assignments=(), request_updates=()):
    if job['channel'] != 'orchestrator':raise ValueError('Only the orchestrator owns the coordination plan')
    clean = validate(plan, state)
    work={w['key']:w for w in clean['workstreams']}
    for assignment in assignments:
        for key in assignment.get('workstream_keys',[]):
            if key not in work:
                raise ValueError('Assignments must link established outcomes.')
    from .requests import create, disposition, revise
    updating = {u['id'] for u in request_updates}
    old = state.get('coordination_plan', {})
    at = now()
    for prerequisite in clean['prerequisites']:
        previous = next((p for p in old.get('prerequisites',[]) if p['key']==prerequisite['key']), {})
        decision = next((d for d in state['decisions'] if d['id']==previous.get('decision_id')), None)
        if 'instruction_targets' not in prerequisite and decision and decision.get('instruction_targets'):
            prerequisite['instruction_targets'] = [t for t in decision['instruction_targets']
                if any(r['target']==t and r['kind'] in {'artifact','document'} for r in prerequisite['references'])]
        if prerequisite['owner_type']=='human' and prerequisite['status']=='open':
            affected_work = affected({'coordination_plan':clean},prerequisite)
            details = {'owner':prerequisite['owner'], 'action':prerequisite['action'],
                       'completion':prerequisite['completion'], 'when':prerequisite['when'], 'affected_work':affected_work}
            fields = dict(headline=prerequisite['title'], summary=prerequisite['action'],
                detail=decision.get('detail', '') if decision else ('' if state.get('execution_model')=='outcomes' else 'Provide an update when the completion criteria are met, or explain what prevents the action.'),
                references=prerequisite['references'], human_action=details,
                request_timing=prerequisite['timing'], request_when=prerequisite['when'])
            fields['request_kind']=prerequisite.get('request_kind','decision')
            fields['authority_area']=prerequisite.get('authority_area')
            if fields['request_kind']=='observation':fields.update(review_target=None,proposed_action=None)
            if 'review_target' in prerequisite:fields['review_target'] = deepcopy(prerequisite['review_target'])
            elif fields['request_kind']!='observation' and decision and decision.get('review_target'):
                fields['review_target'] = deepcopy(decision['review_target'])
                prerequisite['review_target'] = deepcopy(decision['review_target'])
            if 'instruction_targets' in prerequisite:fields['instruction_targets']=prerequisite['instruction_targets']
            if decision is None:
                decision = create(state, {**fields, 'attention_emphasis':prerequisite.get('attention_emphasis', []), 'options':[], 'coordination_key':prerequisite['key']}, 'orchestrator', at)
                event(state,'orchestrator','Human action assigned',prerequisite['owner']+' · '+prerequisite['action'],'decision')
            elif decision['status']=='pending' and decision['id'] not in updating:
                # Changed pending instructions get a revision too, so an old form cannot
                # accidentally answer new instructions. Identical plans are a no-op.
                revise(state, decision, fields, 'The coordination plan updated this assignment.', job_id=job['id'])
                if 'attention_emphasis' in prerequisite:
                    decision['attention_emphasis'] = deepcopy(prerequisite['attention_emphasis'])
            # An answered request is never reopened by merely repeating a plan.
            # The orchestrator must explicitly assess and refresh it through request_updates.
        if decision:
            prerequisite['decision_id'] = decision['id']
            if decision['id'] not in updating:
                if prerequisite['owner_type']!='human':
                    disposition(state, decision, 'withdraw', 'Responsibility reassigned to '+prerequisite['owner'], job_id=job['id'])
                elif prerequisite['status']=='resolved':
                    disposition(state, decision, 'resolve', 'Prerequisite resolved from recorded evidence or disposition.',
                                references=prerequisite['references'], job_id=job['id'])
    clean.update(revision=old.get('revision',0)+1, at=at, job_id=job['id'])
    state.setdefault('coordination_history',[]).append(deepcopy(clean))
    state['coordination_plan']=clean
    if state.get('execution_model')=='outcomes':
        from .outcomes import sync_plan
        sync_plan(state,job,keys=plan.get('_patch_workstream_keys'))
    event(state,'orchestrator','Dependencies and next actions reviewed',clean['summary'])


def ready_unassigned(state, assignments=()):
    active = [j for j in state['jobs'] if j['status'] in {'running','queued','stopping'}
              or (j['status']=='held' and not j.get('framework_deferred'))]
    if state.get('app_version') == 3:
        active.extend(d for d in state.get('outcome_outbox', []) if d['status'] == 'pending')
    def covers(record, work):
        return record.get('outcome_key') == work['key'] or work['key'] in record.get('workstream_keys', [])
    outcomes = state.get('outcomes', {})
    ready = [w for w in state.get('coordination_plan', {}).get('workstreams', [])
             if outcomes.get(w['key'], {}).get('status', w['status']) == 'ready'
             and not any(covers(r, w) for r in [*active, *assignments])]
    if state.get('app_version') != 3:
        return ready
    from .outcomes import can_run
    from .ownership import runnable
    result = []
    for work in ready:
        outcome = outcomes.get(work['key'])
        if outcome:
            try:
                can_run(state, outcome)
            except ValueError:
                continue
            if outcome.get('workflow', {}).get('activities') and not runnable(outcome, state):
                continue
        result.append(work)
    return result


def summary(state):
    if state.get('execution_model')=='outcomes':
        from .communications import status as communication_status
        communication=communication_status(state)
        if communication:return communication
        from .completion import summary as completion_summary
        pending=completion_summary(state)
        if pending:return pending
    plan=state.get('coordination_plan')
    if not plan:return None
    work=[{**w,'status':state.get('outcomes',{}).get(w['key'],{}).get('status',w['status'])} for w in plan['workstreams']]
    prerequisites={p['key']:p for p in plan['prerequisites']}
    ready=ready_unassigned(state)
    if ready:
        return {'state':'coordination_needed','label':'Ready work awaits assignment',
                'detail':'; '.join(w['title'] for w in ready)+'. The orchestrator needs to assign or explicitly reprioritize this work.'}
    # Conditional inputs to deliberately deferred work do not explain all idleness.
    needed={k for w in work if w['status'] not in {'complete','deferred'} for k in w['prerequisite_keys']}
    open_items=[p for p in prerequisites.values() if p['status']=='open' and p['key'] in needed]
    if open_items:
        from .requests import view
        human = [(p, next((d for d in state['decisions'] if d['id']==p.get('decision_id')), None)) for p in open_items if p['owner_type']=='human']
        if human and len(human)==len(open_items) and all(d and view(state,d)['state']=='submitted' for p,d in human):
            return {'state':'coordination_needed', 'label':'Human responses need team assessment',
                    'detail':'The human replies are saved. The orchestrator must resolve each request or publish an explicit follow-up: '+ '; '.join(d['headline'] for p,d in human)}
        names='; '.join(p['title']+' — '+p['owner'] for p in open_items)
        deferred=sum(w['status']=='deferred' for w in work)
        return {'state':'waiting','label':'Waiting for named actions',
                'detail':names+(f'. {deferred} workstream(s) separately deferred by the orchestrator.' if deferred else '')}
    if any(w['status'] in {'ready','active','deferred','blocked'} for w in work):
        if all(w['status'] in {'complete','deferred'} for w in work):
            if state.get('execution_model')=='outcomes':
                from .requests import view
                from .communications import pending_project_input
                pending=[d for d in state['decisions'] if pending_project_input(state,d)
                    and view(state,d)['timing']!='event' and view(state,d)['state']=='needs_input']
                if pending:return {'state':'waiting','label':'Waiting for your decision',
                    'detail':'; '.join(d['headline'] for d in pending)}
            return {'state':'deferred','label':'Work deferred by priority',
                    'detail':'Remaining work is deferred by the orchestrator. Review its rationale and next review conditions in Next actions & work.'}
        return {'state':'coordination_needed','label':'Coordination review needed',
                'detail':'Remaining work needs an explicit assignment or priority review; it is not all blocked by a missing external input.'}
    return None
