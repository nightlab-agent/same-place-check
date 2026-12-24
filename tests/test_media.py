import json
import os
import shutil
import subprocess
from fractions import Fraction
from pathlib import Path

import pytest
from PIL import Image

from helpers import numbered_film, read_bits, refuse, rotated_film
from same_place_check.cli import main


@pytest.mark.parametrize("kind", ["b", "variable", "offset"])
def test_exact_frame(kind):
    numbered_film(Path("guide.mp4"), kind)
    Image.new("RGB", (192, 96), "white").save("run.png")
    frames = json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "frame=best_effort_timestamp,pict_type",
        "-of", "json", "guide.mp4",
    ]))["frames"]
    pts = [frame["best_effort_timestamp"] for frame in frames]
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


def test_rotation(inputs):
    rotated_film(90, "turned.mp4")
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


@pytest.mark.parametrize("missing", ["ffmpeg", "ffprobe"])
def test_missing_tool(inputs, monkeypatch, capsys, missing):
    other = "ffprobe" if missing == "ffmpeg" else "ffmpeg"
    Path("bin").mkdir()
    shutil.copy(shutil.which(other), "bin")
    monkeypatch.setenv("PATH", os.path.abspath("bin"))
    assert missing in refuse(capsys, "guide.mp4", "22=run.png")
    assert not Path("review").exists()


def test_unreliable_rotation(inputs, capsys):
    rotated_film(15, "tilt.mp4")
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


def test_without_media_tools(inputs, monkeypatch, capsys):
    monkeypatch.setenv("PATH", "")
    error = refuse(capsys, "guide.mp4", "22=run.png")
    assert "ffmpeg" in error and "ffprobe" in error
    assert not Path("review").exists()


@pytest.mark.skipif(os.name == "nt", reason="The PATH stand-in uses a shebang")
@pytest.mark.parametrize(("response", "expected"), [
    ("modern", ["-fps_mode passthrough"]),
    ("legacy", ["-fps_mode passthrough", "-vsync 0"]),
    ("decode error", ["-fps_mode passthrough"]),
])
def test_ffmpeg_sync_options(inputs, monkeypatch, tmp_path, response, expected):
    # One selected frame needs no sync option on the host running the test.
    real = shutil.which("ffmpeg")
    log = tmp_path / "calls"
    fake = tmp_path / "ffmpeg"
    fake.write_text(f"""#!/usr/bin/env python3
import os, sys
args = sys.argv[1:]
index = args.index("-fps_mode" if "-fps_mode" in args else "-vsync")
with open({str(log)!r}, "a", encoding="utf-8") as calls:
    print(*args[index:index + 2], file=calls)
if {response!r} == "legacy" and "-fps_mode" in args:
    print("Unrecognized option 'fps_mode'.", file=sys.stderr)
    sys.exit("Error splitting the argument list: Option not found")
if {response!r} == "modern" and "-vsync" in args:
    sys.exit("Unrecognized option 'vsync'.")
if {response!r} == "decode error":
    sys.exit("Cannot decode with fps_mode passthrough")
del args[index:index + 2]
os.execv({real!r}, ["ffmpeg", *args])
""", encoding="utf-8")
    fake.chmod(0o755)
    monkeypatch.setenv("PATH", str(tmp_path), prepend=os.pathsep)
    code = main(["sheet", "guide.mp4", "22=run.png", "-o", "review"])
    assert code == (2 if response == "decode error" else 0)
    assert log.read_text(encoding="utf-8").splitlines() == expected
    if code == 0:
        assert read_bits(Path("review/frame-22.png")) == 22


@pytest.mark.skipif(os.name == "nt", reason="Unix byte filenames")
def test_non_utf8_picture_name(inputs, capsys):
    name = os.fsdecode(b"bad-\xff.png")
    Path("run.png").rename(name)
    error = refuse(capsys, "guide.mp4", f"2={name}")
    assert "UTF-8" in error and "bad-" in error
    assert not Path("review").exists()


@pytest.mark.parametrize("mode", ["RGBA", "LA", "P", "RGB"])
@pytest.mark.parametrize("transparent", [True, False])
def test_picture_transparency(inputs, capsys, mode, transparent):
    image = Image.new(mode, (192, 96), "white")
    if mode == "P":
        image.info["transparency"] = 0
        image.paste(0 if transparent else 1, (0, 0, 192, 96))
    elif mode == "RGB":
        image.info["transparency"] = (255, 255, 255) if transparent else (0, 0, 0)
    elif transparent:
        image.putpixel((1, 1), (*image.getpixel((1, 1))[:-1], 254))
    image.save("ref.png")
    if transparent:
        error = refuse(capsys, "guide.mp4", "1=ref.png")
        assert "ref.png" in error and "transparent" in error and "background" in error
        assert not Path("review").exists()
    else:
        assert main(["sheet", "guide.mp4", "1=ref.png", "-o", "review"]) == 0


@pytest.mark.parametrize("mode", ["L", "I;16"])
def test_grey_picture(inputs, capsys, mode):
    image = Image.new(mode, (192, 96), 64 if mode == "L" else 16384)
    image.save("grey.png")
    if mode == "L":
        assert main(["sheet", "guide.mp4", "1=grey.png", "-o", "review"]) == 0
    else:
        error = refuse(capsys, "guide.mp4", "1=grey.png")
        assert "grey.png" in error and "16-bit" in error and "8-bit" in error
        assert not Path("review").exists()


@pytest.mark.parametrize("tool", ["ffmpeg", "ffprobe"])
@pytest.mark.parametrize("code", [0, 1])
def test_first_decode_error(inputs, capsys, monkeypatch, tool, code):
    run = subprocess.run

    def noisy(command, **kwargs):
        result = run(command, **kwargs)
        if command[0] == tool:
            result.stderr = b"Broken frame \xff\r\nMore errors\n"
            result.returncode = code
        return result

    monkeypatch.setattr(subprocess, "run", noisy)
    error = refuse(capsys, "guide.mp4", "22=run.png")
    assert "guide.mp4" in error and tool in error
    assert "Broken frame" in error and "More errors" not in error
    assert not Path("review").exists()


@pytest.mark.parametrize(("mode", "sample_format"), [
    ("I;16", 1), ("I;16B", 1), ("I;16", 2),
])
def test_grey_tiff(inputs, capsys, mode, sample_format):
    # TIFF SampleFormat 2 stores signed integers.
    Image.new(mode, (192, 96), 16384).save("grey.tif", tiffinfo={339: sample_format})
    error = refuse(capsys, "guide.mp4", "1=grey.tif")
    assert "grey.tif" in error and "16-bit" in error


def test_grey_pgm(inputs, capsys):
    Path("grey.pgm").write_bytes(b"P5\n192 96\n65535\n" + b"\x80\x00" * (192 * 96))
    error = refuse(capsys, "guide.mp4", "1=grey.pgm")
    assert "grey.pgm" in error and "16-bit" in error
