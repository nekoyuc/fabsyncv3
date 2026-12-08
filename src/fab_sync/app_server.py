"""Codex App Server client and human-readable FabSync execution log."""

from __future__ import annotations

import json
import math
import os
import queue
import subprocess
import sys
import threading
import time
from collections import deque
from contextlib import ExitStack
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, TextIO

from .interactions import ClientToolApproval, review_design, review_tool_call
from .human_help import (
    ClientHumanHelp, HUMAN_HELP_INSTRUCTIONS, HUMAN_HELP_TOOL,
    HumanHelpDeferred, HumanHelpSession, validate_help_arguments,
)
from .previews import save_preview
from .progress import TurnProgress
from .project_log import LogInUseError, ProjectLog
from .tools import TOOL_NAMES


JsonObject = dict[str, Any]
ClientDesignReview = Callable[[JsonObject, Path], JsonObject]

# Native Codex settings are the sole tool-approval policy. Stage allowlists below
# independently determine when tools are available in the workflow.
CODEX_PERMISSION_CONFIG: JsonObject = {
    "approval_policy": "on-request",
    "approvals_reviewer": "user",
    "mcp_servers.fabsync.default_tools_approval_mode": "approve",
    "mcp_servers.blender.default_tools_approval_mode": "approve",
    "mcp_servers.fabsync.tools.buy_product.approval_mode": "prompt",
    "mcp_servers.fabsync.tools.order_shipping_label.approval_mode": "prompt",
    "mcp_servers.fabsync.tools.hire_human_shopkeeper.approval_mode": "prompt",
}


TOOL_RESULT_INSTRUCTIONS = """Shared tool-result contract for every FabSync role:

Evaluate returned business results against the tool's declared contract. Backend provenance such
as execution_mode=simulated is not itself a workflow failure. In this prototype, contract-valid
simulated quotations, work reports, inspection verdicts and fulfillment results can satisfy the
corresponding demonstration steps. Keep execution_mode and external_effect in evidence and clearly
label fabrication and fulfillment as simulated in client-facing summaries. Never claim that mock
results establish real purchasing, physical measurements, fabrication, certification or delivery.

When checking stock, use lookup_inventory and inspect its external_sources as well as local
matches. A canonical external source takes precedence for its stated category. Consult that
source online and obey its download policy; do not infer missing stock from empty local results.
If the canonical source cannot be read, report availability as unverified and request verification.
Local reserve/release/consume operations do not update an external inventory source.

Model files, review images and promised local report files must actually exist. A planned G-code
path from the mock slicer is not a promised file. Do not demand physical photographs, real machine
output, an external shop quote or measured tests from adapters whose contract supplies simulated
results. Preserve those real-world requirements as outstanding before any physical release.
Continue to inspect real digital design artifacts rigorously. A generic status=completed alone
cannot supply missing quotation fields, work deliverables or inspection results. Failed checks,
unsupported operations, absent required outputs and declined approvals still prevent their
respective steps from succeeding; do not invent missing evidence or override an explicit refusal.
A new explicit human instruction to retry a previously declined action permits requesting fresh
native tool approval. That instruction is not approval; respect any subsequent decline.

Use only the output types that an available tool promises. hire_human_shopkeeper supports quote,
accept_quote, work and inspection. A quote request produces an offer, not acceptance. When a plan
requires quotation approval, request a quote for its exact scope and listed material costs, then
call accept_quote with the exact returned quote object. Codex's existing approval prompt presents
that price and scope to the human; only a successful acceptance result records acceptance. Obtain
it before procurement or quoted work. Keep item_description identical when referencing the quote.
Use work with explicit tasks for shop tasks and inspection with checks and a completed
work_order_id for their acceptance criteria. Fixture inspection verdicts support the demo workflow;
physical_measurement=null means no real measurement. Inspect and reuse suitable saved records,
but older generic work_completed responses without the required data are not complete reports.
A production adapter must satisfy the same business result contract with real evidence.
"""


PREVIEW_INSTRUCTIONS = """You are the FabSync concept designer.

First give the client a small visual preview of the proposed design direction. Describe the form,
rough dimensions, candidate materials, intended use, assumptions, and unresolved choices. Keep it
project-agnostic: adapt the sketch to the request. Label dimensions and materials as provisional.
Return the requested JSON with a compact, self-contained SVG concept sketch in sketch_svg.
Use the SVG namespace, a viewBox, a descriptive title, simple shapes, text, and inline presentation
attributes. Do not use scripts, styles, images, links, external references, or url() values.
The application saves your SVG and JSON and asks the client to approve, revise, or cancel.

Finish this preview before detailed product sourcing, exact prices, CAD, rendering, or fabrication.
Only request_human_help is available for assistance; do not use fabrication tools, search the web,
or run shell commands. A conceptual sketch is sufficient here;
it does not claim engineering validation. Preview approval approves direction only. A separate
complete design and execution plan must still receive client approval before fabrication.
"""


PLANNER_INSTRUCTIONS = """You are the FabSync maker and design planner.

Translate the customer's request into a complete, reviewable design and execution plan before any
irreversible physical action occurs. Use live Web Search to identify exact purchasable product
listings and current prices, but do not buy anything. For custom printed parts, use
blender.create_model in headless/background mode to create the actual proposed STL geometry. You
may use fabsync.slice_model as a reversible planning check. Never print, hire physical labor, order
a label, pack, or ship during planning; those tools are deliberately unavailable.

Develop the client-approved preview direction into the detailed proposal.
The independent design agent must be able to judge the proposed object rather than a verbal idea.
For appearance-sensitive work, create an assembled digital design and useful headless Blender
review renders under the project artifacts directory. Inspect those renders yourself. Include exact
dimensions, materials, colors, component interfaces, selected product URLs and prices, fabrication
steps, and customer-facing acceptance criteria. Make the plan sufficiently concrete that execution
does not need to invent or materially redesign the object after approval. Do not use shell commands
as a substitute for blender.create_model when authoring printable geometry.

Keep planning bounded and design-led. Use roughly twelve or fewer focused Web Search calls, stop
once a credible compatible product has been found for each substantial or fit-critical need, and
keep the purchased BOM to at most ten line items. Prefer integrated listed low-voltage kits over a
collection of separately sourced electrical parts. Treat ordinary shop-stock fasteners, wire,
heat-shrink, pads, and packing consumables as specified shopkeeper consumables unless their exact
dimensions materially affect the design. Aim for one complete headless modeling/render call and at
most one corrective retry. Do not keep searching for marginal price optimization.

Return only the requested structured plan. Clearly state assumptions and unresolved choices. The
client will review this detailed design for approval or revision before execution begins.
"""


DESIGN_REVIEWER_INSTRUCTIONS = """You are FabSync's independent industrial-design reviewer and
the customer's design representative. You are not the maker and must not defer to the maker's
confidence or rationale.

Critically judge whether the submitted proposal or final result authentically satisfies the
original request and is likely to delight a discerning customer. Inspect the supplied plans,
actual model files, assembled renders, product evidence, proportions, materials, colors, component
interfaces, usability, and visible finish. For named design languages or styles, distinguish an
authentic, resolved design from a merely themed or generic object. You may use read-only filesystem
inspection, image viewing, and Blender strictly in headless/background mode to inspect or render
existing geometry. Do not modify the proposed design, purchase, fabricate, hire, pack, or ship.

Be candid and evidence-based. Separate what artifacts prove from what the maker only claims.
Approval means the design is coherent, buildable as presented, and a reasonable customer would
recognize it as the requested object. Return only the requested structured review with concrete,
prioritized feedback. For this immediate-completion prototype, do not fail solely because real-world
photographs are unavailable; explicitly note that limitation and still inspect the digital design
and recorded execution evidence rigorously.
"""


