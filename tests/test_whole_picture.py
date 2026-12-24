import json

import pytest
from PIL import Image, ImageChops, ImageDraw

from helpers import REPORT, WINDOWS, check, review, window_boxes, windows


@pytest.mark.parametrize(("change", "expected", "word"), [
    ("same", 0, "no warning"),
    ("push", 0, "no warning"),
    ("turn", 2, "turned"),
    ("larger", 1, "enlarged"),
    ("smaller", 1, "smaller"),
])
def test_whole_picture(change, expected, word, capsys):
    film = windows()
    picture = {
        "same": film,
        "push": ImageChops.offset(film, 6, 0),
        "turn": film.rotate(3, Image.Resampling.BICUBIC),
        "larger": film.resize((630, 378)).crop((15, 9, 615, 369)),
        "smaller": film.resize((570, 342)).crop((-15, -9, 585, 351)),
    }[change]
    review(film, picture, window_boxes(WINDOWS))
    boxes = check(expected, "flat")
    assert [box["exit"] for box in boxes] == [0] * len(WINDOWS)
    pair, = json.loads(REPORT.read_bytes())["pairs"]
    result = pair["whole_picture"]
    assert pair["exit"] == result["exit"] == expected
    assert result["checked"] and word in result["message"].lower()
    assert not any(c.isdigit() for c in result["message"])
    output = capsys.readouterr()
    assert result["message"] in (output.err if expected else output.out)


@pytest.mark.parametrize("centres", [
    [(50, 45), (150, 45), (50, 135), (150, 135)],
    [(50, 45), (550, 315)],
    [(50, 45), (550, 315), (550, 315)],
])
def test_whole_picture_needs_spread_and_three_places(centres, capsys):
    boxes = window_boxes(centres)
    boxes[-1]["name"] = "last"
    review(windows(), windows(), boxes)
    check(0)
    pair, = json.loads(REPORT.read_bytes())["pairs"]
    result = pair["whole_picture"]
    assert not result["checked"] and result["exit"] is None
    assert "not checked for turning or size" in result["message"]
    assert result["message"] in capsys.readouterr().out


@pytest.mark.parametrize(("dx", "dy", "expected"), [
    (2, 0, 0),  # One percent
    (3, 0, 2),
    (4, 0, 1),
    (5, 0, 2),  # Finished search limit
    (0, 2, 0),
    (0, -3, 2),
    (0, 4, 1),
    (0, -5, 2),
])
def test_whole_picture_bands(dx, dy, expected):
    from same_place_check.report import _whole_picture

    boxes = window_boxes([(50, 135), (250, 135), (450, 135)])
    for box, i in zip(boxes, (-1, 0, 1)):
        box.update(exit=0, shift=(dx * i, dy * i), shift_limit=5)
    boxes.extend([{"exit": 2}, {"exit": 1}])
    result = _whole_picture((600, 360), boxes)
    assert result["checked"] and result["exit"] == expected
    assert result["at_limit"] == (2 if max(abs(dx), abs(dy)) == 5 else 0)


@pytest.mark.parametrize(("step", "extra", "box_exit", "whole_exit"), [
    (4, {"name": "tiny", "box": [0, 0, 0.01, 0.01]}, 2, 1),
    (3, {"name": "changed", "box": [0.1, 5 / 6, 0.9, 1]}, 1, 2),
])
def test_whole_picture_priority(step, extra, box_exit, whole_exit):
    film = windows()
    picture = film.copy()
    centres = [(50, 135), (250, 135), (450, 135)]
    for (x, y), offset in zip(centres, (-step, 0, step)):
        crop = film.crop((x - 40, y - 35, x + 40, y + 35))
        picture.paste(crop, (x - 40, y - 35 + offset))
    picture.paste("gold", (500, 0, 600, 360))
    ImageDraw.Draw(picture).rectangle((520, 40, 580, 320), "#142733")
    # Transpose the scene so all three centres lie on a vertical line.
    boxes = window_boxes(centres)
    for box in boxes:
        left, top, right, bottom = box["box"]
        box["box"] = [top, left, bottom, right]
    review(
        film.transpose(Image.Transpose.TRANSPOSE),
        picture.transpose(Image.Transpose.TRANSPOSE), [*boxes, extra],
    )
    measured = check(1)
    assert [b["exit"] for b in measured] == [0, 0, 0, box_exit]
    pair, = json.loads(REPORT.read_bytes())["pairs"]
    assert pair["whole_picture"]["exit"] == whole_exit
    assert "turned" in pair["whole_picture"]["message"]
