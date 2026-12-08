# Round 3 — independent critique of frozen R21

Reviewed 2026-09-07. Scope: furniture design development / design intent, not fabrication release.

**Recommendation: retain the current appearance and joint geometry; make one compact handoff clarification.** No high-severity geometry or drawing defect was established in this bounded review. The five fronts have actual sculpted fold geometry, and each of the three uprights has two actual complementary base tenon/mortise pairs. All 19 final sheets were individually inspected at whole-page size and at native reading/detail size.

## Independence and evidence

This critic began design inspection only after the explicit freeze/release messages. Earlier versions, critique reports, revision responses, and parent QA verdicts were excluded. The frozen design package was not edited.

- Package: `round21_contour_refinement_design_intent`.
- PDF: `output/pdf/Wardrobe_R21_Design_Intent.pdf`; SHA-256 `11b42582ae7eb657202c02f8157cde0a4b8135dc77d9f56ec9ea8a0ba2d8558b`.
- Saved model: `output/3d/Wardrobe_R21.blend`; SHA-256 `9b8cd55c25b122c2c0e7f06cd74a11003910494c8c460621d2283a11cc167a3a`.
- Pixels: every `output/pages/page-01.png` through `page-19.png`, 2720 × 1760; every page also read in overlapping, unscaled native-pixel halves.
- Current renders: closed front, closed three-quarter, clay front, relief pair clay, open drawers, material relief detail, base pair, deck capture, rod support, and rear supports.
- Current sources read: `design.json`, `model/base_interface.json`, `model/build_model.py`, `model/support_interfaces.py`; current `PURCHASE_INVENTORY.csv` checked for relevant design/handoff evidence.
- Applied furniture-drawing, interlocking-joinery, semantic hard-surface/model-validation, and PDF skills and their relevant references. Their checks were limited to this design-intent stage.

## Finding

### R3-01 — Medium — MISSING COMMUNICATION

**The handoff names load verification without clearly stating the design-use/load basis to be verified.**

**Exact location and evidence:** D-118, view 1, the `P / Fabricator / engineer` row asks for “Case, rod and drawer loads; rack/tip stability,” with “Calculations + loaded prototype” as evidence. D-110 view 5 asks the recipient to verify load on a support sample. D-109 view 3 leaves the exact slide product/load open. No numerical service payload appears on these sheets or elsewhere in the final PDF. The current inventory's P-24 fixture row does, however, contain “Current 60-lb distributed basis,” referring to the rod system and D-110/D-118. The same row says acceptance loads and other test limits remain to be fixed. Thus the drawing recipient cannot tell from the sheets which use requirement is already intended and which load decisions still need designer agreement.

**Consequence:** Hardware and prototype proposals can use different service assumptions while appearing to answer the same handoff. This is a communication gap in the performance brief; it is not evidence that the modeled members or fasteners fail a load case.

**Concrete correction:** Add one short design-use/load-basis note on D-118. Bring the existing 60-lb distributed rod basis into the drawing as an **unverified design target**, subject to confirmation rather than a certified capacity. Identify the still-unagreed drawer/deck payloads as designer-coordinated decisions to settle with the fabricator/engineer before hardware approval or prototype loading. Link the operating condition already drawn on D-103/D-109: one drawer per bank may be open, including the simultaneous two-bank state. Keep the engineer's verification method, test limits, and product ratings delegated; require agreement on their proposed acceptance basis before the tests. Do not invent an unsupported drawer rating or expand the issue into a test manual.

**Verification:** A reader using only D-118 and its two operating/rod references can identify (a) the rod target and its unverified status, (b) who closes the remaining service-payload decisions and when, and (c) the permitted open-drawer state. The revised inventory and drawing must use the same rod target/status. Re-render and read the edited sheet at native size. No geometry change is required for this finding.

## Confirmed design strengths and focused geometry checks

