import hashlib
import json
import subprocess
from html import escape
from pathlib import Path

import pytest

from helpers import PAIRS, REPORT, WALL, YARD, check, review, scene
from same_place_check.cli import main


@pytest.fixture
def order():
    Path("prompt.txt").write_bytes(b"Run right.")
    return {
        "name": "Clip 7", "service": "Studio & model",
        "price": "48 credits", "settings": {"seconds": 4, "size": "1080p"},
        "prompt": "prompt.txt", "open": ["Will the coat stay blue?"],
        "inputs": [
            {"file": "guide.mp4", "job": "movement"},
            {"file": "run.png", "job": "look"},
        ],
    }


def write(order):
    Path("order.json").write_text(json.dumps(order), encoding="utf-8")


def make(order, folder="card"):
    write(order)
    assert main(["card", "order.json", "-o", folder]) == 0
    page = Path(folder, "card.html").read_text(encoding="utf-8")
    return json.loads(Path(folder, "card.json").read_bytes()), page


def test_order_on_phone(inputs, order):
    prompt = "\n镜头向右 🎥\r\n</div><script>bad()</script>& " + "a" * 3000 + " END\n"
    Path("prompt.txt").write_bytes(prompt.encode())
    order["name"] = "<h2>Clip 7</h2>"
    data, page = make(order)
    assert escape(prompt).replace("\r", "&#13;") in page
    assert "\\u955c" in page and "\\ud83c\\udfa5" in page
    assert "<script>" not in page and "<h2>Clip 7" not in page
    for text in ("missing", "anyone", "agent", "do not agree", "not compared"):
        assert text in page.lower()
    assert data["check"]["exit"] is None
    assert "not compared" in data["check"]["message"].lower()
    for key in ("name", "service", "price", "settings", "open"):
        assert data[key] == order[key]
    for text in (order["name"], order["service"], order["price"], *order["open"],
                 "seconds", "1080p", "movement", "look", "guide.mp4", "run.png"):
        assert escape(text) in page
    assert page.count("data:image/") == 2
    assert data["inputs"][0]["frame_count"] == 30
    for record in [data["prompt"], data["order"], *data["inputs"]]:
        path = Path("card", record["path"])
        assert hashlib.sha256(path.read_bytes()).hexdigest() == record["sha256"]


def test_reason_for_no_check(inputs, order):
    data, page = make(dict(order, not_compared="New storyboard"))
    assert "New storyboard" in page and "New storyboard" in str(data["check"])
    assert "not compared" in page.lower()


@pytest.mark.parametrize(("code", "label"), [
    (0, "no warning"), (1, "warning"), (2, "could not be judged"),
])
def test_check_same_files(order, code, label, capsys):
    review(scene(), scene(code != 1), [] if code == 2 else [YARD])
    check(code)
    order["inputs"][0]["file"] = "film.mkv"
    Path("ref.png").rename("copy.png")
    order["inputs"][1]["file"] = "copy.png"
    order["check"] = str(REPORT)
    data, page = make(order)
    assert data["check"]["exit"] == code and data["check"]["kind"] == "finished"
    assert label in page.lower() and f"exit {code}" in page.lower()
    if code == 1:
        assert "yard" in page
    assert main(["agree", "card/card.json", "--by", "Mia", "--words", "yes",
                 "--code", data["code"]]) == 0
    assert main(["ready", "card/card.json"]) == 0
    REPORT.write_bytes(REPORT.read_bytes() + b" ")
    capsys.readouterr()
    assert main(["use", "card/card.json"]) == 2
    assert REPORT.name in capsys.readouterr().err


@pytest.mark.parametrize("change", ["film", "picture", "extra", "pairs", "invalid"])
def test_other_check_does_not_count(order, change):
    review(scene(), scene())
    check(0)
    order["inputs"][0]["file"] = "film.mkv"
    order["inputs"][1]["file"] = "ref.png"
    order["check"] = str(REPORT)
    if change == "extra":
        scene(False).save("another.png")
        order["inputs"].append({"file": "another.png", "job": "ending"})
    elif change == "film":
        film = Path("film.mkv")
        film.write_bytes(film.read_bytes() + b" ")
    elif change == "picture":
        scene(False).save("ref.png")
    elif change == "pairs":
        PAIRS.write_bytes(PAIRS.read_bytes() + b" ")
    else:
        REPORT.write_bytes(b'{"exit": 0}')
    data, page = make(order)
    assert data["check"]["exit"] is None
    assert "not compared" in page.lower() and "no warning" not in page.lower()


def test_private_paths(inputs, order, tmp_path, monkeypatch, capsys):
    home = tmp_path / "a-private-login"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    for name in ("run.png", "guide.mp4", "prompt.txt"):
        Path(name).rename(home / name)
    order["inputs"][0]["file"] = str(home / "guide.mp4")
    write(order)
    source = home / "order.json"
    Path("order.json").rename(source)
    assert main(["card", str(source), "-o", str(tmp_path / "outside")]) == 2
    folder = home / "cards" / "7"
    command = ["card", str(source), "-o", str(folder)]
    assert main(command) == 0
    assert main(command) == 2
    card = folder / "card.json"
    data = json.loads(card.read_bytes())
    assert data["inputs"][0]["path"] == "../../guide.mp4"
    assert main(["agree", str(card), "--by", "Mia", "--words", "yes",
                 "--code", data["code"]]) == 0
    assert main(["ready", str(card)]) == 0
    (home / "guide.mp4").write_bytes(b"bad film")
    assert main(["use", str(card)]) == 2
    assert main(["card", str(source), "-o", str(home / "new")]) == 2
    output = capsys.readouterr()
    assert "guide.mp4" in output.err
    for text in (output.out, output.err, card.read_text(encoding="utf-8"),
                 (folder / "card.html").read_text(encoding="utf-8")):
        assert str(tmp_path) not in text and home.name not in text


