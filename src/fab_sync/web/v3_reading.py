"""Read-only illustrated explanations from captured evidence, with safe HTML export.

The Guide cannot execute programs or emit HTML. The application pins a small
selection of existing images in its reading record and renders typed blocks.
"""
from copy import deepcopy
import base64
import html
import json
import mimetypes
from pathlib import Path

from .agents import obj, array
from .project_maps import capture, bind_files, fingerprint
from .workspace import now, safe_file, text

S = {'type': 'string'}
SOURCES = {'type': 'array', 'items': S, 'minItems': 1, 'maxItems': 8}
SCHEMA = obj({'title': S, 'summary': S, 'blocks': {'type': 'array', 'maxItems': 24, 'minItems': 1,
    'items': {'anyOf': [
        obj({'kind': {'type': 'string', 'enum': ['text']}, 'heading': S, 'body': S, 'source_ids': SOURCES}),
        obj({'kind': {'type': 'string', 'enum': ['figure']}, 'source_id': S, 'caption': S, 'source_ids': SOURCES}),
        obj({'kind': {'type': 'string', 'enum': ['table']}, 'heading': S, 'columns': array(S),
            'rows': array(array(S)), 'source_ids': SOURCES}),
        obj({'kind': {'type': 'string', 'enum': ['diagram']}, 'heading': S, 'source_ids': SOURCES}),
    ]}}})
INSTRUCTIONS = '''You are FabSync Project Guide preparing a readable illustrated explanation on demand.
Use ONLY the supplied captured source records, excerpts, recorded relations and attached captured images.
Each attached image is labeled with its exact source ID. Inspect its visible content before explaining it.
Do not inspect live files, use tools, delegate, execute programs, modify project work or assign anything.
Return typed blocks, never HTML, code or new work instructions. Keep the document focused on the client's question.
Distinguish recorded facts, team claims, verified evidence, unresolved limits and your inference in the prose.
Cite exact source_ids on every block. Use a figure block when an existing relevant available_image can illustrate
the explanation; no new render or image generation. Use tables for useful comparisons. A diagram block displays
only captured recorded relations among its source IDs. Do not invent relationships or use diagrams as proof.
Include the captured snapshot time in the summary. Missing selected evidence does not prove missing project work.
This derived reading document is private, read-only and never passed to execution agents. Explain any requested
project change as a discussion only; the client must send explicit feedback or a work request to authorize it.
'''


def store_path(root, slug, identity):
    from fab_sync.project_registry import validate_slug
    validate_slug(slug)
    if not isinstance(identity, str) or len(identity) != 16 or any(c not in '0123456789abcdef' for c in identity):
        raise ValueError('Invalid reading record identity.')
    return Path(root)/'state/readings'/slug/(identity+'.json')


def save_snapshot(root, slug, identity, snap):
    from fab_sync.project_registry import write_json
    write_json(store_path(root, slug, identity), {'snapshot':snap, 'document':None})


def save_document(root, slug, identity, document):
    from fab_sync.project_registry import read_json, write_json
    path=store_path(root,slug,identity)
    record=read_json(path)
    if not record:
        raise ValueError('The captured reading evidence is unavailable.')
    record['document']=document
    write_json(path,record)


def snapshot(state, project, question):
    snap = bind_files(capture(state, project, question), project)
    budget = 8 * 1024 * 1024
    count = 0
    for source in snap['sources'].values():
        f = source.get('file', {})
        path = f.get('path', '')
        if f.get('state') != 'fingerprinted' or path.lower().rsplit('.', 1)[-1] not in {'png', 'jpg', 'jpeg', 'webp'}:
            continue
        try:
            p = safe_file(project, path)
            data = p.read_bytes()
            from hashlib import sha256
            if sha256(data).hexdigest() != f['sha256'] or len(data) > min(budget, 4 * 1024 * 1024) or count >= 6:
                continue
            # A bounded exact copy belongs to Guide records, never to execution artifacts.
            source['image'] = {'mime': mimetypes.guess_type(path)[0] or 'image/png',
                'base64': base64.b64encode(data).decode(), 'sha256': f['sha256']}
            source['available_image'] = True
            budget -= len(data)
            count += 1
        except (OSError, ValueError):
            continue
    return snap


