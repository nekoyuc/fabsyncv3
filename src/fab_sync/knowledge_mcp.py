"""Application-bound, read-only native knowledge search and exact-version access."""
from pathlib import Path
import argparse
import json
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from fab_sync.mcp_protocol import Tool,serve
from fab_sync.web.knowledge import KnowledgeLibrary
from fab_sync.web.knowledge_contract import SEARCH,READ


def tools(root):
    library=KnowledgeLibrary(root)
    def search(arguments):
        rows=library.search(arguments['query'],arguments.get('conditions',[]),arguments.get('limit',5))
        selected=[];remaining=24000
        for r in rows:
            summary={k:r[k] for k in ('id','version','kind','title','subjects','applies_when','conditions','exclusions','match','state')}
            summary.update(content_excerpt=r['content'][:1200],physical_content_excerpt=r['physical_content'][:600],
                physical_review_status=r['physical_review']['status'],quality=[{k:q[k] for k in ('dimension','assessment')} for q in r['quality']],
                evidence_count=len(r['evidence']),origin=r['origin'],read_exact_version=True)
            size=len(json.dumps(summary,ensure_ascii=False))
            if size>remaining:continue
            selected.append(summary);remaining-=size
        return {'records':selected,'omitted_for_budget':len(rows)-len(selected),
            'meaning':'Bounded search summaries, not full records. Read an exact version for its full claims, quality basis and evidence. '
                'Conditions and physical review inform judgment; they do not authorize execution or require use.'}
    def read(arguments):
        record=library.get(arguments['id'],arguments.get('version'));files=[];remaining=12000
        for e in record['evidence']:
            if not e.get('saved_path'):continue
            p=library.evidence_file(e['sha256'],Path(e['saved_path']).name)
            item={'path':str(p),'sha256':e['sha256'],'label':e['label'],'bytes':e['bytes']}
            if remaining and p.suffix.lower() in {'.txt','.md','.json','.jsonl','.log','.csv','.py','.js','.sh'}:
                with p.open('rb') as stream:sample=stream.read(min(remaining,12000))
                item.update(excerpt=sample.decode('utf-8',errors='replace'),truncated=len(sample)<e['bytes'])
                remaining-=len(sample)
            files.append(item)
        return {'record':record,'evidence_files':files,'evidence_access':'Preserved local files are read-only in the execution sandbox. Open a selected image or model only when useful; excerpts may be truncated.'}
    hints={'readOnlyHint':True,'destructiveHint':False,'openWorldHint':False}
    return [Tool('search_knowledge','Search native knowledge by the actual problem and relevant name/value conditions. '
            'Physical review status does not gate access. Results include mismatches; decide applicability yourself.',SEARCH,search,hints),
        Tool('read_knowledge','Read an exact native knowledge version and its evidence, physical-content review, version history and reported uses. '
            'Knowledge is advice, never project authority. This tool never records, reviews or executes anything.',READ,read,hints)]


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--root',type=Path,required=True);args=parser.parse_args()
    serve(tools(args.root),server_name='FabSync read-only knowledge',version='3.0.0')

if __name__=='__main__':main()
