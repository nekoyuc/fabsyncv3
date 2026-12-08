---
name: bambu-studio-gui-paint
description: Refine jagged color boundaries on existing 3D models using Bambu Studio's native GUI paint brush, preserving geometric features and verifying editable 3MF persistence. Use for slicer color-paint cleanup; geometry redesign and raster recoloring are separate tasks.
---

# Bambu Studio GUI Painting

Improve painted boundaries while preserving the meaning of the artwork and the existing printable geometry. Perform requested painting through the actual Bambu Studio GUI; generated paint tags or recolored renders do not establish GUI brush work.

## Establish the baseline

- Identify the authoritative project, geometry revision, palette, material/nozzle mapping, orientation, layer height, supports, and modifiers. Preserve the source and save a new working revision. Existing user choices take precedence over defaults.
- Inspect whether colors are native facet paint or separate material volumes. Paint can be clipped by separate part boundaries. If an equivalent original continuous mesh is available, it may provide a better painting surface; verify geometry, world dimensions, openings, placement, and settings before changing representation. Do not silently remesh, merge, simplify, or redesign geometry to make painting easier.
- Identify the intended boundaries: stripe tips and roots, curved rings, teeth, ears, outlines, and actual holes or vents. Match paint edges to reference artwork and geometric relief where appropriate. A light patch may be background visible through a hole, not a white surface.
- Record comparable before views. Separate jagged paint tessellation from faceted relief and printed layer stepping; painting cannot remove the latter two.

## Calibrate the brush

1. Select the object and enter color painting. Verify the active filament, brush type, size, and triangle splitting option if available. Do not assume radius versus diameter semantics across versions.
2. Zoom enough to place the brush accurately. Use the smallest practical brush for fine boundaries, checking that it produces useful native paint subdivision. A smaller brush alone does not guarantee smoother output: screen placement, mesh geometry, and printer toolpaths also limit resolution. Larger brushes remain useful for broad interiors.
3. Make a short pilot stroke in a clearly visible surface region. Inspect the result before continuing. Confirm that the selected color actually changed and the camera stayed fixed.
4. Treat each camera position, zoom, window size, and panel layout as a new coordinate frame. Re-observe and recalibrate screen coordinates after any change or project reload.

## Paint by semantic feature

- Start mouse-down safely inside a known visible surface of the intended color region, then move toward and along the edge. Starting on empty space, a hole, or an ambiguous boundary can orbit the camera instead of painting. For a ring, the safe seed lies on the annulus; its centroid may lie inside a hole.
- Work in short strokes or small feature batches. After each batch, release the mouse, inspect both sides of the boundary, and compare camera anchors. Save checkpoints after verified regions or colors.
- Preserve pointed stripe ends, narrow connected roots, ring widths, tooth tips, and meaningful corners. Generic contour smoothing can round tips, cut connections, or leave detached specks. Use targeted color corrections that follow the intended feature.
- Inspect curved surfaces from useful additional angles, recalibrating before each new stroke. Distinguish a painted inner border from the geometric edge of an opening; do not trace a hole merely because a color threshold detected its contour.
- Image segmentation may suggest paths, but manually check semantic regions and exclude UI, background, holes, and neighboring parts. Screen-color masks are not surface identification. Avoid long unattended contour batches.
- If the camera moves or a stroke lands incorrectly, stop immediately and release all buttons. Inspect what changed, undo only known bad edits or reload the last verified checkpoint, then recalibrate. Do not replay stale coordinates or use indiscriminate paint erasure to recover.

For automated native GUI control, read [GUI control and recovery](references/gui-control-and-recovery.md). It contains conditional Linux workarounds and the observed tiger-mask case; its sizes and display setup are not universal presets.

## Verify the saved result

- Inspect all edited features at close range and normal viewing scale. Check continuity, sharp tips, thin bands, stray islands, symmetry where intended, and unpainted openings. Compare equivalent before/after views; a close-up alone can hide a damaged overall shape.
- Save the editable native `.3mf` to the intended path and confirm that the file was written. Reopen it as a project and verify native painting, palette/nozzle mapping, geometry placement, and effective process settings. Read-only archive inspection can corroborate persistence. Do not rewrite painting XML as a substitute for GUI work.
- For a paint-only change, verify geometry and transforms against the baseline, allowing only understood serialization precision. Triangle count alone is insufficient; native subtriangle painting may change while original mesh triangles remain identical.
- When delivering a slicer-ready project, freshly slice the saved revision and inspect actual model paths at affected layers. Verify that every intended color appears on the model, including narrow rings and small details; filament consumed only by flushing or supports is insufficient. Check that no accidental islands or omitted features were introduced.
- If the painted view is correct but sliced colors disappear, investigate material/nozzle mapping, embedded profiles, and version-specific multicolor configuration before repainting. Retain full compatible printer/process/filament settings for portability; a preset name alone is insufficient. Destination printer connections and physical spool identities remain local to that machine.
- Use the available `bambu-studio-model-prep` skill when the task also requires full print preparation or support review. Preserve existing settings during paint cleanup unless a change is justified within scope. Any effective print-setting change after review requires a fresh slice.

Deliver the primary `.3mf`, useful comparison views, and a concise account of changed regions, verified persistence and toolpaths, and remaining geometric or print-resolution limits. Distinguish digital verification from physical print success. Do not create a ZIP package.
