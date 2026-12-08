"""Small native content contract; no publication or required learning stages."""
from .agents import obj,array
S={'type':'string'}
PAIR=obj({'name':S,'value':S})
EVIDENCE=array(obj({'kind':{'type':'string','enum':['artifact','document','task','knowledge','evidence']},'target':S,'label':S,'physical':{'type':'boolean'}}))
CONTENT={
    'kind':{'type':'string','enum':['memory','observation','case','lesson']},
    'title':S,'content':S,'physical_content':S,'subjects':array(S),'applies_when':S,'conditions':array(PAIR),
    'exclusions':S,'quality':array(obj({'dimension':S,'assessment':S,'basis':S})),
    'evidence':EVIDENCE,'state':{'type':'string','enum':['active','retired']}}
ACTIONS={
    'knowledge_update':obj({'id':{'anyOf':[S,{'type':'null'}]},'expected_version':{'type':'integer','minimum':0},**CONTENT}),
    'knowledge_use':obj({'record_id':S,'record_version':{'type':'integer','minimum':1},
        'mode':{'type':'string','enum':['applied','adapted','not_used']},'decision':S,
        'outcome':{'type':'string','enum':['helpful','neutral','harmful','unknown']},
        'finding':S,'physical_content':S,'evidence':EVIDENCE})}
SEARCH=obj({'query':S,'conditions':array(PAIR),'limit':{'type':'integer','minimum':1,'maximum':20}})
READ=obj({'id':S,'version':{'anyOf':[{'type':'integer','minimum':1},{'type':'null'}]}})
