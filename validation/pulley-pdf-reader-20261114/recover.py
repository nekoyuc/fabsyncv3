from pathlib import Path
from urllib.parse import quote
from urllib.request import Request, urlopen
import hashlib
import json

HERE = Path(__file__).parent
BASE = 'http://127.0.0.1:8767'
PROJECT = BASE + '/api/projects/auto-photo-booth-9'
metadata = json.loads((HERE/'reader-result.json').read_text())
with urlopen(BASE+'/api/bootstrap', timeout=15) as response:
    token = json.load(response)['token']

def post(url, body, content_type='application/json', extra=None):
    headers = {'Content-Type': content_type, 'X-FabSync-Token': token, 'Origin': BASE}
    headers.update(extra or {})
    with urlopen(Request(url, data=body, headers=headers, method='POST'), timeout=60) as response:
        return json.load(response)

uploads = []
for kind, path in [('pdf', metadata['original_path']), ('page-1', metadata['visuals'][0]['image_path'])]:
    path = Path(path)
    details = {'operation': 'upload',
               'request_id': 'pulley-reader-4bdcada2-cbed25ed-'+kind,
               'filename': 'pulley-drawing.'+('pdf' if kind=='pdf' else 'png'),
               'title': 'Pulley drawing '+('source PDF' if kind=='pdf' else 'page 1'),
               'summary': 'Recovered by the repaired public reader from '+metadata['source_url'],
               'evidence_source': 'external', 'external_kind': 'file_transfer'}
    result = post(PROJECT+'/documents/upload', path.read_bytes(), 'application/octet-stream',
                  {'X-FabSync-Upload': quote(json.dumps(details), safe='')})
    uploads.append({'kind': kind, 'reference': result['reference']['target'],
                    'sha256': hashlib.sha256(path.read_bytes()).hexdigest()})

intake = {'submission_id': 'pulley-reader-recovery-4bdcada2-cbed25ed-v1',
          'message': 'Reader repair for workshop request 4bdcada2d4b844ed (Pulley drawing page): '
              'the HTTPS connection inherited HTTP default port 80, causing Host: download.lulzbot.com:443 '
              'and a redirect back to the same URL. Setting its HTTPS default to 443 fixes retrieval. '
              'The exact 255808-byte PDF now returns HTTP 200 in one fetch; the actual MCP tool renders page 1 '
              'and returns its image. All 26 transport and isolated PDF tests pass. The active reader started '
              'after this repair, so no restart is needed.\n\n'
              'The attached source PDF and rendered page include the full variant table and drawing. '
              'Have physical-booth inspect the 40T row and drawing association, retire the obsolete screenshot '
              'dependency, and tell the workshop the manual copy is no longer needed.\n\n'
              'Source: '+metadata['source_url']+'\nSHA-256: '+metadata['source_sha256'],
          'attachments': [item['reference'] for item in uploads]}
(HERE/'recovery-intake.json').write_text(json.dumps(intake, indent=2)+'\n')
receipt = post(PROJECT+'/intake/messages', json.dumps(intake).encode())
(HERE/'recovery-receipt.json').write_text(json.dumps({'uploads': uploads, 'receipt': receipt}, indent=2)+'\n')
print(json.dumps({'uploads': uploads, 'receipt': receipt}))
