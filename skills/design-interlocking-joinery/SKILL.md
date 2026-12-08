---
name: design-interlocking-joinery
description: Design, reconstruct, model, adapt, and validate interlocking joinery geometry for wood, CNC-routed or milled parts, laser-cut layers, and 3D-printed assemblies. Use when Codex must choose or create mortise-and-tenon, dovetail, sliding dovetail, finger/box, lap, bridle, spline, keyed, pinned, scarf, frame-and-panel, Chinese sunmao (榫卯), multi-member, or custom joints; infer a joint from diagrams or assembly GIFs; derive complementary male/female CAD features; plan insertion and locking motions; compensate for fit and tooling; produce drawings or 3D solids; or diagnose collision, weak-wall, impossible-assembly, seasonal-movement, and fabrication problems.
---

# Design Interlocking Joinery

## Purpose

Create joints as systems of complementary geometry, constrained motion, assembly order, material behavior, and process limits. Produce parametric, editable parts and evidence that they can assemble; do not merely imitate the final silhouette.

## Route the task

- Read [references/geometry-grammar.md](references/geometry-grammar.md) for every new or modified joint.
- Read [references/pattern-catalog.md](references/pattern-catalog.md) when selecting a family, translating a Chinese name, reconstructing a source image/GIF, or composing a multi-member joint.
- Read [references/manufacturing-and-validation.md](references/manufacturing-and-validation.md) before calling geometry fabrication-ready, print-ready, routable, serviceable, or structurally suitable.
- Use `scripts/derive_mating_geometry.py` for rectangular, round, or sliding-dovetail interface dimensions. Treat its wall and tool checks as preliminary, not mesh or structural analysis.

## Establish the design brief

Capture or explicitly mark assumptions for:

1. Joint topology: end-to-end, edge-to-edge, corner, T, cross, frame-and-panel, or multiway node.
2. Member dimensions, local axes, grain or anisotropy direction, material, and expected moisture/temperature range.
3. Load directions and priorities: bearing, shear, withdrawal, racking, torsion, or alignment only.
4. Required appearance, disassembly, hidden/visible end grain, glue or fastener policy, and accessible assembly directions.
5. Fabrication process, cutter/nozzle/kerf limits, stock allowances, finish allowance, and measured fit calibration.

Proceed with a labeled provisional brief when missing details do not change the joint family. Ask before modeling when an unknown changes topology, assembly access, material safety, or production method.

## Design workflow

### 1. Select a restraint strategy

Choose a familiar family before inventing a compound joint. State which translations and rotations it restrains and which motion remains available for assembly.

- Use shoulders or laps for location and compression bearing.
- Use a tenon, tongue, spline, or pin for transverse location and shear transfer.
- Use a dovetail, hook, head, or undercut to block separation normal to the interface.
- Use a key, wedge, drawbore, cap, or later member to remove the final escape motion.
- Use grooves and floating fields for panels that must move independently.

### 2. Plan assembly before detailing

List every part as a separate solid. Assign each step a translation, rotation, or drop-then-slide path. Reject any sequence that requires two rigid parts to occupy the same swept volume.

Detect cyclic closure early. A four-sided frame, ring, or three-axis node needs a last-joint strategy such as a removable key, tapered closure, flexible member, open-ended groove, split part, or process-specific assembly operation. Do not accept an animation that makes all parts close simultaneously as proof of buildability.

### 3. Build from one master interface

Define a nominal interface feature in a joint-local coordinate system. Keep the male feature nominal and derive the female cut from the same feature with one explicit fit offset. Never redraw mating sides independently and never scale a profile globally to create clearance.

Construct in this order:

1. Create member blanks and stable datums.
2. Place the nominal interface in the fully seated state.
3. Retain or union it into the male member.
4. Offset it per mating face, add bottom/chip/finish allowance, and subtract it from the female member.
5. Add shoulders, stops, lead-ins, reliefs, and tool radii without erasing required bearing faces.
6. Add locking features as separate interfaces and preserve their later assembly access.
7. Name dimensions by function rather than by sketch order.

