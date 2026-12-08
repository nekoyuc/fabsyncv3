---
name: explore-design-options
description: Orchestrate broad visual design exploration from a requirements brief by producing 20 distinct ideas with 20 separate workers, then assigning three additional independent workers to create a rendered design set for every idea. Use for product, industrial, spatial, graphic, UI, packaging, furniture, electronics, or other design requests that ask to brainstorm, explore, visualize, compare, or render multiple concepts. Require 60 accepted sets with at least one realistic raster image created through native image generation in each set; SVG, vector, code-drawn, or rasterized-vector substitutes never count. Actively manage novelty and visual quality, and archive every temporary Codex task after capturing its work.
---

# Explore Design Options

Run a managed two-stage exploration: 20 independently brainstormed ideas, followed by three independently rendered sets for every idea. Act as the coordinator, editor, and quality owner throughout; do not substitute parent-task work for the required independent workers.

Within this skill, a **2D rendering** means a realistic full-resolution raster image created by a native image-generation model. It does not mean an SVG, vector illustration, presentation board, diagram, code-drawn image, screenshot, or rasterized version of any of those.

## Enforce the execution contract

- Produce 20 accepted design ideas from 20 fresh concept workers, with exactly one idea assigned to each worker.
- After all 20 ideas pass review, produce three accepted rendering sets per idea from 60 additional fresh rendering workers.
- Use at least 80 distinct primary workers in total. Do not count the parent coordinator as one of them. Never reuse a concept worker as a rendering worker, assign multiple ideas to one worker, ask one worker to create multiple required rendering sets, or count several images from one worker as several independent sets.
- Count accepted outputs, not dispatched assignments. Replace an irrecoverably failed worker without reducing the required 20 ideas or 60 rendering sets; log replacements separately.
- Require every rendering worker's set to contain at least one newly generated realistic raster image in PNG, JPEG, or WebP format. Supporting prose, prompts, SVGs, diagrams, specifications, or vector-to-raster exports never replace that image.
- Queue workers in waves when concurrency is limited. Keep launching fresh workers as slots open until both queues are complete; never shrink or merge assignments to fit the current slot count.
- Treat the run as incomplete until all 20 ideas and all 60 rendering sets pass their gates, unless the user explicitly changes the requested scope.

For an execution request, perform the workflow rather than returning only a plan. If worker creation or native image generation is unavailable, report the exact blocker and preserve the remaining queue instead of completing the work in the parent task. Never fall back to SVG, HTML/CSS, canvas, plotting, programmatic drawing, CAD screenshots, or other synthetic substitutes.

## Choose and isolate workers

Use a **worker** to mean either a fresh internal subagent or a newly created Codex task/thread.

- Prefer internal subagents for orchestration. Create separate Codex tasks only when the user explicitly asks for or authorizes new tasks/threads.
- Give every assignment a fresh worker identity and isolated conversation. Do not continue an unrelated worker or send a second primary assignment to a completed worker.
- Instruct every worker to complete its own assignment without delegating it. Keep spawning and supervision under the parent coordinator.
- Treat a unique subagent task identity or a unique `(hostId, threadId)` pair as the worker identity.
- Keep concept workers blind to other concept outputs during initial ideation. Keep the three rendering workers for an idea blind to one another's outputs until their sets are accepted.
- Give workers unique output directories so concurrent work cannot overwrite artifacts.
- Keep the run manifest under parent control. Workers may write only within their assigned directories and must not edit the shared manifest.

Codex task creation is asynchronous. If creation returns only a `clientThreadId`, wait for setup to resolve the real `threadId`; never pass a `clientThreadId` to task waiting, messaging, or archival tools.

## Capture and freeze the requirements

1. Read the user's requirements and inspect every supplied visual or technical reference.
2. Capture the intended user, problem, setting, functions, dimensions, constraints, aesthetic cues, materials or processes, budget or complexity targets, safety needs, and desired deliverables.
3. Ask only questions whose answers would materially alter the exploration. Otherwise state provisional assumptions and continue.
4. Freeze a shared brief and evaluation rubric that every worker receives. Separate non-negotiable requirements from preferences and creative freedom.
5. Create a durable run manifest in the output root. Track each assignment's stage, idea ID, worker identity, status, artifact paths, review result, follow-ups, replacement lineage, and archival state. For Codex tasks, also record the exact `threadId` and `hostId` immediately.

