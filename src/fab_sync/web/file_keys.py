"""Project-local readable file identities, independent of titles and sort order."""
from pathlib import Path
import re

from .workspace import ARTIFACT_EXTENSIONS, now, safe_file

KEY = re.compile(r'(?:DOC|IMG|MODEL|FILE)-[0-9]{3,}(?:@([1-9][0-9]*))?\Z', re.I)


def family(path):
    suffix=Path(path).suffix.lower()
    if suffix in {'.png','.jpg','.jpeg','.gif','.webp','.svg','.heic','.tif','.tiff'}:return 'IMG'
    if suffix in {'.stl','.obj','.glb','.3mf','.blend','.step','.stp','.igs','.iges'}:return 'MODEL'
    if suffix in {'.md','.txt','.pdf','.docx','.html','.pptx'}:return 'DOC'
    return 'FILE'


def _schema(db):
    if {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name IN ('file_keys','file_key_paths')")}=={'file_keys','file_key_paths'}:
        return
    db.execute('CREATE TABLE IF NOT EXISTS file_keys (file_key TEXT PRIMARY KEY, identity TEXT UNIQUE NOT NULL, family TEXT NOT NULL, sequence INTEGER NOT NULL, created_at TEXT NOT NULL, UNIQUE(family,sequence))')
    db.execute('CREATE TABLE IF NOT EXISTS file_key_paths (path TEXT PRIMARY KEY, file_key TEXT NOT NULL, document_id TEXT, version INTEGER)')


def title(project, path, metadata):
    if metadata.get(path,{}).get('title'):return metadata[path]['title']
    from .design import readable
    p=Path(path);heading=''
    try:
        if p.suffix.lower()=='.md':
            with safe_file(project,path).open(errors='replace') as stream:
                found=re.search(r'^#\s+(.+)$',stream.read(65536),re.M)
                heading=found[1].strip()[:300] if found else ''
    except (OSError,ValueError):pass
    fallback=readable(p.stem)
    if p.stem.lower() in {'readme','checkpoint','report','results','manifest'}:
        fallback=f'{readable(p.parent.name)} — {fallback}'
        if heading:heading=f'{readable(p.parent.name)} — {heading}'
    return heading or fallback


def _referenced_paths(value):
    if isinstance(value,dict):
        if value.get('kind')=='artifact' and isinstance(value.get('target'),str):yield value['target']
        for key,item in value.items():
            if key not in {'file_references','request_view','map_snapshot','project_map'}:yield from _referenced_paths(item)
    elif isinstance(value,list):
        for item in value:yield from _referenced_paths(item)


def register(workspace, slug, state, files=()):
    """Register known/referenced files; a catalog call also enrolls its visible files.

    Allocation and path aliases use one SQLite transaction and never modify source files,
    workflow state, instruction revisions or artifact-description revisions.
    """
    project=workspace.location(slug);metadata=state.get('artifact_metadata',{})
    docs=state.get('documents',{})
    docs=docs if isinstance(docs,dict) else {d['id']:d for d in docs}
    wanted=set(metadata)|set(_referenced_paths(state))|{f['path'] for f in files}
    versions={v['path']:(d,v) for d in docs.values() for v in d.get('versions',[])}
    wanted.update(versions)
    valid=set()
    for path in wanted:
        try:
            if Path(path).suffix.lower() in ARTIFACT_EXTENSIONS:safe_file(project,path);valid.add(path)
        except (OSError,ValueError):pass
    db,_=workspace._connect(slug)
    try:
        _schema(db)
        # Ordinary snapshots are reads. Allocate identities only when the known set changes.
        paths={}
        needed=sorted(wanted)
        for offset in range(0,len(needed),400):
            batch=needed[offset:offset+400]
            paths.update({p:{'file_key':k,'document_id':d,'document_version':v} for p,k,d,v in db.execute(
                'SELECT path,file_key,document_id,version FROM file_key_paths WHERE path IN ('+','.join('?' for _ in batch)+')',batch)})
        identities={}
        needed=['document:'+d['id'] for d in docs.values() if d.get('versions')]
        for offset in range(0,len(needed),400):
            batch=needed[offset:offset+400]
            identities.update(db.execute('SELECT identity,file_key FROM file_keys WHERE identity IN ('+','.join('?' for _ in batch)+')',batch))
        settled=valid<=paths.keys() and all('document:'+d['id'] in identities and all(
            paths.get(v['path'])=={'file_key':identities['document:'+d['id']],'document_id':d['id'],'document_version':v['version']}
            for v in d.get('versions',[])) for d in docs.values() if d.get('versions'))
        if settled:
            titles={f['path']:f.get('title') for f in files}
            return {path:{**paths[path],'canonical_title':docs[paths[path]['document_id']]['title']
                if paths[path]['document_id'] in docs else titles.get(path) or title(project,path,metadata)}
                for path in wanted if path in paths}
        with db:
            db.execute('BEGIN IMMEDIATE')
            keys={identity:{'file_key':key,'family':kind,'sequence':number} for key,identity,kind,number in db.execute('SELECT file_key,identity,family,sequence FROM file_keys')}
            paths={p:{'file_key':k,'document_id':d,'document_version':v} for p,k,d,v in db.execute('SELECT path,file_key,document_id,version FROM file_key_paths')}
            counters={kind:number for kind,number in db.execute('SELECT family,MAX(sequence) FROM file_keys GROUP BY family')}
            def allocate(identity,path,adopt=None):
                if identity in keys:return keys[identity]['file_key']
                if adopt:
                    old=next((i for i,r in keys.items() if r['file_key']==adopt),None)
                    if old and old.startswith('artifact:'):
                        row=keys.pop(old);keys[identity]=row
                        db.execute('UPDATE file_keys SET identity=? WHERE file_key=?',(identity,adopt))
                        return adopt
                kind=family(path);number=counters.get(kind,0)+1;counters[kind]=number
                key=f'{kind}-{number:03d}'
                db.execute('INSERT INTO file_keys VALUES (?,?,?,?,?)',(key,identity,kind,number,now()))
                keys[identity]={'file_key':key,'family':kind,'sequence':number};return key
            for d in sorted(docs.values(),key=lambda d:d['id']):
                rows=d.get('versions',[])
                if not rows:continue
                first=rows[0]['path'];adopt=paths.get(first,{}).get('file_key')
                key=allocate('document:'+d['id'],first,adopt)
                for v in rows:
                    path=v['path']
                    previous=paths.get(path)
                    if previous and previous['file_key']!=key:raise ValueError('A file already belongs to a different readable identity')
                    row={'file_key':key,'document_id':d['id'],'document_version':v['version']}
                    if previous!=row:db.execute('INSERT OR REPLACE INTO file_key_paths VALUES (?,?,?,?)',(path,key,d['id'],v['version']))
                    paths[path]=row
            for path in sorted(valid):
                if path in paths:continue
                key=allocate('artifact:'+path,path)
                db.execute('INSERT INTO file_key_paths VALUES (?,?,NULL,NULL)',(path,key))
                paths[path]={'file_key':key,'document_id':None,'document_version':None}
        titles={f['path']:f.get('title') for f in files}
        result={}
        for path in wanted:
            if path not in paths:continue
            row=paths[path];doc=docs.get(row['document_id'])
            result[path]={**row,'canonical_title':doc['title'] if doc else titles.get(path) or title(project,path,metadata)}
        return result
    finally:db.close()


def enrich(workspace, slug, state):
    from ..blend_aliases import linked_revision, load
    project = workspace.location(slug)
    aliases = load(project)
    records=register(workspace,slug,state)
    def info(kind,target):
        if kind=='artifact':return records.get(target)
        if kind=='document':
            match=re.fullmatch(r'([a-f0-9]{16})(?:@([1-9][0-9]*))?',target)
            doc=state.get('documents',{}).get(match[1]) if match else None
            if doc:
                version=int(match[2] or doc['version'])
                row=next((v for v in doc['versions'] if v['version']==version),None)
                if row:return records.get(row['path'])
        return None
    def walk(value):
        if isinstance(value,dict):
            if value.get('kind') in {'artifact','document'} and isinstance(value.get('target'),str):
                if value['kind'] == 'artifact' and not value.get('sha256'):
                    alias = linked_revision(project, value['target'], aliases)
                    if alias:
                        value['target'] = alias['target']
                        value['file_key'] = alias['canonical_file_key']
                found=info(value['kind'],value['target'])
                if found:value.update(found)
            for k,item in list(value.items()):
                # Audit records are immutable; decorate ordinary view references,
                # never mutate signed proposals or verified operation receipts.
                if k not in {'file_references','request_view','map_snapshot','project_map',
                             'administrative_actions','verified_action_receipt','record_assessment_history',
                             'knowledge_outbox','knowledge_context','v3_knowledge_actions'}:walk(item)
        elif isinstance(value,list):
            for item in value:walk(item)
    walk(state)
    index={}
    for path,row in sorted(records.items(),key=lambda x:(x[1].get('document_version') or 0,x[0])):
        doc=row.get('document_id')
        ref={'kind':'document' if doc else 'artifact','target':f"{doc}@{row['document_version']}" if doc else path,
             'label':row['canonical_title'],**row}
        index[row['file_key']]=ref
        if path in state.get('artifact_metadata',{}):state['artifact_metadata'][path]['file_key']=row['file_key']
    for doc in state.get('documents',{}).values():
        if doc.get('versions'):
            doc['file_key']=records[doc['versions'][-1]['path']]['file_key']
    state['file_references']=index
    return state


def resolve(workspace, slug, key, state=None):
    match=KEY.fullmatch(str(key))
    if not match:raise ValueError('Use a registered file key such as DOC-001')
    bare=key.split('@')[0].upper();version=int(match[1]) if match[1] else None
    state=state or workspace.snapshot(slug)
    db,_=workspace._connect(slug)
    try:
        _schema(db)
        row=db.execute('SELECT identity FROM file_keys WHERE file_key=?',(bare,)).fetchone()
    finally:db.close()
    if row is None:raise FileNotFoundError('File key not found in this project')
    kind,identity=row[0].split(':',1)
    if kind=='document':
        from .documents import resolve as document
        doc,v=document(state,identity,version)
        safe_file(workspace.location(slug),v['path'])
        return {'kind':'document','target':f"{doc['id']}@{v['version']}",'file_key':bare,
                'document_id':doc['id'],'document_version':v['version'],'canonical_title':doc['title'],'label':doc['title']}
    if version is not None:raise ValueError('This artifact has no saved content versions')
    project = workspace.location(slug)
    path=safe_file(project,identity)
    if Path(identity).suffix == '.blend':
        from ..blend_aliases import linked_revision, load
        alias = linked_revision(project, identity, load(project))
        if alias:
            identity, bare = alias['target'], alias['canonical_file_key']
    if path.suffix.lower() not in ARTIFACT_EXTENSIONS:raise ValueError('Unsupported artifact')
    label=title(workspace.location(slug),identity,state.get('artifact_metadata',{}))
    return {'kind':'artifact','target':identity,'file_key':bare,'canonical_title':label,'label':label}
