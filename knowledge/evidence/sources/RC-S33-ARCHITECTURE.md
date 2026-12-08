# FabSync prototype architecture

This overview describes the current working tree, including uncommitted changes, as of
2026-09-12. The implementation is a Python command-line application that turns a fabrication
request into a client-reviewed design, an AI-directed execution sequence, and a fulfillment
report.

FabSync owns the workflow transitions, client interaction, tool availability, and local records.
Codex App Server supplies the AI threads and tool execution. Headless Blender creates actual
model files. Purchasing, slicing, printing, CNC submission, shop work, and shipping currently
return simulated results; inventory operations update a real local JSON file.

```mermaid
flowchart TD
    Client[Human client and reviewer in terminal] <-->|Request, proposals, feedback and tool decisions| CLI[CLI and workflow orchestrator]
    CLI <-->|JSONL over stdio| Codex[Codex App Server]
    Codex <-->|request_human_help and human answer| Help[Client-handled help tool]
    Help <--> CLI
    Codex --> Sandbox[Native shell and file sandbox]
    Host[Host AppArmor profile] -.->|Allows namespace setup| Sandbox
    Sandbox -->|Workspace access| Files[Project files]
    Codex --> Search[Live web search]
    Codex <-->|MCP over stdio| Fab[FabSync MCP server]
    Codex <-->|MCP over stdio| Model[Blender MCP server]
    Fab --> Capabilities[Capability tools and Python services]
    Model --> Modeling[Modeling tool and Python service]
    Modeling --> Blender[Headless Blender subprocess]
    Capabilities <--> Inventory[Shared inventory JSON]
    Capabilities -->|Prototype invoices| Files
    Blender -->|STL and authored review artifacts| Files
    CLI -->|Logs and workflow records| Files
```

The main implementation boundaries are:

| Component | Responsibility |
| --- | --- |
| [cli.py](src/fab_sync/cli.py) | Parses the request and required `--project` name; collects reviews, tool decisions and human-help responses. |
| [human_help.py](src/fab_sync/human_help.py) | Defines the client-handled help tool and persists unanswered requests, answers and help-related continuation. |
| [app_server.py](src/fab_sync/app_server.py) | Starts Codex App Server, manages its protocol, runs the workflow, configures stage tools, and writes logs and run records. |
| [previews.py](src/fab_sync/previews.py) | Validates a compact self-contained SVG concept and saves it alongside preview metadata. |
| [progress.py](src/fab_sync/progress.py) | Tracks reported activity in memory and calculates inactivity and absolute turn deadlines. |
| [project_log.py](src/fab_sync/project_log.py), [html_log.py](src/fab_sync/html_log.py) | Append attempts to a shared project ledger, import original legacy logs once, and publish a complete formatted HTML view using the packaged CSS/JS assets. |
| [interactions.py](src/fab_sync/interactions.py) | Invokes human callbacks for preview/design review and Codex tool approval, validates decisions, and records them through review files or the logger. |
| [fabsync_mcp.py](src/fab_sync/fabsync_mcp.py), [blender_mcp.py](src/fab_sync/blender_mcp.py) | Assemble and serve the fabrication and modeling tool registries. |
| [mcp_protocol.py](src/fab_sync/mcp_protocol.py) | Provides the `Tool` contract and a small synchronous stdio MCP server. |
| [tools/](src/fab_sync/tools) | Defines AI-facing names, descriptions, input schemas, and argument validation; binds handlers to services. |
| [services/](src/fab_sync/services) | Implements local calculations, file operations, Blender execution, and simulated external operations. |
| [repair-codex-apparmor.sh](scripts/repair-codex-apparmor.sh) | Validates and installs an executable-specific Ubuntu AppArmor namespace exception, then runs sandbox verification. |
| [verify-codex-sandbox.py](scripts/verify-codex-sandbox.py) | Starts a fresh App Server and checks command execution and workspace isolation without creating an AI turn. |

**The workflow runs sequentially.** Each AI role receives its own instructions and tool set.
Threads are ephemeral; structured records carry results between roles. The same human can act
as client and reviewer, responding to preview, detailed-design, and selected tool-call prompts
in the launching terminal. The independent final reviewer is a separate AI role. Another terminal
can follow the project log; interactive side chat with the orchestrator is not implemented.

1. **Intake and preview.** The CLI passes the request to `run()`, which establishes the project
   output root and log. A concept designer returns a small SVG sketch, provisional dimensions
   and materials, assumptions, and open choices. FabSync validates and saves this preview.
