"""Version 1 requester contract, also pinned in FabSync's approved MCP adapter."""
import re

TEXT = {'type': 'string', 'minLength': 1, 'maxLength': 24000}
KEY = {'type': 'string', 'minLength': 1, 'maxLength': 100}
FILES = {'type': 'array', 'items': {'type': 'string', 'minLength': 1, 'maxLength': 2000}, 'maxItems': 12, 'uniqueItems': True}


def schema(properties, required=()):
    return {'type': 'object', 'properties': properties, 'required': list(required), 'additionalProperties': False}


REQUEST = {'submission_id': KEY, 'title': {'type': 'string', 'minLength': 1, 'maxLength': 300},
           'message': TEXT, 'attachment_paths': FILES}
PRINT_SETTINGS = ('printer_model', 'printer_settings_id', 'layer_height', 'wall_loops',
                  'sparse_infill_density', 'enable_support', 'support_type', 'filament_type')
SETTING = schema({'key': {'type': 'string', 'enum': list(PRINT_SETTINGS)}, 'value': KEY,
                  'require_preset_override': {'type': 'boolean'}}, ('key', 'value'))
PRINT_PREFLIGHT = {'type': 'array', 'minItems': 1, 'maxItems': 12, 'items': schema({
    'attachment_sha256': {'type': 'string', 'pattern': '^[a-f0-9]{64}$'},
    'slice_record_path': FILES['items'],
    'critical_settings': {'type': 'array', 'minItems': 1, 'maxItems': 8, 'items': SETTING},
}, ('attachment_sha256', 'slice_record_path', 'critical_settings'))}
PACKAGE_VERSION = {'type': 'integer', 'minimum': 1}
AVAILABILITY = {'type': 'string', 'enum': ['available', 'limited', 'unavailable', 'unknown']}
RESOURCE = schema({'id': KEY, 'name': {'type': 'string', 'minLength': 1, 'maxLength': 300},
    'kind': {'type': 'string', 'enum': ['equipment', 'tool', 'material', 'stock_source', 'other']},
    'availability': {'type': 'string', 'enum': ['available', 'in_use', 'unavailable', 'unknown']},
    'location': {'type': 'string', 'maxLength': 500}, 'details': {'type': 'string', 'maxLength': 4000},
    'source_url': {'type': 'string', 'maxLength': 2000}, 'source_policy': {'type': 'string', 'maxLength': 4000}}, ('name',))
STATE_SAVE = schema({'submission_id': KEY, 'expected_revision': {'type': 'integer', 'minimum': 1},
    'availability': AVAILABILITY, 'summary': {'type': 'string', 'maxLength': 24000},
    'notes': {'type': 'string', 'maxLength': 24000},
    'resources': {'type': 'array', 'items': RESOURCE, 'maxItems': 50}},
    ('submission_id', 'expected_revision', 'availability', 'summary', 'notes', 'resources'))
SCHEMAS = {
    'list_capabilities': schema({}),
    'read_workshop_state': schema({}),
    'search_resources': schema({'query': {'type': 'string', 'maxLength': 500}, 'limit': {'type': 'integer', 'minimum': 1, 'maximum': 50}}, ('query',)),
    'request_tool_search': schema(REQUEST, ('submission_id', 'title', 'message')),
    'submit_print_request': schema({**REQUEST, 'print_preflight': PRINT_PREFLIGHT}, ('submission_id', 'title', 'message')),
    'submit_assembly_request': schema(REQUEST, ('submission_id', 'title', 'message')),
    'submit_purchase_request': schema(REQUEST, ('submission_id', 'title', 'message')),
    'send_message': schema({**REQUEST, 'request_id': KEY, 'replace_package_version': PACKAGE_VERSION,
                            'print_preflight': PRINT_PREFLIGHT}, ('submission_id', 'message')),
    'get_request': schema({'request_id': KEY}, ('request_id',)),
    'get_updates': schema({'after': {'type': 'integer', 'minimum': 0}, 'limit': {'type': 'integer', 'minimum': 1, 'maximum': 100}}),
}
PILOT_SETTING_LABELS = {
    'elefant_foot_compensation': ('elephant-foot compensation', ' mm'),
    'brim_width': ('brim width', ' mm'),
    'brim_object_gap': ('brim gap', ' mm'),
    'brim_type': ('brim type', ''),
}
PILOT_SETTING = {**SETTING, 'properties': {**SETTING['properties'],
    'key': {'type': 'string', 'enum': [*PRINT_SETTINGS, *PILOT_SETTING_LABELS]}}}
PILOT_PREFLIGHT = {**PRINT_PREFLIGHT, 'items': {**PRINT_PREFLIGHT['items'], 'properties': {
    **PRINT_PREFLIGHT['items']['properties'],
    'critical_settings': {**PRINT_PREFLIGHT['items']['properties']['critical_settings'],
                          'maxItems': 12, 'items': PILOT_SETTING},
}}}
PILOT_PACKAGE = {
    'required_attachment_paths': {**FILES, 'minItems': 1, 'description':
        'Project-relative files that must be attached on this exact message, even if an older message included them.'},
    'recipient_checks': {'type': 'array', 'minItems': 1, 'maxItems': 12, 'items': schema({
        'attachment_sha256': PRINT_PREFLIGHT['items']['properties']['attachment_sha256'],
        'observations': {'type': 'string', 'minLength': 1, 'maxLength': 700, 'description':
            'Briefly state the one settings or toolpath observation that matters on the opened recipient copy.'},
    }, ('attachment_sha256', 'observations'))},
    'print_preflight': PILOT_PREFLIGHT,
}
PILOT_SCHEMAS = {**SCHEMAS, **{name: {**SCHEMAS[name], 'properties': {
    **SCHEMAS[name]['properties'], **PILOT_PACKAGE,
}} for name in ('submit_print_request', 'send_message')}}
MESSAGE_STYLE = ('Keep the operator request short. State each fact once across title, message and any brief you write. '
                 'Delete repeated information and qualifiers already clear from the task, such as "no physical work" on a reading request. '
                 'Include only details or limits that change what the operator needs to do; keep internal project rules internal.')
