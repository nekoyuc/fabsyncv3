from pathlib import Path
import sys,json,hashlib,time,traceback
ROOT=Path('/home/yucblob/src/fab_sync_v3');sys.path.insert(0,str(ROOT/'src'))
from fab_sync.public_web import PublicReader,Response,validate_url
from fab_sync.url_reader import open_url
HERE=Path(__file__).parent
URL='https://assets.ctfassets.net/oxcgtdo88e20/3YVmVieE6VXndvjEMdFXZ8/f5b18e124bc06b094c1b2aa170e210d4/DE_2019_robolink_Datenblatt_Motorencoder_RL-D-106_neu.pdf'
pdf=HERE/'source.pdf'
if not pdf.exists():
 r=PublicReader(timeout=40).fetch(URL)
 assert r.status==200 and r.body.startswith(b'%PDF-'),r.status
 pdf.write_bytes(r.body)
data=pdf.read_bytes()
print(json.dumps({'source_bytes':len(data),'source_sha256':hashlib.sha256(data).hexdigest()}),flush=True)
class CachedSource(PublicReader):
 def fetch(self,url,method='GET',**kwargs):
  assert validate_url(url)[0]==URL and method=='GET'
  self.visits.append({'url':URL,'status':200,'method':'GET','bytes':len(data),'sha256':hashlib.sha256(data).hexdigest()})
  return Response(URL,200,{'content-type':'application/pdf'},data)
t=time.monotonic()
try:
 result=open_url({'url':URL,'pages':[3,6]},output_root=HERE,reader_factory=CachedSource)
 small={k:v for k,v in result.items() if k not in ('visuals','text','screenshot_base64')}
 small['text_chars']=len(result.get('text',''));small['visuals']=[{k:v for k,v in image.items() if k!='image_base64'} for image in result.get('visuals',[])]
 small['elapsed_seconds']=round(time.monotonic()-t,3)
 (HERE/'reader-result.json').write_text(json.dumps(small,indent=2)+'\n')
 print(json.dumps(small),flush=True)
except Exception as error:
 result={'error':str(error),'type':type(error).__name__,'elapsed_seconds':round(time.monotonic()-t,3),'traceback':traceback.format_exc()}
 (HERE/'reader-error.json').write_text(json.dumps(result,indent=2)+'\n')
 print(json.dumps(result),flush=True)
 raise
