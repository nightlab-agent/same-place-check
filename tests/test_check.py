import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageOps

from same_place_check.cli import main


PAIRS = Path("review/pairs.json")
REPORT = Path("review/report.json")
PNG = Path("review/report.png")
YARD = {"name": "yard", "box": [0.05, 0.1, 0.6, 0.9]}
WALL = {"name": "wall", "box": [0.65, 0.1, 0.95, 0.9]}
WHOLE = {"name": "hall", "box": [0, 0, 1, 1]}


def scene(lamp=True, colour="goldenrod"):
    image = Image.new("RGB", (1280, 720), "#253248")
    pen = ImageDraw.Draw(image)
    for x in (112, 284, 468, 640, 870, 985, 1100):
        pen.rectangle((x, 120, x + 72, 564), "#afb8c0")
        pen.rectangle((x + 14, 140, x + 58, 540), "#344455")
        pen.line((x, 240, x + 72, 350), "#ededed", 12)
    pen.polygon([(80, 540), (294, 346), (494, 588)], "#8196ae")
    if lamp:
        pen.ellipse((134, 150, 390, 406), colour)
    return image


def posts(sign):
    image = Image.new("RGB", (1280, 720), "#242424")
    pen = ImageDraw.Draw(image)
    for x in range(20, 1280, 80):
        pen.rectangle((x, 48, x + 19, 674), "#dddddd")
    if sign:
        pen.rectangle((614, 278, 644, 352), "white")
    return image


@pytest.fixture(autouse=True)
def workdir(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)


def review(film, picture, boxes=(YARD,)):
    film.save("original.png")
    subprocess.run([
        "ffmpeg", "-v", "error", "-i", "original.png", "-c:v", "ffv1", "film.mkv"
    ], check=True)
    picture.save("ref.png")
    assert main(["sheet", "film.mkv", "0=ref.png", "-o", "review"]) == 0
    data = json.loads(PAIRS.read_bytes())
    data["pairs"][0]["still"] = boxes
    PAIRS.write_text(json.dumps(data), encoding="utf-8")


def check(expected, kind="finished"):
    original = PAIRS.read_bytes()
    code = main(["check", str(PAIRS), "--kind", kind])
    assert PAIRS.read_bytes() == original
    assert code == expected
    data = json.loads(REPORT.read_bytes())
    assert data["exit"] == code and data["kind"] == kind
    assert "approved" not in str(data) and "passed" not in str(data)
    with Image.open(PNG) as image:
        image.verify()
    return data["pairs"][0]["still"]


def test_same_place_ignores_saved_frame():
    review(scene(), scene())
    Image.new("RGB", (1280, 720)).save("review/frame-0.png")
    box, = check(0)
    assert box["name"] == "yard" and box["exit"] == 0
    for metric in ("outline", "film_in_picture", "picture_in_film"):
        assert box[metric]["value"] == pytest.approx(1)
        assert 0 < box[metric]["low"] < box[metric]["high"] <= 1


@pytest.mark.parametrize("softer", ["film", "picture"])
def test_shift_light_and_softness(softer):
    other = ImageEnhance.Brightness(scene()).enhance(1.2)
    other = ImageChops.offset(other, 10, -10).filter(ImageFilter.GaussianBlur(2))
    if softer == "film":
        review(other, scene())
    else:
        review(scene(), other)
    box, = check(0)
    assert box["shift"] == ([-5, 5] if softer == "film" else [5, -5])
    assert box["outline"]["value"] > box["outline"]["before"]
    assert f"{softer} looks softer" in box["message"]


def test_strong_blur_is_not_other_things():
    review(scene().filter(ImageFilter.GaussianBlur(5)), scene())
    box, = check(2)
    assert "softer" in box["message"].lower()


