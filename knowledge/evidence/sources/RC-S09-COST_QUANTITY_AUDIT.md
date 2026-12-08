# R26 material quantity audit for a DIY cost estimate

`STAGE: DESIGN DEVELOPMENT / DESIGN INTENT — NOT FOR FABRICATION`

Date: 2026-09-14. Scope: one wardrobe preserving R26 geometry, materials and appearance, including the retained two full-size trial fronts, representative drawer prototype, joint coupons and duplicate rod fixture. This is a material-budget audit, not a shop nest, purchase release or new product recommendation. No market prices were researched for this audit. No drawings were changed.

The inherited **12 structural sheets have a credible dimensional allocation basis**. The larger budget gaps are the unquantified front materials, incomplete oak-face coverage and optimistic 10-BF maple allowance. Reduce duplicated allowances and optimize stock formats before reducing the design's material or trial requirements.

## Evidence and assumptions

- **CONFIRMED:** [R26 design inputs](../design.json); [R26 materials and schedules source](../cad/schedule_pages.py), especially D-115–118; [R25 inventory](../../round25_prism_design_intent/PURCHASE_INVENTORY.csv); [R25 saved-scene dimensions](../../round25_prism_design_intent/output/reports/scene_audit.json). R26 preserves R25 geometry. Current PDF SHA-256: `863cfaa4005ee1d4175f5b9a1b47c0cc8f9fe478619cc0f1fa55b0028a98a743`.
- **ASSUMED for budgeting:** nominal 4 × 8 ft stock; two trial fronts mean one left and one right, so material totals cover **four left and three right fronts**. Rough hardwood quantities allow machining and selection; no credit is taken for selling leftovers. Rectangular envelopes include material later removed at grips, facets and joints.
- **OPEN:** actual stock dimensions/caliper, grade, grain selection, defects, workable veneer leaf/roll sizes, exposed-face/edge treatment, adhesive and press route, and final cutting layouts. An area total is not a demonstrated stock layout.
- **DELEGATED:** the DIY builder/fabricator supplies a stock allocation and milling/layup method that preserves the controlled dimensions, grain, facets, balance, joint interfaces and sample requirements. Exact hardware products remain outside this material audit.

Historical yield evidence is [R19 sheet-yield basis](../../round19_framed_two_flitch_complete_design_intent/SHEET_YIELD_LAMINATION_BASIS_R19.md), with earlier dimensional allocations in [R11 sheet-yield basis](../../round11_continuous_pinned_beam_design_intent/SHEET_YIELD_LAMINATION_BASIS_R11.md). These are study records, not approved production nests. The R19 text reports a two-sheet drawer study with 6 mm separation and 12 mm sheet margins; no released shop nest is supplied by that record.

Calculations use `sq ft = square inches / 144` and `BF = thickness × width × length, in inches / 144`. Model millimetres are divided by 25.4. Figures below are rounded for budget use.

## Structural plywood: why twelve 4 × 8 sheets are plausible

The seven structural parts are two base/crown panels, three upright blanks and two decks. Each finished nominal 1.5-in member uses two matched nominal 0.75-in layers under the inherited route.

| Current part | Count | Gross planar envelope, inches | Dimensional consequence |
| --- | ---: | --- | --- |
| C01 base / C02 crown | 2 | 65 × 25 | One per 48 × 96 layer sheet. Two 25-in widths do not fit across 48 in. |
| P01 / P02 / P03 upright, including integral joint extremes | 3 | 70.125 × 24 | Two 24-in widths leave no kerf or edge trimming on a nominal 48-in sheet. One per layer sheet is the credible allowance. |
| C03 left deck | 1 | 42 × 24 | Can rotate into a portal sheet's approximately 25.875-in-long end remnant. |
| C04 right deck | 1 | 16 × 24 | Can occupy another portal end remnant. |

This supports **five conceptual layouts per layer × two layers = ten production sheets**, plus **two matched contingency/coupon sheets = twelve gross 4 × 8 sheets**. Deck rotation and approved face/grain direction are conditions. The inherited fallback is **fourteen thin sheets** if the decks require a separate matched layout. Do not add six factory-made 1.5-in sheets to twelve thin sheets; they are alternative routes.

