"""Compare two crops on the same grid. A shift maps film points to picture points."""

from dataclasses import dataclass
from itertools import product

import numpy as np
from PIL import Image, ImageFilter


# The finished-film limits come from one real case (01-context/measured.md).
# The flat limits use the separate plan trial. Noise, light and colour guards
# are provisional controls on drawings. Keep the uncertain bands visible.
SIDE = 640
MIN_SIDE = 40
MIN_DETAIL = 0.05
MIN_RETENTION = 0.38
MIN_POINTS = 60
OUTLINE = (0.70, 0.85)
FINISHED = (0.70, 0.85)
FLAT = (0.20, 0.35)
LIGHT = (40, 75)
COLOUR = (40, 75)
MAX_GAIN = 1.25
SOFT = 0.85
MIN_SHARPNESS = 0.50
MAX_SHIFT = 5
PLAN_SHIFT = 6
RADIUS = 3
CONTROL = 34
ASK = 0.09
ANSWER = 0.24
PATCH_RADIUS = 6

Slice = tuple[slice, slice]
Shift = tuple[int, int]


def _gradient(image: Image.Image) -> np.ndarray:
    # Central differences scaled like a Sobel step on a 0 to 1 grey image.
    grey = np.asarray(image, dtype=np.float32) / 255
    return np.stack(np.gradient(grey), axis=-1) * 8


@dataclass
class Edges:
    components: np.ndarray
    strength: np.ndarray
    direction: np.ndarray
    detail: float
    retention: float
    contrast: float


def _edges(image: Image.Image) -> Edges:
    grey = image.convert("L")
    raw = _gradient(grey)
    detail = float(np.linalg.norm(raw, axis=-1).mean())
    # Unstructured noise loses most of its strength in a local average.
    gradient = _gradient(grey.filter(ImageFilter.BoxBlur(1)))
    dy, dx = gradient.transpose(2, 0, 1)
    strength = np.hypot(dy, dx)
    direction = np.rint(np.arctan2(dy, dx) * (8 / np.pi)).astype(int) % 8
    retention = float(strength.mean()) / detail if detail else 0
    contrast = float(np.sqrt(np.mean(raw ** 2)))
    return Edges(abs(gradient), strength, direction, detail, retention, contrast)


def _overlap(shift: Shift) -> tuple[Slice, Slice]:
    dx, dy = shift

    def span(delta):
        return slice(0, -delta) if delta > 0 else slice(-delta, None)

    return (span(dy), span(dx)), (span(-dy), span(-dx))


def _shifts(limit: int) -> list[Shift]:
    # Prefer the smallest displacement when a row of posts repeats.
    offsets = product(range(-limit, limit + 1), repeat=2)
    return sorted(offsets, key=lambda s: s[0] ** 2 + s[1] ** 2)


def _outline(a: Edges, b: Edges, shift: Shift) -> float | None:
    left, right = _overlap(shift)
    x, y = a.components[left], b.components[right]
    x, y = x - x.mean(), y - y.mean()
    scale = np.sqrt((x * x).sum(dtype=float) * (y * y).sum(dtype=float))
    return float((x * y).sum(dtype=float) / scale) if scale else None


def _strong(edges: Edges, fraction: float) -> np.ndarray:
    values = edges.strength.ravel()
    n = max(1, round(fraction * values.size))
    cutoff = np.partition(values, -n)[-n]
    # Include ties on solid lines, never the background of a sparse drawing.
    return edges.strength >= max(cutoff, MIN_DETAIL)


def _answers(edges: Edges) -> np.ndarray:
    # Each bit answers one direction, including its two neighbours modulo pi.
    bits = np.zeros(edges.strength.shape, dtype=np.uint8)
    for offset in (-1, 0, 1):
        bits |= (1 << ((edges.direction + offset) % 8)).astype(np.uint8)
    bits[~_strong(edges, ANSWER)] = 0
    nearby = np.zeros_like(bits)
    for dx, dy in _shifts(RADIUS):
        if dx * dx + dy * dy <= RADIUS ** 2:
            left, right = _overlap((dx, dy))
            nearby[left] |= bits[right]
    return nearby


def _matches(
    a: Edges, b: Edges, shift: Shift | None
) -> tuple[Shift, np.ndarray, dict]:
    ask = _strong(a, ASK)
    questions = np.where(ask, 1 << a.direction, 0).astype(np.uint8)
    answers = _answers(b)

    def counts(offset):
        left, right = _overlap(offset)
        hits = np.count_nonzero(questions[left] & answers[right])
        return int(hits), int(np.count_nonzero(ask[left]))

    if shift is None:
        # A layout has no intensity correlation to choose its alignment.
        shift = max(_shifts(PLAN_SHIFT), key=lambda s: counts(s)[0])
    hits, total = counts(shift)
    left, right = _overlap(shift)
    missing = ask[left] & ((questions[left] & answers[right]) == 0)

    # Pool only in-bounds samples. Wrapping a wall around to the other side
    # would invent evidence in a narrow box.
    found = samples = 0
    for dx, dy in product((-CONTROL, 0, CONTROL), repeat=2):
        if dx or dy:
            count, size = counts((dx, dy))
            found += count
            samples += size
    luck = found / samples if samples else None
    score = None
    if total >= MIN_POINTS and samples >= MIN_POINTS and luck is not None and luck < 1:
        score = (hits / total - luck) / (1 - luck)
    return shift, missing, {
        "value": score, "points": total, "control_points": samples,
        "minimum_points": MIN_POINTS, "luck": luck,
    }


