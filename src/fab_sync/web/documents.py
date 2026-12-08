"""Externally added docs: immutable versions, purchase links and durable provenance."""
import base64
import binascii
from contextlib import contextmanager
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile

from .workspace import ARTIFACT_EXTENSIONS, event, identifier, now, safe_file, text

# Binary uploads stay on disk. Keep the legacy JSON/base64 route bounded in memory.
MAX_UPLOAD = int(os.environ.get('FABSYNC_MAX_UPLOAD_MB', '2048')) * 1024 * 1024
if MAX_UPLOAD <= 0:
    raise ValueError('FABSYNC_MAX_UPLOAD_MB must be positive')
MAX_INLINE_UPLOAD = 25 * 1024 * 1024
MAX_DOCUMENT_BODY = 36 * 1024 * 1024
UPLOAD_CHUNK = 1024 * 1024


def upload_limit_label():
    return f'{MAX_UPLOAD // (1024 ** 3)} GB' if MAX_UPLOAD % (1024 ** 3) == 0 else f'{MAX_UPLOAD // (1024 ** 2)} MB'


def file_sha256(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(UPLOAD_CHUNK), b''):
            digest.update(chunk)
    return digest.hexdigest()


@dataclass
class UploadedFile:
    stream: object
    size: int
    sha256: str


@contextmanager
def receive_upload(stream, length):
    """Stage bounded chunks privately; incomplete or rejected uploads leave no file."""
    if not 0 < length <= MAX_UPLOAD:
        raise ValueError(f'Choose a nonempty file up to {upload_limit_label()}')
    with tempfile.TemporaryFile() as staged:
        digest = hashlib.sha256()
        remaining = length
        while remaining:
            chunk = stream.read(min(UPLOAD_CHUNK, remaining))
            if not chunk:
                raise ValueError('The upload was interrupted. Retry the file to finish saving it.')
            staged.write(chunk)
            digest.update(chunk)
            remaining -= len(chunk)
        staged.seek(0)
        yield UploadedFile(staged, length, digest.hexdigest())


def reference(document, version=None):
    return {'kind':'document', 'target':f'{document["id"]}@{version or document["version"]}', 'label':document['title'],
            **({'file_key':document['file_key'],'canonical_title':document['title'],'document_version':version or document['version']} if document.get('file_key') else {})}


def resolve(state, target, version=None):
    match = re.fullmatch(r'([a-f0-9]{16})(?:@([1-9][0-9]*))?', str(target))
    if not match:
        raise ValueError('Invalid externally added doc reference')
    document = state.get('documents', {}).get(match[1])
    if not document:
        raise FileNotFoundError('Externally added doc not found in this project')
    number = int(version or match[2] or document['version'])
    row = next((v for v in document['versions'] if v['version'] == number), None)
    if row is None:
        raise FileNotFoundError('Externally added doc version not found')
    return document, row


def detail(workspace, slug, target, version=None):
    state = workspace.snapshot(slug)
    document, row = resolve(state, target, version)
    path = safe_file(workspace.location(slug), row['path'])
    intact = file_sha256(path) == row['sha256']
    metadata = state.get('artifact_metadata', {}).get(row['path'], {})
    return {'document':document, 'version':row, 'intact':intact,
            'artifact':{'path':row['path'], 'name':row['filename'], 'type':path.suffix[1:].lower(),
                        'size':path.stat().st_size, 'modified':path.stat().st_mtime,
                        **metadata, 'title':document['title'], 'summary':document['summary'],
                        'document_id':document['id'], 'document_version':row['version'], 'file_key':document.get('file_key'), 'canonical_title':document['title'],
                        'added_at':row['created_at'], 'added_basis':'saved_version'},
            'parts':[p for p in state['parts'] if p['id'] in document['part_ids']],
            'reference':reference(document, row['version'])}


def _filename(value):
    name = text(value, 'Filename', 200)
    if name.startswith('.') or '/' in name or '\\' in name or any(ord(c) < 32 or ord(c)==127 for c in name):
        raise ValueError('Use a filename without folders or control characters')
    if Path(name).suffix.lower() not in ARTIFACT_EXTENSIONS:
        raise ValueError('Unsupported file type. Use a document, image, model, data file or ZIP archive.')
    return name


def _parts(state, values):
    if not isinstance(values, list) or len(values)>50 or any(not isinstance(v,str) for v in values):
        raise ValueError('Invalid related parts')
    if set(values)-{p['id'] for p in state['parts']}:
        raise ValueError('A related part is no longer available')
    return list(dict.fromkeys(values))


