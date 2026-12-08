---
name: create-model-preview
description: Create or revise all-angle preview documents from STL or other 3D models using faithful rendered views, simple labels, and an organized grid. Use for model preview PDFs, multi-view sheets, and 360-degree screenshot documents; not for redesigning geometry or making fabrication drawings.
---

# Model Preview

Turn a supplied 3D model into a polished, image-led preview document. Render the actual geometry and preserve the source. Produce a PDF as the sole deliverable.

## Presentation preferences

These are this user's established defaults for model previews. A later explicit request can override them.

- **Keep text minimal:** only model views, their names, and a date. Omit explanatory paragraphs, technical summaries, mesh statistics, dimensions, source paths, cover copy, and camera-convention notes from the document. Keep technical metadata in working files.
- **Use simple view names:** “Front,” “Back,” “Right side,” “Left side,” “Top,” “Bottom,” and “Front angle.” For sloping views use “Front · From above” or “Back left · From below.” Avoid “azimuth,” “elevation,” “orthographic,” and degree notation in visible labels by default. Number nearby views when necessary, such as “Front right 1” and “Front right 2.” Choose one consistent left/right convention after inspecting the model.
- **Use visible organization:** align views in a regular grid with subtle borders, consistent spacing, and pale caption bands. A white page containing scattered unframed images looks too plain. A large overview can occupy a single framed panel; top and bottom can share two panels.
- **Use exactly `Date: YYYY-MM-DD`:** use the actual generation date in the user's known local timezone, or the date the user supplies. Do not write “Production Date” or “Production date.”
- **Balance brightness with contrast:** a clean, bright neutral material and background should make a good first impression. Preserve shadows that reveal volume, creases, badges, and small surface details. Neither dark gray muddy renders nor washed-out nearly flat white renders meet the preference. When asked for more contrast, strengthen directional shading and restrained cavity detail while retaining bright highlights; do not merely darken the entire image.
- Keep previously accepted choices when revising one aspect: a lighting change should preserve labels and layout; a label change should preserve the accepted rendering.

## Produce the preview

1. Inspect the source and establish its upright axis and apparent front. Render one representative view before a batch. Do not infer physical dimensions from STL units or assume every model uses Z-up and -Y-front.
2. Choose enough views to cover the object. A useful default for a full preview is 12 horizontal views at 30-degree intervals, six views each from above and below at +/-45 degrees, top and bottom, plus one overview: 27 images. Treat this as a starting point, not a fixed requirement. Do not add a duplicate 360-degree frame unless requested.
3. Use a common orthographic scale and consistent framing for comparable views. Fit the whole mesh without clipping. Render native geometry; do not use generative image editing to invent or reinterpret model details. Avoid silent mesh decimation or geometry repair for appearance.
4. Render clear images at a resolution suitable for their printed size. Prefer a working 3D renderer with soft key and fill lighting, a neutral material, controlled highlights, and gentle cavity shading. Inspect the cap/upper surfaces, face/front, narrow details, and underside before accepting the lighting.
5. Assemble the document using the presentation preferences above. The demonstrated layout is six landscape A4 pages: overview, two horizontal-view grids, upper grid, lower grid, and top/bottom pair. Adapt pagination to the model and requested view count.
6. Render **every final PDF page** to images and visually inspect it. Check readable names/date, grid alignment, margins, unclipped models, preserved detail, sufficient contrast, and consistent brightness across views. Text extraction and image counts are supporting checks, not a substitute for visual review.
7. Deliver only the PDF. Do not create or update ZIP archives. Keep individual renders, source copies, compiled binaries, logs, and QA pages in the working directory as internal working files.

## Reusable helpers

Read [references/rendering-workflow.md](references/rendering-workflow.md) when using the bundled scripts, tuning lighting, or recovering from a renderer/dependency failure.

- `scripts/render_stl.py` plus `scripts/raster.cpp`: CPU rendering fallback for **binary STL**, including the tested bright/high-contrast material. Requires NumPy, Pillow, and a C++ compiler. Produces exact-mesh surface views and a camera manifest without needing a GPU.
- `scripts/build_preview_pdf.py`: applies the minimal text, simple names, bordered grid, and Date footer to the default 27-view manifest. Requires ReportLab, pypdf, and a supplied TrueType font. Other view counts need layout adaptation rather than silently dropping images.

Use a suitable native importer/renderer for other model formats or ASCII STL. The CPU helper is a preview renderer, not a mesh-validity or manufacturability assessment. Use the current environment's document tooling and dependency paths; never copy machine-specific paths from a previous task into reusable output.
