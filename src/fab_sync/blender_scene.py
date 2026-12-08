"""Owner-scoped Blender scenes, bounded renders and isolated video encoding."""
from pathlib import Path
import hashlib
import json
import os
import shutil
import stat
import struct
import subprocess
import tempfile
import time
import zlib

from . import capability_artifacts
from .capability_sandbox import sandbox_command, kill_worker
from .isolated_blender import blender_runtime
from .tools.modeling import _safe_model_name
from .tools.common import required_string

MAX_FILE = 128 * 1024 * 1024
MAX_TOTAL = 512 * 1024 * 1024
MAX_RENDER_FRAMES = 240
MAX_VIDEO_FRAMES = 1800
MAX_SECONDS = 180
POLICY = {'render_threads': 4, 'max_samples': 32, 'max_width': 1920,
          'max_height': 1080, 'max_render_frames': MAX_RENDER_FRAMES,
          'max_wait_seconds': MAX_SECONDS, 'address_space_bytes': 8 * 1024**3,
          'max_file_bytes': MAX_FILE, 'max_batch_bytes': MAX_TOTAL}


def _arguments(arguments, fields):
    if not isinstance(arguments, dict) or set(arguments) - set(fields):
        raise ValueError('Unexpected Blender operation arguments.')


def _integer(value, name, minimum, maximum):
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError(f'{name} must be an integer from {minimum} to {maximum}.')
    return value


def _read_fd(fd, limit=MAX_FILE):
    info = os.fstat(fd)
    if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= limit:
        raise ValueError('Expected a bounded, nonempty regular artifact file.')
    with os.fdopen(os.dup(fd), 'rb') as stream:
        data = stream.read(limit + 1)
    if len(data) > limit or len(data) != info.st_size:
        raise ValueError('Artifact exceeded its limit or changed while reading.')
    return data


def _owner_file(root, value, suffix):
    """Read through no-follow directory descriptors; never mount an owner's tree."""
    if not isinstance(value, str) or not value or '\x00' in value:
        raise ValueError('Choose a file inside this outcome owner directory.')
    path = Path(value)
    if path.is_absolute():
        try:
            path = path.relative_to(root)
        except ValueError:
            raise ValueError('Input file leaves this outcome owner directory.') from None
    if not path.parts or any(part in {'.', '..'} for part in path.parts) or path.suffix.lower() != suffix:
        raise ValueError('Input file must have the required type inside the owner directory.')
    from .blend_aliases import owner_alias
    alias = owner_alias(root, path) if suffix == '.blend' else None
    if alias:
        path, expected_hash = alias
    descriptor = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        for part in path.parts[:-1]:
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=descriptor)
            os.close(descriptor)
            descriptor = child
        fd = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=descriptor)
        try:
            data = _read_fd(fd)
            if alias and hashlib.sha256(data).hexdigest() != expected_hash:
                raise ValueError('The canonical Blender scene no longer matches the legacy revision.')
            return data
        finally:
            os.close(fd)
    finally:
        os.close(descriptor)


def _regular_file(path, limit=MAX_FILE):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        return _read_fd(fd, limit)
    finally:
        os.close(fd)


def _blend(data):
    if len(data) < 12 or not data.startswith(b'BLENDER'):
        raise ValueError('Blender did not produce an uncompressed native .blend file.')


def _png(data):
    if (len(data) < 45 or not data.startswith(b'\x89PNG\r\n\x1a\n')
            or data[8:16] != b'\x00\x00\x00\rIHDR'
            or data[-12:] != b'\x00\x00\x00\x00IEND\xaeB`\x82'
            or zlib.crc32(data[12:29]) != struct.unpack('>I', data[29:33])[0]):
        raise ValueError('Expected a complete PNG artifact.')
    width, height = struct.unpack('>II', data[16:24])
    if not 1 <= width <= POLICY['max_width'] or not 1 <= height <= POLICY['max_height']:
        raise ValueError('Frame dimensions exceed the render limits.')
    return width, height


def _run(command, work, *, mounts=(), timeout=MAX_SECONDS):
    if type(timeout) not in {int, float} or not 0 < timeout <= MAX_SECONDS:
        raise ValueError('Worker timeout must be positive and at most 180 seconds.')
    wrapped = sandbox_command(command, mounts, output=work, profile='blender')
    started = time.monotonic()
    with tempfile.TemporaryFile() as log:
        process = subprocess.Popen(wrapped, stdout=log, stderr=log,
                                   env={'PATH': '/usr/bin:/bin'}, start_new_session=True)
        timed_out = False
        try:
            process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            timed_out = True
        finally:
            kill_worker(process)
        log.seek(0, os.SEEK_END)
        log.seek(max(0, log.tell() - 2400))
        diagnostic = log.read().decode('utf8', 'replace')
    return {'exit_code': process.returncode, 'timed_out': timed_out,
            'elapsed_seconds': round(time.monotonic() - started, 3), 'diagnostic': diagnostic}


