import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from helpers import PAIRS, PNG, REPORT, WALL, WHOLE, YARD, check, review, scene
from same_place_check.cli import main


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


@pytest.mark.parametrize("space", [" ", "\u00a0", "\u202f", "\u3000"])
def test_picture_name_with_any_space(space):
    review(scene(), scene())
    name = f"Screenshot 3.04{space}PM.png"
    Path("ref.png").rename(name)
    data = json.loads(PAIRS.read_bytes())
    data["pairs"][0]["picture"]["path"] = f"../{name}"
    PAIRS.write_text(json.dumps(data), encoding="utf-8")
    check(0)


def test_failed_output_keeps_comparison_warning_in_report():
    review(scene(), scene(False))
    result = subprocess.run([
        sys.executable, "-c",
        "import os; from same_place_check.cli import main; os.close(1); raise SystemExit(main())",
        "check", str(PAIRS), "--kind", "finished",
    ], capture_output=True, timeout=30)
    assert result.returncode == 2
    assert b"output" in result.stderr.lower()
    assert json.loads(REPORT.read_bytes())["exit"] == 1
