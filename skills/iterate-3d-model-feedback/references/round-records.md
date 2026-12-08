# Round records and delegation briefs

Adapt these examples to the project. Keep facts once and link to them; do not copy another model's features, camera count, paths, or conclusions.

## Saved state

Keep an authoritative current summary at the top; put superseded entries in a clearly labeled history. Record current round/stage, requirement-ledger version, source/candidate paths and hashes, editor/evaluator identities, outstanding findings, and next action. Keep the active working draft, best saved fallback, and accepted export distinct. When a supplied source changes under an existing filename, record the new hash and baseline snapshot instead of restoring an old “accepted” copy over the user’s work. Label rejected and historical files explicitly. Update saved paths when moving a component into a frozen location. Snapshot the review requirements, for example as requirements-v1.md, before referencing them in an identity manifest. Keep live statuses in separate mutable state/ledger files; later feedback creates a new requirements version.

A useful arrangement is a requirements file and state file beside numbered folders containing working drafts, a frozen model with render metadata/views, and an independent review. Existing equivalent layouts are fine. Drafts need not become numbered rounds; a complete frozen review candidate does. If the user imposes a cap, record its counting convention, starting round, rounds used/remaining, and requested save policy immediately. A later continuation or revised cap supersedes only what the user actually changes; historical limits from a separate repair are not automatically current instructions.

Example requirement:

`R3 | lower handle root joins cup smoothly | comment2 + side reference | preserve handle opening and cup mouth | side/rear views + local solid contact | pending`

For NEEDS_CLARIFICATION, record the unresolved feature, plausible interpretations, pending question, and edits that depend on it. Once answered, attach the user's decision to a new requirements version and identify which drafts or findings need reconsideration. An unresolved item cannot pass or be omitted from release criteria.

## Portable records and relocation

Expect projects to move after lessons are learned. Keep internal Markdown links relative to their containing document and manifest artifact paths relative to a declared project/package root. Record project/revision IDs, roles, sizes and content hashes separately from location. Resolve current absolute paths only for tool calls and user-facing links; do not make an old workspace path part of an acceptance condition.

An intact project-directory move leaves relative links and content hashes valid. Verify the retained manifest at the new location; a move alone needs no new geometry round. If files are renamed or reorganized internally, keep frozen manifests/verdicts unchanged and add an old-to-new path mapping with verified hashes, or a successor locator manifest linked to the historical record. A hash mismatch is a content change to investigate, not a reason to silently refresh the accepted hash. Content hashes identify bytes, not geometry equivalence, and cannot locate an archived project by themselves. Keep a current archive/project locator when one is supplied; do not scan unrelated storage merely to recover an optional historical reference.

Retain the accepted or explicitly saved export, its frozen requirements and verdict, decisive previews/evidence, and dependencies needed for the claimed reproducibility within the movable package. External dependencies must be explicitly identified; bundle them when appropriate rather than silently recording machine-specific paths. A missing old path means evidence is unavailable at that location, not that it was deleted. Summarize reusable lessons, project/revision identity and evidence limits in skill references so future tasks do not depend on reopening historical projects. Do not rewrite historical verdicts or manufacture missing hashes when capturing a lesson.

## Editor brief

Provide exact source/output workspace, full current ledger/references, owned regions and shared boundaries, protected features, prior concrete failures, output format, and user dimensional/fabrication constraints. Include resolved user clarifications and explicitly exclude dependent edits for questions still pending.

Request a complete candidate or clearly identified component, source/export identity, concise changes, actual renders, relevant geometry-check results, and uncertainties. For reusable patches or deformation fields, require input guards, affected bounds, protected-region checks, and whether the operation may be applied more than once; refuse a mismatched baseline rather than forcing a patch. Persistent failure should prompt a diagnosis of its geometric cause rather than another blind smoothing pass.

## Clean evaluator brief

> Independently evaluate this exact candidate against the current requirements and original references/markups. Verify identity before and after review. Open/import the candidate yourself. Inspect overview, relevant details and opposing angles; add views or sections where occlusion prevents a decision. Review all requirements and preservation. Do not edit the model. Save ACCEPT/REJECT, per-item findings with evidence, required corrections and coverage limits.

Append allowed paths/hashes, the frozen requirements snapshot, user references and neutral technical/render evidence. Include the original source model and hash when needed for preservation comparisons. Exclude the editor's self-assessment, prior conclusions, supervisor opinions and historical directory dumps. Keep the evaluator's additional renders in its own review folder.

## Verdict and release

A verdict should identify the exact candidate/hash and requirements version, then list each requirement ID with PASS, FAIL or NOT_ASSESSED, observations, evidence paths, and preservation status. Include required corrections, actual coverage, and limitations. ACCEPT requires every active item and preservation to pass; NOT_ASSESSED is a coverage gap. If intended form remains ambiguous during review, flag the question to the supervisor for the user and mark the item NOT_ASSESSED with reason NEEDS_CLARIFICATION; the evaluator must not invent the design intent.

Hash the delivered file again after review. If it differs, resolve identity before release. Record the final artifact, verdict, previews, original status and residual limitations together. Do not rewrite historical rejection reports as if they passed. For a user-authorized partial delivery, record the stopping instruction, selected export/hash, why it was chosen over the other eligible candidates, and its actual review status. An evaluator of one candidate need not rank unseen predecessors; selection belongs to the supervisor. Save a usable model and preview when the cap arrives. Finish already-authorized remaining review only when compatible with the user's stopping instruction; an explicit immediate stop overrides that continuation.

## Identity helper

From the skill folder, for example:

```bash
python3 scripts/artifact_manifest.py create /work/round-01/identity.json \
  --root /work \
  --candidate /work/round-01/frozen/model.glb \
  --source /work/original.glb \
  --reference /work/round-01/requirements-v1.md \
  --reference /work/approved.png \
  --evidence /work/round-01/frozen/render-metadata.json \
  --evidence /work/round-01/frozen/views/front.png
python3 scripts/artifact_manifest.py verify /work/round-01/identity.json
```

Repeat flags for more files; use --dependency for linked model assets. Enumerate files rather than passing directories. Create after export/evidence exist. Version 2 stores paths relative to `--root` (default: the manifest directory); the manifest and all artifacts must be inside that root. It stores the root’s relative location from the manifest, so an intact project move requires only verifying the manifest at its new path. `verify --root /new/project` explicitly overrides the root when needed. The helper refuses manifest overwrites and reports changed/missing files.

Existing version-1 absolute-path manifests remain readable. After an intact legacy project move, verify without editing the historical manifest using:

```bash
python3 scripts/artifact_manifest.py verify /archive/project/round-01/identity.json \
  --legacy-root /old/project --root /archive/project
```

This maps only recorded paths beneath the specified old root and still checks their original content hashes. Internal renames require an explicit mapping/successor record outside this helper. The helper verifies identity only, not geometry, judgments or the relationship between a render and its model.