def _blender(work, script, *, timeout=MAX_SECONDS):
    executable = blender_runtime()
    (work / 'operation.py').write_text(script)
    return _run(['/opt/blender/' + executable.name, '--background', '--factory-startup',
                 '--disable-autoexec', '--threads', '4', '--python-exit-code', '1',
                 '--python', '/work/operation.py'], work,
                mounts=[(executable.parent, '/opt/blender')], timeout=timeout)


def _success(run):
    if run['timed_out'] or run['exit_code']:
        raise RuntimeError('Isolated Blender operation failed: ' +
                           ('180-second wait limit. ' if run['timed_out'] else '') + run['diagnostic'])


def _publish(root, files):
    if sum(len(data) for data in files.values()) > MAX_TOTAL:
        raise ValueError('Artifact batch exceeds its byte limit.')
    with capability_artifacts.directory(root, 'blender') as (folder, descriptor):
        result = []
        for name, data in files.items():
            if len(data) > MAX_FILE:
                raise ValueError('An output artifact exceeds its byte limit.')
            capability_artifacts.write(descriptor, name, data)
            result.append({'path': str(folder / name), 'bytes': len(data),
                           'sha256': hashlib.sha256(data).hexdigest()})
    return result


def _result(description, outputs, run, **extra):
    return {'status': 'completed', 'execution_mode': 'local', 'external_effect': False,
            'description': description, 'outputs': outputs, 'resource_policy': dict(POLICY),
            'elapsed_seconds': run['elapsed_seconds'],
            'isolation': 'Networkless worker; temporary files; no home, project tree, credentials or personal Blender profile.',
            **extra}


def create_scene(arguments, *, output_root, timeout=MAX_SECONDS):
    _arguments(arguments, ('scene_name', 'description', 'python_code', 'source_scene'))
    name = _safe_model_name(required_string(arguments, 'scene_name'))
    description = required_string(arguments, 'description')
    code = required_string(arguments, 'python_code')
    if len(code) > 100000 or len(description) > 12000:
        raise ValueError('Scene input exceeds the supported size.')
    root = Path(output_root).resolve(strict=True)
    source = _owner_file(root, arguments['source_scene'], '.blend') if arguments.get('source_scene') else None
    if source is not None:
        _blend(source)
    with tempfile.TemporaryDirectory(prefix='fabsync-blender-scene-') as temporary:
        work = Path(temporary)
        if source is not None:
            (work / 'input.blend').write_bytes(source)
        script = '''import bpy,json,resource
from pathlib import Path
if Path('/work/input.blend').exists():
    bpy.ops.wm.open_mainfile(filepath='/work/input.blend',load_ui=False,use_scripts=False)
else:
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.object.delete(use_global=False)
'''
        script += '\n' + code + '\n'
        script += '''
bpy.ops.file.pack_all()
bpy.ops.wm.save_as_mainfile(filepath='/work/scene.blend',compress=False,check_existing=False)
scene=bpy.context.scene
metadata={'blender':bpy.app.version_string,'objects':[{'name':o.name,'type':o.type} for o in scene.objects],
 'camera':scene.camera.name if scene.camera else None,'frame_start':scene.frame_start,'frame_end':scene.frame_end,
 'fps':scene.render.fps,'resolution':[scene.render.resolution_x,scene.render.resolution_y],
 'address_space_limit':list(resource.getrlimit(resource.RLIMIT_AS)),
 'file_size_limit':list(resource.getrlimit(resource.RLIMIT_FSIZE))}
Path('/work/scene.json').write_text(json.dumps(metadata))
'''
        run = _blender(work, script, timeout=timeout)
        _success(run)
        scene = _regular_file(work / 'scene.blend')
        _blend(scene)
        metadata_data = _regular_file(work / 'scene.json', 1024 * 1024)
        metadata = json.loads(metadata_data)
        outputs = _publish(root, {name + '.blend': scene, name + '.py': code.encode(),
                                  name + '.json': metadata_data})
    return _result(description, outputs, run, scene_path=outputs[0]['path'],
                   source_path=outputs[1]['path'], metadata_path=outputs[2]['path'], scene=metadata,
                   next_step='Render this scene with render_scene; revise it with create_scene(source_scene=scene_path).')


