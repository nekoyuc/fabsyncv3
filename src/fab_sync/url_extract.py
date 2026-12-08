"""Standalone stdlib HTML-to-text & structured product extractor; executed only inside the sandbox."""
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit
import json
import re
import sys

PRODUCT_META_KEYS={
    'og:title','og:description','og:type','og:url','og:site_name',
    'product:price:amount','product:price:currency','product:availability',
    'product:brand','product:retailer_item_id','product:condition',
    'twitter:data1','twitter:label1','twitter:data2','twitter:label2',
}
CHROME_TAGS={'header','nav','footer','aside'}
PREFERRED_EXT=re.compile(r'\.(pdf|step|stp|iges|igs|dxf|stl|3mf|csv|png|jpe?g|gif|webp|svg|mp4|webm|mov)(?:[?#]|$)',re.I)


def _clean(text,limit=500):
    return re.sub(r'\s+',' ',str(text or '')).strip()[:limit]


def _normalize_offers(raw):
    items=raw if isinstance(raw,list) else ([raw] if isinstance(raw,dict) else [])
    offers=[]
    for item in items[:10]:
        if not isinstance(item,dict):continue
        entry={}
        for src,dst in (('price','price'),('lowPrice','low_price'),('highPrice','high_price'),
                        ('priceCurrency','currency'),('availability','availability'),
                        ('sku','sku'),('url','url'),('itemCondition','condition')):
            val=item.get(src)
            if val not in (None,''):
                entry[dst]=_clean(val,200)
        seller=item.get('seller')
        if isinstance(seller,dict) and seller.get('name'):entry['seller']=_clean(seller['name'],120)
        elif isinstance(seller,str) and seller.strip():entry['seller']=_clean(seller,120)
        if entry:offers.append(entry)
    return offers


def _collect_json_ld_products(node,out):
    if len(out)>=8:return
    if isinstance(node,list):
        for item in node[:40]:_collect_json_ld_products(item,out)
        return
    if not isinstance(node,dict):return
    if '@graph' in node:_collect_json_ld_products(node['@graph'],out)
    kind=node.get('@type')
    kinds=kind if isinstance(kind,list) else ([kind] if isinstance(kind,str) else [])
    lower={str(k).lower() for k in kinds}
    if lower & {'product','productgroup','individualproduct','productmodel'}:
        entry={}
        for src,dst in (('name','name'),('sku','sku'),('mpn','mpn'),('gtin','gtin'),
                        ('gtin13','gtin13'),('gtin12','gtin12'),('productID','product_id'),
                        ('model','model'),('color','color'),('material','material'),
                        ('size','size'),('description','description'),('url','url')):
            val=node.get(src)
            if val not in (None,''):entry[dst]=_clean(val,400 if dst=='description' else 200)
        brand=node.get('brand')
        if isinstance(brand,dict) and brand.get('name'):entry['brand']=_clean(brand['name'],120)
        elif isinstance(brand,str) and brand.strip():entry['brand']=_clean(brand,120)
        for dim in ('width','height','depth','weight'):
            val=node.get(dim)
            if isinstance(val,dict):
                v=val.get('value');u=val.get('unitText') or val.get('unitCode') or ''
                if v not in (None,''):entry[dim]=_clean(f'{v} {u}',80)
            elif val not in (None,''):entry[dim]=_clean(val,80)
        offers=_normalize_offers(node.get('offers'))
        if offers:entry['offers']=offers
        props=node.get('additionalProperty')
        if isinstance(props,list):
            kv={}
            for p in props[:30]:
                if isinstance(p,dict) and p.get('name') and p.get('value') not in (None,''):
                    kv[_clean(p['name'],100)]=_clean(p['value'],200)
            if kv:entry['properties']=kv
        variants=node.get('hasVariant')
        if isinstance(variants,list):
            vlist=[]
            for v in variants[:20]:
                if isinstance(v,dict):
                    vo=_normalize_offers(v.get('offers'))
                    vlist.append({k:val for k,val in {
                        'name':_clean(v.get('name'),160),'sku':_clean(v.get('sku'),80),
                        'size':_clean(v.get('size'),80),'color':_clean(v.get('color'),80),
                        'price':vo[0].get('price') if vo else None,
                        'availability':vo[0].get('availability') if vo else None,
                    }.items() if val})
            if vlist:entry['variants']=vlist
        if entry:out.append(entry)


