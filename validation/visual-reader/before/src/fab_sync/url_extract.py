"""Standalone stdlib HTML-to-text worker; executed only inside the sandbox."""
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit
import json
import re
import sys


class Page(HTMLParser):
    def __init__(self,url):
        super().__init__(convert_charrefs=True)
        self.url=url;self.skip=[];self.text=[];self.links=[];self.anchor=None;self.title=[];self.in_title=False
    def handle_starttag(self,tag,attrs):
        attrs=dict(attrs)
        if tag in {'script','style','noscript','template','svg'}:self.skip.append(tag)
        if tag=='title':self.in_title=True
        if self.skip:return
        if tag=='a' and attrs.get('href'):
            target=urljoin(self.url,attrs['href'])
            try:u=urlsplit(target)
            except ValueError:return
            if len(target)<=8192 and u.scheme in {'http','https'} and u.hostname and u.username is None:
                self.anchor={'url':target,'text':''};self.links.append(self.anchor)
        if tag in {'p','div','section','article','li','br','tr','h1','h2','h3','h4'}:self.text.append('\n')
    def handle_endtag(self,tag):
        if tag=='title':self.in_title=False
        if self.skip:
            if tag==self.skip[-1]:self.skip.pop()
            return
        if tag=='a':self.anchor=None
        if tag in {'p','div','section','article','li','tr','h1','h2','h3','h4'}:self.text.append('\n')
    def handle_data(self,data):
        if self.in_title:self.title.append(data)
        if self.skip:return
        self.text.append(data)
        if self.anchor is not None:self.anchor['text']+=data


def extract(html,url):
    page=Page(url);page.feed(html)
    lines=[re.sub(r'\s+',' ',line).strip() for line in ''.join(page.text).splitlines()]
    text='\n'.join(line for line in lines if line)
    seen=set();links=[]
    for link in page.links:
        if link['url'] in seen:continue
        seen.add(link['url']);links.append({'url':link['url'],'text':re.sub(r'\s+',' ',link['text']).strip()[:250]})
    return {'title':''.join(page.title).strip()[:500],'text':text[:60000],
            'text_truncated':len(text)>60000,'links':links[:150]}


if __name__=='__main__':
    request=json.load(sys.stdin)
    print(json.dumps(extract(request['html'],request['url'])))
