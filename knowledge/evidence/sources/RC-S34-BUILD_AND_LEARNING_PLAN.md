# Rob closet: physical build and reusable learning plan

Prepared 2026-09-14. Planning document; no fabrication release or physical work is recorded here. The user confirmed a DIY build using a shared woodshop or makerspace. The specific shop, available equipment, builder experience, budget and schedule are not yet established. Individual operations may be outsourced without changing the evidence requirements.

The objective is an installed, usable closet and a traceable record of which design and process decisions worked, under what conditions. FabSync should help prepare work, collect evidence and apply reviewed lessons to later projects. This document proposes that workflow; it does not implement a knowledge loader or change the simulated services.

## Current basis

The design lives in the sibling repository [rob_closet](../../../rob_closet/README.md). Its root README describes the original Revision A and is not the current issue basis.

- [R26 README](../../../rob_closet/round26_prism_drawing_clarity/README.md): latest 19-sheet drawing clarification, issued September 14, preserving R25's selected R23 D / Prism geometry. Status remains **DESIGN DEVELOPMENT / DESIGN INTENT — NOT FOR FABRICATION**.
- [R26 design](../../../rob_closet/round26_prism_drawing_clarity/design.json): 65 in width, 70.625 in maximum height, 25 in base depth and 26.875 in closed depth limit. Five fronts have oak borders and separate faceted, horizontally grained solid walnut fields.
- [D-118 source](../../../rob_closet/round26_prism_drawing_clarity/cad/schedule_pages.py): site/anchorage, agreed loads, hardware, joint coupons, concealed field retention, movement, samples and performance evidence remain open. The 60 lb distributed rod load is a target, not a verified capacity.
- [R26 markup response](../../../rob_closet/round26_prism_drawing_clarity/review/MARKUP_RESPONSE.md): records the user's incomplete R25 review through D-113. Unmarked sheets are not approvals.
- [Quantity audit](../../../rob_closet/round26_prism_drawing_clarity/review/COST_QUANTITY_AUDIT.md) and [DIY estimate](../../../rob_closet/round26_prism_drawing_clarity/review/DIY_COST_ESTIMATE.md): planning evidence, separate from the retained drawings and historical purchase inventory. Reconcile these before creating an order list. Prices and stock require fresh quotes when buying.

Review scope for this plan: project documentation, R26 drawing sources, selected rendered views and D-118, the quantity/cost audits, and FabSync's current source. This is not a fresh audit of every drawing or the saved Blender geometry.

## Build sequence and evidence gates

| Stage | Work | Evidence needed to advance |
| --- | --- | --- |
| 1. Establish the build basis | Confirm R26 as the starting design; survey the room, floor, wall host and delivery route. Record intended contents, payloads, appearance priorities, available equipment and who will fabricate/install. Convert D-118 into assigned tasks. | Dated survey, agreed acceptance criteria, source/revision register and named owners. Separate approved controls from assumptions. |
| 2. Resolve purchasing and construction interfaces | Select actual slide/interlock and connector products; reconcile their space, travel, fixing and removal requirements. Define finished panel layups, actual stock thickness, exposed faces, edges and grain. Prepare stock layouts and make/buy decisions. | Product data and templates, measured material samples, coordinated dimensions and explicit decisions for any deviation. Enough detail to prepare controlled prototype work. |
| 3. Make targeted trials | Use proposed production materials and tooling for joint coupons, representative laminated panels, one complete wide drawer, one full-size front of each size, concealed field attachments and relevant removable connections. Demonstrate the interlock on a fixture with enough drawers to exercise its operation. | Recorded predictions, measurements, failures, adjustments and retests. Accepted physical samples. Agreed loads and test limits precede load testing. Prototype scope is distinct from full production release. |
| 4. Issue production information | Incorporate trial results into coordinated shop drawings, finished and rough part sizes, stock layouts, hardware machining, assembly order and installation details. Check model, drawings, schedules and exports against one revision. | Closed release-critical holds; identified released files, reviewer and date. Shop release does not substitute for installation readiness. |
| 5. Fabricate in controlled batches | Prove the first part from each unique setup, then repeat. Label parts and material lots. Record actual machining, layup, finishing, assembly and rework. Preserve sample coupons and useful offcuts. | First-part measurements, batch records, material usage and accepted intermediate assemblies. An intermediate defect is recorded even when corrected before final inspection. |
| 6. Assemble, install and accept | Verify the coordinated assembly/service sequence, transport fit, leveling and specified anchorage. Inspect drawer motion, interlock behavior, clearances, appearance and agreed performance. Record actual field adjustments. | Installed-condition photographs and measurements; completed acceptance checks and punch list; as-built revision. R26 permits one drawer per bank open, including both banks together, which must be represented in the agreed verification. |
| 7. Check performance in use | Suggested follow-ups: after initial use, around one month, and across a seasonal humidity change. Check grip comfort, field gaps/cupping, drawer alignment, loosened connections and serviceability. | Dated observations with environment/use context. Initial fit establishes only initial fit; long-term outcomes remain open until observed. |

