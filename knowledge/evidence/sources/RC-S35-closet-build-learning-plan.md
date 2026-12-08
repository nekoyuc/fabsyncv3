**Closet build and FabSync learning plan**

Prepared 2026-09-14 after inspecting `/home/yucblob/src/fab_sync` and the closet's R26 sources. This is a proposed workflow and recording kit, not a fabrication release or an implemented FabSync feature. No physical results have been recorded here.

The follow-up [learning workflow proposal](LEARNING_WORKFLOW.md) develops project placement, messy evidence intake, prediction ownership, event timing, human–AI core learning sessions, setup records and lesson quality. Its [event template](templates/event.json) and [core learning session template](templates/core_learning_session.md) are additional proposed records, not implemented application tools.

The [populated knowledge library](knowledge/README.md) now contains **6 context memories, 9 documented planning/review lessons, and 6 proposed practices**, with source-linked findings, applicability and quality limits. Each documented lesson has a replay and synthetic transfer case; these evaluations have not been run. This is an assistant-reviewed documentary seed, with no physical trial data or human sign-off on the populated cards. Use [the index](knowledge/index.json) to select relevant records for a future project and [the readable lesson cards](knowledge/LESSONS.md) to review them. Automatic runtime retrieval remains unimplemented.

Build the closet in stages, preserving the connection between what FabSync predicted, what the builder did, what happened, and what should change on the next project. Each useful lesson should have evidence, conditions under which it applies, and a future check that can demonstrate the lesson is being used.

**Follow-up questions and answers**

These summarize the user's follow-up discussion. The folder move and application changes remain proposals; the detailed rationale and examples are in [LEARNING_WORKFLOW.md](LEARNING_WORKFLOW.md).

1. **Does moving the entire closet folder into `fab_sync/projects/` make sense, and does FabSync need everything to improve?**

   Yes: `fab_sync/projects/rob-closet/` is a sensible home. The current CLI accepts hyphens but rejects underscores in project names. Preserve the existing design rounds initially, identify the current design and release state in a project entry document, and repair path references during migration. Separate what is **archived**, what is **indexed**, and what an agent **loads for a particular task**. FabSync needs access to supporting evidence, including useful failures and decision history, without loading every historical file into each conversation. Moving the folder alone does not ingest evidence, import approvals, or create lessons.

2. **How should humans capture messy evidence, separate project-specific knowledge from reusable knowledge, and record expected results?**

   Use a shared inbox for invoices, web references, machine code, photos, voice notes, observations and decisions. Templates should prompt useful details without becoming a barrier to recording. The human identifies the operation or part, when it happened, what happened and what changed; the agent proposes structured records and asks focused follow-ups. Preserve originals and have the human check consequential extracted numbers and interpretations.

   Add an interpretation and review step before promoting knowledge. Scope can be project-specific, person/shop-specific, material/process-specific, component-specific or broadly applicable; a detailed case can support several linked lessons. The planner proposes predictions, and the orchestrator preserves a dated baseline **before work**. The responsible human agrees acceptance criteria and checks feasibility; a differing builder expectation is retained separately. Requirements describe what is acceptable, while predictions describe what is expected. Actual outcomes come from human observations and machine evidence. Never rewrite a prediction after seeing the result; record a missing prediction as missing.

3. **How should sequencing and timing be recorded when FabSync does not observe fabrication in real time?**

   Record meaningful events: starts, pauses, resumes, completions, inspections, decisions and setup changes. Link each to its operation, attempt, parts, actor, resources and setup version. Keep **occurrence time** separate from **reporting time**, with time zone and an indication of whether the time is measured, approximate or recalled. Record reasons for interruptions, dependencies and concurrent work. Distinguish elapsed time, active labor, machine occupancy, curing, queueing and transport; overlapping intervals cannot simply be added. Include batch size, first-time setup/learning and rework. Preserve both the actual sequence and why steps depended on each other: chronological order alone does not establish a prerequisite.

