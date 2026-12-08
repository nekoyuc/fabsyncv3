"""R26 schedules: readable names, traceable locations and explicit review limits.

The schedules preserve the R25 design quantities and unresolved evidence.
H03 is a retained legacy identifier for a wood component, not a product selection.
"""

from common import *
import re


def _length(mm):
    return f"{inch(mm)} in"


def _done(s):
    """Include printed table references in the issue's navigation audit."""
    targets = sorted({target for record in s.meta['text_records']
                      for target in re.findall(r'\b\d+/D-\d{3}\b', record['text'])})
    s.meta['references'].extend({'source': s.number, 'target': target,
                                 'leader': False, 'kind': 'schedule-reference'}
                                for target in targets)
    return s


def d115():
    s = page('D-115')
    panel(s, '1', 54, 120, 774, 870, 'Case materials and clear finish',
          'M = material specification; FN = finish specification')
    tab(s, 74, 192, [205, 305, 222], ['Material / finish', 'Use and visible intent', 'Find the part'], [
        ['M01 | All-birch plywood\n' + _length(38.1) + ' laminated',
         'Base C01, crown C02, uprights P01-P03 and decks C03/C04. Oak appearance on exposed case surfaces.',
         'Whole case: 1/D-102\nBase: 1/D-112\nDeck: 1/D-113'],
        ['M02 | All-birch plywood\n' + _length(12) + ' thick',
         'Drawer-box parts D01-D05. Clear finish; smooth interior faces and edges.',
         'Drawer parts: 1/D-106\nJoints: 1/D-107'],
        ['M03 | All-birch plywood\n' + _length(9) + ' thick',
         'Two removable back panels B01. Oak appearance on visible interior faces; balanced layup.',
         'Rear panels: 1/D-114'],
        ['M05 | Hard maple',
         'Rod and supports R01-R04, fixed rear ledgers B02 and slide adapters H03. Smooth satin contact surfaces.',
         'Rod: 4/D-110\nLedgers: 2/D-114\nAdapters: 1/D-109'],
        ['M06 | Black walnut',
         'Six crown wedges J02. Grain runs along wedge length.',
         'Wedges: 3/D-111'],
        ['FN01 | Clear protective finish',
         'All exposed wood. Low sheen; finish system and repair method require approved samples.',
         'Appearance: 1/D-101\nSample hold: 1/D-118'],
    ], row=105, font=14)
    txt(s, 76, 944,
        'Render colors indicate appearance only. Physical finish samples govern color, sheen and touch.',
        width=100, size=14, leading=20)

    panel(s, '2', 852, 120, 794, 870, 'Applied-front component materials',
          'F / FP = front components; AF01 = complete applied-front assembly')
    tab(s, 872, 192, [206, 348, 200], ['Component', 'Material and requirement', 'Find the part'], [
        ['F01 | Stable core',
         _length(36.2) + ' stable plywood. Finish the exposed grip core; no unfinished substrate at hand contact.',
         'Core section: 1/D-105\nAssembly: 1/D-108'],
        ['F02-F05 | Oak borders',
         'Solid rift white oak. Side width ' + _length(19.05) + '; top/bottom width ' + _length(12.7) + '. Top split at grip.',
         'Front map: 1/D-104\nBuild-up: 1/D-105'],
        ['F07 | Face veneer\nF06 | Bond layer',
         'F07: plain walnut balancing face veneer ' + _length(.8) + '. F06: provisional bond layer ' + _length(.15) + '.',
         'Section: 1/D-105\nLayer schedule: 3/D-105'],
        ['F08 / F09 | Rear bond / backer',
         'Provisional bond layer ' + _length(.15) + '; equalizing backer ' + _length(.8) + '. Match the balanced layup.',
         'Section: 1/D-105\nLayer schedule: 3/D-105'],
        ['FP01 | Prism walnut field',
         'Solid black walnut, horizontal grain. Finished thickness ' + _length(9.525) + ' to ' + _length(22.225) + '; retain planar facets.',
         'Five-front map: 1/D-104\nSection: 1/D-105'],
    ], row=105, font=14)
    txt(s, 876, 853,
        'Finish all walnut-field faces before final fitting. Nominal facet-edge ease: ' + _length(.8) + '. Hand-contact edges: 2/D-105.',
        width=103, size=14, leading=21)
    txt(s, 876, 919,
        'Approve one full-size front of each size and the complete five-front layout. Do not glue FP01 walnut to F01 core. See 1/D-118.',
        width=103, size=14, leading=21)
    return _done(s)


