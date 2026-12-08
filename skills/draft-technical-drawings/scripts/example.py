"""Draw a small washer-stack example to an explicitly chosen PDF path."""

import argparse
from math import cos, pi, sin
from pathlib import Path

from PIL import Image, ImageDraw
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas

from draw_sheet import dimension, fit_geometry, leader, line, place_image, source_note, text


INK = "#203039"
MUTED = "#506570"
STEEL = "#627985"
WASHER = "#dbb769"
WALL = "#cfdbdd"
IMAGE_BACKGROUND = "#f3f8f7"
HEAD_RADIUS = 4.25
WASHER_RADIUS = 5
WASHER_THICKNESS = 1


def top_view():
    """Make an illustrative raster and locate a point on the visible washer rim."""
    width, height = 560, 360
    x, y, scale = 280, 174, 17
    image = Image.new("RGB", (width, height), IMAGE_BACKGROUND)
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((24, 30, 536, 328), radius=14, fill=WALL, outline=MUTED)
    for radius, fill in [(WASHER_RADIUS, WASHER), (HEAD_RADIUS, STEEL)]:
        extent = radius * scale
        draw.ellipse((x - extent, y - extent, x + extent, y + extent), fill=fill, outline=INK, width=2)
    socket = 2.05 * scale
    draw.polygon(
        [(x + socket * cos(i * pi / 3), y + socket * sin(i * pi / 3)) for i in range(6)],
        fill=INK,
    )
    rim = x + (HEAD_RADIUS + WASHER_RADIUS) * scale / 2
    return ImageReader(image), (rim / width, 1 - y / height)


def draw_section(pdf):
    view = fit_geometry((-20, -9, 20, 11), (40, 158, 478, 454))
    point = view.point
    # The cross section exposes the washer around the clearance hole.
    pieces = [
        (-15, -5, -2.75, 0, WALL),
        (2.75, -5, 15, 0, WALL),
        (-2.5, -5, 2.5, WASHER_THICKNESS, STEEL),
        (-WASHER_RADIUS, 0, -2.75, WASHER_THICKNESS, WASHER),
        (2.75, 0, WASHER_RADIUS, WASHER_THICKNESS, WASHER),
        (-HEAD_RADIUS, WASHER_THICKNESS, HEAD_RADIUS, 6, STEEL),
    ]
    for left, bottom, right, top, fill in pieces:
        x, y = point((left, bottom))
        end_x, end_y = point((right, top))
        pdf.setStrokeColor(colors.HexColor(INK))
        pdf.setFillColor(colors.HexColor(fill))
        pdf.rect(x, y, end_x - x, end_y - y, stroke=1, fill=1)

    line(pdf, point((0, -6)), point((0, 7)), color=MUTED, dash=(5, 2, 1, 2))
    line(pdf, point((-18, 0)), point((18, 0)), color=MUTED, dash=(4, 3))
    dimension(
        pdf, point((-WASHER_RADIUS, WASHER_THICKNESS)), point((WASHER_RADIUS, WASHER_THICKNESS)),
        405, f"Ø{2 * WASHER_RADIUS:g} mm", color=INK,
    )
    dimension(
        pdf, point((WASHER_RADIUS, 0)), point((WASHER_RADIUS, WASHER_THICKNESS)),
        353, f"{WASHER_THICKNESS:g} mm", axis="vertical", color=INK,
    )
    leader(pdf, point((-4.5, 0.5)), (140, 325), "Washer", color=INK, align="right")
    leader(pdf, point((13, 0)), (422, 261), "Z = 0 outer face", color=INK)
    text(pdf, point((0, 7.6)), "Screw head", color=INK, align="center")
    text(pdf, point((0, -7)), "Printed wall", color=MUTED, align="center")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    output = parser.parse_args().output
    pdf = Canvas(str(output), pagesize=landscape(A4), invariant=1)
    pdf.setTitle("Screw and washer stack")
    text(pdf, (40, 548), "Screw and washer stack", color=INK, size=26, bold=True)
    text(pdf, (40, 523), "Check whether the washer bears directly on the printed wall.", color=MUTED)
    line(pdf, (40, 505), (801, 505), color=MUTED)
    text(pdf, (40, 480), "Section through screw axis", color=INK, size=14, bold=True)
    text(pdf, (505, 480), "Illustrative top view", color=INK, size=14, bold=True)
    draw_section(pdf)

    image, anchor = top_view()
    image_view = place_image(pdf, image, (505, 217, 801, 446))
    leader(pdf, image_view.point(anchor), (770, 441), "Visible washer rim", color=INK, align="right")
    text(pdf, (505, 201), "Inspect seating in section. The top view shows only the rim.", color=MUTED, size=9)
    line(pdf, (40, 82), (801, 82), color=MUTED)
    source_note(pdf, (40, 57), "Illustrative section dimensions", revision="Example 1", status="Nominal geometry")
    pdf.showPage()
    pdf.save()


if __name__ == "__main__":
    main()