The current summed rectangular finished-panel footprint is **6.252246 m² / 67.2986 sq ft**, or **134.5972 sq ft across both thin layers**. That is only 42.1% of the ten production sheets' 320 sq ft. This low area ratio is not evidence that five raw sheets will suffice: long parts and near-half-sheet widths control placement. The offcuts are real material and should be reserved for compatible coupons, fixture hosts or other approved uses.

The R19 production footprint `6.205840 m²` corresponds to an older upright envelope. Current R25 saved-scene uprights are 1781.175 mm tall, rather than the earlier 1755.8-mm blank. The increase does not defeat the rotated-deck concept, but the old adhesive arithmetic should not be treated as current.

### Alternative sheet formats, subject to stock and layout confirmation

- **5 × 5:** cannot replace the continuous 65-in base/crown or 70.125-in upright blanks. Splicing these parts would require design/structural development. A 5 × 5 deck or coupon sheet can be useful, but it does not solve the long-part requirement.
- **5 × 10:** a credible allocation is three sheets per thin layer: base and crown abreast on one; two upright blanks abreast on a second; third upright with decks on a third. Thus **six production 5 × 10 sheets** are plausible. A **seventh** can supply two matching blanks for one replacement upright or one base/crown, because two such widths fit across 60 in. This is a revised part-sized contingency allocation, not a literal pair of complete spare sheets. **Eight gross** retains two complete contingency sheets.
- For material-only comparison, seven 5 × 10 sheets beat twelve 4 × 8 sheets when the delivered unit price is below **12/7 = 1.714 times** the 4 × 8 price. Eight-sheet contingency breaks even at **1.5 times**. Six versus ten production sheets breaks even at **1.667 times**. Include delivery, handling, cutting and press arrangements before calling this a saving.
- Nominal **18 mm is not 0.75 in**: two 18-mm plies total 36 mm before adhesive, versus the 38.1-mm target. Qualified make-up/calibration and oak-face treatment may be possible, but an unverified 18-mm substitution does not preserve geometry. Likewise, adding veneer to already finished-thickness stock can enlarge controlled joint dimensions.

Budget baseline: **12 × 4 × 8 structural sheets**, with a separate **+2-sheet risk allowance** if grain/rotation prevents the inherited layout. Request a quote for the conditional seven-sheet 5 × 10 route instead of assuming availability or a price.

## Drawer and back plywood

**Drawer plywood, 12 mm:** retain **three 4 × 8 sheets** for the base budget. P-02 already contains two production sheets plus one representative complete left-drawer prototype, production-stock coupons and defects. Its stated gross production area is **4.252651 m² / approximately 45.78 sq ft**. A cheaper 5 × 5 route is possible only after a layout: two 5 × 5 sheets provide just 50 sq ft before margins, kerfs or defects, so area alone does not support a two-sheet claim. Do not price a separate complete prototype sheet again under P-20 or P-23.

**Back plywood, 9 mm:** B01-L is **41.7638 × 46.7638 in** and B01-R **15.7638 × 39.7638 in**, total **17.9157 sq ft**. They fit one 4 × 8 sheet stacked lengthwise. They also fit one 5 × 5 sheet side-by-side: combined width 57.5276 in, leaving 2.4724 in for separation and outside margins. A 6-mm separation and two 12-mm margins still fit. This is a simple gross rectangular fit, not a grain/defect acceptance.

For an economical budget, use **one 5 × 5 or one 4 × 8 production back sheet**, whichever is actually available at the right caliper/grade, and show the **second sheet as a contingency**. The inherited two-sheet row includes same-batch finish, defect and service allowance; do not charge that second sheet and another full back-panel mockup separately. Preserve sufficient same-stock coupons and the removal-service test.

## Walnut fields, F01 cores and oak borders

The production/trial count is four left plus three right, not ten fronts. The full five-front layout is an approval exercise; P-22 calls for two physical full-size fronts, not another five physical walnut fronts.

| Family | Count including trials | FP01 walnut bounding rectangle | F01 core bounding rectangle |
| --- | ---: | --- | --- |
| Left | 4 | 40.0925 × 4.7175 in | 40.25 × 4.875 in |
| Right | 3 | 14.0925 × 11.2175 in | 14.25 × 11.375 in |

### FP01 solid walnut

Bounding face area is **8.5472 sq ft** including trials, or approximately **6.1360 sq ft** for production alone. At the global 0.875-in maximum thickness, the seven uncut rectangular finished envelopes represent **7.4788 BF**. The actual facets and notches remove wood; that removal is not a purchase credit.