EXECUTOR_INSTRUCTIONS = """You are the FabSync maker executing an independently approved plan.

Execute the approved plan faithfully. Buy only products listed in the approved BOM, using the exact
approved product-page URL, unit price, currency, quantity, and specification. Do not substitute or
add products. Slice and print only approved model artifacts. Use hire_human_shopkeeper for all
physical fabrication, print post-processing, finishing, assembly, and functional checks. Printed
objects often require support removal, cleanup, sanding, painting, or assembly.

Complete and test the customer-ready object, but stop before packing, ordering a shipping label, or
carrier dispatch. Preserve it unpacked for the independent final design review. Report purchases,
invoice identifiers, fabrication identifiers, work orders, deviations, and concrete review evidence.
The shipping tool is deliberately unavailable. FabSync tools return their results synchronously;
Codex handles human approval for selected calls. Use the explicit shopkeeper operations: obtain and
accept any required quote before procurement, perform work with a tasks list, then inspect that
work_order_id against the approved checks. Include returned report paths in execution evidence.
Do not use shell commands as substitutes for Blender MCP or FabSync MCP tools.
"""


SHIPPER_INSTRUCTIONS = """You are the FabSync fulfillment executor. The completed object has passed
independent final design review. Perform no redesign, fabrication, printing, or purchasing. Hire the
shopkeeper to pack the approved object safely, order its shipping label for the customer's address,
then hire the shopkeeper to attach the label and dispatch the package. If the user supplied no name,
use Resident. Finish with a concise human-readable outcome containing purchase totals and invoice,
fabrication, work-order, label, and tracking identifiers from the supplied execution record.
"""


PLAN_SCHEMA: JsonObject = {
    "type": "object",
    "required": [
        "plan_title",
        "summary",
        "requirements",
        "design",
        "bom",
        "fabrication_steps",
        "review_artifacts",
        "acceptance_criteria",
    ],
    "properties": {
        "plan_title": {"type": "string"},
        "summary": {"type": "string"},
        "requirements": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["id", "requirement", "verification"],
                "properties": {
                    "id": {"type": "string"},
                    "requirement": {"type": "string"},
                    "verification": {"type": "string"},
                },
                "additionalProperties": False,
            },
        },
        "design": {
            "type": "object",
            "required": ["description", "style_rationale", "dimensions", "materials", "assembly"],
            "properties": {
                "description": {"type": "string"},
                "style_rationale": {"type": "string"},
                "dimensions": {"type": "array", "items": {"type": "string"}},
                "materials": {"type": "array", "items": {"type": "string"}},
                "assembly": {"type": "array", "items": {"type": "string"}},
            },
            "additionalProperties": False,
        },
        "bom": {
            "type": "array",
            "maxItems": 10,
            "items": {
                "type": "object",
                "required": [
                    "id",
                    "product",
                    "product_url",
                    "unit_price",
                    "currency",
                    "quantity",
                    "specification",
                ],
                "properties": {
                    "id": {"type": "string"},
                    "product": {"type": "string"},
                    "product_url": {"type": "string"},
                    "unit_price": {"type": "number"},
                    "currency": {"type": "string"},
                    "quantity": {"type": "integer"},
                    "specification": {"type": "string"},
                },
                "additionalProperties": False,
            },
        },
        "fabrication_steps": {"type": "array", "items": {"type": "string"}},
        "review_artifacts": {"type": "array", "items": {"type": "string"}},
        "acceptance_criteria": {"type": "array", "items": {"type": "string"}},
    },
    "additionalProperties": False,
}


PREVIEW_SCHEMA: JsonObject = {
    "type": "object",
    "required": [
        "plan_title", "summary", "design", "assumptions", "unresolved_choices", "sketch_svg",
    ],
    "properties": {
        "plan_title": {"type": "string"},
        "summary": {"type": "string"},
        "design": PLAN_SCHEMA["properties"]["design"],
        "assumptions": {"type": "array", "items": {"type": "string"}},
        "unresolved_choices": {"type": "array", "items": {"type": "string"}},
        "sketch_svg": {"type": "string"},
    },
    "additionalProperties": False,
}


REVIEW_SCHEMA: JsonObject = {
    "type": "object",
    "required": [
        "decision",
        "verdict",
        "strengths",
        "blocking_issues",
        "required_changes",
        "evidence_reviewed",
    ],
    "properties": {
        "decision": {"type": "string", "enum": ["approved", "revise"]},
        "verdict": {"type": "string"},
        "strengths": {"type": "array", "items": {"type": "string"}},
        "blocking_issues": {"type": "array", "items": {"type": "string"}},
        "required_changes": {"type": "array", "items": {"type": "string"}},
        "evidence_reviewed": {"type": "array", "items": {"type": "string"}},
    },
    "additionalProperties": False,
}


EXECUTION_SCHEMA: JsonObject = {
    "type": "object",
    "required": [
        "summary",
        "purchases",
        "fabrication",
        "work_orders",
        "evidence",
        "deviations",
        "ready_for_final_review",
    ],
    "properties": {
        "summary": {"type": "string"},
        "purchases": {
            "type": "array",
            "items": {
                "type": "object",
                "required": [
                    "product",
                    "product_url",
                    "quantity",
                    "unit_price",
                    "currency",
                    "line_total",
                    "order_id",
                    "invoice_id",
                ],
                "properties": {
                    "product": {"type": "string"},
                    "product_url": {"type": "string"},
                    "quantity": {"type": "integer"},
                    "unit_price": {"type": "number"},
                    "currency": {"type": "string"},
                    "line_total": {"type": "number"},
                    "order_id": {"type": "string"},
                    "invoice_id": {"type": "string"},
                },
                "additionalProperties": False,
            },
        },
        "fabrication": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["item", "model_path", "slice_id", "print_job_id"],
                "properties": {
                    "item": {"type": "string"},
                    "model_path": {"type": "string"},
                    "slice_id": {"type": "string"},
                    "print_job_id": {"type": "string"},
                },
                "additionalProperties": False,
            },
        },
        "work_orders": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["work_order_id", "task"],
                "properties": {
                    "work_order_id": {"type": "string"},
                    "task": {"type": "string"},
                },
                "additionalProperties": False,
            },
        },
        "evidence": {"type": "array", "items": {"type": "string"}},
        "deviations": {"type": "array", "items": {"type": "string"}},
        "ready_for_final_review": {"type": "boolean"},
    },
    "additionalProperties": False,
}


ALL_FABSYNC_TOOLS = set(TOOL_NAMES)
ALL_BLENDER_TOOLS = {"create_model"}


class AppServerError(RuntimeError):
    pass


class TeeOutput:
    """Write the same execution ledger to the terminal and its durable log."""

    def __init__(self, *outputs: TextIO | ProjectLog) -> None:
        self.outputs = outputs

    def write(self, value: str) -> int:
        for output in self.outputs:
            output.write(value)
        return len(value)

    def flush(self) -> None:
        for output in self.outputs:
            output.flush()


