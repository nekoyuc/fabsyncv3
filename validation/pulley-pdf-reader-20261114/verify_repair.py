from datetime import datetime, timezone
from pathlib import Path
import base64
import hashlib
import json
import sys
import time

ROOT = Path('/home/yucblob/src/fab_sync_v3')
sys.path.insert(0, str(ROOT / 'src'))
from fab_sync.capability_mcp import web_tool

HERE = Path(__file__).parent
URL = 'https://download.lulzbot.com/AO-101/hardware/mechanical/spec_sheets/A_6Z51M036DF0605.PDF'
started = time.monotonic()
result = web_tool(HERE).handler({'url': URL, 'pages': [1]})
metadata = result.structured
assert metadata['http_status'] == 200, metadata
assert metadata['kind'] == 'pdf', metadata
assert metadata['pages_inspected'] == [1], metadata
assert len(result.content) == 1 and result.content[0]['type'] == 'image'
image = base64.b64decode(result.content[0]['data'], validate=True)
assert image.startswith(b'\x89PNG\r\n\x1a\n')
assert hashlib.sha256(image).hexdigest() == metadata['visuals'][0]['sha256']
assert metadata['source_sha256'] == 'cbed25edf8d755fbbd273e38fe7ad7284a116b58c3e5932013fcda342977a42e'
metadata.update(verified_at=datetime.now(timezone.utc).isoformat(),
                mcp_image_blocks=len(result.content),
                seconds=round(time.monotonic()-started, 3))
(HERE/'reader-result.json').write_text(json.dumps(metadata, indent=2)+'\n')
print(json.dumps({k: metadata.get(k) for k in (
    'status', 'http_status', 'kind', 'pages_inspected', 'visuals',
    'fetches', 'source_bytes', 'source_sha256', 'mcp_image_blocks', 'seconds')}))
