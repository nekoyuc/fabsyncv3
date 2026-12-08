"""Linux workers with disposable filesystems, processes and no network devices.

Only trusted runtime files are mounted. Web workers exchange bounded HTTP reads
over their parent's stdio; no project directory or host network is available.
"""
from pathlib import Path
import os
import shutil
import signal
import subprocess


class SandboxUnavailable(RuntimeError):
    pass


def sandbox_command(command, mounts=(), *, output=None, profile=None):
    if profile not in {None, 'blender', 'bambu'}:
        raise ValueError('Unknown worker resource profile.')
    if os.name != 'posix' or not Path('/proc').is_dir() or not shutil.which('bwrap'):
        raise SandboxUnavailable('Isolated capabilities require Linux bubblewrap; no unsandboxed fallback is permitted.')
    args=[shutil.which('bwrap'),'--unshare-all','--die-with-parent','--new-session',
          '--cap-drop','ALL','--clearenv']
    for name in ('/usr','/lib','/lib64'):
        if Path(name).exists():args += ['--ro-bind',name,name]
    args += ['--symlink','usr/bin','/bin','--proc','/proc','--dev','/dev',
             '--tmpfs','/tmp','--dir','/home','--dir','/work',
             '--setenv','HOME','/tmp','--setenv','PATH','/usr/bin:/bin',
             '--setenv','LANG','C.UTF-8','--setenv','XDG_CACHE_HOME','/tmp/cache',
             '--chdir','/work']
    for source,target in mounts:
        source=Path(source).resolve(strict=True)
        args += ['--ro-bind',str(source),str(target)]
    if profile in {'blender','bambu'}:
        for name in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','BLIS_NUM_THREADS'):
            args += ['--setenv',name,'4']
    if output is not None:
        args += ['--bind',str(Path(output).resolve(strict=True)),'/work']
    # Apply limits after exec, inside the worker. A preexec_fn in the broker's
    # threaded process could deadlock after fork. Blender's CPU dispatcher needs
    # a large startup memfd; copied-out artifacts retain smaller separate limits.
    limits=('import os,resource,sys; '
        'resource.setrlimit(resource.RLIMIT_CORE,(0,0)); '
        'resource.setrlimit(resource.RLIMIT_FSIZE,(536870912,536870912)); '
        'resource.setrlimit(resource.RLIMIT_CPU,(180,180)); ')
    if profile in {'blender','bambu'}:
        limits += ('resource.setrlimit(resource.RLIMIT_AS,(8589934592,8589934592)); '
                   'resource.setrlimit(resource.RLIMIT_FSIZE,(134217728,134217728)); ')
    if profile == 'bambu':
        limits += 'os.sched_setaffinity(0,sorted(os.sched_getaffinity(0))[:4]); '
    limits += 'os.execv(sys.argv[1],sys.argv[1:])'
    return args+['/usr/bin/python3','-I','-c',limits]+list(command)


def kill_worker(process):
    if process.poll() is None:
        try:os.killpg(process.pid,signal.SIGKILL)
        except ProcessLookupError:pass
    try:process.wait(timeout=5)
    except subprocess.TimeoutExpired:process.kill();process.wait(timeout=5)


def probe():
    command=sandbox_command(['/usr/bin/python3','-I','-c',
        'import pathlib,socket; assert not list(pathlib.Path("/home").iterdir()); '
        'assert all(name=="lo" for _,name in socket.if_nameindex()); print("isolated")'])
    result=subprocess.run(command,capture_output=True,text=True,timeout=15,
                          env={'PATH':'/usr/bin:/bin'},start_new_session=True)
    if result.returncode or result.stdout.strip()!='isolated':
        raise SandboxUnavailable('The isolated worker could not start. No unsandboxed fallback was used. '+result.stderr[-700:])
    return {'filesystem':'minimal runtime only','network':'separate namespace; no external interfaces',
            'credentials':'cleared environment; no home or project mounts'}
