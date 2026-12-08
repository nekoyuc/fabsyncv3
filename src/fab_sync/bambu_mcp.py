"""FabSync's isolated saved-project MCP. No printer or inherited GUI connection."""
from pathlib import Path
import argparse
import fcntl
import hashlib
import json
import math
import re
import sys
import subprocess
import tempfile
import time
import uuid
import zipfile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from fab_sync.bambu_tools import tools,SCHEMAS
from fab_sync.mcp_protocol import serve


def sha256(path):
    digest=hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda:stream.read(1024*1024),b''):
            digest.update(chunk)
    return digest.hexdigest()


def prepare_slice_input(source, work):
    """Work around Studio 02.08 CLI exports treating empty stats as no nozzles.

    Let Studio initialize from its machine preset only when neither old nor new
    stats contain a selection. Explicit selections and saved revisions survive.
    """
    member='Metadata/project_settings.config'
    keys=('extruder_nozzle_stats','extruder_nozzle_stats_new')
    with zipfile.ZipFile(source) as archive:
        settings=json.loads(archive.read(member)) if member in archive.namelist() else {}
        if any(settings.get(key) for key in keys):return source,None
        removed=[key for key in keys if settings.get(key)==[]]
        if not removed:return source,None
        for key in removed:del settings[key]
        target=work/'input.3mf'
        with zipfile.ZipFile(target,'w') as output:
            output.comment=archive.comment
            for info in archive.infolist():
                data=json.dumps(settings).encode() if info.filename==member else archive.read(info)
                output.writestr(info,data)
    return target,{'kind':'empty_nozzle_stats_compatibility','removed_keys':removed,
                   'source_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),
                   'input_sha256':hashlib.sha256(target.read_bytes()).hexdigest()}


