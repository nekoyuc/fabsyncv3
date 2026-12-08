"""Bounded Booth 9 request projection; does not mutate workflow state."""
import hashlib
import json
from pathlib import Path

SLUG = "auto-photo-booth-9"
PROJECT = "312ed434-0f8f-466b-9e3b-4bf2b9b77618"
THREADS = ["01a1a082-4f4f-7db0-8b3e-100179daa44a", "01a19dcf-9d5d-73c2-a717-947c9415202e"]
COORDINATOR = "01a19d88-3a9b-7191-99b2-f0205eb5d247"

def project(s, read_ref, recipients):
 THREADS = recipients
 messages=[]
 for p in s.get('coordination_plan',{}).get('prerequisites',[]):
  if not any(t in p.get('owner','') for t in THREADS) or p.get('owner_type')!='external':continue
  recipient=next(t for t in THREADS if t in p.get('owner',''))
  key=p.get('key')
  if not isinstance(key,str) or not key:raise ValueError('Directed prerequisite lacks stable key')
  message={'id':'prerequisite:'+key,'source':'project_coordination_plan','sender_session':COORDINATOR,
   'recipient':recipient,'title':p.get('title'),'source_status':p.get('status'),
   'action':p.get('action'),'completion':p.get('completion'),'when':p.get('when'),
   'documents':[],'reference_errors':[]}
  if p.get('status')!='resolved':
   refs=[r for r in p.get('references',[]) if r.get('kind')=='artifact']
   if len(refs)>8:raise ValueError('Too many references for one operator message')
   for ref in refs:
    name=ref.get('target','');parts=Path(name).parts
    allowed=(name.startswith('artifacts/coordination/') or name.startswith('artifacts/outcomes/capture-control/') or name.startswith('artifacts/outcomes/image-delivery/'))
    if not allowed or any(x.startswith('.') or x=='..' for x in parts) or Path(name).suffix not in {'.md','.json','.txt'}:
     message['reference_errors'].append({'path':name,'error':'Not an allowed text handoff; no download attempted'});continue
    meta=s.get('artifact_metadata',{}).get(name,{})
    try:
     body=read_ref(name)
     text=body.decode('utf-8')
     message['documents'].append({'path':name,'file_key':meta.get('file_key'),
      'artifact_revision':meta.get('revision'),'sha256':hashlib.sha256(body).hexdigest(),'text':text})
    except (FileNotFoundError, UnicodeError, ValueError) as e:message['reference_errors'].append({'path':name,'error':'Unavailable or invalid text handoff'})
  messages.append(message)
 for c in s.get('chats',{}).get('orchestrator',[]):
  if c.get('role')!='assistant':continue
  recipient=next((t for t in THREADS if c.get('recipient') in {t,'macOS operator '+t}),None)
  if recipient is None:continue
  messages.append({'id':'chat:'+c['id'],'source':'directed_orchestrator_chat','sender_session':COORDINATOR,
   'recipient':recipient,'title':c.get('headline'),'source_status':'open','action':c.get('text'),
   'documents':[],'reference_errors':[]})
 if len(messages)>100:raise ValueError('Too many directed messages')
 for m in messages:
  m['revision']=hashlib.sha256(json.dumps(m,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest()

 return messages

def bounded(value, cap):
    raw = json.dumps(value, ensure_ascii=False, allow_nan=False).encode()
    if len(raw) > cap:
        raise ValueError("Booth 9 response exceeds bound")
    return raw

def response(workspace, slug, query):
    from .workspace import safe_file
    if slug != SLUG:
        raise FileNotFoundError("Booth 9 feed not found")
    location = workspace.location(slug)
    marker = json.loads((location / ".fabsync-project.json").read_text())
    if (marker.get("project_id"), marker.get("name"), marker.get("app_version")) != (PROJECT, SLUG, 3):
        raise PermissionError("Project identity mismatch")
    recipients = query.get("recipient", THREADS)
    if not recipients or len(recipients) != len(set(recipients)) or not set(recipients) <= set(THREADS):
        raise ValueError("Invalid recipients")
    if set(query) - {"recipient", "id", "revision"} or any(len(query[k]) != 1 for k in {"id", "revision"} & set(query)):
        raise ValueError("Invalid query")
    s = workspace.snapshot(slug)
    if (s.get("slug"), s.get("app_version"), s.get("orchestrator_session_id")) != (SLUG, 3, COORDINATOR):
        raise PermissionError("Coordinator identity mismatch")
    def read_ref(name):
        with safe_file(location, name).open("rb") as stream:
            body = stream.read(131073)
        if len(body) > 131072:
            raise ValueError("Reference exceeds bound")
        return body
    messages = project(s, read_ref, recipients)
    if len({m["id"] for m in messages}) != len(messages):
        raise ValueError("Duplicate request identity")
    if "id" in query or "revision" in query:
        if not {"id", "revision"} <= set(query):
            raise ValueError("ID and revision required")
        for m in messages:
            if [m["id"]] == query["id"] and [m["revision"]] == query["revision"]:
                return bounded(m, 2000000)
        raise FileNotFoundError("Request revision no longer current")
    return bounded({"project_id": PROJECT, "operator_threads": recipients, "complete": True,
        "project_status": s.get("project_status", {}).get("state"),
        "messages": [{k:m[k] for k in ("id","revision","recipient","source_status")} for m in messages]}, 65536)
