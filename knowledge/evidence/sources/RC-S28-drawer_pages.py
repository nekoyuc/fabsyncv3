"""R26 drawer sheets: located sections and dimensioned, named interfaces.

R25 design values are retained in their source units until inch() formats them.
Product-dependent geometry remains explicitly schematic.
"""
from common import *


def _note(s, x, y, words, target, width=36):
    """A short note with an elbow leader leaving clear space below its text."""
    bottom = txt(s, x, y, words, width=width)
    tx, ty = target
    yy = bottom + 4
    s.polyline([(x, yy), (tx, yy), (tx, ty)], stroke=INK, sw=.8)
    s.circle(tx, ty, 2.2, fill=INK, stroke=INK, sw=0)


def _short_v(s, y1, y2, xobj, xdim, mm, words='', right=True, offset=5):
    """Small vertical span with its value beside, instead of across, the arrows."""
    for yy in (y1, y2):
        s.line(xobj, yy, xdim+5, yy, stroke=MUTED, sw=.55)
    s.line(xdim, y1, xdim, y2, sw=.8)
    for yy, sign in ((y1, -1), (y2, 1)):
        s.line(xdim, yy+sign*13, xdim, yy, sw=.8)
        s.line(xdim, yy, xdim-3, yy+sign*7, sw=.8)
        s.line(xdim, yy, xdim+3, yy+sign*7, sw=.8)
    s.text(xdim+(10 if right else -10), (y1+y2)/2+offset,
           inch(mm)+(' '+words if words else ''), size=14, weight='700',
           anchor='start' if right else 'end')
    s.meta.setdefault('dimensions', []).append({'axis':'vertical','mm':mm,'inch':inch(mm),'label':words})


def d106():
    s=page('D-106')
    panel(s,'1',54,120,850,850,'Drawer assembly and section locators',
          'Typical all five drawers. Schematic projections; front and back are identified below.')
    s.text(110,223,'PLAN | looking down; front at bottom',size=15,weight='700')
    # Assembled plan provides an actual source cut for the bottom section.
    rect(s,160,265,580,225,PALE)
    rect(s,160,265,18,225,PALE_2)
    rect(s,722,265,18,225,PALE_2)
    rect(s,178,265,544,18,MAPLE)
    rect(s,178,472,544,18,MAPLE)
    s.text(450,310,'D04 rear closure',size=14,anchor='middle')
    s.line(450,292,450,276,sw=.8,arrow_end=True)
    s.text(450,350,'D05 captured bottom',size=15,anchor='middle')
    s.text(450,456,'D03 inner front',size=14,anchor='middle')
    s.line(450,460,450,480,sw=.8,arrow_end=True)
    s.text(120,343,'D01',size=14,anchor='end')
    s.line(125,338,168,338,sw=.8,arrow_end=True)
    s.text(784,343,'D02',size=14)
    s.line(774,338,731,338,sw=.8,arrow_end=True)
    cut(s,132,387,768,387,'106B','2/D-107',direction='up')
    link(s,224,421,'106B vertical cut, looking toward rear (+Y)','2/D-107')
    # The applied-front assembly is separate from the inner box front.
    rect(s,151,524,598,27,OAK)
    rect(s,177,551,546,15,WALNUT)
    s.text(450,544,'AF01 applied-front assembly (includes F01 core)',size=14,anchor='middle')
    s.text(450,592,'FP01 walnut field is fixed to AF01',size=14,anchor='middle')
    s.line(450,578,450,559,sw=.8,arrow_end=True)
    s.text(114,645,'SIDE ELEVATION | looking left (-X); front at left',size=15,weight='700')
    # A horizontal cutting plane locates the plan section of the corner joint.
    rect(s,200,689,540,135,PALE_2)
    s.rect(205,701,14,116,fill='none',stroke=INK,sw=1,dash='5 4')
    s.rect(719,701,14,116,fill='none',stroke=INK,sw=1,dash='5 4')
    s.line(214,808,728,808,stroke=INK,sw=1,dash='5 4')
    rect(s,143,671,31,160,OAK)
    rect(s,128,679,15,144,WALNUT)
    s.text(450,715,'D02 near side (D03/D04 dashed behind; D01 far side omitted)',size=14,anchor='middle')
    cut(s,182,760,764,760,'106A','1/D-107',direction='down')
    link(s,216,864,'106A horizontal cut through tongue; looking down','1/D-107')
    link(s,110,910,'Drawer banks and IDs','1/D-102')
    link(s,110,936,'Applied-front attachment and removal','3/D-108')
    link(s,110,962,'Slides and interlock','1/D-109')

    panel(s,'2',944,120,702,550,'Local part and hardware key',
          'Counts are per drawer; the five drawers use the same part roles.')
    tab(s,963,198,[100,429,114],['ID','Name / function','Count'],[
        ['D01 / D02','Left / right box sides','1 each'],
        ['D03','Inner box front; behind AF01','1'],
        ['D04','Rear closure; fitted last','1'],
        ['D05','Captured drawer bottom','1'],
        ['AF01','Complete applied-front assembly','1'],
        ['F01','Stable core within AF01','1'],
        ['FP01','Solid walnut field on AF01','1'],
        ['H05','Upper connectors: retain and align AF01 to D03','2'],
        ['H09','Lower pins: register AF01 to D03 and resist rotation','2'],
    ],row=42,font=14)
    panel(s,'3',944,704,702,280,'Assembly and service sequence')
    txt(s,963,763,
        '1  Join D03 inner front to D01/D02 sides.\n'
        '2  Slide D05 bottom forward from the open rear.\n'
        '3  Fit D04 rear closure to capture the bottom.\n'
        '4  Attach AF01 using the H05 upper connectors and H09 lower pins identified above.\n'
        '5  Fit the approved slide/interlock system.',width=79,leading=22)
    link(s,963,936,'H05 upper connector interface','1/D-108')
    link(s,963,962,'H09 pin engagement and withdrawal','2/D-108')
    return s


