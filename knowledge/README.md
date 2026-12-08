# FabSync knowledge

FabSync preserves project experience and makes selected guidance available for later work. The
library contains evidence, context, conditional lessons and procedures with different review states.
Saving or publishing a record does not automatically select it for a new project or prove its benefit.

## Ownership and scope

| Location | Responsibility |
| --- | --- |
| Source project folder | Active designs, plans, requirements, decisions, work records and original evidence. The web app keeps project methods, their use history and publication history in `artifacts/webui/workspace.sqlite3`. |
| FabSync `knowledge/` | Extracted memories, observations, cases, lessons, source registrations, selected immutable evidence snapshots, evaluations, paired learning records and published method notes. A memory can live here while remaining applicable to only one project. |
| Shared `../skills/` and personal Codex skills directory | Authored task instructions and their supporting scripts, references and assets. Shared team annotations live separately in `skill-guidance.json`. See [shared skills](../skills/README.md). |

Scope and storage are separate: a project name identifies provenance or applicability, even when
the record lives in this shared library. Original project evidence stays with its project; selected
snapshots here preserve the exact versions used for learning. Current prices, stock, availability
and lead times remain dated facts to recheck rather than defaults for future projects.

## File types and responsibilities

Organize files around records that need to be produced, referenced, reviewed or versioned
separately. A distinct concept does not require a distinct file type: an interpretation belongs
with the observation or case it explains, and a quality assessment belongs with its lesson.

The paths below describe file responsibilities and naming patterns for structuring a learning
library. They are not a checklist of files to create for every project. A JSON collection can hold
multiple records with stable IDs; use individual files when records need independent editing or
review. Keep active project work records and original evidence with their project. Store reusable learning,
including its supporting observations, cases, source registrations and selected immutable evidence
snapshots, under `knowledge/`. Reference the original project without creating another FabSync project
folder or competing editable learning library.

