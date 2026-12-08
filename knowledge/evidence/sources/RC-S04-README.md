# R25 / Prism wardrobe

The selected R23 D / Prism drawer design is now coordinated with the complete construction package. Open the [19-sheet design-intent issue](output/pdf/Wardrobe_R25_Design_Intent.pdf).

STAGE: DESIGN DEVELOPMENT / DESIGN INTENT  
NOT FOR FABRICATION

- [Editable packed Blender model](output/3d/Wardrobe_R25.blend)
- [Current renders](output/renders), including the permitted open state and support details
- [Editable vector drawings](output/drawings)
- [Procurement planning](PURCHASE_INVENTORY.csv)
- [Facet coordinates](output/reports/prism_vertices.csv) and [surface definition](output/reports/prism_surface.json)
- [Revision and drawing changes](review/DRAWING_CHANGELOG.md)
- [Quality review](review/QA.md) and [delivery record](output/reports/final_delivery.json)

The five solid walnut fields retain the exact selected R23 mesh geometry and horizontal grain. Broad irregular facets make one composition across the separate fronts. The field stock range is 9.525–22.225 mm, with a maximum 47.625 mm forward projection and 682.625 mm closed depth. The maximum applied-front build-up is 60.325 mm. D-104 defines the pattern and D-105 defines the front build-up and movement allowance.

The existing centered grips, oak borders, drawer boxes, slides and cabinet remain. Each upright still has two base tenon/mortise pairs: six pairs total, plus three removable lift ties. D-112 shows that interface.

R25 retains the existing physical-sample, concealed-fixing, hardware, load and stability review holds on D-118. The user has selected the appearance; the package is not a fabrication release. The 0.8 mm edge-easing target still needs sample and shop-drawing development. The model retains the selected sharp facet geometry for comparison.

## Editing and rebuilding

Model coordinates are millimeters. Blender 5.2.1 LTS was used. Edit the preserved packed selected seed in model/input_R23_Prism.blend when changing geometry, then rebuild using the commands below. design.json records the issued dimensions and design intent; it does not automatically reshape the saved seed. Update it and the drawings together when making a geometry change. model/input_R22.blend is retained for construction-preservation audits.

```bash
/snap/blender/current/blender -b -t 12 --python model/build_model.py
/snap/blender/current/blender -b -t 4 --python model/audit_saved_model.py
/snap/blender/current/blender -b -t 4 --python model/audit_changed.py
/snap/blender/current/blender -b -t 4 --python model/audit_capture_and_grip.py
python3 cad/issue_design.py
```

Run from this package folder. Python 3, Pillow, Inkscape and Poppler are required for drawing export. The build writes a packed model, thirteen renders and the facet coordinates. Drawing export writes 19 SVGs, 19 individual page PDFs, the combined issue and color/grayscale review rasters.

Previous R22, R23 and R24 packages remain preserved. References under reference/ document inherited sourcing and parameters; design.json, the selected model and the current drawing issue govern R25. No ZIP is included.
