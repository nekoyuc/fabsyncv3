# Bambu Studio project tools

FabSync outcome owners can edit saved Bambu Studio `.3mf` projects through the application-owned `fabsync_bambu` MCP. It also imports STL/OBJ models with explicit machine, process and filament presets. Orchestrator, Guide and Discussion sessions do not receive this editing server.

This uses the saved-project engine from [subhashdasyam/bambustudio-mcp](https://github.com/subhashdasyam/bambustudio-mcp), pinned to `13a138a20ec3f449471f23d5d5bab99a0d31306d`, with official Bambu Studio `02.08.04.57`. The Ubuntu 22.04 AppImage was checked against the SHA-256 published by Bambu Lab: `a98691304ef97cf6ca1b0a419c1031cb42df62d1f2ae784522f5addb35ecd533`. Runtime provenance lives in `runtime/bambustudio/source.json`. The upstream license and notices remain in the pinned repository.

The integration exposes editing capabilities without importing the upstream server's prescribed preparation workflow, separate physical-context records, compulsory questions, candidate-comparison procedure or recommendation prompt. Owners choose their own methods under existing FabSync delegation and use the unified knowledge system. Ordinary digital editing and diagnostic slicing add no human approval step.

## Available tools

| Tool | Capability |
| --- | --- |
| `get_environment` | Version, compatibility and evidence limits |
| `list_profiles` | Bounded search of bundled machine/process/filament presets |
| `list_options` | Bounded search of supported setting types, scopes and units |
| `open_project` | Copy a saved 3MF or import a model with explicit profiles |
| `inspect_project` | Objects, volumes, instances, bounds and revision history |
| `get_settings` | Selected saved setting values and origins |
| `apply_settings` | Atomic settings batch into a new revision |
| `edit_regions` | Rotation, support/seam face marks, local box modifiers, height ranges and variable layer heights |
| `arrange_project` | Actual Studio automatic bed arrangement into a new revision |
| `slice_project` | Fresh synchronous slice of an exact revision, or retry of a recorded slice with `retry_of_slice_id` |
| `get_slice` | Saved slice status, including interrupted-worker reconciliation |
| `export_project` | New editable 3MF, optionally containing its exact successful slice |

Copy source inputs into the assigned owner directory before opening them. Relative tool paths resolve within that directory. Projects, revision history, slice records and exports persist in its `bambu/` subtree across agent invocations. Opening a project preserves its source. Edits require the current head revision. Export destinations must be new owner-local `.3mf` filenames. A slice export must match the exact project and revision; an old slice cannot be attached to a newer revision.

Rotation uses the upstream engine's relative XYZ rotation about the project origin, followed by Z placement on the bed. It can move a model outside the printable XY area. Use `arrange_project` when appropriate and inspect the resulting saved placement before slicing. Arrangement is an explicit revision, not an unreported adjustment during slicing. Support/seam face edits affect every instance of a shared mesh resource and replace selected faces' earlier subface marks; use the model IDs and inspect the intended scope.

## Authority and execution

The MCP starts with a cleared environment inside a Linux namespace. Only trusted runtime files and one owner's writable directory are mounted. It has no external network, personal Bambu profile, desktop display, printer credentials or connection to the user's existing GUI session. The runtime receives four CPU cores, memory/file bounds, and inherited CPU limits. Studio uses a separate temporary profile for each operation.

Slicing is synchronous, bounded to 10–180 seconds and owned by the calling agent. It starts no detached job. Closing/killing that MCP removes its namespace and child processes. A running slice holds a shared filesystem lock; `get_slice` marks a record interrupted only after that lock is released, including across server restarts. This avoids treating another still-running worker as dead merely because its invocation differs.

Fresh slices use the configured editing default. The receipt records Studio's exact version and binary SHA-256, plate, saved revision, source and prepared input hashes, and the effective settings file hash. Use `retry_of_slice_id` with the recorded project and revision to run that same input through the recorded runtime. Each retry creates a new slice receipt. Toolpath output can vary across runs, so preserve the original G-code when it is the evidence under review.

Native GUI brush/color painting, GUI interaction and unsaved GUI synchronization are not implemented. The tools do not start prints, send G-code to a printer, buy materials or grant physical-operation authority. Embedded G-code is data only. Selected presets do not establish the user's actual printer or spool. CLI success proves digital toolpath generation; it does not establish visual slice review, physical strength, fit, surface appearance or print readiness.

## Installation and verification

Run `python3 scripts/setup_bambu.py` to install the pinned source/dependencies and verified official Studio runtime under FabSync's `runtime/`. It does not change a personal Studio installation or global Codex MCP configuration. Python dependencies are isolated in the pinned repository's virtual environment and installed from its frozen lock using system Python.

FabSync keeps one extract per registered version and mounts it read-only. The installation registry at `runtime/bambustudio/runtimes.json` sets the editing default. Earlier extracts may be registered for replay, with a project binding for an archived installation. Existing digest-bound CLI records keep their original executable and output identities. Use the shared version-specific launcher when reproducing an older standalone project run.

`FABSYNC_RUN_SANDBOX_TESTS=1 PYTHONPATH=src:tests:tests_v1 python3 -m unittest test_bambu_mcp -v` exercises the real MCP/Studio boundary. It verifies import, settings, rotation, arrangement, export/reopen, fresh slicing, exact slice binding, stale revisions, overwrite rejection, out-of-owner paths and symlinks, unsupported code/settings, project persistence, owner separation, and worker stop/interrupt behavior.

`python3 scripts/native_bambu_smoke.py` checks actual Codex outcome-owner discovery and use of the MCP in a disposable digital project. It performs no real project or printer work. Verification records are under `validation/bambu-mcp/`.