Use stable IDs and separate paths such as `idea-01/concept/`, `idea-01/render-a/`, `idea-01/render-b/`, and `idea-01/render-c/`.

## Stage 1 — commission 20 independent ideas

1. Define 20 distinct exploration lanes without solving the ideas in the parent task. Spread the search across meaningful dimensions such as architecture, mechanism, interaction, user scenario, material system, manufacturing method, form language, spatial strategy, repair model, or technical ambition.
2. Launch one fresh concept worker for each lane. Give it the shared brief, rubric, assigned lane, output path, and required concept-packet format.
   Instruct it to solve only that concept in one bounded workstream, obey the user's capability restrictions, and avoid unrelated research, new workstreams, rendering-worker creation, or delegation.
3. Require each concept packet to contain:
   - A memorable name and one-sentence thesis.
   - The intended experience and use scenario.
   - The underlying form, layout, system, or mechanism.
   - The features that satisfy the brief and the feature that makes the idea genuinely different.
   - Likely materials, components, fabrication or implementation approach, and scale assumptions when relevant.
   - Feasibility, safety, accessibility, maintenance, and failure risks appropriate to the domain.
   - The most valuable supporting artifacts for the rendering phase.
   - A precise visual brief that another worker can render without reading the concept thread.
   - Open questions and assumptions, without pretending unresolved engineering is proven.
4. Monitor the queue until every concept worker returns. Capture each response and durable concept packet in the manifest.
5. Review the complete field of 20 for requirement fit, coherence, feasibility, originality, and material difference. Reject cosmetic variants, generic restatements, and ideas whose novelty is only color or styling.
6. Send focused revision requests to the same owning worker when a packet is weak or overlaps another. Give only the collision or quality feedback needed; do not have another worker rewrite its idea.
7. Freeze 20 accepted, non-duplicative concept packets before starting Stage 2. Do not merge ideas or advance with fewer than 20.
8. Extract a short atomic-invariant checklist from each frozen packet for rendering QA. Include exact counts, proportions, orientations, connections, access, load paths, state changes, wiring, required and forbidden forms, or other defining facts relevant to that idea.

Concept-stage sketches are optional and do not count toward the 60 required rendering sets.

## Stage 2 — commission three rendered sets per idea

For each frozen idea, launch three fresh rendering workers labeled A, B, and C. Launch 60 rendering workers in total, scheduled in waves as capacity permits.

Give each worker the same shared brief, the assigned frozen concept packet, a unique output directory, and the rendering-set requirements. Do not show it the sibling workers' outputs. Encourage a distinct but faithful interpretation; useful default lenses are:

- **A — Realistic studio hero:** show the concept as a premium, physically believable product or design in a controlled studio scene.
- **B — Realistic in-context use:** show the concept operating at human scale in its intended environment with convincing materials and lighting.
- **C — Realistic alternate state:** show another angle, configuration, detail, assembly state, or lighting condition that reveals how the concept works.

Require every worker to return a self-contained set containing:

- At least one newly generated realistic raster rendering saved at full resolution as PNG, JPEG, or WebP, with its absolute path. A text description, generation prompt, SVG, rasterized SVG, or screenshot is not a rendering.
- A short statement of the interpretation and how it remains faithful to the frozen idea.
- An artifact manifest listing every generated file, the native image-generation capability used for each required rendering, and any known limitations.

For every required rendering, record the final generation prompt, original generated-output path, copied workspace path, actual MIME/format, pixel dimensions, worker identity, and the assertions `native_raster_generation: true` and `derived_from_vector_or_code: false`.

Ask the worker to include whichever supporting artifacts materially improve that idea. Examples include additional realistic views, an exploded view, orthographic or detail views, a component or bill-of-materials list, an electrical schematic or wiring diagram, dimensions, material and finish notes, assembly logic, interaction flows, manufacturing notes, and safety considerations. Optional technical diagrams may be vector files when appropriate, but they never count as the required realistic rendering.

Use the available built-in ImageGen or equivalent native image-generation capability directly to create the required visuals. For each worker's initial generation, use the frozen text brief and permitted user references but no sibling rendering. Save or copy the selected full-resolution generated image into the worker's assigned directory without redrawing it. A correction may reference only that worker's own preceding generated image.

Prompt for a photorealistic or premium realistic design visualization appropriate to the domain: physically plausible geometry, materials, texture, translucency, reflections, shadows, lighting, perspective, scale, and environmental context. Make the design dominate the frame. Unless the user explicitly requests a presentation board, exclude titles, captions, dimensions, arrows, callouts, legends, watermarks, pseudo-text, UI framing, and multi-panel collage layouts.