4. **Should a human and an agent hold a “core learning session” to study successes and failures together? What about evidence for a lesson already learned?**

   Yes: make this an explicit stage after meaningful trials, surprises or milestones. The agent prepares predictions, setup, timeline, results, decisions and evidence gaps. The human contributes observations and changes that the files cannot reveal. Together, reconstruct what happened, compare expected and actual results, consider competing explanations, state a conditional lesson, and decide what instruction, check or experiment should change. Preserve disagreement and uncertainty; agreement alone does not prove a cause. Future AI agents learn through retrieved, versioned knowledge and tested procedures; the discussion itself does not update model weights. Link new independent evidence to an existing lesson and reassess its scope. Multiple photos or retellings of one event do not count as independent repetitions. See the [core learning session template](templates/core_learning_session.md).

5. **How much detail about fabrication conditions is needed for a lesson to transfer?**

   Record conditions likely to affect the result, using a reusable **shop profile**, a **versioned operation setup**, and the **actual run's measurements and deviations**. Relevant conditions can include stock lot, actual thickness, grain, tool condition, machine settings, workholding, datum, geometry, finish/cure state, environment, operator experience and measurement method. Reference the setup while it remains unchanged and record a new version when it changes, preserving historical versions. Capture actual practice as well as the planned procedure. Missing relevant conditions should narrow the supported claim. Distinguish repeated success under matching conditions from successful transfer under specified changed conditions.

6. **Should lessons have a quality statement reflecting condition clarity, repeatability and evidence accuracy?**

   Yes: begin with an evidence-linked quality profile covering provenance and measurement quality, condition clarity, independent repetitions, transfer evidence, causal support, actionability and demonstrated benefit. Keep the lesson's **evidence quality**, its **match to the current task**, and its **practical value** separate. A well-supported shop setting may transfer poorly to another machine, while a narrow lesson can still be highly valuable. Prefer a statement of scope, supporting trials, limitations and retest conditions over an unexplained confidence score. Retain reviewer/date, contradictions and revalidation triggers; new evidence can strengthen, narrow or retract a lesson.

**What exists today**

| Area | Observed implementation | Consequence for this build |
|---|---|---|
| Project history | FabSync saves plans, reviews, tool results, human-help exchanges, resume messages, and a project ledger. | Keep these as decision provenance; add records of physical work. |
| Fabrication services | Purchasing, CNC submission, printing submission, shop work and fulfillment are simulated. Shop inspections use fixture verdicts and `physical_measurement: null`. | A successful demo run cannot close a physical build checkpoint. |
| Reusable knowledge | `knowledge/fabrication.md` has a checked-fact provenance template. `start_thread()` automatically loads `knowledge/timing.md`; no general knowledge retrieval service exists. | Saving a lesson alone does not ensure future agents receive or apply it. |
| Estimates | Cost sums supplied quantities and prices; schedule computes dependency timing from supplied durations. | Neither service learns from actual project outcomes today. |
| Continuation | Human help can defer/resume work; saved stage outputs are reused. Physical exactly-once execution is not guaranteed. | Maintain durable work-order IDs and inspect actual completion before repeating work after interruption. |

Sources: [FabSync README](../../fab_sync/README.md), [architecture](../../fab_sync/ARCHITECTURE.md), [stage setup](../../fab_sync/src/fab_sync/app_server.py), [shop inspection service](../../fab_sync/src/fab_sync/services/shopkeeper.py), [cost](../../fab_sync/src/fab_sync/services/cost.py), [schedule](../../fab_sync/src/fab_sync/services/schedule.py).

**Start from the correct closet basis**

Use [R26](../round26_prism_drawing_clarity/README.md) as the working design basis for this plan. It preserves the selected Prism design and remains `NOT FOR FABRICATION`. The repository's root README describes an older Rev A design; its geometry, part meanings and assembly sequence must not be mixed into R26. In particular, a short code such as C01 is not a globally unique identity across these historical designs.

The accompanying [source register](baseline/source-register.json) fingerprints selected working inputs and records their roles. It is a starting index, not a complete approved release manifest. At release, add every controlling model, drawing, schedule, hardware document, CAM file, sample and approval. Keep an authoritative issue pointer and retain superseded revisions. Identify a physical part by project, design basis, part code, instance and manufacturing revision; record explicit mappings when an identity changes.

