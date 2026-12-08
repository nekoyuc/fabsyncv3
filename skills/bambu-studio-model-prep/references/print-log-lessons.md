# Print-log lessons

Use these cases when diagnosing similar failures or selecting a retry. The physical-print cases below were reviewed on 2026-09-28 from six projects; they are observations, not controlled experiments or universal parameter presets. Project names and relative evidence paths below are historical locators, not permanent workspace locations. Projects may move or be renamed after lesson capture; use a supplied current project/archive root and verified identities when revisiting them. Unavailable old paths do not invalidate the recorded observation or prove evidence was deleted. The separate Car 7 section records a later controlled slicer-estimate study. The main workflow remains usable without access to that workspace.

| Project and local evidence | Observation | Decision it informs |
| --- | --- | --- |
| `y_009_rosehearts_scrooge_mcduck/print_log/print_log.md`, photos IMG_7807/7808, and the 2026-09-20 session | Pointed features detached during printing and were reprinted/glued. The session separately records concern about a pedestal-top support, a pause to apply tape, and survival of that support. | Inspect temporary feature contacts and model-origin roots independently. Tape-assisted survival is not an unassisted validation. |
| `y_010_rosehearts_bugs_bunny/print_log/printlog.md`, IMG_7805, and the 2026-09-22 session | Supports obscured a leaf branch, which was accidentally grabbed with pliers and destroyed. Removal left marks; sepal tips also broke during printing. The saved full-model project has `normal(auto)` support and `grid` model infill. | Require removal access and feature identification. Do not turn the log's informal "grid support" wording into a verified support-pattern setting or infer that infill caused removal damage. |
| `y_011_rosehearts_pink_panther/print_log/print_log.md` | A thin walls-only stem connection near layer 886 broke during removal; the obscured neck was crushed with pliers. A later file adds an 80% infill modifier, gyroid infill, and changes the enforcer. | Verify added paths at the weak section. Tree support does not guarantee visibility. No successful physical outcome is recorded for the later modifier setup. |
| `y_012_rosehearts_spy_vs_spy/print_log/print_log.md` and the 2026-09-23 session | The session records a support collapse in the earlier full-model file. The later file still lost a beak and sepal. A beak replacement failed with default tree support, then succeeded after changing to strong tree. | Strong tree is a supported retry candidate for similar unstable features, with one documented successful retry rather than proof of general superiority. The two makeup files are different replacement parts, not successive versions of one piece. |
| `y_013_rosehearts_betty_boop/print_log/print_log.md`, `support_failure_analysis.md`, and IMG_7862-7868 | Two exterior trees and one pedestal-top tree detached. Tape was a rescue intervention. File analysis found hollow roots, two-loop exterior trunks, and fast support commands. The exact first disturbance is unresolved. | Trace foundations, root layers, and effective motion settings. More model infill does not reinforce supports. Proposed slower speeds, wider feet, gap, and cooling changes remain trials; the reconstructed editable project has no documented physical validation. The original brief failure note does not name a printed version, so preserve that attribution limit. |
| `834_car4/print_log/print_log.md` and `PRINT_NOTES.md` | Success is reported. Preparation documented a 36 mm-high model, short broad support paths, and actual added infill in local front-point modifiers. | Preserve verified reinforcement and accessible, short support paths as a useful example. A single successful low model does not establish that its settings suit tall sculptures or isolate which preparation change caused success. |

`829_car3/print_log` was empty at review time. Its digital preparation notes are not a physical print result.

## Evidence limits that affect retries

- Read session records as well as the short Markdown log; they can distinguish printing failures from removal damage and record interventions omitted from the summary.
- Separate actual observations from mechanical hypotheses. Loose extrusion after a tree disappears shows lost support continuity, not the original cause. Do not adopt the Spy log's nozzle-motion explanation as verified machine behavior.
- A successful replacement validates that replacement's attempt, not the complete sculpture. Record remaining changes or unknown conditions before attributing success to one setting.
- Support reconstruction matching a historical G-code file is a reproducibility result. It may reproduce the same weaknesses; assess printability separately.
- Preserve exact tested artifacts and outcome provenance before cleanup. Do not remove them merely because a newer editable project exists.

## Car 8 small-detail feedback

