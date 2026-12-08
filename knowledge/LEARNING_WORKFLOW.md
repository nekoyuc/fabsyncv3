# Learning workflow

Reusable guidance consolidated from the closet discussion. The recording and review procedures are proposals
until evaluated in real use. The ownership convention below implements the user's September 2026 direction.

## Ownership and file boundaries

The source project owns its active design, build plan, decisions, work records and original evidence.
FabSync owns reusable learning under `knowledge/`: source registrations, documentary observations and cases,
scoped memories, lessons, evaluations, practices, templates and core learning-session records. FabSync does
not need a second project folder for an external project. A project name on a case identifies provenance.

Use [the file-family guide](README.md) to decide which records need separate files. Keep interpretations,
local decisions and predictions with the records they explain. Keep quality assessments inside lessons.
The [practice register](practices.json) holds the concise, versioned procedures; this document explains
their use. Update the corresponding practice when changing a procedure.

Preserve original evidence in its project and register its location, version and hash. Keep selected immutable
snapshots under `knowledge/evidence/` when needed for stable review or when learning-only originals are
retired. Source snapshots and extracted text are not independent trials or current operational instructions.
Separate preservation, indexing and task context: agents load a relevant packet and expand to originals as needed.
Maintain backups for large assets and retain useful failures and superseded versions.

The practical loop is predict → perform → observe → discuss explanations → verify → record a conditional
lesson → retrieve it on a later job → check the result. A discussion does not update model weights, and
saving a file does not make every future agent aware of it.

**Capture first, structure with assistance**

Accept photos, voice notes, receipts, marked drawings, copied web references, machine files and plain text through one inbox. The human's minimum is: what operation/part this concerns, when it happened (or approximately when), what happened, and what changed. For a critical measurement, add units, method and conditions while they are still available.

The agent should index originals, extract proposed fields and links, flag ambiguity, and request focused clarification. Preserve raw material beside derived records. A builder saying “around lunch” must not become an exact noon timestamp. A photograph, its transcription and an AI summary remain three representations of the same underlying event, not three independent observations. Web research records should retain source URL/document revision, access date, relevant finding and what decision it informed; a search snippet alone is weak product evidence.

Templates act as prompts and completeness checks. They should not prevent recording an unexpected observation. Draft records can be incomplete; the applicable review or release determines which omissions matter. Do not hide unknowns behind default values. Humans verify consequential extracted numbers and factual interpretations rather than entering every field manually.

Distinguish observed facts, interpretations and decisions within the owning observation, case or work record. Extract a separate lesson when it supports reuse. A decision records the problem, information available at the time, options, rationale, decision-maker, affected items and expected consequences. Its result may later support or contradict that rationale. Routine decisions can be captured in a session note; assign referenceable decision IDs within those records when they change geometry, cost, sequence, acceptance, or an important assumption.