@pytest.mark.parametrize("change", ["removed", "added", "mirror", "colour"])
def test_named_warning(change, capsys):
    film, picture = scene(), scene()
    if change == "removed":
        picture = scene(False)
    elif change == "added":
        film = scene(False)
    elif change == "mirror":
        picture = ImageOps.mirror(picture)
    else:
        picture = scene(colour="#009bff")
    review(film, picture, [YARD, WALL])
    yard, wall = check(1)
    assert yard["exit"] == 1 and yard["name"] == "yard"
    assert "yard" in capsys.readouterr().err
    if change != "mirror":
        assert wall["exit"] == 0
    if change == "colour":
        assert "colour" in yard["message"].lower()
        assert "red marks" in yard["message"]
        assert yard["colour"]["value"] >= yard["colour"]["high"]


def test_moved_object_is_named_by_its_outlines(capsys):
    def wall(x):
        image = Image.new("RGB", (640, 360), "#d9c7a3")
        pen = ImageDraw.Draw(image)
        pen.rectangle((x, 90, x + 150, 250), "#8fc3dc", "#2b1a10", 6)
        pen.line((x + 75, 90, x + 75, 250), "#2b1a10", 5)
        pen.line((x, 170, x + 150, 170), "#2b1a10", 5)
        return image

    review(wall(330), wall(250), [{"name": "window", "box": [0.35, 0.15, 0.85, 0.8]}])
    window, = check(1)
    # The colour differs too, where the window stood. That is not the first thing to say.
    assert window["colour"]["value"] >= window["colour"]["high"]
    assert "outlines" in window["message"]
    assert "moved" in window["message"] and "red marks" in window["message"]
    output = capsys.readouterr()
    assert window["message"] in output.err
    assert f"Report: {PNG}" in output.out


def test_repeated_posts_cannot_hide_changed_sign():
    review(ImageChops.offset(posts(True), 10, 0), posts(False), [WHOLE])
    box, = check(1)
    assert box["shift"] == [-5, 0]
    assert box["outline"]["value"] > 0.95
    assert box["light"]["value"] >= box["light"]["high"]
    assert "light" in box["message"] and "red marks" in box["message"]


def test_flat_plan_ignores_additions_but_says_so(capsys):
    review(scene(False), scene())
    box, = check(0, "flat")
    assert "picture_in_film" not in box and "outline" not in box
    assert "adds" in REPORT.read_text(encoding="utf-8")
    assert "adds" in capsys.readouterr().out
    check(1, "finished")


def test_flat_plan_wrong_place():
    review(scene(False), ImageOps.mirror(scene(False)))
    box, = check(1, "flat")
    assert box["film_in_picture"]["value"] <= box["film_in_picture"]["low"]
    assert "plan outlines" in box["message"] and "red marks" in box["message"]


@pytest.mark.parametrize("noise", [0, 3, 60])
def test_plain_or_noise(noise):
    def sample(seed):
        pixels = np.random.default_rng(seed).normal(128, noise, (720, 1280))
        return Image.fromarray(pixels.clip(0, 255).astype("uint8")).convert("RGB")

    review(sample(1), sample(2))
    box, = check(2)
    assert "detail" in box["message"].lower()
    assert box["detail"]["minimum"] > 0


def test_warning_outweighs_plain_and_tiny_boxes(capsys):
    plain = {"name": "sky", "box": [0.2, 0, 0.8, 0.15]}
    tiny = {"name": "key", "box": [0.25, 0.15, 0.26, 0.16]}
    review(scene(), scene(False), [plain, YARD, tiny])
    boxes = check(1)
    assert [box["exit"] for box in boxes] == [2, 1, 2]
    error = capsys.readouterr().err
    assert all(name in error for name in ("sky", "yard", "key"))


def test_empty_still(capsys):
    review(scene(), scene(), [])
    assert check(2) == []
    assert "no box" in capsys.readouterr().err.lower()


