"""Launch the owner-bound Bambu MCP inside a networkless Linux namespace."""
from pathlib import Path
import argparse
import json
import os
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from fab_sync.capability_sandbox import sandbox_command
from fab_sync.bambu_runtime import configured_runtimes

SOURCE=Path(__file__).resolve().parent
APP=SOURCE.parents[1]
REPOSITORY=APP/'runtime/bambustudio-mcp'
STUDIO=APP/'runtime/bambustudio/squashfs-root'


def command(output_root):
    root=Path(output_root).resolve(strict=True)
    python=REPOSITORY/'.venv/bin/python'
    if not python.is_file():
        raise RuntimeError('The pinned Bambu Studio runtime is unavailable. Run scripts/setup_bambu.py.')
    if not python.resolve().is_relative_to('/usr'):
        raise RuntimeError('The Bambu environment must use the system Python runtime; rerun setup.')
    default,installed=configured_runtimes(APP)
    mounts=[(SOURCE,'/runtime/fabsync/fab_sync'),(REPOSITORY,REPOSITORY)]
    runtimes={}
    for version,row in installed.items():
        mounted=f'/runtime/bambu-studio/{version}'
        mounts.append((row['path'],mounted))
        runtimes[version]={**row,'path':mounted}
    args=sandbox_command([str(python),'-I','/runtime/fabsync/fab_sync/bambu_mcp.py','--output-root',str(root),
        '--studio',runtimes[default]['path'],'--repository',str(REPOSITORY),
        '--runtime-registry',json.dumps({'default_version':default,'versions':runtimes})],mounts,profile='bambu')
    # Insert a single owner workspace binding before the runtime-limit exec.
    index=args.index('/usr/bin/python3')
    return args[:index]+['--bind',str(root),str(root)]+args[index:]


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--output-root',required=True)
    args=parser.parse_args();value=command(args.output_root)
    os.execv(value[0],value)


if __name__=='__main__':main()
