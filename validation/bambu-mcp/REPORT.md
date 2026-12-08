# Bambu Studio MCP implementation

The owner-bound `fabsync_bambu` server is implemented and deployed in FabSync v3. It uses a pinned community saved-project engine with official Bambu Studio 02.08.04.57, a verified asset checksum, and a frozen isolated Python environment. No global Codex MCP registration or personal Bambu Studio installation/profile was changed.

## Implemented behavior

Twelve typed tools cover runtime/profile/settings discovery, model/project import and inspection, atomic settings and region revisions, native bed arrangement, fresh synchronous slicing, saved slice status, and new-file 3MF export. Sources and previous revisions are preserved. Stale heads, out-of-owner paths, unsupported operations, overwrites and mismatched slice/revision exports fail explicitly.

The server is exposed to v3 outcome owners. Its catalog/schema is verified by the normal startup and resume contract; activity receipts capture project/revision/slice identities. Orchestrator, Guide and Discussion retain their existing tool scopes.

The engine runs without external network, desktop display, inherited personal profile or printer credentials, with one writable owner directory. Resource limits include four CPU cores, 8 GiB address space, 128 MiB file size and inherited CPU limits. Slices have a 10–180 second technical watchdog. They do not detach or survive the MCP namespace. A released slice lock reconciles unfinished records as interrupted without guessing from another runtime's identity.

The upstream server's mandatory preparation prompt, separate physical-context records and prescribed comparison procedure were not imported. Digital edits and diagnostic slices require no new human approval or special reporting workflow.

## Verification

- Full regression suite: 571 tests, passed (58 skipped).
- Six Bambu contract/real-worker tests: passed, including actual Studio import, settings, rotation, arrangement, export/reopen and slicing; path/symlink/revision isolation; persistence across MCP restarts; namespace stop and interrupted-slice status.
- One native Codex outcome-owner task: passed. It used the actual Bambu MCP to import a synthetic cube, set five walls, export an editable 3MF, fresh-slice that exact revision and save the result. The source remained unchanged. No client questions, real project or printer operations.
- Reproducible pinned setup command: passed inside the workspace permissions.
- Service reload: checked that project and Discussion agents were idle, then confirmed HTTP 200. See deployment.json and manifest.json.

## Limits

Saved-project editing and native Bambu CLI slicing are available. Native GUI/color-brush painting and unsaved GUI synchronization are not implemented. No printer-control tool is exposed. Digital toolpaths and estimated time/material do not establish visual slice review, physical strength, fit, finish or print readiness. Supported setting types and combinations remain bounded by the pinned engine/catalog/runtime, not every Bambu Studio GUI control.

See docs/BAMBU_STUDIO_MCP.md for the tool reference and scripts/setup_bambu.py for pinned installation.
