"""Current record projections and explicit, scoped artifact supersession.

History stays in its canonical record/archive; projections never amend authority.
"""
from copy import deepcopy


def current_outcome(row):
    if row is None:
        return None
    return {k: deepcopy(v) for k, v in row.items()
            if k not in {'history', 'assessments', 'workflow_history', 'record_assessment_history'}}


def current_requirement(row):
    return {k: deepcopy(v) for k, v in row.items()
            if k not in {'content_history','editorial_history','editorial_binding','source_report'}}


def supersession_index(metadata):
    """Compute incoming links; do not rewrite the predecessor's authored metadata."""
    incoming = {}
    for path, record in metadata.items():
        for ref in record.get('relationships', []):
            if ref.get('relation') == 'supersedes':
                incoming.setdefault(ref['target'], []).append({
                    'kind': 'artifact', 'target': path, 'label': record.get('title') or path,
                    'scope': ref['scope'], 'reason': ref['reason'],
                    'whole_artifact': ref['whole_artifact'],
                    'target_sha256': ref.get('target_sha256', ''),
                    'source_sha256': ref.get('source_sha256', ''),
                    'at': record.get('updated_at'), 'actor': record.get('updated_by'),
                    'job_id': record.get('report_job_id'), 'revision': record.get('revision')})
    return incoming


def currency(path, incoming, *, digest=None, existing=None):
    links = []
    for ref in incoming.get(path, []):
        link = deepcopy(ref)
        link['applicable'] = ((digest is None or not ref.get('target_sha256') or digest == ref['target_sha256'])
                              and ref.get('source_intact', True)
                              and (existing is None or ref['target'] in existing))
        links.append(link)
    active = [r for r in links if r['applicable']]
    return {'currency': 'superseded' if any(r['whole_artifact'] for r in active)
            else 'partially_superseded' if active else 'current', 'superseded_by': links}


def annotate(files, metadata, project):
    incoming = supersession_index(metadata)
    existing = {f['path'] for f in files}
    from .workspace import safe_file
    from .documents import file_sha256
    hashes = {}
    def digest_for(path):
        if path not in hashes:
            try: hashes[path] = file_sha256(safe_file(project, path))
            except (OSError, ValueError): hashes[path] = ''
        return hashes[path]
    for links in incoming.values():
        for ref in links:
            ref['source_intact'] = bool(digest_for(ref['target'])) and (not ref.get('source_sha256') or digest_for(ref['target']) == ref['source_sha256'])
    for row in files:
        digest = None
        if row['path'] in incoming:
            try:
                digest = digest_for(row['path'])
            except (OSError, ValueError):
                digest = ''
        row.update(currency(row['path'], incoming, digest=digest, existing=existing))
    return files


def validate_graph(metadata, path, relationships):
    """Reject ambiguous self replacement and cycles before committing metadata."""
    graph = {p: [r['target'] for r in m.get('relationships', []) if r.get('relation') == 'supersedes']
             for p, m in metadata.items()}
    graph[path] = [r['target'] for r in relationships if r.get('relation') == 'supersedes']
    visiting, visited = set(), set()
    def visit(p):
        if p in visiting:
            raise ValueError('Artifact supersession cannot contain a cycle or replace itself.')
        if p in visited:
            return
        visiting.add(p)
        for target in graph.get(p, []):
            visit(target)
        visiting.remove(p)
        visited.add(p)
    for p in graph:
        visit(p)