def render_scene(arguments, *, output_root, timeout=MAX_SECONDS):
    _arguments(arguments, ('scene_path', 'output_name', 'frame_start', 'frame_end',
                           'width', 'height', 'fps', 'samples', 'engine'))
    name = _safe_model_name(required_string(arguments, 'output_name'))
    start = _integer(arguments.get('frame_start', 1), 'frame_start', 0, 180000)
    end = _integer(arguments.get('frame_end', start), 'frame_end', start, start + MAX_RENDER_FRAMES - 1)
    settings = {'start': start, 'end': end,
                'width': _integer(arguments.get('width', 640), 'width', 16, POLICY['max_width']),
                'height': _integer(arguments.get('height', 360), 'height', 16, POLICY['max_height']),
                'fps': _integer(arguments.get('fps', 24), 'fps', 1, 60),
                'samples': _integer(arguments.get('samples', 8), 'samples', 1, 32)}
    engine = arguments.get('engine', 'cycles')
    if engine not in {'cycles', 'eevee', 'workbench'}:
        raise ValueError('Choose cycles, eevee or workbench.')
    settings['engine'] = engine
    root = Path(output_root).resolve(strict=True)
    source = _owner_file(root, arguments.get('scene_path'), '.blend')
    _blend(source)
    with tempfile.TemporaryDirectory(prefix='fabsync-blender-render-') as temporary:
        work = Path(temporary)
        (work / 'input.blend').write_bytes(source)
        script = 'SETTINGS=' + repr(settings) + '\n' + '''import bpy,json,resource
from pathlib import Path
bpy.ops.wm.open_mainfile(filepath='/work/input.blend',load_ui=False,use_scripts=False)
scene=bpy.context.scene
if scene.camera is None: raise RuntimeError('The scene needs a camera before rendering.')
scene.render.engine={'cycles':'CYCLES','eevee':'BLENDER_EEVEE' if bpy.app.version>=(5,0,0) else 'BLENDER_EEVEE_NEXT','workbench':'BLENDER_WORKBENCH'}[SETTINGS['engine']]
scene.render.threads_mode='FIXED'
scene.render.threads=4
scene.cycles.device='CPU'
scene.cycles.samples=SETTINGS['samples']
scene.cycles.use_denoising=False
if hasattr(scene,'eevee'):
 scene.eevee.taa_render_samples=SETTINGS['samples']
 scene.eevee.taa_samples=SETTINGS['samples']
scene.render.resolution_x=SETTINGS['width']
scene.render.resolution_y=SETTINGS['height']
scene.render.resolution_percentage=100
scene.render.fps=SETTINGS['fps']
scene.render.use_compositing=False
scene.render.use_sequencer=False
scene.render.use_stamp=False
scene.render.use_file_extension=True
if hasattr(scene.render.image_settings,'media_type'): scene.render.image_settings.media_type='IMAGE'
scene.render.image_settings.file_format='PNG'
scene.render.image_settings.color_mode='RGBA'
scene.render.image_settings.color_depth='8'
scene.render.film_transparent=False
if SETTINGS['engine']=='workbench':
 scene.display.shading.light='STUDIO'
 scene.display.shading.color_type='MATERIAL'
 scene.display.shading.show_shadows=True
 scene.display.render_aa=str(min(SETTINGS['samples'],32)) if SETTINGS['samples'] in [8,16,32] else '8'
effective_samples=scene.cycles.samples if SETTINGS['engine']=='cycles' else scene.eevee.taa_render_samples if SETTINGS['engine']=='eevee' else int(scene.display.render_aa)
Path('/work/render-policy.json').write_text(json.dumps({'engine':scene.render.engine,
 'samples':effective_samples,'render_threads':scene.render.threads,
 'resolution':[scene.render.resolution_x,scene.render.resolution_y],
 'address_space_limit':list(resource.getrlimit(resource.RLIMIT_AS)),
 'file_size_limit':list(resource.getrlimit(resource.RLIMIT_FSIZE)),
 'embedded_python_enabled':bpy.context.preferences.filepaths.use_scripts_auto_execute}))
for frame in range(SETTINGS['start'],SETTINGS['end']+1):
 scene.frame_set(frame)
 scene.render.filepath='/work/frame-%06d.png'%frame
 bpy.ops.render.render(write_still=True)
'''
        run = _blender(work, script, timeout=timeout)
        files = {}
        frames = []
        for frame in range(start, end + 1):
            path = work / ('frame-%06d.png' % frame)
            if not path.exists():
                break
            data = _regular_file(path)
            if _png(data) != (settings['width'], settings['height']):
                raise ValueError('Rendered frame dimensions differ from the requested settings.')
            if sum(map(len, files.values())) + len(data) > MAX_TOTAL - 100000:
                break
            files[name + '-%06d.png' % frame] = data
            frames.append(frame)
        if not frames:
            _success(run)
            raise RuntimeError('Blender produced no complete requested PNG frames.')
        complete = frames == list(range(start, end + 1)) and not run['timed_out'] and run['exit_code'] == 0
        effective = json.loads(_regular_file(work / 'render-policy.json', 1024 * 1024)) if (work / 'render-policy.json').exists() else {}
        metadata = {'requested': settings, 'effective_settings': effective, 'frames': frames, 'complete': complete,
                    'source_sha256': hashlib.sha256(source).hexdigest(), 'worker': run}
        files[name + '.json'] = json.dumps(metadata, indent=2).encode()
        outputs = _publish(root, files)
    return _result('Blender-rendered frames', outputs, run,
                   status='completed' if complete else 'partial',
                   frame_paths=[o['path'] for o in outputs[:-1]], frame_numbers=frames,
                   remaining_frames=[f for f in range(start, end + 1) if f not in frames],
                   metadata_path=outputs[-1]['path'], settings=settings,
                   effective_settings=effective,
                   next_step='Inspect frames; render remaining frames in smaller batches if partial. Use encode_video with ordered frame_paths to create an MP4.')


