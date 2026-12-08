# Manual local print and assembly handoff — detailed proposal R1

**Planning only. Do not print, purchase, or give away the object on the authority of this document.**
Original design: **Renovatius**, Reddit reference; the client-supplied MakerWorld files name **AdrianS**, model **3281512**. This package is a private review of those originals, not a replacement bonsai design or a public remix.

## 1. Source of truth and scope

Use the untouched files under `source/`:

| Selected original | Profile / role |
|---|---|
| `Large+Magsafe+Bonsai+(25W)+by+AdrianS+v1.1.3mf` | Large Bonsai, Apple 25W braided-cable version; profile 988434590 |
| `MagSafe+Bonsai+Apple+Watch+Upgrade+Kit.3mf` | Left Watch leaf; profile 987884660 |
| `MagSafe+Bonsai+2nd+MagSafe+(25W)+Upgrade+Kit.3mf` | Top secondary 25W MagSafe/AirPods leaf; profile 987887403 |

The two 15W files and iPhone Duo upgrade are archived but **not selected**. Do not mix their charger recesses with the 25W selection. The top 25W profile contains a misleading plate-name string mentioning 15W; its file, profile title and actual `Leaves_MS_Top_25W.stl` mesh identify the selected 25W version. File checksums are in `source/manifest.json`.

Read the supplied creator guide: `source/Auxiliaries/Assembly Guide/MagSafe Bonsai Assembly Guide.pdf`. Its three pages were inspected. The complete original packages retain attribution, support modifiers and project metadata. The source meshes are closed by edge-incidence checks; this does not prove every internal passage or physical fit.

The prepared **unsliced working project** is `slicer/three-device-original-meshes.3mf`. It removes the two plain leaf instances, inserts the original Watch and 25W top leaves, changes plate placement and printer settings, and preserves triangle geometry. Upgrade volume IDs were made unique for Bambu Studio import; mesh subtrees remain byte-identical. An intermediate ID-collision result was rejected and is not the proposed slice. The final slice verifies all 20 correct pieces and their triangle counts.

Raw STL exports in `review/original-mesh-exports/` are faithful extractions for inspection, **not the preferred printing files**: they lack the original 3MF modifiers, print orientations and adaptive-layer settings. Do not print either assembled `.blend` scene or its device/cable/LED proxies.

## 2. Review decisions and release conditions

The client approved the concept direction, selected the glowing lantern/base and the green/brown/pale-gray/gray/sand palette, and confirmed one H2D, one AMS, and two installed 0.4 mm nozzles. The available 0.2 mm nozzles are not selected. The client's Bambu Studio version, exact recipient devices, cases, bands and existing chargers remain unknown by the client's explicit choice; this is a **limited-fit proposal**, not universal compatibility.

Before any physical release:

1. Obtain separate detailed-design approval covering this source selection, hardware, limits, palette and optional backing shims. No spending limit or purchase has been approved.
2. The canonical inventory was successfully read **online, without downloading/exporting or mirroring its rows**. The client then confirmed enough Dark Green, Dark Chocolate, Ash Gray, Nardo Gray and Desert Tan for the project allocations below, and intends to get white. Use those owned colors and the specified new Ivory White roll. Weigh usable filament before each long plate; the confirmation is not a physical measurement or reservation. Empty local matches were not used to infer missing stock.
3. Prefer already-owned chargers only if their exact model, dimensions and connector match the selection below. Otherwise obtain ordinary purchase approval for the exact listings and refreshed availability/price; do not silently substitute a newer charger.
4. The client supplied Standard Digital File License wording restricting transfer/distribution of printed versions as well as files. A no-payment gift is the client's intention, **not verified creator permission**. Obtain written creator clarification/permission before gifting. No sale, service fee, public file hosting or redistribution is included. See `source/license-review.json`.
5. Complete the actual-machine slicer review and staged physical fit tests below. Any failure stops the relevant stage and returns the issue for a specific revision; do not reshape the original design on the fly.

## 3. Defined hardware and fit limits

### Charging hardware proposal