def _write_version(root, relative, content, written):
    path=root/relative
    # Never follow a project-created symlink into a different folder, including within the project.
    current=root
    for part in Path(relative).parts[:-1]:
        current=current/part
        if current.is_symlink():
            raise ValueError('Externally added doc storage cannot use symbolic links')
        current.mkdir(exist_ok=True)
    if not path.parent.resolve().is_relative_to(root.resolve()):
        raise ValueError('Externally added doc storage must remain inside the project')
    temporary=path.with_name('.pending-'+identifier())
    try:
        with temporary.open('xb') as stream:
            if isinstance(content, UploadedFile):
                content.stream.seek(0)
                for chunk in iter(lambda: content.stream.read(UPLOAD_CHUNK), b''):
                    stream.write(chunk)
            else:
                stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.link(temporary,path)  # Exclusive publication; an existing version is never overwritten.
        written.append(path)
        temporary.unlink()
        descriptor=os.open(path.parent,os.O_RDONLY|os.O_DIRECTORY)
        try:os.fsync(descriptor)
        finally:os.close(descriptor)
    finally:
        temporary.unlink(missing_ok=True)


def save(workspace, slug, data, document_id=None, *, uploaded=None):
    """Save once per request ID. File writes roll back if the database transaction fails."""
    from .design import save_artifact, validate_fields
    request_id=text(data.get('request_id'), 'Submission identifier', 100)
    operation=data.get('operation', 'upload')
    if operation not in {'upload','note','metadata','attach'}:
        raise ValueError('Invalid externally added doc operation')
    title=text(data.get('title'), 'File title', 300) if operation!='attach' else ''
    summary=data.get('summary', '')
    if not isinstance(summary,str) or len(summary)>4000:
        raise ValueError('Keep the description below 4,000 characters')
    fields={k:data.get(k,[]) for k in ('subjects','objects','questions')}
    validate_fields(fields)
    content=None
    if operation=='upload':
        name=_filename(data.get('filename'))
        if uploaded is not None:
            if not isinstance(uploaded, UploadedFile) or not 0 < uploaded.size <= MAX_UPLOAD:
                raise ValueError(f'Choose a nonempty file up to {upload_limit_label()}')
            content=uploaded
        else:
            encoded=data.get('content_base64')
            inline_limit=min(MAX_UPLOAD, MAX_INLINE_UPLOAD)
            if not isinstance(encoded,str) or len(encoded)>((inline_limit+2)//3)*4:
                raise ValueError('Use the binary upload endpoint for files larger than 25 MB')
            try:content=base64.b64decode(encoded,validate=True)
            except (ValueError,binascii.Error):raise ValueError('Invalid upload data') from None
            if not content or len(content)>inline_limit:
                raise ValueError('Choose a nonempty file; use binary upload for large files')
    elif operation=='note':
        body=text(data.get('body'),'Note',200000)
        name='note.md';content=(body+'\n').encode()
    signed_data={k:v for k,v in data.items() if k!='request_id'}
    if uploaded is not None:
        signed_data['uploaded_content']={'size':uploaded.size,'sha256':uploaded.sha256}
    signature=hashlib.sha256(json.dumps(signed_data,sort_keys=True).encode()).hexdigest()
    root=workspace.location(slug);written=[]
    def update(state):
        previous=state.setdefault('document_requests',{}).get(request_id)
        if previous:
            if previous['signature']!=signature or previous.get('document_id')!=document_id:
                raise ValueError('This submission identifier belongs to different changes')
            return previous['result']
        documents=state.setdefault('documents',{})
        doc=documents.get(document_id) if document_id else None
        if document_id and not doc:raise FileNotFoundError('Externally added doc not found')
        if operation=='attach' and not doc:raise ValueError('Choose an existing externally added doc')
        if doc and data.get('expected_revision')!=doc['revision']:
            raise ValueError('This externally added doc changed. Reopen it before saving.')
        part_ids=_parts(state,data.get('part_ids',doc['part_ids'] if doc else []))
        if doc and content is not None and ((doc['origin']=='human_note') != (operation=='note')):
            raise ValueError('Edit notes as notes; replace uploads with a new file version')
        at=now()
        if not doc:
            if operation not in {'upload','note'}:raise ValueError('Create a file or note first')
            doc={'id':identifier(),'origin':'human_note' if operation=='note' else 'human_upload',
                 'created_at':at,'created_by':'Human','version':0,'revision':0,'versions':[], 'history':[], 'part_ids':[]}
            documents[doc['id']]=doc
        if operation!='attach':
            doc.update(title=title,summary=summary.strip(),**fields)
            source=data.get('evidence_source',doc.get('evidence_source','team' if operation=='note' else 'unspecified'))
            kind=data.get('external_kind',doc.get('external_kind','file_transfer'))
            from .external import KINDS
            if source not in {'external','team','unspecified'} or kind not in KINDS:
                raise ValueError('Choose a valid evidence source and external record type')
            doc.update(evidence_source=source,external_kind=kind)
        doc.update(part_ids=part_ids,revision=doc['revision']+1,updated_at=at)
        if content is not None:
            version=doc['version']+1
            directory='notes' if doc['origin']=='human_note' else 'uploads'
            relative=f'artifacts/{directory}/{doc["id"]}/v{version}/{name}'
            _write_version(root,relative,content,written)
            doc['version']=version
            doc['versions'].append({'version':version,'path':relative,'filename':name,
                                    'size':content.size if isinstance(content,UploadedFile) else len(content),
                                    'sha256':content.sha256 if isinstance(content,UploadedFile) else hashlib.sha256(content).hexdigest(),
                                    'created_at':at,'created_by':'Human'})
        current=doc['versions'][-1]
        old=state.get('artifact_metadata',{}).get(current['path'],{})
        # Human ownership of display metadata survives later agent reports.
        save_artifact(state,{'path':current['path'],'title':doc['title'],'summary':doc['summary'],
                      **{k:doc[k] for k in fields},'role':'evidence','parent_report':'',
                      'expected_revision':old.get('revision',0)},record_activity=False)
        change={'at':at,'actor':'Human','operation':operation,'version':doc['version'],'revision':doc['revision'],
                'title':doc['title'],'summary':doc['summary'],'part_ids':list(part_ids),
                **{k:list(doc[k]) for k in fields}}
        doc['history'].append(change)
        change.update(evidence_source=doc.get('evidence_source','unspecified'),external_kind=doc.get('external_kind','file_transfer'))
        from .external import register_document
        external=register_document(state,doc,root)
        event(state,'procuring' if part_ids else 'orchestrator','Externally added doc saved',
              f'{doc["title"]} · version {doc["version"]}\n{current["path"]}\nFile record {doc["id"]}')
        result={'id':doc['id'],'version':doc['version'],'revision':doc['revision'],'reference':reference(doc)}
        if external:result['external_record_id']=external['id']
        state['document_requests'][request_id]={'signature':signature,'document_id':document_id,'result':result}
        return result
    try:return workspace.mutate(slug,update)
    except Exception:
        for path in reversed(written):
            path.unlink(missing_ok=True)
            try:path.parent.rmdir()
            except OSError:pass
        raise


def attach_existing(workspace, slug, data):
    """Link a catalog file to a part without copying or moving it."""
    path=text(data.get('path'),'Artifact path',2000)
    if path not in {a['path'] for a in workspace.artifacts(slug)}:
        raise ValueError('Choose an indexed file from this project')
    def update(state):
        part_id=_parts(state,[data.get('part_id')])[0]
        for doc in state.get('documents',{}).values():
            if any(v['path']==path for v in doc['versions']):
                if part_id not in doc['part_ids']:
                    doc['part_ids'].append(part_id);doc['revision']+=1;doc['updated_at']=now()
                    doc['history'].append({'at':now(),'actor':'Human','operation':'attach','version':doc['version'],
                                           'revision':doc['revision'],'part_ids':list(doc['part_ids'])})
                    event(state,'procuring','Externally added doc attached',doc['title'])
                return {'document_id':doc['id']}
        part=next(p for p in state['parts'] if p['id']==part_id)
        refs=part.setdefault('attachments',[])
        if not any(r['target']==path for r in refs):
            refs.append({'kind':'artifact','target':path,'label':state.get('artifact_metadata',{}).get(path,{}).get('title') or Path(path).name,
                         'added_at':now(),'added_by':'Human'})
            event(state,'procuring','Project file attached',path)
        return {'path':path}
    return workspace.mutate(slug,update)


def catalog_fields(state):
    rows={v['path']:{'document_id':d['id'],'document_version':v['version'],
                      'document_current':v['version']==d['version'],'origin':d['origin'],
                      'provided_by':d['created_by'],'provided_at':v['created_at'],
                      'added_at':v['created_at'], 'added_basis':'saved_version',
                      'part_ids':d['part_ids'],
                      'evidence_source':d.get('evidence_source','unspecified'),
                      **({'role':'history','parent_report':d['versions'][-1]['path']} if v['version']!=d['version'] else {})}
            for d in state.get('documents',{}).values() for v in d['versions']}
    for record in state.get('external_records',{}).values():
        for ref in record['evidence']:
            if ref['kind']=='document':
                _,version=resolve(state,ref['target']);path=version['path']
            else:path=ref['target']
            row=rows.setdefault(path,{})
            row['external_evidence']=True
            row.setdefault('external_record_ids',[]).append(record['id'])
    return rows


def context_records(state):
    return [{k:v for k,v in d.items() if k not in {'history','versions','notification_jobs'}} |
            {'path':d['versions'][-1]['path'],'reference':reference(d),
             'versions':[{k:v[k] for k in ('version','path','sha256')} for v in d['versions']]}
            for d in state.get('documents',{}).values()]