A planning calculation for **5/4 rough stock** at 65% usable plan-area yield gives `8.5472 × 1.25 / 0.65 = 16.4369 BF`. Budget **18 BF of 5/4 walnut**, including the two trial fields, reasonable trim/selection and small coupons. If flattening/tool holding or the selected boards require 6/4, the same basis is **19.7243 BF**: budget **20 BF of 6/4** instead, not in addition. Actual long blanks need over 40 in usable length; right fields need over 11.2 in across the grain, whether achieved by selected wide stock or an approved edge-joined panel.

4/4 is not an unconditional economical substitute: surfaced stock may be thinner than the required 7/8-in peak, and rough stock needs flattening allowance. Horizontal grain, appearance selection and planar facets remain controlled. There is no inherited requirement for expensive decorative two-flitch matching under the R25 Prism fields; plain F07 balancing veneer is a separate thin layer.

Retain **1 BF separate walnut allowance for J02 wedges** under P-06, or explicitly allocate equivalent suitable straight-grain offcuts from the 18-BF field purchase. Do not silently remove the wedge stock or also charge a second coupon stock lot for P-21.

### F01 stable cores

Seven rectangular core envelopes total **8.8275 sq ft / 0.820099 m²** at the controlled **36.2 mm / 1.4252 in** core thickness. Grip removal is not a gross-stock saving.

A conceptual half-sheet allocation shows that one 24 × 96-in area per layer can contain four 40.25 × 4.875-in left blanks and three 14.25 × 11.375-in right blanks with substantial space for margins and kerfs. One 4 × 8 raw sheet, divided into two matched long strips slightly under 24 in wide, can therefore supply **both thin layers for all seven cores**. This is a useful budget opportunity; it is not an approved cutting layout.

Budget **one 4 × 8 raw plywood sheet for a qualified two-layer core route**, plus its adhesive and calibration/press work. The raw caliper must be selected so the bonded/calibrated F01 core finishes at 36.2 mm; two nominal 18.1-mm layers plus a nonzero bond line cannot simply be assumed to equal 36.2 mm. Nominal 18-mm stock with a qualified bond/make-up route may be suitable, subject to actual measurements and the retained H05 substrate requirements. If this route is not accepted, carry **one additional raw sheet** or obtain a quote for calibrated custom core blanks. Do not also add an entire factory core sheet as a separate purchase.

### F02–F05 solid rift white-oak borders

For each front, before the top grip is cut, gross finished border volume is:

`1.5 × [2 × 0.75 × front height + 2 × 0.5 × (front width − 1.5)] / 144 BF`.

For four left and three right fronts this is **3.0697 BF**. Removing the 7-in top-border opening reduces the modeled border material to **2.8145 BF**. Use the larger figure for stock planning. There are **35 finished border pieces**, because each top border is split into two.

Budget **8 BF gross rift white oak**, inclusive of the two trials and seam/grain coupons. A 2-in nominal stock route with 65% planar yield gives approximately **6.30 BF** before rounding and stock-specific defects. Thick stock is not mandatory solely because the border's front-to-back depth is 1.5 in: suitable rift stock can be oriented into strips, with the 1.5-in dimension across the board and the 0.75/0.5-in visible border widths through thickness. Verify that the resulting exposed narrow faces still meet the approved grain appearance; rotating quartersawn stock can change which face displays quartered figure. Stock orientation and machining losses determine the economical route.

## Oak appearance and veneer/backer coverage gap

P-04's **25 usable sq ft of rift oak** is based on only the B01 faces (17.9157 sq ft) plus a small P02 strip and its mockup (0.5182 sq ft), then allowance. It does **not** cover the case-wide oak appearance required by M01 on D-115. This is a **missing procurement quantity and unresolved facing method**, not authority to substitute clear birch appearance.

A conservative coverage ceiling based on gross case envelopes is:

| Coverage | Net area |
| --- | ---: |
| Both broad faces of base, crown, three uprights and two decks | 134.5972 sq ft |
| One oak appearance face of the two backs | 17.9157 sq ft |
| All perimeter edges of those seven structural panel envelopes | 11.8411 sq ft |
| Total before exclusions | **164.3541 sq ft** |
| With 25% trim/selection allowance | **205.4426 sq ft** |

