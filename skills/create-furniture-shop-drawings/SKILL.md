---
name: create-furniture-shop-drawings
description: Create, audit, revise, and release fabrication- and installation-complete shop drawings for loose furniture, built-in casework, and hybrid wood/metal/glass/upholstery pieces from approved design intent. Use when Codex must translate an approved furniture or casework package into coordinated plans, elevations, sections, details, schedules, part IDs, BOM/cut lists, hardware machining, assembly or installation information, RFIs, deviation logs, or fabrication-release QA. Do not use for architectural, interior, landscape, or generic construction shop drawings, or to redesign unresolved design intent.
---

# Create Furniture and Casework Shop Drawings

## Enforce the operating boundary

- Limit the work to loose furniture, built-in casework, and their integrated wood, metal, glass, stone, solid-surface, or upholstery components.
- Translate approved design intent into build information. Do not invent or redesign visible form, proportions, interfaces, performance, materials, finish, or specified construction.
- Treat joinery, process breaks, fixtures, and shop assembly as manufacturer means and methods only when the contract does not control them. Still document the selected method completely enough to fabricate and inspect it.
- Convert any change affecting appearance, performance, material, interface, code obligation, cost, schedule, or another trade into a clearly identified proposed substitution or deviation. Obtain explicit approval; never bury it in a drawing.
- Stop fabrication release when a controlling requirement is unapproved, contradictory, or materially ambiguous. Continue only with a clearly marked coordination or RFI package carrying `NOT FOR FABRICATION` status.
- Keep architectural backgrounds, room geometry, utilities, substrates, blocking, and other-trade work as coordination context only. Do not expand the scope into architectural or generic construction documentation.

## Load the essential references

- Read [references/release-checklist.md](references/release-checklist.md) before authoring a new set, auditing a set, or recommending fabrication release. Apply its base checks and only the relevant product branches.
- Read [references/source-notes.md](references/source-notes.md) when applying AWI requirements, explaining provenance, or using a precedent. Treat the current AWI public pages as the contemporary submittal checklist when applicable; treat every sample and historical book as precedent only.

## Declare the issue state

Label the package and every exported sheet with one unambiguous state:

- `INTAKE / RFI`: document missing or conflicting design inputs; do not detail unresolved fabrication decisions as facts.
- `COORDINATION - NOT FOR FABRICATION`: coordinate geometry, interfaces, vendor data, field dimensions, and proposed means and methods.
- `SUBMITTAL - NOT FOR FABRICATION`: issue for review with deviations and substitutions itemized separately.
- `FABRICATION RELEASE`: issue only after every release-critical item passes, every required approval is recorded, and every drawing/schedule is revision-aligned.
- `INSTALLATION RELEASE`: issue only after controlling field dimensions, substrates, blocking, service interfaces, attachment criteria, and installation sequence are verified.

Do not infer approval from silence, an undated mark, or a drawing that merely depicts a change. Follow the project-specific approval procedure. Preserve the reviewer, date, status, source revision, and affected items.

## Translate design intent without redesigning

### 1. Inventory and freeze the source basis

Create a source register before drawing. Record every design drawing, model, specification section, finish schedule, approved sample, RFI, substitution, vendor sheet, site survey, and approval with identifier, revision/date, authority, scope, and superseded status. Reject mixed-revision inputs until reconciled.

Follow the contract's stated order of precedence. If the order is missing or two controlling sources conflict, raise an RFI instead of choosing silently.

### 2. Build a requirement ledger

Assign each requirement and dimension one status:

- `CONFIRMED`: directly controlled by an approved source.
- `MFR M&M`: a manufacturer means/method within delegated responsibility.
- `ASSUMPTION - APPROVAL REQUIRED`: a provisional choice that cannot support release.
- `SUBSTITUTION / DEVIATION`: a proposed departure with reason and cost, schedule, performance, and coordination impacts.
- `RFI`: an unresolved question with affected item, decision needed, due date, and consequence.
- `FIELD VERIFY / HOLD`: a site-dependent value that blocks affected fabrication.
- `BY OTHERS`: a coordinated responsibility with named provider and required information date.

Link each confirmed value to its source. Keep assumptions, substitutions/deviations, and RFIs in separate schedules; never let graphic linework make them appear approved.

### 3. Establish controlled geometry

- Decompose the object into installation assemblies, shop assemblies, parts, and purchased components. Assign stable item and part IDs before scheduling.
- Establish a small datum system: finished-floor or base plane, primary faces, centerlines, reference edges, and installation control points. Dimension from stable datums instead of chained inferred geometry.
- Distinguish overall, opening, interface, finished, rough-cut, machining, nominal, and actual dimensions. State units, rounding, scale, and general versus specific tolerances.
- Make the model or a declared dimension ledger the single source of truth. Derive coordinated views and schedules from it where tooling permits.
- Show enough plans, elevations, sections, exploded/assembly views, and enlarged details to remove fabrication and installation inference. Never direct the shop to scale a drawing.

### 4. Resolve materials and visible intent

For every part or surface class, specify substrate/core, actual thickness, face and back materials, exposed/semi-exposed/concealed status, edge treatment, grain or directional pattern, veneer species/cut/match sequence, finish system/code, and approved sample reference. Show leaf, panel, room, or continuous-pattern layout where relevant.

