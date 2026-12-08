"""Self-contained modeling in a networkless sandbox, with verified output copy."""
from pathlib import Path
import os
import shutil
import struct
import subprocess
import tempfile

from .capability_sandbox import sandbox_command, kill_worker
from .services.modeling import _background_script
from .tools.modeling import _safe_model_name
from .tools.common import required_string
from . import capability_artifacts

MAX_FILE=16*1024*1024


def blender_runtime():
    # The real executable is used, avoiding the Snap launcher inside a new PID
    # namespace. Its runtime is mounted read-only, without the user's profile.
    for path in (Path('/snap/blender/current/blender'),Path('/opt/blender/blender')):
        if path.is_file():return path.resolve()
    found=shutil.which('blender')
    if found and Path(found).resolve()!=Path('/usr/bin/snap'):
        return Path(found).resolve()
    raise RuntimeError('An isolated headless Blender runtime is unavailable.')


def create_model(arguments,*,output_root,timeout=180):
    if not isinstance(arguments,dict) or set(arguments)-{'model_name','description','python_code'}:
        raise ValueError('create_model accepts only model_name, description and python_code.')
    name=_safe_model_name(required_string(arguments,'model_name'))
    description=required_string(arguments,'description')
    code=required_string(arguments,'python_code')
    if len(code)>100000 or len(description)>12000:raise ValueError('Model input exceeds the supported size.')
    root=Path(output_root).resolve(strict=True)
    executable=blender_runtime()
    with tempfile.TemporaryDirectory(prefix='fabsync-blender-worker-') as temporary:
        work=Path(temporary)
        script=work/'model.py';script.write_text(_background_script(code,Path('/work/model.stl')))
        command=sandbox_command(['/opt/blender/'+executable.name,'--background','--factory-startup','--threads','4','--python-exit-code','1','--python','/work/model.py'],
            [(executable.parent,'/opt/blender')],output=work)
        with tempfile.TemporaryFile() as log:
            process=subprocess.Popen(command,stdout=log,stderr=log,env={'PATH':'/usr/bin:/bin'},
                start_new_session=True)
            try:process.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                kill_worker(process);raise RuntimeError('Isolated Blender reached its time limit; no model was delivered.') from None
            finally:kill_worker(process)
            if process.returncode:
                log.seek(0,os.SEEK_END);size=log.tell();log.seek(max(0,size-3000))
                raise RuntimeError(f'Isolated Blender failed (exit {process.returncode}): '+log.read().decode('utf8','replace'))
        path=work/'model.stl'
        if path.is_symlink() or not path.is_file() or not 84<path.stat().st_size<=MAX_FILE:
            raise ValueError('Blender did not produce a bounded regular STL file.')
        with path.open('rb') as stream:
            header=stream.read(84);triangles=struct.unpack('<I',header[80:84])[0]
            if triangles<1 or path.stat().st_size!=84+triangles*50:
                raise ValueError('Blender output is not a complete binary STL.')
            data=header+stream.read(MAX_FILE)
        with capability_artifacts.directory(root,'blender') as (folder,descriptor):
            target=folder/(name+'.stl')
            capability_artifacts.write(descriptor,name+'.stl',data)
    return {'status':'completed','execution_mode':'local','external_effect':False,'mode':'background',
        'description':description,'model_path':str(target),'format':'STL','file_bytes':len(data),
        'triangle_count':triangles,'isolation':'Temporary filesystem; no project/home mounts or network access.',
        'limits':'Digital mesh export only; no manifold, manufacturing or physical validation is implied.'}
