"""Model B bench fixture, revision F2. Units mm. Parametric constructive solids.
Run: python3 fixture.py (numpy + standard library). Writes an editable mesh
interchange 3MF and the independent build-object transforms. The delivered
Bambu project adds the explicit profiles and reviewed paths. No device I/O.
Coordinates in use: x along board from white socket; +y toward lens; z up.
Boxes use x0,x1,y0,y1,z0,z1. Order matters: cuts subtract earlier material.
"""
from pathlib import Path
import numpy as np, itertools, json, zipfile, hashlib
from collections import Counter
import xml.etree.ElementTree as E
D=Path(__file__).resolve().parent
class Solid:
    def __init__(self,name):self.name=name;self.ops=[]
    def box(self,*q,add=True):
        assert len(q)==6 and all(q[2*i]<q[2*i+1] for i in range(3)),q
        self.ops.append((add,list(q)));return self
    def cut(self,*q):return self.box(*q,add=False)
    def mesh(self):
        ax=[np.array(sorted({round(q[j],5) for _,q in self.ops for j in (2*i,2*i+1)})) for i in range(3)]
        mid=np.meshgrid(*[(a[:-1]+a[1:])/2 for a in ax],indexing='ij')
        v=np.zeros(mid[0].shape,dtype=bool)
        for add,q in self.ops:
            inside=np.ones_like(v)
            for i in range(3):inside &= (q[2*i]<mid[i])&(mid[i]<q[2*i+1])
            v[inside]=add
        vert=[];vi={};tri=[]
        for dim in range(3):
            for side in (-1,1):
                nxt=np.roll(v,-side,axis=dim);s=[slice(None)]*3;s[dim]=-1 if side==1 else 0;nxt[tuple(s)]=False
                for idx in np.argwhere(v & ~nxt):
                    pts=[]
                    for da,db in ((0,0),(1,0),(1,1),(0,1)):
                        p=idx.copy();p[dim]+=int(side==1);p[(dim+1)%3]+=da;p[(dim+2)%3]+=db
                        pt=tuple(float(a[n]) for a,n in zip(ax,p))
                        if pt not in vi:vi[pt]=len(vert);vert.append(pt)
                        pts.append(vi[pt])
                    if side<0:pts=pts[::-1]
                    tri.extend([(pts[0],pts[1],pts[2]),(pts[0],pts[2],pts[3])])
        edges=Counter(tuple(sorted((a,b))) for t in tri for a,b in zip(t,t[1:]+t[:1]));assert all(i==2 for i in edges.values()),(self.name,Counter(edges.values()))
        # Connected volume via flood fill (avoids treating two disjoint watertight
        # bodies as one printable part).
        from scipy.ndimage import label
        assert label(v)[1]==1,self.name
        vol=(v*np.einsum('i,j,k->ijk',*[np.diff(a) for a in ax])).sum()
        return np.array(vert),np.array(tri),float(vol)
# Lower stand: continuous outer land and central load-bearing web; through
# opening below the lens nose lets one see a lens-first descent. No desk anchors.
Z=2.4; boardL,boardH,boardT=60.2,8.5,1.0
B=Solid('01 Bench frame - K sills and rear edge stop')
B.box(-52,68,-32,38,0,Z).cut(-46,62,-26,32,-1,3)
B.box(-6,67,-23,25,0,Z).cut(22,35,-5,7,-1,3)
B.box(-52,-5,-9,-3,0,Z)
# P loads from UNDER the empty frame. Flared underside heels key into matching
# stepped windows. The bench closes the exit: losing the P bolt cannot send the
# fork upward into the board. The register is an intentional sliding clearance.
B.cut(13.8,49.2,10.8,21.2,-.1,2.5)
for x in (18,45): B.cut(x-2.2,x+2.2,-2.8,12,-.1,2.5)
for j in range(10):
    depth=1.9-.18*j
    B.cut(28.8,37.2,10.8-depth,21.2+depth,-.1,(j+1)*.2)