The shop plan must establish the actual machining and finishing sequence. There is not enough verified tooling, hardware or test information to prescribe a production cut sequence now.

For the confirmed makerspace route, prepare a one-page shop capability and access record before committing to a material/process route. Confirm cutting and handling capacity for the long panels, a compatible press/clamping method for the laminated and veneered faces, thicknessing capacity for the selected blanks, and CNC or alternative tooling capable of preserving the Prism facets. Record required inductions, permitted processes/finishes, booking rules, storage and drying space, transport arrangements and any assistance needed for large parts. Membership alone does not establish these capabilities.

Plan work in sessions: material qualification and coupons; prototypes; repeatable panel/part batches; dry assembly; finishing; final assembly and installation. Keep a setup sheet and labeled jig/coupon for each repeat operation so another session can reproduce the setup. Check a first part after resetting equipment. Track booked machine time, setup time, hands-on work, cure/drying and elapsed waiting separately. Include inductions, membership periods, machine charges and travel in the project costs. Use the initial sessions to estimate later sessions; do not promise a completion date before checking actual access and throughput.

Three early issues deserve priority:

1. **Hardware controls geometry.** The researched Accuride 3641/3642 candidate requires 0.89 in side space and has a 2.09 in slide height, while R26 D-109 reserves 0.5 in and approximately 1.7717 in. Manufacturer data was reopened on September 14. This candidate requires interface reconciliation; finding a matching nominal length and interlock function does not make it compatible. See [manufacturer data](https://www.accuride.com/media/amasty/amfile/attach/79d0fecd1abb8c08de983bf11a72538e.pdf) and [R26 interface drawings source](../../../rob_closet/round26_prism_drawing_clarity/cad/drawer_pages.py).
2. **Finished thickness controls joinery.** Two nominal 18 mm layers total 36 mm before adhesive/facings; the structural target is 38.1 mm. Record the measured completed layup and its variation before locking machining dimensions. Do not interpret decimal display precision as a machining tolerance.
3. **Area does not establish procurement quantity.** The local quantity audit identifies incomplete whole-case oak coverage and explains why two 24 in-wide blanks leave no saw kerf on a nominal 48 in sheet. Obtain actual layouts incorporating grain, trim, defects, samples and usable remnants. Its corrected allowances are not a released cut list.

## What to record

Every substantive record needs an ID, date, project and source revision, affected part/assembly or operation, author/observer, evidence type and links to supporting files. Preserve original units and declared conversions. Add measurements only when actually taken; an unknown value is not zero.

Keep these evidence types distinct: design assumption; model-derived measurement; manufacturer specification; supplier quote; human-reported observation; measured physical result; simulated result. They support different conclusions. Verification status is separate from evidence type.

| Record family | Useful content | What later projects can learn |
| --- | --- | --- |
| Requirements and decisions | Intended use, loads, site constraints, selected/rejected alternatives, decision reason, approver and affected revisions | Which questions must be answered early; preference-specific design rules; tradeoffs that avoided later rework |
| Material lots | Exact product/species/grade, supplier and receipt, actual thickness/flatness, board dimensions, grain orientation, defects, moisture reading and method | Stock qualification, realistic material allowances, fit variation and movement context |
| Parts and interfaces | Stable instance ID, drawing/detail, nominal and measured size, tolerance, mating part, measurement datum and instrument | Dimensional stackups, machining compensation, correct unit conversion and repeatability |
| Hardware | Exact order code, handing, quantity, included accessories, current data sheet, space/travel, machining and compatibility checks | Search and selection criteria; reusable verified interface records with revision limits |
| Operations | Operator/experience, machine and tool, fixture/workholding, setup, relevant cutting or press settings, finish/adhesive procedure, environment and batch size | Recipes conditional on the actual process; which steps need skilled human judgment |
| Time and cost | Estimate recorded before work, actual setup/run/handwork/rework time, waiting/cure and calendar lead time separately; quoted/invoiced costs, tax, delivery and shop fees | Better estimates for comparable tasks; separation of one-time development from repeat production |
| Yield | Stock assigned, accepted parts, rejected parts, remakes, consumed material and labeled usable leftovers | Real nesting/milling/appearance losses and whether remnants can serve another job |
| Inspection and failures | Criterion and threshold agreed beforehand, measured result, sample count, failure mode, suspected cause, correction and retest | Effective checks, limits of designs/processes and repair procedures; unresolved causal uncertainty stays visible |
| Comprehension and preference | Exact confusing sheet/detail, what the builder thought it meant, clarification needed; accepted/rejected appearance sample and reason | More understandable drawings and user-specific appearance preferences |
| Installation and use | Actual modifications, access problems, anchorage/as-built reference, loaded behavior, maintenance, humidity and later dimensional changes | Installation allowances, service access and durability under recorded use |

For walnut movement, capture field dimensions, grain orientation, retention details, gap measurements, moisture content and room conditions together. The [USDA Wood Handbook, chapter 13](https://research.fs.usda.gov/treesearch/download/62261.pdf) provides dimensional-change estimates tied to moisture change and grain direction; a room humidity reading or an attractive render alone does not validate a clearance. The project's [existing derivation](../../../rob_closet/round25_prism_design_intent/review/WALNUT_MOVEMENT_REFERENCE.md) is explicitly illustrative, not a measured result.

Record routine successes as well as failures. Otherwise the dataset cannot distinguish a rare failure from an unreliable process. Log trial count and common material/setup, since five parts from one batch are not five independent projects.

## Keep recording manageable

At the start of a shop session, identify the drawing revision and the question the work will answer. State the predicted result and acceptance criterion before seeing the outcome. At the end, record actual time/materials, attach a few labeled photos and capture deviations immediately. Reserve detailed measurements for critical interfaces, first parts, experiments and defects.

A phone photo or voice note is a useful input. FabSync can draft a structured observation from it; the builder should confirm quantities, units and meaning. Photographs should include an identifiable part, orientation and scale where measurement context matters. Video is especially useful for assembly and service motions.

Copy this block for one operation or trial. Blank fields mean not yet recorded:

```text
Record ID / date / observer:
Build revision / drawing-detail / part instance IDs:
Question or requirement:
Prediction / target / acceptance criterion and who agreed it:
Evidence type:
Material lot / actual dimensions / moisture or environment if relevant:
Machine / tool / setup / procedure version / operator:
Actual measurements / units / datum / instrument / sample count:
Result: pass | fail | inconclusive | not tested
Planned and actual setup / run / handwork / rework / waiting time:
Material assigned / accepted parts / scrap / usable offcuts / actual cost:
Observed issue and evidence links:
Suspected cause, distinguished from confirmed cause:
Change made / affected revision / approval if needed:
Retest record and result:
Candidate lesson / applicability / next verification:
```

Preserve the original observation when correcting a transcription or interpretation; append a correction referencing its ID. Preserve the rejected version and failed sample alongside the eventual success. Keep private site/customer details in the project evidence; generalized lessons need only the relevant conditions.

## How observations become reusable knowledge

Use three connected stores:

1. **Project evidence:** immutable released snapshots, append-only observations, receipts, measurements, photos, test results and as-built files. Preserve originals and hashes for issued digital artifacts. Keep one authoritative closet design archive, whether in its existing location or relocated into the FabSync project as discussed below; avoid competing editable masters.
2. **Reviewed lessons:** compact records stating the rule or procedure, when it applies, exclusions, evidence references, reviewer/date, confidence and unresolved limits. Distinguish general workflow guidance, a machine/material-specific recipe and a particular user's preference. Store prices and availability as dated project facts, not permanent fabrication rules.
3. **Reusable behavior and checks:** update the relevant planning checklist, hardware selection rule, parameterized procedure or regression case. A lesson is operational only when an applicable later project retrieves it and changes a decision or performs a check because of it.

The loop is **predict → perform → observe → explain → verify → record a scoped lesson → retrieve it on a later job → check the new outcome**. Agreement between repeated AI reviews is not independent physical confirmation.

Suggested lesson fields:

```text
Lesson ID / version / status: candidate | reviewed | superseded
Type: workflow | material/process | hardware/interface | preference
Trigger and applies-to conditions:
Guidance or recipe:
Exceptions / known limits / required revalidation:
Evidence record IDs and source revisions:
Supporting and contradicting results / sample counts:
Reviewer / reviewed date / review trigger:
Checklist, procedure or regression case changed:
Later projects that used it and their outcomes:
```

One successful coupon supports a limited observation, not a universal clearance. Repeated coupons help establish variation within that setup; another material lot, tool, operator or project tests transfer. Record uncertainty and counterexamples rather than promoting every success into a global default.

## What FabSync needs

The current code already provides project logs, run artifacts, design feedback, human-help exchanges and structured simulated shop records. However:

- [start_thread](../../src/fab_sync/app_server.py) explicitly appends `knowledge/timing.md`; `knowledge/fabrication.md` is a repository reference and there is no general knowledge retrieval mechanism. Merely saving another Markdown file does not guarantee that later stages read it.
- [ShopkeeperService](../../src/fab_sync/services/shopkeeper.py) is a fixture adapter with `execution_mode: simulated`, `external_effect: false`, and null physical measurements. Its success records cannot document this physical build.
- [CostService](../../src/fab_sync/services/cost.py) totals supplied numbers; [ScheduleService](../../src/fab_sync/services/schedule.py) computes dependencies from supplied durations. Neither learns estimates from past work.
- [Timing guidance](../../knowledge/timing.md) currently defers timing learning. A future real-evidence workflow should explicitly revise that policy for human-recorded physical work while retaining the exclusion of simulated durations. No policy was changed by this plan.

Start with files and manual review. A proposed future layout is:

```text
projects/rob-closet/
  BUILD_AND_LEARNING_PLAN.md     # this document
  build/source-register.json    # references and released revisions
  build/observations.jsonl      # physical/digital observations, typed explicitly
  build/evidence/               # photos, measurements, test records, receipts
  build/as-built/               # final changes and acceptance evidence
  build/retrospective.md        # lessons proposed for review
knowledge/lessons/              # reviewed, scoped reusable records
tests/fixtures/learning/        # selected reproducible regression cases
```

The tree above describes the proposed physical-capture workflow. A documentary memory and lesson
seed has since been populated under `knowledge/` and this project's `learning/` folder; see the
populated-seed section below. No physical event or completed build record was created by that extraction.

The first useful software increment is an evidence-recording/import interface for human shop results, separate from the simulated adapter, plus a small lesson index and stage-aware loader. Load relevant reviewed lessons into planning/execution/review and save which lesson versions were used. Keep physical completion pending until the required human evidence arrives; reopening a run must not repeat a completed physical action.

Initial retrieval can match material, process, joint, hardware and task tags. A vector database or model training is unnecessary to begin. When adding the mechanism, meaningful checks include rejecting simulated evidence as physical completion, preserving measurement units/source, excluding superseded lessons and retrieving the applicable lesson in a held-out task. These are proposed checks, not tests run in this assessment.

## Lessons available now and questions the build can answer

| Topic | Available evidence now | Additional physical learning |
| --- | --- | --- |
| Drawing comprehension | R25 passed broad drawing review but the user still could not identify parts, dimension endpoints and section context. R26 records the corrections. | Have a fresh builder explain the detail and assembly action without coaching; record remaining questions and errors. |
| Procurement completeness | The quantity audit exposes omitted facing coverage, stock-layout constraints and conditional substitutions. | Compare released BOM and estimate with receipts, consumption, waste and remakes. |
| Hardware compatibility | Candidate slide geometry conflicts with the current interface; nominal length/function is insufficient. | Validate the selected products on the actual drawer/interlock setup, including adjustment and service access. |
| Material/process calibration | Nominal and finished panel thickness differ; fits and tooling remain provisional. | Measure layup variation, coupon fits, edge quality and repeatability on the actual equipment. |
| Walnut fronts | Controlled Prism appearance and an illustrative movement derivation exist. | Find a repeatable machining/finishing/retention method; assess comfort, movement, cupping and attachment over time. |
| Assembly and durability | Digital interfaces and intended service paths are documented. | Measure assembly effort, tool access, repeated disassembly, loaded performance and installation corrections. |
| FabSync orchestration | Rich digital records exist, but physical capture/retrieval is missing. | Identify the right human questions, evidence needed at each gate and useful resume behavior across real shop sessions. |

Also preserve a small regression set from the design history: a confusing original detail, the user's exact feedback and target, the corrected detail and a specific comprehension task. This tests whether future output avoids the same error. R25's README also says editing `design.json` does not automatically reshape its saved model seed; future automation must verify changed geometry in exported artifacts, not infer success from a configuration edit.

Judge the pilot on an accepted installed closet, traceable real costs and elapsed work, resolved critical interfaces, and a small set of evidence-backed lessons that a later project actually uses. Do not optimize for the number of notes collected. The first practical milestone is a confirmed build basis and a fully specified prototype package addressing hardware, finished layups, joint fit and the two front sizes.

## Follow-up discussion: project organization and the learning workflow

This section summarizes the user's six follow-up questions and the proposed answers. These are workflow recommendations; documenting them does not move the archive or implement new FabSync behavior.

**1. Does moving the entire `rob_closet` folder into `fab_sync/projects/` make sense, and does FabSync need all its information?**

Yes, a single project home is sensible. Use `projects/rob-closet/` to match the CLI's current naming convention and consolidate with this plan. Preserve the historical round folders and existing `build_learning/` kit, identify the current design/build state in the project entry point, and repair references that assume the closet and FabSync are sibling directories.

The archive measured approximately 2.7 GB during the discussion. Preserve useful originals, including rejected designs and corrections, while distinguishing three responsibilities: preservation keeps evidence available; retrieval finds relevant evidence; an agent's working context contains the selected material needed for its current task. The entire archive need not be loaded into every conversation. Use version control for small source files, manifests and knowledge records, with backed-up artifact storage and stable references for large media. Relocation improves organization; interpretation and subsequent reuse produce learning.

**2. How much should humans use templates? Who separates project facts from reusable knowledge, and who records expectations?**

Accept messy inputs: photos, invoices, search references, machine files, voice notes and informal observations. Templates should prompt useful capture without requiring a comprehensive form for every event. A minimum prompt is: what were you working on, what did you do or change, what happened, approximately when, and which files belong to it? Use fuller records for trials, critical interfaces, first setups and failures.

| Moment | Human builder | Proposed FabSync responsibility |
| --- | --- | --- |
| Before work | Confirm the actual setup, intended action and constraints | Draft the work record, predictions and observation questions |
| During work | Capture measurements, changes, surprises and decisions | Treat unrecorded activity as unknown |
| After work | Check the reconstructed account and resolve material ambiguities | Extract fields, connect evidence, flag gaps and draft structured observations |
| Learning review | Contribute experience and challenge interpretations | Compare expectations with outcomes and propose scoped lessons |

The orchestrator should draft expectations, with human confirmation or amendment before work. Preserve the original prediction and the human revision, including authorship, time and reasons. Distinguish prediction (what is expected), acceptance criterion (what is acceptable) and observation (what happened). If a prior prediction is missing, leave it missing; identify any later recollection as retrospective.

Separate structured observations from reviewed lessons through an explicit joint review step. Applicability is broader than a project-specific/universal split: a lesson may concern one part, a machine/fixture, a material/process, a person's preference or a general planning principle. Evidence remains in its project; reusable lessons reference that evidence and state their scope.

**3. How should humans record sequencing and timing when FabSync does not observe the work live?**

Maintain an event timeline using operation IDs and meaningful transitions: started, paused, resumed, completed, failed, inspected and changed. Record when an event happened separately from when it was entered. File creation or upload time does not establish fabrication time. Link events to parts, setup versions, evidence and decisions, including which observation prompted a change or retest.

Record why operations followed or waited for one another. Actual sequence is not automatically a necessary dependency: work may be ordered by technical requirements, machine availability, convenience or preference. Distinguish those reasons.

Separate active labor and people count, machine occupancy, setup/cleanup, curing/drying, booking/queue delays, transport, inspection, experimentation and rework. Preserve overlaps rather than adding every duration into total elapsed time. Record routine work at batch level with quantities. Use approximate times or ranges when necessary, label retrospective estimates and leave missing intervals unknown.

The existing [observation template](../../../rob_closet/build_learning/templates/observation.json) already separates observation/recording times and several duration categories. Proposed additions are explicit event records, dependency reasons, timing uncertainty and resource overlaps.

**4. Should a human and an agent hold a “core learning session” to study successes and failures together?**

Yes. Make this an explicit step after a meaningful trial, failure, batch or milestone, while parts and memories remain available. The agent prepares an evidence packet containing the original expectations, actual sequence, conditions, measurements, decisions and open questions. The joint session then:

1. Reconstructs what happened and identifies uncertainty.
2. Compares outcomes with expectations.
3. Examines possible explanations and alternatives.
4. Defines the conditions under which a lesson might transfer.
5. Identifies a concrete change to a drawing, recipe, checklist, estimate or experiment.
6. Checks that both participants can explain when to apply the lesson and when to question it.

Study successful outcomes as well as failures. Preserve unresolved disagreement and distinguish observed facts from causal explanations. Consensus alone does not prove a cause; the session may produce a candidate lesson and a comparison trial instead of a settled conclusion.

Save the lesson, evidence references, scope, limitations and future action. Human learning can occur through the discussion; future AI work also requires durable storage and retrieval of its results. Participation by one agent does not ensure a later agent receives the lesson.

For now, attach repeated evidence to an existing lesson and record whether it supports, narrows or contradicts the claim. Distinguish another trial under the same setup from an independent application. Multiple summaries of one event still represent one event; a more elaborate consolidation policy can wait.

**5. How detailed should the fabrication conditions be?**

Conditions are essential to evaluating and reusing a lesson. Record them in versioned setup records that operations reference, rather than rewriting them for every observation. A change to stock, tooling, workholding or other relevant conditions creates a new version; earlier operations retain their original setup reference.

Depending on the question, capture material product/lot, actual dimensions, grain and moisture; machine, cutter condition, fixture, datum and calibration; CAD/CAM revision and the actual machine file executed, including manual edits; adhesive, finish, preparation and cure state; operator experience and assistance; environment and intended use. Choose detail according to the lesson being investigated.

Distinguish conditions merely observed in the evidence from conditions believed necessary for the lesson to apply. If a future project lacks a critical condition, surface that uncertainty and request verification before treating the lesson as an established recipe.

**6. How should FabSync assess a lesson's quality and usefulness?**

Start with an explained quality profile. Reliability and usefulness are distinct: limited evidence can concern an expensive failure, while a strongly supported lesson can be irrelevant to a particular task.

| Dimension | Assessment question |
| --- | --- |
| Evidence reliability | Are observations direct, traceable and measured appropriately? |
| Condition clarity | Can another builder recognize or reproduce the setup? |
| Explanatory strength | Is the claimed cause supported, or only an association? |
| Repeatability | What happened across repeated trials, including failures? |
| Transfer evidence | Has the lesson held across another batch, operator, machine or project? |
| Actionability | Does it specify something to do or check? |
| Demonstrated benefit | Has applying it improved quality, effort, cost or decisions? |

Each assessment should cite its basis. “Repeated within one setup; transfer untested” communicates more than an unexplained numerical score. Update assessments as evidence accumulates: lessons can become better supported, narrower, contradicted or obsolete. Retrieval should consider both evidence quality and relevance to the current task.

The proposed first implementation priorities are a forgiving evidence inbox, an editable timeline with correction history, versioned setup records and a recorded core learning session. Quality assessment and retrieval should grow from the real evidence those steps produce.

## Populated memories and documentary lessons

The initial extraction contains [8 project memories](../../knowledge/memories/rob-closet.json)
and [16 conditional lessons](../../knowledge/lessons/rob-closet.md), supported by
[10 documentary cases](learning/cases.json) and [25 registered sources](learning/sources.json).
Selected evidence is preserved locally with hashes; the original closet archive remains authoritative
for design work. The [project entry point](PROJECT.md) identifies the current basis and open work.

The lessons cover drawing comprehension and annotations, coordinated sections, evidence/release
boundaries, source revisions, saved geometry, finished thickness, stock layouts, facing coverage,
procurement allowances, hardware selection, unit conversion, early visual review, assembly states,
handoff responsibilities and quotation uncertainty. Each record includes conditions, limitations,
provenance, a quality profile and a future behavior check. Early visual review remains an explicitly
provisional workflow heuristic; the other entries are document-reviewed planning/review guidance.

The [core learning session packet](learning/CORE_SESSION_PREPARATION.md) is prepared, not held.
All human lesson reviews remain pending. The [6-question backlog](learning/physical-and-transfer-backlog.json)
keeps physical calibration, movement, hardware performance, capacity, actual effort/yield and
fresh-reader/transfer evidence open. The [16 evaluation scenarios](../../knowledge/evaluations/rob-closet.json)
are specified but have not been run against future FabSync work.

The [knowledge index](../../knowledge/README.md) provides entry points for future file-based reuse.
The [related-library map](../../knowledge/related-libraries.json) identifies overlap with the
closet-local knowledge library discovered during extraction. Shared claims retain that library's
canonical record; the detailed FabSync views do not count as independent supporting evidence.
Automatic runtime retrieval and real-work collection remain unimplemented. The extraction does
not convert historical designs, estimates, simulated outcomes or illustrative calculations into
physical results, and it does not claim a completed human-agent learning session.
