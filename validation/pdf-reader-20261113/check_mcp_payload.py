from pathlib import Path
from unittest.mock import patch
from datetime import datetime,timezone
import base64,hashlib,json,sys
ROOT=Path('/home/yucblob/src/fab_sync_v3');sys.path.insert(0,str(ROOT/'src'))
from fab_sync import url_reader
from fab_sync.public_web import PublicReader,Response
from fab_sync.capability_mcp import web_tool
HERE=Path(__file__).parent
meta=json.loads((HERE/'reader-result.json').read_text());URL=meta['source_url'];data=(HERE/'source.pdf').read_bytes()
class Source(PublicReader):
 def fetch(self,url,method='GET',**kwargs):
  assert url==URL and method=='GET'
  self.visits.append({'url':url,'status':200,'method':method,'bytes':len(data)})
  return Response(url,200,{'content-type':'application/pdf'},data)
original=url_reader.open_url
with patch('fab_sync.url_reader.open_url',side_effect=lambda arguments,**kw:original(arguments,reader_factory=Source,**kw)):
 result=web_tool().handler({'url':URL,'pages':[3,6],'retain':False})
assert result.structured['pages_inspected']==[3,6]
assert len(result.content)==2 and all(i['type']=='image' for i in result.content)
assert not any('image_base64' in v for v in result.structured['visuals'])
for image,expected in zip(result.content,meta['visuals']):
 assert hashlib.sha256(base64.b64decode(image['data'])).hexdigest()==expected['sha256']
summary={'verified_at':datetime.now(timezone.utc).isoformat(),'mcp_image_blocks':len(result.content),'pages':[3,6],'image_hashes_match_rendered_pages':True,'source_sha256':meta['source_sha256'],'model_turns_started':0,'external_requests':0}
(HERE/'mcp-payload-verification.json').write_text(json.dumps(summary,indent=2)+'\n')
print(json.dumps(summary))