def d107():
    s=page('D-107')
    panel(s,'1',54,120,780,566,'106A | Side-to-front plan section',
          'Looking down; front at bottom. Typical D03/D04 tongue into D01/D02 side.')
    link(s,77,212,'Cut location in drawer side elevation','1/D-106')
    # One connected female profile and one connected male profile: no false seams.
    s.polyline([(220,282),(370,282),(370,326),(275,326),(275,411),
                (370,411),(370,549),(220,549)],fill=BIRCH,stroke=INK,sw=2.6,close=True)
    s.polyline([(370,299),(675,299),(675,438),(370,438),(370,407),
                (280,407),(280,330),(370,330)],fill=MAPLE,stroke=INK,sw=2.6,close=True)
    s.text(470,369,'D03 inner front',size=15)
    s.text(247,488,'D01',size=14)
    s.text(247,509,'side',size=14)
    dv(s,326,411,275,167,5.8)
    dv(s,330,407,675,748,5.5)
    s.text(111,438,'Dado',size=14)
    s.text(111,458,'width',size=14)
    s.text(710,438,'Tongue',size=14)
    s.text(710,458,'thickness',size=14)
    dh(s,280,370,438,584,6)
    dh(s,275,370,549,635,6.25)
    s.text(398,578,'Engagement',size=14)
    s.text(398,628,'Pocket depth',size=14)
    s.text(429,475,inch(.15)+' per mating face',size=14)
    s.polyline([(429,485),(402,485),(402,458),(338,409)],stroke=INK,sw=.8)
    s.circle(338,409,2,fill=INK,stroke=INK,sw=0)
    s.text(83,248,inch(.25)+' pocket-bottom clearance',size=14)
    s.polyline([(85,254),(195,254),(195,367),(277.5,367)],stroke=INK,sw=.8)
    s.circle(277.5,367,2,fill=INK,stroke=INK,sw=0)

    panel(s,'2',874,120,772,566,'106B | Captured-bottom section',
          'Vertical cut, looking toward drawer rear (+Y). Enlarged left-side interface.')
    link(s,893,212,'Cut location in drawer plan','1/D-106')
    s.polyline([(1030,282),(1180,282),(1180,350),(1080,350),(1080,450),
                (1180,450),(1180,563),(1030,563)],fill=BIRCH,stroke=INK,sw=2.6,close=True)
    rect(s,1083,353,412,94,PALE_2)
    s.text(1280,407,'D05 bottom',size=15)
    s.text(1052,506,'D01',size=14)
    s.text(1052,527,'side',size=14)
    dv(s,350,450,1080,977,12.3)
    dv(s,353,447,1495,1576,12)
    s.text(921,485,'Groove',size=14)
    s.text(921,505,'height',size=14)
    s.text(1520,485,'Bottom',size=14)
    s.text(1520,505,'thickness',size=14)
    dh(s,1083,1180,563,635,6)
    s.text(1206,628,'Engagement',size=14)
    s.text(1212,491,inch(.15)+' clearance above / below',size=14)
    s.polyline([(1212,503),(1197,503),(1197,470),(1152,448.5)],stroke=INK,sw=.8)
    s.circle(1152,448.5,2,fill=INK,stroke=INK,sw=0)
    s.text(1050,257,'Drawer interior above',size=14,fill=BLUE)

    panel(s,'3',54,727,1592,255,'Scope, fit and rear insertion',
          'The two sections define different measured interfaces; all values are attached to their geometry.')
    txt(s,76,811,
        '106A: tongue thickness and engagement belong to D03/D04. Dado width and depth belong to D01/D02. '
        'The female allowance is applied once, as shown.\n\n'
        '106B: D05 enters the side grooves from the open rear. The bottom has '+inch(6)+' engagement into each side. '
        'Final groove-end machining must preserve that engagement and the shown face clearances.',
        width=104,leading=22)
    txt(s,942,811,
        'Clearance gaps are exaggerated to make the measured faces visible.\n\n'
        'Fabricator: demonstrate sharp pocket-corner process, production-stock fit coupons, rear insertion and a loaded drawer prototype before release.',
        width=80,leading=22)
    link(s,943,960,'Review and fabrication hold points','1/D-118')
    return s