# K floor + lips on two bands, independent of P.
for x in (11.5,52.5):
    B.box(x-1.5,x+1.5,-2.5,3.5,Z,4.6)
    B.box(x-1.5,x+1.5,-2.5,-.30,4.6,6.6).box(x-1.5,x+1.5,1.30,3.5,4.6,6.6)
# Plug end: full-depth middle spine stops at +0.40; +0.80 only at outer
# corners. Far stop can span entire laminate thickness.
B.box(-2.7,-.5,-3,.40,Z,15.2).box(-2.7,-.5,.38,.80,Z,5.2)
# Ease out the upper lip in printable increments rather than leaving its
# first corner trace over air. Full corner reach is attained at z14.2.
for j in range(1,6):B.box(-2.7,-.5,.38,.40+.08*j,13.2+.2*j,15.2)
# Short return on the BACK only: under backward yaw/roll the plug could reach
# the fence before the board. These two relieved end guides limit that motion;
# their lands on the real board must be justified, never inferred from this proxy.
# The rib is behind the board; only the shallow upper/lower rear cheeks approach.
B.box(-2.7,2.4,-3,-1.75,Z,15.2).box(-.6,2.4,-1.76,-.28,Z,6.4)
for j in range(1,9):B.box(-.6,2.4,-1.76,-1.75+1.47*j/8,11.0+.2*j,15.2)
B.box(60.7,63,-3,3.6,Z,15.2)
# Two keyed tower-and-sleeve registers. Crossbars pass through both towers
# and both sleeve walls, never through the PCB. Slot roofs are short bridges.
for x in (11.5,52.5):
    B.box(x-2.5,x+2.5,-20.3,-10.7,Z,14)
    B.cut(x-3,x+3,-18.4,-12.6,10.2,12.8)
# P base-sided registration where the primary fork drops in. Long rearward
# faces of P fingers remain unobstructed. Hard stops set position, not squeeze.
for lo,hi in [(8,11),(49.2,53.2)]:
    B.box(lo,hi,11.0,21.0,Z,10.6)
    B.cut(lo-.1,hi+.1,13.1,18.9,6.4,9.0)
B.box(11,13.8,11.0,21.0,Z,4.8).box(28,36,9.0,10.8,Z,5.0).box(25,40,21.2,23.2,Z,5.0)
P=Solid('02 Primary fork - two edge seats')
P.box(14,49,11,21,0,5)
for j in range(9):
    depth=1.72-.18*j
    P.box(29,37,11-depth,21+depth,0,(j+1)*.2)
for x in (18,45):
    P.box(x-2,x+2,-2.6,13,0,5)
    for y0,y1 in [(-2.6,-.20),(1.20,3.6)]:P.box(x-2,x+2,y0,y1,5,5.6)
for lo,hi,zt in [(15,21,13.8),(42,48,10.6)]:
    P.box(lo,hi,11.8,20.2,5,zt).cut(lo-1,hi+1,13.1,18.9,6.4,9.0)
G=Solid('03 Primary guide - single fork cap')
G.box(12.8,23.2,9.6,22.4,5.25,16.6).cut(14.8,21.2,11.6,20.4,5,13.8)
G.cut(12,24,13.1,18.9,6.4,9.0)
G.box(16,20,-2.4,11.0,13.8,16.6)
for a,b in [(-2.4,-.20),(1.20,3.4)]:G.box(16,20,a,b,11.8,13.8) # lengthen existing side guides, not the seated roof
K=Solid('04 Keeper bridge - twin fingers')
K.box(6.8,57.2,-22.6,-8.4,14,17.2)
for x in (11.5,52.5):
    K.box(x-4.7,x+4.7,-22.6,-8.4,8.4,14)
    K.cut(x-2.7,x+2.7,-20.5,-10.5,8.3,14)
    K.cut(x-5,x+5,-18.4,-12.6,10.4,13.0)
    K.box(x-1.5,x+1.5,-9,3.5,14,17.2)
    K.box(x-1.5,x+1.5,-2.5,-.3,11.4,14).box(x-1.5,x+1.5,1.3,3.5,11.4,14) # same guide planes; stay across edge during cap rock
