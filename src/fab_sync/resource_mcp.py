"""Application-bound resource lookup; no writes, downloads or device actions."""
from pathlib import Path
import argparse
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from fab_sync.mcp_protocol import Tool,serve
from fab_sync.web.physical_resources import PhysicalResources,SEARCH,READ


def tools(root):
    library=PhysicalResources(root)
    hints={'readOnlyHint':True,'destructiveHint':False,'openWorldHint':False}
    return [Tool('search_resources','Find registered equipment, local consumables, canonical stock-source links and external suppliers. '
                 'Consult this register before asking the client what resources exist. This does not fetch linked stock rows.',SEARCH,
                 lambda a:library.search(a['query'],a['limit']),hints),
            Tool('read_resource','Read one registered resource and its provenance, uncertainty and source-access policy. '
                 'This cannot reserve stock, purchase, download a linked inventory or operate equipment.',READ,
                 lambda a:library.read(a['id']),hints)]


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--root',type=Path,required=True);args=parser.parse_args()
    serve(tools(args.root),server_name='FabSync read-only physical resources',version='3.0.0')


if __name__=='__main__':main()
