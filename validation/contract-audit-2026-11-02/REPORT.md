# Active v3 contract audit — 2 November 2026

Six additional contract gaps were reproduced in fresh disposable workspaces. This audit changed no application implementation, live project, service, monitor or Twin prediction. The separate thread's `request_id` repair is excluded from the count. The probes run no native inference and replace dispatch with a non-executing stub where a control transition is being inspected.

These are active producer/consumer disagreements, not evidence of an imported v2 project or incompatible old project files. Some are inherited assumptions; others are incomplete integration of new v3 behavior. Renumbering schema versions would not repair them.

## Findings

### 1. Requirement review clears an explicit project stop — P1

**Boundary:** client scope review → execution control → task admission.

`AgentRuntime.review_requirement`, inherited by `V3Runtime`, checks only `last_action == 'pause'`. When the project is stopped it writes `last_action='message'`, creates a queued orchestrator job and calls dispatch. A valid requirement acceptance therefore changes the execution-control state in addition to recording the scope decision.

**Reproduction:** `stopped_requirement` starts with a stopped disposable v3 project, submits an exact-token scope acceptance, and observes `stop → message` and a queued job. Actual dispatch is stubbed; no model is called. This demonstrates the admission/control defect, not that any real project was resumed during the audit.

**Repair:** client scope decisions should commit independently of execution admission. Preserve stop/pause and retain a causal pending or held follow-up until an explicit supported resume. Apply the same policy to review, feedback, document notification and intake routes. A user can supply new direction explicitly without every review acting as an implicit resume.

### 2. Exact-content acceptance protection is optional at the API boundary — P2

**Boundary:** content revisions → client review payload → accepted requirement.

`review_requirement` checks `expected_content_token` only when it is supplied. Status/readiness timestamps alone do not establish the exact wording the client reviewed. A payload omitting the token can accept a record whose text changed while those other fields stayed the same.

**Reproduction:** `optional_scope_token` changes a disposable requirement's wording while retaining its review-state fields, then accepts it using stale status/readiness data and no content token. The changed record is accepted.

**Limit:** the normal current browser includes the token. This is a direct-API/older-client guard gap; this probe does not establish a normal-UI material-scope escalation. A real editorial amendment can also change wording without a readiness transition, although that should preserve meaning.

**Repair:** require the exact current content token for native v3 acceptance/retirement decisions at the handler, rather than relying on one frontend to supply it. Validate retries against the original immutable submission and preserve conflicting drafts.

### 3. Decision-to-observation revision retains forbidden authority — P2

**Boundary:** valid plan revision → existing client request → human-input invariant.

`coordination.validate` correctly accepts an observation with `authority_area=null`. However, `apply_plan` copies the authority area into revised request fields only when truthy. Changing an existing decision into an observation leaves its previous authority area on the saved request. `requests.revise` does not revalidate the merged record with `human_input`.

**Reproduction:** `authority_transition` applies two valid plans to the same prerequisite, first a client decision and then an observation. The saved request becomes `request_kind='observation'` with `authority_area='desired_outcome'`. The application's own creation validator rejects that resulting record.

**Limit:** this proves an invalid authority-bearing record, not an actual unauthorized external action or scope approval.

**Repair:** explicitly clear nullable fields and validate the complete proposed record after merging a revision. Cover transitions between decision, observation, resolved and reopened requests, including scope targets and associated actions. Creation and revision must share the same invariant.

### 4. Independent actions can commit invalid native Knowledge citations — P2

**Boundary:** typed report → independent-action receipts → evidence validation.

Exact native Knowledge-reference validation currently runs in `V3Runtime._after_outcome_result`. Independent actions have already been processed and removed from the central report by `v3_actions.partition`. Their evidence helper verifies saved artifact/document/decision references but does not resolve native Knowledge IDs.

**Reproduction:** `independent_citation` normalizes a valid native report containing a proposed requirement with a real saved artifact and nonexistent `K-0000000000000000@1`. Partition commits the requirement, produces a durable receipt and removes the action from central delivery. The later validation therefore never sees the bad citation.

**Repair:** use shared exact-reference validation inside each independent action before its receipt commits, as well as dependent delivery. Preserve the distinct rule that optional learning outbox errors remain nonblocking; do not make all Knowledge actions blocking to solve this citation gap.