@pytest.mark.parametrize("problem", [
    "job", "inputs", "price", "settings", "open", "prompt", "field", "duplicate",
])
def test_bad_order(inputs, order, problem, capsys):
    if problem == "job":
        order["inputs"][0]["job"] = " "
    elif problem == "prompt":
        Path("prompt.txt").write_bytes(b"bad\x80")
    elif problem == "duplicate":
        order["settings"] = {"seconds": 1}
    else:
        order[problem] = 42
    write(order)
    if problem == "duplicate":
        path = Path("order.json")
        path.write_bytes(path.read_bytes().replace(b'"seconds":', b'"seconds":4,"seconds":'))
    assert main(["card", "order.json", "-o", "card"]) == 2
    assert "order" in capsys.readouterr().err.lower()
    assert not Path("card/card.json").exists()


def test_edit_while_decoding(inputs, order, monkeypatch, capsys):
    write(order)
    run = subprocess.run

    def edit(command, **options):
        result = run(command, **options)
        if command[0] == "ffmpeg":
            Path("prompt.txt").write_bytes(b"different")
        return result

    monkeypatch.setattr(subprocess, "run", edit)
    assert main(["card", "order.json", "-o", "card"]) == 2
    assert "prompt.txt" in capsys.readouterr().err
    assert not Path("card/card.json").exists()


def test_show_issues_first(order):
    review(scene(), scene(False), [WALL, YARD])
    check(1)
    order["inputs"][0]["file"] = "film.mkv"
    order["inputs"][1]["file"] = "ref.png"
    order["check"] = str(REPORT)
    _, page = make(order)
    assert page.index("yard") < page.index("wall")
    assert "report.png" in page
    assert page.count("48 credits") == 2


def test_single_picture(order):
    scene().save("run.png")
    order["inputs"] = order["inputs"][1:]
    data, page = make(order)
    assert data["inputs"][0]["kind"] == "picture"
    assert "No film and picture pair" in page
    assert 'class="warn"' not in page


def test_malformed_report_cannot_insert_markup(order):
    review(scene(), scene())
    check(0)
    order["inputs"][0]["file"] = "film.mkv"
    order["inputs"][1]["file"] = "ref.png"
    order["check"] = str(REPORT)
    pairs = json.loads(PAIRS.read_bytes())
    report = json.loads(REPORT.read_bytes())
    for data in (pairs, report):
        data["pairs"][0]["frame"] = "<h1>WRONG</h1>"
    PAIRS.write_text(json.dumps(pairs), encoding="utf-8")
    report["pairs_sha256"] = hashlib.sha256(PAIRS.read_bytes()).hexdigest()
    REPORT.write_text(json.dumps(report), encoding="utf-8")
    data, page = make(order)
    assert "<h1>WRONG" not in page
    assert data["check"]["exit"] is None


def test_matching_flat_report(order):
    review(scene(), scene())
    check(0, "flat")
    order["inputs"][0]["file"] = "film.mkv"
    order["inputs"][1]["file"] = "ref.png"
    data, page = make(dict(order, check=str(REPORT)))
    assert data["check"]["kind"] == "flat"
    assert "Anything the picture adds is not checked" in page


def test_refuse_transparent_picture(order, capsys):
    image = scene()
    image.putalpha(0)
    image.save("run.png")
    order["inputs"] = order["inputs"][1:]
    write(order)
    assert main(["card", "order.json", "-o", "card"]) == 2
    assert "run.png" in capsys.readouterr().err


def test_help(capsys):
    for command in ("card", "agree", "ready", "use"):
        assert main([command, "--help"]) == 0
        text = capsys.readouterr().out
        assert f"same-place-check {command} " in text and "--code" in text


def test_corrupt_check_code(order):
    review(scene(), scene())
    check(0)
    order["inputs"][0]["file"] = "film.mkv"
    order["inputs"][1]["file"] = "ref.png"
    report = json.loads(REPORT.read_bytes())
    report["pairs"][0]["still"][0]["exit"] = False
    REPORT.write_text(json.dumps(report), encoding="utf-8")
    data, page = make(dict(order, check=str(REPORT)))
    assert data["check"]["exit"] is None
    assert "no warning" not in page.lower()


@pytest.mark.parametrize("existing", [False, True])
def test_refused_card_folder(order, existing, capsys):
    folder = Path("cards/clip")
    if existing:
        folder.mkdir(parents=True)
    write(dict(order, price=""))
    assert main(["card", "order.json", "-o", str(folder)]) == 2
    assert "price" in capsys.readouterr().err
    assert folder.is_dir() == existing
    assert folder.parent.is_dir() == existing


def test_refused_card_keeps_late_folder(order, monkeypatch):
    folder = Path("card")
    write(dict(order, price=""))
    mkdir = Path.mkdir

    def race(path, *args, **kwargs):
        if path == folder and not path.exists():
            mkdir(path)
        mkdir(path, *args, **kwargs)

    monkeypatch.setattr(Path, "mkdir", race)
    assert main(["card", "order.json", "-o", str(folder)]) == 2
    assert folder.is_dir()


def test_refused_card_keeps_replacement_folder(order, monkeypatch):
    folder = Path("card")
    write(dict(order, price=""))
    read = Path.read_bytes

    def replace(path):
        if path == Path("order.json"):
            folder.rename("moved")
            folder.mkdir()
        return read(path)

    monkeypatch.setattr(Path, "read_bytes", replace)
    assert main(["card", "order.json", "-o", str(folder)]) == 2
    assert Path("moved").is_dir() and folder.is_dir()