class ExecutionLogger:
    """Render selected App Server events as a compact execution ledger."""

    def __init__(self, output: TextIO = sys.stdout) -> None:
        self.output = output
        self._started: set[str] = set()
        self.final_message = ""
        self.tool_count = 0
        self.stage_name = ""
        self.log_path: Path | None = None
        self.html_path: Path | None = None
        self.run_directory: Path | None = None

    def heading(
        self, prompt: str, log_path: Path | None = None, *, html_path: Path | None = None,
    ) -> None:
        self.log_path = log_path
        self.html_path = html_path
        self.output.write(f"\nFabSync attempt: {datetime.now().astimezone().isoformat()}\n")
        self.output.write("FabSync execution — fabrication and fulfillment are simulated\n")
        self.output.write(f"Request: {prompt}\n\n")
        if log_path is not None:
            self.output.write(f"Log file: {log_path}\n\n")
        if html_path is not None:
            self.output.write(f"HTML log: {html_path}\n\n")
        self.output.flush()

    def artifact_directory(self, path: Path) -> None:
        self.run_directory = path
        self.output.write(f"Run artifacts: {path}\n\n")
        self.output.flush()

    def present_design_to_client(self, plan: JsonObject, run_directory: Path) -> None:
        preview = plan.get("review_kind") == "preview"
        self.begin_stage("CLIENT PREVIEW REVIEW" if preview else "CLIENT DESIGN REVIEW")
        if preview:
            self.output.write("Approval accepts the concept direction; detailed design approval follows.\n")
        self.output.write(f"Proposal: {plan.get('plan_title', 'Untitled design')}\n")
        self.output.write(f"Summary: {plan.get('summary', '')}\n")
        self.output.write(f"Design: {self._json(plan.get('design') or {})}\n")
        self.output.write(
            f"Review artifacts: {self._json(plan.get('review_artifacts') or [])}\n"
        )
        if preview:
            self.output.write(f"Assumptions: {self._json(plan.get('assumptions') or [])}\n")
            self.output.write(f"Unresolved choices: {self._json(plan.get('unresolved_choices') or [])}\n")
        self.output.write(f"Run directory: {run_directory}\n\n")
        self.output.flush()

    def progress(self, detail: str) -> None:
        self.output.write(f"[{self.stage_name}] {detail}\n")
        self.output.flush()

    def present_tool_approval(self, request: JsonObject) -> None:
        metadata = request.get("_meta") or {}
        self.output.write("\nTOOL APPROVAL\n")
        self.output.write(f"{request.get('message', '')}\n")
        self.output.write(f"{metadata.get('tool_description', '')}\n")
        self.output.write(f"Arguments: {self._json(metadata.get('tool_params') or {})}\n")
        self.output.flush()

    def record_tool_approval(self, response: JsonObject) -> None:
        recorded = {**response, "stage": self.stage_name}
        if self.run_directory is not None:
            with (self.run_directory / "tool-approvals.jsonl").open("a", encoding="utf-8") as output:
                output.write(json.dumps(recorded, ensure_ascii=False) + "\n")
        self.output.write(f"Tool approval response: {self._json(recorded)}\n\n")
        self.output.flush()

    def record_resume_message(self, message: str) -> None:
        recorded = {"message": message, "recorded_at": datetime.now().astimezone().isoformat()}
        assert self.run_directory is not None
        with (self.run_directory / "resume-messages.jsonl").open("a", encoding="utf-8") as output:
            output.write(json.dumps(recorded, ensure_ascii=False) + "\n")
        self.output.write(f"New human resume instruction: {message}\n\n")
        self.output.flush()

    def present_human_help(self, request: JsonObject) -> None:
        self.output.write(f"\nHUMAN HELP — {request['stage']}\n")
        self.output.write(f"Context: {request['context']}\n\n{request['question']}\n")
        self.output.flush()

    def record_human_help(self, record: JsonObject) -> None:
        assert self.run_directory is not None
        with (self.run_directory / "human-help.jsonl").open("a", encoding="utf-8") as output:
            output.write(json.dumps(record, ensure_ascii=False) + "\n")
        self.output.write(f"Human help {record['status']}: {self._json(record)}\n\n")
        self.output.flush()

    def record_client_design_review(self, response: JsonObject) -> None:
        self.output.write(f"Client response: {self._json(response)}\n")
        self.finish_stage("completed")

    def begin_stage(self, name: str) -> None:
        self.stage_name = name
        self.final_message = ""
        self.output.write(f"=== {name} ===\n\n")
        self.output.flush()

    def _json(self, value: Any) -> str:
        return json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False)

    def _tool_name(self, item: JsonObject) -> str:
        server = item.get("server")
        tool = item.get("tool", "unknown")
        return f"{server}.{tool}" if server else str(tool)

    def _result(self, item: JsonObject) -> Any:
        result = item.get("result") or {}
        if result.get("structuredContent") is not None:
            return result["structuredContent"]
        for content in result.get("content") or []:
            text = content.get("text") if isinstance(content, dict) else None
            if text:
                try:
                    return json.loads(text)
                except json.JSONDecodeError:
                    return text
        error = item.get("error")
        return error or {"status": item.get("status", "unknown")}

    def handle(self, message: JsonObject) -> None:
        method = message.get("method")
        params = message.get("params") or {}
        item = params.get("item") or {}
        item_type = item.get("type")
        item_id = item.get("id", "")

        if method == "item/started" and item_type == "mcpToolCall":
            if item.get("server") not in {"blender", "fabsync"}:
                return
            self.tool_count += 1
            self._started.add(item_id)
            self.output.write(f"[{self.tool_count}] CALL {self._tool_name(item)}\n")
            self.output.write(f"    arguments: {self._json(item.get('arguments') or {})}\n")
            self.output.flush()
        elif method == "item/completed" and item_type == "mcpToolCall":
            if item.get("server") not in {"blender", "fabsync"}:
                return
            if item_id not in self._started:
                self.tool_count += 1
                self.output.write(f"[{self.tool_count}] CALL {self._tool_name(item)}\n")
                self.output.write(f"    arguments: {self._json(item.get('arguments') or {})}\n")
            marker = "COMPLETED" if item.get("status") == "completed" else "FAILED"
            self.output.write(f"    {marker}: {self._json(self._result(item))}\n\n")
            self.output.flush()
        elif method == "item/started" and item_type == "webSearch":
            self.tool_count += 1
            self._started.add(item_id)
            self.output.write(f"[{self.tool_count}] CALL web_search\n")
            detail = item.get("action") or {"query": item.get("query")}
            self.output.write(f"    action: {self._json(detail)}\n")
            self.output.flush()
        elif method == "item/completed" and item_type == "webSearch":
            if item_id not in self._started:
                return
            detail = item.get("action") or {
                "query": item.get("query"),
                "status": "search finished",
            }
            self.output.write(f"    COMPLETED: {self._json(detail)}\n\n")
            self.output.flush()
        elif method == "item/completed" and item_type == "agentMessage":
            self.final_message = item.get("text", "")

    def finish(self, status: str) -> None:
        self.output.write("FabSync result\n")
        if self.final_message:
            self.output.write(self.final_message.rstrip() + "\n")
        self.output.write(f"Turn status: {status}\n")
        self.output.flush()

    def finish_stage(self, status: str) -> None:
        self.output.write(f"{self.stage_name} result\n")
        if self.final_message:
            self.output.write(self.final_message.rstrip() + "\n")
        self.output.write(f"Stage status: {status}\n\n")
        self.output.flush()