The underlying relationship is evidence/object → activity → outcome, with people or software assigned roles. This is compatible with the provenance concepts of entities, activities, agents, derivation and time in the [W3C PROV primer](https://www.w3.org/TR/prov-primer/). Adopting its entire serialization is unnecessary for a small first version.

**Expected results and who records them**

| Record | Proposed responsibility | Integrity rule |
|---|---|---|
| Requirement / acceptance criterion | Designer or responsible human agrees it; planner records it; orchestrator ensures it is attached. | A requirement states what is acceptable, not what the system predicts will happen. |
| Predicted result | Planner proposes using source data and applicable lessons; orchestrator stores a dated baseline before the operation. | Preserve author, assumptions, uncertainty and source. Never overwrite the baseline after seeing the outcome. |
| Builder's expectation | Builder confirms feasibility or supplies a differing expectation. | Keep a meaningful disagreement as a separate prediction with its own author. |
| Actual work and outcome | Human observer and available machine records supply evidence; agent structures it. | AI inference must remain labeled as inference; builder confirms physical claims. |
| Revised plan | Planner and human respond to changed conditions; orchestrator stores a new version. | Link to the prior baseline and triggering evidence. Mark whether the revision preceded the next action. |

When work occurs without a pre-recorded prediction, retain the outcome and mark the prediction missing. A retrospective reconstruction can help discussion, but cannot count as a prospective forecast in an accuracy evaluation. Record requirements, forecasts and experimental hypotheses separately. The orchestrator owns the recording workflow, not privileged knowledge of what occurred in the workshop.

**Sequencing and timing without real-time access**

Maintain an event log of starts, pauses, resumes, completions, inspections, decisions and setup changes. Connect these through operation IDs, attempt IDs, part instances and dependencies. Let the builder submit a batch of events later; record both occurrence and entry times.

- `occurred_at`: physical event time, with time zone, or an explicit approximate interval.
- `recorded_at`: when the report was entered. Retain original capture time and source-clock notes when importing media/machine logs.
- `operation_id`, `attempt_id`, `event_type`: which activity changed state; a rework attempt is distinct and linked.
- `actor_id`, `resource_ids`, `setup_id`: who and what were involved under which recorded conditions.
- Input/output references: which stock, file revision and physical part state were used or produced.
- Dependency and reason: a prerequisite, shared-resource constraint or elective sequence; “A preceded B” does not establish that B requires A.
- Evidence and confidence: direct contemporaneous report, machine log, approximate recollection or derived inference.

Capture meaningful activity boundaries, interruptions and condition changes. Do not require a log of every hand movement. Preserve estimated intervals rather than inventing missing start/stop events. Correct mistakes by adding a correction linked to the original record.

Illustrative timeline only:

| Time | Activity |
|---|---|
| 09:00–09:20 | Builder sets up operation A. |
| 09:20–10:00 | CNC runs operation A; builder monitors until 09:25. |
| 09:25–10:00 | Builder prepares operation B while A continues. |
| 10:00–10:10 | Builder inspects A. |

Operation A has 70 minutes elapsed, 40 minutes machine time, and 35 person-minutes of work in this simplified example. The overlapping B activity is recorded separately. Summing machine time and labor time would double-count overlap. Setup is a component of labor in this example, not an additional charge above total labor.

Track labor person-minutes, machine occupancy, cure/soak, queue, transport, and total elapsed separately. Include people count, batch quantity, first-time learning/setup, repeated work, interruptions and failed attempts. Ten parts in one batch are not ten independent setups. Preserve both the actual timeline and the technical/resource dependencies so future planning can distinguish unavoidable waits from optional scheduling choices. Never estimate physical effort from the AI session's elapsed time.

**Implemented learning, revisits and replay**

The web **Learning** area implements one learning paired with one lesson. It records a human-reviewed
account, reasoning, conclusion and lesson quality profile, preserves completed versions, and supports
revisits of the same pair. Replay is a read-only walkthrough of the latest completion for familiarization
and teaching. The [learning guide](learning/README.md) defines the current states, persistence and
remaining work. The broader procedure below remains guidance for the substance of a learning; its
historical multi-lesson preparation does not define a separate required app object.

**The core learning session**

This is an explicit stage after a meaningful trial, surprise, repeated task or milestone. It can be short; do not defer every review until project completion. Start with one specific learning question.

The agent prepares the pre-work prediction, setup, timeline, raw outcome, related decisions, existing lessons and evidence gaps. The human reconstructs what was done and contributes tactile observations, judgments, shortcuts and changed conditions that the files cannot show. Together they:

1. Establish the sequence and what is directly known; correct the event record.
2. Compare intended, predicted and actual results, including successful first attempts.
3. Generate explanations and alternatives. Identify confounding changes and contradictory evidence.
4. State a conditional candidate lesson and the action it would change.
5. Choose the disposition: retain as a case, adopt within narrow scope, request another trial, or reject the explanation.
6. Define a future check, responsible person and next test if needed; review the final written lesson.

Use the [core session template](templates/core_learning_session.md). Preserve unresolved disagreement. Human–AI agreement supports shared understanding but does not prove a physical mechanism. A session that concludes “insufficient evidence” still improves knowledge quality.

The output is a reviewed claim linked to an observation or, when broader context helps, a case, plus a change to a work instruction, planning check, scoped parameter or evaluation. Future agents receive relevant lesson versions through retrieval, state how they apply, and record their outcomes. The practical test of learning is a better next decision or result, not a longer knowledge file.

When a case repeats an existing lesson, attach the new independent evidence to that lesson, check scope and contradictions, and update its evidence record. Do not create a second copy simply because the wording differs. The same event retold in a meeting must not increase the independent evidence count. Detailed reconciliation can come later, but persistent lesson IDs and evidence links are useful immediately.

**Conditions and levels of reuse**

Keep a detailed project case and derive multiple linked claims if necessary. Use scopes such as project-only, person/shop, material/process, component/interface, and general workflow. These scopes can overlap; broad applicability is a claim requiring support. Most useful manufacturing knowledge will remain conditional.

Record setup in layers: a shop/machine profile; a versioned operation setup; the actual run's deviations and measured environment; and observed material/part state. Reuse the setup ID while conditions remain unchanged, and record a new version when they change. Preserve the version an earlier event used rather than letting edits rewrite history.

Typical important conditions include actual stock and grain, tool condition, machine/settings, workholding, datum, geometry/scale, finish, cure, environmental readings, operator familiarity, batch size and measurement method. Record the conditions likely to affect the question being studied, then let the session identify omissions. A relevant unrecorded condition narrows the supported claim. It cannot be reconstructed as fact from what the standard procedure should have been.

Specify which conditions were held constant and which changed when testing transfer. NIST's terminology distinguishes repeated measurements under the same conditions from reproduction under changed conditions and calls for identifying those changes. This is a useful discipline for evidence review, not a claim that every woodworking observation follows a formal metrology protocol. [NIST terminology](https://www.nist.gov/pml/nist-technical-note-1297/nist-tn-1297-appendix-d1-terminology).

**Lesson quality and usefulness**

Store a quality profile with evidence-linked judgments rather than a single unexplained score:

| Dimension | Question |
|---|---|
| Evidence provenance | Do originals exist, who observed the result, and how direct/contemporaneous is the record? |
| Measurement quality | Are method, units, instrument resolution and relevant uncertainty documented? Could systematic error remain? |
| Condition definition | Are the conditions that control the claim known, and are important gaps explicit? |
| Repeated evidence | How many independent attempts/setups support it, and what variation or failures occurred? |
| Transfer evidence | Has it held under specified different operators, stock lots, machines or projects? |
| Causal support | Is the proposed explanation tested, or do alternative causes remain plausible? |
| Actionability | Does it say what to do and how to recognize when it applies? |
| Demonstrated benefit | Did applying it improve an actual decision/result relative to a recorded baseline? |

Use judgments such as unknown, limited, supported and strong only with a reason and evidence references. Keep independent sample count, setup count and project count explicit. Numeric outcome variation and effect sizes are useful when the data support them; an AI-generated “90% confidence” is not a measured reliability statistic.

Separate the lesson's evidence quality from its match to the current task and its expected practical value. A well-supported shop setting may match a different machine poorly. A credible reminder may be irrelevant to the present decision. A narrowly scoped lesson can still save substantial material or time. Record the applicability decision at reuse time, including matched and missing conditions.

A useful example quality statement would be: “Supported for this recorded setup; several repeat trials in one stock lot; no transfer evidence; finish conditions incompletely recorded; provisionally usable for matching dry-fit trials, with a new coupon required when conditions change.” This is illustrative language, not a closet finding.

Attach review date, reviewer, supporting and contradicting evidence, limitations and revalidation triggers. Repeated failures should be able to narrow or retract a lesson. A process lesson can be validated through comprehension or planning checks; a physical tolerance or capacity claim needs evidence appropriate to that physical claim.

**Initial implementation boundary**

Start with a project evidence inbox, events and reusable setup records, decisions embedded in their owning records, one core-session workflow, a small lesson registry and explicit retrieval into future plans. Derive summaries and timing views from preserved events. Add statistical estimation after enough comparable observations exist. Update the existing timing policy together with any implemented physical-evidence import and timing collection. Advanced automated scoring and large-scale model training can wait for a useful, reviewed evidence base.


## Recording completeness

Capture routine successes as well as failures. Relevant fields include requirements and decision rationale;
stock/lot, measured thickness and grain; stable part and interface IDs; exact hardware order codes and
accessories; machine/tool/fixture/settings and operator; estimates, actual labor and waits; receipts, tax,
delivery and shop costs; assigned stock, accepted parts, scrap and usable remnants; inspections, corrections
and retests; drawing-comprehension feedback; installation changes and performance in use. Choose details
that affect the question, preserving units, datums, measurement method and unknowns.

Distinguish design assumptions, model measurements, manufacturer specifications, supplier quotes,
human reports, physical measurements and simulated results. Keep occurrence time separate from upload time.
Photographs should identify the part and orientation; add scale when it supports measurement. Video can
document insertion and service motions. Keep irrelevant private site/customer details out of reusable claims.

## Prospective software work

1. Import human work evidence with identity, capture/report times and original attachments; validate extracted facts.
2. Maintain durable work-order IDs and explicit physical checkpoints so continuation does not repeat completed actions.
3. Supply matching lesson versions to planning and review, recording retrieval, applicability and actual use.
4. Review proposed lesson changes with the human and run behavior checks using held-out answer criteria.
5. Introduce estimates from comparable real observations once measurement units and collection methods are settled.

Coordinate any implemented timing collection with [the timing policy](timing.md). This consolidation does
not change the policy or implement those software features. Prices, stock, availability and supplier lead
times remain dated facts to recheck; they are not permanent process rules.

## Follow-up discussion reference

The six user questions are addressed above: ownership and access; forgiving capture and prediction
responsibilities; sequence and timing; joint core learning sessions; relevant conditions; and quality and
usefulness. The earlier recommendation to relocate the entire closet into FabSync is superseded by the
[user's ownership decision](evidence/sources/RC-S36-knowledge-ownership-decision.md).


## External projects and source updates

Use [project/source management](PROJECT_SOURCES.md) to register a project's stable identity and local
location, then capture selected sources. Original work stays with the project; reusable findings,
cases, lessons and their pinned evidence live here. Imports classify source artifacts but do not
interpret them into approved knowledge automatically. Check sources before a learning session or reuse;
refresh changed versions explicitly and review affected claims while preserving old references.

For the imported projects, [external-projects.md](external-projects.md) distinguishes software events,
retrospective findings and candidate lessons. A source checksum establishes byte identity. Human
cross-checks, independent measurements and evaluation runs establish different kinds of support.
No human session or lesson evaluation is implied by this import. A future session should compare the
cited versions with actual outcomes, correct memories and observations as well as lessons, and record
who confirmed each claim and which uncertainty remains.