# Two rear heels limit keeper roll on the existing outer rim, not the PCB.
# 0.20 nominal daylight with cap fully seated. Cap upside down places arms
# ON the bed; both feet grow vertically, without another bridge.
for x in (11.5,52.5):
    K.box(x-1.6,x+1.6,-31.6,-22.0,14.0,17.2)
    K.box(x-1.6,x+1.6,-31.6,-29.2,2.6,14.0)
# Cross-bolts & gravity cotters are integral to the kit. The crossing eye is
# OUTSIDE the final support; the pin head and inserted cotter block withdrawal.
def bolt(name,a,b,y,z):
    t=Solid(name); t.box(a,b+7,y-2.65,y+2.65,z,z+2.2)
    t.box(a-2.6,a,y-4.5,y+4.5,z-1.2,z+3.4) # headed bar; underside trimmed flush below for printing
    t.cut(b+1,b+3.8,y-1.40,y+1.40,z-.1,z+2.3)
    # keep underside flat in printing (no suspended shaft)
    # F2: keep a flat print underside. Remove one layer there, and
    # two layers along only the top middle, all the way to the lead-in.
    # Two 0.85-mm longitudinal lands maintain anti-lift registration out
    # near the supported ends of the roof. No new roof/support under a key.
    t.cut(a-3,b+8,y-5,y+5,z-2,z+.20)
    t.cut(a,b+7.1,y-1.80,y+1.80,z+1.80,z+2.21)
    return t
CB=bolt('05 K crossbolt - long',6.5,57.2,-15.5,10.5)
PB=bolt('06 P crossbolt - short',7.7,53.2,16,6.6)
def cot(name,b,y,z):
    t=Solid(name);t.box(b+1.30,b+3.5,y-1.1,y+1.1,z-2.4,z+2.2)
    t.box(b+.7,b+4.1,y-3.6,y+3.6,z+2.2,z+4.8);return t
CK=cot('07 K drop pin',57.2,-15.5,10.5);CP=cot('08 P drop pin',53.2,16,6.6)
# Detachable low saddle; station may be moved outboard along relaxed jacket.
# Backing a strip through twin slots is OPTIONAL for bench-side jacket relief.
# Rigid cap registers on the outside hard stops, never torqued onto the jacket.
J=Solid('09 Jacket saddle - independent bench foot')
J.box(-96,-70,-11,16,0,2.4).box(-92,-74,-5,11,2.4,5.0)
for a,b in [(-5,-1.5),(7.5,11)]:J.box(-92,-74,a,b,5,11.0)
for a,b in [(-8.8,-6.6),(12.3,14.5)]:J.cut(-89,-77,a,b,-1,2.5)
H=Solid('10 Saddle gate - lift off')
H.box(-93,-73,-7.4,13.4,11,13.4)
for a,b in [(-7.4,-5.24),(11.24,13.4)]:H.box(-93,-73,a,b,7,11)
for a,b in [(-94.4,-92.24),(-73.76,-71.6)]:
    for c,d in [(-7.4,-1.5),(7.5,13.4)]:H.box(a,b,c,d,8,13.4)