Preserve unique filenames and never let one worker overwrite another's set. If the native image-generation call fails, retry or report the rendering assignment blocked; do not author an SVG or code-based image instead.

## Manage for quality, creativity, and innovation

Actively supervise instead of accepting the first returned output.

- Keep available worker slots productively filled while retaining control of the manifest and review queue.
- Use event-based waits and focused follow-ups. When supervising Codex tasks with `wait_threads`, use batches of no more than eight targets and preserve each task's latest cursor. A worker that is still making meaningful progress is not failed merely because another worker finished sooner.
- Review every concept packet and visually inspect every required rendering at full resolution. Verify each file's existence, nonzero size, raster encoding, pixel dimensions, unique destination, native-generation provenance, visual content, and agreement with the brief; never trust its extension or the worker's self-report alone. A PNG produced by rasterizing an SVG remains invalid.
- Confirm from the available worker trace that the required image came from a native image-generation call. Treat missing or contradictory provenance, code-native artwork, screenshots, and format conversions as a failed gate regardless of filename.
- Reject flat vector-like art, infographics, presentation boards, CAD-line views, cartoons, bland or derivative scenes, near-duplicates, incoherent or unsafe geometry, and visibly broken work. Require realistic depth, perspective, material response, light and shadow, environmental integration, and scale. Check the atomic invariants plus counts, orientation, load path, access, joints, wiring, composition, and generation artifacts as applicable.
- Push workers with specific critique: identify what is generic, unclear, infeasible, or insufficiently innovative and require a targeted revision. Preserve the same worker for corrections to its assignment when possible.
- Spawn a fresh replacement only when the original worker is irrecoverably failed or blocked. Record both workers and archive any Codex task that is no longer needed.
- Preserve independence through generation, then compare the three sets for an idea. Do not let a later worker imitate an earlier result. A correction worker may reference only its own prior output, never a sibling set.
- Treat optional technical content as decision support, not proof. Flag unverified dimensions, costs, performance, electrical safety, or manufacturability claims.
- Provide concise progress updates after meaningful waves, including accepted counts, active work, rework, blockers, and remaining queue.

The parent coordinator owns the final judgment. Auxiliary review workers may help, but they do not replace the coordinator's acceptance check.

Record two independent acceptance flags for every set: `native-raster-provenance` and `realism-visual-QA`. Count the set toward 60 only when both flags pass.

## Archive temporary Codex tasks

Archive app-level Codex tasks created for ideation or rendering; internal subagents without Codex thread IDs require no app archival.

1. Before archiving, capture the task's final response, verify its durable artifacts, and record its result in the parent manifest.
2. Call `set_thread_archived` with `archived: true`, the exact worker `threadId`, and its `hostId` when available. Never omit `threadId`, because omission can archive the parent task.
3. Archive concept tasks after their accepted packets are durable and have been passed into the rendering queue. Archive rendering tasks after their sets pass review and no follow-up remains.
4. Archive successful, failed, blocked, cancelled, abandoned, superseded, and replacement tasks created by the workflow. If an archived task later needs revision, unarchive and resume it, then archive it again after capture.
5. Never archive the current parent task, a pre-existing task, or a task the user explicitly asked to keep open.
6. Before the parent responds, perform a `finally`-style audit of every recorded task. Retry a failed archive call once when safe and report any task ID that remains unarchived.

Track task lifecycle explicitly as `active → terminal → captured → QA-passed or failed → archived`. Never mark or report a task as archived until the explicit archival call succeeds.

## Deliver the complete exploration

Return an organized, decision-ready result containing:

- The frozen brief, assumptions, and evaluation criteria.
- An index of all 20 ideas with their accepted concept packets.
- Three independently produced rendering sets for every idea, with direct artifact links and useful representative images displayed.
- Supporting component lists, electrical diagrams, exploded views, specifications, or other artifacts where they add value.
- A cross-idea comparison covering requirement fit, originality, usefulness, feasibility, risk, and development potential.
- The coordinator's strongest candidates, tradeoffs, and recommended next experiments without hiding the remaining options.
- A completion audit reporting `20/20` accepted ideas, `60/60` accepted rendering sets, at least 60 verified realistic native-generated raster images, replacements or blockers, and the archival status of every created Codex task.

Do not claim completion when any required accepted idea, rendering set, rendering file, or cleanup record is missing.