2. **Client preview review.** The client opens the saved SVG and chooses `approve`, `revise`, or
   `cancel`. Preview approval accepts the direction. It does not authorize execution. The preview
   loop allows three reviews per invocation and returns revision feedback to the concept designer.
3. **Detailed planning and client review.** A separate planner researches products and prepares
   the design, BOM, geometry, renders, fabrication steps, and acceptance criteria using the approved
   preview. The client separately approves, revises, or cancels the detailed plan. Each planning
   loop permits three attempts; cancellation or exhausted attempts stops the workflow.
4. **Execution.** A fresh executor receives the approved detailed plan and client decision. It can
   use inventory and simulated fabrication services. Its structured report must set
   `ready_for_final_review` before the workflow advances.
5. **Independent final review.** A fresh reviewer evaluates the original request, approved plan,
   execution report, and local evidence. Rejection returns to detailed planning and client approval,
   carrying prior execution and feedback. There are at most three execution/final-review cycles
   per invocation, each potentially containing its own planning loop.
6. **Fulfillment.** An approved final review enables simulated packing and labeling. The final
   text is logged and saved in `run-manifest.json`.

`PREVIEW_SCHEMA`, `PLAN_SCHEMA`, `EXECUTION_SCHEMA`, and `REVIEW_SCHEMA` in `app_server.py`
request structured Codex outputs. The application parses these outputs as JSON objects and adds revision/cycle
metadata. Client decisions have a separate callback contract: `decision` and optional `feedback`,
recorded with the review kind (`preview` or `design`), revision, and timestamp. Programmatic callers
of `run()` must supply this callback; the CLI supplies the console implementation.

**Tool availability implements the stage boundaries.** `start_thread()` sets both enabled and
disabled lists for the two local MCP servers, then checks that the servers report exactly the
expected tools.

| Stage | Available local MCP tools |
| --- | --- |
| Preview | No FabSync or Blender tools; native web search disabled. Instructions defer shell/tool use, sourcing, and detailed modeling. |
| Planner | Blender `create_model`; FabSync `slice_model`, `check_3d_printer_status`, `lookup_inventory`, `estimate_cost`, `estimate_schedule`, `check_cnc_status`. |
| Executor | All 14 FabSync tools except `order_shipping_label`; no Blender tools. |
| Final reviewer | No FabSync or Blender tools. |
| Fulfillment | `order_shipping_label` and `hire_human_shopkeeper` only. |

These lists govern the local MCP capabilities. Codex turns also receive repository workspace
write access and network access. Native Codex configuration sets both MCP server defaults to
`approve`, with `prompt` overrides for `buy_product`, `order_shipping_label`, and
`hire_human_shopkeeper`, including their current simulated implementations. Threads and turns
use `on-request` with `approvals_reviewer = "user"`. `CODEX_PERMISSION_CONFIG` is the single tool-approval
policy; the MCP tool definitions and handlers contain no additional permission rules.

The client handles `mcpServer/elicitation/request` messages marked by Codex with
`_meta.codex_approval_kind = "mcp_tool_call"`. For an active local call with an empty form schema,
it presents the operation and arguments, invokes the tool-approval callback, appends the request
and decision to `tool-approvals.jsonl`, and replies with native `accept`, `decline`, or `cancel`.
Approval applies to that call. Without a programmatic tool-approval callback, the call is declined;
EOF or Ctrl-C at the console prompt cancels it. Waiting time shifts both turn deadlines.
The installed App Server's actual approval message is retained as a regression-test fixture.
Unrelated MCP forms are declined; unsupported server requests receive an error. Human design
approval remains a separate workflow checkpoint. Production machinery still needs setup and
readiness interlocks beyond this tool-call approval.

**Tools and services are grouped by capability.** The FabSync registry in
[tools/registry.py](src/fab_sync/tools/registry.py) constructs service instances, binds their
tools, and checks for duplicate or missing names. It exposes 14 tools; the separate Blender
registry exposes one more. Multiple tools can use the same service.