| File family | File boundary / naming pattern | Contents and use |
| --- | --- | --- |
| Library registration | `README.md`, `index.json`, `aliases.json` | The README explains navigation and conventions; the index maps structured lesson IDs, versions, topics and applicability to record locations; the alias map resolves former IDs to canonical records. These files point to the substantive records rather than duplicating their claims. Web methods have a separate project registry and Markdown publication path. |
| Project registration | `projects.json`; project-owned `.fabsync-project.json`; ignored `../state/project-locations.json` | Assign a persistent project UUID, bind it to a machine-local folder, and point to its source register. Preserve identity when relocating; keep local paths out of shared registrations. |
| Source register | `sources/<source-set>.json` | Qualifies source IDs by project UUID and maps them to originals and preserved versions, with origin, category, relative location, capture date, hash, byte size and available attribution. Each knowledge reference pins an exact source hash; a changed location does not create a new source identity. Observations, cases, memories and lessons cite these IDs to establish provenance. |
| Evidence artifacts | `evidence/sources/*`, `evidence/imports/<project>/<hash>/*`, `evidence/derived/*` | Preserve originals such as photos, measurements, invoices, marked drawings, machine files, logs, search references, conversation excerpts and informal notes. Keep transcriptions and extracted text as derived artifacts linked to their originals; neither the extraction nor its summary is an independent observation. |
| Integrity validation reports | `validation/<check-id>.json` | Record which source versions and records were checked, the check scope, findings and time. Use these reports to detect changed files, missing references and inconsistent records. Integrity checks do not establish a claim's truth or a lesson's benefit. |
| Observation records | `observations/<source-project>.json` or `.jsonl` | Record an individual finding or operation result, its evidence, actual conditions, measurements, units and uncertainty. Include attributed pre-work predictions, acceptance criteria or references to them, actual outcomes, interpretation, suspected causes, local decisions and retest links. Distinguish observed facts from explanations within the record. |
| Case records | `cases.json` or `cases/<case-id>.json` | Assemble an episode from related observations, events, decisions and source artifacts. Explain the problem, sequence, changed conditions, outcome, interpretations and alternatives. Create a case when this broader account adds context; a lesson about one observation can cite it directly without a duplicate case. |
| Memory records | `memories.json` or `memories/<scope>.json` | Retain scoped project context, preferences, constraints, commitments and open questions, with sources and review triggers. Use them for continuity. Link conversation evidence rather than maintaining a separate copy of that evidence in each memory. |
| Event logs | `events/<project>.jsonl` or `events.jsonl` | Append starts, pauses, completions, inspections, failures and changes with operation/attempt IDs, actors, resources, setup references and dependency reasons. Preserve occurrence and reporting times separately, including approximations and overlaps. Derive timelines and duration summaries from these events. |
| Setup records | `setups/<setup-id>/<version>.json` | Define a reusable material, machine, tool, fixture, datum and procedure configuration. Observations and events reference the version used and record actual deviations or environmental readings. Keep a one-off condition inline until a shared setup record is useful. |
| Lesson records | `lessons/<lesson-id>.json` or `lessons/<collection>.json` | Hold the conditional claim, future action, applicability, exclusions, evidence/case links, review history and evaluation references. Keep the quality statement and its evidence-linked assessments inside this record, including provenance, causal support, repeatability, transfer and demonstrated benefit. Revise the claim and its assessment together. |
| Design sketchbook | Project-owned `artifacts/webui/workspace.sqlite3`; vector strokes stored inside scraps | Keep loose notes, vector doodles, references, questions and associations in a pool or human-arranged canvas. No image uploads or new attachment files. Optional subjects and connections carry evolving relationships. Humans and agents can contribute; scraps have no approval state and do not automatically become shared guidance. |
| Method records and published notes | Project-owned `artifacts/webui/workspace.sqlite3`; published `methods/<project>/<method-id>.md`; reviewed evidence `history/methods/<project>/<method-id>/<review-fingerprint>.md` | Record a procedure's purpose, applicability, tools/versions, inputs/settings, steps, outputs, observed outcomes, limitations and evidence. Actual uses and version-specific revision candidates stay in the project record. Explicit evidence-linked proposals from any project, or human requests, open a review against the exact published version; confirmations and counts alone do not. Saved human drafts and prior versions are preserved until human approval publishes a replacement. Reporting projects retain a durable proposal outbox. Human acceptance publishes concise reusable guidance with source links and saves a separate immutable snapshot of the reviewed method/observations/proposals. Notes warn above 10,000 characters and have a 20,000-character ceiling; history is separate. The record remains a method and does not automatically become a structured lesson or skill. |
| Evaluation files | `evaluations/<evaluation-id>.json` and `evaluations/runs/<run-id>.json` | The definition specifies the question, inputs and expected behavior; each run records the definition and lesson versions, evaluated output, conditions and findings. Separate reusable test definitions from repeated results so a new run does not overwrite the test or earlier evidence. Withhold answer criteria from the evaluated agent when appropriate. |
| Practice and workflow guidance | `practices.json`, `LEARNING_WORKFLOW.md` | Describe reusable procedures, their rationale, scope and evidence of usefulness. Core learning-session guidance belongs here alongside capture and review procedures. Give a procedure one authoritative definition; link or derive explanatory views rather than maintaining conflicting instructions. |
| Skills and team guidance | Shared `../skills/<name>/SKILL.md` with supporting files; `skill-guidance.json` | Give agents authored instructions for performing a task or composing specialist workflows. Team guidance adds shared use cases, exclusions and notices without rewriting source instructions. Discovery supplies a catalog and paths; it does not run a skill or enable unavailable tools. |
| Learning records | `learning/reviews/<lesson-id>.json`; historical preparation in `learning/sessions/*.md` | Pair one learning with one lesson. Keep an editable draft and immutable completed versions containing the evidence, account, reasoning, disagreements, conclusion and resulting lesson snapshot. Revisit updates the same pair; read-only replay teaches the latest completed learning. Historical agendas are not completed learnings. |
| Record templates | `templates/<record-type>.json` or `.md` | Specify fields and prompts for producing observations, events, lessons or session records. Instantiate the relevant record type when recording work; a blank template is guidance, not evidence. Avoid creating a template for every conceptual field. |