class Page(HTMLParser):
    def __init__(self,url):
        super().__init__(convert_charrefs=True)
        self.url=url;self.skip=[];self.text=[];self.main_text=[];self.links=[];self.media=[]
        self.anchor=None;self.title=[];self.in_title=False;self.chrome_depth=0
        self.in_json_ld=False;self.json_ld_buf=[];self.json_ld_raw=[]
        self.meta={};self.selected_variants=[]
        self.current_select=None;self.in_selected_option=False;self.option_buf=[]
        self.tables=[];self._table=None;self._row=None;self._cell=None;self._cell_is_th=False
        self.dls=[];self._dl=None;self._dt=None;self._dd=None

    def handle_starttag(self,tag,attrs):
        attrs=dict(attrs)
        if tag=='script':
            stype=(attrs.get('type') or '').split(';')[0].strip().lower()
            if stype=='application/ld+json' and len(self.json_ld_raw)<12:
                self.in_json_ld=True;self.json_ld_buf=[]
            self.skip.append(tag);return
        if tag in {'style','noscript','template','svg'}:
            self.skip.append(tag);return
        if tag=='title':self.in_title=True
        if tag=='meta':
            key=(attrs.get('property') or attrs.get('name') or '').strip().lower()
            content=(attrs.get('content') or '').strip()
            if key in PRODUCT_META_KEYS and content and key not in self.meta:
                self.meta[key]=_clean(content,300)
        if self.skip:return
        if tag in CHROME_TAGS:self.chrome_depth+=1
        if tag=='select':
            self.current_select=_clean(attrs.get('aria-label') or attrs.get('name') or attrs.get('id') or 'select',100)
        elif tag=='option' and self.current_select is not None and 'selected' in attrs:
            self.in_selected_option=True;self.option_buf=[]
        elif tag=='input' and (attrs.get('type') or '').lower() in {'radio','checkbox'} and 'checked' in attrs:
            label=_clean(attrs.get('aria-label') or attrs.get('name') or attrs.get('id') or '',100)
            val=_clean(attrs.get('value') or 'checked',100)
            if (label or val) and len(self.selected_variants)<20:
                self.selected_variants.append({'control':label or 'input','value':val})
        if tag=='table' and self._table is None and len(self.tables)<12:
            self._table={'headers':[],'rows':[]}
        elif tag=='tr' and self._table is not None:
            self._row=[];self._row_th=[]
        elif tag in {'td','th'} and self._row is not None:
            self._cell=[];self._cell_is_th=(tag=='th')
        elif tag=='dl' and self._dl is None and len(self.dls)<12:
            self._dl=[]
        elif tag=='dt' and self._dl is not None:
            self._dt=[]
        elif tag=='dd' and self._dl is not None:
            self._dd=[]
        if tag in {'img','video','audio','source','track','iframe','object','embed'}:
            raw=attrs.get('src') or attrs.get('data-src') or attrs.get('data')
            if raw:
                target=urljoin(self.url,raw)
                try:u=urlsplit(target)
                except ValueError:u=None
                if u and u.scheme in {'http','https'} and u.hostname and u.username is None:
                    self.media.append({'kind':tag,'url':target,'alt':(attrs.get('alt') or attrs.get('title') or '')[:300],
                        'selector':'[src='+json.dumps(attrs['src'])+']' if attrs.get('src') else None})
        if tag=='a' and attrs.get('href'):
            target=urljoin(self.url,attrs['href'])
            try:u=urlsplit(target)
            except ValueError:return
            if len(target)<=8192 and u.scheme in {'http','https'} and u.hostname and u.username is None:
                self.anchor={'url':target,'text':''};self.links.append(self.anchor)
        if tag in {'p','div','section','article','li','br','tr','h1','h2','h3','h4'}:
            self.text.append('\n')
            if self.chrome_depth==0:self.main_text.append('\n')

    def handle_endtag(self,tag):
        if tag=='title':self.in_title=False
        if self.skip:
            if tag==self.skip[-1]:
                self.skip.pop()
                if tag=='script' and self.in_json_ld:
                    self.in_json_ld=False
                    raw=''.join(self.json_ld_buf).strip()
                    if raw and len(raw)<=200000:self.json_ld_raw.append(raw)
                    self.json_ld_buf=[]
            return
        if tag in CHROME_TAGS and self.chrome_depth>0:self.chrome_depth-=1
        if tag=='option' and self.in_selected_option:
            self.in_selected_option=False
            label=_clean(''.join(self.option_buf),160)
            if label and len(self.selected_variants)<20:
                self.selected_variants.append({'control':self.current_select or 'select','value':label})
            self.option_buf=[]
        elif tag=='select':self.current_select=None
        if tag in {'td','th'} and self._cell is not None and self._row is not None:
            text=_clean(''.join(self._cell),240)
            self._row.append(text);self._row_th.append(self._cell_is_th);self._cell=None
        elif tag=='tr' and self._row is not None and self._table is not None:
            if any(self._row):
                if not self._table['headers'] and not self._table['rows'] and all(self._row_th) and len(self._row)>1:
                    self._table['headers']=self._row[:12]
                elif len(self._table['rows'])<60:
                    self._table['rows'].append(self._row[:12])
            self._row=None
        elif tag=='table' and self._table is not None:
            if self._table['rows']:self.tables.append(self._table)
            self._table=None
        elif tag=='dt' and self._dt is not None and self._dl is not None:
            k=_clean(''.join(self._dt),160)
            if k:self._dl.append([k,''])
            self._dt=None
        elif tag=='dd' and self._dd is not None and self._dl is not None:
            v=_clean(''.join(self._dd),300)
            if v and self._dl:
                self._dl[-1][1]=(self._dl[-1][1]+'; '+v).lstrip('; ')[:300]
            self._dd=None
        elif tag=='dl' and self._dl is not None:
            pairs={k:v for k,v in self._dl[:40] if k and v}
            if pairs:self.dls.append(pairs)
            self._dl=None
        if tag=='a':self.anchor=None
        if tag in {'p','div','section','article','li','tr','h1','h2','h3','h4'}:
            self.text.append('\n')
            if self.chrome_depth==0:self.main_text.append('\n')

    def handle_data(self,data):
        if self.in_json_ld:
            if sum(len(s) for s in self.json_ld_buf)<200000:self.json_ld_buf.append(data)
            return
        if self.in_title:self.title.append(data)
        if self.skip:return
        self.text.append(data)
        if self.chrome_depth==0:self.main_text.append(data)
        if self.in_selected_option:self.option_buf.append(data)
        if self._cell is not None:self._cell.append(data)
        if self._dt is not None:self._dt.append(data)
        if self._dd is not None:self._dd.append(data)
        if self.anchor is not None:self.anchor['text']+=data