WORKSHOP_JUDGMENT = ('Use current Workshop state, applicable stock sources and previous replies before asking. '
    'Send the concrete job and ask about only decision-changing gaps. Treat the Workshop as the operator unless '
    'a specific person is required for access, handoff or an explicit project requirement.')
PRINT_HANDOFF = ('For a final or replacement 3MF, use print_preflight with the exact saved Bambu slice record and '
    'decision-changing settings. Set require_preset_override on intentional departures from the named process preset. '
    'Inspect the critical slice layers and mention practical blockers. To replace an unstarted print package, use '
    'send_message with its current replace_package_version and the complete replacement attachments. '
    'Queue receipt confirms saved bytes. Workshop confirms the package and carries out the work.')
DESCRIPTIONS = {
    'list_capabilities': 'Read workshop capabilities and communication rules. Requests go to a human or agent operator; there is no extra approval gate.',
    'read_workshop_state': 'Read the current operator-maintained workshop state: availability, overview, notes, equipment/tools/material sources, revision, last update and live queue counts. This is the same state humans review and edit in the workshop UI.',
    'search_resources': 'Search the current workshop state and resources, plus separately labeled historical observations. Current records supersede older notes. An absent record means unknown, not unavailable.',
    'request_tool_search': 'Ask the workshop operator to locate or identify physical tools, including unregistered tools. Supply a readable title, instructions and requested result.',
    'submit_print_request': 'Send exact files and readable print instructions to the workshop operator, who executes or rejects the request. Queue acceptance does not mean printing started.',
    'submit_assembly_request': 'Ask the workshop operator to put parts together into an assembly. In the readable message identify the parts/quantities and their locations, assembly instructions or reference drawings, the expected finished configuration and checks. Attach relevant project files. The operator executes, asks questions, or rejects the request; queue acceptance does not mean assembly is complete.',
    'submit_purchase_request': 'Send an item, quantity, specification and budget in readable language to the workshop operator, who executes or rejects it. Queue acceptance does not mean an order was placed.',
    'send_message': 'Send a general workshop inquiry or follow up on an existing request. For a new inquiry include title. Use attachment_paths for project files. No additional permission is needed to send requests.',
    'get_request': 'Read a request, its status, text replies and image/video/file references. Workshop replies are also delivered automatically through normal FabSync intake.',
    'get_updates': 'Read workshop replies and global plain-language observations after a cursor. Save next_cursor; use has_more to continue. Do not hold an agent turn open waiting for physical work.',
}
for _name in ('request_tool_search', 'submit_print_request', 'submit_assembly_request', 'submit_purchase_request', 'send_message'):
    DESCRIPTIONS[_name] += ' ' + MESSAGE_STYLE + ' ' + WORKSHOP_JUDGMENT
for _name in ('submit_print_request', 'send_message'):
    DESCRIPTIONS[_name] += ' ' + PRINT_HANDOFF
OPERATOR_SCHEMAS = {
    'read_workshop_state': SCHEMAS['read_workshop_state'],
    'save_workshop_state': STATE_SAVE,
    'list_requests': schema({}),
    'reply_to_request': schema({'submission_id': KEY, 'request_id': KEY, 'message': TEXT,
                               'status': {'type': 'string', 'enum': ['queued', 'in_progress', 'needs_information', 'completed', 'rejected']},
                               'attachment_paths': FILES, 'package_version': PACKAGE_VERSION},
                              ('submission_id', 'request_id', 'message', 'status')),
    'post_update': schema({'submission_id': KEY, 'message': TEXT, 'attachment_paths': FILES}, ('submission_id', 'message')),
}


def validate(name, args, operator=False, *, recipient_pilot=False):
    definitions = PILOT_SCHEMAS if recipient_pilot else SCHEMAS
    definition = (OPERATOR_SCHEMAS if operator else definitions).get(name)
    if definition is None or not isinstance(args, dict):
        raise ValueError('Unknown tool or invalid arguments')
    def check(rule, value, key):
        kind = rule['type']
        if kind == 'object':
            if not isinstance(value, dict) or set(value)-set(rule['properties']) or set(rule['required'])-set(value):
                raise ValueError('Missing or unexpected ' + key)
            for name, item in value.items():check(rule['properties'][name], item, name)
        if kind == 'string' and (not isinstance(value, str) or len(value) > rule.get('maxLength', 24000) or len(value.strip()) < rule.get('minLength', 0)):
            raise ValueError('Invalid ' + key)
        if kind == 'string' and 'pattern' in rule and not re.fullmatch(rule['pattern'], value):
            raise ValueError('Invalid ' + key)
        if kind == 'boolean' and type(value) is not bool:
            raise ValueError('Invalid ' + key)
        if kind == 'integer' and (type(value) is not int or not rule.get('minimum', 0) <= value <= rule.get('maximum', 2**53)):
            raise ValueError('Invalid ' + key)
        if kind == 'array':
            if not isinstance(value, list) or not rule.get('minItems', 0) <= len(value) <= rule['maxItems']:
                raise ValueError('Invalid ' + key)
            for item in value:check(rule['items'], item, key)
            if rule.get('uniqueItems') and len(set(value)) != len(value):raise ValueError('Duplicate ' + key)
        if 'enum' in rule and value not in rule['enum']:
            raise ValueError('Invalid ' + key)
    check(definition, args, 'tool arguments')