Reconcile balanced construction, edge buildup, finish thickness, and actual purchased sheet or solid-stock dimensions with the finished geometry. Preserve intentional reveals, alignments, shadow gaps, color breaks, and book/sequence matching.

### 5. Engineer fabrication within the delegated scope

- Detail joinery geometry, shoulders, haunches, splines, dowels, biscuits, screws, weldments, adhesives, fasteners, clamping or cure constraints, and inspection faces as applicable.
- State fits, tolerances, clearances, adjustment ranges, and datum references at every functional interface. Check tolerance stackups, drawer and door operation, hardware envelopes, tool access, finish buildup, and service access.
- Accommodate wood movement across grain. Identify restrained and floating directions, seasonal allowance, slotted or elongated fixing, panel freedom, and mixed-material differential movement.
- Specify hardware by manufacturer, exact model/order code, finish, handedness, quantity, capacity, overlay/inset condition, opening range, accessories, and current manufacturer-document revision. Dimension machining from the component datum using verified vendor data; never guess a hole pattern.
- Define make/buy responsibility and the handoff geometry for metal, glass, stone, solid surface, upholstery, lighting, power, plumbing, appliances, and specialty inserts.

### 6. Apply the relevant product branch

- For loose furniture, document all finished faces, underside/back conditions, stance and leveling, load paths, racking resistance, knock-down or permanent joints, upholstery interfaces, transport limits, assembly sequence, and final inspection dimensions.
- For built-in casework, add a location/reference plan, room and wall datums, fillers and scribes, field-joint strategy, finished-floor relationships, appliance/service cutouts, access panels, wall/floor attachment, verified substrate, blocking by others, installation tolerances, and field-measure holds.
- For upholstery, define the frame interface, deck/webbing/spring system, foam and batting buildup, firmness/performance criteria, pattern repeat and orientation, match points, seam/piping/topstitch layout, closures, allowances, COM/COL identity and yield, fire-performance basis, and removable-service path.
- For metal and glass, define alloys/grades, sections, weld or mechanical connections, finish, isolation, edgework, glass type/thickness/treatment, holes/notches, supports, setting materials, tolerances, and supplier/engineering responsibility. Do not perform delegated structural or glass engineering without the required criteria and authority.

### 7. Build the coordinated package

Include only applicable sheets and schedules, but make the issued package self-reconciling:

1. Cover/title sheet, issue status, source basis, contacts, scope, standards actually invoked, and explicit exclusions.
2. Sheet index, legend, abbreviations, datum/dimension/tolerance conventions, and responsibility notes.
3. Location/reference plan for installed work, followed by coordinated general arrangements.
4. Plans, elevations, sections, enlarged details, joinery, machining, specialty-interface, assembly, packing, and installation information.
5. Material/finish, hardware, purchased-component, item, part, BOM, and cut-list schedules as appropriate.
6. RFI, assumption, substitution/deviation, field-verify, and by-others registers.
7. Revision history and release record.

Use the available CAD, parametric, vector, spreadsheet, and PDF tools that best preserve editable geometry and traceability. Do not lock the work to one application. Prefer editable source plus a plotted PDF. For PDF delivery, render and inspect every sheet at full-page and detail zoom; correct clipping, lineweight, text, scale, and reference defects before release.

### 8. Reconcile schedules and assembly

- Use part IDs consistently in views, details, BOMs, cut lists, labels, packaging, and installation instructions.
- Distinguish finished size from rough/cut size and identify machining allowance, grain direction, edge codes, finish codes, quantity, handedness, and revision.
- Show assembly order, inaccessible-fastener timing, glue-up or weld sequence where critical, field joints, module splits, lifting/handling points, shipping envelope, site access, protection, and adjustment sequence.
- Reconcile every service cutout to current approved equipment data. Show required clearances, ventilation, bend radius, access, removable panels, and by-others connection points.

### 9. Run fabrication-release QA

Use [references/release-checklist.md](references/release-checklist.md) as a signed pass/hold gate. Check at minimum:

- all source revisions and approvals;
- cross-view, model, schedule, and quantity consistency;
- dimension closure and datum stability;
- material, edge, grain/veneer, and finish completeness;
- hardware identity, machining, clearances, and motion envelopes;
- tolerances, wood movement, strength/load assumptions, and manufacturability;
- collision-free assembly, shipping, installation, service, and removal;
- field dimensions, substrates, blocking, anchorage, and by-others interfaces;
- RFI, deviation, assumption, and revision closure;
- plotted PDF legibility and issue-state markings.

Report each check as `PASS`, `N/A` with reason, or `HOLD` with owner and required resolution. Release nothing with an open release-critical `HOLD`.

## Apply standards without overclaiming

- Verify the contract-named standard, edition, amendments, product scope, and project jurisdiction before checking compliance.
- Re-open AWI's current public AWI 100 pages whenever AWI applies; use the dated snapshot in the checklist only as a navigation aid.
- Apply AWI 100 as a contemporary submittal checklist for applicable architectural woodwork/casework. Do not represent it as a complete loose-furniture, upholstery, metal, glass, structural, or installation-engineering standard.
- State `checked against <standard/edition/project requirement>` only after documenting every applicable check and exception. Otherwise state `used as best-practice reference; compliance not evaluated`.
- Treat all sample and historical drawings as graphic or construction precedents. Never copy their title blocks, notes, proprietary layout, dimensions, or dated methods into a live package without independent verification and permission.