@pytest.mark.parametrize("name", ["film.mkv", "ref.png"])
@pytest.mark.parametrize("missing", [True, False])
def test_sources_checked_first(name, missing, capsys, monkeypatch):
    review(scene(), scene(), [])
    if missing:
        Path(name).unlink()
    else:
        with Path(name).open("ab") as file:
            file.write(b"changed")
    monkeypatch.setenv("PATH", "")
    assert main(["check", "--kind", "finished", str(PAIRS)]) == 2
    assert name in capsys.readouterr().err
    assert not REPORT.exists() and not PNG.exists()


@pytest.mark.parametrize(("boxes", "word"), [
    ([{"box": [0, 0, 1, 1]}], "name"),
    ([YARD, YARD], "twice"),
    ([dict(YARD, box=[0.9, 0, 0.1, 1])], "yard"),
    ([dict(YARD, box=[0, 0, 1.1, 1])], "yard"),
    ([dict(YARD, box=[0, False, 1, 1])], "yard"),
    ([dict(YARD, box=[0, 0, float("nan"), 1])], "yard"),
])
def test_bad_boxes(boxes, word, capsys):
    review(scene(), scene(), boxes)
    original = PAIRS.read_bytes()
    assert main(["check", str(PAIRS), "--kind", "finished"]) == 2
    assert original == PAIRS.read_bytes()
    error = capsys.readouterr().err.lower()
    assert len(error.splitlines()) == 1
    assert "pair 1" in error and "box" in error and word in error


@pytest.mark.parametrize("bad", ['"box": [0, ,1]', '"box": [0,0,1,1],', '"box": [0,0,1,1'])
def test_broken_json(bad, capsys):
    review(scene(), scene(), [WALL, YARD])
    text = PAIRS.read_text(encoding="utf-8")
    original = text.replace('"box": [0.05, 0.1, 0.6, 0.9]', bad)
    PAIRS.write_text(original, encoding="utf-8")
    assert main(["check", str(PAIRS), "--kind", "finished"]) == 2
    error = capsys.readouterr().err.lower()
    assert len(error.splitlines()) == 1
    assert "pair 1" in error and "box" in error and "yard" in error
    assert PAIRS.read_text(encoding="utf-8") == original


def test_report_cannot_replace_input(capsys):
    review(scene(), scene())
    os.link("ref.png", PNG)
    assert main(["check", str(PAIRS), "--kind", "finished"]) == 2
    assert "report.png" in capsys.readouterr().err
    assert PNG.samefile("ref.png")


def test_requires_kind(capsys):
    assert main(["check", "pairs.json"]) == 2
    assert "--kind" in capsys.readouterr().err


def test_small_noise_is_not_structure():
    # Enlarging noise before measuring it makes it look like coherent edges.
    pixels = np.random.default_rng(0).integers(0, 256, (180, 320), dtype="uint8")
    film = Image.fromarray(pixels).convert("RGB")
    review(film, film, [WHOLE])
    box, = check(2)
    assert "detail" in box["message"].lower()


def test_heavy_blur_of_posts_is_uncertain():
    picture = posts(True)
    review(picture.filter(ImageFilter.GaussianBlur(12)), picture, [WHOLE])
    box, = check(2)
    assert "softer" in box["message"].lower()


def test_red_is_local_to_the_missing_lamp():
    review(scene(), scene(False), [YARD, WALL])
    check(1)
    with Image.open(PNG) as sheet:
        pixels = np.asarray(sheet)
    red = (pixels[:, :, 0] > 190) & (pixels[:, :, 1] < 100) & (pixels[:, :, 2] < 100)
    # Both copies of the lamp are marked, no marks in the unchanged wall,
    # titles, or margins. Locate the panels by their background colour.
    background = np.all(pixels == (37, 50, 72), axis=-1)
    y = np.where(background)[0].min()
    columns = np.where(background[y])[0]
    for x in (columns.min(), columns.max() - 639):
        assert red[y + 139, x + 131]
        red[y + 64:y + 216, x + 54:x + 208] = False
    assert not red.any()


def test_bad_corner_does_not_hide_warning():
    review(scene(), scene(False), [dict(WALL, box=[0, 0, 2, 1]), YARD])
    bad, changed = check(1)
    assert bad["exit"] == 2 and changed["exit"] == 1