def d116():
    s = page('D-116')
    panel(s, '1', 54, 120, 774, 870, 'Wood parts and assemblies',
          'Design counts for one wardrobe; names accompany every retained code')
    tab(s, 74, 190, [366, 94, 272], ['Part / assembly', 'Count', 'Locate in drawing'], [
        ['C01 base / C02 crown', '1 each', 'Whole case: 1/D-102'],
        ['P01 left / P02 divider / P03 right upright', '3', 'Whole case: 1/D-102'],
        ['C03 left / C04 right drawer deck', '1 each', 'Whole case: 1/D-102\nDeck detail: 1/D-113'],
        ['D01 side / D02 side / D03 inner front / D04 rear / D05 bottom', '5 boxes', 'Drawer assembly: 1/D-106\nOne of each part per box'],
        ['AF01 complete applied-front assembly', '5', 'Front: 1/D-104\nAssembly: 1/D-108'],
        ['FP01 separate Prism walnut field', '5', 'Front map: 1/D-104'],
        ['F02-F05 oak border pieces; top border split at grip', '25', 'Front map: 1/D-104'],
        ['J02 removable walnut crown wedge', '6', 'Wedge stations: 1/D-111\nOrientation: 3/D-111'],
        ['B01 removable back panel', '2', 'Rear elevation: 1/D-114'],
        ['B02 fixed rear ledger', '8', 'Rear supports: 2/D-114'],
        ['R01 rod / R02 saddles / R03 caps / R04 center hanger', '1 / 2 /\n3 / 1', 'Labeled assembly: 4/D-110'],
        ['H03 hard-maple slide adapter\nLegacy H code; wood component', '10', 'Drawer-side elevation: 1/D-109'],
    ], row=57, font=14)
    txt(s, 76, 949, 'Materials: 1/D-115 and 2/D-115. Trial/sample quantities are additional: 1/D-117.',
        width=101, size=14, leading=20)

    panel(s, '2', 852, 120, 794, 870, 'Connections and hardware',
          'Types and nominal design counts; exact products remain unselected')
    tab(s, 872, 190, [356, 103, 295], ['Connection / function', 'Count', 'Locate / selection status'], [
        ['H01/H02 handed slide/interlock pair', '5 pairs', '1/D-109; product/template open'],
        ['H04 interlock rod', '3', '3/D-109; 2 left bank / 1 right'],
        ['H05 upper applied-front connector', '10', 'Connector: 1/D-108\nProduct/template open'],
        ['H09 lower front locator pin', '10', 'Registration pins: 2/D-108\nProduct/fit open'],
        ['H06A removable back-panel screw', '68', 'Screw positions: 3/D-114\nProduct/capacity open'],
        ['H06B fixed-ledger host fastener', '24', 'Ledger fixing: 4/D-114\nProduct/capacity open'],
        ['H07 rod support and cap fastener', '12', 'Support assembly: 4/D-110\nProduct/capacity open'],
        ['H11 removable base tie: bolt, cross-nut and washer', '3 each', 'Base tie: 4/D-112\nProduct/thread fit open'],
        ['J05 headed deck pin / J06 removable cover / H10 cover screw', '4 / 4 / 8', 'Deck connection: 1/D-113\nProduct/capture trial open'],
        ['J03 integral tenon / J04 base mortise\nJoint features; not extra parts', '6 pairs', 'Two stations/upright: 1/D-112\nJoint fit trial open'],
        ['FP01 moving-field retention fixings', 'Open', 'Walnut attachment: 4/D-105\nFabricator develops quantity'],
    ], row=60, font=14)
    txt(s, 876, 932,
        'Slide/adapter/interlock mounting fasteners: supplier to define quantity and drilling. All product submittals and physical evidence remain open; 1/D-118.',
        width=103, size=14, leading=20)
    return _done(s)


def d117():
    s = page('D-117')
    panel(s, '1', 54, 120, 1592, 740, 'Pricing and procurement planning',
          'R25 planning allowances retained; no purchase or production release')
    tab(s, 76, 190, [338, 412, 794], ['Material / item', 'Planning quantity', 'Condition and controlling drawing'], [
        ['M01 structural plywood\n' + _length(19.05) + ' layers',
         '12 gross sheets, including one matched spare/coupon pair',
         'Alternative: 6 approved factory ' + _length(38.1) + ' sheets; do not add the alternatives. Deck-blank rotation/face direction must be approved; otherwise allow 14 thin sheets. Materials: 1/D-115.'],
        ['M02 drawer plywood\n' + _length(12) + ' thick',
         '3 gross sheets, including prototype allowance',
         'Final nesting follows approved drawer and slide dimensions. Drawer parts: 1/D-106; hardware interface: 1/D-109.'],
        ['M03 back plywood\n' + _length(9) + ' thick',
         '2 gross sheets',
         'Confirm final nesting and visible face/grain direction. Removable backs: 1/D-114; material: 1/D-115.'],
        ['F01 stable applied-front cores',
         '5 production + 2 full-size trial cores',
         'Core caliper, balanced layup and gross stock yield remain subject to fabricator submittal. Layer schedule: 3/D-105; front materials: 2/D-115.'],
        ['FP01 solid Prism walnut fields',
         '5 production + 2 full-size trial fields',
         'Finished stock ' + _length(9.525) + ' to ' + _length(22.225) + '. Gross yield and tooling by fabricator; preserve the facets and horizontal grain. Geometry: 1/D-104 and 1/D-105.'],
        ['F02-F05 solid oak borders',
         '25 production + 10 trial pieces',
         'Top border splits at each hand opening. Rough stock/yield requires approved layout and grain selection. Front map: 1/D-104; materials: 2/D-115.'],
        ['Connection hardware and fixings',
         'Design counts only: 2/D-116',
         'Exact products, included fasteners, drilling templates, capacity and fit must be submitted. Do not order or drill from nominal envelopes. Review register: 1/D-118.'],
        ['Samples and performance evidence',
         'One coordinated submittal package',
         'Two full-size fronts, five-front layout, connection coupons and performance/operation evidence. Owners and acceptance requirements: 1/D-118.'],
    ], row=72, font=14)
    panel(s, '2', 54, 883, 1592, 107, 'Source and quantity limits')
    txt(s, 77, 946,
        'The R25 PURCHASE_INVENTORY.csv remains the detailed planning source. Its supplier candidates came from the user-provided Wood Sources in Bay Area reference; availability, specifications and prices have not been verified. Counts are not a cut list or order release.',
        width=212, size=14, leading=20)
    return _done(s)


