# Native unified Knowledge · Stage 1

This implements Steps 1 and 2 of the unified knowledge plan: a native contract and a complete minimum loop. It works with an empty library and no historical projects. Knowledge should improve decisions and outcomes with less repeated effort. Following a procedure, accumulating records and reporting uses are not success metrics.

## One library

The application owns `knowledge/v3/library.sqlite3` and selected immutable evidence under `knowledge/v3/evidence/<sha256>/`. Reads of a nonexistent library return empty without creating storage. Historical Markdown, Learning pairs and Methods are not indexed or converted automatically. The former publication/review APIs and active UI routes are retired; original files remain historical material.

The contract version is `fabsync-knowledge-v3-1`. A record has a role (`memory`, `observation`, `case`, `lesson`), title, useful content and one or more free-form subjects. Optional applicability, relevant name/value conditions, exclusions, evidence and sparse quality assessments describe where and how it might help. These roles are alternatives, not required stages. There is no Method type, fixed subject taxonomy, eight-dimension form, polished procedure or promotion gate. Empty quality assessments mean unassessed support, not high confidence.

The app stamps identity, record version, time, source actor, project identity, source task, owner and scope revision when known. Origin says where an experience came from; applicability says where it might help. A source project does not restrict reuse. Digital checks support digital claims; physical performance needs its own evidence and limitations. Resource claims must distinguish elapsed/session time, waiting, retries, token telemetry and billing, retaining overlap and measurement gaps. Unknown cost remains unknown.

## Ordinary work, optional learning

Owners and orchestrators can include `knowledge_update` and `knowledge_use` alongside normal purposeful actions. Authors supply useful content and selected existing evidence. They do not rewrite working files just for readability or produce a separate publication package. Knowledge itself is advisory and cannot alter project goals, requirements, delegation, hard bounds, pause or stop.

`knowledge_update` creates a record with `id=null, expected_version=0`, or appends a revision using the exact current ID/version. Content fields are `kind`, `title`, `content`, `subjects`, `physical_content`, `applies_when`, `conditions`, `exclusions`, `quality`, `evidence` and `state`. Quality entries use `dimension`, `assessment`, `basis`; authors supply only useful assessments. Records can be retired from default retrieval without erasing history. Revisions may change role or subjects as understanding improves.

Evidence references use `kind`, `target`, `label`, and `physical` (boolean). Supported kinds are project `artifact`, exact-version `document`, execution `task`, exact-version `knowledge` (`ID@version`), and previously retained `evidence` (`sha256/filename`). The app copies selected supported files (maximum 32 MB each), pins document hashes, or captures bounded execution-task facts. A later source edit or deletion does not change retained bytes. Reusing retained evidence avoids dependence on another project's current files. Private Guide jobs, readings and outside-project files cannot be captured as execution evidence.

`knowledge_use` pins `record_id` and `record_version`, states `mode` (`applied`, `adapted`, `not_used`), the affected `decision`, actual `finding`, `outcome` (`helpful`, `neutral`, `harmful`, `unknown`), optional physical content and evidence. It creates an observation in this same library, linking source version and consuming task/project. This permits useful rejection, adaptation, counterexamples and uncertain outcomes. It is only warranted for a material decision or useful outcome evidence. A reported helpful use does not automatically increase quality or prove causation or savings.

Normal reports stage learning intents before dependent result preflight. After the source task settles, the app delivers them to the shared library through a separate idempotent outbox. A project-result failure can still yield an informative saved discovery. A learning failure never rolls back a valid project result or creates a learning-repair model turn, coordination task or client request. The original payload remains available. Invalid/stale intents are marked `needs_revision`; infrastructure failures receive bounded retries and then remain `blocked`. Future ordinary work can choose whether repair is worthwhile. A successful global commit followed by a lost local acknowledgment reuses its receipt and exact evidence.

## Relevant retrieval

At task start, a cheap lexical search selects up to three relevant records within 12,000 serialized characters. Known platform/app-version mismatches are excluded from automatic context; unknown conditions remain visible. No match adds no records. The selected exact versions remain with the task for attribution; later library changes do not invalidate its execution scope.

The application-bound MCP server exposes `search_knowledge` and `read_knowledge` to execution roles. It has no write, review or execution tool. Search accepts a problem query and relevant conditions, returns bounded summaries within 24,000 characters, and shows known matches, mismatches and unknowns. Read supplies an exact record, limited application summaries, evidence paths and up to 12,000 bytes of text excerpts. Full conditions and limits stay available. The execution sandbox can read selected preserved files when useful. Guide reading/map jobs retain their existing information-only profile.

The initial retrieval implementation uses simple lexical relevance and exact condition values. It is not semantic search or an automatic applicability judge. Agents decide whether to read further, apply, adapt or ignore an insight. More elaborate matching, consolidation and evaluation require evidence of benefit on actual work.

## Physical content review

Authors put physical claims in `physical_content` and mark their supporting evidence `physical=true`. In mixed records, digital analysis remains in the general content. Physical memories, observations/evidence, cases and lessons receive human content review in Knowledge. Software execution, coordination, resource use and other nonphysical content have no human publication or review step.

Review records the human, timestamp, exact reviewed version, physical-content binding and `confirmed` or `needs_correction`, with notes. Review covers the physical account and supporting material, never the agent's judgment, search, applicability decision or use. Pending/corrective review remains visible and searchable; it does not pause work or prohibit use. Physical review is not physical-operation authorization.

A binding includes physical text, relevant applicability/conditions/limits and physical evidence hashes/labels. Changing these starts pending review for the changed content. An edit limited to software analysis can retain the review of identical physical content, with the actual reviewed version still shown. Earlier content and review history are preserved. Version checks reject a new stale review; replaying the identical successful submission returns its original receipt. Agents cannot claim or set human-review status.

## Human access and later work

The Knowledge view opens from a project or from the empty workspace. It supports search, provenance, conditions, evidence previews, versions, optional capture/revision, reported-use links and physical content review. It prepares a readable view of the stored material on demand; authors have no default presentation obligation. Human edits use authenticated app requests, preserve record versions and reject stale concurrent edits.

Step 3 belongs to real-project evaluation in v3 Stage 2: inspect whether learning improves decisions, avoids repetition, supports creativity and repays its overhead using actual quality and resource evidence. This build's synthetic/native probes establish integration behavior only. Step 4 admits compatible useful historical knowledge and selectively extracts Methods discoveries after the native framework exists; it does not require bulk migration or library growth. Neither later step is a launch prerequisite for this Stage 1 implementation.