| Capability | Tools | Implemented behavior |
| --- | --- | --- |
| Modeling | `create_model` | Runs supplied `bpy` Python in headless Blender, exports STL, checks process success and file existence, and returns file/mesh metadata. |
| Purchasing | `buy_product` | Validates a specific product URL, price, currency, and quantity; writes a prototype JSON invoice without processing payment. |
| Printing | `slice_model`, `check_3d_printer_status`, `send_to_bambu_h2d` | Returns an expected G-code path, simulated readiness, and simulated print completion. No G-code file is generated or printer contacted. |
| CNC | `check_cnc_status`, `send_to_cnc` | Returns simulated readiness and upload results, with `machine_motion_started: false`. |
| Inventory | `lookup_inventory`, `reserve_inventory`, `release_inventory`, `consume_inventory` | Searches stock and persists reservation, release, and consumption changes. |
| Cost | `estimate_cost` | Calculates monetary line totals and an overall estimate from supplied inputs using `Decimal`. |
| Schedule | `estimate_schedule` | Rejects duplicate task IDs, unknown dependencies, and cycles; calculates earliest start/finish times from durations and dependencies. |
| Shop work | `hire_human_shopkeeper` | Dispatches explicit quote, quote acceptance, work, or inspection operations; returns structured fixture results and saves quotation/report records. |
| Shipping | `order_shipping_label` | Returns simulated label and tracking identifiers; creates no label PDF and dispatches no package. |

Tool handlers perform explicit checks before calling services; the MCP transport itself does
not run a general JSON Schema validator. Service dictionaries are returned as both MCP text
content and `structuredContent`. Handler exceptions become `isError: true` tool results.
Cost and schedule estimates have no separate persistent record store, although their results
appear in the execution log.

**A shared result contract governs how all AI roles use tools.** `start_thread()` appends
`TOOL_RESULT_INSTRUCTIONS` to each role's instructions. Simulated results can satisfy demonstration
steps when the promised business outputs are present. Missing results, failed checks and declined
approvals remain blockers. Digital artifacts and promised report files must exist; real-world
fabrication and testing requirements remain outstanding before physical release. Simulation
provenance stays in tool records, the CLI heading, execution reports and the final run manifest.

The shopkeeper tool requires `operation`, `item_description` and a scope description in `task`.
`quote` accepts supplied material costs and returns a priced offer. `accept_quote` takes that exact
offer; the existing native tool-approval prompt displays its amount and scope before the adapter
records acceptance. This operation performs no work or purchases. Quote requests and design
approval do not implicitly accept an offer. `work` takes explicit tasks and optionally references
an accepted quote. `inspection` evaluates stated checks for a completed work record of the same
item and returns individual verdicts, an overall pass/fail result and supporting records.

`ShopkeeperService` saves quotations and reports under the project output root. Its fixture adapter
supports USD quotes with supplied material costs plus fixed $100 labor and $15 consumables,
excluding tax and shipping. Inspection fixtures produce qualitative verdicts with no physical
measurements. These are demonstration data, not real quotes or test evidence. Service-level fixture
configuration supports negative test cases. Unsupported requests and invalid arguments become MCP
errors; unsuccessful work or inspection retains its structured failure result. A production
adapter can replace these fixtures while preserving the business result contract.

**Every role can request human assistance through a tool.** `request_human_help(question, context)`
is a client-handled dynamic tool registered on every `thread/start`. Shared instructions cover both
known dependencies on a human and a final recovery attempt before giving up, even when the agent
does not know whether the human can solve the problem. Help requests should precede incomplete
hold reports; a reply must be checked before continuing and grants no design or tool approval.

App Server sends `item/tool/call`. FabSync checks the tool name and active thread/turn, saves the
request, invokes `client_human_help`, then returns the answer as `contentItems` with `success: true`.
The CLI accepts free text or `/later`. Deferral, EOF, Ctrl+C at the prompt, or a missing callback
leaves a pending request and closes App Server without returning a fabricated result. `run()`
reports a normal waiting state. The stage does not advance while its tool call is unanswered.
Human waiting is excluded from inactivity and absolute turn deadlines. The tool is not subject to
the fabrication MCP server's timeout and does not add another MCP server or permission policy.

The append-only `human-help.jsonl` records the exchanges. Atomic `human-help-state.json` stores the
attempt's initial workflow state, requests/answers and validated completed stage outputs. It is
written only after help is first requested. On resume, pending questions are answered before model
work; completed stages and their saved reviews are replayed locally without re-executing tools.
The interrupted stage uses a fresh thread with the recorded answers. Replies survive transport
failure after input. Unsuccessful execution is not cached as completed. Partial stages must still
inspect durable tool records to avoid repeating earlier actions; physical exactly-once guarantees
are not implemented. Legacy hold plans without a help checkpoint still need their design review
reopened when they require replanning.

