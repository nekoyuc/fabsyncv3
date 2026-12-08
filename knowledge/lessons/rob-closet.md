# Lessons from the closet evidence

This guide is derived from the canonical lesson files below. Edit those records and regenerate this
view with `python knowledge/render_guide.py`. The [index](../index.json) lists evaluation definitions;
the [source register](../sources/rob-closet.json) binds evidence versions. Old lesson IDs resolve through
[aliases](../aliases.json). Detailed checks on the same claim are embedded within its canonical record.

The collection contains documentary planning/review guidance, with no physical fabrication trials or
demonstrated transfer benefit. Source copies, observations and cases can overlap; record counts are not
independent trial counts. Review applicability and evidence before use. Case context is retained in
[dated closet memories](../memories/rob-closet.json), while [FabSync memories](../memories/fabsync.json)
record workflow and ownership context.

## RC-L001: Review drawing comprehension through concrete reader tasks

[Canonical record](RC-L001.json), version 2.

A drawing review should verify whether a reader can identify the physical part, its assembly location, section direction and dimension endpoints; text presence and reference validity alone do not answer those questions.

**Action:** Ask a fresh reader to trace whole assembly to part, explain the cut direction, identify both endpoints, and name each component in the detail. Pair part codes with plain names and local leaders. Retain markups and corrected views as a review case.

**Applies when:** Furniture/casework drawings with coded parts, sections or detached dimensional schedules.; Communication review where model/file checks are already available.; A drawing package is intended to guide another person; Reviewer can inspect the final issued artifact; Parts or thin layers are identified by codes; A reader must transfer information from a detail to an assembly; Multiple projections describe a joint or removable component

**Detailed checks:**

- Ask a fresh reader to locate the part, explain the action and identify dimension endpoints and section direction without coaching; keep structural and file checks separate.
- Pair IDs with plain names, place leaders on the actual part or gap, show both dimension endpoints, and provide a whole-to-detail locator.
- Trace a named cut from the parent view to a true section; show material ownership, voids, orientation, insertion and removal consistently across views.

**Quality:** Direct user markup text and the earlier agent PASS support the mismatch in this project. D-110 target context was visually checked during extraction. Whether R26 fixes comprehension for a fresh builder remains untested. User markups plus R16 and R26 reports document recurring binding problems across revisions of one project. Their recurrence supports the review check; it is not independent fabrication evidence or a measured error rate. Historical critiques document projection contradictions and later reported corrections. No CAD section was regenerated in this extraction; service access and understanding by a builder remain untested.

**Limits:** No measured comprehension improvement or proof of complete R26 client acceptance is available. R26 has not been confirmed understandable by a new physical builder An agent PASS is not client approval Color coding alone does not establish identity A correct target in source code does not prove the exported leader lands correctly Readable linework does not establish geometric correctness An illustrated service path does not establish physical access or retention

**Evidence:** [RC-S06](../evidence/sources/RC-S06-MARKUP_RESPONSE.md), [RC-S05](../evidence/sources/RC-S05-INDEPENDENT_PAGE_QA.md), [RC-S18](../evidence/sources/RC-S18-Wardrobe_R25_Design_Intent_markups.pdf), [RC-S19](../evidence/derived/RC-S19-markups-pdftotext.txt), [RC-S13](../evidence/sources/RC-S13-round16_independent_evaluation_strict_fail.md), [RC-S16](../evidence/sources/RC-S16-round1_critique.md), [RC-S17](../evidence/sources/RC-S17-round3_critique.md).

## RC-L002: Match the full hardware interface before accepting a product

[Canonical record](RC-L002.json), version 2.

A nominal product match can still be incompatible with the designed interface. Compare every controlling envelope, motion, mounting and service requirement before acceptance.

**Action:** Build a requirement-to-vendor-data comparison covering exact model/handing, side space, body height, closed length, travel, fixing, release access and interlock configuration. Record conflicts before ordering or machining and coordinate any design change.

**Applies when:** Purchased components fitting a constrained designed envelope.; Drawer slides and other products where nominal size conceals additional clearances.; A purchased component controls geometry or required operation

**Detailed checks:**

- Verify exact product, side space, height, travel, handing, mounting, release access, load-rating basis and required system components before freezing dependent parts.

**Quality:** A dated project hardware-research report identifies the interface conflict. The current seed preserves that report, not a fresh supplier selection or physical test; recheck current manufacturer data at reuse.

