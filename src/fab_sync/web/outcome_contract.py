"""Typed owner, framework, evidence and coordination action records."""
from copy import deepcopy

from .supply import STAGES, TEXT_LIMITS


def schema(channel):
    from .agents import result_schema, obj, array, STRING, REFERENCE_SCHEMA
    result=deepcopy(result_schema(channel));p=result['properties']
    exchange=p['external_updates']['items']
    exchange['properties']['kind']['enum'].append('supply')
    exchange['properties']['supply']={'anyOf':[obj({
        'stage':{'type':'string','enum':list(STAGES)},
        **{name:{**STRING,'maxLength':limit} for name,limit in TEXT_LIMITS.items()},
        'landed_total_confirmed':{'type':'boolean'}
    }),{'type':'null'}]}
    exchange['required'].append('supply')
    item=exchange['properties']['items']['items']
    item['properties']['unit']={**STRING,'maxLength':50}
    item['required'].append('unit')
    update=obj({**{k:STRING for k in ('exists','changed','next_step')},'uncertainties':array(STRING),'references':array(REFERENCE_SCHEMA),
                'goal_attainment':{'type':'string','enum':['progress','achieved','unachievable']}})
    info=obj({**{k:STRING for k in ('headline','summary','detail')},'references':array(REFERENCE_SCHEMA)})
    p.update(outcome_update={'anyOf':[update,{'type':'null'}]},information_reviews={**array(info),'maxItems':8},
        coordination_issue={'anyOf':[obj({'kind':{'type':'string','enum':['missing_dependency','conflicting_evidence','shared_resource','scope_change','checkpoint']},
            'summary':STRING,'references':array(REFERENCE_SCHEMA)}),{'type':'null'}]},
        continue_work={'type':'boolean'},continuation_prompt=STRING)
    p['decisions']['items']['properties']['action_type']={'type':'string','enum':['judgment','decision','preference','approval','input']}
    p['decisions']['items']['required'].append('action_type')
    common={'outcome_key':STRING,'reason':STRING,'references':array(REFERENCE_SCHEMA)}
    grant=obj({**common,'kind':{'type':'string','enum':['effort_grant']},'account_id':STRING,
        'grant_mode':{'type':'string','enum':['total']},
        'authorized_total_seconds':{'type':'integer','minimum':1},'revision_ceiling_seconds':{'type':'integer','minimum':1},'stage':STRING,'clear_estimate_only':{'type':'boolean'}})
    additional=obj({**common,'kind':{'type':'string','enum':['effort_grant']},'account_id':STRING,
        'grant_mode':{'type':'string','enum':['additional']},'additional_seconds':{'type':'integer','minimum':1},
        'stage':STRING,'clear_estimate_only':{'type':'boolean'}})
    assessment=obj({**common,'kind':{'type':'string','enum':['outcome_assessment']},'exists':STRING,'changed':STRING,
        'uncertainties':array(STRING),'workflow_notes':array(obj({'activity_key':STRING,'waiting_for':STRING}))})
    for field in ('decisions','request_updates'):
        p[field]['items']['properties']['proposed_action']={'anyOf':[grant,additional,assessment,{'type':'null'}]}
        p[field]['items']['required'].append('proposed_action')

    p['request_updates']['maxItems']=32
    p['requirement_amendments']={**array(obj({**{k:STRING for k in
        ('id','expected_content_token','text','verification','reason','open_questions')},
        'readiness':{'type':'string','enum':['draft','ready']},'references':array(REFERENCE_SCHEMA)})),'maxItems':16}
    disposition=obj({'state':{'type':'string','enum':['working','waiting','deferred','complete']},
        'reason':STRING,'wake_on':STRING,'wait_for':array(obj({'kind':{'type':'string','enum':['owner_return','external_return','human_response']},'id':STRING})),'references':array(REFERENCE_SCHEMA),'goal_ids':array(STRING)})
    p['coordination_disposition']={'anyOf':[disposition,{'type':'null'}]}
    p['external_owner_assignments']={**array(obj({'task_id':STRING,'outcome_key':STRING,'owner':STRING,
        'expected_scope_revision':{'type':'integer'},'instructions':STRING,'references':array(REFERENCE_SCHEMA),
        'effort_limit_seconds':{'type':'integer','minimum':1,'maximum':10800}})),'maxItems':8 if channel=='orchestrator' else 0}
    p['assignments']['items']['properties']['continues_task_id']=STRING
    p['assignments']['items']['properties']['effort_limit_seconds']={'type':'integer','minimum':1}
    p['assignments']['items']['properties']['turn_limit_seconds']={'anyOf':[{'type':'integer','minimum':1},{'type':'null'}]}
    estimate=obj({'remaining_min_seconds':{'type':'integer','minimum':0},'remaining_max_seconds':{'type':'integer','minimum':0},
                  'confidence':{'type':'string','enum':['low','medium','high']},'basis':STRING})
    effort_plan=obj({'purpose':{'type':'string','enum':['initial_allowance','completion_estimate']},'reason':STRING,
        'estimate':estimate,'revision_ceiling_seconds':{'type':'integer','minimum':1},
        'review_after_seconds':{'type':'integer','minimum':0}})
    p['assignments']['items']['properties']['effort_plan']={'anyOf':[effort_plan,{'type':'null'}]}
    p['effort_request']={'anyOf':[obj({'additional_seconds':{'type':'integer','minimum':1},'estimate':estimate,
        'remaining_work':STRING,'expected_value':STRING,'missing_inputs':array(STRING),'references':array(REFERENCE_SCHEMA)}),{'type':'null'}]}
    p['effort_revisions']={**array(obj({'task_id':STRING,'expected_revision':{'type':'integer'},
        'authorized_total_seconds':{'type':'integer','minimum':1},'reason':STRING,'remaining_work':STRING,'references':array(REFERENCE_SCHEMA)})),
        'maxItems':0 if channel!='orchestrator' else 16}
    p['effort_decisions']={**array(obj({'task_id':STRING,'action':{'type':'string','enum':['defer','decline','wait_for_input']},
        'reason':STRING,'wake_on':STRING})),'maxItems':0 if channel!='orchestrator' else 16}
    p['assignments']['maxItems']=32 if channel=='orchestrator' else 0
    activity=obj({'key':STRING,'title':STRING,'status':{'type':'string','enum':['ready','active','blocked','complete','deferred']},
                  'depends_on':array(STRING),'waiting_for':STRING,'references':array(REFERENCE_SCHEMA)})
    p['workflow_update']={'anyOf':[obj({'expected_revision':{'type':'integer'},'activities':{**array(activity),'maxItems':32},
                                     'independent_work':STRING}),{'type':'null'}]}
    boundary=obj({**{k:STRING for k in ('title','purpose','success_criteria','owner','channel','work_kind','constraints','interfaces')},
                  'goal_ids':array(STRING),'requirement_ids':array(STRING)})
    alternative=obj({'option':STRING,'conclusion':STRING,'references':array(REFERENCE_SCHEMA)})
    p['outcome_amendments']={**array(obj({'outcome_key':STRING,'expected_scope_revision':{'type':'integer'},
        'options_exhausted':{'type':'boolean'},'reason':STRING,'alternatives':array(alternative),'changes':boundary})),
        'maxItems':0 if channel=='orchestrator' else 8}
    p['outcome_amendment_reviews']={**array(obj({'id':STRING,'expected_scope_revision':{'type':'integer'},
        'action':{'type':'string','enum':['accept','dismiss']},'reason':STRING})),'maxItems':8 if channel=='orchestrator' else 0}
    for field in ('framework_reviews','coordination_plans'):p[field]['minItems']=0
    work=p['coordination_plans']['items']['properties']['workstreams']['items']
    work['properties'].update({**{k:STRING for k in ('owner','success_criteria','constraints','interfaces')},'goal_ids':array(STRING),
        'requirement_ids':array(STRING),'tags':array(STRING),'expected_scope_revision':{'type':'integer'},
        'work_kind':{'type':'string','enum':['exploration','delivery']}})
    work['required']=list(work['properties'])
    patch=deepcopy(p['coordination_plans']['items'])
    patch['properties']['workstreams']['minItems']=0
    p['coordination_patches']={**array(patch),'maxItems':1 if channel=='orchestrator' else 0}
    capability=obj({'key':STRING,'provider':STRING,'consumers':array(STRING),'contract':STRING,'references':array(REFERENCE_SCHEMA)})
    dependency=obj({**{k:STRING for k in ('key','provider','consumer','activity','required_output','acceptance','supersedes')},
                    'stage':{'type':'string','enum':['interface','implementation','validation']},'references':array(REFERENCE_SCHEMA)})
    choice=obj({'outcome_key':STRING,'action':{'type':'string','enum':['assign','continue','defer','wait','complete']},
                'reason':STRING,'wake_on':STRING})
    p['delegation_review']={'anyOf':[obj({'expected_revision':{'type':'integer'},
        **{k:STRING for k in ('rationale','quality','cost','elapsed_time')},
        'capabilities':{**array(capability),'maxItems':32},'dependencies':{**array(dependency),'maxItems':64},
        'decisions':{**array(choice),'maxItems':64}}),{'type':'null'}]}
    p['dependency_acceptances']={**array(obj({'key':STRING,'expected_plan_revision':{'type':'integer'},
        'reason':STRING,'references':array(REFERENCE_SCHEMA)})),'maxItems':32}
    p['handoff_dispositions']={**array(obj({'task_id':STRING,'expected_framework_revision':{'type':'integer'},
        'expected_scope_revision':{'type':'integer'},'reason':STRING,'references':array(REFERENCE_SCHEMA)})),
        'maxItems':0 if channel!='orchestrator' else 32}
    p['assignments']['items']['properties']['workstream_keys'].update(minItems=1,maxItems=1)
    p['assignments']['items']['properties']['expected_scope_revision']={'type':'integer'}
    p['assignments']['items']['properties']['on_completion']=obj({
        'action':{'type':'string','enum':['record_only','orchestrator_review']},'reason':STRING,
        'boundary':{'type':'string','enum':['local_result','outcome_acceptance','shared_boundary','authority_change']}})
    p['assignments']['items']['required']=list(p['assignments']['items']['properties'])
    result['required']=list(p)
    return result