- **Two Apple MagSafe 25W, 1 m, 2024 A2580 / MX6X3LL/A**: one in the trunk for the iPhone and one in the top leaf for AirPods. Apple mechanical drawing: **55.50 mm diameter × 4.37 mm thick**, braided cable **3.05 mm diameter**, USB-C overmold **12.35 mm wide × 6.49 mm thick × 19.38 mm long**, excluding the projecting metal plug. Verify the delivered item markings and dimensions. These are drawing values, not measurements of an owned item.
- **One Apple Watch woven 1 m USB-C fast charging cable, MT0H3AM/A**. Its actual puck and overmold dimensions have not been established from a reliable mechanical drawing. Measure the selected factory item; do not substitute retailer package dimensions for puck dimensions. The original Watch recess is **27.95 mm nominal diameter × 6.00 mm deep**. The Watch puck shown in the render is only a 27.5 × 6 mm reference proxy, not a measurement claim.
- **One Bambu LED Lamp Kit 001, MH001**, warm white, factory 5 V / 3 W USB kit, listed **59 mm diameter × 18 mm overall height**, approximately 1.5 m lead. Use the exact creator-specified kit and original twist-lock base lid. Check the received kit against its listing; no other LED generation or loose electrical assembly is assumed compatible.
- **One external UGREEN Nexode 100 W 3C1A, SKU 40737**. Proposed four-port allocation: C1 phone MagSafe, C2 AirPods MagSafe, C3 Watch, USB-A LED. The manufacturer's simultaneous-use diagram assigns 45 W / 30 W / 10.5 W / 10.5 W respectively. These are adapter allocations, not promised charging rates. Fast Watch charging and sustained 25 W phone charging are not acceptance promises. Keep the mains adapter outside the printed object, uncovered and ventilated.

### Source interfaces and explicit adaptation

The main and top MagSafe recesses are each **55.70 mm nominal diameter × 4.50 mm deep**. Relative to the A2580 drawing this gives **0.20 mm diametral clearance** before printer tolerance, and a nominal face 0.13 mm below the rim without a shim. Proposed for detailed approval: one **removable, nonmetallic PET backing disk, 50 mm diameter × 0.30 mm thick**, behind each puck, not between puck and device. This places the nominal puck face **0.17 mm above the rim** while leaving the original printed mesh untouched. This is a reversible assembly adaptation, not a proven retention or thermal solution. If the puck is secure and its face already clears the actual rim without a shim, omit it and record the measured result. If neither arrangement retains the puck, stop for review; do not add unapproved glue or alter the recess.

All branch sockets, garden sockets, torii joints, stepping-stone pins and base connections remain the original friction-fit geometry. The digital assembly uses rigid placement matched to original seating features; it is not a source-provided fully assembled CAD scene. Physical seating determines final tolerances.

### Limited device envelope

- **Phone:** a MagSafe-equipped iPhone/case assembly within a reviewed **85 W × 170 H × 13 D mm** envelope, with centered magnetic attachment, is the planning target. Apple drawings were inspected for iPhone 17 Pro Max: bare body 77.98 × 163.43 × 8.75 mm; the magnetic region is vertically centered. This is a size reference, not certification of all cases or other iPhone generations. Use a genuine MagSafe-compatible case, preferably no more than 2.1 mm rear material; check camera bumps separately. No promise for non-MagSafe iPhones, arbitrary add-on rings, wallets, kickstands or metal-backed cases. No phone tray, clamp or rescaling is proposed.
- **Watch:** reference body envelope **39 W × 46 H × 12 D mm**, with a band that can open flat. A 49 mm Ultra, closed Solo Loop or bulky protective case is not covered without a new fit check. Verify case back contact and strap clearance with the actual watch.
- **AirPods:** use a verified wireless/MagSafe charging case, back down on the upper puck; the reviewed rounded envelope is **65 × 47 × 24 mm**, not a wired-only case. The AirPods Pro 2 USB-C MagSafe case drawing provides a 60.62 × 45.21 mm front envelope. AirPods Pro 3 is slightly taller than the reviewed envelope and remains unverified; do not automatically include it. Remove bulky aftermarket shells. Verify the lid's opening motion and charging indicator accessibility.

The simplified vertex/envelope screen found no penetrating original vertices for the phone box or rounded AirPods reference envelope. It is **not** an exact-device triangle collision test, camera-clearance proof, insertion sweep or physical fit test. Minimum sampled phone clearance to the garden was about 16.56 mm; puck/rim clearance remains only 0.17 mm nominal. See `review/assembly-review.json`.

## 4. Dimensions, colors and consumables