def model_snapshot(snap):
    value = deepcopy(snap)
    for source in value['sources'].values():
        source.pop('image', None)
    return value


def image_inputs(snap):
    """Exact bounded snapshot bytes, with no access to subsequently changed files."""
    inputs=[]
    for identity,source in snap['sources'].items():
        image=source.get('image')
        if image:
            inputs.extend([{'type':'text','text':'Captured image source_id='+identity+'; '+source['label']},
                {'type':'image','url':'data:'+image['mime']+';base64,'+image['base64']}])
    return inputs


def validate(result, snap):
    if not isinstance(result, dict) or set(result) != {'title', 'summary', 'blocks'}:
        raise ValueError('A reading document needs a title, summary and typed blocks.')
    text(result['title'], 'Document title', 300)
    text(result['summary'], 'Document summary', 4000)
    blocks = result['blocks']
    if not isinstance(blocks, list) or not 1 <= len(blocks) <= 24:
        raise ValueError('Use 1–24 document blocks.')
    fields = {'text': {'kind', 'heading', 'body', 'source_ids'},
        'figure': {'kind', 'source_id', 'caption', 'source_ids'},
        'table': {'kind', 'heading', 'columns', 'rows', 'source_ids'},
        'diagram': {'kind', 'heading', 'source_ids'}}
    for b in blocks:
        if not isinstance(b, dict) or b.get('kind') not in fields or set(b) != fields[b['kind']]:
            raise ValueError('Unknown reading block or work-producing field.')
        ids = b['source_ids']
        if not isinstance(ids, list) or not 1 <= len(ids) <= 8 or any(sid not in snap['sources'] for sid in ids):
            raise ValueError('Every reading block must cite captured sources.')
        for key in ('heading', 'body', 'caption'):
            if key in b:
                text(b[key], key, 12000)
        if b['kind'] == 'figure':
            if b['source_id'] not in ids or not snap['sources'][b['source_id']].get('image'):
                raise ValueError('A figure must use an available, captured image and cite it.')
        if b['kind'] == 'table':
            columns, rows = b['columns'], b['rows']
            if not isinstance(columns, list) or not 1 <= len(columns) <= 6 or any(not isinstance(c, str) for c in columns):
                raise ValueError('A table needs 1–6 text columns.')
            if not isinstance(rows, list) or len(rows) > 30 or any(not isinstance(r, list) or len(r) != len(columns)
                    or any(not isinstance(c, str) or len(c) > 4000 for c in r) for r in rows):
                raise ValueError('Table rows must match the columns.')
    if len(json.dumps(result)) > 100000:
        raise ValueError('Reading document is too large.')
    return result


def listing(state):
    return [{k: j.get(k) for k in ('id', 'status', 'prompt', 'created_at', 'finished_at', 'headline', 'summary', 'error')}
        | {'stale': j.get('reading_fingerprint',j.get('reading_snapshot', {}).get('project_fingerprint')) != fingerprint(state)}
        for j in reversed(state.get('guide_jobs', [])) if j.get('trigger') == 'reading_document']


def detail(state, identity):
    job = next((j for j in state.get('guide_jobs', []) if j['id'] == identity and j.get('trigger') == 'reading_document'), None)
    if not job:
        raise FileNotFoundError('Reading document not found.')
    return job


