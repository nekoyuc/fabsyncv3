# Preserved R25 references

R26 clarifies the drawing communication. These references preserve the R25 design and procurement evidence.

| File | Origin | Status |
| --- | --- | --- |
| `Wardrobe_R25_preserved.blend` | `round25_prism_design_intent/output/3d/Wardrobe_R25.blend` | Byte-identical copy; geometry remains in its existing model units. |
| `R25_PURCHASE_INVENTORY.csv` | `round25_prism_design_intent/PURCHASE_INVENTORY.csv` | Byte-identical historical inventory; source units and open procurement statuses are retained. |

The package also retains the original metric `output/reports/prism_vertices.csv` and `prism_surface.json`. All 13 images in `output/renders/` are byte-identical copies of the R25 images with the same filenames.

`output/reports/prism_vertices_inches.csv` is the inch companion to the original coordinate table. Its 285 rows preserve the `Front` and `Vertex` identifiers and row order. `X`, `Y`, `Z`, and `Field_thickness` were divided by exactly 25.4 using decimal arithmetic, then rounded to six decimal places with half-even rounding. The column suffix `_in` identifies inches. No model points or facets were moved; the metric table and preserved model retain the source geometry.

The model SHA-256 is `41e01434835c3520ccfa50af931c8c51775b9e683f650cc763e8ae1a2e5137bc`. The inventory SHA-256 is `a8df550999ab3c040f42a66264fe2dc8f9089f794e8f26858d8dd7f32693d737`. Full copy hashes, coordinate checks, geometry-configuration comparison and validation of all 149 files in the original R25 preservation manifest are recorded in `review/PRESERVATION_CHECK.json`.

The R25 inventory is a preserved reference, not a newly approved purchasing release. Current drawing review and supplier-development requirements are shown on R26 D-115 through D-118.
