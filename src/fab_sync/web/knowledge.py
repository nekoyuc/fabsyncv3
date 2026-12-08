"""Native v3 knowledge: versioned content, scoped review and evidence-linked reuse.

SQLite is the canonical library. Selected immutable evidence lives beside it.
Reads never create a library. No historical records are automatically imported.
"""
from contextlib import contextmanager
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import tempfile

from .workspace import now, text, safe_file, ARTIFACT_EXTENSIONS

FORMAT='fabsync-knowledge-v3-1'
KINDS={'memory','observation','case','lesson'}
FIELDS={'kind','title','content','physical_content','subjects','applies_when','conditions','exclusions','quality','evidence','state'}
STOP=set('the a an and or of for to in on with from this that these those is are be as at by it its into use work project task useful result'.split())


def digest(value):return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False,allow_nan=False).encode()).hexdigest()
def terms(value):return set(re.findall(r'[\w-]{3,}',str(value).lower()))-STOP

def short(value,name,limit,empty=False):
    if empty and value in ('',None):return ''
    return text(value,name,limit)


def normalize(data):
    if not isinstance(data,dict) or set(data)-FIELDS:raise ValueError('Use only native knowledge content fields.')
    if data.get('kind') not in KINDS:raise ValueError('Choose memory, observation, case or lesson.')
    row={k:short(data.get(k,''),k,n,k not in {'title','content'}) for k,n in
         [('title',240),('content',8000),('physical_content',6000),('applies_when',1600),('exclusions',1600)]}
    subjects=data.get('subjects',[])
    if not isinstance(subjects,list) or not 1<=len(subjects)<=16:raise ValueError('Give knowledge 1–16 useful subjects.')
    row.update(kind=data['kind'],subjects=list(dict.fromkeys(short(v,'Subject',100).lower() for v in subjects)),state=data.get('state','active'))
    if row['state'] not in {'active','retired'}:raise ValueError('Knowledge can be active or retired.')
    conditions=data.get('conditions',[])
    if not isinstance(conditions,list) or len(conditions)>16:raise ValueError('Use at most 16 relevant conditions.')
    row['conditions']=[];seen=set()
    for c in conditions:
        if not isinstance(c,dict) or set(c)!={'name','value'}:raise ValueError('A condition needs name and value.')
        name=short(c['name'],'Condition name',80).lower()
        if name in seen:raise ValueError('A condition name occurs twice.')
        seen.add(name);row['conditions'].append({'name':name,'value':short(c['value'],'Condition value',400)})
    quality=data.get('quality',[])
    if not isinstance(quality,list) or len(quality)>16:raise ValueError('Use at most 16 relevant quality assessments.')
    row['quality']=[]
    for q in quality:
        if not isinstance(q,dict) or set(q)!={'dimension','assessment','basis'}:raise ValueError('An assessment needs dimension, assessment and basis.')
        row['quality'].append({k:short(q[k],k,n,k=='basis') for k,n in [('dimension',100),('assessment',240),('basis',1600)]})
    refs=data.get('evidence',[])
    if not isinstance(refs,list) or len(refs)>16:raise ValueError('Use at most 16 evidence references.')
    for ref in refs:
        if not isinstance(ref,dict) or set(ref)!={'kind','target','label','physical'}:raise ValueError('Evidence needs kind, target, label and physical.')
        if ref['kind'] not in {'artifact','document','task','knowledge','evidence'} or type(ref['physical']) is not bool:raise ValueError('Use a supported, attributed evidence reference.')
        short(ref['target'],'Evidence target',2000);short(ref['label'],'Evidence label',240)
    if any(r['physical'] for r in refs) and not row['physical_content']:
        raise ValueError('Describe the physical content supported by physical evidence.')
    row['evidence']=deepcopy(refs)
    return row