class EditingService:
    def __init__(self,root,studio,repository,runtime_registry=None):
        from bambustudio_mcp.service import Service
        self.root=Path(root).resolve(strict=True)
        self.studio=Path(studio);self.repository=Path(repository)
        workspace=self.root/'bambu/workspace'
        for directory in (self.root/'bambu',workspace):
            if directory.is_symlink():raise ValueError('Bambu workspace directories must not be symbolic links.')
        registry=runtime_registry or {'default_version':None,'versions':{None:{'path':str(self.studio),'role':'editing'}}}
        self.default_version=registry['default_version']
        self.runtime_specs=registry['versions']
        self.runtimes={}
        self.service=Service(workspace,self.runtime(self.default_version))

    def runtime(self,version):
        from bambustudio_mcp.runtime import Runtime
        if version in self.runtimes:return self.runtimes[version]
        spec=self.runtime_specs.get(version)
        if spec is None:raise ValueError(f'The recorded Bambu Studio runtime {version} is unavailable.')
        path=Path(spec['path'])
        runtime=Runtime(str(path/'AppRun'),str(path/'resources/profiles'))
        original_require=runtime.require
        environment=None

        def require():
            nonlocal environment
            if environment is None:
                expected=spec.get('binary_sha256')
                if expected and sha256(path/'bin/bambu-studio')!=expected:
                    raise ValueError(f'The installed Bambu Studio binary for {version} failed verification.')
                if version==self.default_version:
                    report=original_require()
                else:
                    # Replay calls the verified CLI only. The editing catalog
                    # remains bound to the upstream engine's supported version.
                    with tempfile.TemporaryDirectory(prefix='bambu-replay-probe-') as scratch:
                        subprocess_result=subprocess.run([str(runtime.executable),'--help'],cwd=scratch,
                            capture_output=True,text=True,timeout=20,check=True)
                    reported=re.search(r'BambuStudio-([\d.]+)',subprocess_result.stdout+subprocess_result.stderr)
                    report={'version':reported[1] if reported else None,'binary_sha256':sha256(path/'bin/bambu-studio')}
                if (not report.get('binary_sha256') or (version and report.get('version')!=version)
                        or (expected and report['binary_sha256']!=expected)):
                    raise ValueError(f'Studio runtime {version or "editing default"} failed version or binary verification.')
                environment=report
            return environment

        runtime.require=require
        self.runtimes[version]=runtime
        return runtime

    def owner_path(self,path,exists=False):
        path=Path(path)
        path=(path if path.is_absolute() else self.root/path).resolve(strict=exists)
        if not path.is_relative_to(self.root):raise ValueError('Use a file inside this outcome owner directory.')
        return path

    def invoke(self,name,arguments):
        from jsonschema import validate
        validate(arguments,SCHEMAS[name])
        if not all(math.isfinite(v) for v in self.numbers(arguments)):raise ValueError('Numeric inputs must be finite.')
        if name=='get_environment':
            result=self.service.runtime.require()
            return {**result,'editing_engine_commit':'13a138a20ec3f449471f23d5d5bab99a0d31306d',
                    'registered_runtimes':[
                        {'version':version,'role':spec['role'],
                         **({'binary_sha256':spec['binary_sha256']} if 'binary_sha256' in spec else {})}
                        for version,spec in self.runtime_specs.items() if version],
                    'isolation':'Networkless namespace; one owner workspace; temporary HOME; no personal GUI/profile.',
                    'authority':'Digital project editing/slicing only. No printer connection, physical operation or physical quality proof.',
                    'gui_state_sync':False}
        if name=='list_profiles':
            values=self.service.runtime.list_profiles(arguments.get('query',''),arguments.get('kind'))
            offset=arguments.get('offset',0);limit=arguments.get('limit',20)
            return {'profiles':values[offset:offset+limit],'total':len(values),'next_offset':offset+limit if offset+limit<len(values) else None}
        if name=='list_options':return self.service.catalog.list(**arguments)
        if name=='open_project':
            args={**arguments,'path':str(self.owner_path(arguments['path'],True))}
            if Path(args['path']).suffix.lower() not in {'.3mf','.stl','.obj'}:raise ValueError('Use a saved 3MF, STL or OBJ model.')
            return self.service.open_project(**args)
        if name in {'inspect_project','get_settings','apply_settings','edit_regions'}:
            return getattr(self.service,name)(**arguments)
        if name=='arrange_project':
            from bambustudio_mcp.common import locked
            from bambustudio_mcp.project import Project
            identity=arguments['project_id'];revision=arguments['revision']
            directory=self.service._directory(identity)
            with locked(directory/'project.lock'):
                directory,state,_,_=self.service._load(identity,revision)
                if state['head']!=revision:raise ValueError('Stale revision; inspect the current project and retry.')
                work=directory/('arrange-'+uuid.uuid4().hex)
                self.service.runtime.run(['--arrange','1','--ensure-on-bed','--export-3mf','arranged.3mf',str(directory/(revision+'.3mf'))],work,180)
                project=Project(work/'arranged.3mf')
                result=self.service._commit(directory,state,revision,project,[{'arranged_with':'Bambu Studio','ensure_on_bed':True}])
                result['project']=project.describe();return result
        if name=='slice_project':return self.slice(**arguments)
        if name=='get_slice':return self.slice_record(arguments['slice_id'])
        if name=='export_project':
            destination=self.owner_path(arguments['destination'])
            if destination.suffix.lower()!='.3mf':raise ValueError('Export an editable .3mf file.')
            if arguments.get('slice_id'):
                record=self.slice_record(arguments['slice_id'])
                if record['status']!='succeeded' or any(record[k]!=arguments[k] for k in ('project_id','revision')):
                    raise ValueError('Choose a successful slice for this exact project and revision.')
                source=Path(record['project_path']);destination.parent.mkdir(parents=True,exist_ok=True)
                with destination.open('xb') as target,source.open('rb') as data:
                    import shutil
                    shutil.copyfileobj(data,target)
                return {'path':str(destination),'revision':arguments['revision'],'sliced':True,'slice_id':arguments['slice_id']}
            return self.service.export_project(arguments['project_id'],arguments['revision'],str(destination))
        raise ValueError('Unsupported Bambu operation.')

    @classmethod
    def numbers(cls,value):
        if isinstance(value,dict):
            for v in value.values():yield from cls.numbers(v)
        elif isinstance(value,list):
            for v in value:yield from cls.numbers(v)
        elif type(value) in {int,float}:yield value

    def slice_record(self,identity):
        if len(identity)!=32 or any(c not in '0123456789abcdef' for c in identity):raise ValueError('Invalid slice ID.')
        from bambustudio_mcp.common import atomic_json
        path=self.service.workspace/'slices'/identity/'slice.json'
        record=json.loads(path.read_text())
        if record['status']=='running':
            with (path.parent/'slice.lock').open('a') as lock:
                try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
                except BlockingIOError:return record
                record=json.loads(path.read_text())
                if record['status']=='running':
                    record.update(status='interrupted',error='The owning slice worker exited before recording completion.',finished_at=time.time())
                    atomic_json(path,record)
        return record

    def slice(self,project_id,revision,plate_index=None,timeout_seconds=180,retry_of_slice_id=None):
        directory,_,_,_=self.service._load(project_id,revision)
        source=directory/(revision+'.3mf')
        source_hash=sha256(source)
        previous=None
        runtime=self.service.runtime
        if retry_of_slice_id:
            previous=self.slice_record(retry_of_slice_id)
            if previous['status']=='running':
                raise ValueError('The selected slice worker is still running.')
            if not previous.get('runtime') or not previous.get('slice_input_sha256') or not previous.get('source_sha256'):
                raise ValueError('This older slice has no exact runtime and input receipt. Use a fresh slice or its archived reproduction instructions.')
            if (previous['project_id'],previous['revision'],previous['source_sha256'])!=(project_id,revision,source_hash):
                raise ValueError('An exact retry must use the recorded project, revision and source bytes.')
            if plate_index is not None and plate_index!=previous['plate_index']:
                raise ValueError('An exact retry must use the recorded plate.')
            plate_index=previous['plate_index']
            if self.default_version is not None:
                runtime=self.runtime(previous['runtime']['version'])
        if plate_index is None:plate_index=0
        environment=runtime.require()
        binding={key:environment[key] for key in ('version','binary_sha256')}
        if previous and previous['runtime']!=binding:
            raise ValueError('The installed Bambu Studio binary differs from the exact runtime recorded for this slice.')

        from bambustudio_mcp.common import atomic_json
        identity=uuid.uuid4().hex
        work=self.service.workspace/'slices'/identity
        work.mkdir(parents=True)
        path=work/'slice.json'
        record={'slice_id':identity,'project_id':project_id,'revision':revision,'plate_index':plate_index,
                'runtime':binding,'source_sha256':source_hash,'record_path':str(path),
                'status':'running','started_at':time.time()}
        if previous:record['retry_of_slice_id']=retry_of_slice_id
        with (work/'slice.lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX)
            try:
                slice_input,compatibility=prepare_slice_input(source,work)
                if compatibility:record['input_compatibility']=compatibility
                record['slice_input_sha256']=sha256(slice_input)
                if previous and previous['slice_input_sha256']!=record['slice_input_sha256']:
                    raise ValueError('The prepared slice input differs from the recorded one.')
                atomic_json(path,record)
                runtime.run(['--slice',str(plate_index),'--export-3mf','sliced.3mf',
                    '--export-settings',str(work/'effective-settings.json'),str(slice_input)],work,timeout_seconds)
                output=work/'sliced.3mf'
                if not output.is_file():raise ValueError('Studio did not produce a sliced project.')
                from bambustudio_mcp.project import Project
                Project(output)  # Reopen the actual saved archive before success.
                result=json.loads((work/'result.json').read_text())
                effective_path=work/'effective-settings.json'
                effective=json.loads(effective_path.read_text())
                if sha256(source)!=source_hash or sha256(slice_input)!=record['slice_input_sha256']:
                    raise ValueError('The source or prepared 3MF changed during slicing.')
                record.update(status='succeeded',project_path=str(output),sha256=sha256(output),
                    result=result,effective_settings_path=str(effective_path),effective_settings_sha256=sha256(effective_path),
                    effective_settings={k:effective.get(k) for k in ('printer_model','printer_settings_id','layer_height','wall_loops','sparse_infill_density','enable_support','support_type','filament_type')},
                    log_path=str(work/'studio.log'),limitations='Fresh digital toolpaths/estimates; no visual slice review or physical validation is implied.')
            except Exception as error:
                record.update(status='timed_out' if isinstance(error,subprocess.TimeoutExpired) else 'failed',error=str(error),log_path=str(work/'studio.log'))
            finally:
                record['finished_at']=time.time()
                atomic_json(path,record)
        return record


def main():
    parser=argparse.ArgumentParser()
    for name in ('output-root','studio','repository'):parser.add_argument('--'+name,required=True)
    parser.add_argument('--runtime-registry')
    args=parser.parse_args()
    registry=json.loads(args.runtime_registry) if args.runtime_registry else None
    service=EditingService(args.output_root,args.studio,args.repository,registry)
    serve(tools(service.invoke),server_name='FabSync isolated Bambu Studio',version='1')


if __name__=='__main__':main()