def render(state, identity):
    j = detail(state, identity)
    if j['status'] != 'complete':
        raise ValueError('This reading document has not completed.')
    if j.get('reading_snapshot'):
        doc, snap = j['reading_document'], j['reading_snapshot']
    else:
        from fab_sync.project_registry import read_json
        record=read_json(store_path(state['app_root'],state['slug'],identity))
        if not record or not record.get('document'):
            raise FileNotFoundError('The saved reading document is unavailable.')
        doc,snap=record['document'],record['snapshot']
    esc = lambda s: html.escape(str(s), quote=True)
    parts = ['<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">',
        '<title>'+esc(doc['title'])+'</title><style>body{max-width:920px;margin:48px auto;padding:0 24px;color:#233c32;background:#fffdf7;font:17px/1.6 system-ui}h1{font-size:2.4em;line-height:1.15}h2{margin-top:2em}p{white-space:pre-wrap}img{max-width:100%;max-height:650px;object-fit:contain}figure{margin:2em 0}figcaption,small{color:#53645b}table{width:100%;border-collapse:collapse}th,td{border:1px solid #c4d0c6;padding:12px;text-align:left;vertical-align:top}.sources{font-size:.8em}.notice{padding:16px;border:1px solid #bd7337}a{color:#236652}@media print{body{margin:0}figure,tr{break-inside:avoid}}</style>',
        '<body><small>FABSYNC 3 · READING DOCUMENT · READ ONLY</small><h1>'+esc(doc['title'])+'</h1>',
        '<p>'+esc(doc['summary'])+'</p><small>Captured '+esc(snap['as_of'])+' · '+esc(snap['selection'])+'</small>']
    if snap['project_fingerprint'] != fingerprint(state):
        parts.append('<p class="notice">Project work has changed. This document preserves its captured evidence. Request a new document to refresh it.</p>')
    used = set()
    for b in doc['blocks']:
        used.update(b['source_ids'])
        if b['kind'] == 'text':
            parts.append('<section><h2>'+esc(b['heading'])+'</h2><p>'+esc(b['body'])+'</p></section>')
        elif b['kind'] == 'figure':
            img = snap['sources'][b['source_id']]['image']
            parts.append('<figure><img alt="'+esc(b['caption'])+'" src="data:'+esc(img['mime'])+';base64,'+img['base64']+'"><figcaption>'+esc(b['caption'])+'</figcaption></figure>')
        elif b['kind'] == 'table':
            parts.append('<h2>'+esc(b['heading'])+'</h2><table><thead><tr>'+''.join('<th>'+esc(c)+'</th>' for c in b['columns'])+'</tr></thead><tbody>'+''.join('<tr>'+''.join('<td>'+esc(c)+'</td>' for c in row)+'</tr>' for row in b['rows'])+'</tbody></table>')
        else:
            relations = [r for r in snap['recorded_relations'] if r['from'] in b['source_ids'] and r['to'] in b['source_ids']]
            parts.append('<h2>'+esc(b['heading'])+'</h2><ul>'+''.join('<li>'+esc(snap['sources'][r['from']]['label'])+' → '+esc(r['label'])+' → '+esc(snap['sources'][r['to']]['label'])+'</li>' for r in relations)+'</ul>')
            if not relations:
                parts.append('<p>No captured relationship connects these selected sources.</p>')
        parts.append('<p class="sources">Sources: '+', '.join('<a href="#source-'+esc(sid)+'">'+esc(snap['sources'][sid]['label'])+'</a>' for sid in b['source_ids'])+'</p>')
    parts.append('<h2>Captured sources</h2>')
    for sid in sorted(used):
        s = snap['sources'][sid]
        parts.append('<details id="source-'+esc(sid)+'"><summary>'+esc(s['label'])+'</summary><p>'+esc(s['kind']+': '+s['target'])+'</p><pre style="white-space:pre-wrap">'+esc(json.dumps(s['record'], ensure_ascii=False, indent=2))+'</pre>'+('<small>SHA-256 '+esc(s['file'].get('sha256', 'unknown'))+'</small>' if s.get('file') else '')+'</details>')
    parts.append('</body></html>')
    return ''.join(parts).encode()