Reviewed on 2026-10-05 from project `836b_car8`, `print_log/print_log.md` and `print_log/IMG_7945.JPG`. The log reports a completed print with a good top surface, underside stringing, rough support-contact areas and a broken windshield wiper. It suggests clogging and speed as possible causes; neither is established. The printed revision/hash and break stage were not recorded, so the evidence does not establish that the exact wiper failure was predicted by the reviewed slice or occurred during support removal.

**Decision:** Inventory exposed small details and give feature-specific pre-print findings from actual paths. Missing paths are demonstrable geometry loss; continuous paths can still carry a plausible breakage risk. Record feature, evidence, likely consequence and remedy. Do not treat an empty slicer warning field as a detail-survival check, or retrospectively attribute a failure to a candidate without matching the printed artifact. This lesson remains usable after the project moves; the relative photo/log locators support optional reinspection rather than being runtime dependencies.

## Setting semantics

When a setting's meaning or version support is uncertain, check the installed Bambu Studio tooltips/configuration and actual paths. Bambu's [configuration source](https://github.com/bambulab/BambuStudio/blob/master/src/libslic3r/PrintConfig.cpp) distinguishes support initial-layer expansion (`raft_first_layer_expansion`) from object brim, defines automatic support wall count (`tree_support_wall_count = -1`), and separates top/bottom Z gaps. Its [tree implementation comments](https://github.com/bambulab/BambuStudio/blob/master/src/libslic3r/Support/TreeSupportCommon.hpp) describe the stability/removal tradeoffs of branch diameter and contact density. Online `master` may differ from the installed version; neither a setting label nor a preset guarantees the generated structure.

## Car 7 time-cost study

This is a controlled **slicer-estimate comparison**, not a physical print result. On 2026-10-03, Bambu Studio 02.08.02.60 sliced eight diagnostic cases for `836a_car7`. Local evidence: `836a_car7/print-prep/time-audit-20261003/analysis.txt`, `experiment-manifest.json`, and `results-summary.json` relative to that project’s parent/archive root at the time of review. They preserve source/input identities, exact changed settings, effective G-code values, feature-time breakdowns, and G-code hashes. The original generated slice was verified by its embedded G-code hash.

| Setup | Estimated time | Filament |
| --- | --- | --- |
| User's default project, 0.16 mm layers | 8 h 17 min | 145.14 g |
| Same default project, only layer height changed to 0.12 mm | 10 h 57 min | 148.16 g |
| Generated reinforced project, 0.12 mm layers | 19 h 03 min | 184.23 g |
| Generated project, restoring inner-wall speed, general acceleration, and travel speed | 16 h 00 min | 184.23 g |
| Same three changes plus restored support speed | 14 h 49 min | 184.23 g |

The generated project was 2.30 times the default estimate, and still 1.74 times the default setup with matched layer height. The screenshot's generic 0.20 mm baseline was not the supplied default project's actual 0.16 mm setting. This illustrates why file inspection and fresh slicing matter.

Individual experiments retained all other generated settings, including reinforced support geometry and 0.12 mm layers:

| Setting restored to this project's default | Saving versus generated original |
| --- | --- |
| Inner-wall speed: 100 to 300 mm/s | 20 min |
| General acceleration: 2,500 to 8,000 mm/s² | 2 h 27 min |
| Travel speed: 300 to 1,000 mm/s, retaining travel acceleration | 5 min |
| Support speed: 50 to 150 mm/s | 46 min |

Restoring the three model/general/travel settings together saved 3 h 03 min; adding support speed saved 4 h 14 min total (22.2%). Material remained unchanged. Interface speed, outer-wall settings, and travel acceleration were not restored in those grouped experiments. Individual savings cannot be added, and the remaining gap includes other motion, model-wall, and support-structure/coverage differences that were not isolated.

**Decision:** Start with the configured motion profile and justify targeted deviations. A nominal threefold support-speed increase did not produce a threefold support-time reduction; general acceleration had the largest isolated motion cost in this case. Broader feet or sturdier trunks at configured speeds are candidates to inspect and compare, not physically validated replacements for slower motion. Do not copy these numeric speeds, accelerations, or savings into another printer/model as universal presets. None of the faster diagnostic cases establishes print stability, finished appearance, or removal success.