**Limits:** Candidate dimensions are historical documentary evidence, not a newly verified offer or recommendation. The conflict does not prove all interlock products are unsuitable or authorize changing R26. The historical Accuride candidate is not an approved current selection Ordinary slides do not establish the required bank interlock

**Evidence:** [RC-S27](../evidence/sources/RC-S27-DIY_COST_ESTIMATE.md), [RC-S28](../evidence/sources/RC-S28-drawer_pages.py), [RC-S10](../evidence/sources/RC-S10-COST_HARDWARE_RESEARCH.md).

## RC-L003: Derive joinery from a complete measured finished layup

[Canonical record](RC-L003.json), version 2.

Nominal substrate thickness, source units and printed precision do not establish the finished material size or its manufacturing tolerance.

**Action:** Record each substrate, facing, backing and bond layer, plus calibration and finishing operations. Measure a representative completed layup and its variation before locking mating geometry; specify fit/tolerance separately from printed precision.

**Applies when:** Laminated or faced parts where completed thickness controls joints or hardware.; Substitutions between nominal metric stock and inch design sizes.; Bonded or faced stock must meet a controlled finished thickness

**Detailed checks:**

- Specify the full layer stack, measure a representative completed layup and reconcile mating geometry before production machining.

**Quality:** The quantity audit identifies nominal-versus-finished-thickness differences. Arithmetic supports the mismatch, but no real stock, glue line, finished layup variation or fitted joint has been measured.

**Limits:** No qualified closet layup or physical caliper distribution is present in this seed. The documented thickness difference does not establish an adhesive thickness or an approved makeup recipe. Two 18 mm sheets do not establish a finished 38.1 mm panel No adhesive allowance or machine compensation has been calibrated here

**Evidence:** [RC-S09](../evidence/sources/RC-S09-COST_QUANTITY_AUDIT.md), [RC-S27](../evidence/sources/RC-S27-DIY_COST_ESTIMATE.md), [RC-S06](../evidence/sources/RC-S06-MARKUP_RESPONSE.md).

## RC-L004: Validate stock placement before reducing quantities from area totals

[Canonical record](RC-L004.json), version 2.

Material area is a lower-bound planning input; actual stock quantity depends on feasible placements, grain, margins, kerf and defects.

**Action:** Use actual stock dimensions and an explicit placement check with grain/rotation permissions, cut separation, trim and defect exclusions. Distinguish conceptual layouts from approved production nests and record usable offcuts.

**Applies when:** Sheet goods, veneer sheets and other stock formats containing long or near-half-width parts.; Sheet or board quantities are estimated from finished part geometry

**Detailed checks:**

- Check actual stock dimensions, kerf, trim, grain, defects and part-sized remnants in a cutting layout; state conditions on rotated parts and alternate sheet formats.

**Quality:** The documented geometric layout constraints support this planning check. Kerf/trim and grain conditions remain stock-specific; the proposed layouts were not cut or measured in the shop.

**Limits:** The closet audit provides conceptual placements, not a released CAM nest or measured yield. The twelve-sheet planning allowance is project-specific and must not become a universal default. The closet sheet allowances are not a transferable yield factor A conceptual rectangle layout is not released CAM or measured shop yield

**Evidence:** [RC-S09](../evidence/sources/RC-S09-COST_QUANTITY_AUDIT.md).

## RC-L005: Reconcile finish coverage against a surface map

[Canonical record](RC-L005.json), version 2.

A finish or facing quantity should be traceable to the surfaces it actually covers, including applicable edges, backs and balancing layers.

**Action:** Map part faces and edges to finish/material requirements, identify facing already included in purchased stock, calculate net coverage, then convert to gross procurement using the selected format and yield.

**Applies when:** Veneered, laminated, painted or coated assemblies with multiple exposure classes.; Appearance depends on applied veneer, skins, backers or edge treatments

**Detailed checks:**

- Map exposed and balancing faces and edges to materials, then reconcile required coverage with usable purchased formats and approved layups.

**Quality:** The exposure/specification mismatch is documented by the quantity audit. Actual coverage, appearance acceptance, purchased quantity and realized savings remain unverified.

**Limits:** The 210-square-foot value is a project-specific provisional allowance, not a universal ratio or completed purchasing layout. A coverage gap does not authorize a cheaper appearance substitution. The audit allowance is not measured consumption or an approved exposure map Applying facing to finished-thickness stock can change interfaces

