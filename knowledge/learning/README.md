# Learning, revisits and replay

The shared web **Learning** area pairs one learning with one lesson. Open **Learning** from the
sidebar; existing `#resources/learning` bookmarks still work. Existing documentary lessons appear as
**Not reviewed** until a human starts a learning; their historical agent assessments remain intact.

## One pair, two responsibilities

- The **learning** preserves the question, evidence, account, reasoning, disagreements and conclusion.
- The **lesson** is the reusable claim, future action, scope, limitations and quality profile.

One logical pair has one stable learning ID and one stable lesson ID. Its revisions stay in that same
pair. Different lessons can reference the same original evidence without duplicating a trial count.
The earlier multi-lesson session agenda and template are historical preparation and capture guidance;
they are not evidence of completed reviews.

## Conducting and revisiting a learning

1. Choose an existing lesson and **Start learning**, or choose **New learning** for a new pair.
2. Inspect the preserved evidence and attributed documentary observations/cases. Correct the account,
   explain the reasoning and unresolved disagreement, and edit the proposed guidance as needed.
3. Review scope, limits and the quality profile. Unknown assessments are allowed; acceptance alone
   does not improve evidence quality.
4. Record a conclusion, reviewer and disposition: **Use within this scope**, **Keep provisional**, or
   **Do not adopt**. **Save draft** permits unfinished work; **Complete learning** records the review,
   creates a completed version and updates the canonical lesson and index.
5. Use **Revisit learning** when new evidence, a correction or changed reasoning warrants revision.
   Record why. The revisit edits the same pair and leaves the last completed version available until
   the revised learning is completed.

Learning states are **In progress** and **Completed**. **Not reviewed** means no learning has started,
not a third approval state. A completed learning's disposition is separate: its lesson may be accepted,
provisional or rejected. These decisions do not establish physical readiness or authorize project work.

The form is a human review tool. It does not start agent tasks or claim that a conversation occurred.
Documentary extracts are labeled as preparation; the reviewer supplies and confirms the account,
reasoning and conclusion. Automated conversational facilitation is not implemented.

Registered evidence can be attached by exact source version. Use the existing
[source import workflow](../PROJECT_SOURCES.md) for new originals. Images, PDFs, supported models and
text/logs can be inspected without replacing the draft. Missing or changed preserved evidence is reported;
the app does not substitute a newer source version silently.

## Quality profile storage

The canonical profile remains **inside `knowledge/lessons/<lesson-id>.json`**:

| Field | Contents |
| --- | --- |
| `quality_statement` | Readable summary of the lesson's support, uncertainty and limits. |
| `quality_assessments[]` | Evidence-linked judgments, with `dimension`, `assessment`, and a reason/basis. Existing evidence references and historical attributions are preserved. New or edited assessments receive the completing human's reviewer and assessment time. |
| `quality_profile_review` | Reviewer and date of the completed profile review. |

The form supplies eight dimensions: provenance, measurement quality, conditions, repeatability,
transfer, causal support, actionability and demonstrated benefit. Existing additional dimensions and
historical assessments remain available. No numeric score, automatic quality increase or new evaluation
result is created. For example, an accepted lesson may still say repeatability is unknown and benefit
is untested. The quality profile describes support; disposition records the decision to use the guidance.

Completed learning versions contain an immutable snapshot of the full resulting lesson, including its
quality profile. A draft has proposed fields; it does not change the canonical lesson before completion.
A new pair first registers a candidate lesson, then follows this same completion process.

## Replay

**Replay** is a read-only walkthrough of the latest completed learning: question → evidence → reasoning
→ conclusion → lesson. Its purpose is familiarization and teaching. It has no understanding test and
performs no review or project writes. While a revisit is unfinished, replay shows the previous completion.
Version history is accessible separately; the normal replay does not compare then and now.

A revisit incorporates contradictions and corrections into the next completion. Earlier completed
versions are retained for traceability. A historical agent extraction is not presented as a human learning
that took place. The old `RC-EVAL-REPLAY-*` files define agent behavior tests, which are separate from this
human replay experience and remain unrun.

## Persistence and concurrent changes

| File | Responsibility |
| --- | --- |
| `knowledge/lessons/<lesson-id>.json` | Canonical current lesson and quality profile. |
| `knowledge/learning/reviews/<lesson-id>.json` | One learning record: draft, revision counter, immutable completed versions and retained drafts superseded during reconciliation. Each completion freezes the question, account, reasoning, conclusion, evidence references/background and resulting lesson. |
| `knowledge/index.json` | Current lesson title, version, disposition, scope and file location. |
| `knowledge/lessons/rob-closet.md` | Existing derived closet guide, regenerated when a lesson changes. |

The `fabsync-learning-review-1` record schema keeps the stable `learning_id`, paired `lesson_id`,
`draft` and `completions[]`. Completion increments the lesson version, appends its revision history,
records `human_review`, and links `core_learning_session_references` to the paired learning file; the
legacy field name remains for compatibility. Existing source IDs and lesson IDs are preserved.

Writes are serialized with the machine-local `state/learning.lock`. A temporary recoverable journal
at `knowledge/learning/.pending-completion.json` lets the next library operation finish an interrupted
update across the learning, lesson, index and derived guide. Completed snapshots are never edited by
revisit. Stale browser saves are rejected, and local drafts survive reloads in that browser tab. If the
canonical lesson is edited externally, **Use updated lesson** starts from it and retains the earlier
draft for reconciliation. Multi-machine synchronization and merge resolution remain explicit work.

## Deferred decisions and work

The first GUI iteration has been implemented and revised in the separate GUI work; it is treated as
done for now.

These items are deferred, rather than prerequisites for using the human learning flow:

- **Evaluation mechanisms:** implementing the named factual, applicability, behavior, outcome, benefit
  and transfer checks, their execution workflows and their results presentation. Existing integrity
  checks remain available; no new evaluation runs are implied by human acceptance.

**Retrieval and context-based application** are now being researched together. Supporting checks at
the point of use and the decision to apply guidance belong in this wider project-work flow, alongside
automatic retrieval. They are not currently committed as separate objects or extra approval states.
Existing applicability conditions and quality profiles remain available; this research does not alter
them or implement automatic retrieval.

Other unfinished parts of the wider loop remain outside this implementation; they were not resolved
by choosing the human learning lifecycle:

- **Cross-project knowledge use:** matching guidance to ongoing work, supplying relevant versions,
  and recording how guidance affected work remain unfinished; the retrieval/application research above
  is examining how these fit together.
- **Method/lesson reconciliation:** the unified Method retains project-owned ideas/method records and its
  Markdown publishing route. They are not automatically converted into lessons or migrated into learning pairs.
- **Broader evidence capture and learning automation:** richer capture/import, automatic semantic
  extraction and conversational facilitation remain explicit work beyond this human-review slice.

The current choice is one pair per lesson. Historical comparison is available in version history;
comparison is not part of normal replay. Neither is an extra workflow required by the initial design.