### Information embedded in these files

- **Interpretations and causal explanations** stay in the relevant observation, case or session;
  the lesson states the resulting reusable claim and its limitations.
- **Lesson quality profiles, applicability and review decisions** stay in the lesson record.
  Evaluation runs and source evidence support those assessments through references.
- **Requirements, acceptance criteria and predictions** belong in the governing project plan or
  operation record. An observation references that version, or contains the attributed baseline
  when it owns the operation. Preserve pre-work values when recording actual results.
- **Decisions** stay with the plan, observation, case or session in which they are made, including
  rationale and triggering evidence. Assign IDs when other records need to refer to them; an ID
  does not require a separate file.
- **Lesson retrieval and application** are fields in the consuming plan or work record: lesson
  IDs/versions, matched or missing conditions, the decision affected and outcome references.
  Use those records to evaluate whether the lesson helped.
- **Conversation excerpts** are evidence artifacts. Memories and lessons cite them while keeping
  direct requests, preferences and brainstormed suggestions distinguishable.

Create a separate record only when it has a distinct owner, reuse pattern or review/version
lifecycle. For example, a setup reused by many operations merits its own file; a short explanation
of one failed fit usually belongs in that observation. Preserve originals and append or version
corrections with links to prior records. Human-readable summaries should identify the structured
records they summarize, and repeated descriptions of one event must not increase evidence counts.

## Extraction, review, integration and evaluation

The intended loop is evidence → observations and context → review and interpretation → conditional
guidance → later application → recorded outcome. These are activities, not a mandatory sequence of
file types. A single activity can update several records; a case is optional when an observation
already provides enough context.

| Activity | Work and possible outputs |
| --- | --- |
| Capture and preserve | Keep originals and register their identity, location and exact version; preserve selected snapshots. Source import and hashing do not interpret the evidence or approve guidance. |
| Extract | Read evidence, use existing context where relevant, and propose observations, new or corrected memories, events or preliminary cases. Keep attribution, uncertainty and observed facts separate from interpretation. |
| Review and interpret | Check the factual account, conditions, explanations, alternatives and contradictions. Correct records, assemble a case if useful, and propose a conditional lesson or disposition. Review can conclude that evidence is insufficient. |
| Integrate | Create or revise a lesson or method, attach evidence to an existing record, consolidate duplicates, or narrow/retract a claim. Preserve source links, earlier versions, limitations and reviewer/date/reason. |
| Reuse | Select relevant guidance, inspect its evidence and conditions, and record the version, applicability decision and work decision affected in the consuming project. |
| Evaluate | Before adoption, run an appropriate replay, behavior check or experiment. During and after reuse, check applicability, actual use and outcomes. Feed findings back into observations and guidance revisions. A test definition is not a completed evaluation run. |

The [learning workflow](LEARNING_WORKFLOW.md) explains the proposed capture and review procedures.
Its earlier **core learning session** describes a joint human-agent discussion in which both can learn: the agent
prepares the documentary account and the human contributes experience and observations missing from
the files. It can produce corrections, a case, a lesson, a request for another trial or a rejected
explanation. Use the [session template](templates/core_learning_session.md) and preserve disagreement.

Agents can draft observations, cases and candidate lessons without a human. The core session includes
a human by definition, and the imported external-project candidates call for human-agent review before
promotion. The implemented **Learning** area now provides a dedicated form for completing human reviews of paired
lessons. Existing documentary reviews are not converted into human acceptance automatically. There is
no universal software approval gate for uses outside this human review workflow. Documentary review, human agreement, source integrity and demonstrated
benefit establish different things. Human agreement alone does not prove a physical mechanism.

## Human learning, revisits and replay

