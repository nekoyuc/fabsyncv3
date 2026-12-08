"""The installation-owned inventory of shared Bambu Studio extracts."""
import json
from pathlib import Path
import re

from .project_registry import project_location

VERSION = re.compile(r'[0-9]{2}(?:\.[0-9]{2}){3}')
SHA256 = re.compile(r'[a-f0-9]{64}')


def versioned_path(version):
    if not isinstance(version, str) or not VERSION.fullmatch(version):
        raise ValueError('Use an exact Bambu Studio version.')
    return Path('versions') / version / 'squashfs-root'


def configured_runtimes(app):
    """Resolve approved extracts. An unavailable replay archive leaves editing usable."""
    storage = app / 'runtime/bambustudio'
    configuration = storage / 'runtimes.json'
    if not configuration.is_file():
        # Support an installation made before the versioned runtime registry.
        source = json.loads((storage / 'source.json').read_text())
        version = source['studio_version']
        versioned_path(version)
        return version, {version: {'path': storage / 'squashfs-root', 'role': 'editing'}}
    data = json.loads(configuration.read_text())
    if data.get('schema') != 1:
        raise ValueError('Unsupported Bambu Studio runtime registry.')
    default = data['default_version']
    result = {}
    for version, record in data['versions'].items():
        expected_path = versioned_path(version)
        role = record.get('role')
        digest = record.get('binary_sha256')
        if role not in {'editing', 'replay'} or not isinstance(digest, str) or not SHA256.fullmatch(digest):
            raise ValueError(f'Invalid Bambu Studio runtime registration for {version}.')
        if version == default and (role != 'editing' or record.get('project')):
            raise ValueError('The Bambu editing default must be an application-installed runtime.')
        base = storage
        if record.get('project'):
            try:
                base = project_location(app, record['project']) / 'artifacts/runtime/bambu-studio'
            except (OSError, ValueError):
                continue
        path = base / expected_path
        if path.resolve() != path:
            raise ValueError(f'The versioned Bambu Studio extract must be a real directory: {path}')
        if (path / 'AppRun').is_file() and (path / 'bin/bambu-studio').is_file():
            result[version] = {'path': path, 'role': role, 'binary_sha256': digest}
    if default not in result:
        raise RuntimeError('The configured Bambu Studio editing runtime is unavailable. Run scripts/setup_bambu.py.')
    return default, result