def encode_video(arguments, *, output_root, timeout=MAX_SECONDS):
    _arguments(arguments, ('frame_paths', 'output_name', 'fps'))
    name = _safe_model_name(required_string(arguments, 'output_name'))
    fps = _integer(arguments.get('fps', 24), 'fps', 1, 60)
    paths = arguments.get('frame_paths')
    if not isinstance(paths, list) or not 2 <= len(paths) <= MAX_VIDEO_FRAMES:
        raise ValueError('Supply 2–1800 ordered PNG frame paths from this owner directory.')
    executable = shutil.which('ffmpeg')
    if executable != '/usr/bin/ffmpeg':
        raise RuntimeError('The trusted /usr/bin/ffmpeg encoder is unavailable.')
    root = Path(output_root).resolve(strict=True)
    with tempfile.TemporaryDirectory(prefix='fabsync-blender-video-') as temporary:
        work = Path(temporary)
        dimensions = None
        total = 0
        for index, path in enumerate(paths):
            data = _owner_file(root, path, '.png')
            observed = _png(data)
            if dimensions is not None and dimensions != observed:
                raise ValueError('All video frames must have matching dimensions.')
            dimensions = observed
            total += len(data)
            if total > MAX_TOTAL:
                raise ValueError('Video frame inputs exceed the batch byte limit.')
            (work / ('frame-%06d.png' % index)).write_bytes(data)
        # Debian's numeric libraries use /etc/alternatives symlinks. Mount only
        # their resolved public runtime files at those links, never the host /etc.
        mounts=[]
        for pattern in ('libblas.so.3-*','liblapack.so.3-*','libopenblas.so.0-*'):
            for link in Path('/etc/alternatives').glob(pattern):
                resolved=link.resolve(strict=True)
                if not resolved.is_relative_to('/usr/lib'):
                    raise RuntimeError('Encoder library points outside the trusted system runtime.')
                mounts.append((resolved,str(link)))
        run = _run([executable, '-nostdin', '-loglevel', 'error', '-y', '-threads', '4',
                    '-framerate', str(fps), '-start_number', '0', '-i', '/work/frame-%06d.png',
                    '-frames:v', str(len(paths)), '-c:v', 'libx264', '-threads', '4',
                    '-pix_fmt', 'yuv420p', '-vf', 'pad=ceil(iw/2)*2:ceil(ih/2)*2',
                    '-movflags', '+faststart', '/work/video.mp4'], work, mounts=mounts, timeout=timeout)
        _success(run)
        data = _regular_file(work / 'video.mp4')
        if len(data) < 32 or data[4:8] != b'ftyp':
            raise ValueError('Encoder did not produce an MP4 artifact.')
        metadata = {'frame_count': len(paths), 'fps': fps, 'duration_seconds': len(paths) / fps,
                    'input_dimensions': dimensions, 'frame_paths': paths, 'worker': run}
        outputs = _publish(root, {name + '.mp4': data, name + '.json': json.dumps(metadata, indent=2).encode()})
    return _result('MP4 assembled from ordered Blender frames', outputs, run,
                   video_path=outputs[0]['path'], metadata_path=outputs[1]['path'],
                   frame_count=len(paths), fps=fps, duration_seconds=len(paths) / fps)
