# FabSync fabrication knowledge

Status: prototype starter document  
Last reviewed: 2026-08-26

This file is the small, human-editable knowledge source for early FabSync prototypes. Record
shop-specific facts only after they have been checked. Include a source and review date for any
safety-critical, machine-specific, or material-specific claim.

## Lessons extracted from project evidence

The [knowledge index](README.md) and [Rob closet lesson guide](lessons/rob-closet.md)
provide conditional planning and review checks derived from the closet archive. Match the
conditions before applying a lesson, retain its ID/version in the new project, and consult its
linked evidence when the decision depends on the details.

The initial seed covers drawing comprehension, local annotation, true sections and service paths,
revision control, geometry verification, finished panel thickness, stock layouts, surface coverage,
procurement accounting, hardware interfaces, unit conversion, concept review and evidence scope.
Project choices and user preferences are retained as dated [case context](memories/rob-closet.json).

These are documentary findings reviewed by Codex, with a human core learning session pending.
They establish no measured joint fits, machining settings, loads, fabrication times or material
yields. The index is available for file-based retrieval; automatic stage loading is not implemented.

## General project checks

- Confirm the client's intended use, size, appearance, environment, delivery needs, and acceptance
  criteria before developing a detailed design.
- Present the design direction and review artifacts to the client and record explicit approval or
  revision feedback before purchasing or physical fabrication.
- Record assumptions instead of presenting uncertain values as facts.
- Keep generated files, decisions, estimates, tool results, and reviews within the relevant project
  run directory.

## 3D model preparation

- Record units and intended finished dimensions.
- Check that printable parts are closed/manifold and have no unintended self-intersections.
- Check minimum wall thickness, clearances, tolerances, orientation, supports, and assembly access
  against the actual process, material, and machine profile.
- Produce review views that show overall form, critical interfaces, and dimensions.

## 3D printing

- Treat slicing as preparation and printer submission as a separate operation.
- Confirm printer readiness, loaded material, build volume, profile, and destination before starting
  a physical job.
- Record estimated material, duration, warnings, job identifier, and post-processing requirements.
- A simulated completion is not evidence that a physical part exists.

## CNC

- Machine status checks are read-only and should be separate from job submission or machine start.
- Before a real machine start, validate geometry, stock dimensions, workholding, work offset,
  clearance, tooling, feeds/speeds, and safe setup with a qualified human.
- Uploading a file must not be treated as permission to start machine motion.

## Inventory, cost, and schedule

- Reserve stock before committing it to a project; release unused reservations and consume only
  stock actually used.
- Cost estimates should include their line-item breakdown, currency, assumptions, and exclusions.
- Schedule estimates should state task durations and dependencies and identify missing or cyclic
  dependencies.

## Provenance template

Use this block when adding checked fabrication facts:

```text
Topic:
Applies to:
Fact or guidance:
Source:
Verified by:
Reviewed date:
Review again by:
```

See [external-project evidence and candidate lessons](external-projects.md) for additional documentary cases and their applicability limits.