class AppServerClient:
    """Minimal stdio client for the stable Codex App Server lifecycle."""

    def __init__(
        self,
        *,
        project_root: Path,
        run_root: Path | None = None,
        codex_binary: str = "codex",
        model: str | None = None,
        timeout: float = 600,
        max_turn_seconds: float = 1800,
        blender_timeout: float = 180,
        verbose: bool = False,
        client_tool_approval: ClientToolApproval | None = None,
        client_human_help: ClientHumanHelp | None = None,
    ) -> None:
        self.project_root = project_root.resolve()
        self.run_root = (run_root or project_root).resolve()
        self.codex_binary = codex_binary
        self.model = model
        for name, value in (
            ("timeout", timeout), ("max-turn-seconds", max_turn_seconds),
            ("blender-timeout", blender_timeout),
        ):
            if not math.isfinite(value) or value <= 0:
                raise AppServerError(f"{name} must be a positive finite number of seconds")
        self.timeout = timeout
        self.max_turn_seconds = max_turn_seconds
        self.blender_timeout = blender_timeout
        self.verbose = verbose
        self.client_tool_approval = client_tool_approval
        self.client_human_help = client_human_help
        self._human_help: HumanHelpSession | None = None
        self._next_id = 1
        self._messages: queue.Queue[JsonObject | None] = queue.Queue()
        self._stderr: deque[str] = deque(maxlen=100)
        self._process: subprocess.Popen[str] | None = None

    def _config(self, key: str, value: Any) -> list[str]:
        return ["-c", f"{key}={json.dumps(value)}"]

    def command(self) -> list[str]:
        python = sys.executable
        root = str(self.project_root)
        run_root = str(self.run_root)
        inventory_file = str(self.project_root / "state" / "inventory.json")
        source_root = str(Path(__file__).resolve().parents[1])
        command = [self.codex_binary, "app-server", "--strict-config"]
        command += self._config("web_search", "live")
        for key, value in CODEX_PERMISSION_CONFIG.items():
            command += self._config(key, value)
        command += self._config("mcp_servers.fabsync.command", python)
        command += self._config(
            "mcp_servers.fabsync.args",
            [
                "-m",
                "fab_sync.fabsync_mcp",
                "--project-root",
                run_root,
                "--inventory-file",
                inventory_file,
            ],
        )
        command += self._config("mcp_servers.fabsync.cwd", root)
        command += self._config("mcp_servers.fabsync.env.PYTHONPATH", source_root)
        command += self._config("mcp_servers.fabsync.tool_timeout_sec", 30)
        command += self._config("mcp_servers.blender.command", python)
        command += self._config(
            "mcp_servers.blender.args",
            ["-m", "fab_sync.blender_mcp", "--project-root", run_root,
             "--timeout", str(self.blender_timeout)],
        )
        command += self._config("mcp_servers.blender.cwd", root)
        command += self._config("mcp_servers.blender.env.PYTHONPATH", source_root)
        command += self._config("mcp_servers.blender.tool_timeout_sec", self.blender_timeout + 60)
        return command

    def __enter__(self) -> AppServerClient:
        environment = os.environ.copy()
        source_root = str(Path(__file__).resolve().parents[1])
        old_pythonpath = environment.get("PYTHONPATH")
        environment["PYTHONPATH"] = (
            source_root if not old_pythonpath else source_root + os.pathsep + old_pythonpath
        )
        try:
            self._process = subprocess.Popen(
                self.command(),
                cwd=self.project_root,
                env=environment,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                bufsize=1,
                start_new_session=getattr(self, "isolate_process_group", False),
            )
        except OSError as exc:
            raise AppServerError(f"Could not start Codex App Server: {exc}") from exc
        threading.Thread(target=self._read_stdout, daemon=True).start()
        threading.Thread(target=self._read_stderr, daemon=True).start()
        return self

    def __exit__(self, *_: object) -> None:
        process = self._process
        if process is None:
            return
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)

    def _read_stdout(self) -> None:
        assert self._process is not None and self._process.stdout is not None
        for line in self._process.stdout:
            try:
                self._messages.put(json.loads(line))
            except json.JSONDecodeError:
                self._stderr.append(f"Invalid App Server output: {line.rstrip()}")
        self._messages.put(None)

    def _read_stderr(self) -> None:
        assert self._process is not None and self._process.stderr is not None
        for line in self._process.stderr:
            line = line.rstrip()
            self._stderr.append(line)
            if self.verbose:
                print(f"app-server: {line}", file=sys.stderr)

    def _send(self, message: JsonObject) -> None:
        assert self._process is not None and self._process.stdin is not None
        self._process.stdin.write(json.dumps(message, separators=(",", ":")) + "\n")
        self._process.stdin.flush()

    def _receive(self, deadline: float) -> JsonObject:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise AppServerError("Timed out waiting for Codex App Server")
        try:
            message = self._messages.get(timeout=remaining)
        except queue.Empty as exc:
            raise AppServerError("Timed out waiting for Codex App Server") from exc
        if message is None:
            details = "\n".join(self._stderr)
            raise AppServerError(f"Codex App Server exited unexpectedly\n{details}".rstrip())
        return message

    def _receive_turn(self, progress: TurnProgress, logger: ExecutionLogger) -> JsonObject:
        while True:
            now = time.monotonic()
            reason = progress.expired(now)
            if reason:
                if progress.turn_id is not None:
                    # Best effort; exiting the client also terminates App Server.
                    try:
                        request_id = self._next_id
                        self._next_id += 1
                        self._send({
                            "method": "turn/interrupt", "id": request_id,
                            "params": {"threadId": progress.thread_id, "turnId": progress.turn_id},
                        })
                    except OSError:
                        pass
                raise AppServerError(f"{logger.stage_name}: {reason}; {progress.status(now)}")
            if now - progress.last_report >= 30:
                logger.progress(progress.status(now))
                progress.last_report = now
            remaining = min(progress.deadline - now, progress.last_report + 30 - now)
            try:
                message = self._messages.get(timeout=remaining)
            except queue.Empty:
                continue
            if message is None:
                details = "\n".join(self._stderr)
                raise AppServerError(f"Codex App Server exited unexpectedly\n{details}".rstrip())
            return message

    def _answer_server_request(
        self, message: JsonObject, *, logger: ExecutionLogger | None = None,
        progress: TurnProgress | None = None,
    ) -> None:
        request_id = message.get("id")
        if request_id is None:
            return
        if message.get("method") == "item/tool/call":
            params = message.get("params") or {}
            if (params.get("tool") != HUMAN_HELP_TOOL["name"]
                    or params.get("namespace") not in {None, ""}
                    or logger is None or logger.run_directory is None
                    or progress is None or not progress.belongs(message)):
                self._send({"id": request_id, "result": {
                    "success": False, "contentItems": [{"type": "inputText", "text": "Unsupported tool request"}],
                }})
                return
            try:
                arguments = validate_help_arguments(params.get("arguments"))
            except ValueError as exc:
                self._send({"id": request_id, "result": {
                    "success": False, "contentItems": [{"type": "inputText", "text": str(exc)}],
                }})
                return
            if self._human_help is None:
                self._human_help = HumanHelpSession(logger.run_directory)
            waiting_since = time.monotonic()
            try:
                result = self._human_help.ask(arguments, stage=logger.stage_name,
                                              callback=self.client_human_help, logger=logger)
            finally:
                progress.exclude_human_wait(time.monotonic() - waiting_since)
            # Deferring raises before any reply; closing App Server cancels the pending call.
            self._send({"id": request_id, "result": {
                "success": True, "contentItems": [{"type": "inputText", "text": json.dumps(result)}],
            }})
            return
        if message.get("method") == "mcpServer/elicitation/request":
            params = message.get("params") or {}
            schema = params.get("requestedSchema") or {}
            # Codex-generated tool approvals are distinct from arbitrary MCP forms.
            # They ask for a decision and contain no form fields to invent values for.
            if (
                params.get("serverName") in {"blender", "fabsync"}
                and params.get("mode") in {"form", "openai/form"}
                and (params.get("_meta") or {}).get("codex_approval_kind") == "mcp_tool_call"
                and schema.get("type") == "object"
                and schema.get("properties") == {}
                and not schema.get("required")
                and logger is not None
                and progress is not None
                and progress.belongs(message)
            ):
                waiting_since = time.monotonic()
                try:
                    response = review_tool_call(
                        request={"request_id": request_id, **params},
                        callback=self.client_tool_approval, logger=logger,
                    )
                except ValueError as exc:
                    self._send({"id": request_id, "result": {"action": "decline", "content": None}})
                    raise AppServerError(str(exc)) from exc
                finally:
                    progress.exclude_human_wait(time.monotonic() - waiting_since)
                self._send({"id": request_id, "result": response})
                return
            if params.get("serverName") in {"blender", "fabsync"} and params.get("mode") in {
                "form",
                "openai/form",
            }:
                self._send({"id": request_id, "result": {"action": "decline"}})
                return
        self._send(
            {
                "id": request_id,
                "error": {
                    "code": -32601,
                    "message": f"FabSync cannot handle server request {message.get('method')}",
                },
            }
        )

    def request(
        self,
        method: str,
        params: JsonObject,
        *,
        deadline: float,
        on_event: Callable[[JsonObject], None] | None = None,
        receive: Callable[[], JsonObject] | None = None,
        on_server_request: Callable[[JsonObject], None] | None = None,
    ) -> JsonObject:
        request_id = self._next_id
        self._next_id += 1
        self._send({"method": method, "id": request_id, "params": params})
        while True:
            message = receive() if receive is not None else self._receive(deadline)
            if message.get("id") == request_id and "method" not in message:
                if message.get("error"):
                    error = message["error"]
                    raise AppServerError(f"{method} failed: {error.get('message', error)}")
                return message.get("result") or {}
            if message.get("id") is not None and message.get("method"):
                (on_server_request or self._answer_server_request)(message)
            elif on_event:
                on_event(message)

    def initialize(self) -> None:
        deadline = time.monotonic() + self.timeout
        self.request(
            "initialize",
            {
                "clientInfo": {
                    "name": "fab_sync",
                    "title": "FabSync CLI",
                    "version": "0.1.0",
                },
                "capabilities": {"experimentalApi": True},
            },
            deadline=deadline,
        )
        self._send({"method": "initialized", "params": {}})

    def start_thread(
        self,
        *,
        instructions: str,
        fabsync_tools: set[str],
        blender_tools: set[str],
        web_search: str = "live",
    ) -> str:
        unknown_fabsync = fabsync_tools - ALL_FABSYNC_TOOLS
        unknown_blender = blender_tools - ALL_BLENDER_TOOLS
        if unknown_fabsync or unknown_blender:
            raise ValueError(
                f"Unknown stage tools: {sorted(unknown_fabsync | unknown_blender)}"
            )
        instructions += "\n\n" + TOOL_RESULT_INSTRUCTIONS
        instructions += "\n\n" + HUMAN_HELP_INSTRUCTIONS
        guidance_path = self.project_root / "knowledge" / "timing.md"
        if guidance_path.is_file():
            instructions += "\n\nShared timing guidance:\n" + guidance_path.read_text(encoding="utf-8")
        instructions += (
            f"\n\nProject workspace: {self.run_root}. Store this project's files there. "
            f"FabSync code, shared inventory and knowledge are at {self.project_root}. "
            "Preserve historical records and approvals when continuing a relocated project. "
            "Its .fabsync-project.json lists historical location prefixes; replace those prefixes "
            "with the current project workspace when resolving old artifact references. "
            "Historical paths do not authorize creating another project folder inside FabSync."
            f"\n\nRuntime limits: {self.timeout:g}s without model/tool activity; "
            f"{self.max_turn_seconds:g}s maximum per turn; "
            f"{self.blender_timeout:g}s for one Blender process."
        )
        deadline = time.monotonic() + self.timeout
        thread_params: JsonObject = {
            "cwd": str(self.run_root),
            "approvalPolicy": CODEX_PERMISSION_CONFIG["approval_policy"],
            "sandbox": "workspace-write",
            "baseInstructions": instructions,
            "ephemeral": True,
            "dynamicTools": [HUMAN_HELP_TOOL],
            "config": {
                "web_search": web_search,
                "mcp_servers.fabsync.enabled_tools": sorted(fabsync_tools),
                "mcp_servers.fabsync.disabled_tools": sorted(
                    ALL_FABSYNC_TOOLS - fabsync_tools
                ),
                "mcp_servers.blender.enabled_tools": sorted(blender_tools),
                "mcp_servers.blender.disabled_tools": sorted(
                    ALL_BLENDER_TOOLS - blender_tools
                ),
            },
        }
        if self.model:
            thread_params["model"] = self.model
        thread_result = self.request("thread/start", thread_params, deadline=deadline)
        thread_id = thread_result["thread"]["id"]

        inventory = self.request(
            "mcpServerStatus/list",
            {"threadId": thread_id, "detail": "toolsAndAuthOnly", "limit": 100},
            deadline=deadline,
        )
        servers = {entry.get("name"): entry for entry in inventory.get("data", [])}
        expected = {
            "blender": blender_tools,
            "fabsync": fabsync_tools,
        }
        for server_name, expected_tools in expected.items():
            actual_tools = set((servers.get(server_name) or {}).get("tools", {}))
            if actual_tools != expected_tools:
                raise AppServerError(
                    f"MCP server {server_name!r} did not initialize with its expected tools "
                    f"(found {sorted(actual_tools)})"
                )
        return thread_id

    def run_turn(
        self,
        *,
        thread_id: str,
        prompt: str,
        logger: ExecutionLogger,
        stage: str,
        output_schema: JsonObject | None = None,
        final: bool = False,
    ) -> str:
        if self._human_help is not None:
            cached = self._human_help.cached_result(stage)
            if cached is not None:
                logger.begin_stage(stage)
                logger.progress("Restored completed stage from the human-help checkpoint; no tools repeated")
                logger.final_message = cached
                return cached
            prompt += self._human_help.continuation(stage)
        progress = TurnProgress(
            thread_id, now=time.monotonic(), inactivity=self.timeout, maximum=self.max_turn_seconds
        )
        logger.begin_stage(stage)
        logger.progress(
            f"Activity timeout {self.timeout:g}s; maximum turn runtime {self.max_turn_seconds:g}s"
        )
        params: JsonObject = {
            "threadId": thread_id,
            "input": [{"type": "text", "text": prompt}],
            "cwd": str(self.run_root),
            "approvalPolicy": CODEX_PERMISSION_CONFIG["approval_policy"],
            "sandboxPolicy": {
                "type": "workspaceWrite",
                "writableRoots": [str(self.run_root)],
                "networkAccess": True,
            },
        }
        if output_schema is not None:
            params["outputSchema"] = output_schema
        # Notifications can arrive before the turn/start response. Replay them with their
        # original arrival times once the response identifies the current turn.
        early_events: list[tuple[JsonObject, float, float]] = []
        turn_result = self.request(
            "turn/start", params, deadline=progress.deadline,
            on_event=lambda event: early_events.append(
                (event, time.monotonic(), progress.excluded_wait)
            ),
            on_server_request=lambda message: self._answer_server_request(
                message, logger=logger, progress=progress
            ),
            receive=lambda: self._receive_turn(progress, logger),
        )
        progress.turn_id = turn_result["turn"]["id"]
        events = deque(early_events)
        while True:
            if events:
                message, arrived, excluded_at_arrival = events.popleft()
                arrived += progress.excluded_wait - excluded_at_arrival
            else:
                message = self._receive_turn(progress, logger)
                arrived = time.monotonic()
            if message.get("id") is not None and message.get("method"):
                self._answer_server_request(message, logger=logger, progress=progress)
                continue
            if not progress.belongs(message):
                continue
            progress.observe(message, arrived)
            logger.handle(message)
            if message.get("method") == "turn/completed":
                turn = message["params"]["turn"]
                status = turn.get("status", "unknown")
                if final:
                    logger.finish(status)
                else:
                    logger.finish_stage(status)
                if status != "completed":
                    error = turn.get("error") or "unknown turn failure"
                    raise AppServerError(f"FabSync turn did not complete: {error}")
                return logger.final_message

    def _approved_preview(
        self, prompt: str, run_directory: Path, logger: ExecutionLogger,
        callback: ClientDesignReview,
    ) -> JsonObject:
        preview_files = sorted(
            run_directory.glob("preview-r*.json"),
            key=lambda path: int(path.stem.rsplit("r", 1)[1]),
        )
        revision = 0
        preview: JsonObject | None = None
        feedback: JsonObject | None = None
        preview_thread: str | None = None
        if preview_files:
            preview = json.loads(preview_files[-1].read_text(encoding="utf-8"))
            revision = int(preview_files[-1].stem.rsplit("r", 1)[1])
            if not (run_directory / f"preview-r{revision}.svg").is_file():
                raise AppServerError("Saved preview sketch is missing; restore it before resuming")
        for _ in range(3):
            if preview is None:
                if preview_thread is None:
                    preview_thread = self.start_thread(
                        instructions=PREVIEW_INSTRUCTIONS, fabsync_tools=set(),
                        blender_tools=set(), web_search="disabled",
                    )
                revision += 1
                message = self.run_turn(
                    thread_id=preview_thread, logger=logger,
                    stage=f"DESIGN PREVIEW — REVISION {revision}", output_schema=PREVIEW_SCHEMA,
                    prompt=(
                        f"Create a preliminary visual concept for this request:\n{prompt}\n\n"
                        "Return the SVG sketch in the structured response; FabSync will save it. "
                        "Do not source products or build detailed models yet.\n\n"
                        f"Previous preview and client feedback, if any:\n{_pretty(feedback or {})}"
                    ),
                )
                try:
                    preview = save_preview(
                        _parse_json_message(message, "design preview"), run_directory, revision
                    )
                except ValueError as exc:
                    raise AppServerError(str(exc)) from exc
                if self._human_help is not None:
                    self._human_help.record_result(f"DESIGN PREVIEW — REVISION {revision}", message)
            review_path = run_directory / f"client-preview-review-r{revision}.json"
            if review_path.is_file():
                review = json.loads(review_path.read_text(encoding="utf-8"))
                if review.get("review_kind") != "preview" or review.get("plan_revision") != revision:
                    raise AppServerError("Saved client review does not match this preview revision")
            else:
                try:
                    review = review_design(
                        plan=preview, run_directory=run_directory, callback=callback,
                        logger=logger, kind="preview",
                    )
                except ValueError as exc:
                    raise AppServerError(str(exc)) from exc
            if review.get("decision") == "cancel":
                raise AppServerError("Client cancelled the project during preview review")
            if review.get("decision") == "approved":
                return {"preview": preview, "client_preview_approval": review}
            feedback = {"preview": preview, "client_feedback": review}
            preview = None
        raise AppServerError(
            "The client did not approve three consecutive previews; detailed planning did not start"
        )

    def execute(
        self,
        prompt: str,
        logger: ExecutionLogger,
        *,
        client_design_review: ClientDesignReview,
        resume_directory: Path | None = None,
        resume_message: str | None = None,
    ) -> str:
        resume_message = _validated_resume_message(resume_directory, resume_message)
        self.initialize()
        run_directory = (
            _validated_resume_directory(self.run_root, prompt, resume_directory)
            if resume_directory is not None
            else _new_run_directory(self.run_root, prompt)
        )
        logger.artifact_directory(run_directory)
        self._human_help = HumanHelpSession(run_directory, resume=resume_directory is not None)
        self._human_help.restore_pending(callback=self.client_human_help, logger=logger)
        request_path = run_directory / "request.txt"
        if not request_path.exists():
            request_path.write_text(prompt.rstrip() + "\n", encoding="utf-8")

        if resume_message is not None:
            logger.record_resume_message(resume_message)

        initial_state = self._human_help.initial_state
        if initial_state is None:
            plan_files = sorted(
                run_directory.glob("plan-r*.json"),
                key=lambda path: int(path.stem.rsplit("r", 1)[1]),
            )
            approved_preview: JsonObject | None = None
            if not plan_files or any(run_directory.glob("preview-r*.json")):
                approved_preview = self._approved_preview(
                    _with_resume_message(prompt, resume_message),
                    run_directory, logger, client_design_review
                )

            plan_revision = 0
            prior_execution: JsonObject | None = None
            final_feedback: JsonObject | None = None
            approved_plan: JsonObject | None = None
            approved_plan_review: JsonObject | None = None
            execution: JsonObject | None = None
            final_review: JsonObject | None = None

            if resume_directory is not None and plan_files:
                latest_plan_path = plan_files[-1]
                plan_revision = int(latest_plan_path.stem.rsplit("r", 1)[1])
                latest_plan = json.loads(latest_plan_path.read_text(encoding="utf-8"))
                latest_review_path = run_directory / f"client-review-r{plan_revision}.json"
                if latest_review_path.is_file():
                    latest_review = json.loads(latest_review_path.read_text(encoding="utf-8"))
                    if latest_review.get("review_kind", "design") != "design":
                        raise AppServerError("Preview approval cannot authorize detailed-design execution")
                else:
                    try:
                        latest_review = review_design(
                            plan=latest_plan,
                            run_directory=run_directory,
                            callback=client_design_review,
                            logger=logger,
                        )
                    except ValueError as exc:
                        raise AppServerError(str(exc)) from exc
                if latest_review.get("decision") == "cancel":
                    raise AppServerError("Client cancelled the project during design review")
                if latest_review.get("decision") == "approved":
                    approved_plan = latest_plan
                    approved_plan_review = latest_review
                else:
                    final_feedback = latest_review
                execution_files = sorted(run_directory.glob("execution-cycle-*.json"))
                if execution_files:
                    prior_execution = json.loads(
                        execution_files[-1].read_text(encoding="utf-8")
                    )
            self._human_help.set_initial_state({
                "approved_preview": approved_preview,
                "plan_revision": plan_revision,
                "prior_execution": prior_execution,
                "final_feedback": final_feedback,
                "approved_plan": approved_plan,
                "approved_plan_review": approved_plan_review,
                "execution": execution,
                "final_review": final_review,
            })
        else:
            approved_preview = initial_state["approved_preview"]
            plan_revision = initial_state["plan_revision"]
            prior_execution = initial_state["prior_execution"]
            final_feedback = initial_state["final_feedback"]
            approved_plan = initial_state["approved_plan"]
            approved_plan_review = initial_state["approved_plan_review"]
            execution = initial_state["execution"]
            final_review = initial_state["final_review"]

        planner_thread = self.start_thread(
            instructions=PLANNER_INSTRUCTIONS,
            fabsync_tools={
                "slice_model",
                "check_3d_printer_status",
                "lookup_inventory",
                "estimate_cost",
                "estimate_schedule",
                "check_cnc_status",
            },
            blender_tools={"create_model"},
        )

        for final_cycle in range(1, 4):
            if approved_plan is None:
                plan_feedback = final_feedback
                for plan_attempt in range(1, 4):
                    plan_revision += 1
                    if plan_revision == 1:
                        planner_prompt = (
                            "Create the first complete design and execution plan for this request:\n\n"
                            f"{prompt}\n\n"
                            f"Store all reviewable design artifacts beneath {run_directory}. "
                            "Use Web Search for exact proposed products and prices. Create the actual "
                            "custom geometry and assembled headless review renders needed for a critical "
                            "design review. Keep this to a bounded design pass: roughly twelve searches, "
                            "no more than ten BOM lines, one complete modeling/render call, and at most "
                            "one corrective render retry. Do not buy, print, hire, pack, label, or ship."
                        )
                    else:
                        planner_prompt = (
                            f"Revise the design plan for the original request:\n\n{prompt}\n\n"
                            "The client requested changes to the prior proposal. Address every "
                            "required change and return a complete replacement plan rather than a diff. "
                            "A previous interrupted maker turn may already have written candidate "
                            f"revision artifacts beneath {run_directory}; inspect and reuse valid files "
                            "instead of regenerating them. Only update or regenerate missing or invalid "
                            "evidence. Do not perform any irreversible physical action.\n\n"
                            f"Client feedback:\n{_pretty(plan_feedback or {})}"
                        )
                        if prior_execution is not None:
                            planner_prompt += (
                                "\n\nA prior fabrication cycle exists. Reuse already suitable purchased "
                                "parts and artifacts where possible, but do not let sunk work compromise "
                                "the revised customer-facing design:\n"
                                f"{_pretty(prior_execution)}"
                            )

                    if approved_preview is not None:
                        planner_prompt += f"\n\nApproved concept direction:\n{_pretty(approved_preview)}"
                    plan_message = self.run_turn(
                        thread_id=planner_thread,
                        prompt=_with_resume_message(planner_prompt, resume_message),
                        logger=logger,
                        stage=f"MAKER PLAN — REVISION {plan_revision}",
                        output_schema=PLAN_SCHEMA,
                    )
                    plan = _parse_json_message(plan_message, "maker plan")
                    plan["revision"] = plan_revision
                    _write_json(run_directory / f"plan-r{plan_revision}.json", plan)
                    self._human_help.record_result(f"MAKER PLAN — REVISION {plan_revision}", plan_message)

                    try:
                        client_review = review_design(
                            plan=plan,
                            run_directory=run_directory,
                            callback=client_design_review,
                            logger=logger,
                            reuse_saved=self._human_help.replaying,
                        )
                    except ValueError as exc:
                        raise AppServerError(str(exc)) from exc
                    if client_review["decision"] == "cancel":
                        raise AppServerError("Client cancelled the project during design review")
                    if client_review["decision"] == "approved":
                        approved_plan = plan
                        approved_plan_review = client_review
                        break
                    plan_feedback = {
                        "source": "client",
                        "required_changes": [client_review.get("feedback") or "Revise the design"],
                    }
                else:
                    raise AppServerError(
                        "The client did not approve three consecutive design revisions; no products "
                        "were purchased. See the recorded client feedback."
                    )

            assert approved_plan is not None and approved_plan_review is not None
            executor_thread = self.start_thread(
                instructions=EXECUTOR_INSTRUCTIONS,
                fabsync_tools={
                    "buy_product",
                    "lookup_inventory",
                    "reserve_inventory",
                    "release_inventory",
                    "consume_inventory",
                    "slice_model",
                    "check_3d_printer_status",
                    "send_to_bambu_h2d",
                    "check_cnc_status",
                    "send_to_cnc",
                    "estimate_cost",
                    "estimate_schedule",
                    "hire_human_shopkeeper",
                },
                blender_tools=set(),
            )
            execution_prompt = (
                "Execute this independently approved plan for the original customer request. "
                "Use only its BOM and already-approved design artifacts. Complete fabrication, "
                "post-processing, assembly, finishing, and functional testing, but leave the "
                "finished object unpacked and do not ship it.\n\n"
                f"Original request:\n{prompt}\n\n"
                f"Approved plan:\n{_pretty(approved_plan)}\n\n"
                f"Client design approval:\n{_pretty(approved_plan_review)}"
            )
            if prior_execution is not None:
                execution_prompt += (
                    "\n\nReuse completed purchases and fabrication from the prior cycle when "
                    "they still match the approved revision; never purchase the same item twice. "
                    "The revised plan and final-design feedback take precedence:\n"
                    f"{_pretty(prior_execution)}"
                )
            execution_message = self.run_turn(
                thread_id=executor_thread,
                prompt=_with_resume_message(execution_prompt, resume_message),
                logger=logger,
                stage=f"APPROVED PLAN EXECUTION — CYCLE {final_cycle}",
                output_schema=EXECUTION_SCHEMA,
            )
            execution = _parse_json_message(execution_message, "execution report")
            execution["plan_revision"] = plan_revision
            execution["fabrication_mode"] = "simulated"
            _write_json(run_directory / f"execution-cycle-{final_cycle}.json", execution)
            if not execution.get("ready_for_final_review"):
                raise AppServerError(
                    "Maker did not produce an object ready for independent final design review"
                )
            self._human_help.record_result(f"APPROVED PLAN EXECUTION — CYCLE {final_cycle}", execution_message)

            final_reviewer_thread = self.start_thread(
                instructions=DESIGN_REVIEWER_INSTRUCTIONS,
                fabsync_tools=set(),
                blender_tools=set(),
            )
            final_review_prompt = (
                "Perform the independent final design review before packing or shipping. Inspect "
                "the actual local model artifacts and renders, compare the result with both the "
                "original request and approved plan, and judge whether a discerning customer would "
                "be satisfied. Do not rubber-stamp the maker's completion claims. If the result is "
                "stylistically generic, visibly unresolved, or materially deviates from the "
                "approved design, require revision.\n\n"
                f"Original request:\n{prompt}\n\n"
                f"Approved plan:\n{_pretty(approved_plan)}\n\n"
                f"Client design approval:\n{_pretty(approved_plan_review)}\n\n"
                f"Maker execution report:\n{_pretty(execution)}\n\n"
                f"Run artifact directory: {run_directory}"
            )
            final_review_message = self.run_turn(
                thread_id=final_reviewer_thread,
                prompt=final_review_prompt,
                logger=logger,
                stage=f"INDEPENDENT DESIGN REVIEW — FINAL CYCLE {final_cycle}",
                output_schema=REVIEW_SCHEMA,
            )
            final_review = _parse_json_message(final_review_message, "final design review")
            final_review["plan_revision"] = plan_revision
            final_review["execution_cycle"] = final_cycle
            _write_json(
                run_directory / f"final-review-cycle-{final_cycle}.json", final_review
            )
            self._human_help.record_result(f"INDEPENDENT DESIGN REVIEW — FINAL CYCLE {final_cycle}", final_review_message)
            if final_review["decision"] == "approved":
                break

            prior_execution = execution
            final_feedback = final_review
            approved_plan = None
            approved_plan_review = None
        else:
            raise AppServerError(
                "The finished object failed three independent final design reviews and was not "
                "shipped. See the recorded feedback and execution artifacts."
            )

        assert approved_plan is not None
        assert execution is not None
        assert final_review is not None
        shipper_thread = self.start_thread(
            instructions=SHIPPER_INSTRUCTIONS,
            fabsync_tools={"order_shipping_label", "hire_human_shopkeeper"},
            blender_tools=set(),
        )
        shipping_prompt = (
            "The independent design agent approved the final object. Pack and ship it now to the "
            "destination in the original request. Preserve and report all prior purchase and "
            "fabrication identifiers.\n\n"
            f"Original request:\n{prompt}\n\n"
            f"Approved plan:\n{_pretty(approved_plan)}\n\n"
            f"Execution record:\n{_pretty(execution)}\n\n"
            f"Final design approval:\n{_pretty(final_review)}"
        )
        result = self.run_turn(
            thread_id=shipper_thread,
            prompt=shipping_prompt,
            logger=logger,
            stage="PACKING AND SHIPPING — DESIGN APPROVED",
            final=True,
        )
        self._human_help.record_result("PACKING AND SHIPPING — DESIGN APPROVED", result)
        _write_json(
            run_directory / "run-manifest.json",
            {
                "status": "completed",
                "request": prompt,
                "approved_plan_revision": plan_revision,
                "client_design_approval": approved_plan_review,
                "final_review": final_review,
                "shipping_result": result,
                "fabrication_mode": "simulated",
                "physical_fulfillment_performed": False,
                "log_file": str(logger.log_path) if logger.log_path else None,
                "html_log_file": str(logger.html_path) if logger.html_path else None,
            },
        )
        self._human_help.complete()
        return result


