"""Read installed skill sources and keep shared team guidance separately."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import re
from uuid import uuid4

from fab_sync.project_registry import now, read_json, registry_lock, write_json


def description(body):
    """Read the discovery description, including common YAML block scalars."""
    if not body.startswith('---\n'):
        return ''
    frontmatter = body.split('---', 2)[1]
    match = re.search(r'^description:\s*([^\n]*)', frontmatter, re.M)
    if not match:
        return ''
    value = match[1].strip()
    if value in {'>', '|', '>-', '|-'}:
        lines = []
        for line in frontmatter[match.end():].splitlines()[1:]:
            if line and not line[0].isspace():
                break
            lines.append(line.strip())
        return ' '.join(lines).strip()
    return value.strip('"\'')


class SkillCatalog:
    def __init__(self, root, skills_root=None):
        self.root = Path(root)
        self.skills_root = Path(skills_root) if skills_root is not None else Path(os.environ.get('CODEX_HOME', str(Path.home() / '.codex'))) / 'skills'
        self.shared_root = self.root / 'skills'
        self.path = self.root / 'knowledge/skill-guidance.json'

    def locations(self):
        return {'shared': str(self.shared_root), 'personal': str(self.skills_root),
                'guidance': str(self.path)}

    def _sources(self):
        sources = {}
        # A checked-in shared version is authoritative when a name also exists locally.
        for scope, root in [('personal', self.skills_root), ('shared', self.shared_root)]:
            for path in sorted(root.glob('*/SKILL.md')):
                if path.parent.name.startswith('.') or not re.fullmatch(r'[a-z0-9][a-z0-9_-]{0,79}', path.parent.name):
                    continue
                try:
                    if scope == 'shared' and not path.resolve().is_relative_to(root.resolve()):
                        continue  # Personal symlinks do not become portable shared sources.
                    if path.stat().st_size > 500_000:
                        continue
                    sources[path.parent.name] = (path, path.read_text(encoding='utf-8', errors='replace'), scope)
                except OSError:
                    continue
        return sources

    def _guidance(self):
        return read_json(self.path, {'skills': {}})['skills']

    def _entry(self, name, path, body, scope, guidance):
        # Keep old notes on disk, but never apply team guidance to personal sources.
        if scope != 'shared':
            guidance = {}
        digest = hashlib.sha256(body.encode()).hexdigest()
        return {'name': name, 'description': description(body), 'source_path': str(path),
                'source_hash': digest, 'guidance': guidance,
                'scope': scope,
                'has_personal_copy': scope == 'shared' and (self.skills_root / name / 'SKILL.md').is_file(),
                'source_changed': bool(guidance and (guidance.get('source_hash') != digest or
                                                     guidance.get('source_scope', 'personal') != scope))}

    def list(self):
        guidance = self._guidance()
        return [self._entry(name, path, body, scope, guidance.get(name, {}))
                for name, (path, body, scope) in sorted(self._sources().items())]

    def get(self, name):
        source = self._sources().get(name)
        if source is None:
            raise FileNotFoundError('This local skill is no longer installed')
        path, body, scope = source
        return {**self._entry(name, path, body, scope, self._guidance().get(name, {})), 'body': body}

    def save(self, name, data):
        with registry_lock(self.root):
            skill = self.get(name)
            if skill['scope'] != 'shared':
                raise ValueError('Team guidance is available only for shared FabSync skills. Share the skill first.')
            previous = skill['guidance']
            if data.get('revision', '') != previous.get('revision', ''):
                raise ValueError('Someone updated this guidance. Reopen the skill to review their changes.')
            if data.get('source_hash') != skill['source_hash']:
                raise ValueError('The skill source changed. Reopen it and review the current instructions.')
            if data.get('source_scope', skill['scope']) != skill['scope']:
                raise ValueError('The skill source location changed. Reopen it before saving guidance.')
            kind = data.get('kind', 'unspecified')
            if kind not in {'unspecified', 'specialist', 'workflow'}:
                raise ValueError('Choose a valid skill type')
            fields = {}
            for field in ('use_for', 'avoid_for', 'team_note'):
                value = data.get(field, '')
                if not isinstance(value, str) or len(value) > 3000:
                    raise ValueError('Each guidance field must be text under 3,000 characters')
                fields[field] = value.strip()
            children = data.get('skills', [])
            available = self._sources()
            if not isinstance(children, list) or any(not isinstance(item, str) or item not in available or item == name for item in children):
                raise ValueError('Choose installed supporting skills other than this skill')
            children = list(dict.fromkeys(children))
            if children and kind != 'workflow':
                raise ValueError('Only a workflow can list supporting skills')
            guidance = self._guidance()
            guidance[name] = {**fields, 'kind': kind, 'skills': children,
                              'source_hash': skill['source_hash'], 'source_scope': skill['scope'],
                              'revision': uuid4().hex, 'updated_at': now()}
            def visit(current, trail):
                if current in trail:
                    raise ValueError('Workflow references must not form a cycle')
                for child in guidance.get(current, {}).get('skills', []):
                    visit(child, trail | {current})
            visit(name, set())
            write_json(self.path, {'schema_version': 'fabsync-skill-guidance-1', 'skills': guidance})
            return self.get(name)
