"""Read-only operational resource facts and canonical source references."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import re

POLICY=('Consult registered equipment and stock sources before requesting the same information from the client. '
        'Ownership is not current availability, configuration, readiness or permission to operate. '
        'Empty local stock records mean unknown local quantities, not unavailable stock. '
        'Respect each linked source policy; online-only stock rows must not be downloaded, mirrored or cached. '
        'Resource records describe available options; they do not authorize purchases, reservations or physical work.')
SEARCH={'type':'object','properties':{'query':{'type':'string'},'limit':{'type':'integer','minimum':1,'maximum':20}},
        'required':['query','limit'],'additionalProperties':False}
READ={'type':'object','properties':{'id':{'type':'string'}},'required':['id'],'additionalProperties':False}
GROUPS={'equipment':('internal_resources','equipment'),
        'consumable':('internal_resources','consumables','items'),
        'stock_source':('internal_resources','consumables','sources'),
        'external':('external_resources',)}


class PhysicalResources:
    def __init__(self,root):self.path=Path(root)/'state/inventory.json'

    def snapshot(self):
        empty={'schema_version':3,'internal_resources':{'equipment':{},'consumables':{'items':{},'reservations':{},'sources':{}}},'external_resources':{}}
        try:
            with self.path.open('rb') as stream:raw=stream.read(2_000_001)
            if len(raw)>2_000_000:raise ValueError('Resource register exceeds its read budget.')
            value=json.loads(raw)
            if not isinstance(value,dict) or not isinstance(value.get('internal_resources'),dict) or not isinstance(value.get('external_resources'),dict):
                raise ValueError('Resource register needs internal_resources and external_resources groups.')
            for keys in GROUPS.values():
                group=value
                for key in keys:group=group.get(key,{}) if isinstance(group,dict) else None
                if not isinstance(group,dict) or any(not re.fullmatch(r'[A-Za-z0-9_-]{1,100}',k) or not isinstance(r,dict) for k,r in group.items()):
                    raise ValueError('Resource groups contain keyed records.')
            return value,{'available':True,'revision':hashlib.sha256(raw).hexdigest(),'updated_at':value.get('updated_at'),'error':None}
        except FileNotFoundError:
            return empty,{'available':False,'revision':None,'updated_at':None,'error':'No shared physical-resource register is configured; availability is unknown.'}
        except (OSError,ValueError) as exc:
            return empty,{'available':False,'revision':None,'updated_at':None,'error':'Physical-resource register could not be read: '+str(exc)[:300]}

    @staticmethod
    def records(value):
        rows=[]
        for kind,keys in GROUPS.items():
            group=value
            for key in keys:group=group.get(key,{})
            for key,record in group.items():
                rows.append({'id':kind+'/'+key,'kind':kind,'record':deepcopy(record)})
        return rows

    def search(self,query='',limit=5):
        if not isinstance(query,str) or len(query)>4000:raise ValueError('Use a resource inquiry of at most 4,000 characters.')
        if type(limit) is not int or not 1<=limit<=20:raise ValueError('Select between 1 and 20 resources.')
        value,status=self.snapshot();rows=self.records(value);terms=set(re.findall(r'[a-z0-9]+',query.lower()))
        ranked=[]
        for row in rows:
            record=row['record'];haystack=json.dumps(row,ensure_ascii=False).lower()
            score=sum(term in haystack for term in terms)
            if terms and not score:continue
            summary={k:record[k] for k in ('name','category','summary','quantity_owned','availability','configuration_status','recorded_on',
                        'quantity','unit','url','canonical','access_mode','download_policy','instructions') if k in record}
            # Results are bounded; read_resource supplies the selected full record.
            summary={k:(v[:1400] if isinstance(v,str) else v) for k,v in summary.items()}
            ranked.append((score,{'id':row['id'],'kind':row['kind'],**summary}))
        # Equally relevant owned resources/source links precede outside sourcing.
        ranked.sort(key=lambda r:(-r[0],r[1]['kind']=='external',r[1]['id']));selected=[];remaining=14000
        for _,row in ranked[:limit]:
            size=len(json.dumps(row,ensure_ascii=False))
            if size>remaining:continue
            selected.append(row);remaining-=size
        return {'register':status,'records':selected,'total_records':len(rows),'matching_records':len(ranked),
                'omitted':len(ranked)-len(selected),'policy':POLICY}

    def read(self,identity):
        if not isinstance(identity,str) or not re.fullmatch(r'(equipment|consumable|stock_source|external)/[A-Za-z0-9_-]{1,100}',identity):
            raise ValueError('Use an exact registered resource ID returned by search_resources.')
        value,status=self.snapshot()
        if not status['available']:raise ValueError(status['error'])
        row=next((r for r in self.records(value) if r['id']==identity),None)
        if row is None:raise FileNotFoundError('Resource is not registered: '+identity)
        if len(json.dumps(row,ensure_ascii=False))>32000:raise ValueError('The selected resource exceeds its read budget.')
        return {'register':status,'resource':row,'policy':POLICY}


def selection(root,state,job):
    owner=state.get('outcomes',{}).get(job.get('outcome_key'),{})
    query=' '.join(str(v or '') for v in (state.get('brief'),job.get('prompt'),owner.get('title'),owner.get('purpose')))
    return PhysicalResources(root).search(query[:4000],limit=5)