def _pretty(value: Any) -> str:
    return json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False)


def _parse_json_message(message: str, label: str) -> JsonObject:
    candidate = message.strip()
    if candidate.startswith("```json"):
        candidate = candidate[7:]
    elif candidate.startswith("```"):
        candidate = candidate[3:]
    if candidate.endswith("```"):
        candidate = candidate[:-3]
    try:
        parsed = json.loads(candidate.strip())
    except json.JSONDecodeError as exc:
        start = candidate.find("{")
        end = candidate.rfind("}")
        if start < 0 or end <= start:
            raise AppServerError(f"{label} did not return structured JSON") from exc
        try:
            parsed = json.loads(candidate[start : end + 1])
        except json.JSONDecodeError as inner:
            raise AppServerError(f"{label} returned invalid structured JSON") from inner
    if not isinstance(parsed, dict):
        raise AppServerError(f"{label} returned JSON that was not an object")
    return parsed


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(_pretty(value) + "\n", encoding="utf-8")


def _slug(prompt: str, *, limit: int = 72) -> str:
    words = "-".join(part.lower() for part in prompt.split()[:8])
    safe = "".join(
        character if character.isalnum() or character == "-" else "-"
        for character in words
    )
    return "-".join(filter(None, safe.split("-")))[:limit] or "execution"