def d108():
    s=page('D-108')
    panel(s,'1',54,120,800,528,'108A | H05 controlled attachment interface',
          'Plan cut looking down (-Z), rotated: front at left. H05 product and drilling template remain OPEN.')
    s.text(84,224,'AF01 applied-front assembly',size=15,weight='700')
    # True layer depth relationships; veneer/bond layers are not core substrate.
    x=100; sc=4.4; y=282; hh=154
    walnut_end=x+22.225*sc
    core_start=walnut_end+.95*sc
    core_end=core_start+36.2*sc
    rear=core_end+.95*sc
    blind=rear-19.05*sc
    d03=rear+12.7*sc
    rect(s,x,y,22.225*sc,hh,WALNUT)
    rect(s,walnut_end,y,.95*sc,hh,PALE_2)
    rect(s,core_start,y,36.2*sc,hh,BIRCH)
    rect(s,core_end,y,.95*sc,hh,PALE_2)
    rect(s,d03,y,12*sc,hh,PALE_2)
    cy=350; radius=6.65*sc/2
    rect(s,blind,cy-radius,rear-blind,2*radius,WHITE)
    rect(s,d03,cy-radius,12*sc,2*radius,WHITE)
    s.line(blind-14,cy,d03+12*sc+18,cy,stroke=BLUE,sw=1,dash='8 4')
    s.rect(blind-6,cy-radius-12,d03+12*sc-blind+12,2*radius+24,
           fill='none',stroke=BLUE,sw=1,dash='5 4')
    s.text(x+14,314,'FP01',size=14,fill=WHITE)
    s.text(x+9,334,'walnut',size=14,fill=WHITE)
    s.text(core_start+31,310,'F01 core',size=14)
    s.text(d03-2,263,'D03',size=14)
    s.text(d03-2,244,'Inner front',size=14)
    s.text(core_start+13,407,'H05 interface',size=14,fill=BLUE)
    s.polyline([(318,403),(333,403),(333,cy+radius+12)],stroke=BLUE,sw=.8)
    s.line(rear,273,rear,457,stroke=BLUE,sw=.75,dash='6 4')
    dh(s,blind,rear,436,489,19.05)
    dh(s,core_start,blind,436,536,18.1)
    s.text(391,483,'Blind depth',size=14)
    s.text(304,530,'Core web',size=14)
    s.text(103,566,'Core web minimum '+inch(15.875),size=14)
    s.text(103,588,'Bore datum: finished rear face of AF01.',size=14)
    s.text(103,609,'Veneer / walnut do not count as substrate.',size=14)
    _short_v(s,cy-radius,cy+radius,d03+12*sc,480,6.65,'dia.',True)
    # Adjacent elevation shows the seam reserve at the same upper connector.
    s.text(578,224,'H05 bore at rear face',size=14,weight='700')
    bx=587; by=269; bsc=3.7; bw=166
    seam=by+12.7*bsc; center=by+28.725*bsc; rr=6.65*bsc/2
    rect(s,bx,by,bw,12.7*bsc,OAK)
    rect(s,bx,seam,bw,126,BIRCH)
    s.circle(bx+68,center,rr,fill=WHITE,stroke=INK,sw=1.7)
    s.text(bx+11,by+25,'F05 top border',size=14)
    s.text(bx+13,seam+105,'F01 core',size=14)
    _short_v(s,seam,center-rr,bx+68,786,12.7,'',False)
    s.text(589,476,'Reserve: bore edge to',size=14)
    s.text(589,497,'F05 / F01 seam = '+inch(12.7),size=14)
    s.text(589,518,'Bore diameter '+inch(6.65),size=14)
    txt(s,576,558,'Two H05 per AF01 retain and align the assembly to D03. Actual connector, adjustment, fasteners and template: supplier.',width=34,leading=20)

    panel(s,'2',894,120,752,528,'108B | H09 lower registration pin',
          'Plan cut looking down (-Z), rotated: front at left. Two H09 per AF01; ten total.')
    # Pin dimensions and mating faces retain the R25 lower locator geometry.
    pp=7; afrear=1120; inner=afrear+12.7*pp
    pinfront=afrear-6.35*pp; pinback=inner+8*pp; cy=351
    rect(s,965,271,155-.95*pp,174,BIRCH)
    rect(s,afrear-.95*pp,271,.95*pp,174,PALE_2)
    rect(s,inner,271,12*pp,174,PALE_2)
    rect(s,pinfront,cy-8.3*pp/2,afrear-pinfront,8.3*pp,WHITE)
    rect(s,inner,cy-8.3*pp/2,pinback-inner,8.3*pp,WHITE)
    rect(s,pinfront,cy-8*pp/2,pinback-pinfront,8*pp,MAPLE)
    s.line(947,cy,1320,cy,stroke=BLUE,sw=.7,dash='8 4')
    s.text(968,240,'F01 core in AF01',size=15)
    s.text(inner-5,240,'D03 inner front',size=15)
    s.text(1353,295,'H09 hardwood pin',size=15,weight='700')
    s.polyline([(1353,305),(1320,305),(1258,342)],stroke=INK,sw=.8)
    s.circle(1258,342,2.2,fill=INK,stroke=INK,sw=0)
    txt(s,1352,351,'Pin diameter '+inch(8)+'\nFemale bores diameter '+inch(8.3),width=31,leading=22)
    s.polyline([(1353,397),(1310,397),(1242,397),(1242,380.05)],stroke=INK,sw=.8)
    s.circle(1242,380.05,2,fill=INK,stroke=INK,sw=0)
    dh(s,pinfront,afrear,445,494,6.35)
    dh(s,afrear,inner,445,494,12.7)
    dh(s,inner,pinback,445,494,8)
    s.text(995,523,'AF01 engagement',size=14)
    s.text(1144,523,'Gap',size=14)
    s.text(1234,523,'D03 engagement',size=14)
    dh(s,pinfront,pinback,445,568,27.05,'pin length')
    s.line(1017,593,950,593,stroke=BLUE,sw=1.6,arrow_end=True)
    txt(s,1041,596,'H09 stays with AF01. Release H05 and withdraw AF01 straight forward; pins slide out of D03.',width=73,leading=20)

    panel(s,'3',54,676,1592,309,'Attachment locator | front elevation; walnut field omitted',
          'Looking from the front: X increases right from the AF01 left edge. All five fronts use the arrangement below.')
    # Schematic elevation, with explicit size key; it is a section source, not a drilling template.
    left=153; top=776; width=532; height=130; bottom=top+height
    rect(s,left,top,width,height,PALE)
    s.line(left,top+24,left+width,top+24,stroke=GRID,sw=.6)
    upper=top+39; lower=bottom-32
    for cx in (left+width*.26,left+width*.74):
        s.circle(cx,upper,6,fill=WHITE,stroke=BLUE,sw=1.3)
    for cx in (left+width*.25,left+width*.75):
        s.circle(cx,lower,6,fill=MAPLE,stroke=INK,sw=1.3)
    cut(s,119,upper,701,upper,'108A','1/D-108',direction='down')
    cut(s,119,lower,701,lower,'108B','2/D-108',direction='down')
    dv(s,top,upper,left+width,785,28.725)
    dv(s,lower,bottom,left+width,785,50.8)
    s.text(362,upper-12,'H05 pair',size=14,fill=BLUE)
    s.text(362,lower-13,'H09 pair',size=14)
    s.text(152,940,'X = 0 at left edge; H = overall height; W = overall width',size=14)
    link(s,152,968,'108A upper row','1/D-108')
    link(s,431,968,'108B lower row','2/D-108')
    # A keyed schedule binds the actual positions to the identified H05 row.
    tab(s,819,757,[112,111,105,149,153],['AF01','W','H','H05 left X','H05 right X'],[
        ['L1-L3',inch(1060.45),inch(149.225),inch(275.717),inch(784.733)],
        ['R1-R2',inch(400.05),inch(314.325),inch(104.013),inch(296.037)],
    ],row=36,font=14)
    txt(s,827,894,'H05 row: '+inch(28.725)+' below AF01 top (Z = H - '+inch(28.725)+').\n'
        'H09 row: Z = '+inch(50.8)+' above AF01 bottom; X = W/4 and 3W/4.\n'
        'FP01: one fixed center; other rear fixings permit vertical wood movement.',width=103,leading=21)
    link(s,827,970,'FP01 attachment and movement','4/D-105')
    return s


