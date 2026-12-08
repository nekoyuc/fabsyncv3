"""Self-contained HTML presentation of the complete plain-text execution ledger."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from hashlib import sha256
from html import escape
import json
from pathlib import Path
import re
from urllib.parse import quote


@dataclass
class _Block:
    start: int
    end: int
    kind: str
    label: str
    attempt: int


_TOKEN = re.compile(
    r'"(?:[^"\\]|\\.)*"|\b(?:true|false|null)\b|'
    r'(?<![\w.])-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?'
)
_IMPORTANT = re.compile(
    r'"(?:decision|feedback|required_changes|blocking_issues|unresolved_choices|'
    r'deviations|ready_for_final_review)"\s*:'
)
_DECLINED = re.compile(r'"decision"\s*:\s*"(?:declined|revise|cancel|cancelled)"')
_CHECKPOINTS = {"attention", "decision", "declined", "decision-pending", "error"}


@lru_cache(maxsize=2)
def _asset(suffix: str) -> str:
    return Path(__file__).with_suffix(suffix).read_text(encoding="utf-8")


def _blocks(lines: list[str]) -> list[_Block]:
    if not lines:
        return []
    starts = {0: ("index", "Original log records", 0)}
    attempt = 0
    tool_number = ""
    expect_heading = False
    in_final = False
    for i, line in enumerate(lines):
        s = line.rstrip("\r\n")
        kind = label = None
        if s.startswith(("FabSync attempt: ", "SOURCE: ")):
            if s.startswith("FabSync attempt: ") and expect_heading:
                # The imported file's SOURCE boundary already opens its first attempt.
                continue
            attempt += 1
            detail = s.split(": ", 1)[1]
            if s.startswith("SOURCE: "):
                match = re.match(r"(\d{4})(\d{2})(\d{2})-(\d{2})(\d{2})(\d{2})", detail)
                if match:
                    year, month, day, hour, minute, second = match.groups()
                    detail = f"{year}-{month}-{day} {hour}:{minute}:{second}"
            else:
                detail = re.sub(r"(T\d{2}:\d{2}:\d{2})\.\d+", r"\1", detail)
            index = i
            if s.startswith("SOURCE: ") and i and lines[i - 1].strip() == "=" * 80:
                index -= 1
            starts[index] = ("attempt", f"Attempt {attempt:02d} · {detail}", attempt)
            tool_number = ""
            expect_heading = True
            in_final = False
            continue
        if s.startswith("FabSync execution"):
            if not expect_heading:
                attempt += 1
                starts[i] = ("attempt", f"Attempt {attempt:02d}", attempt)
                tool_number = ""
                in_final = False
            expect_heading = False
        elif s.startswith("=== ") and s.endswith(" ==="):
            kind, label = "stage", s[4:-4]
            in_final = False
        elif match := re.match(r"\[(\d+)\] CALL (.+)", s):
            tool_number, tool_name = match.groups()
            kind, label = "tool", f"Tool {tool_number} · {tool_name}"
        elif s.startswith("    arguments: "):
            kind, label = "payload", f"Input arguments · tool {tool_number}"
        elif s.startswith("    action: "):
            kind, label = "payload", f"Action details · tool {tool_number}"
        elif s.startswith("    COMPLETED: "):
            kind, label = "result", f"Tool response · {tool_number} · completed"
        elif s.startswith("    FAILED: "):
            kind, label = "error", f"Tool response · {tool_number} · failed"
        elif s == "TOOL APPROVAL":
            kind, label = "attention", f"Human approval request · tool {tool_number}"
        elif s.startswith("Tool approval response: "):
            kind, label = "decision-pending", "Human tool decision"
        elif s.startswith("Client response: "):
            kind, label = "decision-pending", "Client design decision"
        elif s.startswith("New human resume instruction:"):
            kind, label = "attention", "Human resume instruction"
        elif s.startswith(("HUMAN HELP —", "Human help pending:", "FabSync waiting for human help:")):
            kind, label = "attention", "Human assistance needed"
        elif s.startswith("Human help answered:"):
            kind, label = "result", "Human assistance response"
        elif s.startswith(("FabSync failed:", "FabSync interrupted")):
            kind, label = "error", "Attempt stopped"
        elif s == "FabSync result":
            kind, label = "outcome", "Final response · original wording"
            in_final = True
        elif s.endswith(" result") and not s.startswith(" "):
            kind, label = "stage-result", "Stage result · full response"
        elif s.startswith("Stage status:"):
            kind, label = "status", "Stage completion status"
        elif s.startswith("Turn status:"):
            kind, label = "status", "Model turn status"
        elif s.startswith("[") and ("last activity " in s or "Activity timeout " in s):
            kind, label = "activity", "Activity updates"
        elif in_final and re.match(r"^(?:\*\*)?(?:What|Which|Where|When|How|Could|Can|Please)\b", s):
            kind, label = "attention", "Question or request in final response"
        if kind:
            starts[i] = (kind, label, attempt)

    result: list[_Block] = []
    positions = sorted(starts)
    for index, start in enumerate(positions):
        kind, label, at = starts[start]
        end = positions[index + 1] if index + 1 < len(positions) else len(lines)
        if kind == "decision-pending":
            body = "".join(lines[start:end]).split(": ", 1)[1]
            try:
                value, _ = json.JSONDecoder().raw_decode(body)
                decision = value.get("decision") if isinstance(value, dict) else None
            except json.JSONDecodeError:
                decision = None  # Partial or malformed records still render in full.
            if decision == "approved":
                kind, label = "decision", f"{label} · approved"
            elif decision in {"declined", "revise", "cancel", "cancelled"}:
                kind, label = "declined", f"{label} · {decision}"
        if result and kind == "activity" and result[-1].kind == kind and result[-1].attempt == at:
            result[-1].end = end
        else:
            result.append(_Block(start, end, kind, label, at))
    return result


def _syntax(value: str, enabled: bool) -> str:
    if not enabled:
        return escape(value)
    output: list[str] = []
    previous = 0
    for match in _TOKEN.finditer(value):
        output.append(escape(value[previous:match.start()]))
        token = match.group()
        if token.startswith('"'):
            kind = "key" if value[match.end():].lstrip().startswith(":") else "string"
        elif token in {"true", "false", "null"}:
            kind = "literal"
        else:
            kind = "number"
        output.append(f'<span class="syntax-{kind}">{escape(token)}</span>')
        previous = match.end()
    output.append(escape(value[previous:]))
    return "".join(output)


def _source_rows(lines: list[str], block: _Block) -> str:
    output = []
    for i in range(block.start, block.end):
        value = lines[i]
        classes = ["line"]
        if _IMPORTANT.search(value):
            classes.append("important-field")
        if _DECLINED.search(value):
            classes.append("attention-line")
        is_json = value.lstrip().startswith(('"', "{", "}", "[", "]")) or block.kind in {
            "payload", "result", "decision", "declined", "stage-result",
        }
        # A character reference preserves CR through HTML newline normalization.
        content = _syntax(value, is_json).replace("\r", "&#13;")
        output.append(
            f'<div class="{" ".join(classes)}" id="L{i + 1}">'
            f'<a class="gutter" href="#L{i + 1}" aria-label="Source line {i + 1}">{i + 1}</a>'
            f'<code class="source">{content}</code></div>'
        )
    return "\n".join(output)


def render_html_log(text: str, *, title: str, log_filename: str) -> str:
    """Preserve all source text while adding hierarchy, color and navigation."""
    # Split on LF only; arbitrary Unicode line separators inside payloads are data.
    pieces = text.split("\n")
    lines = [piece + "\n" for piece in pieces[:-1]]
    if pieces[-1]:
        lines.append(pieces[-1])
    blocks = _blocks(lines)
    attempts = [block for block in blocks if block.kind == "attempt"]
    stages = [block for block in blocks if block.kind == "stage"]
    digest = sha256(text.encode("utf-8")).hexdigest()
    safe_title = escape(title)
    nav = []
    for block in attempts:
        nav.append(f'<a class="attempt-link" href="#attempt-{block.attempt}">{escape(block.label)}</a>')
        for stage in stages:
            if stage.attempt == block.attempt:
                nav.append(f'<a class="stage-link" href="#stage-{stage.start + 1}">{escape(stage.label.title())}</a>')

    output = [f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="source-sha256" content="{digest}">
<title>{safe_title} · Execution log</title><style>{_asset('.css')}</style></head><body>
<aside class="rail"><div class="brand">FABSYNC</div><p class="rail-note">{safe_title}<br>Project execution record</p>
<div class="nav-title">Visual key</div><div class="legend"><span class="human">Human attention / decisions</span><span class="failure">Failures / stopped attempts</span><span class="recorded">Recorded approval</span><span class="routine">Routine activity / payloads</span></div>
<div class="nav-title">Attempts &amp; stages</div><nav aria-label="Attempts and stages">{''.join(nav)}</nav></aside>
<main class="shell"><div class="toolbar" aria-label="Log navigation"><button id="previous" type="button">← Previous checkpoint</button><button id="next" type="button">Next checkpoint →</button><button id="latest" type="button">Latest event ↓</button>
<form id="line-form"><label for="line-number">Source line</label><input id="line-number" type="number" min="1" max="{max(1, len(lines))}" required aria-label="Source line number"><button type="submit">Go</button></form><span id="navigation-status" class="notice" aria-live="polite"></span></div>
<header class="intro"><div class="eyebrow">Full execution record</div><h1>{safe_title}</h1><p class="description">All log records, payloads and decisions in their original order. Reload this page for the latest records. Respond to approval requests in the terminal.</p><div class="facts"><span><strong>{len(attempts)}</strong> attempts</span><span><strong>{len(stages)}</strong> stages</span><span><strong>{len(lines):,}</strong> source lines</span><a href="{escape(quote(log_filename))}">Original .log ↗</a></div></header>''']
    stage_open = attempt_open = False
    stage_counts: Counter[int] = Counter()
    for block in blocks:
        if block.kind == "attempt":
            if stage_open:
                output.append("</section>")
                stage_open = False
            if attempt_open:
                output.append("</section>")
            attempt_open = True
            output.append(
                f'<section class="attempt" id="attempt-{block.attempt}">'
                f'<header class="attempt-heading"><div class="eyebrow">Recorded attempt {block.attempt:02d}</div>'
                f'<h2>{escape(block.label)}</h2></header>'
            )
        elif block.kind == "stage":
            if stage_open:
                output.append("</section>")
            stage_open = True
            stage_counts[block.attempt] += 1
            output.append(
                f'<section class="stage" id="stage-{block.start + 1}"><header class="stage-heading">'
                f'<div class="eyebrow">Stage {stage_counts[block.attempt]:02d} · Attempt {block.attempt:02d}</div>'
                f'<h3>{escape(block.label.title())}</h3></header>'
            )
        checkpoint = block.kind in _CHECKPOINTS or (
            block.kind == "stage" and block.label.startswith("CLIENT ")
        )
        css_class = "boundary" if block.kind in {"stage", "attempt"} else block.kind
        output.append(
            f'<article class="block {css_class}" data-kind="{block.kind}" '
            f'data-checkpoint="{str(checkpoint).lower()}" aria-label="{escape(block.label)}">'
            f'<header class="block-heading"><span class="block-title">{escape(block.label)}</span>'
            f'<a href="#L{block.start + 1}">L{block.start + 1}–{block.end}</a></header>'
            f'<div class="source-lines">{_source_rows(lines, block)}</div></article>'
        )
    if stage_open:
        output.append("</section>")
    if attempt_open:
        output.append("</section>")
    output.append(
        '<footer class="footer"><p>Source text is preserved in full. Labels outside the source column '
        'are presentation aids. Earlier requests and decisions remain part of the recorded history.</p>'
        f'<p>Source SHA-256: <code>{digest}</code></p></footer></main>'
        f'<script>{_asset(".js")}</script></body></html>'
    )
    return "\n".join(output)
