"""Create owner-local artifacts using directory descriptors, without symlink races."""
from contextlib import contextmanager
from pathlib import Path
import os
import uuid


@contextmanager
def directory(output_root,category):
    root=Path(output_root).resolve(strict=True)
    flags=os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW
    root_fd=os.open(root,flags);category_fd=folder_fd=None
    try:
        try:os.mkdir(category,mode=0o755,dir_fd=root_fd)
        except FileExistsError:pass
        category_fd=os.open(category,flags,dir_fd=root_fd)
        identity=uuid.uuid4().hex
        os.mkdir(identity,mode=0o755,dir_fd=category_fd)
        folder_fd=os.open(identity,flags,dir_fd=category_fd)
        yield root/category/identity,folder_fd
    finally:
        for descriptor in (folder_fd,category_fd,root_fd):
            if descriptor is not None:os.close(descriptor)


def write(descriptor,name,data):
    if '/' in name or name in {'.','..'}:raise ValueError('Invalid artifact name.')
    fd=os.open(name,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o644,dir_fd=descriptor)
    with os.fdopen(fd,'wb') as stream:stream.write(data)
