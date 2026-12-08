#!/usr/bin/env python3
from pathlib import Path
import argparse, json
from datetime import datetime
from reportlab.pdfgen import canvas
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4, landscape
from pypdf import PdfReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
ap=argparse.ArgumentParser(description='Build a minimal, bordered-grid PDF from the 27-view model manifest.')
ap.add_argument('--work-dir',required=True,type=Path)
ap.add_argument('--output',required=True,type=Path)
ap.add_argument('--font',required=True,type=Path,help='Readable TrueType font, e.g. LiberationSans-Regular.ttf')
ap.add_argument('--date',default=datetime.now().strftime('%Y-%m-%d'))
args=ap.parse_args()
try:
 datetime.strptime(args.date,'%Y-%m-%d')
except ValueError:
 ap.error('--date must be YYYY-MM-DD')
if len(args.date)!=10:
 ap.error('--date must be YYYY-MM-DD')
pdfmetrics.registerFont(TTFont('PreviewSans',str(args.font.resolve())))
WORK=args.work_dir.resolve()
views=json.loads((WORK/'views.json').read_text())
expected={'hero','top','bottom'} | {f'level_{a:03d}' for a in range(0,360,30)} | {f'{g}_{a:03d}' for g in ['upper','lower'] for a in range(0,360,60)}
if len(views)!=27 or {v['name'] for v in views}!=expected:
 ap.error('Expected the default 27-view manifest; adapt the grid for a custom view set.')
for v in views:
 if not (WORK/'renders'/f"{v['name']}.png").is_file():
  ap.error(f"Missing render: {v['name']}")
views.sort(key=lambda v: (['hero','level','upper','lower','axial'].index(v['group']),v['azimuth'], -v['elevation']))
pdf=args.output.resolve()
pdf.parent.mkdir(parents=True,exist_ok=True)
W,H=landscape(A4)
c=canvas.Canvas(str(pdf),pagesize=(W,H));c.setTitle('All-angle Model Preview');c.setAuthor('Codex')
date=args.date
def label(x,y,s,size=11,color='#42574E'):
 c.setFillColor(HexColor(color));c.setFont('PreviewSans',size);c.drawCentredString(x,y,s)
def image(name,x,y,s):c.drawImage(str(WORK/'renders'/f'{name}.png'),x,y,s,s)
def finish():
 label(W/2,15,'Date: '+date,8,'#7A807D');c.showPage()
def card(name,title,x,y,w,h):
 band=30
 c.setFillColor(HexColor('#FFFFFF'));c.rect(x,y,w,h,fill=1,stroke=0)
 s=min(w-12,h-band-8)
 image(name,x+(w-s)/2,y+band+(h-band-s)/2,s)
 c.setFillColor(HexColor('#EFF4F1'));c.rect(x,y,w,band,fill=1,stroke=0)
 c.setStrokeColor(HexColor('#D6E0DA'));c.setLineWidth(.7)
 c.rect(x,y,w,h,fill=0,stroke=1);c.line(x,y+band,x+w,y+band)
 label(x+w/2,y+10,title)
left=28;bottom=37;top=H-22;gap=14
card('hero','Front angle',left,bottom,W-2*left,top-bottom)
finish()
level_names=['Front','Front right 1','Front right 2','Right side','Back right 1','Back right 2','Back','Back left 1','Back left 2','Left side','Front left 1','Front left 2']
sloped_names=['Front','Front right','Back right','Back','Back left','Front left']
def view_name(v):
 if v['group']=='level':return level_names[v['azimuth']//30]
 if v['group'] in ('upper','lower'):
  side=sloped_names[v['azimuth']//60]
  return side+' · '+('From above' if v['group']=='upper' else 'From below')
 return {'hero':'Front angle','top':'Top','bottom':'Bottom'}[v['name']]
def grid(items):
 cw=(W-2*left-2*gap)/3;ch=(top-bottom-gap)/2
 for i,v in enumerate(items):
  x=left+(i%3)*(cw+gap);y=top-(i//3+1)*ch-(i//3)*gap
  card(v['name'],view_name(v),x,y,cw,ch)
 finish()
level=[v for v in views if v['group']=='level']
grid(level[:6]);grid(level[6:])
grid([v for v in views if v['group']=='upper'])
grid([v for v in views if v['group']=='lower'])
cw=(W-2*left-gap)/2
for i,name in enumerate(['top','bottom']):card(name,name.title(),left+i*(cw+gap),bottom,cw,top-bottom)
finish();c.save()
r=PdfReader(pdf);assert len(r.pages)==6
for i,p in enumerate(r.pages):
 assert len(p.images)==[1,6,6,6,6,2][i]
 t=p.extract_text();assert 'Date: '+date in t
 assert not any(s in t.lower() for s in ['production','azimuth','elevation','horizontal','°'])
print('Verified: 6 pages, 27 images; simple view names and Date footer.')
print(pdf)
