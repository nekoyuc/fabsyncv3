"""Compact coordination views; complete records remain in context_sources."""
from copy import deepcopy

INLINE_TARGET=64000


def select(record,fields):
    return {k:deepcopy(record[k]) for k in fields if k in record}


def inline(key,value,prompt):
    if key=='outcomes':
        fields=('key','title','purpose','owner','assigner','status','scope_revision','success_criteria',
            'goal_ids','requirement_ids','work_kind','constraints','interfaces','goal_attainment','workflow',
            'prerequisite_keys','exists','changed','next_step','uncertainties','references','record_assessment')
        return {k:select(v,fields) for k,v in value.items()}
    if key=='coordination_plan' and value:
        result=select(value,('revision','summary','at','job_id','delivery'))
        result['prerequisites']=[select(p,('key','title','owner','owner_type','status','timing','action','completion','when','decision_id','review_target','references','request_kind','applies_to'))
            for p in value.get('prerequisites',[]) if p['status']=='open']
        result['resolved_prerequisites']=[{'key':p['key'],'title':p['title'],'status':'resolved'}
            for p in value.get('prerequisites',[]) if p['status']=='resolved']
        result['workstreams']=[select(w,('key','title','channel','owner','status','prerequisite_keys','reason','next_step',
            'expected_scope_revision','goal_ids','requirement_ids','work_kind')) for w in value.get('workstreams',[])]
        return result
    if key=='requirements':
        return [select(r,('id','text','verification','status','readiness','readiness_at','reviewed_at',
            'review_note','review_reason','open_questions','references','content_token','content_revision','amended_at','amendment_acceptance_basis')) for r in value]
    if key=='decisions':
        current=[r for r in value if r.get('status')=='pending' or r.get('request_state')=='submitted' or r['id'] in prompt]
        older=[r for r in value if r not in current][-6:]
        fields=('id','channel','outcome_key','headline','summary','detail','options','status','request_state','request_revision',
            'request_timing','request_when','answer','answered_at','review_target','references','human_action','followup_reason',
            'administrative_action','request_kind','applies_to')
        return [select(r,fields) for r in current]+[
            {**select(r,('id','headline','status','request_state','answered_at')),
                'answer_excerpt':str(r.get('answer',''))[:600]} for r in older]
    if key=='human_direction':
        return [r if r.get('job_trigger') in {None,'chat'} else {
            **select(r,('id','channel','index','job_id','at','job_trigger')),
            'instructions_source':'Earlier application assessment; exact instructions are in chats/jobs sources and current answers are in decisions.'}
            for r in value]
    if key=='project_documents':
        return [select(r,('id','version','reference','title','summary','path','filename','source','kind')) for r in value]
    if key=='recent_jobs':return value[-10:]
    if key in {'conversation','owner_conversations','published_methods','design_methods','sketchbook'}:
        return {'read_from_context_sources':key,'selection':'Only when relevant to the current coordination question.'}
    return value