Dynamic tools require `capabilities.experimentalApi: true` during initialization. Their definition
and response were checked against the installed Codex protocol and a real tool invocation. See
[App Server dynamic tools](https://learn.chatgpt.com/docs/app-server#dynamic-tool-calls-experimental).

**Runtime communication uses local subprocesses and stdio.** `AppServerClient` launches
`codex app-server --strict-config`, initializes the session, starts threads, and starts one
turn at a time. A background reader places stdout JSON messages into a shared queue; a second
reader retains recent stderr diagnostics. The active request or turn consumes the queue.
There is no concurrent side-chat dispatcher or background job scheduler.

Codex is configured to launch the two Python MCP servers. Their synchronous protocol supports
initialization, ping, tool listing, and tool calls. The modeling service launches Blender with
`--background --factory-startup --python`, then removes its temporary script. Review renders
and extra model artifacts depend on the supplied Python; the wrapper guarantees only its STL
export path and basic success checks, with no built-in manifold or manufacturing validation.

`--timeout` defaults to 600 seconds of inactivity during a turn and remains a fixed limit for
startup/control requests. Active-thread/turn model deltas, tool lifecycle/output events, and changed
MCP progress refresh the inactivity deadline. A separate `--max-turn-seconds` limit defaults to
1800 seconds even with continuous activity. Human callbacks are outside both clocks. Status lines
report observed activity every 30 seconds without extending deadlines. There is no timing dataset
or learned estimator; elapsed times appear only in ordinary diagnostic logs.

FabSync MCP has a 30-second tool limit. `--blender-timeout` defaults to 180 seconds for the Blender
subprocess; its MCP limit is that value plus 60 seconds. Longer tool budgets require sufficient
inactivity and total-turn budgets too. Timeout diagnostics name the stage and last activity; the
client attempts `turn/interrupt`. Errors stop the run and are logged; App Server terminates on exit.

**The host must support Codex's native sandbox.** Ubuntu's AppArmor user-namespace restrictions
can prevent the sandbox from starting, producing `bwrap` UID-map or loopback permission errors.
MCP tool approvals and this host prerequisite are separate: the native shell/file sandbox needs
namespace capabilities even when a local MCP operation is permitted.

The host repair script resolves `codex` on the invoking user's `PATH`, validates a profile, and
uses `sudo` to install and load `/etc/apparmor.d/codex-local-userns-<uid>`. Administrator
authentication happens in the user's terminal. The rule attaches to the exact resolved executable
path, without a wildcard, and uses `flags=(unconfined)` with `userns`, following
[Ubuntu's application-specific namespace guidance](https://documentation.ubuntu.com/release-notes/24.04/#unprivileged-user-namespace-restrictions).
Codex continues enforcing its configured workspace and network sandbox, and the systemwide
namespace restriction stays enabled. `--check` prints and validates the proposed policy without
installing it. An existing different profile requires administrator review; an executable-path
change after a Codex update requires replacement of the rule.

The installed profile persists across boots and applies when the matching Codex executable
starts. Existing Codex processes need a restart; each new FabSync invocation already starts a
fresh App Server. The host repair does not resume a project or change its saved review decisions.

**Persistent state lives in ordinary files.** The CLI uses a named project output root while
Codex's working directory remains the repository root. Both MCP servers receive the project
output root; FabSync MCP separately receives the shared repository inventory path.

```text
state/inventory.json                     # shared items and reservations
knowledge/fabrication.md                  # human-maintained fabrication guidance
knowledge/timing.md                       # initial timing policy loaded into stage instructions
projects/<project>/
  logs/execution.log                     # append-only ledger across project attempts
  logs/execution.html                    # full formatted view, updated on each flush
  artifacts/
    <model-name>.stl                      # modeling service's default export
    invoices/<invoice-id>.json
    shopkeeper/quotes/<quote-id>.json      # offer and acceptance state
    shopkeeper/records/<work-order-id>.json # structured quote, work and inspection reports
    runs/<timestamp>-<request-slug>/
      request.txt
      preview-rN.svg
      preview-rN.json
      client-preview-review-rN.json
      plan-rN.json
      client-review-rN.json
      tool-approvals.jsonl                 # append-only requests and human decisions
      execution-cycle-N.json
      final-review-cycle-N.json
      run-manifest.json                  # written after fulfillment completes
      ...                               # planner-authored review artifacts
```

The local inventory tracks quantities on hand, quantities reserved, and reservations in
active/released/consumed states. Its `external_sources` also registers the canonical Google Sheet
for current 3D-printing filament stock (tab `995240270`) as an online reference with a no-download
policy. `lookup_inventory` returns source metadata alongside local matches without fetching
external rows. The shared stage instructions require canonical-source precedence and verification
when the source cannot be read. Local reservations/consumption do not change the Sheet.
Local writes preserve these references and use a temporary file and atomic replacement. There
is no cross-process locking or database transaction layer. Purchases do not automatically
replenish this inventory. `knowledge/fabrication.md` remains a repository reference.
`start_thread()` appends `knowledge/timing.md`, when present, and effective runtime limits to stage
instructions. There is no general knowledge retrieval service or learned timing estimator.

`ExecutionLogger` formats stage results, local MCP calls and arguments/results, web-search
events, client decisions, and the final response. It adds an ISO timestamp for each invocation
and reports both log paths. `TeeOutput` writes to stdout and `ProjectLog`; the latter flushes
plain text first, then atomically replaces the self-contained HTML companion. HTML rendering
escapes source text, preserves every logged line and repeated payload, and adds attempt/stage
navigation and human-attention styling. Browser reloads show subsequent writes. An HTML I/O
failure retains the previous HTML, warns on stderr, and retries on the next flush while plain
logging continues. The run manifest records `log_file` and `html_log_file`.

The default log path is stable per project, including retries, resumes and fresh requests.
On first creation, original execution `.log` files in the same directory are imported in
filename order with `SOURCE` boundaries; derived summaries/consolidations are excluded, and
original files are retained. A nonempty shared ledger is never reimported. Explicit `--log-file`
paths append to their chosen ledger and receive an adjacent HTML companion without importing
other files. A POSIX advisory lock on the ledger prevents simultaneous FabSync writers from
interleaving attempts or replacing each other's HTML. This locking is separate from inventory.
These outputs contain the selected execution events; the application does not save a complete
raw App Server event stream.

**Resume reconstructs context from saved records.** `--resume-run` requires an existing
`artifacts/runs/<run>` directory beneath the repository and a matching original request. It
can restart preview generation from a request-only run, review a saved preview, reuse approved
preview direction, or load the latest detailed plan and obtain its review if missing. Legacy runs
with a detailed plan need no retroactive preview. The latest execution report supplies reuse context.
The latest detailed-design review determines the next workflow step:

| Saved design review | Resume behavior |
| --- | --- |
| Missing | Present the saved plan to the human for review. |
| `approved` | Reuse the plan and approval, then enter execution. |
| `revise` | Return to planning with the saved feedback and obtain a new design decision. |
| `cancel` | Stop the run. |

A saved approval is reused even if the plan describes missing models or renders. There is currently
no deterministic artifact-readiness check before accepting that approval. An executor reporting
`ready_for_final_review: false` stops the run; it does not automatically return to planning.
After repairing a failed tool or host prerequisite, an incomplete approved plan therefore needs
its detailed review reopened. The current manual recovery is to move the latest
`client-review-rN.json` to a backup name, resume the same run with the original request, and
choose `revise` with the required changes. The approved preview remains available to the planner.
There is no dedicated CLI option to reopen a checkpoint.

`--resume-message` supplies a new human instruction to the current invocation's preview, planning,
and execution prompts. `ExecutionLogger` timestamps it in append-only `resume-messages.jsonl` and
prints it in the terminal log. Prior messages are not automatically replayed as fresh instructions;
the original request and approval records are preserved. An explicit request to retry a declined
action permits another native tool approval prompt, while a subsequent decline still blocks the
work. The message does not itself grant tool approval or reopen an approved design checkpoint.

Outside an active human-help continuation, resume starts new Codex threads. Final-review and
fulfillment completion are not restored as
execution checkpoints, and cycle numbering restarts at one, so later execution/review files can
overwrite earlier cycle files. The caller must select the matching `--project` to keep new service
outputs and logs with the original project.

**The package uses Python's standard library and external Codex/Blender executables.**
[pyproject.toml](pyproject.toml) declares no Python runtime dependencies and exposes `fab-sync`,
`fabsync-mcp`, and `fabsync-blender-mcp` console scripts. The [tests](tests) cover workflow tool
configuration, client revision and final-review ordering, native tool and quote approvals,
structured shop results, fixture failures, quotation integrity, timeout exclusion
while awaiting a human, logging, registry behavior,
purchase validation, inventory, estimates, and simulated machine operations. A Blender
integration test exports an actual STL when Blender is installed. The test command is:

```sh
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

Host verification is a separate integration check, run as the normal Codex user:

```sh
python3 scripts/verify-codex-sandbox.py
```

It uses App Server `command/exec` with an explicit `workspaceWrite` policy and temporary scratch
files. It verifies that a command can write inside its workspace while a normally writable path
outside that workspace is denied, with `networkAccess` both `false` and `true`. It prints the
active AppArmor label and removes the scratch files. It does not invoke a model or fabrication
tools. The repair script runs this check immediately after loading the profile.
