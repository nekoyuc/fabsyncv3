"""Read-only delivery measures from saved results, plans, and activity history."""
from collections import Counter, defaultdict
from datetime import datetime, timezone


def timestamp(value):
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except (TypeError, ValueError):
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def blocked_activity_windows(outcomes, now):
    windows = defaultdict(list)
    for outcome_key, outcome in outcomes.items():
        revisions = [*outcome.get('workflow_history', []), outcome.get('workflow', {})]
        dated = {at: revision for revision in revisions
                 if (at := timestamp(revision.get('at'))) and at < now}
        ordered = sorted(dated)
        for start, end in zip(ordered, ordered[1:] + [now]):
            for activity in dated[start].get('activities', []):
                if activity['status'] == 'blocked':
                    windows[(outcome_key, activity['key'])].append((start, end))
    return windows


def recorded_driver_wait(state, now):
    plans = [*state.get('coordination_history', []), state.get('coordination_plan', {})]
    dated = {at: plan for plan in plans if (at := timestamp(plan.get('at'))) and at < now}
    if not any((plan.get('delivery') or {}).get('date_drivers') for plan in dated.values()):
        return None
    activity_windows = blocked_activity_windows(state.get('outcomes', {}), now)
    ordered = sorted(dated)
    recorded = []
    for start, end in zip(ordered, ordered[1:] + [now]):
        plan = dated[start]
        prerequisites = [p for p in plan.get('prerequisites', []) if p['status'] == 'open']
        workstream_keys = {w['key']: set(w.get('prerequisite_keys', [])) for w in plan.get('workstreams', [])}
        for item in (plan.get('delivery') or {}).get('date_drivers', []):
            outcome, activity = item['outcome_key'], item['activity']
            target = {'outcome_key': outcome, 'activity': activity}
            if any(p['key'] in workstream_keys.get(outcome, ()) or target in p.get('applies_to', [])
                   for p in prerequisites):
                recorded.append((start, end))
            else:
                recorded.extend((max(a, start), min(b, end)) for a, b in activity_windows[(outcome, activity)]
                                if a < end and b > start)

    seconds = 0
    end_of_run = None
    for start, end in sorted(recorded):
        if end_of_run is None or end > end_of_run:
            seconds += (end - (max(start, end_of_run) if end_of_run else start)).total_seconds()
            end_of_run = end
    return round(seconds)


def project_delivery_metrics(state, *, now=None):
    """Quantify recorded events without assuming that missing evidence means a pass."""
    now = now or datetime.now(timezone.utc)
    jobs = state.get('jobs', [])
    starts = [at for job in jobs if (at := timestamp(job.get('started_at'))) and at <= now]
    results = sorted((at, result['id'], result['delivery_milestone'])
                     for result in state.get('result_packages', {}).values()
                     if result.get('delivery_milestone') and (at := timestamp(result.get('at'))) and at <= now)
    first_result = None
    if results and starts:
        result_at, result_id, milestone = results[0]
        first_started = min(starts)
        if result_at >= first_started:
            first_result = {'id': result_id, 'title': milestone, 'at': result_at.isoformat(),
                            'elapsed_seconds': round((result_at - first_started).total_seconds())}

    titles = Counter()
    decisions_answered = 0
    for request in state.get('decisions', []):
        title = ' '.join(request.get('headline', '').casefold().split())
        scope = tuple(sorted((t['outcome_key'], t['activity']) for t in request.get('applies_to', [])))
        if title:
            titles[(title, request.get('outcome_key'), scope)] += 1
        if request.get('request_kind', 'decision') == 'decision' and (
                request.get('answered_at') or any(r.get('answer') for r in request.get('responses', []))):
            decisions_answered += 1

    checked_packages = defaultdict(set)
    for reply in state.get('workshop_replies', {}).values():
        assessment = reply.get('package_acceptance')
        version = reply.get('package_version')
        if type(version) is int and assessment in {'operator_accepted', 'rejected'}:
            checked_packages[reply['request_id']].add((version, assessment))
    first_packages_accepted = sum((1, 'operator_accepted') in checks and (1, 'rejected') not in checks
                                  for checks in checked_packages.values())

    return {
        'first_verified_result': first_result,
        'recorded_driver_wait_seconds': recorded_driver_wait(state, now),
        'repeated_question_titles': sum(count - 1 for count in titles.values()),
        'orchestrator_jobs_started': sum(job.get('channel') == 'orchestrator' and bool(job.get('started_at')) for job in jobs),
        'client_decisions_answered': decisions_answered,
        'technical_reviews_recorded': sum(job.get('completion_handoff', {}).get('status') == 'reviewed' for job in jobs),
        'print_packages_assessed': len(checked_packages),
        'print_packages_accepted_first_version': first_packages_accepted,
    }