For complex sunmao, compose these primitives instead of sculpting one opaque Boolean.

### 4. Derive basic mating dimensions

Create a JSON spec and run from this skill directory (resolve the path relative to this `SKILL.md`):

```bash
python scripts/derive_mating_geometry.py --example
python scripts/derive_mating_geometry.py joint-interface.json
```

Use `clearance_per_side` exactly once. Read the resulting male/female dimensions, remaining-wall checks, cutter warning, and normalized insertion vector. Model contact shoulders separately because the helper intentionally handles only the interface envelope.

### 5. Make the geometry process-aware

Apply process compensation only after preserving the nominal design:

- Replace unreachable sharp internal corners with matching male fillets, dogbones/T-bones, broached/chiseled corners, or a different joint.
- Reserve cutter entry, depth, shank, collet, and part-fixturing access.
- Add print orientation, layer-strength, support, bridging, elephant-foot, and anisotropic-clearance considerations for additive parts.
- Add kerf-calibrated tabs, corner relief, and layer registration for laser-cut assemblies.
- Keep panels and breadboard ends free to move across grain; do not glue or trap every edge.
- Preserve minimum cheeks, webs, end walls, and tenon-root area after all intersecting mortises are subtracted.

### 6. Validate the actual model

Perform all applicable gates from [references/manufacturing-and-validation.md](references/manufacturing-and-validation.md):

1. Check seated-state contact, gaps, duplicate faces, non-manifold geometry, and unintended intersections.
2. Sweep each part through the declared assembly sequence and check collisions at every stage.
3. Section the joint on at least two principal planes and inspect hidden overlaps, thin walls, and cutter access.
4. Check all six rigid-body degrees of freedom in the final state; distinguish a guided joint from a locked joint.
5. Inspect grain/print-layer direction, short-grain islands, stress raisers, and cross-grain movement.
6. Fabricate a fit coupon when the process or material has not been calibrated on the same machine and stock.
7. Record what was measured, simulated, inferred, and left unverified.

## Reconstruct from diagrams or GIFs

Treat source visuals as evidence of topology and motion, not as dimensional drawings.

1. Identify distinct parts, final seams, visible shoulders, symmetry, repeated features, and frame-to-frame motion.
2. Separate direct observations from inferred hidden mortises, depths, locks, and last-joint strategies.
3. Rebuild with dimensions and constraints; do not trace perspective pixels.
4. Prefer the simplest hidden geometry consistent with every view.
5. Flag ambiguous retention. A mitered closure animation does not prove a hidden lock.
6. Preserve culturally specific names and add a plain-English working label; avoid claiming that a reconstruction is historically exact without measured drawings.

## Deliverables

Return or save the artifacts appropriate to the request and include:

- a joint name and one-sentence rationale;
- a part list, local-axis convention, and numbered assembly sequence;
- a parameter table with nominal, fit, and process allowances separated;
- editable source geometry plus requested exports;
- assembled, exploded, and section views when visual output is available;
- validation results and unresolved assumptions;
- a fit coupon or coupon specification for uncalibrated fabrication.

For load-bearing architecture, seating, climbing, overhead, child-safety, or other consequential use, label the result as a concept until qualified engineering and physical testing confirm the material, loads, failure modes, and safety factors.

## Non-negotiable rules

- Keep members, keys, wedges, pins, and panels as separate solids.
- Preserve a feasible insertion path until the intended final locking step.
- Derive both sides from one master interface and document clearance semantics.
- Prefer broad bearing shoulders and gradual load paths over fragile decorative necks.
- Do not hide overlapping tenons inside one host or erase the web between intersecting mortises.
- Do not report production readiness from a pretty render, static assembled model, or source GIF alone.