Budget **approximately 210 usable sq ft of rift-oak facing material** if both case faces and case edges are veneered. This deliberately includes hidden/contact areas before exclusions and is a ceiling-style allowance, not an exposure map. Several upright faces are visible from different bays; replacing one broad face of every panel with cheap backer is not automatically consistent with the appearance requirement. A face-by-face map can lower the amount where one face is truly concealed. Edge treatment may use veneer or another approved method; this area is not a specification for new solid edge lipping.

**Usable coverage is not the same as gross full-sheet buying.** If the product is strictly 4 × 8 veneer sheets with no approved face seams, 24-in uprights and 25-in base/crown widths can force one long face per sheet. A conservative allocation is **ten case face sheets plus one back sheet**, with decks and edge strips taken from suitable remnants: roughly **eleven 4 × 8 sheets / 352 gross sq ft**. Approved leaf assembly, wider/custom material or a verified veneer layout may reduce that waste. Do not price 210 sq ft at a full-sheet product's unit-area rate and imply that seven sheets are proven to fit. Grain direction, matching, trim and supplier sizes still govern.

If purchasing material already oak-faced on the required sides, **replace** the corresponding separate oak-veneer allowance; do not add it again. An oak-faced product still needs the specified birch core, calibrated thickness, joints and balance verified. Adding skins to a finished 1.5-in panel can change joint fit and exposed proportions.

Other balanced layers, including trials:

- **F07 plain walnut face veneer:** 8.8275 sq ft net core-face rectangles; ×1.35 = 11.9171 sq ft. Budget **15 usable sq ft** at the specified compatible thickness, with sufficient leaf sizes. This is additional to solid FP01 walnut.
- **F09/back-panel equalizing backer:** 8.8275 front sq ft + 17.9157 back sq ft = **26.7432 sq ft net**; ×1.35 = 36.1033. Budget **40 usable sq ft**. This assumes the case itself is faced in compatible oak on both broad faces. If some case faces instead use backer, add those areas explicitly and subtract only approved corresponding oak coverage.
- Do not add separate case backer over an oak face already serving the balancing function. Compatibility, layup balance and finished thickness still require approval.

## Hard maple: ten BF is not a secure all-inclusive allowance

Saved production dimensions give the following rectangular material volumes. Rods are counted as square turning blanks, not the smaller finished cylinders; notches and holes are not credited as recoverable stock.

| Maple component | Design basis | Rectangular finished blank BF |
| --- | --- | ---: |
| H03 slide adapters | 10 × 540 × 63.5 × 12 mm | 1.7438 |
| B02 ledgers | 23.3307 ft total, 1.25 × 0.75 in section | 1.8227 |
| R01 rod | One 1.5 × 1.5 × 42-in turning blank | 0.6563 |
| R02 end saddles | Two 50.8 × 63.5 × 65.5-mm envelopes | 0.1791 |
| R03 caps | Two 50.8 × 63.5 × 12.7 plus one 50.8 × 37.95 × 12.7 mm | 0.0451 |
| R04 hanger | One 50.8 × 76.5 × 184.15-mm envelope | 0.3033 |
| Production total | Before milling losses | **4.7502** |
| Plus duplicate R01–R04 fixture | Adds 1.1837 BF | **5.9339** |

The B02 saved model uses long vertical ledgers and shorter horizontal ledgers; the R26 explanatory support diagram uses the alternate corner overlap representation. The summed ledger length is the same. This audit prices the saved-model dimensions and does not release a corner cutting detail.

The finished total understates normal DIY purchase needs. For example, ten adapter rough blanks at approximately 560 × 70 mm from 4/4 material already consume **4.2195 BF**, before defects, versus only 1.7438 BF finished. Two 12-mm strips cannot reliably be resawn from one ordinary 4/4 thickness after saw kerf and planing. The ledgers need about **3.125 BF** as 25 ft of 1 × 1.5-in rough stock before selection. Two oversize rod blanks plus support/cap stock need several more BF, and some blocks need thicker stock than ordinary 4/4.

Budget **14 BF total mixed-thickness hard maple** for a conventional milling route, including the duplicate rod assembly, same-stock coupons and two additional H03 prototype adapters. **12 BF** is a conditional economical target with a selected rough-stock layout and suitable offcuts or a qualified 5/4 resaw route for paired adapters. **10 BF** should remain flagged as an unverified inherited allowance, not accepted as adequate merely because it exceeds net volume. If buying finished rods separately, subtract their allocated rough stock and add the purchased rods once.

