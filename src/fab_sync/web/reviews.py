"""Requirement review metadata, independent of human scope acceptance."""
import re
from urllib.parse import urlsplit


def web_url(value):
    if not isinstance(value, str) or any(c.isspace() or ord(c)<32 for c in value):return False
    try:
        url=urlsplit(value)
        url.port  # Reject invalid/non-numeric ports as well as malformed hosts.
        return url.scheme in {'http','https'} and bool(url.hostname) and not url.username and not url.password
    except ValueError:return False


def normalize_web_references(value, path=''):
    """Correct the unambiguous legacy URL/record type mixup, retaining the URL.

    Raw model reports are saved before this conversion. No record IDs, document
    versions, financial evidence, or arbitrary malformed references are inferred.
    """
    changed=[]
    if isinstance(value, dict):
        if value.get('kind')=='external' and 'label' in value and web_url(value.get('target')):
            value['kind']='web';changed.append(path)
        for key,item in value.items():changed.extend(normalize_web_references(item,path+'/'+key))
    elif isinstance(value,list):
        for i,item in enumerate(value):changed.extend(normalize_web_references(item,path+'/'+str(i)))
    return changed


def validate_references(references):
    if not isinstance(references, list) or len(references) > 30:
        raise ValueError('Invalid context references')
    for ref in references:
        if (not isinstance(ref, dict) or ref.get('kind') not in {'requirement', 'decision', 'artifact', 'knowledge', 'method', 'document', 'external', 'web'}
                or any(not isinstance(ref.get(k), str) or not ref[k].strip() or len(ref[k]) > 2000
                       for k in ['target', 'label'])):
            raise ValueError('Invalid context reference')
        if ref['kind']=='document' and not re.fullmatch(r'[a-f0-9]{16}@[1-9][0-9]*',ref['target']):
            raise ValueError('Document references must name an exact ID@version')
        if ref['kind']=='external' and not re.fullmatch(r'[a-f0-9]{16}',ref['target']):
            raise ValueError('External references must name an exact record ID')
        if ref['kind']=='web' and not web_url(ref['target']):
            raise ValueError('Web references must use an absolute HTTP or HTTPS URL without credentials')


def validate_review(row):
    if row.get('readiness') not in {'draft', 'ready'}:
        raise ValueError('Invalid requirement review readiness')
    for key in ['review_reason', 'open_questions']:
        if not isinstance(row.get(key), str):
            raise ValueError(f'Invalid requirement {key}')
    if not row['review_reason'].strip():
        raise ValueError('Explain the requirement review readiness')
    validate_references(row.get('references', []))


def is_progress_note(value):
    """Catch obvious ledger narration; do not attempt general semantic classification."""
    value = value.strip().strip('“”\"').lower()
    return bool(re.match(
        r'(?:(?:all|the|these)\s+)?(?:(?:four|three|existing|original|saved|current)\s+)*'
        r'requirements?\s+(?:[a-f0-9]{16}\s+|ids? and statuses\s+)?'
        r'(?:remain(?:s)?\s+(?:proposed|unverified|unchanged)|(?:is|are)\s+unchanged)', value)
        or re.match(r'(?:this (?:work|report|update)|we)\s+(?:proposes? no new|did not change|made no changes)', value))


REVIEW_FIELDS = ('readiness', 'review_reason', 'open_questions', 'references')


def review_metadata(row, channel, at):
    return {**{key: row[key] for key in REVIEW_FIELDS if key in row},
            'readiness_by': channel, 'readiness_at': at}