def test_repeated_json_key(capsys):
    review(scene(), scene())
    text = PAIRS.read_text(encoding="utf-8")
    PAIRS.write_text(text.replace('"box":', '"box": [], "box":'), encoding="utf-8")
    assert main(["check", str(PAIRS), "--kind", "finished"]) == 2
    error = capsys.readouterr().err.lower()
    assert "pair 1" in error and "yard" in error and "repeated" in error


@pytest.mark.parametrize("file", ["ref.png", "review/pairs.json"])
def test_late_edit_stops_publication(monkeypatch, capsys, file):
    review(scene(), scene())
    run = subprocess.run

    def change(command, **kwargs):
        result = run(command, **kwargs)
        if command[0] == "ffmpeg":
            with Path(file).open("ab") as edited:
                edited.write(b" ")
        return result

    monkeypatch.setattr(subprocess, "run", change)
    assert main(["check", str(PAIRS), "--kind", "finished"]) == 2
    assert Path(file).name in capsys.readouterr().err
    assert not REPORT.exists() and not PNG.exists()


@pytest.mark.parametrize("bad", [
    {"box": [0, 0, 1, 1]},
    dict(WALL, name="yard"),
])
def test_bad_name_does_not_hide_warning(bad):
    review(scene(), scene(False), [YARD, bad])
    changed, invalid = check(1)
    assert changed["exit"] == 1 and invalid["exit"] == 2


def test_report_replacement_failure_restores_both_files(monkeypatch, capsys):
    review(scene(), scene(False))
    check(1)
    capsys.readouterr()
    before = REPORT.read_bytes(), PNG.read_bytes()
    replace = Path.replace

    def refuse_report(source, target):
        if Path(source).name == "pending" and Path(target) == REPORT:
            raise OSError("simulated write failure")
        return replace(source, target)

    monkeypatch.setattr(Path, "replace", refuse_report)
    assert main(["check", str(PAIRS), "--kind", "flat"]) == 2
    assert "report" in capsys.readouterr().err
    assert before == (REPORT.read_bytes(), PNG.read_bytes())
    assert not Path("review/.sheet-writing").exists()


@pytest.mark.parametrize(("outline", "forward", "reverse", "expected"), [
    (0.65, 0.94, 0.84, 2),  # Racks 6 in measured.md
    (0.93, 0.83, 1.00, 2),  # Directional score in the uncertain band
    (0.99, 1.00, None, 2),
    (0.46, 1.00, 0.57, 2),
    (0.70, 0.70, 0.70, 1),
    (0.85, 0.85, 0.85, 0),
])
def test_measures_must_agree(outline, forward, reverse, expected):
    from same_place_check.compare import _verdict

    metrics = {
        "outline": {"value": outline},
        "film_in_picture": {"value": forward},
        "picture_in_film": {"value": reverse},
        "colour": {"value": 0},
        "light": {"value": 0},
        "sharpness": {"value": 1},
    }
    assert _verdict(metrics, False)[0] == expected


@pytest.mark.parametrize(("score", "expected"), [
    (0.20, 1), (0.24, 2), (0.27, 2), (0.35, 0), (None, 2),
])
def test_flat_overlap_is_uncertain(score, expected):
    from same_place_check.compare import _verdict

    assert _verdict({"film_in_picture": {"value": score}}, True)[0] == expected


def test_shift_does_not_pull_a_bright_post_into_the_overlap():
    picture = ImageOps.autocontrast(posts(False))
    # The first white post ends at x=39. Only the shifted crop sees its tail.
    box = {"name": "posts", "box": [40 / 1280, 0, 1, 1]}
    review(ImageChops.offset(picture, 10, 0), picture, [box])
    result, = check(0)
    assert result["light"]["value"] < result["light"]["low"]


