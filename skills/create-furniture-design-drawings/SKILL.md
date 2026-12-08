---
name: create-furniture-design-drawings
description: Create, plan, critique, or revise furniture and casework design drawings for loose furniture, built-in casework, and hybrid wood/metal/glass/upholstery pieces. Use for concept or presentation drawings, schematic furniture development, design-development/design-intent or contract furniture drawings, orthographic views, sections, critical visible or functional joinery, upholstery and seam studies, material/finish/grain communication, furniture schedules, revision packages, and shop-drawing handoffs. Keep the work specific to furniture and casework; do not use it for architecture, interior-design documentation, landscape, generic construction drawings, manufacturer-specific shop drawings, CNC geometry, cut lists, or fabrication sequencing.
---

# Create Furniture Design Drawings

Create an intelligible visual and technical record of a furniture design while matching the requested stage. Control the intended result without pretending to know the fabricator's proprietary means and methods.

## Hold the scope boundary

- Work only on furniture, casework, and their direct interfaces. Do not expand into room documentation except for the minimum host geometry, services, clearances, or attachment zones needed to coordinate the piece.
- Treat loose furniture, built-in casework, and hybrid wood/metal/glass/upholstery assemblies as supported variants.
- Show critical visible or functional joinery when it affects form, movement, strength intent, durability, alignment, or user experience.
- Do not silently invent concealed fixings, proprietary hardware internals, CNC paths, tool radii, nesting, cut lists, fabrication sequencing, or factory-specific tolerances. Mark these `FABRICATOR TO DEVELOP` when appropriate.
- Do not delegate an unresolved design decision. Define the required geometry, appearance, interface, performance, or acceptance evidence before assigning implementation to the fabricator.
- Treat applicable accessibility, fire, structural, anchorage, glass, textile, finish-emissions, and other compliance criteria as project-specific inputs. Identify the authority or required specialist instead of asserting unverified compliance.

## Start every task with stage and evidence

State one of these labels exactly near the start of the response and on each issued drawing or drawing plan:

- `STAGE: CONCEPT / PRESENTATION`
- `STAGE: SCHEMATIC DEVELOPMENT`
- `STAGE: DESIGN DEVELOPMENT / DESIGN INTENT`

If the user names a stage, use it. If the request is ambiguous, select the least advanced stage that can honestly support the requested decisions and state why in one sentence. Never present incomplete information as fabrication-ready. Add `NOT FOR FABRICATION` to concept and schematic work and to any design-intent package that has not passed its required review.

Then summarize inputs in four buckets:

- `CONFIRMED`: supplied dimensions, references, materials, performance criteria, site facts, and approved decisions.
- `ASSUMED`: reversible working assumptions with their effect on the design.
- `OPEN`: decisions or evidence still needed and when they become blocking.
- `DELEGATED`: implementation to be developed by a named party against explicit design or performance criteria.

During critique, distinguish `OPEN DESIGN`, `MISSING COMMUNICATION`, and `DELEGATED DEVELOPMENT` using [references/drawing-system.md](references/drawing-system.md). When complete issued evidence leaves a drawing-literate reviewer unable to determine what, where, direction, or governing intent, presume a communication defect. When source material is missing, cropped, conflicting, or intentionally limited, report the evidence gap and ask its responsible owner; do not ask the client to restate intent that a complete package should communicate.

Proceed with reasonable, visible assumptions when they do not create safety, compliance, procurement, or irreversible coordination risk. Ask only for missing information that materially changes the result.

## Follow the drawing workflow

### 1. Frame the furniture problem

Record the piece type, use, users, quantity, location, stage, deliverable, units, issue size, viewing or print conditions, and approval audience. Capture:

- overall envelope, moving envelope, access and maintenance paths, and surrounding clearances;
- user-contact geometry, posture, reach, seating, sightlines, handholds, edges, and pinch or tip hazards;
- loads, abuse level, mobility, stability, durability, cleaning, moisture, temperature, acoustic, security, and service requirements;
- material, finish, grain/veneer, color, sheen, texture, upholstery, glass, metal, and visible-joint intent;
- host construction, field dimensions, datum, floor/wall tolerances, services, equipment, anchorage zones, and adjacent trades for built-ins;
- budget, schedule, sourcing, mockup, sample, prototype, and review constraints when known.

Record the audience's drawing literacy. Ordinary conventions such as plan, elevation, section, detail number, and sheet number may be assumed for a drawing-literate audience; project-specific names, codes, states, axes, symbols, and graphic semantics may not.

Inspect supplied sketches, images, models, schedules, and PDFs before drawing. Preserve conflicts in the assumption register; do not average or reconcile them silently.

### 2. Define what the stage must decide

Use the stage matrix and checklists in [references/drawing-system.md](references/drawing-system.md). In summary:

- At concept/presentation, communicate experience, silhouette, proportion, use, context, and material character. Avoid unsupported precision.
- At schematic development, resolve the main geometry, ergonomics, operating logic, component relationships, and material direction with coordinated orthographic views and critical sections.
- At design development/design intent, control design-critical dimensions, visible geometry and joinery, material/finish/grain, seams and upholstery build intent, interfaces, performance, schedules, responsibilities, and required shop-drawing evidence.