def d118():
    s = page('D-118')
    panel(s, '1', 54, 120, 1592, 688, 'Design controls and open review evidence',
          'R26 clarifies R25 drawings in inches; geometry and existing fabrication holds are retained')
    txt(s, 78, 210,
        'CONFIRMED / D - DESIGNER CONTROLLED: selected R23 D / Prism appearance, R25 geometry, materials, grain, reveals, grip and operation intent. Whole case: 1/D-102; fronts: 1/D-104.',
        width=103, size=14, leading=20)
    txt(s, 858, 210,
        'ASSUMED: retained R25 gross purchasing allowances remain provisional. OPEN: physical performance and exact products. DELEGATED: fabricator develops products, tooling and concealed details within the controlled intent.',
        width=105, size=14, leading=20)
    txt(s, 78, 292,
        'All rows below are OPEN. Complete and accept evidence before fabrication release; earlier gates are stated. C = coordinate/verify; P = performance; F = fabricator-developed implementation.',
        width=213, size=14, leading=20)
    tab(s, 78, 326, [54, 204, 572, 710], ['Type', 'Owner', 'Required result / governed detail', 'Acceptance evidence and timing'], [
        ['C', 'Site / installer',
         'Verify dimensions, floor, host and delivery path; preserve the envelope in 1/D-102.',
         'Survey and coordinated anchorage design before installation-related fabrication.'],
        ['P', 'Designer + fabricator / engineer',
         'Agree drawer/deck payloads; case and rod capacity; rack/tip stability. Use: 2/D-118.',
         'Agree loads and test limits before hardware approval or prototype loading; calculations and loaded prototype before release.'],
        ['F', 'Hardware supplier',
         'Slides, interlock, front connectors and releases; interfaces on 1/D-108 and 1/D-109.',
         'Product data, handed configuration and mounting/release templates before drilling or ordering.'],
        ['F', 'Fabricator',
         'Prism stock, facets and moving-field fixings; no glue to core. Front map: 1/D-104; movement: 4/D-105.',
         'Stock/tooling and fixing layout; pull-off, cycle and moisture/movement trials. Preserve geometry and clearances.'],
        ['F', 'Fabricator',
         'Drawer, crown and base joint fit without changing visible intent; 1/D-107, 2/D-111 and 3/D-112.',
         'Production-stock coupons and assembly trial; verify bearing, fit and assembly access.'],
        ['F', 'Hardware supplier + fabricator',
         'Base ties, headed deck pins and covers; 4/D-112 and 1/D-113.',
         'Product/thread-fit data; capture, withdrawal and repeated assembly/service trial.'],
        ['P/F', 'Fabricator / engineer',
         'Rod support, back and deck-cover fixing capacities; 4/D-110, 4/D-114 and 1/D-113.',
         'Fixing specification and loaded assembly evidence; verify access and retention.'],
        ['D/F', 'Designer + fabricator',
         'Planar facets, ' + _length(.8) + ' nominal ease and safe grip edges; 1/D-104 and 2/D-105.',
         'Approve one full-size front of each size plus five-front layout: grain, color, sheen, edges and movement gaps.'],
    ], row=50, font=14)

    panel(s, '2', 54, 833, 774, 157, 'Use and load basis')
    txt(s, 78, 895,
        'Rod: 60 lb distributed remains an unverified design target. One drawer per bank may open, including both banks together; 1/D-103 and 1/D-109. Product ratings and physical acceptance limits remain open.',
        width=100, size=14, leading=20)
    panel(s, '3', 852, 833, 794, 157, 'Shop-drawing handoff')
    txt(s, 876, 895,
        'Submit coordinated drawings, fixing layouts, product data, samples and tests. Mark all deviations. Designer review checks intent; fabricator retains responsibility for dimensions, fit, engineering and manufacture.',
        width=103, size=14, leading=20)
    return _done(s)
