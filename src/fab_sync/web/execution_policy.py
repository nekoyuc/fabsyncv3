"""Standing, project-scoped delegation guidance outside owners' writable roots."""
import hashlib
import os
from pathlib import Path
import tempfile

ROOT_MARKERS=['.git','.fabsync-project.json']
START='<!-- fabsync-owner-execution-policy:start -->'
END='<!-- fabsync-owner-execution-policy:end -->'
BODY = """# Owner execution autonomy

Choose methods, local workflow, tools and delegation to achieve the assigned result.
Use native subagents when useful; no fixed team, department or headcount is required.
Give delegated work explicit results and separate output paths, supervise and integrate it.
Working files do not need a report, readable rewrite or shared metadata by default.
Prepare readable materials for published client results and requested explanations.

Preserve the agreed scope, explicit client limits and the same cumulative effort account.
Internal allocations can be revised by the orchestrator without client funding approval.
Turn watchdogs are technical recovery points. Return for meaningful checkpoints or dependencies.
Subagents share the owner's sandbox and approved capabilities; they do not create new authority.
Write only in the assigned directory. Do not edit app records or other owners' outputs.
Stage 1 supports digital work; purchasing, physical operations and external commitments
require separate delegation and supported capabilities.
"""


def ensure(project):
    """Preserve custom guidance, update only our marked block, reject symlinks."""
    project=Path(project).resolve()
    directory=project
    for part in ('artifacts','outcomes'):
        directory=directory/part
        if directory.is_symlink():raise ValueError('The owner policy directory must not be a symbolic link.')
        directory.mkdir(exist_ok=True)
    path=directory/'AGENTS.md'
    if path.is_symlink():raise ValueError('Owner execution guidance must not be a symbolic link.')
    old=path.read_text(encoding='utf-8') if path.exists() else ''
    if (START in old)!=(END in old) or old.count(START)>1 or old.count(END)>1:
        raise ValueError('The managed owner execution guidance block is damaged; preserve and repair its markers.')
    block=START+'\n'+BODY+END
    if START in old:
        before,rest=old.split(START,1);_,after=rest.split(END,1)
        body=before+block+after
    else:body=old.rstrip()+('\n\n' if old.strip() else '')+block+'\n'
    if body!=old:
        fd,name=tempfile.mkstemp(prefix='.owner-policy-',dir=directory)
        try:
            with os.fdopen(fd,'w',encoding='utf-8') as f:f.write(body)
            os.chmod(name,0o644);os.replace(name,path)
        finally:Path(name).unlink(missing_ok=True)
    return {'path':str(path),'sha256':hashlib.sha256(body.encode()).hexdigest()}