def _appearance(film: Image.Image, picture: Image.Image, left: Slice, right: Slice):
    # A sustained change survives averaging. Thin fringes from a soft edge
    # mostly cancel. Estimate one exposure correction for the whole box.
    def averaged(image, area):
        # Crop off the unmatched strip before it can bleed into the overlap.
        crop = Image.fromarray(np.asarray(image)[area])
        return np.asarray(crop.filter(ImageFilter.BoxBlur(PATCH_RADIUS)), dtype=float)

    a, b = averaged(film, left), averaged(picture, right)
    gain = float(np.clip(b.mean() / max(1, a.mean()), 1 / MAX_GAIN, MAX_GAIN))
    delta = np.clip(a * gain, 0, 255) - b
    light = abs(delta @ [0.299, 0.587, 0.114])
    colour = np.ptp(delta, axis=-1)
    return light, colour, gain


def _band(limits: tuple[float, float]) -> dict:
    return {"low": limits[0], "high": limits[1]}


def _verdict(metrics: dict, flat: bool, softer: str = "One side") -> tuple[int, str]:
    forward = metrics["film_in_picture"]["value"]
    if flat:
        if forward is None:
            return 2, "Too few distinct outlines to judge."
        if forward <= FLAT[0]:
            return 1, "The plan outlines differ here. Look at the red marks."
        if forward >= FLAT[1]:
            return 0, "No warning for the plan outlines."
        return 2, "The plan outlines are too close to call."

    scores = (metrics["outline"]["value"], forward, metrics["picture_in_film"]["value"])
    if None in scores:
        return 2, "Too few distinct outlines to judge."
    outline, forward, reverse = scores
    uncertain = 2, "It is hard to tell softness from a change here. Check by eye."
    if metrics["sharpness"]["value"] <= SOFT:
        uncertain = 2, f"{softer} looks softer here. Check by eye for other changes."
    # Heavy blur alone can change even the light in a patch between posts.
    # Don't let that overrule conflicting evidence about the outlines.
    if (
        metrics["sharpness"]["value"] < MIN_SHARPNESS
        or (outline <= OUTLINE[0] and max(forward, reverse) >= FINISHED[1])
        or (outline >= OUTLINE[1] and min(forward, reverse) <= FINISHED[0])
    ):
        return uncertain
    # A thing that moved also changes the colour where it stood. Name the outlines first.
    if outline <= OUTLINE[0] and max(forward, reverse) <= FINISHED[0]:
        return 1, "The outlines differ. Something may have moved. Look at the red marks."
    if metrics["colour"]["value"] >= COLOUR[1]:
        return 1, "The colour differs here. Look at the red marks."
    if metrics["light"]["value"] >= LIGHT[1]:
        return 1, "The light differs here. Look at the red marks."
    if (
        outline >= OUTLINE[1] and min(forward, reverse) >= FINISHED[1]
        and metrics["colour"]["value"] < COLOUR[0]
        and metrics["light"]["value"] < LIGHT[0]
    ):
        if metrics["sharpness"]["value"] <= SOFT:
            return 0, f"{softer} looks softer here. No warning."
        return 0, "No warning."
    return uncertain


def compare(
    film: Image.Image, picture: Image.Image, flat: bool
) -> tuple[dict, np.ndarray, np.ndarray]:
    """Return the measurements and a mask in each side's own coordinates."""
    a, b = _edges(film), _edges(picture)
    masks = [np.zeros(a.strength.shape, dtype=bool) for _ in range(2)]
    metrics = {
        "detail": {"film": a.detail, "picture": b.detail, "minimum": MIN_DETAIL},
        "retention": {
            "film": a.retention, "picture": b.retention, "minimum": MIN_RETENTION,
        },
    }
    if (
        min(a.detail, b.detail) < MIN_DETAIL
        or min(a.retention, b.retention) < MIN_RETENTION
    ):
        message = "Too little reliable detail."
        if (a.detail < MIN_DETAIL) != (b.detail < MIN_DETAIL):
            side = "film" if a.detail < MIN_DETAIL else "picture"
            message = (
                f"The {side} is almost empty here. Too little detail to judge. "
                "Is something missing?"
            )
        return {**metrics, "exit": 2, "message": message}, *masks

    shift = None
    if not flat:
        scores = {s: _outline(a, b, s) for s in _shifts(MAX_SHIFT)}
        shift = max(scores, key=lambda s: -2 if scores[s] is None else scores[s])
        metrics["outline"] = {
            "before": scores[0, 0], "value": scores[shift], **_band(OUTLINE),
        }

    shift, missing, match = _matches(a, b, shift)
    metrics["shift"] = shift
    metrics["shift_limit"] = PLAN_SHIFT if flat else MAX_SHIFT
    metrics["film_in_picture"] = {**match, **_band(FLAT if flat else FINISHED)}
    left, right = _overlap(shift)
    softer = ""
    if not flat:
        dx, dy = shift
        _, extra, reverse = _matches(b, a, (-dx, -dy))
        metrics["picture_in_film"] = {**reverse, **_band(FINISHED)}
        light, colour, gain = _appearance(film, picture, left, right)
        metrics["light"] = {"value": float(light.max()), **_band(LIGHT)}
        metrics["colour"] = {"value": float(colour.max()), **_band(COLOUR)}
        metrics["exposure"] = {"gain": gain, "maximum_factor": MAX_GAIN}
        contrast = (a.contrast * gain, b.contrast)
        softer = "The film" if contrast[0] < contrast[1] else "The picture"
        metrics["sharpness"] = {
            "value": min(contrast) / max(contrast),
            "minimum": MIN_SHARPNESS, "soft": SOFT,
        }
        missing |= extra | (light >= LIGHT[0]) | (colour >= COLOUR[0])
    masks[0][left] = missing
    masks[1][right] = missing
    metrics["exit"], metrics["message"] = _verdict(metrics, flat, softer)
    return metrics, *masks
