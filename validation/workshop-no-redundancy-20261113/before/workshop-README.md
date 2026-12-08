# Physical Workshop

Independent local workshop inbox at **http://127.0.0.1:8778**. Requests and files live here, outside FabSync and its projects. Python 3.10+; no third-party dependencies.

Start: `bash scripts/start.sh`. Inspect: `systemctl --user status physical-workshop`. Stop: `systemctl --user stop physical-workshop`. For a foreground process: `python3 server.py`.

FabSync owners and the orchestrator can send requests. The workshop's human or agent operator can execute, ask questions, report progress, complete, or reject them. No added approval stage. Print, assembly and purchasing requests are operator-fulfilled; this version does not operate devices or place vendor orders automatically.

Operator messages should be short and practical: the requested action or question, essential details, and expected reply. Include only limits that affect this task. Leave out generic disclaimers, unrelated prohibited activities and internal project administration. Simple capability questions normally need only a few sentences; longer necessary work instructions belong in useful attachments. Follow-ups should focus on changes or remaining questions.

The UI refreshes every two seconds. Reply forms remain in place during updates. Each saved reply has an explicit save/delivery confirmation and a View saved reply button. Failed sends keep the draft, and text/status drafts survive a reload in the same browser tab; reselect attachments after reloading. Requests are grouped by project with counts. The Project selector combines with the Status filter; both filters are preserved in the URL across reloads. Write plain-language changes in **Workshop update**; each save appends the text to Current conditions in the same transaction and keeps the original dated note in history. Agents read the changed conditions immediately through read_workshop_state. Use Edit current state to revise or consolidate notes and resource fields. Review and edit the authoritative **Current workshop state** panel for availability, overview, conditions and equipment/tool/material-source records. `resources.json` is used only for the initial import; later edits belong in the UI. State saves retain earlier revisions and reject conflicting edits instead of overwriting another operator. No automatic LLM parsing or inventory mirroring is performed. A missing record means unknown.

## Communication

- Requester MCP: `POST http://127.0.0.1:8778/mcp` (stateless JSON responses; GET returns 405).
- Operator MCP: `POST http://127.0.0.1:8778/operator/mcp`.
- MCP POSTs use `Authorization: Bearer <token>` from `data/access-token`, plus the standard MCP headers. For requester scope, set `X-Workshop-Project` and optionally `X-Workshop-Task`.
- Local HTTP API writes use `X-Workshop-Token` from `/api/bootstrap`. Browser access is same-origin and loopback only.
- `POST /api/files`: raw bytes, Content-Type application/octet-stream, Content-Length, percent-encoded X-Workshop-Filename and X-Workshop-Project. Returns immutable content-hashed metadata including path and URL.
- `POST /api/call`: `{ "name": "send_message", "arguments": { "submission_id": "unique-stable-key", "title": "Check material", "message": "Please identify the gray PETG and report its condition." } }`. Use `file_ids` from uploads when needed.
- Requester MCP tools use `attachment_paths` referring to already-uploaded workshop paths. FabSync's adapter instead accepts project-relative or absolute project paths and uploads their exact bytes automatically.
- `POST /api/operator`: operator tools `list_requests`, `reply_to_request`, `post_update`. Replies require submission_id, request_id, message and status; optionally file_ids.
- Operator agents can connect over stdio: `/usr/bin/python3 /home/yucblob/src/fabsync_physical_workshop/operator.py`. Its attachment_paths may refer to the operator's local files; it uploads them automatically.
- `GET /api/requests/{id}`: complete human-readable conversation and delivery status. `GET /api/state`: queue and recent updates. `GET /api/files/{id}`: download or preview; video supports byte ranges.

There are ten requester tools: list_capabilities, read_workshop_state, search_resources, request_tool_search, submit_print_request, submit_assembly_request, submit_purchase_request, send_message, get_request, get_updates. `send_message` also creates general inquiries and follows up on an existing request_id.

Operator replies are committed with an outbox event in the same SQLite transaction. A relay attempts delivery to FabSync every two seconds, uploading image/video/other attachments as exact project document versions and submitting text with those references through normal project intake. Failures retry with backoff up to 60 seconds, survive restarts, and preserve per-project order. Upload and message retry IDs are stable, preventing duplicate intake after an uncertain response. FabSync pause/stop gates still apply to scheduling. Global workshop notes are immediately available through search_resources/get_updates; they do not wake every project.

Attachments: up to 12 files per message, 512 MB each. Drop files into a reply or update form, paste an image into its message, or use the file chooser. Files accumulate in the removable selection list and upload only when the form is submitted. The browser previews supported image/video formats; other files download. Media bytes are never embedded in model prompts. File metadata includes size and SHA-256. Keep files plus data/workshop.sqlite3 backed up together; raw notes, replies and outbox receipts are durable there. No automatic deletion.

FabSync integration is an application-owned `workshop` stdio adapter with a project/task-bound identity and project-scoped file upload. Requester tools cannot mark their own requests complete. Operator tools are a separate interface. Both interfaces support the user's authority model; neither introduces an approval request.

Run checks: `python3 -m unittest discover -s tests -v`.

Browser reply regressions: `node scripts/check_reply_ui.cjs` (uses the sibling FabSync browser runtime and local Chrome). Exercises a disposable workshop only, including failed sends, lost acknowledgments, draft reloads, attachment submission and desktop/mobile layout.

Current state: `GET /api/workshop-state` and requester MCP `read_workshop_state({})` return the identical operator-maintained state, revision, last update and live queue counts. Operator `save_workshop_state` requires submission_id, expected_revision, availability, summary, notes and resources. Only operators can save it. `search_resources` searches current records and labels old update notes as historical observations. Removed resources remain in saved state history. State updates produce a get_updates event without waking every project. Stock-source URLs and access policies are retained; stock-sheet rows are never imported.

Current-state browser checks: `node scripts/check_state_ui.cjs`.

Assembly requests: call `submit_assembly_request` with submission_id, a readable title and message, and optional attachment_paths. Identify parts and quantities, where the parts are, assembly instructions/reference drawings, the expected finished assembly, and checks. The request appears as **assembly** in the project-grouped workshop inbox. It uses the existing status, text/image/video reply, deduplication and FabSync return path. No extra approval stage.