**Evidence:** [RC-S09](../evidence/sources/RC-S09-COST_QUANTITY_AUDIT.md), [RC-S22](../evidence/sources/RC-S22-schedule_pages.py).

## RC-L006: Track prototype and reserve allocations to prevent double counting

[Canonical record](RC-L006.json), version 2.

An evidence obligation or sample-review task does not automatically imply another full material purchase when its physical stock is already allocated.

**Action:** Give production parts, physical trials, reserves and proposed rework distinct allocation identities. Map every trial to its included stock and subtract compatible offcuts only when their dimensions and disposition are recorded.

**Applies when:** Budgets combining production BOMs, samples, prototypes, spare stock and contingency.; Estimates combine production items, prototypes, spares, services or alternate materials

**Detailed checks:**

- Tag every quantity by purpose; reconcile included trial stock and bundled hardware; choose among alternatives explicitly; charge remakes as rework.

**Quality:** The audit explicitly traces overlapping trial allowances and mutually exclusive supply routes. No invoice/consumption reconciliation or measured saving has yet tested the corrected estimate.

**Limits:** An allocation must not be removed when an actual extra sample or failed-trial remake requires more stock. No actual consumption, savings or scrap rate has been measured here. A test obligation does not automatically require another complete material set Purchased material is not automatically consumed material

**Evidence:** [RC-S09](../evidence/sources/RC-S09-COST_QUANTITY_AUDIT.md), [RC-S10](../evidence/sources/RC-S10-COST_HARDWARE_RESEARCH.md).

## RC-L007: Resolve source authority and revision before interpreting part IDs

[Canonical record](RC-L007.json), version 2.

A filename, part code, latest timestamp or absence of markup does not establish source authority, persistent identity or approval scope.

**Action:** Declare current issue and release state, scope identifiers by project/design basis/instance/revision, preserve superseded sources and record explicit identity mappings. Import approvals only with their revision, affected scope, reviewer and disposition.

**Applies when:** Projects with multiple design rounds, reused short part codes, migration or partial reviews.; An archive contains several design rounds or reused part codes

**Detailed checks:**

- Declare the governing issue, identify superseded inputs, and scope every part instance and requirement to its project and revision before reusing data.

**Quality:** The inspected entry documents and revision reports identify different governing issues and part counts. Source resolution is directly checkable; transferred benefit on another project has not been measured.

**Limits:** This library does not authorize moving the closet, approving R26 or releasing production. R26 is a dated working basis; check for a superseding authorized issue at reuse. A historical count is not a current BOM quantity A saved source does not import its approval into a new workflow automatically

**Evidence:** [RC-S01](../evidence/sources/RC-S01-README.md), [RC-S06](../evidence/sources/RC-S06-MARKUP_RESPONSE.md), [RC-S09](../evidence/sources/RC-S09-COST_QUANTITY_AUDIT.md), [RC-S25](../evidence/sources/RC-S25-README.md), [RC-S29](../evidence/sources/RC-S29-DESIGN_BRIEF.md), [RC-S16](../evidence/sources/RC-S16-round1_critique.md), [RC-S17](../evidence/sources/RC-S17-round3_critique.md), [RC-S04](../evidence/sources/RC-S04-README.md), [RC-S08](../evidence/sources/RC-S08-README.md).

## RC-L008: Match each completion claim to the evidence that can support it

[Canonical record](RC-L008.json), version 2.

A simulation result, a digital geometry check, a human report and a physical measurement support different completion claims; their provenance must survive summaries and reviews.

**Action:** Keep evidence type and verification status separate. Require evidence appropriate to the specific physical acceptance criterion, preserve unknown readings as unknown, and maintain distinct digital, fabrication and installation states.

**Applies when:** Hybrid digital/physical workflows, simulated adapters and any review that combines model and workshop evidence.; A pass or completion is being used to justify a next stage

**Detailed checks:**

- Record what each check establishes, its source revision and its limits. Keep product, fit, capacity, appearance and installation holds separate from digital checks.

**Quality:** The source reports explicitly separate category passes and physical holds. This supports a workflow boundary, not a physical performance claim or evidence that a new release gate has been implemented.

