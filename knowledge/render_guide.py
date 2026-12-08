"""Regenerate the readable closet lesson guide from canonical knowledge records."""

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parent


def render():
    index = json.loads((ROOT / 'index.json').read_text())
    sources = {
        source['source_id']: source
        for source in json.loads((ROOT / index['evidence_register']).read_text())['sources']
    }
    guide = '''# Lessons from the closet evidence

This guide is derived from the canonical lesson files below. Edit those records and regenerate this
view with `python knowledge/render_guide.py`. The [index](../index.json) lists evaluation definitions;
the [source register](../sources/rob-closet.json) binds evidence versions. Old lesson IDs resolve through
[aliases](../aliases.json). Detailed checks on the same claim are embedded within its canonical record.

The collection contains documentary planning/review guidance, with no physical fabrication trials or
demonstrated transfer benefit. Source copies, observations and cases can overlap; record counts are not
independent trial counts. Review applicability and evidence before use. Case context is retained in
[dated closet memories](../memories/rob-closet.json), while [FabSync memories](../memories/fabsync.json)
record workflow and ownership context.

'''
    for entry in index['lessons']:
        if not entry['lesson_id'].startswith(('RC-', 'FS-L-RC-')):
            continue
        lesson = json.loads((ROOT / entry['record_file']).read_text())
        guide += f"## {lesson['lesson_id']}: {lesson['title']}\n\n"
        guide += f"[Canonical record]({lesson['lesson_id']}.json), version {lesson['version']}.\n\n"
        guide += lesson['claim'] + '\n\n**Action:** ' + lesson['future_action'] + '\n\n'
        guide += '**Applies when:** ' + '; '.join(lesson['applies_when']) + '\n\n'
        if lesson.get('detailed_checks'):
            guide += '**Detailed checks:**\n\n'
            guide += ''.join('- ' + check['action'] + '\n' for check in lesson['detailed_checks']) + '\n'
        guide += '**Quality:** ' + lesson['quality_statement'] + '\n\n'
        guide += '**Limits:** ' + ' '.join(lesson['does_not_establish']) + '\n\n'
        source_ids = dict.fromkeys(ref['source_id'] for ref in lesson['source_references'])
        guide += '**Evidence:** ' + ', '.join(
            f"[{source_id}](../{sources[source_id]['snapshot_path']})" for source_id in source_ids
        ) + '.\n\n'
    return guide.rstrip() + '\n'


if __name__ == '__main__':
    (ROOT / 'lessons/rob-closet.md').write_text(render())