@pytest.mark.parametrize("corner", ["1.00000000000000001", "1.1"])
def test_outside_corner_is_checked_before_rounding(corner, capsys):
    review(scene(), scene(), [WHOLE])
    text = PAIRS.read_text(encoding="utf-8")
    PAIRS.write_text(text.replace("[0, 0, 1, 1]", f"[0, 0, {corner}, 1]"), encoding="utf-8")
    assert main(["check", str(PAIRS), "--kind", "finished"]) == 2
    assert "hall" in capsys.readouterr().err


def test_error_before_name_does_not_blame_previous_box(capsys):
    PAIRS.parent.mkdir()
    PAIRS.write_text(
        '{"pairs":[{"still":[]},{"still":[{"name":"sky","box":[0,0,1,1]},'
        '{"box":[0,,1,1],"name":"floor"}]}]}', encoding="utf-8",
    )
    assert main(["check", str(PAIRS), "--kind", "finished"]) == 2
    error = capsys.readouterr().err.lower()
    assert "pair 2" in error and "floor" in error and "sky" not in error


def test_flat_layout_keeps_its_outlines_under_added_detail():
    plan = ImageOps.grayscale(scene(False)).convert("RGB")
    drawing = plan.copy()
    pen = ImageDraw.Draw(drawing)
    for y in range(82, 630, 20):
        pen.line((82, y, 750, y + 17), "#dcab73", 4)
    review(plan, drawing)
    finished, = check(2, "finished")
    assert finished["outline"]["value"] < finished["outline"]["low"]
    flat, = check(0, "flat")
    assert flat["film_in_picture"]["value"] >= flat["film_in_picture"]["high"]


def windows():
    image = Image.new("RGB", (600, 360), "#202830")
    pen = ImageDraw.Draw(image)
    for x in range(50, 600, 100):
        for y in range(45, 360, 90):
            pen.rectangle((x - 21, y - 24, x + 21, y + 24), "#dddddd")
            pen.rectangle((x - 16, y - 20, x - 4, y + 18), "#485360")
            pen.line((x + 3, y + 10, x + 15, y - 14), "#303030", 4)
    return image


def window_boxes(centres):
    return [
        {
            "name": f"window {x} {y}",
            "box": [(x - 42) / 600, (y - 40) / 360, (x + 42) / 600, (y + 40) / 360],
        }
        for x, y in centres
    ]


WINDOWS = [(x, y) for x in (150, 250, 350, 450) for y in (135, 225)]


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


def test_flat_missing_object():
    film, picture = posts(True), posts(False)
    for image in (film, picture):
        ImageDraw.Draw(image).line((0, 268, 1279, 268), "white", 6)
    sign = {"name": "sign", "box": [590 / 1280, 254 / 720, 670 / 1280, 376 / 720]}
    review(film, picture, [WHOLE, sign])
    large, close = check(0, "flat")
    # This minimum-width crop still includes the wire and two post edges.
    assert large["film_in_picture"]["value"] == pytest.approx(0.994, abs=0.001)
    assert close["film_in_picture"]["value"] == pytest.approx(0.782, abs=0.001)


@pytest.mark.parametrize("empty", ["picture", "film"])
def test_flat_missing_object_in_a_clear_gap(empty):
    picture = posts(False)
    ImageDraw.Draw(picture).rectangle((570, 240, 690, 440), "#242424")
    film = picture.copy()
    ImageDraw.Draw(film).rectangle((580, 270, 680, 410), "white")
    sign = {"name": "sign", "box": [574 / 1280, 264 / 720, 686 / 1280, 416 / 720]}
    if empty == "picture":
        review(film, picture, [WHOLE, sign])
    else:
        review(picture, film, [WHOLE, sign])
    large, close = check(2, "flat")
    assert large["exit"] == 0 and close["exit"] == 2
    if empty == "picture":
        assert large["film_in_picture"]["value"] == pytest.approx(0.911, abs=0.001)
    assert "detail" in close["message"].lower()
    assert f"{empty} is almost empty" in close["message"]
    assert "missing?" in close["message"]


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