- **Drawer-face creativity:** Material and clay views both show broad diagonal relief channels and a shared turning pattern across the five walnut fields. D-104 fixes the pattern datum, pitch, turn and field boundaries; D-105 fixes the relief depth and minimum stock. The appearance survives removal of wood color and texture. Preserve it.
- **Base requirement met:** Direct ray probes of the saved meshes found six female pockets and six mating male tenons, at X50.8 / 1155.7 / 1600.2 and Y76.2 / 558.8. Each male is 19.05 × 76.20 with 25.40 engagement; each pocket is 19.35 × 76.50 and 25.65 deep. The measured side clearance is approximately 0.15 per face and bottom clearance 0.25. The dimensions and lowering direction agree with D-112. H11 provides a separate removable lift-capture concept with an illustrated underside access sequence.
- **Current support interfaces:** D-110 distinguishes seats, caps, rod and hanger and shows their fixing directions. D-113 shows headed-pin capture by a removable cover, identifies four service directions, and states the withdrawal clearance. D-114 truthfully reverses the bank positions in the rear elevation and distinguishes removable backs from fixed ledgers. The current support source and renders represent these components separately.
- **Human-readable issue:** Page hierarchy, text size, view directions, section labels and the inspected dimension arrows are clear. The small D-107 pocket dimension reads cleanly. The D-114 crown leader terminates in crown material beside the screw; it was checked at native size and is not a defect. Component-level detail is generally kept on its relevant sheet, with concise cross-references.
- **Saved-model health:** The nonmutating skill audit inspected 606 mesh objects and returned zero errors/warnings. The selected base/upright/front meshes had no reported boundary or nonmanifold edges. This supports model integrity; it does not establish structural capacity or all-part interference clearance.

Independent probe records are retained in [round3_evidence](round3_evidence/): `scene_audit.json`, `base_probe.json`, and the nonmutating `base_probe.py` script.

## All-page coverage

“Read” means both the individual whole page and its native reading/detail pixels were inspected. Entries record the focus; absence of a finding is limited to this review's scope.

| Page / sheet | Whole + native | Focus / result |
|---|---|---|
| 01 / D-000 | Read | Hero, issue status and sheet index are coherent. |
| 02 / D-101 | Read | Appearance and relief form read clearly in the rendered views. |
| 03 / D-102 | Read | Front/plan/side identities, overall dimensions, datums and references are clear. |
| 04 / D-103 | Read | Permitted open state and removal instructions are understandable. |
| 05 / D-104 | Read | Shared relief geometry, grip locations and front identities are controlled. |
| 06 / D-105 | Read | Layer stack, grip, minimum relief stock and movement limits are communicated. |
| 07 / D-106 | Read | Exploded drawer plan and rear-bottom assembly direction are legible. |
| 08 / D-107 | Read | Tongue/pocket and bottom-capture sections have readable fit dimensions. |
| 09 / D-108 | Read | Front connector, lower locators, access and remaining core web are identified. |
| 10 / D-109 | Read | Slide envelope, side clearance, travel and interlock state are clear; R3-01 reference. |
| 11 / D-110 | Read | Rod sections, support identities and service direction are clear; R3-01 reference. |
| 12 / D-111 | Read | Six crown stations, opposing wedge entries and joint-fit diagram are clear. |
| 13 / D-112 | Read | Two base pairs per upright and removable tie agree with focused model probes. |
| 14 / D-113 | Read | Pin/cover retention, fastener host and four withdrawal directions are clear. |
| 15 / D-114 | Read | Rear orientation, panel identities, ledger fixing and back removal are clear. |
| 16 / D-115 | Read | Material roles, horizontal walnut grain, grip finish and sample requirement are clear. |
| 17 / D-116 | Read | Principal component and hardware counts are legible and coordinated with the details. |
| 18 / D-117 | Read | Planning quantities and alternative structural-stock routes are understandable. |
| 19 / D-118 | Read | Delegated responsibilities are readable; service-load brief needs R3-01 clarification. |

## Acceptable delegated items and checks not performed

Exact slide/interlock products and drilling templates; proprietary connectors, pilots and thread fit; concealed walnut-field fixation within the drawn movement/stock limits; tooling compensation and production-stock fit coupons; final wedge bearing/preload; finish/color approval; supplier availability; installation survey and anchorage design are reasonable manufacturer/site development items at this stage. Their current open status alone is not a drawing or geometry error.

Physical support loading, drawer cycling, racking/tip stability, fastener withdrawal, repeated assembly, seasonal wood movement, grip comfort and field pull-off tests were not performed. Nor was a complete manufacturer hardware audit, CNC/toolpath audit, full dynamic collision simulation, engineering calculation, material nesting audit or legal/standards compliance assessment. Proposed glides and their floor interface remain part of the installation/product coordination, not validated modeled support geometry. These limits must remain visible when the design advances. R3-01 addresses the missing brief for that later work, not the absence of completed physical testing in this design issue.