- Original assembled nominal envelope: **292.18 W × 207.89 D × 318.96 H mm**, derived from the rigid original-mesh review assembly, excluding loose cables and pads.
- Upper pot: **250 × 190 × 43 mm**. Lower pot: **236 × 176 × 30.97 mm**. Garden insert: **229.60 × 169.60 × 19.50 mm**. Tree part: **177.70 × 102.95 × 242.59 mm**. Largest upgraded leaf: **209.13 × 104.22 × 59.43 mm**.
- Reserve a desk working zone approximately **330 W × 300 D × 360 H mm** for branch overhang, rear leads and lifting devices; this is an operating allowance, not a rescale instruction.
- Target matte palette: foliage `#68724D`, brown bark approximately `#4D3324`, pale gray pot `#9B9EA0`, gray ornaments `#757575`, sand garden `#E8DBB7`, white functional reflectors. Render illumination changes their apparent brightness; the selected owned colors are client-confirmed, with finished shade acceptance under room light. No red torii is included in this selected palette.
- Planning material baseline: **1.75 mm matte PLA, Bambu PLA Matte H2D preset**, density 1.32 g/cm³. Equivalent owned filament is not automatically interchangeable with its flow/temperature profile: if the verified stock is another grade, load the manufacturer's matching H2D profile, calibrate and reslice before printing, retaining all creator geometry and interface settings.
- Shop consumables: two optional PET backing disks above; four **15 mm diameter × 1 mm nonslip silicone pads**, centered approximately X ±100 / Y ±65 mm under the lower pot; removable cable labels; a soft pull string; basic deburring tools. Pads add approximately 1 mm to overall height. No glue, paint, loose ballast, mains wiring, soldering, packing or shipping materials are required.

## 5. Actual H2D slicer review and plate plan

An official **Bambu Studio 02.08.02.61** Linux AppImage was downloaded from the official release and its SHA-256 verified. A real local, offline slice was run—**not the FabSync simulated slice adapter**. No printer was connected and no code was sent.

Use `slicer/three-device-original-meshes.3mf` as the starting project. The actual local result is `slicer/h2d-preview/h2d-three-device-sliced.3mf`; evidence, measured digital toolpath bounds and per-plate estimates are in `toolpath-review.json`, `result.json`, `effective-settings.json` and `slice.log` in that directory.

**Important:** result.json reports success, all eight plate warning strings are empty, the correct mesh triangle counts match, and all parsed object/support extrusions fit the common H2D reach **X 25–325 / Y 0–320 / Z 0–325 mm**. However, the CLI log contains unrecognized H2D T1001/T65535/T65279 commands and ZFiller clipping diagnostics. Preserve those diagnostics. **This is not a clean production G-code release. Do not send the planning G-code files directly.** On the real machine's installed Bambu Studio, select its actual H2D profile and AMS-connected standard-flow 0.4 mm nozzle, reslice, inspect every layer and resolve any actual GUI errors before an approved print. No `--no-check` option was used.

Baseline: Textured PEI plate; 0.20 mm first layer and nominal layer height; 0.50 mm first-layer line width, 0.42 outer / 0.45 inner; two walls except the original tree's four; five top / three bottom layers; 15% grid except leaves at 10% (the two upgrade leaves use adaptive cubic). Retain creator variable layer profiles on garden, pebble and torii top. PLA baseline **220°C nozzle / 55°C bed**, 25 mm³/s standard-nozzle volumetric limit, approximately 200 mm/s outer and 300 mm/s inner speed limits subject to cooling/overhang/flow caps. Do not select high-flow or 0.2 mm variants. Chamber heater off for PLA; follow the H2D's PLA ventilation guidance.

| Plate | Parts / color | Actual local estimate | Material |
|---|---|---:|---:|
| 1 | Original 25W tree / brown | 4 h 50 m | 141.1 g |
| 2 | Original Watch left leaf + 25W top leaf + plain right leaf / green | 6 h 34 m | 194.9 g |
| 3 | Upper pot / pale gray | 3 h 53 m | 131.6 g |
| 4 | Lower pot + twist-lock lid / pale gray | 2 h 58 m | 118.1 g |
| 5 | Garden insert / sand | 3 h 41 m | 172.0 g |
| 6 | Lantern 2 pieces, torii 2, pebble 1, stepping stones 5 / gray | 1 h 16 m | 27.0 g |
| 7 | Top reflector / white | 1 h 55 m | 108.1 g |
| 8 | Bottom reflector / white | 2 h 28 m | 123.9 g |

