"""Combine saved, unstarted input assessments without dropping their receipts."""
from copy import deepcopy

TRIGGERS={'decision_batch','requirement_review','project_documents','framework_accepted','result_feedback'}
FIELDS=('id','trigger','prompt','created_at','delivery_id','requirement_request_id','submitted_review',
        'document_request_id','document_targets','answer_request_id','submitted_answers')


def receipt(jobs,field,identity):
    for job in jobs:
        if job.get(field)==identity:return job,job
        for item in job.get('input_events',[]):
            if item.get(field)==identity:return job,item
    return None,None


def enqueue(state,job):
    eligible=job.get('trigger') in TRIGGERS and not any(job.get(k) for k in ('resumes_job_id','saved_report_job_id','review_for'))
    if eligible:
        item={k:deepcopy(job[k]) for k in FIELDS if k in job}
        for old in reversed(state['jobs']):
            if (old['status'] not in {'queued','held'} or old.get('framework_deferred') or old.get('runtime_wait')
                    or old.get('trigger') not in TRIGGERS
                    or (old['channel'],old.get('outcome_key'))!=(job['channel'],job.get('outcome_key'))
                    or old.get('outcome_scope_revision')!=job.get('outcome_scope_revision')
                    or old.get('model','')!=job.get('model','') or old.get('resumes_job_id') or old.get('review_for')):continue
            events=deepcopy(old.get('input_events') or [{k:old[k] for k in FIELDS if k in old}])+[item]
            prompt=('Assess these saved input events together against CURRENT project state. Preserve exact response '
                'and source-version identities; resolve what is settled and coordinate only affected authorized work. '
                'Do not repeat completed work or duplicate a continuation that ran while inputs were queued.\n\n'
                +'\n\n'.join('['+e['trigger']+' · '+e['created_at']+']\n'+e['prompt'] for e in events))
            if len(events)>32 or len(prompt)>64000:continue
            old.update(input_events=events,prompt=prompt)
            ids=[d for d in [old.get('delivery_id'),*old.get('delivery_ids',[]),job.get('delivery_id')] if d]
            if ids:old['delivery_ids']=list(dict.fromkeys(ids))
            return old
        job['input_events']=[item]
    state['jobs'].append(job)
    return job