Open **Learning** in the sidebar or **Library & resources → Learning**. Each learning is paired with
one lesson. **Start learning** begins a draft; **Complete learning** records the human conclusion and
updates the lesson. **Revisit learning** revises the same pair while preserving completed versions.
**Replay** is a read-only walkthrough of the latest completion for familiarization or teaching. An
unfinished revisit does not replace what replay shows.

The learning has **In progress** or **Completed** state. Its conclusion separately records whether to
use the lesson within scope, keep it provisional or reject it. The quality profile stays inside the
canonical lesson as `quality_statement` and `quality_assessments`, with profile review attribution.
Acceptance does not turn unknown evidence quality into demonstrated support.

See [learning behavior, storage and deferred work](learning/README.md) for the complete lifecycle,
quality dimensions, concurrency behavior and current limits. The original closet agenda remains
preparation; imported lessons have no completed human learning until someone conducts one.

## Methods and the web app

**Method**, under **Library & resources**, brings lightweight suggestions and developed
methods into one project-scoped workspace. An idea can be kept, edited, put aside or developed into a
method. Existing suggestion records are preserved; once developed, the method appears as the single
workshop item. Legacy Suggestions and Design-method bookmarks lead to this workspace.

The **Design sketchbook** is a separate, loose pool or spatial canvas for unfinished material. It
preserves interesting fragments and evolving associations without requiring a procedure, conclusion
or general lesson. It remains project-owned; there is no automatic publication or extraction step.

- A **lesson** states a conditional claim and the future action supported by its evidence.
- A **method** explains how to perform a procedure and retains evidence from its actual uses.
- A **skill** gives an agent task instructions, potentially including executable supporting scripts.

In Method, agents report meaningful uses, including partial results and failures. Stable method keys group uses;
repeated summaries are not new trials. Humans can edit, consolidate, dismiss or review a publication
draft. **Accept & publish knowledge** sets the method to `accepted` and writes
`methods/<project>/<method-id>.md`. The procedure and limitations must be recorded before publication.
The method stays a method; acceptance does not create a JSON lesson, install code or change a skill.