# Nonfunctional witness. Face-up print, full rear face on bed. The outboard
# support heel is part of the surrogate: stops before the rear stop at x=-2.7.
# This makes a 5.0 mm bridge at the plug without printing supports in its gap.
A=Solid('11 Model B DUMMY - lens plug and stub')
A.box(0,boardL,0,boardT,5,5+boardH)
A.box(23.15,31.75,1,6.65,4.95,13.55) # conservative 8.60 sq, 5.65 beyond component face
# socket nominal face body, then simulated mating tongue and breakout (not wiring)
A.box(0,4.9,1,4.1,5.75,12.75).box(-10,0,1,4.3,6.25,12.25)
A.box(-22,-8,1.2,3.9,7.65,10.85).box(-22,-5.0,0,1.55,7.8,10.7)
# Give every bridge line an outboard landing across the full tongue width;
# this extra printing heel stops at x=-5, well outside the exit stop.
A.box(-10,-5,0,1.5,6.25,12.25)
# The dummy has no through-board fasteners or functional connector;
# printed witnesses are for interference rejection only.
objects=[B,P,G,K,CB,PB,CK,CP,J,H,A]
# Disjoint single-plate placement in print orientation. Datum for item
# translation set below using center of final XY bounding box, bottom at z0.
I=np.eye(3);inv=np.diag([1,-1,-1]);face=np.array([[1,0,0],[0,0,-1],[0,1,0]])
place=[(I,150,131),(I,113,193),(inv,157,194),(inv,246,136),(I,118,222),(I,121,241),
       (inv,173,220),(inv,188,220),(I,240,184),(inv,220,218),(face,151,76)]
def write():
    (D/'evidence').mkdir(exist_ok=True); (D/'work').mkdir(exist_ok=True)
    ns='http://schemas.microsoft.com/3dmanufacturing/core/2015/02';E.register_namespace('',ns)
    tag=lambda n:'{'+ns+'}'+n
    root=E.Element(tag('model'),unit='millimeter');res=E.SubElement(root,tag('resources'));build=E.SubElement(root,tag('build'))
    layout=[]; assembly=[]
    for i,(o,(r,cx,cy)) in enumerate(zip(objects,place),1):
        verts,tris,vol=o.mesh(); vp=verts@r.T;lo=vp.min(0);hi=vp.max(0)
        tr=np.array([cx-(lo[0]+hi[0])/2,cy-(lo[1]+hi[1])/2,-lo[2]])
        obj=E.SubElement(res,tag('object'),id=str(i),type='model',name=o.name)
        mesh=E.SubElement(obj,tag('mesh'));ve=E.SubElement(mesh,tag('vertices'));tt=E.SubElement(mesh,tag('triangles'))
        # Bake print rotation inside each named mesh; instance carries XY/Z offset.
        for x,y,z in vp:E.SubElement(ve,tag('vertex'),x=f'{x:.5f}',y=f'{y:.5f}',z=f'{z:.5f}')
        for a,b,c in tris:E.SubElement(tt,tag('triangle'),v1=str(a),v2=str(b),v3=str(c))
        E.SubElement(build,tag('item'),objectid=str(i),transform='1 0 0 0 1 0 0 0 1 '+' '.join(f'{v:.6f}' for v in tr))
        layout.append(dict(id=i,name=o.name,rotation=r.tolist(),translate=tr.tolist(),volume_mm3=round(vol,3),bounds=np.round([lo+tr,hi+tr],4).tolist(),triangles=len(tris)))
        assembly.append((verts,tris))
    for a,b in itertools.combinations(layout,2):
        aa,ab=np.array(a['bounds'])[:,:2];ba,bb=np.array(b['bounds'])[:,:2]
        assert ((aa-bb>3)|(ba-ab>3)).any(),(a['name'],b['name'])
    with zipfile.ZipFile(D/'work'/'layout.3mf','w',zipfile.ZIP_DEFLATED) as z:
        z.writestr('3D/3dmodel.model',E.tostring(root,encoding='utf-8',xml_declaration=True))
        z.writestr('[Content_Types].xml','<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/></Types>')
        z.writestr('_rels/.rels','<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Target="/3D/3dmodel.model" Id="rel0" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>')
    (D/'evidence'/'geometry.json').write_text(json.dumps(layout,indent=2)+'\n')
    print('11 connected closed meshes; total solid mm3',sum(a['volume_mm3'] for a in layout))
if __name__=='__main__':write()
