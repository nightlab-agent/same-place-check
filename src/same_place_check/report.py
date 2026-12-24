"""Show each comparison at its working resolution, with marks inside the boxes."""

from math import atan2, degrees, hypot
from pathlib import Path
from textwrap import wrap

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from . import Refusal
from .compare import MIN_SIDE, SIDE, compare
from .film import Film
from .grid import ACCENT, BACKGROUND, LINE, TEXT, check_shape, heading_font, read_picture


GAP = 24
TOP = 56
FLAT_NOTE = "Only plan outlines are checked. Anything the picture adds is not checked."
# Provisional bands for the fit, based on the trials in 01-context/measured.md.
TURN_DEGREES = (0.6, 1.0)
SIZE_CHANGE = (0.014, 0.02)


def _bounds(size, box):
    return tuple(round(length * coord) for length, coord in zip(size * 2, box))


def _measure(images, panels, box: dict, flat: bool, number: int) -> None:
    if "box" not in box:
        return
    rect = box["box"]
    bounds = _bounds(panels[0].size, rect)
    crops = [_bounds(image.size, rect) for image in images]
    shortest = min(min(r - x, b - y) for x, y, r, b in [bounds, *crops])
    box["shortest_side"] = {"value": shortest, "minimum": MIN_SIDE}
    if shortest < MIN_SIDE:
        box.update(exit=2, message="Too small to judge.")
        return

    x, y, right, bottom = bounds
    size = (right - x, bottom - y)
    # Crop before filtering so movement outside the marked area cannot vote.
    film, picture = [image.crop(area).resize(size) for image, area in zip(images, crops)]
    metrics, *masks = compare(film, picture, flat)
    box.update(metrics)
    for panel, mask in zip(panels, masks):
        red = Image.fromarray(mask.astype(np.uint8) * 192)
        panel.paste("#ff1010", bounds, red)
        draw = ImageDraw.Draw(panel)
        draw.rectangle((x, y, right - 1, bottom - 1), outline=ACCENT)
        draw.rectangle((x, y, x + 22, y + 20), fill=ACCENT)
        draw.text(
            (x + 11, y + 10), str(number), font=ImageFont.load_default(size=15),
            fill=BACKGROUND, anchor="mm",
        )


def review_exit(results: list[dict]) -> int:
    codes = {result["exit"] for result in results if result["exit"] is not None}
    if 1 in codes:
        return 1
    return 2 if not codes or 2 in codes else 0


def _fit(places: dict, long_side: int) -> tuple[float, float] | None:
    """Fit a turn and uniform scale to the shifts in grid points."""
    if len(places) < 3:
        return None
    points = np.array(list(places))
    points -= points.mean(axis=0)
    spread = (points ** 2).sum()
    if spread < len(places) * (long_side / 6) ** 2:
        return None

    # Least squares with a free translation. Centring cancels a common push.
    # The radial and perpendicular directions are orthogonal and equally long.
    x, y = points.T
    dx, dy = np.array([np.mean(shifts, axis=0) for shifts in places.values()]).T
    radial = (x @ dx + y @ dy) / spread
    tangent = (x @ dy - y @ dx) / spread
    turn = abs(degrees(atan2(tangent, 1 + radial)))
    return turn, hypot(1 + radial, tangent)


def _whole_picture(size: tuple[int, int], boxes: list[dict]) -> dict:
    # Give each place one vote, even if several boxes share a centre.
    places = {}
    at_limit = 0
    for box in boxes:
        if box["exit"] != 0:
            continue
        left, top, right, bottom = _bounds(size, box["box"])
        centre = ((left + right) / 2, (top + bottom) / 2)
        places.setdefault(centre, []).append(box["shift"])
        if max(map(abs, box["shift"])) == box["shift_limit"]:
            at_limit += 1

    fit = _fit(places, max(size))
    result = {"centres": len(places), "at_limit": at_limit, "checked": fit is not None}
    if fit is None:
        return {
            **result, "exit": None,
            "message": (
                "The whole picture was not checked for turning or size. "
                "It needs three widely spaced boxes with no warning."
            ),
        }

    turn, scale = fit
    change = abs(scale - 1)
    signs = []
    if turn >= TURN_DEGREES[0]:
        signs.append("turned")
    if change >= SIZE_CHANGE[0]:
        signs.append("enlarged" if scale > 1 else "smaller")
    code = 0
    message = "No warning for turning or size of the whole picture."
    if signs:
        # A winner on the search boundary may be clipped. Keep its direction
        # but don't issue a firm warning from a fit that depends on it.
        strong = turn >= TURN_DEGREES[1] or change >= SIZE_CHANGE[1]
        code = 1 if strong and not at_limit else 2
        message = f"The whole picture seems {' and '.join(signs)}."
        if code == 2:
            message += " Check it by eye."
    return {**result, "exit": code, "message": message}


def _lines(pair: dict) -> list[str]:
    lines = wrap(pair["whole_picture"]["message"], width=60)
    if not pair["still"]:
        lines.append(pair["message"])
    for number, box in enumerate(pair["still"], 1):
        lines.extend(wrap(f'{number}   {box["name"]}   {box["message"]}', width=60))
    return lines


def draw_report(
    stage: Path, film: Film, paths: list[Path], pairs: list[dict], kind: str
) -> dict:
    width = 2 * SIDE + 3 * GAP
    flat = kind == "flat"
    note = FLAT_NOTE if flat else "Finished film. Red marks show local differences."
    rows = []
    height = TOP
    for pair, path in zip(pairs, paths):
        frame = read_picture(stage / f'frame-{pair["frame"]}.png')
        picture = read_picture(path)
        check_shape(picture, film, path)
        if frame.size != (film.width, film.height):
            raise Refusal(f'Cannot determine the display size of frame {pair["frame"]}.')
        # Enlarging a small image before the noise check invents coherent edges.
        scale = min(SIDE, max(frame.size), max(picture.size)) / max(frame.size)
        size = max(1, round(film.width * scale)), max(1, round(film.height * scale))
        pair["grid"] = size
        panels = [frame.resize(size), picture.resize(size)]
        for index, box in enumerate(pair["still"], 1):
            _measure((frame, picture), panels, box, flat, index)
        whole = _whole_picture(size, pair["still"])
        pair["whole_picture"] = whole
        pair["exit"] = review_exit([*pair["still"], whole])
        if not pair["still"]:
            pair["message"] = "No boxes to judge."
        title = wrap(pair["picture"], width=SIDE // 22, drop_whitespace=False)
        top = TOP + LINE * (len(title) - 1)
        lines = _lines(pair)
        rows.append((panels, top, "\n".join(title), lines))
        height += top + size[1] + GAP * 2 + LINE * len(lines)

    canvas = Image.new("RGB", (width, height), BACKGROUND)
    draw = ImageDraw.Draw(canvas)
    font = heading_font()
    draw.text((GAP, GAP), note, fill=TEXT, font=font)
    y = TOP
    for number, (pair, row) in enumerate(zip(pairs, rows), 1):
        panels, top, filename, lines = row
        titles = [f'Pair {number}    Frame {pair["frame"]}', filename]
        for column, (title, panel) in enumerate(zip(titles, panels)):
            x = GAP + column * (SIDE + GAP)
            draw.text((x, y + 12), title, fill=ACCENT, font=font)
            canvas.paste(panel, (x, y + top))
        y += top + panels[0].height + GAP
        for line in lines:
            draw.text((GAP, y), line, fill=TEXT, font=font)
            y += LINE
        y += GAP
    canvas.save(stage / "report.png")
    return {"kind": kind, "note": note, "exit": review_exit(pairs), "pairs": pairs}
