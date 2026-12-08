"""Save an early visual concept before sourcing or detailed modeling."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from xml.etree import ElementTree


SVG_NAMESPACE = "{http://www.w3.org/2000/svg}"
SVG_ELEMENTS = {
    SVG_NAMESPACE + name for name in (
        "svg", "g", "path", "rect", "circle", "ellipse", "line", "polyline",
        "polygon", "text", "tspan", "title", "desc",
    )
}


def save_preview(preview: dict[str, Any], directory: Path, revision: int) -> dict[str, Any]:
    svg = preview.get("sketch_svg")
    if not isinstance(svg, str) or not svg.strip() or len(svg) > 50_000:
        raise ValueError("Preview needs a compact SVG sketch (at most 50,000 characters)")
    if "<!DOCTYPE" in svg.upper() or "<!ENTITY" in svg.upper():
        raise ValueError("Preview SVG must be self-contained")
    try:
        root = ElementTree.fromstring(svg)
    except ElementTree.ParseError as exc:
        raise ValueError("Preview sketch is not valid SVG XML") from exc
    if root.tag != SVG_NAMESPACE + "svg" or not root.get("viewBox"):
        raise ValueError("Preview SVG needs the SVG namespace and a viewBox")
    for element in root.iter():
        if element.tag not in SVG_ELEMENTS:
            raise ValueError("Preview SVG must use simple shapes and text only")
        for key, value in element.attrib.items():
            if (
                key.lower().startswith("on") or key.lower().endswith("href")
                or key == "style" or "url(" in value.lower()
            ):
                raise ValueError("Preview SVG must use inline attributes without scripts or references")
    title = root.find(SVG_NAMESPACE + "title")
    if title is None or not (title.text or "").strip():
        raise ValueError("Preview SVG needs a descriptive title")
    for field in ("plan_title", "summary"):
        if not isinstance(preview.get(field), str) or not preview[field].strip():
            raise ValueError(f"Preview needs {field}")
    if not isinstance(preview.get("design"), dict):
        raise ValueError("Preview needs a design description")
    for field in ("assumptions", "unresolved_choices"):
        if not isinstance(preview.get(field), list) or any(
            not isinstance(value, str) for value in preview[field]
        ):
            raise ValueError(f"Preview needs a list of {field}")

    directory.mkdir(parents=True, exist_ok=True)
    sketch_path = directory / f"preview-r{revision}.svg"
    sketch_path.write_text(svg + "\n", encoding="utf-8")
    recorded = {key: value for key, value in preview.items() if key != "sketch_svg"}
    recorded.update(
        revision=revision, review_kind="preview", review_artifacts=[str(sketch_path.resolve())]
    )
    (directory / f"preview-r{revision}.json").write_text(
        json.dumps(recorded, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return recorded