For every requested output, list the decisions it must enable. Remove views that answer no decision; add a view or detail wherever a design-critical requirement would otherwise remain inferential.

### 3. Build the control and responsibility model

Classify each requirement before detailing it:

- `D - DESIGNER CONTROLLED`: overall envelope, exposed geometry, proportions, reveals, alignments, user-contact dimensions, visible joint expression, material/finish/grain, and design-critical interfaces.
- `C - COORDINATE / VERIFY`: field dimensions, substrates, services, equipment, adjoining trades, delivery path, tolerances at host conditions, and jurisdictional criteria.
- `P - PERFORMANCE`: loads, deflection, stability, wear, cleanability, fire or acoustic performance, cycle life, and other measurable outcomes.
- `F - FABRICATOR DEVELOPED`: concealed attachment strategy, production joinery that does not alter the design, proprietary hardware integration, CNC data, cut optimization, and fabrication sequence.

Attach an owner, status, due stage, and acceptance evidence to every unresolved `C`, `P`, or `F` item. Use `TBD` only with an owner and decision date.

### 4. Select views and details from risk

Choose views by the question they answer:

- Use perspective, axonometric, vignette, or rendered views for form, hierarchy, use, context, and material character.
- Use front, side, rear, plan, and underside orthographic views for true relationships and controlled dimensions.
- Cut sections through changes in level, user interfaces, moving parts, material transitions, edge build-ups, supports, services, anchorage zones, and hidden volumes that affect function.
- Use enlarged details for reveals, visible joints, terminations, seams, edge profiles, pulls, pivots, glazing capture, metal-to-wood interfaces, and other design-critical moments.
- Use diagrams for opening paths, transformations, ergonomic zones, grain or veneer sequencing, seam maps, equipment clearances, and responsibility boundaries.
- Use an exploded view only when assembly relationships matter; do not let it become an invented fabrication sequence.

Maintain a view-to-decision map and a detail-reference chain. See [references/drawing-system.md](references/drawing-system.md) for the minimum view sets by stage and piece type.

Provide a whole-to-part trail for each design-critical local condition, or explicitly scope it as typical. Keep view titles truthful; supply the orientation, context, and governing information needed for the decision, directly or through a valid reference. Use diagrams for schematic abstractions and distinguish illustrative from controlled content.

### 5. Construct a readable drawing set

Organize information from whole to part:

1. stage/status, brief, assumptions, issue data, sheet index, and legends;
2. concept or overall views and key dimensions;
3. coordinated plans, elevations, profiles, and underside/rear views as needed;
4. sections, enlarged details, and operating diagrams;
5. materials, finishes, grain/veneer maps, upholstery/seam maps, and visible hardware intent;
6. schedules, performance criteria, coordination notes, responsibility matrix, and handoff requirements.

Use a consistent unit, scale, projection, datum, naming, keying, and revision system. Prefer functional datums and baseline dimensions over long dimension chains. Dimension the design once, at the view where it is clearest. Distinguish controlled, reference, field-verified, and fabricator-developed dimensions. Never instruct the reader to scale a drawing for a missing critical dimension.

Require unambiguous local binding for design-critical tags, codes, and notes; proximity or a remote schedule is not enough. Each local view should answer what, where on the whole, viewing direction, and governing definition.

Use model coordinates only when they clarify the information, and define their origin and directions. Label multi-axis summaries, keep different envelope conditions separate and consistently named, and make dimension-register IDs look like drawing keys only when matching keys exist.

Use lineweight, tone, hatch, and annotation hierarchy that survives the actual output size. Make cut matter strongest, object profiles next, internal edges lighter, and reference/context information lightest. Render or print-test the final issue at intended size.

Protect annotation as foreground reading information. Keep text clear of other text, heavy profiles, cut lines, hatch, symbols, and dimension, extension, or leader lines except at an intentional leader terminus. Reserve enough white space to route leaders and dimensions cleanly; do not solve crowding by shrinking required text below the declared viewing condition. A mask or halo is acceptable only when it preserves the legibility of the annotation without concealing design-critical geometry.

### 6. Communicate material and finish as design

Identify every exposed face, edge, return, back, interior, underside, and transition whose appearance matters. Coordinate tags across drawings, schedules, samples, and specifications. Show grain direction and veneer sequence wherever orientation or matching affects appearance. Define upholstery seams, pattern direction, repeat alignment, welt/topstitch intent, panel breaks, cushion relationships, and visible fastening policy. Define glass edges/opacities and metal color, texture, sheen, patina, weld visibility, and transition intent as applicable.

Avoid relying on a rendering as a finish specification. Use samples, finish schedules, reference standards, and acceptance notes appropriate to the stage.

Declare color's role per view or graphic system. Identity graphics need stable categories and a non-color backup; appearance graphics remain directional and approved samples govern. Use separate legends when a set uses both roles.

