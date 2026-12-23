import hashlib
import json
import os
import shutil
import subprocess
from fractions import Fraction
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from same_place_check.cli import main


def numbered_film(path, kind="normal", numbers=range(30), pix_fmt="yuv420p"):
    # Six bits across the top survive lossy encoding. The lower half is black.
    frames = []
    for n in numbers:
        image = Image.new("RGB", (192, 96))
        for bit in range(6):
            if n & (1 << bit):
                x = 32 * bit
                ImageDraw.Draw(image).rectangle((x, 0, x + 31, 47), "white")
        frames.append(image.tobytes())

    options = {
        "normal": [],
        "b": ["-bf", "3", "-x264-params", "b-adapt=0"],
        "variable": ["-vf", "setpts=PTS+10*gte(N\\,12)"],
        "offset": ["-output_ts_offset", "5"],
        "wide": ["-vf", "setsar=3/2"],
    }
    subprocess.run(
        [
            "ffmpeg", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
            "-s", "192x96", "-r", "25", "-i", "-", "-c:v", "libx264",
            "-pix_fmt", pix_fmt, "-vsync", "0", *options[kind], str(path.absolute()),
        ],
        input=b"".join(frames),
        check=True,
    )


def read_bits(path):
    with Image.open(path) as image:
        pixels = image.convert("L")
        return sum(1 << i for i in range(6) if pixels.getpixel((32 * i + 16, 24)) > 127)


def refuse(capsys, *args):
    assert main(["sheet", *args, "-o", "review"]) == 2
    error = capsys.readouterr().err
    assert len(error.splitlines()) == 1
    assert error.endswith(".\n")
    return error


@pytest.fixture(autouse=True)
def workdir(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)


@pytest.fixture
def inputs():
    numbered_film(Path("guide.mp4"))
    Image.new("RGB", (400, 200), "white").save("run.png")


