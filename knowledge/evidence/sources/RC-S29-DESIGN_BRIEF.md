# Wardrobe joinery design brief - Revision A

## Joint name and rationale

**Rear-pinned housed-tab knock-down carcass.** Broad shoulders and three separated rectangular tabs provide repeatable bearing and alignment without relying on narrow plywood necks. A deeper rear tab receives an accessible hardwood cross-pin, deliberately removing the last side-closing escape motion. Back diaphragms and wall-anchor rails supply racking and anti-tip restraint.

Drawer boxes use alternating CNC box fingers with captured 6 mm plywood bottoms. Glue is the declared final withdrawal restraint at the drawer corners; the box-finger geometry supplies alignment and bearing.

## Evidence and assumptions

Directly observed in `reference/Pasted image.png`:

- One rectangular two-bay carcass with a full-height divider.
- A 47 in left upper opening.
- Three nominal 7 in left drawer fronts.
- Two nominal 15 in right drawer fronts.
- Both drawer stacks finish at a common lower datum.

Provisional assumptions, inferred rather than measured:

- Overall envelope: 1727.2 x 1828.8 x 609.6 mm (68 x 72 x 24 in).
- Frameless inset-front construction.
- 18 mm void-free plywood carcass; 12 mm plywood drawer boxes; 6 mm backs and drawer bottoms.
- CNC router fabrication with a 6 mm compression cutter.
- 3.2 mm front reveals and 12.7 mm slide clearance per side.
- No doors or hanging rail, because neither is shown.

The image is treated as topology and labeled-dimension evidence, not a perspective-scaled drawing. Confirm the provisional envelope before fabrication.

## Coordinate convention

- +X: left to right; primary side-closing direction.
- +Y: cabinet front to rear; cross-pins insert along -Y from the rear.
- +Z: upward; the partition enters the bottom along -Z and the top later closes along -Z.
- Carcass panel face grain/strong plywood axis is recorded per part in `output/cad/cut_list.csv`.

## Part groups

| Codes | Parts | Separate-solid role |
|---|---|---|
| C01-C02 | Left and right sides | Female housed pockets and rear pin bores |
| C03 | Center partition | Top/bottom male tabs; deck and rail pockets |
| C04-C05 | Bottom and top | Side male tabs; partition female mortises |
| C06-C07 | Left and right drawer decks | Broad bearing shoulders and male tabs |
| A01-A02 | Staggered rear anchor rails | Anti-tip load path; staggered to preserve divider web |
| B01-B02 | Flush full-height 6 mm back diaphragms | Final pin keepers and primary racking restraint |
| P01-P14 | Removable 8 mm hardwood pins | Block the last X withdrawal motion |
| DL1-DL3 | Three left drawer assemblies | 12 mm finger-jointed boxes, 6 mm bottoms, applied fronts |
| DR1-DR2 | Two right drawer assemblies | 12 mm finger-jointed boxes, 6 mm bottoms, applied fronts |
| F01-F06 | Fit coupon and five plugs | Process calibration artifacts, not cabinet members |

The back panels, pins, fronts, drawer boards, bottoms, rails, and carcass panels remain separate objects in the `.blend` file.

## Master interface and allowances

Both sides of each housed-tab interface derive from one nominal male envelope. The male stays nominal; the female receives the complete functional clearance exactly once.

| Quantity | Value | Classification |
|---|---:|---|
| Male tab cross-section | 80.00 x 18.00 mm | Nominal geometry |
| Standard engagement | 6.00 mm | Nominal geometry |
| Rear lock engagement | 12.00 mm | Nominal geometry |
| Female clearance | 0.15 mm per mating side | Provisional functional fit |
| Standard pocket | 80.30 x 18.30 x 6.25 mm | Derived female geometry |
| Rear pocket | 80.30 x 18.30 x 12.25 mm | Derived female geometry |
| Pocket bottom allowance | 0.25 mm | Process/chip allowance |
| Hardwood pin | 8.00 mm diameter x 150 mm | Nominal lock |
| Pin bore | 8.20 mm diameter | 0.10 mm radial clearance applied once |
| CNC cutter | 6.00 mm diameter | Process assumption |
| Socket corner treatment | 3.1 mm male radius or hidden dogbone | Process adaptation, finalize in CAM |
| Random variation | Not yet measured | Must come from coupon data |
| Finish allowance | Not yet measured | Must remain separate from fit offset |

The 12.25 mm rear pocket leaves 5.75 mm of nominal outer wall. The 8.20 mm bore leaves 4.90 mm of nominal radial wall in 18 mm stock. Staggering the two anchor rails avoids opposing deep mortises at one divider elevation.

