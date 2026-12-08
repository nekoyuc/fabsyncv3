# Discussion channel

Discussion is a project-specific space for exploratory conversations with the team. Open **Discussion** in the project navigation, create a topic and send a question. Each topic starts with the orchestrator alone. The orchestrator can invite up to two existing outcome owners when their expertise helps; their replies and the orchestrator's synthesis appear in the same conversation. Participation does not reopen an outcome or resume its execution session.

## Authority and context

Discussion agents have ephemeral contexts, separate from all execution and Guide sessions. They receive the topic's conversation, captured project evidence and their project role. They can also open relevant files in the project directly, identifying those additional reads. They do not inherit a work session's private reasoning/history. Owners and the synthesis use the host's captured evidence for the exchange. A later client question can capture a newer project state; replies show the evidence snapshot time.

Conversation, provisional agreement and draft reports have no project authority. They cannot change goals, requirements, plans, assignments, effort accounts, project control or result acceptance. No Knowledge writes occur. An execution-producing model response is rejected. Available MCP tools cover public URL reading and read-only Knowledge/resources; assignment status, Blender, connectors and native subagents are excluded. Native threads can only write to a disposable scratch directory for reading evidence, such as rendering PDF pages. They never resume execution IDs.

The private library is `state/discussions.sqlite3` in the application directory. It is outside project working files, execution snapshots and Knowledge. Execution instructions explicitly exclude private Discussion records and unsent reports. Images are captured and deduplicated by hash in this private store. Relevant project images and public-reader previews can be viewed alongside replies. Web preview files are imported from the private temporary context before cleanup; they are not placed in an owner's working directory.

Use **Attach documents** in a discussion message to include PDF, DOCX, TXT, Markdown, or CSV files. A message can carry up to four documents totaling 10 MiB. The original bytes stay with the discussion and can be downloaded from the message. Participants can open exact originals from this topic through the current round, including files with missing or partial previews. Bounded text and PDF page previews help them find relevant evidence. Select an exact attachment source in a report to include its original file in the reviewed handoff.

## Independent capacity and usage

Three application-wide agent slots are reserved for Discussion, in addition to the existing project execution slots and Guide's separate slot. Multiple topics can use the pool. A host that requests owners releases its slot while the owners reply; the host's synthesis is then queued. Discussion jobs never acquire a work-owner session lock or consume an execution effort account.

Messages queue in order within a topic. Later client messages do not leak into earlier model turns. Owner consultations within one exchange can run concurrently. Eight pending exchanges per topic bound the queue. Stop reply cancels only that discussion exchange. App restarts interrupt outstanding discussion turns without replaying them; saved conversation and draft versions remain available.

Discussion resources show elapsed agent time and received token telemetry separately. Missing token telemetry and dollar costs remain explicitly unknown. Input excerpts are bounded to 80,000 characters and three captured project images within 4 MiB. Exact earlier conversation is available for selective read-only inspection. Public-reader previews have their own bounded output, and no extra model turn is required to save ordinary conversation or evidence.

## Turning a discussion into instructions

1. **Prepare instruction report** queues a private draft. Generation reads the discussion and its cited evidence, with bounded access to captured earlier messages when needed. External lookups and invitations are unavailable.
2. **Revise draft** opens an explicit editing dialog with optional revision instructions. Instructions such as “include the reasoning from this discussion” revise the actual saved draft; leaving the box blank updates it from the discussion so far. The agent receives the exact base version and returns a complete new private version, preserving unaffected content. **Edit text directly** provides a manual alternative. **Review report** shows the exact version, including selected captured images. Suggestions and tentative ideas do not silently become requirements.
3. **Send this version to team** publishes the reviewed report and selected images or attachments as pinned project documents, then submits the report through ordinary project intake. Only that report and its selected evidence cross the boundary; the private transcript is not sent. The orchestrator chooses execution within the existing delegation.

Report versions are retained and downloadable as readable HTML. Sending validates the reviewed version. Stable document and intake identifiers prevent duplicates after a lost acknowledgment or partial delivery. A pending delivery can be reconciled. A project pause, stop or scope hold still governs when execution starts; sending a report does not resume it.

The delivery receipt means the instructions were saved, not that execution finished. Requested changes and stated preferences convey client intent; suggestions remain advice and open questions remain unresolved discussion. Existing authority checks continue to govern scope changes and external or physical commitments.

## Implementation and verification

Chat is separate from finalization: proposed wording in a conversation remains unsaved. Only the explicit report controls create or edit draft versions. Concurrent edits are checked before a revision starts and again before it saves; a conflicting agent proposal is retained privately without overwriting the current draft. The revision controls use stable request IDs for safe retry after a lost response.

`web/discussion.py` owns private storage, scheduling, model schemas, captured evidence and the explicit report handoff. `static/discussion.js` owns the dedicated UI and polling independently of project version updates. The HTTP routes are project-bound under `/api/projects/{slug}/discussions`:

- Collection create/list and individual read.
- `/{id}/messages`, `/{id}/attachments/{attachment_id}`, `/{id}/cancel`.
- `/{id}/reports/draft`, `/revise`, `/save`, `/send`.
- `/{id}/reports/{version}/html` and captured image reads.

Tests cover unchanged project state during paused discussions, orchestrator-only start, parallel owner participation and synthesis, ordered queues, cancellation, independent slots, rejected actions, exact report versions, stale edits, restart interruption, private image retention and retry-safe delivery. Browser checks cover desktop/mobile, images, editable reports, lost message/send acknowledgments, retained pauses and reloads. Native checks exercise actual host/owner contexts, image interpretation, synthesis, draft generation and public drawing inspection. Receipts are in `validation/discussion-channel/`.