Total **27 h 35 m and 1,016.7 g** from the local slice, including modeled supports/brims and slicer overhead, not measured machine time. The earlier help prompt's 27.87-hour figure was a transcription error; this table and `result.json` govern. Allow at least **20% filament reserve (about 1.22 kg)** plus machine calibration/purge and potential reprints. Round available allocations upward: green 235 g, brown 170 g, pale gray 300 g, gray 35 g, white 280 g, sand 210 g. The client confirmed enough of the five selected colored materials; white replenishment is proposed. These are project allocations, not physically weighed or reserved stock. For scheduling, provision approximately **33 machine hours plus 2–4 hands-on hours**, cooling/changeover and any failed-fit reprints; elapsed local days depend on supervision and availability. Creator's roughly eight plates/27 hours remains a separate reference estimate.

Keep each plate single-color. One four-slot AMS is sufficient with manual spool changes between plates: load brown/green/pale gray/gray for the functional and pot plates; load white and sand later for the garden/reflectors. Check the physical AMS-to-nozzle connection rather than assuming the project's virtual filament numbers are AMS slot numbers.

Original special settings:

- Tree: four walls; no support; 5 mm inner/outer brim with 0.3 mm object gap; rear seam; external fuzzy skin 0.20 mm thickness / 0.40 mm spacing, with original interface-exclusion modifiers intact.
- Top upgraded leaf: normal automatic snug supports, 8° threshold, build-plate-only; no brim; 10% adaptive cubic; rear seam. Remove accessible support from the original underside/branch interface without enlarging it.
- Watch upgraded leaf: no support or brim, 10% adaptive cubic, rear seam. Plain right leaf retains its original 10% settings.
- Upper pot: original upside-down print orientation, automatic tree support from plate, critical regions only; fuzzy skin 0.20 / 0.50 mm. Lower pot has the same fuzzy skin with original modifier regions.
- Torii bottom: original build-plate support and outer brim with 0.3 mm gap. Lantern halves: original external fuzzy skin 0.15 / 0.30 mm. Preserve all other source orientations; no blanket support override.

## 6. Staged real execution, after approvals only

1. Inspect and label all four factory leads while unpowered. Measure the actual pucks and connector overmolds against this plan. If a MagSafe item is not A2580/MX6X3LL/A, or the Watch cable cannot meet the original recess/path, stop before printing. Do not cut, splice or replace connectors to make them pass.
2. Open the working project on the real H2D. Confirm mm units, 100% scale, 0.4 mm standard-flow nozzle, actual filament and PEI plate, original modifiers, support interfaces and bed reach. Review the actual slicer GUI, including all enclosed passages and support removal. Save the operator's final local slice separately. No unresolved GUI error is acceptable.
3. **Print the functional modules first, not all eight plates at once:** plate 2 leaves, then plate 1 tree after the leaf/puck check. This uses unchanged full original parts, not invented fit coupons. Dry-fit both MagSafe pucks and the measured Watch puck; check removal and retention with and without the proposed optional backing disks. These two plates are approximately 11 h 24 m / 336 g of the total estimate. Full-station printing remains gated on their successful connector-passage and retention test.
4. Before the garden/base plates, test actual USB-C passage through the original top leaf/branch, Watch leaf/branch and trunk routes **with all three cables present**. Follow the creator's pull-string/gentle pre-curving technique. Feed the hardest top lead first, then Watch, then front phone; leave modules separate until threading is complete. Do not force a connector, abrade braid, tightly kink strain reliefs or heat-form PLA. If a path fails, stop for a separately approved adaptation or correct original profile—not on-the-fly drilling or rescaling.
5. After the functional test passes, print remaining original plates, allow safe cooling, remove brims/supports and loose strings, and inspect for warping or cracks. Trim only loose support/first-layer flash; do not sand mating diameters or erase fuzzy-skin exclusions without documenting a proposed revision.
6. Following the creator guide, install the LED kit from beneath the lower base with its original twist-lock lid and unpinched factory USB-A lead. Place the bottom white reflector in the light cavity, seat the upper pot on its original pins, add the upper white reflector on its ledge, then the sand-colored garden insert. Keep light windows and rear cable exits clear.
7. Feed the charger leads through the base route and out behind it. Seat the tree, then each correct original leaf without trapping cables. Seat the pucks in the matching recesses, add the two optional backing disks only as approved and tested, and place the lantern, torii, pebble and five stones in their original garden sockets. Fit the four underside nonslip pads. The gray torii is not painted red in this version.
8. Keep all mains hardware external. Connect C1 phone, C2 AirPods, C3 Watch, A LED. Leave an accessible slack loop behind the base; no connector or strain-relief under compression, no tight bend at a factory overmold, no live connector enclosed in a friction joint. Separate labels identify the three charging leads and LED.
9. Perform and record all acceptance tests below. Carry the station by the base, not branches. Steady the base and peel the phone from the magnet rather than pulling sharply. Use indoors, dry and away from direct heat/sun; the garden is printed texture, not a planter and not a container for water or loose sand.
10. Retain the source attribution and local test record. Do not gift until permission and the actual recipient/device compatibility conditions are resolved. **No packing, label, shipment or delivery step exists in this local project.**

