# GUI control and recovery

Read when automating native Bambu Studio painting. These lessons came from the demon-hunter tiger-mask revision `v001-pla-020-r02`, using Bambu Studio **02.08.02.61**. Re-observe controls in the installed version; no screen coordinates or device identifiers are portable.

## Native GUI mechanics

- Prefer the configured computer-use tools. If an isolated Linux display is needed, keep its X server and application in live managed sessions and verify they remain alive. A background child can be cleaned up when its launching session exits. Do not terminate another GUI instance merely to simplify automation; it may hold user work.
- Set the intended `DISPLAY` before importing display-bound libraries such as PyAutoGUI. Confirm the actual window, focus, and canvas from a fresh screenshot before input.
- If shortcuts do nothing, establish focus or use the visible File menu. If fast clicks fail to select palette or brush controls, try a deliberate press/release with a short settling interval, then verify the control state. In the observed session, roughly 0.18–0.25 seconds helped; calibrate instead of adopting those timings as requirements.
- Long paths typed into a GTK save dialog can interact with autocompletion. Clipboard paste was more reliable in this session. Keep the clipboard owner alive through the paste, inspect the resulting path, and verify the actual saved file.
- Exit painting mode if it obstructs saving. Save only after checking the intended filename and revision. Preserve the last known good project independently of unsaved GUI state.

## Recover from a displaced view

A demonstrated failure began with a stroke on a vent or pupil opening. The drag rotated the camera, and later strokes reused invalid screen coordinates. Input-library timing was initially suspected, but the observed trigger was an invalid surface seed.

1. Stop queued strokes and release mouse buttons.
2. Compare stable object landmarks with the last checkpoint view.
3. Inspect the edit history or reload the last verified checkpoint; do not guess a large undo count.
4. Restore a useful view and observe new coordinates.
5. Choose a seed safely inside the visible target surface and run one short pilot stroke.

For automatically proposed seeds, an eroded foreground region can provide clearance, but narrow bands still require visual checking. A contour apex is not necessarily a safe seed. Neither is the center of a ring. Exclude visible holes before tracing teeth or eye details.

## What the tiger-mask case established

| Observation | Reusable decision |
|---|---|
| Separately partitioned color volumes impeded continuous cleanup. The equivalent original continuous shell supported native brush refinement. | Inspect representation before blaming brush size; verify equivalence before replacing an object. |
| Fine passes used 0.10 mm; magenta used 0.15 mm, blue 0.25 mm, and an outside-border sphere pass used 0.70 mm. | Match brush size and shape to the feature. These are case values, not a global minimum or a required sequence. |
| Smoothing a blue contour and trimming with black cut pointed tips and left detached specks. | Preserve semantic corners and connectivity; inspect both sides of every correction. |
| White thresholds confused teeth with background visible through vents. | Use geometric and visual meaning, not color alone, to identify paintable surfaces. |
| 10,674 original facets had changed native paint data while all 343,086 original mesh triangles and connectivity were retained. | Native paint subdivision can improve boundaries without changing the base triangle count. Verify painting and geometry separately. |
| All five model colors survived GUI reopening and a fresh slice; existing relief faceting remained. | Require persistence and actual model-path evidence, and report the limit of paint-only cleanup. |

The case used an H2D with two 0.4 mm nozzles, five PLA colors, and 0.20 mm layers. Preserve each future user's own setup. A separate packaging problem involved incomplete dual-nozzle flush matrices; it was not a brush failure. Configuration schemas are version-specific, so inspect compatible saved profiles rather than copying raw matrix lengths or nozzle-map indices from this case.

The evidence package belongs to the Halloween product `demon-hunter-tiger-mask`, manufacturing revision `v001-pla-020-r02` (at authoring: `products/demon-hunter-tiger-mask/manufacturing/v001-pla-020-r02/` relative to that repository). Its README, GUI screenshots, and paint/reopen verification reports provide provenance when available. The workflow above remains usable without that package. Do not reuse its screen-coordinate helpers on another view without recalibration.