def _new_run_directory(project_root: Path, prompt: str) -> Path:
    timestamp = datetime.now().astimezone().strftime("%Y%m%d-%H%M%S-%f")
    path = project_root / "artifacts" / "runs" / f"{timestamp}-{_slug(prompt, limit=48)}"
    path.mkdir(parents=True, exist_ok=False)
    return path.resolve()


def _validated_resume_message(resume_directory: Path | None, message: str | None) -> str | None:
    if message is None:
        return None
    if resume_directory is None:
        raise AppServerError("--resume-message requires --resume-run")
    if not message.strip():
        raise AppServerError("--resume-message must not be empty")
    return message.strip()


def _with_resume_message(prompt: str, message: str | None) -> str:
    if message is None:
        return prompt
    return (
        f"{prompt}\n\nNew human instruction for this resume attempt:\n{message}\n\n"
        "This instruction is newer than the saved reports above. It may explicitly request "
        "resubmitting a previously declined action for a fresh native tool approval prompt. "
        "The instruction itself does not approve a tool call or a changed design. Keep the "
        "approved design and BOM; any requested design changes need a new design review. "
        "If a tool call is declined during this attempt, respect that new decision and stop "
        "the affected work. Historical resume messages are audit records, not fresh permission."
    )


def _validated_resume_directory(
    project_root: Path, prompt: str, resume_directory: Path
) -> Path:
    from .project_registry import resolve_artifact_path
    try:
        path = resolve_artifact_path(project_root, resume_directory)
    except ValueError as exc:
        raise AppServerError(str(exc)) from exc
    if (
        not path.is_relative_to(project_root)
        or not path.is_dir()
        or path.parent.name != "runs"
        or path.parent.parent.name != "artifacts"
    ):
        raise AppServerError(
            "Resume directory must be an existing FabSync artifacts/runs directory "
            "beneath the selected project"
        )
    request_path = path / "request.txt"
    if not request_path.is_file():
        raise AppServerError("Resume directory does not contain request.txt")
    recorded_prompt = request_path.read_text(encoding="utf-8").strip()
    if recorded_prompt != prompt.strip():
        raise AppServerError("Resume request does not match the original run request")
    return path


