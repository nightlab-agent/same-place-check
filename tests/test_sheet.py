import hashlib
import json
import os
import struct
import subprocess
from pathlib import Path

import pytest
from PIL import Image

from helpers import read_bits, refuse
from same_place_check.cli import main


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
    error = refuse(capsys, "guide.mp4", "3=run.png")
    assert "pairs.json" in error and "--force deletes" in error and "boxes" in error
    assert "missing.png" in refuse(capsys, "guide.mp4", "3=missing.png", "--force")
    assert {f.name: f.read_bytes() for f in out.iterdir()} == before
    assert main(["sheet", "guide.mp4", "3=run.png", "-o", "review", "--force"]) == 0
    pair = json.loads(starter.read_text(encoding="utf-8"))["pairs"][0]
    assert pair["frame"] == 3 and pair["still"] == []
    assert read_bits(out / "frame-3.png") == 3
    assert (out / "notes").read_text(encoding="utf-8") == "keep"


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
        if Path(target).name == "pairs.json":
            Path(target).write_text("saved boxes", encoding="utf-8")
        link(source, target)

    monkeypatch.setattr(os, "link", add_boxes)
    assert "pairs.json" in refuse(capsys, "guide.mp4", "0=run.png")
    pairs = Path("review/pairs.json")
    assert pairs.read_text(encoding="utf-8") == "saved boxes"
    assert list(pairs.parent.iterdir()) == [pairs]


def test_late_picture_survives(inputs, capsys, monkeypatch):
    link = os.link

    def add_picture(source, target):
        if Path(target).name == "sheet.png":
            Path(target).write_bytes(b"someone else's")
        link(source, target)

    monkeypatch.setattr(os, "link", add_picture)
    assert "sheet.png" in refuse(capsys, "guide.mp4", "2=run.png")
    assert [p.name for p in Path("review").iterdir()] == ["sheet.png"]
    assert Path("review/sheet.png").read_bytes() == b"someone else's"


def test_unexpected_error(monkeypatch, capsys):
    def fail(*args):
        raise RuntimeError("unexpected\nproblem")

    monkeypatch.setattr("same_place_check.cli.make_sheet", fail)
    error = refuse(capsys, "guide.mp4", "2=run.png")
    assert "unexpected" in error.lower() and "Traceback" not in error


def test_help_shows_a_box(capsys):
    assert main(["--help"]) == 0
    help_text = capsys.readouterr().out
    assert '{"name": "window", "box": [0.52, 0.10, 0.92, 0.58]}' in help_text
    assert "left, top, right, bottom" in help_text
    assert "not width and height" in help_text


def test_sheet_next_step_and_force_warning(inputs, capsys):
    assert main(["sheet", "guide.mp4", "1=run.png", "-o", "out"]) == 0
    output = capsys.readouterr().out
    assert f"Wrote {Path('out/sheet.png')}" in output
    assert f"put boxes in {Path('out/pairs.json')}" in output
    assert main(["sheet", "guide.mp4", "1=run.png", "-o", "out"]) == 2
    assert "--force deletes" in capsys.readouterr().err


@pytest.mark.parametrize("kind", ["GIF", "WEBP", "PNG"])
def test_animated_reference(inputs, kind, capsys):
    picture = Path("run.png")
    first = Image.new("RGB", (192, 96), "red")
    last = Image.new("RGB", first.size, "blue")
    first.save(picture, format=kind)
    assert main(["sheet", "guide.mp4", "0=run.png", "-o", "review"]) == 0
    first.save(picture, format=kind, save_all=True, append_images=[last], duration=100)
    error = refuse(capsys, "guide.mp4", "0=run.png", "--force")
    assert picture.name in error and "animated" in error.lower()


def test_check_refuses_old_animated_reference(inputs, capsys):
    assert main(["sheet", "guide.mp4", "0=run.png", "-o", "review"]) == 0
    picture = Path("run.png")
    first = Image.new("RGB", (192, 96), "white")
    first.save(picture, save_all=True, append_images=[Image.new("RGB", first.size)])
    pairs = Path("review/pairs.json")
    data = json.loads(pairs.read_bytes())
    data["pairs"][0]["picture"]["sha256"] = hashlib.sha256(picture.read_bytes()).hexdigest()
    pairs.write_text(json.dumps(data), encoding="utf-8")
    assert main(["check", str(pairs), "--kind", "flat"]) == 2
    assert "animated" in capsys.readouterr().err.lower()
    assert not Path("review/report.json").exists()
    assert not Path("review/report.png").exists()


@pytest.mark.parametrize("layers", [1, 2])
def test_layered_photoshop_still(inputs, layers):
    records = channels = b""
    for _ in range(layers):
        extra = struct.pack(">II", 0, 0) + b"\x03run"
        records += struct.pack(">iiiiH", 0, 0, 1, 1, 3)
        records += b"".join(struct.pack(">hI", channel, 3) for channel in range(3))
        records += b"8BIMnorm" + bytes([255, 0, 0, 0]) + struct.pack(">I", len(extra)) + extra
        channels += b"\0\0\x80" * 3
    body = struct.pack(">h", layers) + records + channels
    body += b"\0" * (len(body) % 2)
    info = struct.pack(">I", len(body)) + body + struct.pack(">I", 0)
    size = 192 * 96
    Path("run.psd").write_bytes(
        b"8BPS" + struct.pack(">H6xHIIHH", 1, 3, 96, 192, 8, 3) + bytes(8)
        + struct.pack(">I", len(info)) + info
        + b"\0\0" + bytes([200]) * size + bytes([30]) * size * 2
    )
    with Image.open("run.psd") as source:
        assert source.n_frames == layers
    assert main(["sheet", "guide.mp4", "0=run.psd", "-o", "review"]) == 0
