# External project registration and evidence

Projects own their working files, original observations and build records. FabSync owns reusable
knowledge and selected evidence snapshots. Register a project without copying its working tree:

```sh
PYTHONPATH=src python -m fab_sync.knowledge_sources register /path/to/project --name cabinet
```

Run these commands from the FabSync root, or set `--fabsync-root /path/to/fab_sync` before the
subcommand. Registration does not start a fabrication workflow.

## Identities, locations and versions

| File | Responsibility |
| --- | --- |
| Project's `.fabsync-project.json` | Persistent UUID, name and optional historical path prefixes. Keep it when moving or cloning the same project. A genuinely new project needs a new identity. |
| `knowledge/projects.json` | Executable v3 project registration. Historical evidence does not populate this list. |
| `knowledge/source-catalog.json` | Historical UUIDs and source-register locations, independent of executable projects and local bindings. |
| `state/project-locations.json` | Ignored machine-local UUID-to-directory bindings and optional `default_projects_root`. Recreate by registering folders on each machine. |
| `knowledge/sources/<project>.json` | Source IDs, categories, descriptions, relative original paths and append-only content versions. Source hashes and sizes belong here. |
| `knowledge/evidence/imports/<project>/<sha256>/<filename>` | Selected immutable bytes, preserved even if the external original disappears. Large project assets and tool installations can stay external. |
| Lesson, memory, observation or case record | Its own knowledge revision and exact source references. Knowledge versions change when interpretation changes, even if the source bytes do not. |

A complete source reference is `{project_id, source_id, sha256}`. Two projects can each have `S01`;
their UUIDs distinguish them. A hash identifies exact file bytes, not project identity, author,
truth or independent evidence. `versions[].version_id` equals the SHA-256; there is no redundant
source revision counter. Version metadata includes capture time, byte size and path at capture.

The existing closet records use a compatibility rule: an unqualified `RC-S…` reference pins the
source register's preserved top-level `sha256` and `snapshot_path`. It never follows the latest
observed version silently. New records should use complete references. Its historical source
origins include the external project, FabSync code, retained knowledge snapshots and derived
artifacts without a live original. That origin describes custody, not independent corroboration.

No common project subfolder structure is required. A source's current path is relative to its
registered root. A folder move requires only re-registration with its existing identity manifest:

```sh
PYTHONPATH=src python -m fab_sync.knowledge_sources register /new/location/cabinet --name cabinet
```

If the source file itself moves, import the new path with its existing `--source-id`. Missing
identity manifests must be restored; registration refuses to assign an existing project's name
to an unrelated folder. Clones of one project retain one identity and do not become independent
trials. Local writes are locked and atomic; synchronization and merge resolution between machines
remain the team's responsibility.

## Capture and refresh

An agent or person selects and labels relevant sources. Registration and hashing are mechanical;
deciding what a source means and how broadly it applies requires review. Record original human
notes as written and keep an agent's interpretation in an observation or case.

```sh
PYTHONPATH=src python -m fab_sync.knowledge_sources import-source \
  --project cabinet --path build/session-01.md --source-id S01 \
  --category session_record --description "First fit test and conditions"

PYTHONPATH=src python -m fab_sync.knowledge_sources check \
  --output knowledge/validation/source-availability.json

PYTHONPATH=src python -m fab_sync.knowledge_sources refresh --project cabinet \
  --output knowledge/validation/cabinet-refresh.json

python knowledge/validate.py
```

Imports snapshot by default. Use `--no-snapshot` deliberately for large external assets; their
hash and location remain registered, but losing the original then loses access to its bytes.
Copies of mutable web pages should include their source URL, retrieval time and attribution in
the project record. Do not mirror external inventory sources whose policy requires online access.

`check` reads the historical source catalog together with active v3 source registers, verifies preserved hashes/sizes and checks originals when a valid live binding is available. Unavailable originals remain explicitly unavailable; retained exact snapshots still support historical provenance. `refresh`
appends a changed external-project source version, preserves old snapshots and flags knowledge
review. The review flag persists across later unchanged checks; clear it in the source register only
after recording the affected knowledge review and its disposition. It does not rewrite a lesson, approve a design, create a physical observation or run an
evaluation. Historical internal FabSync/knowledge origins are checked for drift but are not
automatically refreshed by the external-project importer.

Check before reuse, after a meaningful project update, and when preparing a learning session.
There is no background watcher or mandatory deletion notification. Save reports when the checks
inform a review. If a source changes, record the affected knowledge IDs, whether the claim still
holds, and the reviewer/date/reason in a new knowledge revision. An unchanged source is not proof
that a lesson remains applicable to a different setup.

Unavailable originals remain registered and appear as unavailable, including when a machine or
project folder is offline. Preserved snapshots remain usable with that limitation. Missing or
altered preserved evidence and wrong project identities are integrity failures. Deletion does
not itself retract a lesson; contradictory evidence or review can narrow or retract its claim.

## Historical artifact paths

Migration preserves original logs, approved plans and models without replacing embedded paths.
The project's manifest lists supported old root prefixes. Resolve one explicitly with:

```sh
PYTHONPATH=src python -m fab_sync.knowledge_sources resolve-path \
  --project cabinet 'projects/cabinet/artifacts/runs/RUN_DIRECTORY'
```

The runtime uses this resolver for resume directories and rejects paths outside the selected
project. Relative resume paths are project-relative. Other links inside historical documents or
binary assets may still need manual resolution; this is not a general binary dependency rewrite.

The [migration report](validation/external-project-migration.json) accounts for the six moved
projects. Each external project retains its complete file/hash inventory under
`migration/2026-09-18/files.json`. The bonsai launcher and entry documents have preserved originals
beside that inventory. Large tracked deletions in the FabSync checkout represent these moves;
Git history has not been rewritten, so older commits still contain the original assets.