class KnowledgeLibrary:
    def __init__(self,root):
        self.root=Path(root).resolve();self.directory=self.root/'knowledge/v3';self.path=self.directory/'library.sqlite3'

    @contextmanager
    def connect(self,write=False):
        if self.directory.resolve()!=self.directory:raise ValueError('Knowledge storage must not use symbolic links.')
        if self.path.is_symlink():raise ValueError('Knowledge database must not be a symbolic link.')
        if not write and not self.path.is_file():yield None;return
        if write:
            self.directory.mkdir(parents=True,exist_ok=True)
            db=sqlite3.connect(self.path,timeout=5)
            db.execute('PRAGMA journal_mode=WAL')
            db.executescript('''CREATE TABLE IF NOT EXISTS versions(id TEXT, version INTEGER, body TEXT NOT NULL, PRIMARY KEY(id,version));
                CREATE TABLE IF NOT EXISTS current(id TEXT PRIMARY KEY,version INTEGER NOT NULL,used_id TEXT);
                CREATE TABLE IF NOT EXISTS receipts(id TEXT PRIMARY KEY,signature TEXT NOT NULL,result TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS reviews(id TEXT,token TEXT,receipt TEXT PRIMARY KEY,body TEXT NOT NULL);''')
        else:db=sqlite3.connect('file:'+str(self.path)+'?mode=ro',uri=True,timeout=5)
        try:
            if write:db.execute('BEGIN IMMEDIATE')
            yield db
            if write:db.commit()
        except BaseException:
            if write:db.rollback()
            raise
        finally:db.close()

    def _get(self,db,identity,version=None):
        if db is None:raise FileNotFoundError('Knowledge record not found.')
        if version is None:
            v=db.execute('SELECT version FROM current WHERE id=?',(identity,)).fetchone()
            if not v:raise FileNotFoundError('Knowledge record not found.')
            version=v[0]
        row=db.execute('SELECT body FROM versions WHERE id=? AND version=?',(identity,version)).fetchone()
        if not row:raise FileNotFoundError('Knowledge version not found.')
        result=json.loads(row[0]);token=result.get('physical_token')
        review=db.execute('SELECT body FROM reviews WHERE id=? AND token=? ORDER BY rowid DESC LIMIT 1',(identity,token)).fetchone() if token else None
        for e in result['evidence']:
            if e.get('saved_path'):e['reuse_reference']={'kind':'evidence','target':e['saved_path'].removeprefix('evidence/'),'label':e['label'],'physical':e['physical']}
        result['physical_review']=json.loads(review[0]) if review else {'status':'pending' if token else 'not_applicable'}
        return result

    def get(self,identity,version=None):
        with self.connect() as db:
            result=self._get(db,identity,version)
            result['versions']=[r[0] for r in db.execute('SELECT version FROM versions WHERE id=? ORDER BY version',(identity,))]
            result['uses']=[]
            for row in db.execute('SELECT id FROM current WHERE used_id=? ORDER BY rowid DESC LIMIT 24',(identity,)):
                use=self._get(db,row[0])
                result['uses'].append({k:use[k] for k in ('id','version','title','origin','at','physical_review')}|
                    {'use_of':use['use_of']|{'decision':use['use_of']['decision'][:600]},'finding_excerpt':use['content'][:600]})
            return result

    def list(self):
        with self.connect() as db:
            if db is None:return []
            return [self._get(db,r[0]) for r in db.execute('SELECT id FROM current ORDER BY rowid DESC')]

    def search(self,query='',conditions=(),limit=5,include_retired=False,automatic=False,subject=''):
        if not isinstance(query,str) or len(query)>8000:raise ValueError('Search is limited to 8,000 characters.')
        if type(limit) is not int or not 1<=limit<=20:raise ValueError('Choose 1–20 search results.')
        if not isinstance(conditions,(list,tuple)) or len(conditions)>16 or any(not isinstance(c,dict) or set(c)!={'name','value'} or any(not isinstance(c[k],str) or len(c[k])>400 for k in ('name','value')) for c in conditions):
            raise ValueError('Search conditions need bounded name/value pairs.')
        context={c['name'].lower():c['value'].lower() for c in conditions}
        q=terms(query);found=[]
        for row in self.list():
            if row['state']=='retired' and not include_retired:continue
            if subject and subject.lower() not in row['subjects']:continue
            title=terms(row['title']);subjects=terms(' '.join(row['subjects']));body=terms(row['content']+' '+row['applies_when'])
            score=4*len(q&title)+3*len(q&subjects)+len(q&body)
            if q and not score:continue
            matched=[];missing=[];mismatched=[]
            for c in row['conditions']:
                if c['name'] not in context:missing.append(c['name'])
                elif c['value'].lower()!=context[c['name']]:mismatched.append(c['name'])
                else:matched.append(c['name'])
            if automatic and mismatched:continue
            row['match']={'matched':matched,'unknown':missing,'mismatched':mismatched}
            found.append((score,row))
        return [r for _,r in sorted(found,key=lambda pair:(-pair[0],pair[1]['id']))[:limit]]

    def _archive(self,data,name):
        sha=hashlib.sha256(data).hexdigest();base=self.directory/'evidence'/sha
        if base.resolve()!=base:raise ValueError('Knowledge evidence must not use symbolic links.')
        base.mkdir(parents=True,exist_ok=True);p=base/Path(name).name
        if p.is_symlink():raise ValueError('Evidence must not be a symbolic link.')
        if p.exists():
            if hashlib.sha256(p.read_bytes()).hexdigest()!=sha:raise ValueError('Saved evidence is damaged.')
        else:
            fd,temporary=tempfile.mkstemp(prefix='.capture-',dir=base)
            try:
                with os.fdopen(fd,'wb') as f:f.write(data);f.flush();os.fsync(f.fileno())
                os.replace(temporary,p)
            finally:Path(temporary).unlink(missing_ok=True)
        return {'sha256':sha,'bytes':len(data),'saved_path':str(p.relative_to(self.directory))}

    def capture(self,refs,state,project):
        result=[]
        for ref in refs:
            row=deepcopy(ref);kind=ref['kind'];target=ref['target']
            if kind=='knowledge':
                match=re.fullmatch(r'(K-[a-f0-9]{16})@([1-9][0-9]*)',target)
                if not match:raise ValueError('Pin knowledge evidence as ID@version.')
                value=self.get(match[1],int(match[2]));row['record_digest']=digest({k:v for k,v in value.items() if k not in {'physical_review','versions','uses'}})
            elif kind=='evidence':
                pieces=target.split('/',1)
                if len(pieces)!=2:raise ValueError('Pin evidence as hash/filename.')
                p=self.evidence_file(*pieces);row.update(sha256=pieces[0],bytes=p.stat().st_size,saved_path='evidence/'+target)
            elif kind=='task':
                job=next((j for j in (state or {}).get('jobs',[]) if j['id']==target),None)
                if not job:raise ValueError('Choose an execution task, never a private Guide job.')
                fields=('id','outcome_key','status','headline','summary','error','model','started_at','finished_at','usage','turn_usage','completion_result','outcome_scope_revision')
                row.update(self._archive(json.dumps({k:job[k] for k in fields if k in job},sort_keys=True).encode(),target+'.json'))
            else:
                if project is None:raise ValueError('File evidence requires its source project.')
                if kind=='document':
                    from .documents import resolve
                    doc,v=resolve(state,target);target=v['path'];expected=v['sha256'];row['target']=doc['id']+'@'+str(v['version'])
                else:expected=None
                p=safe_file(Path(project),target)
                if p.suffix.lower() not in ARTIFACT_EXTENSIONS|{'.log','.jsonl'}:raise ValueError('Unsupported knowledge evidence.')
                if 'webui/workspace' in target or 'readings' in Path(target).parts:raise ValueError('Private application records are not knowledge evidence.')
                if p.stat().st_size>32*1024*1024:raise ValueError('Select a bounded evidence file or smaller relevant excerpt (maximum 32 MB).')
                data=p.read_bytes()
                if expected and hashlib.sha256(data).hexdigest()!=expected:raise ValueError('Document evidence changed from its pinned version.')
                row.update(self._archive(data,p.name));row['original_path']=str(p.relative_to(project))
            result.append(row)
        return result

    def apply(self,kind,value,origin,receipt_id,*,state=None,project=None):
        if not isinstance(value,dict):raise ValueError('A knowledge action needs an object value.')
        signature=digest({'kind':kind,'value':value,'origin':origin})
        # Idempotent retries do not reread mutable original evidence.
        with self.connect() as db:
            old=db.execute('SELECT signature,result FROM receipts WHERE id=?',(receipt_id,)).fetchone() if db else None
        if old:
            if old[0]!=signature:raise ValueError('This knowledge submission ID was reused for different content.')
            return json.loads(old[1])
        data=deepcopy(value)
        used=None
        if kind=='knowledge_use':
            if type(data.get('record_version')) is not int or data['record_version']<1:raise ValueError('Pin the exact knowledge version used.')
            if set(data)!={'record_id','record_version','mode','decision','outcome','finding','physical_content','evidence'}:raise ValueError('Use only knowledge-use fields.')
            used=self.get(data['record_id'],data['record_version'])
            if data.get('mode') not in {'applied','adapted','not_used'} or data.get('outcome') not in {'helpful','neutral','harmful','unknown'}:
                raise ValueError('Describe the actual use mode and outcome; unknown is allowed.')
            short(data.get('decision'),'Decision affected',4000)
            use_of={k:data[k] for k in ('record_id','record_version','mode','decision','outcome')}
            data={'kind':'observation','title':('Use of '+used['title'])[:240],'content':short(data.get('finding'),'Actual finding',6000),
                'subjects':used['subjects'],'physical_content':data.get('physical_content',''),'evidence':data.get('evidence',[]),
                'conditions':[],'applies_when':'This recorded application; transfer remains to be judged.','exclusions':'','quality':[],'state':'active'}
            identity='K-'+digest(receipt_id)[:16];expected=0
        elif kind=='knowledge_update':
            identity=data.pop('id',None) or 'K-'+digest(receipt_id)[:16];expected=data.pop('expected_version',0)
            use_of=None
        else:raise ValueError('Unsupported knowledge action.')
        if not re.fullmatch(r'K-[a-f0-9]{16}',identity) or type(expected) is not int or expected<0:raise ValueError('Use a knowledge ID and exact nonnegative version.')
        body=normalize(data);body['evidence']=self.capture(body['evidence'],state,project)
        if body['physical_content']:
            physical=digest({k:body[k] for k in ('physical_content','applies_when','conditions','exclusions')}|{
                'evidence':[{k:e.get(k) for k in ('sha256','record_digest','label')} for e in body['evidence'] if e['physical']]})
        else:physical=None
        with self.connect(True) as db:
            old=db.execute('SELECT signature,result FROM receipts WHERE id=?',(receipt_id,)).fetchone()
            if old:
                if old[0]!=signature:raise ValueError('Knowledge submission conflict.')
                return json.loads(old[1])
            latest=db.execute('SELECT version FROM current WHERE id=?',(identity,)).fetchone()
            if (latest[0] if latest else 0)!=expected:raise ValueError('Knowledge changed; read the current version before revising it.')
            prior=self._get(db,identity) if latest else None
            if used is None and prior and prior.get('use_of'):use_of=prior['use_of']
            record={**body,'format':FORMAT,'id':identity,'version':expected+1,'origin':deepcopy(prior['origin'] if prior else origin),
                'updated_by':deepcopy(origin),'at':now(),'physical_token':physical,'use_of':use_of}
            db.execute('INSERT INTO versions VALUES(?,?,?)',(identity,expected+1,json.dumps(record,allow_nan=False)))
            db.execute('INSERT OR REPLACE INTO current VALUES(?,?,?)',(identity,expected+1,(use_of or {}).get('record_id')))
            receipt={'id':identity,'version':expected+1,'kind':kind,'status':'saved'}
            db.execute('INSERT INTO receipts VALUES(?,?,?)',(receipt_id,signature,json.dumps(receipt)))
            return receipt

    def review(self,identity,data):
        if set(data)!={'request_id','expected_version','expected_physical_token','status','comment'}:raise ValueError('Review only the exact physical content.')
        if type(data.get('expected_version')) is not int or data['expected_version']<1:raise ValueError('Review an exact record version.')
        if data['status'] not in {'confirmed','needs_correction'}:raise ValueError('Choose confirmed or needs_correction for physical content.')
        comment=short(data.get('comment'),'Physical content review',4000)
        signature=digest({'id':identity,**data});receipt_id='human-review:'+short(data['request_id'],'Review submission',120)
        with self.connect(True) as db:
            previous=db.execute('SELECT signature,result FROM receipts WHERE id=?',(receipt_id,)).fetchone()
            if previous:
                if previous[0]!=signature:raise ValueError('Review submission ID conflict.')
                return json.loads(previous[1])
            record=self._get(db,identity)
            if not record['physical_token']:raise ValueError('Human review is limited to physical knowledge content.')
            if data['expected_version']!=record['version'] or data['expected_physical_token']!=record['physical_token']:
                raise ValueError('The physical content changed; reopen the current record before review.')
            review={'status':data['status'],'comment':comment,'reviewer':'Human','at':now(),'reviewed_version':record['version'],
                'physical_token':record['physical_token'],'scope':'Physical memory, evidence/observations, case or lesson content only; no approval of judgment, retrieval or use.'}
            db.execute('INSERT INTO reviews VALUES(?,?,?,?)',(identity,record['physical_token'],receipt_id,json.dumps(review)))
            db.execute('INSERT INTO receipts VALUES(?,?,?)',(receipt_id,signature,json.dumps(review)))
            return review

    def evidence_file(self,sha,name):
        if not re.fullmatch('[a-f0-9]{64}',sha) or Path(name).name!=name:raise ValueError('Invalid evidence identity.')
        p=safe_file(self.directory,'evidence/'+sha+'/'+name)
        if hashlib.sha256(p.read_bytes()).hexdigest()!=sha:raise ValueError('Preserved evidence is damaged.')
        return p


def environment():
    import sys
    return [{'name':'app_version','value':'3'},{'name':'platform','value':sys.platform}]


def selection(root,state,job):
    if job.get('channel')=='guide':return []
    row=state.get('outcomes',{}).get(job.get('outcome_key'),{})
    query=' '.join(str(x or '') for x in (job.get('prompt'),row.get('title'),row.get('purpose')))
    results=KnowledgeLibrary(root).search(query,environment(),limit=3,automatic=True)
    chosen=[];size=0
    for r in results:
        r={k:v for k,v in r.items() if k not in {'origin','updated_by'}}
        r['evidence']=[{k:v for k,v in e.items() if k not in {'original_path'}} for e in r['evidence']]
        cost=len(json.dumps(r,ensure_ascii=False))
        if size+cost>12000:continue
        chosen.append(r);size+=cost
    return chosen