## 7. Customer-facing physical acceptance worksheet — all pending

- All 20 original pieces present; no swapped 15W parts, altered scale, cracked branches, warped pot or permanently glued friction joints. Matte palette accepted under room light.
- Both MagSafe faces meet or protrude beyond their actual rims, without rocking; all three pucks remain seated through ten normal device placement/removal cycles while the base is steadied. No backing material lies between a charging face and device.
- All three USB-C leads pass the entire original route together without force, scraping, exposed conductor, compressed braid or pinched strain relief. LED lead and twist-lock lid also clear correctly. Record connector measurements, not guesses from package dimensions.
- Actual phone/case, Watch/band and AirPods wireless case fit simultaneously. No camera, crown/button, case lid or strap collides with a branch. AirPods lid opens sufficiently for normal removal of both earbuds. Recipient-specific model and case limits are recorded.
- With test batteries below their optimized-charge limits, all three show charging within 15 seconds of final connection and show continuing charge/battery gain over a 30-minute simultaneous test with the LED on. No repeated reconnect cycle. Do not claim a particular wattage or fast-charge speed from the adapter label.
- Run a supervised 60-minute simultaneous charging/light test at recorded room temperature. No smell, flicker, thermal warning, softening or deformation; project target: hottest accessible adjacent PLA below 45°C, checked with a suitable thermometer. This is a project check, not certification.
- First use dummy device masses up to phone 300 g, Watch 80 g and case 70 g at the intended positions. On a level desk and a gently tilted 5° test surface in four directions, no tipping or sliding during 60 seconds, and no rocking greater than 0.5 mm at the feet. Catch/protect the object during the test. If it fails, stop for review; do not silently add ballast or glue it down.
- Warm light visible at the lantern windows and base gap, without objectionable direct glare from the normal seated view. Renders illustrate the intended effect only; no luminous output has been measured.

## 8. Prototype versus real build

FabSync's purchase, slicing, printing, shop and fulfillment adapters are simulated. None was used to procure, print, assemble, inspect or deliver this unit. Any later demonstration using them must retain `execution_mode` and `external_effect` and label fabrication/fulfillment simulated. The files and renders here are real local digital artifacts, and the Bambu Studio slice is a real local computation. **There is no physical unit, physical inspection, safety certification or delivery evidence.** Only the manual operator's approved real build and recorded tests can establish those physical outcomes.

## 9. Final sourcing and material decision

The canonical sheet became readable on retry; the client confirmed sufficient owned Dark Green, Dark Chocolate, Ash Gray, Nardo Gray and Desert Tan for the requested allocations. **No spreadsheet export or row mirror was saved.** Use those materials rather than buying five additional rolls. The client intends to get white and also offered Bone White as acceptable; this package retains **Ivory White 11100 #FFFFFF** for the original optical reflectors and consistent lighting direction, rather than selecting a tinted substitution.

See [exact sourcing and budget](sourcing-and-budget.md) and [structured BOM](bom.json). Five proposed purchase lines: two exact 2024 A2580 MagSafe pucks at $39.99 each, one MT0H3AM/A Watch cable at $29.99, one Bambu MH001 LED kit at $12.00, one UGREEN 40737 adapter at $54.99, and one Ivory White 1 kg roll **with spool** at $22.99. **Total USD 199.95**, comprising $176.96 hardware and $22.99 white filament. No empty refill spools are required by this final purchase proposal.

Prices exclude tax, supplier freight/eligibility or membership charges, electricity and ordinary shop consumables. Reconfirm BJ's eligibility and Bambu regional fulfillment before any approved procurement; do not add a membership or substitute a newer puck without approval. The client's intention to obtain white is not a tool purchase approval or evidence that anything was bought. No paid fabrication or finished-object shipment is included.