def _collapse(chunks):
    lines=[re.sub(r'\s+',' ',line).strip() for line in ''.join(chunks).splitlines()]
    return '\n'.join(line for line in lines if line)


def extract(html,url):
    page=Page(url);page.feed(html)
    text=_collapse(page.text)
    main_text=_collapse(page.main_text)
    seen=set();links=[]
    for link in page.links:
        if link['url'] in seen:continue
        seen.add(link['url']);links.append({'url':link['url'],'text':re.sub(r'\s+',' ',link['text']).strip()[:250]})
    preferred=[l for l in links if PREFERRED_EXT.search(l['url'])]
    links=preferred+[l for l in links if l not in preferred]
    json_ld=[]
    for raw in page.json_ld_raw:
        try:parsed=json.loads(raw)
        except ValueError:continue
        _collect_json_ld_products(parsed,json_ld)
    product_data={}
    if json_ld:product_data['json_ld']=json_ld
    if page.meta:product_data['meta']=page.meta
    if page.selected_variants:product_data['selected_variants']=page.selected_variants
    if page.tables:product_data['spec_tables']=page.tables[:8]
    if page.dls:product_data['spec_lists']=page.dls[:8]
    result={'title':''.join(page.title).strip()[:500],'text':text[:60000],
            'text_truncated':len(text)>60000,'links':links[:200],'media':page.media[:200]}
    if main_text and main_text!=text:result['main_text']=main_text[:60000]
    if product_data:result['product_data']=product_data
    return result


if __name__=='__main__':
    request=json.load(sys.stdin)
    print(json.dumps(extract(request['html'],request['url'])))
