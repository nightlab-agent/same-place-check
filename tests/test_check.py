import numpy as np
import pytest
from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageOps

from helpers import PNG, REPORT, WALL, WHOLE, YARD, check, posts, review, scene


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