Derived helper outputs are saved in `cad/joint_specs/derived/`. They report zero preliminary errors or warnings for the standard tab, rear lock tab, and cross-pin specifications.

## Restraint strategy

| Rigid-body motion | Primary restraint in the seated assembly |
|---|---|
| +/-X translation | Housed side walls; rear pins remove the intended side-closing escape |
| +/-Y translation | Pocket end faces, rear lands, and back diaphragms |
| +/-Z translation | Shoulders plus paired top/bottom and deck capture |
| Rotation about X | Three front/mid/rear bearing regions |
| Rotation about Y | Broad shoulders separated vertically |
| Rotation about Z | Wide shoulders, spaced tabs, and back diaphragm |

The carcass intentionally remains guided rather than fully locked until the rear pins seat. The backs then retain access to the pin ends and supply racking stiffness. Floor friction and cabinet weight are not credited as anti-tip restraint.

## Numbered assembly sequence

1. Place bottom C04 flat and lower center partition C03 into its upward-open mortises.
2. Slide left deck C06 from the left and right deck C07 from the right into their partition pockets.
3. Lower top C05 onto the partition tabs while the outer sides remain absent.
4. Slide C01 and C02 inward along +/-X, engaging top, bottom, decks, and their staggered anchor rails.
5. Drill/ream the registered rear bores after dry assembly if they are not pre-machined; insert P01-P14 along -Y.
6. Square the carcass and install B01-B02 on their rear lands.
7. Anchor A01-A02 into verified wall framing using a qualified fastener schedule.
8. Install the selected slides, drawer boxes, and applied fronts.

Disassembly reverses this order after all drawers and back panels are removed. The Blender animation records this sequence from frames 1-140. Sampled swept-path checks are recorded in `output/cad/validation.json`; a static animation is not treated as physical proof.

## Drawer construction

- Left boxes: provisional 1162.05 mm outside width, 533.4 mm depth, 140 mm height, five finger bands.
- Right boxes: provisional 460.35 mm outside width, 533.4 mm depth, 330 mm height, seven finger bands.
- Bottoms: 6 mm plywood captured 6 mm into grooves with 0.25 mm groove-bottom allowance.
- Box width depends on the selected slide manufacturer's actual clearance; 12.7 mm per side is a placeholder only.
- Opposed slide screws in the 18 mm divider must be staggered and shorter than the verified remaining core.

## Digital validation evidence

- 61 deliverable solids checked as separate, positive-volume, closed/manifold meshes.
- Exact left upper opening: 1193.8 mm (47 in).
- Eight declared assembly paths sampled before full seating; no surface-crossing collision was reported.
- Assembled, exploded, front, interior-section, and primary-interface drawing views generated.
- PDF rendered as eight A3 PNG pages and visually inspected; SVG drawings rendered in a browser; DXFs checked for complete R12 sections and EOF markers.
- GLB, OBJ, and individual STL meshes exported. Individual STL coordinates are millimetres and each part is recentered.

This evidence supports only **digitally checked concept** status. The sampled sweep is not continuous motion analysis, mesh geometry is not a production B-rep, and no strength simulation or physical test was performed.

## Fit coupon

Fabricate the F01 gauge and F02-F06 plugs in the same stock orientation, machine, cutter, toolpath, finish, and environmental condition as the cabinet. The five female clearances per side are 0.00, 0.05, 0.10, 0.15, and 0.20 mm. Record measured dimensions, insertion force, play, damage, and removal behavior. Select the fit for a locational hand slide after finish. A coupon validates fit only, never strength.

## Required gates before fabrication or use

1. Confirm all provisional envelope and layout dimensions with the installation site and user.
2. Measure actual plywood thickness and regenerate the model before CAM.
3. Finalize dogbone/male-radius toolpaths, cutter entry, flute length, workholding, and CAM compensation.
4. Select drawer slides; update clearances, holes, screw lengths, and box dimensions.
5. Build the fit coupon and a one-bay representative joint prototype.
6. Test deck deflection, drawer cycling, front-elevation racking, torsion, and intended disassembly.
7. Establish wall substrate, fastener capacity, anchor schedule, expected drawer loads, and safety factors.
8. Perform loaded multi-drawer tip testing; consider a one-drawer-at-a-time interlock where children may have access.
9. Obtain qualified engineering and installation review before consequential use.

The wardrobe is tall furniture with large drawers and must be positively anchored before use. It is not approved for climbing, seating, overhead loading, or child-accessible use without the unresolved engineering and physical validation gates.
