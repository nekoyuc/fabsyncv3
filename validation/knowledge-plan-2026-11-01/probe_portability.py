"""Verify qualified-source checking without adding historical execution projects."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
ROOT=Path(__file__).resolve().parents[2]
with tempfile.TemporaryDirectory(prefix='fabsync-knowledge-plan-') as td:
    root=Path(td)
    shutil.copytree(ROOT/'knowledge',root/'knowledge')
    lesson=root/'knowledge/lessons/FS-L-DL-001.json'
    value=json.loads(lesson.read_text())
    catalog=json.loads((root/'knowledge/source-catalog.json').read_text())['sources']
    wrong=next(e['project_id'] for e in catalog if e['slug']=='magsafe-bonsai')
    value['source_references'][0]['project_id']=wrong
    lesson.write_text(json.dumps(value))
    result=subprocess.run([sys.executable,str(root/'knowledge/validate.py'),'--output',str(root/'report.json')],
        cwd=root,env={**os.environ,'PYTHONPATH':str(ROOT/'src')},capture_output=True,text=True)
    report=json.loads((root/'report.json').read_text())
    ok=result.returncode==1 and any('unknown qualified source' in e for e in report['errors'])
    output={'passed':ok,'scope':'An isolated copy; provenance uses the source catalog, with no executable project import.',
        'validator_exit':result.returncode,'errors':report['errors']}
    Path(__file__).with_name('portability-probe.json').write_text(json.dumps(output,indent=2)+'\n')
    print(json.dumps(output))
    raise SystemExit(not ok)