Published notes appear in Library. New observations remain in project history until another human
review publishes an update. The app rejects stale publication reviews and retains reviewed versions.
See [web method behavior](../WEBUI.md#design-evidence-and-methods) for the implementation details.

## Current reuse behavior

Availability, supplied context and actual application are separate:

| Mechanism | Current behavior |
| --- | --- |
| Shared knowledge | Agents are directed to `knowledge/` and can inspect relevant files. The web Library lists Markdown guidance, with links to supporting structured records. |
| Current project's methods | New web tasks receive bounded method summaries, with complete starting records available through project context snapshots. This supports continuity within that project. |
| Skills | New web tasks receive the shared/personal skill catalog, source paths and applicable shared team guidance. Agents must inspect and follow the selected sources. |
| CLI timing policy | `timing.md` is explicitly loaded into each new CLI workflow stage when present. It is human-maintained guidance, not an estimate learned from physical work. |
| Cross-project lessons and methods | Neither has automatic relevance selection and full-content injection into a new project by default. Explicit agent/human retrieval, applicability checking and application are still required. Publication does not ensure reuse. |

When applying guidance, record its ID/path and version, matched or missing conditions, the decision
changed and outcome references. Evaluation can then distinguish finding a record, following it and
benefiting from it. Saving records does not update model weights. Physical timing estimates require
comparable real observations; simulated completion and AI session duration do not provide them.

## Reviewing the bonsai candidates

The MagSafe bonsai extraction produced two candidate lessons:

- [FS-L-MB-001](lessons/FS-L-MB-001.json): inspect detailed diagnostics before releasing machine instructions.
- [FS-L-MB-002](lessons/FS-L-MB-002.json): choose fulfillment stages from the approved project scope.

Read their [observations](observations/magsafe-bonsai.json), [cases](cases/magsafe-bonsai.json),
[scoped memory](memories/magsafe-bonsai.json) and [source register](sources/magsafe-bonsai.json).
The [diagnostic evaluation](evaluations/FS-EVAL-MB-001.json) and
[scope evaluation](evaluations/FS-EVAL-MB-002.json) are definitions with no recorded runs. Both lesson
records currently have human review pending; no completed bonsai core learning session is recorded.

In the web app, open **Learning**, choose either bonsai lesson and **Start learning**. Evidence,
attributed observations/cases and quality assessments are available in the review. Completion records
the conclusion and updates the paired lesson. The separate method publication form retains its existing
behavior. **Library & resources → Knowledge → Learning from external projects** still provides linked
read-only access to the source JSON records.

## Library references

Use the [external-project guide](external-projects.md), [closet lesson guide](lessons/rob-closet.md), or
[machine-readable index](index.json). The [project register](projects.json) lists source registers;
[registration and source commands](PROJECT_SOURCES.md) explain capture, validation and refresh. Match the lesson's
conditions to the current task, inspect its evidence, and record the ID/version and applicability decision
when using it. [Aliases](aliases.json) resolve old identities without treating merged records as new evidence.
All active JSON paths in this consolidated library are relative to `knowledge/`, except source-root paths,
explicit project-root paths and historical origin metadata. Markdown links remain relative to their file.

- [Closet lessons](lessons/rob-closet.md): 15 conditional claims with embedded quality assessments and detailed checks.
- [Observations](observations/rob-closet.json) and [cases](cases/rob-closet.json): 9 documentary findings and 10 broader accounts; their evidence can overlap.
- [Closet case context](memories/rob-closet.json) and [FabSync context](memories/fabsync.json): 9 scoped memories in total.
- [Source register](sources/rob-closet.json): original locations, selected immutable snapshots, aliases and disclosed version differences.
- [Practices](practices.json) and [learning workflow](LEARNING_WORKFLOW.md): proposed capture, review and reuse procedures.
- [Templates](templates/session.md): start with the build-session prompt; the index also lists observation, event, lesson and core-session templates.
- [Core-session preparation](learning/sessions/rob-closet-initial-preparation.md): an agenda, not a completed meeting or human approval.
- [Evaluations](index.json): unrun definitions with distinct IDs; store actual outputs as separate run records.
- [Transfer questions](evaluations/rob-closet-transfer-backlog.json): future learning questions linked to the closet's physical work backlog.
- [Consolidation manifest](validation/rob-closet-consolidation-manifest.json) and [integrity report](validation/rob-closet-consolidation.json): migration accounting and structural checks.

The original archive and `BUILD_PLAN.md` remain with the registered `rob-closet` project. Resolve its
location through [project registration](PROJECT_SOURCES.md); no sibling-folder layout is required.
This library owns reusable learning; its closet names identify provenance, not a second active project.

Saving these files does not implement automatic retrieval or update model weights. At consolidation,
the lesson reviews were documentary and the human learning was unrecorded. The Learning area can now
record subsequent human reviews; consolidation itself introduced no physical results or transfer benefits. Preserve supporting and contradicting evidence, version changes
with reviewer/date/reason, and avoid treating project preferences or dated prices as global defaults.

Snapshot and [record-history](evidence/history/rob-closet-records-v1.json) contents are immutable historical
evidence. Their embedded paths and earlier placement proposals retain their original context; they are
not active guidance. The register explicitly records an earlier plan hash whose original bytes were
unavailable at consolidation. Integrity checks establish traceability, not factual truth or lesson benefit.

The external-project collection adds scoped memories, observations, cases, documentary review events
and conditional candidate lessons. No physical setup or workshop event is inferred from slicer estimates.
Source checking and external workspace resolution are implemented; semantic extraction, lesson selection,
application and human review still require explicit work. These boundaries are described in the workflow.

Run `python knowledge/validate.py` to check every registered source set and indexed collection. Regenerate the lesson guide with
`python knowledge/render_guide.py` after changing a canonical lesson.
