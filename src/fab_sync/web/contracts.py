"""Shared v3 identifier and human-input contracts, used by schemas and handlers."""
import re

KEY_PATTERN=r'^[A-Za-z0-9_-]{1,80}$'
OPTIONAL_KEY_PATTERN=r'^[A-Za-z0-9_-]{0,80}$'
CLIENT_AREAS={'desired_outcome','personal_preference','material_scope','external_commitment'}
INPUT_KINDS={'decision','observation'}


def identifier(value,label='Outcome key',*,optional=False):
    if not isinstance(value,str) or not re.fullmatch(OPTIONAL_KEY_PATTERN if optional else KEY_PATTERN,value):
        raise ValueError(label+' must be '+('empty or ' if optional else '')+'a stable identifier of 1–80 letters, numbers, underscores or hyphens.')
    return value


def human_input(row,*,area_field='authority_area'):
    kind=row.get('request_kind','decision');area=row.get(area_field)
    if kind not in INPUT_KINDS:raise ValueError('A human input is a decision or a missing observation.')
    if kind=='decision' and area not in CLIENT_AREAS:
        raise ValueError('A client decision must identify a client-owned authority area; internal plans and funding belong to the team.')
    if kind=='observation' and area is not None:
        raise ValueError('An observation supplies missing evidence; it cannot grant decision authority.')
    if kind=='observation' and (row.get('review_target') or row.get('scope_target') or row.get('proposed_action')):
        raise ValueError('A missing observation cannot carry an approval or executable action.')
    return kind


def constrain_keys(node):
    """Advertise the same machine-key grammar that runtime handlers accept."""
    if isinstance(node,dict):
        properties=node.get('properties',{})
        for name in ('key','outcome_key','provider','consumer','activity_key'):
            if properties.get(name,{}).get('type')=='string':properties[name]={**properties[name],'pattern':KEY_PATTERN}
        if {'provider','consumer','activity'}<=properties.keys():
            properties['activity']={**properties['activity'],'pattern':OPTIONAL_KEY_PATTERN,
                'description':'Exact activity key, such as hardware-integration-validation; empty gates the whole outcome.'}
        for name in ('workstream_keys','consumers','depends_on'):
            if properties.get(name,{}).get('items',{}).get('type')=='string':
                properties[name]={**properties[name],'items':{**properties[name]['items'],'pattern':KEY_PATTERN}}
        for value in node.values():constrain_keys(value)
    elif isinstance(node,list):
        for value in node:constrain_keys(value)
    return node


def check_supplied(value,spec,path='Action'):
    """Check supplied typed fields; normalizers/handlers supply documented defaults.

    Strict native generation enforces required fields. This check also covers
    saved/manual reports and returns a useful field path before any mutation.
    Knowledge content validation remains in its nonblocking outbox.
    """
    if 'anyOf' in spec:
        errors=[]
        for branch in spec['anyOf']:
            try:check_supplied(value,branch,path);return
            except ValueError as exc:errors.append(str(exc))
        raise ValueError(errors[0])
    kind=spec.get('type');kinds=kind if isinstance(kind,list) else [kind]
    matches={'object':isinstance(value,dict),'array':isinstance(value,list),'string':isinstance(value,str),
        'integer':type(value) is int,'number':type(value) in (int,float),'boolean':type(value) is bool,'null':value is None}
    if kind and not any(matches.get(k,False) for k in kinds):raise ValueError(path+' has the wrong value type.')
    if 'enum' in spec and value not in spec['enum']:raise ValueError(path+' must be one of '+', '.join(map(str,spec['enum']))+'.')
    if isinstance(value,str) and spec.get('pattern') and not re.fullmatch(spec['pattern'],value):
        raise ValueError(path+' must use a stable identifier (letters, numbers, underscores or hyphens; at most 80 characters).')
    if isinstance(value,dict):
        fields=spec.get('properties',{})
        extra=set(value)-set(fields)
        if extra and spec.get('additionalProperties') is False:raise ValueError(path+' has unsupported fields: '+', '.join(sorted(extra))+'.')
        for name,item in value.items():
            if name in fields:check_supplied(item,fields[name],path+'.'+name)
    if isinstance(value,list):
        for n,item in enumerate(value):check_supplied(item,spec.get('items',{}),path+'['+str(n)+']')
        if len(value)>spec.get('maxItems',len(value)):raise ValueError(path+' contains too many entries.')
    if type(value) in (int,float) and ('minimum' in spec and value<spec['minimum'] or 'maximum' in spec and value>spec['maximum']):
        raise ValueError(path+' is outside its allowed range.')