### 5. Saved responses lose the link to their actual follow-up — P2

**Boundary:** response transaction → durable outbox → queued job → UI projection.

`_save_answers` calls `record_response` without a job ID, so `continuation_job_id` is saved as null. It stages and subsequently delivers the follow-up, but does not attach its eventual job ID back to the request. `requests.view` and the browser still search by `continuation_job_id`.

**Reproduction:** `followup_projection` saves an answer while paused. A real held follow-up job exists, but the request has no continuation ID and its view incorrectly sets `assessment_needed=true` as if no follow-up existed.

**Impact:** misleading attention/status and missing direct follow-up visibility. The response itself is saved. This is not a repeat of the original answer-save exception.

**Repair:** bind requests to stable delivery identities at the response transaction, then resolve those identities to current job/recovery state in one projection. An outbox receipt is not a job, and the job ID should not be required before durable delivery exists. Preserve the many-requests/one-follow-up relationship and exact retry identity.

### 6. “Queued” answer receipts can have no queued job — P2

**Boundary:** accepted submission → admission state → API/UI acknowledgment.

The answer receipt derives its status from the existence of delivery IDs and whether the project is paused. It does not account for explicit stop or interrupted-coordination holds. The dispatcher correctly refuses to deliver stopped work, while the receipt still says `queued`.

**Reproduction:** `stopped_answers` submits through the preserve-control path on a stopped disposable project. The response is saved, the stop stays intact, the outbox is pending, zero jobs exist, and the returned status is `queued`.

**Repair:** report submission persistence separately from delivery/admission/execution. Derive visible status from the durable delivery and current hold reason. Preserve idempotent original submission identity while exposing current delivery status separately.

## Coverage and negative checks

Inspected active UI/API shapes, request creation/revision/response/assessment, client requirement review, stop/pause admission, outbox and job projections, independent report partition, dependent preflight, exact evidence references, native schema construction, physical-resource lookup and the separation of operational records from Knowledge/effort. Runtime claims above have executable probes; source-only observations are not counted as additional confirmed defects.

Important checks that did not produce additional findings:

- Native `patch_plan` already allows zero workstream updates; prerequisite-only patches are supported by its schema.
- Normal browser requirement review supplies a content token; finding 2 concerns the handler's optional-token boundary.
- The general outcome-follow-up dispatcher respects explicit stop. Finding 1 comes from an inherited review route changing that control before admission; finding 6 is incorrect reporting despite correct stop enforcement.
- Knowledge capture/use intentionally has nonblocking delivery. That policy should remain distinct from validity of citations in committed project records.
- Physical-resource lookup is read-only and bounded; source registration is distinct from live stock availability and operational permission.
- Historical version numbers and inactive helpers were not classified as defects merely because their names or numbers refer to v2.

The existing backend suite passed as a separate baseline: 479 tests, comprising 439 passed and 40 skipped. Its result is stored alongside this report. These green baseline tests did not detect the six reproduced gaps. The six probes assert that the identified gaps occur; they are investigation evidence, not regression tests claiming the correct behavior is implemented.

## Systematic repair order

1. **Authority and control first:** preserve explicit stop on scope-review paths; require exact content binding where scope decisions commit; enforce human-input invariants on full revised records.
2. **Reliable human interaction:** define one response/delivery contract shared by UI, intake, runtime and status views. Cover saved-but-held, queued, running, failed and recovered delivery without fabricating a task ID or losing a submitted response.
3. **Commit-boundary evidence checks:** validate citations before every independent receipt and dependent commit using shared handlers. Keep optional learning failures isolated.
4. **Release evidence by route × state:** exercise actual HTTP and browser paths with ordinary success, missing optional fields, pending internal alerts, stale versions, lost acknowledgments, repeated submissions, pause, stop, interrupted custody, queue limits and multiple requests/owners. Check both write results and the projections the client reads afterwards.

The common weakness is that individual functions satisfy local rules while a different producer, revision path or consumer still follows an older contract. More isolated happy-path tests alone will not establish end-to-end readiness. Repair these findings and demonstrate the combined paths before treating the next project as release qualification.

No application repair or live deployment is included in this investigation. The answer-saving repair underway in the other thread remains separate.