**Limits:** A null measurement does not invalidate a clearly identified digital check, but cannot supply a required physical reading. No real physical inspection adapter or released closet is established by this seed. Zero sampled collision does not rate strength or validate all motion R26 drawing completion does not authorize production

**Evidence:** [RC-S01](../evidence/sources/RC-S01-README.md), [RC-S22](../evidence/sources/RC-S22-schedule_pages.py), [RC-S31](../evidence/sources/RC-S31-shopkeeper.py), [RC-S13](../evidence/sources/RC-S13-round16_independent_evaluation_strict_fail.md), [RC-S11](../evidence/sources/RC-S11-ITERATION_RECORD_R10.md), [RC-S12](../evidence/sources/RC-S12-round10_zero_collision_sweep_audit.json), [RC-S17](../evidence/sources/RC-S17-round3_critique.md), [RC-S07](../evidence/sources/RC-S07-QA.md).

## RC-L009: Make knowledge retrieval and application explicit

[Canonical record](RC-L009.json), version 2.

Writing a lesson file does not demonstrate that a later agent receives it, applies it or improves because of it.

**Action:** Provide a small index with stage/topic/scope tags; explicitly load matching reviewed records and supporting evidence. Record selected lesson IDs/versions and check resulting behavior. Change collection policy and application behavior together when implementing physical timing capture.

**Applies when:** FabSync in the inspected implementation and other systems using external knowledge files.

**Quality:** The retrieval gap is supported by source inspection. No before/after model evaluation or cross-project improvement has been measured.

**Limits:** This seed registers reference material but does not implement automatic retrieval, physical timing collection or model training. Reinspect code after application changes; the current loader behavior is not a permanent system property.

**Evidence:** [RC-S30](../evidence/sources/RC-S30-app_server.py), [RC-S32](../evidence/sources/RC-S32-timing.md), [RC-S33](../evidence/sources/RC-S33-ARCHITECTURE.md).

## FS-L-RC-006: Verify changes in saved geometry and dependent artifacts

[Canonical record](FS-L-RC-006.json), version 2.

The R25 package explicitly states that its parameter record does not automatically reshape the saved geometry seed.

**Action:** Identify which source actually creates geometry; after a change inspect saved geometry, drawings and quantities against the changed requirement.

**Applies when:** A model combines authored geometry, parameters and generated documentation

**Quality:** The R25 README explicitly describes the non-driving parameter record. This supports the package-specific warning and a general verification check; the model generator was not rerun here.

**Limits:** This is a package-specific architecture example, not a claim about every parametric model Changing a configuration file alone is not proof of a geometry change

**Evidence:** [RC-S16](../evidence/sources/RC-S16-round1_critique.md), [RC-S17](../evidence/sources/RC-S17-round3_critique.md), [RC-S01](../evidence/sources/RC-S01-README.md), [RC-S04](../evidence/sources/RC-S04-README.md), [RC-S08](../evidence/sources/RC-S08-README.md).

## FS-L-RC-012: Separate display units from geometry and tolerances

[Canonical record](FS-L-RC-012.json), version 2.

R26 changed presentation to inches while retaining native millimeter geometry and a separately identified coordinate conversion.

**Action:** Declare source and displayed units, convert consistently, preserve identifiers and master precision, and specify fabrication tolerances independently of displayed decimals.

**Applies when:** Geometry and drawings use different units or a display conversion is requested

**Quality:** The preserved reference notes explicitly distinguish native coordinates, converted display values and tolerances. No coordinate regeneration was performed here; the user unit preference is scoped to the closet.

**Limits:** This user preference for inch drawings is not a default for other clients M6 is a thread designation, not an unconverted length

**Evidence:** [RC-S05](../evidence/sources/RC-S05-INDEPENDENT_PAGE_QA.md), [RC-S18](../evidence/sources/RC-S18-Wardrobe_R25_Design_Intent_markups.pdf), [RC-S19](../evidence/derived/RC-S19-markups-pdftotext.txt), [RC-S06](../evidence/sources/RC-S06-MARKUP_RESPONSE.md), [RC-S01](../evidence/sources/RC-S01-README.md), [RC-S04](../evidence/sources/RC-S04-README.md), [RC-S08](../evidence/sources/RC-S08-README.md).

## FS-L-RC-013: Use an early visual review when appearance is still unresolved

[Canonical record](FS-L-RC-013.json), version 2.

