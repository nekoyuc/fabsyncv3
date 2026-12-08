---
name: draft-technical-drawings
description: Create or adapt a focused technical view when a design decision, engineering check, or handoff depends on shape, orientation, a datum, a dimension, or how parts meet. Use the current model, drawing, or recorded dimensions to show the relationship that matters.
---

# Draft technical drawings

Start with what the recipient needs to decide or do. Use the skill during your own design work, for another owner or the Workshop, and for human review. Reuse a saved view if it already answers the question. Add the smallest view or annotation that closes the gap.

- Use a plan or elevation to locate features, show symmetry, or dimension between reference points. Use a section or enlarged detail to expose fit, contact, clearances, or a hidden stack. Add a small 3D view when orientation is hard to infer.
- Anchor the view to the current source geometry. Show units, datums, and dimension endpoints where they affect interpretation. Preserve the distinction between measured, modeled, and estimated values. Label a sketch as schematic when its proportions are illustrative. For handoffs, identify the source and revision the recipient should use.
- Put a critical assembly feature next to the step that uses it. Before asking for a measurement, use the view to see which values the model already supplies and which uncertainty could change the decision. Carry nonspatial information such as availability, quantities, and assumptions in concise text or a table.
- Inspect the exported view at its intended viewing size. Check that callouts point to the intended features and that the dimensions, scale, and linework agree with the source. Ask whether the recipient can make the decision or carry out the intended step from the view and its notes.

## Use the helper when it saves work

Use [draw_sheet.py](scripts/draw_sheet.py) to fit views on a vector PDF, attach callouts, add simple dimensions, and record the source and revision. Run it in a Python environment with ReportLab and use Pillow for raster views. Supply the view and its coordinates from the model, another trusted source, or your own schematic. Use the available CAD tools when the view needs a true projection or section from a solid.

Page bounds are `(left, bottom, right, top)` in points. Use lower-left normalized coordinates on the exact raster for image callouts. For dimension labels, supply the source value and units.

Adapt the [runnable example](scripts/example.py) for the current geometry. Run `python <skill>/scripts/example.py /path/to/assigned/output.pdf` with paths for your workspace.
