#!/usr/bin/env python3
"""Install FabSync's pinned, private Bambu editing runtime; no GUI/profile changes."""
from pathlib import Path
import json
import shutil
import subprocess
import sys
import tempfile
import urllib.request

APP=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(APP/'src'))
from fab_sync.bambu_mcp import sha256
from fab_sync.bambu_runtime import versioned_path
from fab_sync.project_registry import read_json, write_json

COMMIT='13a138a20ec3f449471f23d5d5bab99a0d31306d'
VERSION='02.08.04.57'
URL='https://github.com/bambulab/BambuStudio/releases/download/v02.08.04.57/BambuStudio_ubu22-v02.08.04.57-20260922164607.AppImage'
DIGEST='a98691304ef97cf6ca1b0a419c1031cb42df62d1f2ae784522f5addb35ecd533'
BINARY_DIGEST='5af01246958887448a3606792e4b328edd53a0726b637e40ec19cf13f0058f70'


def install_studio(studio):
    destination=studio/versioned_path(VERSION)
    source={'url':URL,'sha256':DIGEST,'studio_version':VERSION,'mcp_commit':COMMIT}
    former=studio/'squashfs-root'
    if not (destination/'AppRun').is_file():
        if destination.exists():
            raise RuntimeError('The versioned runtime directory is incomplete.')
        destination.parent.mkdir(parents=True,exist_ok=True)
        if former.is_dir() and not former.is_symlink() and read_json(studio/'source.json')==source:
            if sha256(former/'bin/bambu-studio')!=BINARY_DIGEST:
                raise RuntimeError('The existing Bambu Studio executable differs from the pinned binary.')
            former.rename(destination)
            try:former.symlink_to(versioned_path(VERSION),target_is_directory=True)
            except OSError:
                destination.rename(former)
                raise
        else:
            if shutil.disk_usage(studio).free<2*1024**3:
                raise RuntimeError('Bambu installation requires 2 GiB of available working space.')
            with tempfile.TemporaryDirectory(prefix='.install-',dir=destination.parent) as scratch:
                staging=Path(scratch)
                image=staging/'studio.AppImage'
                with urllib.request.urlopen(URL,timeout=30) as response,image.open('wb') as output:
                    size=0
                    while chunk:=response.read(1024*1024):
                        size+=len(chunk)
                        if size>300*1024*1024:raise RuntimeError('Unexpected Bambu runtime download size.')
                        output.write(chunk)
                if sha256(image)!=DIGEST:raise RuntimeError('Official Bambu Studio asset checksum mismatch.')
                image.chmod(0o755)
                with (destination.parent/'extraction.log').open('w') as log:
                    subprocess.run([str(image),'--appimage-extract'],cwd=staging,stdout=log,check=True,timeout=120)
                extracted=staging/'squashfs-root'
                if not (extracted/'AppRun').is_file() or not (extracted/'bin/bambu-studio').is_file():
                    raise RuntimeError('Studio extraction did not return the expected runtime.')
                if sha256(extracted/'bin/bambu-studio')!=BINARY_DIGEST:
                    raise RuntimeError('Extracted Studio executable checksum mismatch.')
                extracted.rename(destination)
    if destination.is_symlink():
        raise RuntimeError('Expected a real versioned Bambu Studio extract directory.')
    registry=studio/'runtimes.json'
    data=read_json(registry,{'schema':1,'default_version':VERSION,'versions':{}})
    if data.get('schema')!=1:
        raise ValueError('Unsupported Bambu Studio runtime registry.')
    digest=sha256(destination/'bin/bambu-studio')
    if digest!=BINARY_DIGEST:
        raise RuntimeError(f'Bambu Studio {VERSION} differs from the pinned executable.')
    registered=data['versions'].get(VERSION)
    if registered and registered['binary_sha256']!=digest:
        raise RuntimeError(f'Bambu Studio {VERSION} differs from the registered executable.')
    previous=data['default_version']
    if previous!=VERSION:
        data['versions'][previous]['role']='replay'
    data['default_version']=VERSION
    data['versions'][VERSION]={'role':'editing','binary_sha256':digest}
    write_json(destination.parent/'source.json',source)
    write_json(registry,data)
    if not former.exists() and not former.is_symlink():
        former.symlink_to(versioned_path(VERSION),target_is_directory=True)


def main():
    repository=APP/'runtime/bambustudio-mcp';studio=APP/'runtime/bambustudio'
    if not repository.exists():
        repository.parent.mkdir(parents=True,exist_ok=True)
        subprocess.run(['git','clone','https://github.com/subhashdasyam/bambustudio-mcp.git',str(repository)],check=True)
        subprocess.run(['git','-C',str(repository),'checkout','--detach',COMMIT],check=True)
    actual=subprocess.check_output(['git','-C',str(repository),'rev-parse','HEAD'],text=True).strip()
    if actual!=COMMIT:raise RuntimeError('Existing Bambu MCP source has another revision. Preserve it and install the pinned revision separately.')
    uv=shutil.which('uv') or str(Path.home()/'.local/bin/uv')
    subprocess.run([uv,'sync','--python','/usr/bin/python3','--frozen','--no-dev',
                    '--cache-dir',str(APP/'runtime/bambustudio-uv-cache')],cwd=repository,check=True)
    install_studio(studio)
    from fab_sync.bambu_launcher import command
    with tempfile.TemporaryDirectory(prefix='fabsync-bambu-setup-') as root:
        request={'jsonrpc':'2.0','id':1,'method':'tools/call','params':{'name':'get_environment','arguments':{}}}
        result=subprocess.run(command(root),input=json.dumps(request)+'\n',capture_output=True,text=True,timeout=30,check=True)
        reply=json.loads(result.stdout)
        if reply['result'].get('isError'):raise RuntimeError(reply['result']['content'])
        report=reply['result']['structuredContent']
        assert report['compatible'] and report['version']==VERSION
        print(json.dumps({'ready':True,'version':report['version'],'editing_engine_commit':COMMIT,'binary_sha256':report['binary_sha256']},indent=2))


if __name__=='__main__':main()
