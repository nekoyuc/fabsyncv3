# Wardrobe R26 - drawing clarity revision

STAGE: DESIGN DEVELOPMENT / DESIGN INTENT

NOT FOR FABRICATION

Issued 2026-09-14. Author: Codex, responding to the user's R25 drawing markups through sheet D-113. All 19 sheets, D-000 and D-101 through D-118, have been redrafted or coordinated in this revision.

The review PDF is `output/pdf/Wardrobe_R26_Design_Intent.pdf`. Print at 17 x 11 inches, actual size. Dimensions are decimal inches; diagrams are not to scale. M6 remains a metric thread designation. Source model coordinates remain in millimeters; `output/reports/prism_vertices_inches.csv` supplies the converted facet coordinates named on D-104.

R26 applies the markup lessons across the whole set: attach dimensions to measured geometry; give codes plain names and local leaders; connect details to whole-assembly locations; show actual section cuts and viewing directions; explain operation and service paths; and state what requires a selected product or physical trial. The applied front, inner drawer front, stable core and separate walnut field now have distinct identities. The crown sections show the retained integral tenon projection. The underlying R25 design and Prism surface are preserved.

The user's original R25 package and markup PDF are retained separately. See `review/MARKUP_RESPONSE.md` for the lessons and sheet-by-sheet response, `review/QA.md` for final raster review coverage and its limits, and `review/PRESERVATION_CHECK.json` for the source-preservation check.

## Package files

- `cad/issue_design.py`: rebuild entry point.
- `cad/overview_pages.py`, `drawer_pages.py`, `joint_pages.py`, `schedule_pages.py`: editable sheet content.
- `cad/common.py`: shared sheet style and decimal-inch dimensions.
- `cad/prism_views.py`: preserved R25 front projection and facet drawing functions.
- `design.json`: retained R25 parameters with R26 issue metadata.
- `output/drawings/`: editable per-sheet SVGs.
- `output/page_pdfs/`: per-sheet PDFs.
- `output/issued_pages/`: page images rasterized from the combined issue for review.
- `output/reports/`: surface data, coordinate files, drawing metadata and issue manifest.
- `reference/`: preserved R25 model and procurement planning source, with provenance notes.

## Rebuild

Requires Python 3 with Pillow, Inkscape, and Poppler (`pdfunite`, `pdftoppm`). Run from the repository root:

```bash
python3 round26_prism_drawing_clarity/cad/issue_design.py
```

The build exports all sheets, combines the PDF, rasterizes that combined PDF, and checks printed view references against actual destinations. Review the newly exported pixels after any drawing change; the reference audit alone does not establish drawing clarity.

## Review and handoff limits

D-118 retains the open evidence and its owners: selected hardware and templates, joint-fit coupons, field-retention and moisture trials, finish and full-size front samples, agreed load limits, capacity/stability evidence, and site/anchorage coordination. R26 records these requirements; it does not establish successful physical tests or authorize fabrication, purchases, or installation. Shop drawings must identify deviations and develop the assigned concealed details within the controlled design intent.