@pytest.mark.parametrize("kind", ["b", "variable", "offset"])
def test_exact_frame(kind):
    numbered_film(Path("guide.mp4"), kind)
    Image.new("RGB", (192, 96), "white").save("run.png")
    frames = json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "frame=pts,pict_type",
        "-of", "json", "guide.mp4",
    ]))["frames"]
    pts = [frame["pts"] for frame in frames]
    if kind == "b":
        assert any(frame["pict_type"] == "B" for frame in frames)
    elif kind == "variable":
        assert len({y - x for x, y in zip(pts, pts[1:])}) > 1
    else:
        assert pts[0] > 0

    args = ["sheet", "guide.mp4", "22=run.png", "0=run.png", "29=run.png"]
    assert main([*args, "-o", "review"]) == 0
    for number in (22, 0, 29):
        path = Path(f"review/frame-{number}.png")
        assert read_bits(path) == number
        with Image.open(path) as frame:
            assert frame.size == (192, 96)
    data = json.loads(Path("review/pairs.json").read_text(encoding="utf-8"))
    assert [p["frame"] for p in data["pairs"]] == [22, 0, 29]
    assert data["film"]["frame_count"] == 30
    rate = Fraction(data["film"]["frame_rate"])
    if kind == "variable":
        assert 0 < rate < 25
    else:
        assert rate == 25
    with Image.open("review/sheet.png") as sheet:
        for row, number in enumerate((22, 0, 29)):
            y = row * (sheet.height // 3) + 160
            centers = (48 + (2 * i + 1) * 640 // 12 for i in range(6))
            bits = [sheet.getpixel((x, y))[0] for x in centers]
            assert sum(1 << i for i, value in enumerate(bits) if value > 127) == number


def test_paths_and_starter_file(inputs, tmp_path):
    film = Path("-mein Fülm=1.mp4")
    picture = Path("-Tür = 2.png")
    Path("guide.mp4").rename(film)
    Path("run.png").rename(picture)
    assert main(["sheet", str(film), f"2={picture}", "-o", "mein Ordner"]) == 0
    text = Path("mein Ordner/pairs.json").read_text(encoding="utf-8")
    assert str(tmp_path) not in text
    data = json.loads(text)
    assert data["film"] == {
        "path": f"../{film}",
        "sha256": hashlib.sha256(film.read_bytes()).hexdigest(),
        "width": 192, "height": 96, "frame_rate": "25/1", "frame_count": 30,
    }
    assert data["pairs"] == [{
        "frame": 2, "still": [],
        "picture": {"path": f"../{picture}",
                    "sha256": hashlib.sha256(picture.read_bytes()).hexdigest()},
    }]


@pytest.mark.parametrize("value", ["-1", "2.7", "abc", "1e2", "1_0", "30", "02"])
def test_bad_number(inputs, capsys, value):
    error = refuse(capsys, "guide.mp4", "2=run.png", f"{value}=run.png")
    assert not Path("review").exists()
    if value == "02":
        assert "2" in error and "twice" in error
    else:
        assert value in error
    if value == "30":
        assert "29" in error and "guide.mp4" in error


@pytest.mark.parametrize("name", ["guide.mp4", "run.png"])
@pytest.mark.parametrize("contents", [None, b"", b"unreadable contents"])
def test_bad_input(inputs, capsys, name, contents):
    Path(name).unlink()
    if contents is not None:
        Path(name).write_bytes(contents)
    assert name in refuse(capsys, "guide.mp4", "2=run.png")
    assert not Path("review").exists()


def test_aspect_boundary(inputs, capsys):
    Image.new("RGB", (405, 200)).save("wide.png")
    assert "wide.png" in refuse(capsys, "guide.mp4", "1=run.png", "22=wide.png")
    assert not Path("review").exists()
    Image.new("RGB", (404, 200)).save("wide.png")
    assert main(["sheet", "guide.mp4", "22=wide.png", "-o", "review"]) == 0


def test_rotation(inputs):
    subprocess.run([
        "ffmpeg", "-v", "error", "-display_rotation", "90", "-i", "guide.mp4",
        "-c", "copy", "turned.mp4",
    ], check=True)
    Image.new("RGB", (96, 192)).save("tall.png")
    assert main(["sheet", "turned.mp4", "1=tall.png", "-o", "review"]) == 0
    with Image.open("review/frame-1.png") as image:
        assert image.size == (96, 192)
        assert image.convert("L").getpixel((24, 175)) > 230
        assert image.convert("L").getpixel((72, 16)) < 20
    film = json.loads(Path("review/pairs.json").read_text(encoding="utf-8"))["film"]
    assert (film["width"], film["height"]) == (96, 192)


def test_non_square_pixels(capsys):
    numbered_film(Path("wide.mp4"), "wide")
    Image.new("RGB", (192, 96)).save("coded.png")
    assert "coded.png" in refuse(capsys, "wide.mp4", "1=coded.png")
    Image.new("RGB", (288, 96)).save("display.png")
    assert main(["sheet", "wide.mp4", "1=display.png", "-o", "review"]) == 0
    with Image.open("review/frame-1.png") as image:
        assert image.size == (288, 96)
        assert image.convert("L").getpixel((42, 24)) > 230
        assert image.convert("L").getpixel((54, 24)) < 20


def test_rerun(inputs, capsys):
    out = Path("review")
    out.mkdir()
    (out / "notes").write_text("keep", encoding="utf-8")
    assert main(["sheet", "guide.mp4", "2=run.png", "-o", "review"]) == 0
    starter = out / "pairs.json"
    data = json.loads(starter.read_text(encoding="utf-8"))
    data["pairs"][0]["still"].append({"name": "floor", "box": [0, 0.8, 1, 1]})
    starter.write_text(json.dumps(data), encoding="utf-8")
    before = {f.name: f.read_bytes() for f in out.iterdir()}
    assert "pairs.json" in refuse(capsys, "guide.mp4", "3=run.png")
    assert "missing.png" in refuse(capsys, "guide.mp4", "3=missing.png", "--force")
    assert {f.name: f.read_bytes() for f in out.iterdir()} == before
    assert main(["sheet", "guide.mp4", "3=run.png", "-o", "review", "--force"]) == 0
    pair = json.loads(starter.read_text(encoding="utf-8"))["pairs"][0]
    assert pair["frame"] == 3 and pair["still"] == []
    assert read_bits(out / "frame-3.png") == 3
    assert (out / "notes").read_text(encoding="utf-8") == "keep"


@pytest.mark.parametrize("missing", ["ffmpeg", "ffprobe"])
def test_missing_tool(inputs, monkeypatch, capsys, missing):
    other = "ffprobe" if missing == "ffmpeg" else "ffmpeg"
    Path("bin").mkdir()
    shutil.copy(shutil.which(other), "bin")
    monkeypatch.setenv("PATH", os.path.abspath("bin"))
    assert missing in refuse(capsys, "guide.mp4", "22=run.png")
    assert not Path("review").exists()


def test_unreliable_rotation(inputs, capsys):
    subprocess.run([
        "ffmpeg", "-v", "error", "-display_rotation", "15", "-i", "guide.mp4",
        "-c", "copy", "tilt.mp4",
    ], check=True)
    assert "tilt.mp4" in refuse(capsys, "tilt.mp4", "1=run.png")
    assert not Path("review").exists()


def test_exif_orientation_and_grid(inputs):
    exif = Image.Exif()
    exif[274] = 6
    Image.new("RGB", (100, 200), "white").save("upright.jpg", exif=exif)
    assert main(["sheet", "guide.mp4", "0=upright.jpg", "-o", "review"]) == 0
    with Image.open("review/sheet.png") as sheet:
        # The two panels share a ruler above their images. White type has
        # the same dark backing even when the right image is pure white.
        middle = sheet.width // 2
        left = sheet.crop((0, 0, middle, sheet.height)).convert("L")
        right = sheet.crop((middle, 0, sheet.width, sheet.height)).convert("L")
        y = sheet.height // 2 + 15
        for panel, background in ((left, 0), (right, 255)):
            x = panel.width // 2
            assert panel.getpixel((x + 10, y)) == background
            assert min(panel.crop((x - 2, y, x + 3, y + 1)).tobytes()) < 100
            assert max(panel.crop((x - 2, y, x + 3, y + 1)).tobytes()) > 150
        ruler = (0, 48, left.width, 76)
        assert left.crop(ruler).tobytes() == right.crop(ruler).tobytes()
        assert sum(n > 220 for n in left.crop(ruler).tobytes()) > 100


def test_never_overwrite_a_source(inputs, capsys):
    Path("review").mkdir()
    source = Path("review/sheet.png")
    Path("run.png").rename(source)
    original = source.read_bytes()
    assert "sheet.png" in refuse(capsys, "guide.mp4", f"2={source}", "--force")
    assert list(source.parent.iterdir()) == [source]
    assert source.read_bytes() == original


def test_publication_failure_restores_review(inputs, capsys, monkeypatch):
    assert main(["sheet", "guide.mp4", "0=run.png", "-o", "review"]) == 0
    directory = Path("review").absolute()
    before = {p.name: p.read_bytes() for p in directory.iterdir()}
    replace = Path.replace
    failed = False

    def fail_once(source, target):
        nonlocal failed
        if not failed and Path(target).absolute() == directory / "pairs.json":
            failed = True
            raise OSError("simulated write failure")
        return replace(source, target)

    monkeypatch.setattr(Path, "replace", fail_once)
    assert "review" in refuse(capsys, "guide.mp4", "1=run.png", "--force")
    assert failed
    assert {p.name: p.read_bytes() for p in directory.iterdir()} == before


def test_private_home_stays_out_of_paths(inputs, capsys, monkeypatch, tmp_path):
    home = tmp_path / "home" / "a-person"
    home.mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    Path("guide.mp4").rename(home / "guide.mp4")
    assert "guide.mp4" in refuse(capsys, str(home / "guide.mp4"), "0=run.png")
    assert not Path("review").exists()


def test_umlaut_title(inputs):
    # A missing-glyph box looks identical for two different letters.
    Path("Tür.png").write_bytes(Path("run.png").read_bytes())
    Path("Tär.png").write_bytes(Path("run.png").read_bytes())
    assert main(["sheet", "guide.mp4", "0=Tür.png", "1=Tär.png", "-o", "review"]) == 0
    with Image.open("review/sheet.png") as sheet:
        x, y = sheet.width // 2, sheet.height // 2
        first = sheet.crop((x, 0, sheet.width, 48))
        second = sheet.crop((x, y, sheet.width, y + 48))
        assert first.tobytes() != second.tobytes()


def test_missing_output_on_write_failure(inputs, capsys, monkeypatch):
    def no_links(*args):
        raise OSError("simulated file system error")

    monkeypatch.setattr(os, "link", no_links)
    assert "review" in refuse(capsys, "guide.mp4", "1=run.png")
    assert not Path("review").exists()


def test_source_changed_during_render(inputs, capsys, monkeypatch):
    run = subprocess.run

    def change_picture(command, **kwargs):
        result = run(command, **kwargs)
        if command[0] == "ffmpeg":
            Image.new("RGB", (200, 100), "green").save("run.png")
        return result

    monkeypatch.setattr(subprocess, "run", change_picture)
    assert "run.png" in refuse(capsys, "guide.mp4", "22=run.png")
    assert not Path("review").exists()


@pytest.mark.skipif(os.name == "nt", reason="Directory links can require privileges")
def test_relative_paths_through_linked_output(inputs):
    Path("sub/review").mkdir(parents=True)
    Path("alias").symlink_to("sub/review", target_is_directory=True)
    assert main(["sheet", "guide.mp4", "22=run.png", "-o", "alias"]) == 0
    data = json.loads(Path("alias/pairs.json").read_text(encoding="utf-8"))
    assert (Path("alias") / data["film"]["path"]).samefile("guide.mp4")
    assert (Path("alias") / data["pairs"][0]["picture"]["path"]).samefile("run.png")


def test_unsupported_midstream_format_change(capsys):
    # The filter graph can reset its frame counter after a format change.
    # A request for 22 can then select frame 37 instead (15 + 22).
    first = Path("first.h264")
    second = Path("second.h264")
    numbered_film(first, numbers=range(15))
    numbered_film(second, numbers=range(15, 45), pix_fmt="yuv444p")
    Path("change.h264").write_bytes(first.read_bytes() + second.read_bytes())
    Image.new("RGB", (192, 96)).save("ref.png")
    assert "change.h264" in refuse(capsys, "change.h264", "22=ref.png")
    assert not Path("review").exists()


def test_matching_rulers_across_small_aspect_difference(inputs):
    subprocess.run([
        "ffmpeg", "-v", "error", "-i", "guide.mp4", "-vf", "scale=192:108,setsar=1",
        "wide.mp4",
    ], check=True)
    Image.new("RGB", (179, 100)).save("close.png")
    assert main(["sheet", "wide.mp4", "0=close.png", "-o", "review"]) == 0
    with Image.open("review/sheet.png") as sheet:
        # Both black images should have the same number of light horizontal lines.
        left = sheet.crop((80, 80, 81, sheet.height)).convert("L")
        x = sheet.width // 2 + 80
        right = sheet.crop((x, 80, x + 1, sheet.height)).convert("L")
        assert sum(n > 200 for n in left.tobytes()) == 11
        assert sum(n > 200 for n in right.tobytes()) == 11


def test_long_frame_number(inputs, capsys):
    Path("review").mkdir()
    number = "8" * 256
    error = refuse(capsys, "guide.mp4", f"{number}=run.png")
    assert number in error and "29" in error
    assert not list(Path("review").iterdir())


def test_late_boxes_survive(inputs, capsys, monkeypatch):
    link = os.link

    def add_boxes(source, target):
        Path(target).write_text("saved boxes", encoding="utf-8")
        link(source, target)

    monkeypatch.setattr(os, "link", add_boxes)
    assert "pairs.json" in refuse(capsys, "guide.mp4", "0=run.png")
    pairs = Path("review/pairs.json")
    assert pairs.read_text(encoding="utf-8") == "saved boxes"
    assert list(pairs.parent.iterdir()) == [pairs]


def test_without_media_tools(inputs, monkeypatch, capsys):
    monkeypatch.setenv("PATH", "")
    error = refuse(capsys, "guide.mp4", "22=run.png")
    assert "ffmpeg" in error and "ffprobe" in error
    assert not Path("review").exists()