Keep materials/finishes, hardware/products, components, and notes in distinct taxonomies at detail appropriate to the stage, decision risk, and deliverable complexity. Do not bury a hardware/product identifier in a material description; provide the product fields needed to define its intended function, configuration, selection status, and verification.

### 7. Adapt to available tools

Choose the most reliable available medium rather than assuming one CAD application:

- Use CAD/BIM or parametric/vector tools for coordinated scaled geometry when available.
- Use 3D tools for form development, view generation, movement checks, complex surfaces, and presentation imagery.
- Use vector, document, slide, or PDF tools for diagrams, sheet composition, schedules, and review packages.
- Use image generation only for exploratory appearance imagery; do not treat generated pixels as controlled geometry or proof of compliance.
- If native drawing authoring is unavailable, produce a rigorous drawing brief, sheet index, view/detail map, dimension register, material/finish register, responsibility matrix, and annotated markups. State what remains to be drafted.

Retain editable source files when created and issue a stable review format such as PDF or images. Treat that final exported artifact, not the authoring canvas or its vector object tree, as the visual-QA target. Render every page to pixels and inspect it at full-sheet, intended reading-size, and critical-detail views before delivery, following the human-view gate in [references/drawing-system.md](references/drawing-system.md).

### 8. Review, revise, and issue

Run the QA gates in [references/drawing-system.md](references/drawing-system.md): scope/stage, geometry, usability, materiality, interfaces, communication, responsibility, and rendered-page checks. Check every drawing, schedule, note, and model against the same current decisions.

Review the rendered issue as a human will see it, at full-sheet intended size and at critical-detail zoom. Vector extraction, searchable text, or the mere presence of a tag/reference does not prove that it is visible, legible, or semantically attached to the right geometry.

The rendered-page human-view gate is mandatory for every issued page. Inspect rasterized pages with vision, read required annotations from the pixels, and visually trace leaders and dimension strings to their targets. Text extraction, vector bounding boxes, object-presence checks, and programmatic collision checks may assist triage, but they cannot pass this gate. A contact sheet may locate dense pages but cannot replace page-by-page inspection. If the available tools cannot render and visually inspect the final artifact, state that rendered-page QA is incomplete and do not describe the package as issue-ready.

Block issue when required content is clipped, crowded beyond the declared viewing condition, or obscured by text, linework, hatch, poche, symbols, or panel boundaries. Also block issue when a reader must guess which text survives an overlap, mentally reconstruct a dimension or callout, or follow a leader through unrelated annotation. Correct the composition, re-export, and re-inspect the affected page and any dependent pages before delivery.

Audit references by meaning, not syntax alone, using the compound view/detail-and-sheet identifier. Confirm the source mark lands on the intended interface and the destination exists and explains it. Normal parent/detail return navigation is valid; flag cycles only when they never reach explanatory content. Preserve the source context needed to decode retained names, IDs, configurations, and relationships.

Whenever reporting an actionable drawing defect, record an ID and classification, sheet/view/location, observed rendered evidence, reviewer consequence, required correction, and verification criterion. Consolidate repeated instances under a set-wide finding when appropriate.

For revisions:

- assign a revision identifier, date, status, author, and concise reason;
- cloud or otherwise locate changed drawing content when the format supports it;
- update dependent views, dimensions, schedules, legends, quantities, and references together;
- retain superseded issues separately when the workflow requires an audit trail;
- record approved, rejected, deferred, and newly opened decisions without erasing their history.

Do not advance the stage label merely because more lines or dimensions were added. Advance it only when the stage decisions and reviews are complete.

### 9. Hand off for shop drawings

End later-stage work with a shop-drawing-author handoff checklist. Provide:

- current design-intent issue, model or source files when appropriate, and governing dimensions/datums;
- material/finish/grain/veneer and upholstery/seam requirements;
- visible-joint, reveal, alignment, edge, hardware-appearance, and operation requirements;
- interface, field-verification, equipment, service, clearance, accessibility, anchorage-zone, and performance criteria;
- the `D/C/P/F` responsibility matrix and unresolved-decision register;
- required shop-drawing views, calculations, samples, finish panels, mockups, prototypes, hardware data, and coordination evidence;
- review hold points and a warning that approval verifies design intent only and does not relieve the fabricator of dimensions, fit, safety, engineering, or means and methods within its responsibility.

Require the shop-drawing author to identify deviations and substitutions explicitly. Reject unmarked assumptions that change the controlled result.

## Load references selectively

- Read [references/drawing-system.md](references/drawing-system.md) whenever planning, producing, reviewing, or revising a drawing package. It contains the intake template, stage-specific sheet checklists, view/detail selection method, drafting conventions, material/finish guidance, QA gates, revision workflow, and handoff checklist.
- Read [references/precedent-notes.md](references/precedent-notes.md) when using the supplied historical, museum, process-book, build-drawing, or contract precedents. Use the recorded contributions as analytical cues; never copy or bundle source pages wholesale.