## Adhesive, samples and double counting

These are coverage/evidence checks, not adhesive product or spread-rate recommendations.

- For matched **precut** structural blanks, the updated minimum-style calculation is `(6.252246 production + 2.972897 contingency) × 1.10 = 10.1477 m²` of rated single glue-line coverage. If instead laminating all six complete 4 × 8 pairs before cutting, coverage is `6 × 32 sq ft × 1.10 = 19.6211 m²`. The old 10.0966-m² figure is not enough for that full-sheet route. Do not price the full-sheet route and precut route additively.
- F01 core lamination adds approximately **0.8201 m²** of single glue-line area before process allowance, if made from two layers. It is separate from its two veneer bond lines.
- The old **6.5926-m² veneer adhesive floor** was inherited from an earlier front/mockup/backs basis and does not cover all-case oak facing. The all-broad-faces, backs, seven fronts and edge coverage described above is approximately **18.574 m² before allowance**, or **21.36 m² with 15% process allowance**. Confirm actual face map and product-specific spread rates. Purchased pre-veneered stock changes this field-applied coverage.
- P-01 already includes structural coupon/contingency stock; P-02 includes the drawer prototype/coupons; P-06 includes wedge trials; P-07 includes the duplicate rod fixture; P-11 includes its H07 screws. P-19–P-24 are evidence obligations, not automatic additional full material purchases over those allowances.
- The seven-front quantities above already include P-22's two full-size fronts. Do not add another two cores, fields, veneer sets or ten oak-border pieces under a separate mockup line. If a trial fails and must be remade, show a rework contingency explicitly.
- P-12, P-13, P-34 and P-35 already include stated prototype/spare hardware. P-23 may still require incremental approved slide/interlock components and a fixture, but included stock and reused components should be reconciled rather than counted again.
- P-27 interlock rods and P-26 mounting fasteners may be bundled with the selected slide system. No material audit can resolve that until the product is known.
- Finish, cauls, abrasives and test loads remain project allowances. Deduct usable stock already allocated to coupons only after reserving the required sizes; do not assume every structural offcut is the right thickness, species, grain or quality for every other component.

## Conservative budget quantities to carry forward

| Material | Main budget quantity | Conditional economy / contingency |
| --- | --- | --- |
| Structural birch plywood | 12 sheets, 4 × 8, qualified 0.75-in layers | Quote 7 sheets 5 × 10 under revised matched-blank contingency; +2 sheets 4 × 8 if deck rotation blocked. |
| Drawer birch plywood | 3 sheets, 4 × 8, 12 mm | Includes representative drawer prototype and coupons; smaller formats need layout. |
| Back birch plywood | 1 sheet, 5 × 5 or 4 × 8, 9 mm | Keep second sheet as separately visible defect/finish contingency. |
| F01 core stock | 1 raw 4 × 8 sheet for qualified two-layer 36.2-mm finished-core route | +1 raw sheet or custom-core quote if route/quality requires; includes two trials. |
| FP01 solid walnut | 18 BF, 5/4 | Alternative 20 BF, 6/4; includes two trials. |
| J02 walnut wedges | 1 BF | May be explicitly allocated from compatible field offcuts. |
| Solid rift-oak borders | 8 BF gross | Includes two trials and coupons; stock orientation/grade governs. |
| Hard maple | 14 BF mixed thickness | 12 BF conditional selected-stock route; 10 BF unproven. |
| Case/back oak facing | 210 usable sq ft as leaf/custom-layout allowance | If restricted to 4 × 8 sheets, carry roughly 11 sheets until a better layout is proven; exclude facing already bought on panels. |
| F07 plain walnut veneer | 15 usable sq ft | Actual product/leaf size and thickness must fit. |
| F09/back equalizing veneer | 40 usable sq ft | Does not include extra case faces changed to backer by later approved face map. |
| Adhesives/finish/consumables | Coverage and process-based project lots | Recalculate from chosen facing and lamination routes; no arbitrary duplicated coupon lot. |

All savings in this audit preserve the intended geometry only when the stated stock, caliper, grain and evidence conditions are met. Final quantity release still requires a practical stock layout and supplier measurements.