Current priorities are visible in [D-118's source](../round26_prism_drawing_clarity/cad/schedule_pages.py), the [quantity audit](../round26_prism_drawing_clarity/review/COST_QUANTITY_AUDIT.md), and [hardware coordination note](../round26_prism_drawing_clarity/review/DIY_COST_ESTIMATE.md):

- Select and coordinate the complete slide/interlock system before drawer machining. The candidate Accuride 3641/3642 calls for 0.89-inch side space and a 2.09-inch slide height, exceeding the R26 reserved envelope. Its manufacturer sheet confirms those product dimensions. This is a compatibility finding, not a recommendation to adopt that product or change the drawer geometry. [Manufacturer data](https://www.accuride.com/media/amasty/amfile/attach/79d0fecd1abb8c08de983bf11a72538e.pdf).
- Qualify the finished panel construction. Two nominal 18-mm layers total 36 mm; the structural target is 38.1 mm. Facing, backing, adhesive and calibration must be coordinated. Front cores and backs have separate thickness requirements.
- Verify the site, delivery path, shop capabilities and make/buy responsibilities. Agree actual drawer/deck payloads and performance criteria. The rod's 60-lb distributed value remains an unverified design target.
- Develop joint fits, walnut retention and movement, finish samples, fixing capacities, service access and anchorage through the evidence required by D-118.

**The build process**

| Stage | Practical work | Record and checkpoint |
|---|---|---|
| 1. Establish the build brief | Survey the location; identify tools, machines, press capacity, work area, experience, available time, budget and outsourced operations. Confirm the desired R26 scope. | Survey with datums, constraints, responsibilities, baseline estimate and an open-decision list. |
| 2. Resolve interfaces | Select exact hardware; obtain templates; measure candidate stock; define layups, tooling, assembly and installation access. Coordinate shop drawings and proposed deviations. | Source-linked requirements, compatible BOM, revision-controlled drawings, and acceptance criteria agreed before testing. |
| 3. Run focused trials | Make representative layup/fit coupons, one full-size front of each size, and a representative wide drawer with its front and hardware. Use a separate representative interlock setup to test bank behavior. | Predictions recorded before cutting; actual conditions, readings, photos, failures, remedies and retest results. A single drawer does not validate a multi-drawer interlock or cabinet stability. |
| 4. Release production | Incorporate accepted trial results into shop details, finished/rough dimensions, stock layouts, CAM and operation sheets. Close applicable D-118 holds. | An explicit approved release and file manifest; each affected part points to that release. Trial authorization does not authorize the entire production batch. |
| 5. Build and inspect | Work in traceable batches; inspect the first part before repeating. Label parts and save hidden-joint evidence before closing assemblies. | Per-operation actuals, measured dimensions, defects, rework, material consumption and substitutions. Record successful first attempts as well as failures. |
| 6. Dry assemble and install | Verify assembly, access, removal, hardware behavior and installation. Perform agreed performance checks under the responsible fabricator/engineer's procedure. | As-built dimensions, installation/anchorage evidence, inspection results, unresolved punch items and acceptance. |
| 7. Follow up and reuse | Suggested observations at installation, about 30 and 90 days, and after a meaningful seasonal humidity change. Review lessons after each trial or batch. | Wear, adjustment, binding, movement, finish and user feedback; reviewed lessons and regression cases for later projects. |

Choose the physical production sequence with the actual fabricator. This table is the coordination and evidence sequence. It does not replace production drawings or define safe test loads. Ordinary fit coupons do not establish joint strength, and a drawer test does not establish whole-case stability.

**What to record, in priority order**

| Information | Minimum useful record | What it helps FabSync learn |
|---|---|---|
| Identity and provenance | Project, requirement, drawing/model revision, part instance, operation, date and observer; file references/checksums. | Which design and action actually produced the result. |
| Prediction and acceptance | Expected dimension, clearance, yield, time or cost; units; acceptable range; assumptions; criterion source. Freeze before the trial. | Prediction error and whether the result was acceptable. |
| Actual stock | Supplier/product/lot, actual thickness and blank sizes, grain, defects, moisture readings and measurement method. | Real stock selection, fit and usable yield. |
| Process and setup | Machine/tool IDs, relevant cutter condition and settings, workholding, reference face, toolpath revision, assembly order. | Whether a result transfers to another machine, tool or process. |
| Finish and layup | Layer order/thickness, adhesive and finish system, preparation, press/clamp conditions, cure stage, measured final thickness/flatness. | Finished dimensions and process repeatability. |
| Physical outcomes | Raw dimensions, fit/play, force if measured, distortion, approved-load deflection, cycle count, removal/service behavior; instrument and resolution. | Calibration, functional tolerance and validation limits. |
| Material and effort | Purchased, used, scrapped and retained quantities; setup, active labor, machine, cure, queue and transport time separately; people count and interruptions. | Yield and cost/schedule drivers. |
| Problems and decisions | Expected vs observed, exact step/part, observed symptom, suspected cause, alternatives, change, approver and retest. | Failure prevention and decision quality. |
| Comprehension and preference | Exact unclear instruction/view, builder interpretation, corrected explanation; specific approved/disliked grain, facets, sheen and grip. | Better drawings and user-specific design choices. |
| Evidence | Overview plus detail photos with part labels and a scale where useful; raw readings, redlines, receipts and original vendor data. | Auditable support for each claim. |

Record humidity, temperature and wood moisture alongside movement observations, with instrument/method and measurement dates. Without those conditions, a gap that worked once cannot define a seasonal clearance rule. Moisture measurement and dimensional-change considerations are covered in the USDA [Wood Handbook, Chapter 13](https://research.fs.usda.gov/treesearch/62261); the actual recording method and trial design still need to suit this shop and material.

Separate cash expenditure from unpaid labor and from reusable tooling. Separate production stock from prototypes and reserves. A receipt is purchase evidence, not evidence that all purchased material was consumed. Offcuts need usable dimensions and a disposition, rather than being counted automatically as waste or savings. Missing readings remain unknown, never zero or an invented pass.

**Keep the recording burden small**

Use [the session note](templates/session.md) during the build: identify the part and revision, record expected versus actual, capture relevant photos, and note time/materials and the next decision. A short voice note can supply this information; preserve the original and have the builder check any transcription that changes dimensions or claims.

Record at three moments: before the operation, when a surprise occurs, and at completion. Photograph concealed connections before closure. Do fuller measurements for first parts, critical interfaces and experiments; record routine batch counts and exceptions afterward. Review evidence while the physical parts are still available.

[Observation JSON](templates/observation.json) is an optional structure for FabSync ingestion. [Lesson JSON](templates/lesson.json) captures a reusable claim. Both are blank examples, not tool schemas supported by the current application. Null fields mean not recorded. Keep one canonical project record; export or reference it from FabSync instead of maintaining competing editable copies.

**Turn project evidence into reusable knowledge**

Use four distinct layers:

1. **Raw project evidence:** preserve original photos, measurements, notes, receipts, source files and machine reports. Corrections add a superseding record rather than silently replacing the original.
2. **Structured observations:** connect each result to its prediction, operation, conditions and evidence. Distinguish simulation, digital checks, human reports and physical measurements. A photograph of an assembly alone is not a dimensional measurement.
3. **Reviewed lessons:** state what should change, why, scope, exceptions, uncertainty, evidence count, reviewer and review date. Keep project preferences separate from material facts and machine calibration.
4. **Applied knowledge and evaluations:** include matching lessons in a future plan, require the agent to cite the lesson IDs it used, and check the generated output against a representative case.

Suggested lesson progression is `candidate → reviewed for stated scope → repeated within scope → superseded/retracted`. These are proposed statuses, not existing FabSync behavior. One measured coupon can support a provisional shop setting under its recorded conditions. It cannot establish a universal clearance or a reliable population failure rate. Separate observed symptoms from causal explanations until comparison or retesting supports the cause.

For a fit study, vary a chosen parameter while holding stock/tool/process conditions stable, label all coupons and repeat promising settings. Record actual male and female dimensions as well as nominal CAM values. This separates a setup offset from part-to-part variation. Avoid interpreting changes to cutter, finish and stock made together as evidence that any one change caused the improvement.

For each lesson, create a small evaluation input and expected behavior. Check it first with and without the lesson, then on a different project or variant. Preserve whether the evaluator saw the answer. This demonstrates transfer more convincingly than asking an agent to summarize its own new guidance. No model training is necessary to begin; use retrieved, versioned knowledge and checked workflows first.

**Lessons this project can provide**

| Topic | Evidence already available or needed | Reusable result / evaluation |
|---|---|---|
| Drawing comprehension | Existing user markups show that a broad page-review pass missed unclear parts, sections and dimensions. | Require a reader to locate a part, identify section direction and both dimension endpoints. Retain the marked view and corrected view as an evaluation pair. |
| Hardware compatibility | Existing product-data/envelope conflict. | A planner rejects a nominal-length-only match and checks full envelope, travel, mounting, release and interlock configuration before machining. |
| Finished construction | Existing nominal-stock/finished-thickness mismatch; physical layup readings still needed. | A planner builds a complete layer stack and requests measured calipers before sizing joints. |
| Material yield | Existing audit exposes near-half-sheet widths and kerf/trim constraints; actual nests and consumption still needed. | A planner checks dimensional placement, grain and defects before reducing purchase quantities from area totals. |
| Joint fit and service | Production-stock coupons and repeated assembly/removal still needed. | Scoped fit settings, tool-access rules and service-sequence checks. |
| Prism walnut fronts | Full-size samples, machining/finish trials and movement observations still needed. | Evidence about appearance, edge treatment, grip, retained movement and workable machining sequences. |
| Wide drawers and cabinet | Coordinated hardware, representative fixtures and agreed performance evidence still needed. | Better questions about width, payload, mounting, sag, racking, bank operation and whole-case behavior. |
| Cost and schedule | Real task durations, material losses, invoices and outsourcing outcomes still needed. | Separate first-time setup/training from repeat work; use scoped ranges and record uncertainty. |
| Workflow reliability | Record lost context, repeated requests, resumed operations, wrong revisions and missing evidence during this pilot. | Durable human work orders, traceable review states and checks preventing duplicate physical work. |

The first four rows already support documented planning/review lessons. They are not measured fabrication outcomes. See the [markup response](../round26_prism_drawing_clarity/review/MARKUP_RESPONSE.md) for the distinction between model agreement and reader comprehension.

**Smallest useful FabSync changes, in order**

1. Add a project evidence index and import/validate observations. Keep human submission identity and time; link original attachments. Support manual real-world reports before integrating machines.
2. Add durable human work orders and explicit physical-build checkpoints. Allow pending, in-progress, completed and inspected states; ensure retries cannot silently redo completed work. Simulated records remain ineligible to satisfy a physical checkpoint.
3. Load a small index of relevant reviewed lessons into planning and review. Match by process, material, machine, hardware/interface and evidence scope. Save the lesson IDs/versions selected for each run. `knowledge/fabrication.md` can summarize general rules; detailed cases remain separately linked.
4. Add a human-reviewed promotion step and a handful of regression cases from this closet. Track whether relevant lessons were retrieved, actually applied, and prevented the prior error. More stored notes is not itself success.
5. Introduce persistent estimate-versus-actual records only after the units and collection method are settled. Start with transparent ranges; preserve first-part versus repeat-part effects and resource constraints. The current schedule service does not model shared-machine or shared-person capacity.

The existing [timing policy](../../fab_sync/knowledge/timing.md) explicitly says, “Do not collect timing observations or train estimates yet.” The proposed physical pilot intentionally changes that scope: retain human-reported real build times, label them separately from software/simulated durations, and review them before using them in estimates. This kit does not edit that policy or enable collection in FabSync. Your learning objective supports designing this extension; implementation should update the policy and behavior together.

Keep stable process knowledge separate from current stock, live prices, machine availability and supplier lead times. Record the latter as dated project observations and recheck them when making future commitments. Back up original evidence; use version control for small text records and a backed-up asset store for large media. Broader reuse should omit site addresses and other irrelevant personal details.

**The first concrete milestone**

Prepare a coordinated pilot package containing the site/shop survey, resolved slide/interlock interface, proposed finished layups, approved trial criteria, a cut/material list for the trials, and the session recording sheet. Then carry out the focused trials and review them before the production release. This yields useful evidence early while limiting expensive repeated mistakes.

Judge this pilot on both outcomes: an accepted, documented closet, and a small set of evidence-backed lessons that demonstrably improve a later FabSync plan.
