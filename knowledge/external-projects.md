# Learning from external projects

This guide summarizes the records imported on September 18, 2026. The six workspaces live outside
FabSync; resolve their locations through the [project register](projects.json) and machine-local
bindings. The closet remains separately registered at its existing location.

| Project | Scoped context | Selected sources | Documentary findings and cases |
| --- | --- | --- | --- |
| Bauhaus desk lamp | [Memory](memories/bauhaus-desk-lamp.json) | [Register](sources/bauhaus-desk-lamp.json) | [Observations](observations/bauhaus-desk-lamp.json), [case](cases/bauhaus-desk-lamp.json): review reports discrepancies between production geometry, renders and validation claims; an earlier attempt failed at schema validation. |
| Chickadee nesting box | [Memory](memories/chickadee-nesting-box.json) | [Register](sources/chickadee-nesting-box.json) | [Observation](observations/chickadee-nesting-box.json): a prototype completion report does not establish a built, inspected or delivered box. |
| Desk lamp | [Memory](memories/desk-lamp.json) | [Register](sources/desk-lamp.json) | [Observations](observations/desk-lamp.json), [case](cases/desk-lamp.json): client feedback restores an integrated visual relationship; recorded completion explicitly uses simulated fabrication. |
| MagSafe bonsai | [Memory](memories/magsafe-bonsai.json) | [Register](sources/magsafe-bonsai.json) | [Observations](observations/magsafe-bonsai.json), [cases](cases/magsafe-bonsai.json): detailed slicer diagnostics qualify success, local-only scope is clarified, and predicted print time remains an estimate. |
| Painted Q board | [Memory](memories/painted-q-board.json) | [Register](sources/painted-q-board.json) | [Observation](observations/painted-q-board.json): separate software attempts and historical invoice/fulfillment claims need appropriate evidence classification. |
| Snowman | [Memory](memories/snowman.json) | [Register](sources/snowman.json) | [Observation](observations/snowman.json): model artifacts and workflow reports have a narrower scope than physical completion. |

Three candidate lessons have explicit conditions, quality limits and unrun evaluation definitions:

- [FS-L-DL-001](lessons/FS-L-DL-001.json): preserve approved visual relationships through technical revisions. The evidence is recorded client feedback, followed by a saved approval; it does not establish measured design efficiency or physical performance.
- [FS-L-MB-001](lessons/FS-L-MB-001.json): inspect detailed diagnostics before releasing machine instructions. The saved slicer summary and detailed diagnostics differ in what they establish; this does not prove every warning makes output unusable.
- [FS-L-MB-002](lessons/FS-L-MB-002.json): choose fulfillment stages from the approved scope. The local-only clarification provides a workflow case; automatic stage selection has not been implemented by this import.

Related cases also link existing lessons [RC-L008](lessons/RC-L008.json), matching claims to their
evidence, and [FS-L-RC-006](lessons/FS-L-RC-006.json), checking saved artifacts. These links avoid
creating duplicate lessons. They do not revise the older lesson's quality assessment or claim a
new independent physical trial.

The [desk-lamp events](events/desk-lamp.jsonl) and [bonsai event](events/magsafe-bonsai.jsonl) preserve
four review-record timestamps and their UTC offsets. Their event is the software record being
saved. They supply neither human deliberation durations nor fabrication start/end times. Slicer
time and material estimates remain in the observation with their units and prediction basis.
No actual workshop setup, measured temperature, material batch or machine calibration was inferred.

The import preserves 26 selected source snapshots, six memories, ten observations and four cases.
Large models, original binary packages, invoices outside the selected evidence and extracted tool
installations remain with the projects. The source registers retain relative locations and hashes;
snapshots retain original bytes, including historical paths.

Before promoting these candidates, a human-agent session should review the cited versions, confirm
the interpretation and conditions, check for conflicting evidence, and decide what further test is
needed. No such session or lesson evaluation was performed by this import. Source integrity checks
and successful software tests do not validate a lesson's benefit. Automatic semantic extraction,
lesson retrieval and application in future project stages remain unimplemented.
