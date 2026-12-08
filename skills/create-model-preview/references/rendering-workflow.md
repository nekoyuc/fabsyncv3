# Rendering and document helpers

## Portable invocation

Use the Codex bundled Python/runtime when available (`load_workspace_dependencies`). Dependencies: NumPy and Pillow for rendering; ReportLab and pypdf for the PDF. The CPU renderer invokes `CXX`, `clang++`, or `g++` without a shell and compiles its companion source into the supplied work directory. It supports macOS and Linux; use another renderer on unsupported platforms.

```bash
python scripts/render_stl.py --input /path/model.stl --work-dir /path/work/model-preview --view-mode hero
# Inspect hero-preview/renders/hero.png and adjust orientation or lighting if needed.
python scripts/render_stl.py --input /path/model.stl --work-dir /path/work/model-preview
python scripts/build_preview_pdf.py --work-dir /path/work/model-preview --output /path/outputs/model-preview.pdf --font /path/LiberationSans-Regular.ttf --date 2026-09-07
```

The example date is illustrative; supply the actual current local date for the task. Omit `--date` only when the process timezone matches the intended local date. Resolve font paths from the current runtime; embed the supplied TTF so the PDF does not depend on viewer substitutions.

The model is centered only in memory. `--up-axis X|Y|Z` selects its original upright axis (default Z). `--front-angle` rotates the starting camera around that upright axis (degrees, default 0). With default Z-up, 0 looks from -Y; 90 looks from +X. Inspect the representative view before treating the generated Front/Back labels as correct. The angle offset applies to the whole view family, while labels remain relative to the chosen front.

`--view-mode hero` isolates its image, metadata, and `view.json` inside `hero-preview/`; it does not modify an existing full batch. Default mode invalidates any old `views.json` before starting, renders all 27 images, and atomically publishes the complete manifest only after success. A failed or interrupted batch must be rerun before building its PDF. The PDF helper deliberately checks the expected view set. If changing camera sampling, adapt the layout and validation to include every requested view.

## Lighting recipe and judgment

The supplied CPU recipe was tuned through this user's feedback:

1. Dark gray shading created a poor first impression.
2. Increasing ambient/fill brightness produced a clean but overly flat result.
3. The preferred direction keeps bright highlights, strengthens a directional key light, reduces excessive ambient fill, and emphasizes shallow relief with restrained cavity shading.

The helper uses linear lighting followed by the standard sRGB transfer function. Its current relative lighting weights are ambient 0.16, key 0.74, fill 0.14, and frontal fill 0.04, with a small broad highlight and cavity strength 0.38. Material linear RGB is (0.85, 0.85, 0.83), and the background is white. These are a starting recipe, not universal settings or a reason to replace an established native renderer. If tuning the CPU helper, edit the lighting expression in `raster.cpp` and the cavity/material values in `render_stl.py`, then recompile/render through the script.

Judge an overview at full resolution **and** at its document size. Details should remain legible without crushed shadows or clipped white surfaces. To increase contrast, widen the spread between shadows and highlights rather than reducing all intensities equally. Do not treat a histogram score as proof of visual quality. Two-sided shading is used for this surface preview; it does not validate mesh normals. Depth-based cavity shading is approximate, and this fallback does not simulate physical cast shadows.

## Failure recovery

- If Blender or another renderer fails before loading the model (for example, GPU initialization in a restricted desktop environment), examine the error and switch to a working CPU/native renderer instead of repeatedly running the same failed command.
- A successful file listing does not prove file content access. Request the specific missing read permission if needed. An authorized normal Finder copy can be used when shell access is unavailable but Finder access is permitted. Do not change privacy settings or bypass access controls. If access remains unavailable, ask the user to place the source in the workspace.
- Do not ship task-specific absolute paths, copied user models, compiled libraries, or previous preview images inside the skill.
- Poppler may need a writable font cache. If `pdftoppm` reports Fontconfig cache/config errors, use a task-local configuration pointing at an existing font directory and a writable work cache; do not let repeated errors flood output.

```xml
<?xml version="1.0"?>
<!DOCTYPE fontconfig SYSTEM "urn:fontconfig:fonts.dtd">
<fontconfig>
  <dir>/path/to/existing/fonts</dir>
  <cachedir>/path/to/work/font-cache</cachedir>
</fontconfig>
```

```bash
FONTCONFIG_FILE=/path/to/work/fonts.conf pdftoppm -scale-to 1400 -png /path/outputs/model-preview.pdf /path/work/page
```

Inspect all resulting pages. Verify the document still contains only the intended view names and Date footer after each layout revision.