R14 stopped at an adverse concept reading; later critiques also used neutral views to distinguish shape from wood color and texture.

**Action:** Present a small representative concept under the actual brief before expanding unresolved appearance into a full package; record the reviewer and preserve the rejection reason.

**Applies when:** Visible design direction remains unselected; A lightweight view can answer the current appearance question

**Quality:** An agent rejected the R14 concept under its particular brief, and the record stopped at concept stage. The proposed broader early-review benefit is a heuristic; human preference transfer and time savings are untested.

**Limits:** The R14 aesthetic rejection is an agent judgment, not a universal preference No time saving was measured; do not extrapolate a specific aesthetic rule

**Evidence:** [RC-S16](../evidence/sources/RC-S16-round1_critique.md), [RC-S17](../evidence/sources/RC-S17-round3_critique.md), [RC-S14](../evidence/sources/RC-S14-AESTHETIC_PREFLIGHT_R14.md), [RC-S15](../evidence/sources/RC-S15-CONCEPT_STUDY_RECORD_R14.md).

## FS-L-RC-014: Validate intermediate insertion and service states

[Canonical record](FS-L-RC-014.json), version 2.

A final assembled arrangement did not by itself establish a workable drawer-bottom insertion and rear-closure sequence.

**Action:** Check intermediate states, insertion direction, inaccessible fasteners and removal paths on the current solids; record required sequence dependencies and physical trial limits.

**Applies when:** A component captures or blocks another component during assembly

**Quality:** The R10 iteration and saved audit report a sequence correction and zero intersections for sampled states. This is archived digital evidence only; continuous collision freedom, fit and physical serviceability are unverified.

**Limits:** The R10 sequence is a historical example, not production instruction for R26 Sampled digital sweeps do not establish continuous clearance, fit, preload or physical access

**Evidence:** [RC-S16](../evidence/sources/RC-S16-round1_critique.md), [RC-S17](../evidence/sources/RC-S17-round3_critique.md), [RC-S11](../evidence/sources/RC-S11-ITERATION_RECORD_R10.md), [RC-S12](../evidence/sources/RC-S12-round10_zero_collision_sweep_audit.json).

## FS-L-RC-015: Classify missing communication, open design and delegated development

[Canonical record](FS-L-RC-015.json), version 2.

The markup response distinguishes unclear communication from an undecided requirement and from implementation assigned to a supplier or fabricator.

**Action:** For each issue state its class, owner, controlled boundary, required evidence and due gate. Fix unclear drawings; agree undecided use/load criteria; request vendor implementation within the stated interface.

**Applies when:** A design handoff has unresolved content

**Quality:** The R26 markup response and load-brief critique explicitly distinguish communication, unresolved requirements and delegated development. These support issue triage without claiming that the open items are resolved.

**Limits:** A missing explanation should not be hidden as a fabrication hold Delegation does not justify inventing proprietary geometry or unsupported ratings

**Evidence:** [RC-S05](../evidence/sources/RC-S05-INDEPENDENT_PAGE_QA.md), [RC-S18](../evidence/sources/RC-S18-Wardrobe_R25_Design_Intent_markups.pdf), [RC-S19](../evidence/derived/RC-S19-markups-pdftotext.txt), [RC-S06](../evidence/sources/RC-S06-MARKUP_RESPONSE.md), [RC-S17](../evidence/sources/RC-S17-round3_critique.md), [RC-S22](../evidence/sources/RC-S22-schedule_pages.py), [RC-S07](../evidence/sources/RC-S07-QA.md).

## FS-L-RC-016: Preserve quotation basis, order units and uncertainty

[Canonical record](FS-L-RC-016.json), version 2.

The hardware research contained ambiguous retailer order units and distinguished search/price observations from quotations and approved purchases.

**Action:** Record source/date, currency, pack contents, order unit, inclusions, delivery and quote status. Keep conditional totals conditional until the supplier or checkout resolves them.

**Applies when:** Purchasing depends on web listings, bundled items or price allowances

**Quality:** The dated sourcing record explicitly preserves ambiguous order units and conditional totals. It supports retaining uncertainty; prices, stock, fulfillment and actual purchase outcomes remain unverified.

**Limits:** No historical price, stock figure or lead time is a current promise Research records are not evidence of purchases

**Evidence:** [RC-S10](../evidence/sources/RC-S10-COST_HARDWARE_RESEARCH.md).
