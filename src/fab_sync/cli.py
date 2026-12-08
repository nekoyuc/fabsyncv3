"""Command-line entry point for FabSync."""

from __future__ import annotations

import argparse
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path

from .app_server import AppServerError, run


def _console_design_review(plan: dict[str, object], run_directory: Path) -> dict[str, str]:
    del run_directory
    label = "preview direction" if plan.get("review_kind") == "preview" else "detailed design"
    while True:
        try:
            answer = input(f"Client {label} decision [approve/revise/cancel]: ").strip().lower()
        except EOFError as exc:
            raise AppServerError(
                "Client design approval requires an interactive terminal; resume the run "
                "interactively to review the saved proposal"
            ) from exc
        if answer in {"approve", "approved"}:
            return {"decision": "approved", "feedback": ""}
        if answer in {"revise", "revision"}:
            try:
                feedback = input("Required design changes: ").strip()
            except EOFError as exc:
                raise AppServerError("Client revision feedback is required") from exc
            if feedback:
                return {"decision": "revise", "feedback": feedback}
            print("Please describe the required changes.", file=sys.stderr)
            continue
        if answer in {"cancel", "stop"}:
            return {"decision": "cancel", "feedback": "Client cancelled the project."}
        print("Enter approve, revise, or cancel.", file=sys.stderr)


def _console_tool_approval(request: dict[str, object]) -> str:
    metadata = request.get("_meta") or {}
    arguments = metadata.get("tool_params") or {}
    if arguments.get("operation") == "accept_quote" and isinstance(arguments.get("quote"), dict):
        quote = arguments["quote"]
        print(f"Accept shop quotation {quote.get('quote_id', '')}: "
              f"{quote.get('total', '')} {quote.get('currency', '')}")
        print(f"Scope: {quote.get('scope', '')}")
        print(f"Pricing basis: {quote.get('pricing_basis', '')}; "
              f"excludes: {', '.join(str(value) for value in quote.get('exclusions', []))}")
    if all(key in arguments for key in ("unit_price", "quantity", "currency")):
        try:
            price = Decimal(str(arguments["unit_price"])).quantize(Decimal("0.01"))
            total = price * Decimal(str(arguments["quantity"]))
            print(f"Listed line total: {total:.2f} {arguments['currency']} (before additional charges)")
        except (InvalidOperation, ValueError):
            pass
    while True:
        try:
            answer = input("Tool decision [approve/decline/cancel]: ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            print("\nTool call cancelled; no approval was supplied.", file=sys.stderr)
            return "cancelled"
        if answer in {"approve", "approved", "accept"}:
            return "approved"
        if answer in {"decline", "declined", "deny", "reject"}:
            return "declined"
        if answer in {"cancel", "cancelled", "stop"}:
            return "cancelled"
        print("Enter approve, decline, or cancel.", file=sys.stderr)


def _console_human_help(request: dict[str, object]) -> str | None:
    del request  # The logger already displayed the question and context.
    while True:
        try:
            answer = input("Your response, or /later to save and leave: ").strip()
        except (EOFError, KeyboardInterrupt):
            return None
        if answer == "/later":
            return None
        if answer:
            return answer
        print("Please provide a response or enter /later.", file=sys.stderr)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="fab-sync",
        description="Execute a natural-language fabrication and delivery request with Codex.",
    )
    parser.add_argument("prompt", nargs="+", help="The fabrication-and-delivery request.")
    parser.add_argument("--model", help="Optional Codex model override.")
    parser.add_argument("--codex-binary", default="codex")
    parser.add_argument(
        "--timeout", type=float, default=600,
        help="Maximum seconds without model/tool activity; also bounds startup requests (default: 600).",
    )
    parser.add_argument(
        "--max-turn-seconds", type=float, default=1800,
        help="Maximum total seconds per AI turn, even with activity (default: 1800).",
    )
    parser.add_argument(
        "--blender-timeout", type=float, default=180,
        help="Maximum seconds for a headless Blender process (default: 180).",
    )
    parser.add_argument("--fabsync-root", "--project-root", dest="project_root", type=Path,
                        default=Path.cwd(), help="FabSync root containing knowledge and shared state.")
    location = parser.add_mutually_exclusive_group()
    location.add_argument("--projects-root", type=Path, help="External parent folder for named projects.")
    location.add_argument("--project-dir", type=Path, help="Exact external project folder; register or rebind it locally.")
    parser.add_argument(
        "--project",
        required=True,
        help=(
            "Use a registered external project or create one under the configured external root; "
            "use one lowercase hyphenated name for related runs."
        ),
    )
    parser.add_argument(
        "--log-file",
        type=Path,
        help=(
            "Append to this log and its HTML companion instead of the project's "
            "logs/execution.log and execution.html. Relative paths are beneath the project."
        ),
    )
    parser.add_argument(
        "--resume-run",
        type=Path,
        help="Resume an interrupted preview or detailed-design run from an artifacts/runs directory.",
    )
    parser.add_argument(
        "--resume-message",
        help="New guidance for this resume attempt; does not grant design or tool approval.",
    )
    parser.add_argument("--verbose", action="store_true", help="Show App Server diagnostics.")
    return parser


def main(argv: list[str] | None = None) -> None:
    args = build_parser().parse_args(argv)
    prompt = " ".join(args.prompt).strip()
    try:
        run(
            prompt,
            project_root=args.project_root,
            project=args.project,
            projects_root=args.projects_root,
            project_directory=args.project_dir,
            codex_binary=args.codex_binary,
            model=args.model,
            timeout=args.timeout,
            max_turn_seconds=args.max_turn_seconds,
            blender_timeout=args.blender_timeout,
            verbose=args.verbose,
            log_file=args.log_file,
            client_design_review=_console_design_review,
            client_tool_approval=_console_tool_approval,
            client_human_help=_console_human_help,
            resume_directory=args.resume_run,
            resume_message=args.resume_message,
        )
    except (AppServerError, KeyError) as exc:
        print(f"FabSync failed: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc


if __name__ == "__main__":
    main()
