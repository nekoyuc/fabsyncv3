# Wardrobe joinery CAD - Revision A

This repository contains a provisional joinery design reconstructed from the supplied wardrobe sketch. The design uses a **rear-pinned housed-tab knock-down carcass**: broad shoulders and three separated tabs locate each major panel, while removable hardwood pins at the rear tabs block withdrawal. Two flush full-height back diaphragms cover the pin ends as final keepers, provide the primary racking restraint, and work with staggered rear rails for the wall-anchor load path.

## Start here

- Printable eight-sheet drawing set: `output/pdf/wardrobe_joinery_drawings_revA.pdf`
- Editable animated Blender scene: `output/cad/wardrobe_joinery.blend`
- Parametric source: `cad/wardrobe_blender.py`
- Master dimensions: `cad/parameters.json`
- 2D CAD: `output/cad_drawings/*.dxf` and `output/cad_drawings/*.svg`
- Exchange meshes: `output/cad/wardrobe_assembly.glb` and `output/cad/wardrobe_assembly_mm.obj`
- Individual part meshes: `output/cad/parts_stl/` (61 files, recentered, coordinate values in millimetres)
- Validation record: `output/cad/validation.json`
- Cut list: `output/cad/cut_list.csv`
- Full design basis and assembly notes: `docs/DESIGN_BRIEF.md`

## Important status

The highest supported status is **digitally checked concept**. The model contains separate closed/manifold parts, preserves the observed 47-inch left opening and 7-inch/15-inch drawer-front heights, and passes the declared sampled insertion-path checks. It is not process-reviewed, coupon-calibrated, prototype-tested, structurally rated, or engineering-released.

Before fabrication, confirm the overall dimensions, actual plywood thickness, drawer-slide model, dogbone/fillet strategy, wall construction, anchors, loads, finish, and the fit coupon. This tall case must be positively anchored before drawers are used.

## Regenerate

Blender 5.2 and Python 3 with ReportLab are the only project-specific runtime requirements used here.

```bash
/snap/bin/blender --background --factory-startup \
  --python cad/wardrobe_blender.py -- --output-root output/cad

python3 cad/generate_drawings.py \
  --model-output output/cad --output-root output
```

The Blender scene uses one Blender unit per millimetre and declares a 0.001 metric scene scale. STL is unitless; the emitted numeric coordinates are millimetres. STEP/IGES were not exported because no local B-rep CAD kernel was available; the `.blend` and Python generator are the editable sources.
