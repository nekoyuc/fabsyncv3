"""Small ReportLab helpers for placing, dimensioning, and labeling technical views.

Page coordinates are in PDF points, with the origin at the lower left. Fitted
geometry uses its original drawing-plane units. Images use normalized 0–1
coordinates from their lower left, including Blender's camera-view convention.
"""

from dataclasses import dataclass
from math import hypot, isfinite

from reportlab.lib.colors import HexColor
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics


INK = "#24353C"
Point = tuple[float, float]
Bounds = tuple[float, float, float, float]


@dataclass(frozen=True)
class View:
    """Map geometry or normalized image coordinates into fitted page bounds."""

    bounds: Bounds
    source: Bounds

    def point(self, point: Point) -> Point:
        left, bottom, right, top = self.bounds
        x_min, y_min, x_max, y_max = self.source
        x, y = point
        return (
            left + (x - x_min) * (right - left) / (x_max - x_min),
            bottom + (y - y_min) * (top - bottom) / (y_max - y_min),
        )


def _size(bounds: Bounds) -> Point:
    left, bottom, right, top = bounds
    width, height = right - left, top - bottom
    if not all(isfinite(value) for value in (*bounds, width, height)) or width <= 0 or height <= 0:
        raise ValueError("Bounds need finite left, bottom, right, and top with positive width and height.")
    return width, height


def _fit(width: float, height: float, bounds: Bounds) -> Bounds:
    area_width, area_height = _size(bounds)
    left, bottom, _, _ = bounds
    scale = min(area_width / width, area_height / height)
    fitted_width, fitted_height = width * scale, height * scale
    x = left + (area_width - fitted_width) / 2
    y = bottom + (area_height - fitted_height) / 2
    return x, y, x + fitted_width, y + fitted_height


def fit_geometry(extents: Bounds, bounds: Bounds) -> View:
    """Fit 2D source geometry at a common scale on both axes."""
    width, height = _size(extents)
    return View(_fit(width, height, bounds), extents)


def place_image(pdf, image, bounds: Bounds) -> View:
    """Fit a local raster or ImageReader without cropping or changing aspect."""
    reader = image if isinstance(image, ImageReader) else ImageReader(str(image))
    width, height = reader.getSize()
    fitted = _fit(width, height, bounds)
    x, y, right, top = fitted
    pdf.drawImage(reader, x, y, right - x, top - y, mask="auto")
    return View(fitted, (0, 0, 1, 1))


def line(pdf, start: Point, end: Point, *, color=INK, width=0.8, dash=()):
    pdf.saveState()
    try:
        pdf.setStrokeColor(HexColor(color))
        pdf.setLineWidth(width)
        pdf.setDash(dash)
        pdf.line(*start, *end)
    finally:
        pdf.restoreState()


def _arrow(pdf, tip: Point, tail: Point, color, width=0.6):
    dx, dy = tip[0] - tail[0], tip[1] - tail[1]
    length = hypot(dx, dy)
    if not length:
        return
    ux, uy = dx / length, dy / length
    x, y = tip[0] - 4 * ux, tip[1] - 4 * uy
    line(pdf, (x - 1.6 * uy, y + 1.6 * ux), tip, color=color, width=width)
    line(pdf, (x + 1.6 * uy, y - 1.6 * ux), tip, color=color, width=width)


def text(pdf, point: Point, label, *, size=10, color=INK, bold=False, align="left"):
    draw = {"left": pdf.drawString, "center": pdf.drawCentredString, "right": pdf.drawRightString}
    if align not in draw:
        raise ValueError("Text alignment must be left, center, or right.")
    pdf.saveState()
    try:
        pdf.setFont("Helvetica-Bold" if bold else "Helvetica", size)
        pdf.setFillColor(HexColor(color))
        draw[align](*point, label)
    finally:
        pdf.restoreState()


def leader(pdf, anchor: Point, end: Point, label, *, color=INK, size=9, align="left"):
    """Place a label next to a leader whose arrow tip lands exactly at anchor."""
    if align not in {"left", "right"}:
        raise ValueError("Leader alignment must be left or right.")
    line(pdf, anchor, end, color=color, width=0.6)
    _arrow(pdf, anchor, end, color)
    gap = 4 if align == "left" else -4
    text(pdf, (end[0] + gap, end[1] - size * 0.3), label, size=size, color=color, align=align)


def dimension(pdf, first: Point, second: Point, at: float, label, *,
              axis="horizontal", color=INK, size=9):
    """Draw witness lines and a labeled span, using a source-derived label.

    Set at to the page y for a horizontal dimension or page x for a vertical
    dimension. Endpoints are page positions. The label carries the applicable
    value and units from the source, independent of printed scale.
    """
    if axis not in {"horizontal", "vertical"}:
        raise ValueError("Dimension axis must be horizontal or vertical.")
    pdf.saveState()
    try:
        if axis == "vertical":
            first = first[1], -first[0]
            second = second[1], -second[0]
            at = -at
            pdf.rotate(90)
        (low, low_ref), (high, high_ref) = sorted((first, second))
        if high <= low:
            raise ValueError("Dimension endpoints must span a positive distance along the chosen axis.")
        for x, y in ((low, low_ref), (high, high_ref)):
            direction = 1 if at >= y else -1
            gap = min(2, abs(at - y) / 2)
            line(pdf, (x, y + gap * direction), (x, at + 3 * direction), color=color, width=0.45)
        line(pdf, (low, at), (high, at), color=color, width=0.6)
        if high - low >= 12:
            _arrow(pdf, (low, at), (high, at), color)
            _arrow(pdf, (high, at), (low, at), color)
        else:
            for x, direction in ((low, -1), (high, 1)):
                tail = x + 7 * direction, at
                line(pdf, (x, at), tail, color=color, width=0.6)
                _arrow(pdf, (x, at), tail, color)
        if pdfmetrics.stringWidth(label, "Helvetica", size) > high - low:
            text(pdf, (high + 6, at + 4), label, color=color, size=size)
        else:
            text(pdf, ((low + high) / 2, at + 4), label, color=color, size=size, align="center")
    finally:
        pdf.restoreState()


def source_note(pdf, point: Point, source, *, revision="", status=""):
    """Add a compact reference to the geometry or observation behind the view."""
    parts = [f"Source: {source}"]
    if revision:
        parts.append(f"Rev {revision}")
    if status:
        parts.append(status)
    text(pdf, point, "  |  ".join(parts), size=8, color="#526871")