@pytest.mark.parametrize("encoding", ["utf-8", "cp1252"])
def test_console_encoding(encoding):
    name = "окно"
    review(scene(), scene(), [dict(YARD, name=name), dict(WALL, name=name)])
    result = subprocess.run(
        [
            sys.executable, "-c",
            "from same_place_check.cli import main; raise SystemExit(main())",
            "check", str(PAIRS), "--kind", "finished",
        ],
        env={**os.environ, "PYTHONIOENCODING": encoding}, capture_output=True,
    )
    assert result.returncode == 2
    assert json.loads(REPORT.read_bytes())["pairs"][0]["still"][0]["name"] == name
    for stream in (result.stdout, result.stderr):
        assert name.encode(encoding, "backslashreplace") in stream
        assert b"Traceback" not in stream


@pytest.mark.parametrize(("path", "contents"), [
    (REPORT, b"not JSON"),
    (REPORT, b'{"kind": "finished", "pairs": []}'),
    (PNG, b"another picture"),
])
def test_foreign_report(path, contents, capsys):
    review(scene(), scene())
    path.write_bytes(contents)
    assert main(["check", str(PAIRS), "--kind", "finished"]) == 2
    assert path.name in capsys.readouterr().err
    assert path.read_bytes() == contents
    assert not (PNG if path == REPORT else REPORT).exists()


def test_replaced_report_png(capsys):
    review(scene(), scene())
    check(0)
    original = REPORT.read_bytes()
    scene(False).save(PNG)
    other = PNG.read_bytes()
    assert main(["check", str(PAIRS), "--kind", "flat"]) == 2
    assert PNG.name in capsys.readouterr().err
    assert REPORT.read_bytes() == original and PNG.read_bytes() == other


def test_own_report_after_box_edit():
    review(scene(), scene())
    check(0)
    data = json.loads(PAIRS.read_bytes())
    data["pairs"][0]["still"] = [WALL]
    PAIRS.write_text(json.dumps(data), encoding="utf-8")
    box, = check(0, "flat")
    assert box["name"] == "wall"


@pytest.mark.parametrize("problem", ["transparent", "16-bit"])
def test_picture_in_an_existing_review(problem, capsys):
    review(scene(), scene())
    if problem == "transparent":
        image = scene()
        image.putalpha(0)
    else:
        grey = np.asarray(scene().convert("L"), dtype=np.uint16)
        image = Image.fromarray(grey * 257)
    image.save("ref.png")
    data = json.loads(PAIRS.read_bytes())
    picture = data["pairs"][0]["picture"]
    picture["sha256"] = hashlib.sha256(Path("ref.png").read_bytes()).hexdigest()
    PAIRS.write_text(json.dumps(data), encoding="utf-8")
    assert main(["check", str(PAIRS), "--kind", "finished"]) == 2
    error = capsys.readouterr().err
    assert "ref.png" in error and problem in error
    assert not REPORT.exists() and not PNG.exists()


def test_force_leaves_old_reports_and_says_so(capsys):
    review(scene(), scene())
    check(0)
    old = REPORT.read_bytes(), PNG.read_bytes()
    capsys.readouterr()
    assert main(["sheet", "film.mkv", "0=ref.png", "-o", "review", "--force"]) == 0
    assert (REPORT.read_bytes(), PNG.read_bytes()) == old
    warning = capsys.readouterr().err
    assert "report" in warning and "earlier" in warning


def test_unrelated_json_with_checksums(capsys):
    review(scene(), scene())
    check(0)
    data = json.loads(REPORT.read_bytes())
    data["pairs"] = [{"left": "a", "right": "b"}]
    REPORT.write_text(json.dumps(data), encoding="utf-8")
    original = REPORT.read_bytes(), PNG.read_bytes()
    assert main(["check", str(PAIRS), "--kind", "finished"]) == 2
    assert REPORT.name in capsys.readouterr().err
    assert (REPORT.read_bytes(), PNG.read_bytes()) == original