def d109():
    s=page('D-109')
    panel(s,'1',54,120,1010,411,'Drawer-side elevation | controlled envelopes',
          'Looking left (-X); front at left. D02 side shown; host upright omitted. D01 is opposite hand.')
    link(s,77,211,'Drawer-bank location','1/D-102')
    sc=1.05; x=158
    rect(s,x,250,558.8*sc,125,PALE_2)
    s.text(x+16,275,'D02 drawer side (D01 opposite hand)',size=14)
    rect(s,x+11,290,540*sc,63.5*sc,MAPLE)
    s.text(x+27,311,'H03 adapter',size=14)
    rect(s,x+7,330,556.26*sc,45*sc,STEEL)
    s.text(x+40,358,'H01 / H02 slide-body envelope',size=14,fill=WHITE)
    # The adapter continues behind the slide. Expose a local hidden outline
    # at its right end so the height dimension terminates on issued geometry.
    s.polyline([(x+11+540*sc-97,290+63.5*sc),
                (x+11+540*sc,290+63.5*sc),
                (x+11+540*sc,330)],stroke=WHITE,sw=1.2,dash='6 4')
    dh(s,x+7,x+7+556.26*sc,377,421,556.26,'slide body')
    dh(s,x+11,x+11+540*sc,290,238,540,'H03 length')
    _short_v(s,290,290+63.5*sc,x+11+540*sc,797,63.5,offset=-8)
    dv(s,330,330+45*sc,x+7+556.26*sc,886,45)
    s.text(812,282,'H03 height',size=14)
    s.text(905,355,'Slide height',size=14)
    s.line(150,509,87,509,stroke=BLUE,sw=1.8,arrow_end=True)
    s.text(174,514,'Opens '+inch(584.2)+' from closed; '+inch(25.4)+' overtravel',size=14,fill=BLUE)

    panel(s,'2',1104,120,542,411,'Side-interface diagram',
          'Looking toward front (-Y); D02 right side shown. D01 left side mirrors. Clearances enlarged.')
    rect(s,1153,268,48,139,BIRCH)
    rect(s,1201,280,32,116,STEEL)
    rect(s,1249,268,60,139,MAPLE)
    rect(s,1309,268,60,139,PALE_2)
    s.text(1147,240,'Upright',size=14)
    s.text(1402,276,'H03 adapter',size=14)
    s.polyline([(1402,286),(1388,286),(1290,300)],stroke=INK,sw=.8)
    s.text(1402,325,'D02 drawer side',size=14)
    s.polyline([(1402,335),(1388,335),(1346,350)],stroke=INK,sw=.8)
    s.text(1402,381,'H01 / H02 slide',size=14)
    s.polyline([(1402,390),(1392,428),(1217,428),(1217,380)],stroke=INK,sw=.8)
    dh(s,1201,1233,396,468,12.7)
    dh(s,1249,1309,407,468,12)
    dh(s,1309,1369,407,468,12)
    s.text(1132,514,inch(1.5)+' clearance: slide envelope to H03',size=14,weight='700')
    s.line(1241,498,1241,358,stroke=INK,sw=.8)
    s.circle(1241,358,2.2,fill=INK,stroke=INK,sw=0)

    panel(s,'3',54,580,815,405,'Interlock operation and H04 links',
          'Functional diagram: rod routes, sides, lengths and release layout require manufacturer confirmation.')
    s.text(120,684,'LEFT BANK | L1-L3',size=15,weight='700')
    s.text(527,684,'RIGHT BANK | R1-R2',size=15,weight='700')
    # Bank logic, not proprietary linkage geometry or a physical rod route.
    for key,xx,yy,state in [('L3',116,711,'BLOCKED'),('L2',116,797,'OPEN'),
                            ('L1',116,883,'BLOCKED'),('R2',523,711,'BLOCKED'),('R1',523,883,'OPEN')]:
        s.rect(xx,yy,211,48,fill=PALE if state=='BLOCKED' else '#e8efe8',
               stroke=INK if state=='BLOCKED' else GREEN,sw=1.5)
        s.text(xx+15,yy+30,key+'  '+state,size=15,weight='700')
    for xx,levels in ((384,[735,821,907]),(791,[735,907])):
        for yy in levels:
            s.line(xx-57,yy,xx,yy,stroke=BLUE,sw=1,dash='5 4')
            s.circle(xx,yy,4,fill=WHITE,stroke=BLUE,sw=1)
        for yy1,yy2 in zip(levels,levels[1:]):
            s.line(xx,yy1+5,xx,yy2-5,stroke=BLUE,sw=3)
    s.text(399,780,'H04',size=14,fill=BLUE)
    s.text(399,802,'2 links',size=14,fill=BLUE)
    s.text(720,803,'H04',size=14,fill=BLUE)
    s.text(716,825,'1 link',size=14,fill=BLUE)
    s.text(114,964,'Example: L2 and R1 open. Close the open drawer to release its bank.',size=14)

    panel(s,'4',909,580,737,405,'Controlled intent and manufacturer handoff')
    txt(s,929,646,
        'DESIGNER CONTROLLED\n'
        'Five handed slide/interlock pairs; ten H03 adapters. One drawer may open per bank, two total. '
        'Use the envelopes, clearance and travel dimensioned above. H04 quantity: two links left, one right.',
        width=89,leading=22)
    txt(s,929,770,
        'SUPPLIER / FABRICATOR TO DEVELOP\n'
        'Select exact product and load rating. Submit handed pairing, H04 link paths, release access, '
        'mounting fasteners and drilling templates. The body outlines above do not define product internals or holes.',
        width=89,leading=22)
    txt(s,929,894,
        'RELEASE HOLD\n'
        'Approve product data and a loaded prototype demonstrating interlock, travel, grip clearance and removal. '
        'Do not drill from these schematic envelopes.',width=89,leading=22)
    link(s,929,979,'Review ownership and acceptance evidence','1/D-118')
    return s
