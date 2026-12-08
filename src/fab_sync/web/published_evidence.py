"""Preserve only evidence selected for a published client result."""
from pathlib import Path
import os
import shutil
import tempfile

from .workspace import safe_file
from .documents import file_sha256


def archive_path(ref):
    return str(Path('artifacts/webui/published')/ref['sha256']/Path(ref['file_path']).name)


def preserve(project, ref):
    source=safe_file(project,ref['file_path'])
    relative=archive_path(ref)
    directory=Path(project)
    for part in Path(relative).parts[:-1]:
        directory=directory/part
        if directory.is_symlink():raise ValueError('Published evidence storage cannot be a symbolic link.')
        directory.mkdir(exist_ok=True)
    destination=directory/Path(relative).name
    if destination.exists():
        if file_sha256(safe_file(project,relative))!=ref['sha256']:
            raise ValueError('Published evidence storage is damaged; refusing to overwrite it.')
        return
    fd,name=tempfile.mkstemp(prefix='.capture-',dir=directory)
    try:
        with os.fdopen(fd,'wb') as output, source.open('rb') as stream:
            shutil.copyfileobj(stream,output)
            output.flush();os.fsync(output.fileno())
        if file_sha256(Path(name))!=ref['sha256']:
            raise ValueError('Selected evidence changed during publication; capture it again.')
        os.replace(name,destination)
    finally:Path(name).unlink(missing_ok=True)