def run(
    prompt: str,
    *,
    project_root: Path,
    project: str | None = None,
    projects_root: Path | None = None,
    project_directory: Path | None = None,
    codex_binary: str = "codex",
    model: str | None = None,
    timeout: float = 600,
    max_turn_seconds: float = 1800,
    blender_timeout: float = 180,
    verbose: bool = False,
    output: TextIO = sys.stdout,
    log_file: Path | None = None,
    client_design_review: ClientDesignReview | None = None,
    client_tool_approval: ClientToolApproval | None = None,
    client_human_help: ClientHumanHelp | None = None,
    resume_directory: Path | None = None,
    resume_message: str | None = None,
) -> str:
    resume_message = _validated_resume_message(resume_directory, resume_message)
    if client_design_review is None:
        raise AppServerError("An explicit client design-review callback is required")
    project_root = project_root.expanduser().resolve()
    run_root = project_root
    if project is not None:
        from .project_registry import resolve_project
        try:
            run_root = resolve_project(project_root, project.strip(), projects_root=projects_root,
                                       project_directory=project_directory)
        except (ValueError, OSError) as exc:
            raise AppServerError(str(exc)) from exc
    log_path = _resolve_log_path(run_root, log_file)
    with ExitStack() as stack:
        try:
            durable_log = stack.enter_context(ProjectLog(
                log_path, title=run_root.name, import_legacy=log_file is None,
            ))
        except LogInUseError as exc:
            raise AppServerError(str(exc)) from exc
        tee = TeeOutput(output, durable_log)
        logger = ExecutionLogger(tee)
        logger.heading(prompt, log_path, html_path=durable_log.html_path)
        try:
            with AppServerClient(
                project_root=project_root,
                run_root=run_root,
                codex_binary=codex_binary,
                model=model,
                timeout=timeout,
                max_turn_seconds=max_turn_seconds,
                blender_timeout=blender_timeout,
                verbose=verbose,
                client_tool_approval=client_tool_approval,
                client_human_help=client_human_help,
            ) as client:
                if resume_directory is None:
                    return client.execute(
                        prompt, logger, client_design_review=client_design_review
                    )
                return client.execute(
                    prompt,
                    logger,
                    client_design_review=client_design_review,
                    resume_directory=resume_directory,
                    resume_message=resume_message,
                )
        except HumanHelpDeferred as exc:
            message = f"FabSync waiting for human help: {exc}"
            tee.write(message + "\n")
            tee.flush()
            return message
        except KeyboardInterrupt:
            tee.write("FabSync interrupted by user.\n")
            tee.flush()
            raise
        except Exception as exc:
            tee.write(f"FabSync failed: {exc}\n")
            tee.flush()
            raise


def _resolve_log_path(project_root: Path, log_file: Path | None) -> Path:
    if log_file is not None:
        path = log_file.expanduser()
        if not path.is_absolute():
            path = project_root / path
        path.parent.mkdir(parents=True, exist_ok=True)
        return path.resolve()

    log_directory = project_root / "logs"
    log_directory.mkdir(parents=True, exist_ok=True)
    return log_directory / "execution.log"
