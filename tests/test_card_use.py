import json
import os
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from same_place_check.cli import main


CARD = Path("clip/card.json")
PAGE = Path("clip/card.html")
YES = Path("clip/agreement.json")
USED = Path("clip/used.json")
CREATE = ["card", "order.json", "-o", "clip"]
READY = ["ready", str(CARD)]
USE = ["use", str(CARD)]


@pytest.fixture
def card(inputs):
    Path("prompt.txt").write_bytes(b"Run to the door")
    Path("order.json").write_text(json.dumps({
        "name": "Run", "service": "Studio", "price": "48 credits",
        "settings": {"seconds": 4}, "prompt": "prompt.txt",
        "inputs": [
            {"file": "guide.mp4", "job": "camera"},
            {"file": "run.png", "job": "first picture"},
        ],
    }), encoding="utf-8")
    assert main(CREATE) == 0
    code = json.loads(CARD.read_bytes())["code"]
    assert code in PAGE.read_text(encoding="utf-8")
    return ["agree", str(CARD), "--by", "明", "--words", " yes! 🙂 ", "--code", code]


def snapshot():
    return {
        p: (p.stat().st_mtime_ns, p.read_bytes() if p.is_file() else None)
        for p in Path().rglob("*")
    }


def test_twice(card, capsys):
    before = snapshot()
    assert main(READY) == main(USE) == 2
    assert main(CREATE) == 2
    assert snapshot() == before
    assert main(card) == 0
    receipt = json.loads(YES.read_bytes())
    assert receipt["by"] == "明" and receipt["words"] == " yes! 🙂 "
    assert datetime.fromisoformat(receipt["time"]).utcoffset() == timedelta(0)
    before = snapshot()
    assert main(card) == 2
    assert main(READY) == main(READY) == 0
    assert snapshot() == before
    assert main(USE) == 0
    assert USED.is_file()
    before = snapshot()
    capsys.readouterr()
    for command in (USE, READY, card, CREATE):
        assert main(command) == 2
        assert snapshot() == before
    assert "used" in capsys.readouterr().err.lower()


@pytest.mark.parametrize("name", [
    "guide.mp4", "run.png", "prompt.txt", "order.json", str(PAGE), str(CARD),
])
def test_changed_byte(card, name, capsys):
    path = Path(name)
    original = path.read_bytes()
    # Even a JSON indentation change counts.
    index = original.index(b" ") if path == CARD else len(original) // 2
    changed = bytearray(original)
    changed[index] = 9 if path == CARD else changed[index] ^ 1
    path.write_bytes(changed)
    capsys.readouterr()
    assert main(card) == 2
    assert path.name in capsys.readouterr().err and not YES.exists()
    path.write_bytes(original)
    assert main(card) == 0
    path.write_bytes(changed)
    for command in (READY, USE):
        assert main(command) == 2
        assert path.name in capsys.readouterr().err and not USED.exists()
    path.write_bytes(original)
    assert main(USE) == 0


def test_wrong_reply(card):
    assert main(card[:-2]) == 2
    assert main(card[:-1] + ["wrong"]) == 2
    for index in (3, 5):
        assert main([*card[:index], "   ", *card[index + 1:]]) == 2
    assert not YES.exists()
    assert main(card) == 0
    assert main(["card", "order.json", "-o", "other"]) == 0
    other = Path("other/card.json")
    assert json.loads(other.read_bytes())["code"] != card[-1]
    other.with_name(YES.name).write_bytes(YES.read_bytes())
    assert main(["use", str(other)]) == 2
    YES.write_bytes(YES.read_bytes().replace(b"yes", b"nah"))
    assert main(READY) == main(USE) == 2


def process(setup=""):
    return subprocess.Popen([
        sys.executable, "-c",
        "import os, sys\nfrom same_place_check.cli import main\n"
        + setup + "\nraise SystemExit(main())", *USE,
    ], stdout=subprocess.PIPE, stderr=subprocess.PIPE)


def test_two_uses(card):
    assert main(card) == 0
    a, b = process(), process()
    results = [p.communicate(timeout=30) for p in (a, b)]
    assert sorted((a.returncode, b.returncode)) == [0, 2], results
    assert USED.is_file()
    assert main(USE) == 2


@pytest.mark.parametrize("when", ["before", "after"])
def test_killed_use(card, when):
    assert main(card) == 0
    # Kill the actual CLI on either side of its single atomic publication.
    child = process(f"""
link = os.link
def interrupt(source, target):
    if {when!r} == 'after':
        link(source, target)
    os.kill(os.getpid(), 9)
os.link = interrupt
""")
    child.communicate(timeout=30)
    assert child.returncode == (9 if os.name == "nt" else -9)
    assert USED.exists() == (when == "after")
    assert main(USE) == (0 if when == "before" else 2)
    assert main(USE) == 2


def test_late_page(card, monkeypatch):
    target = Path("other/card.html")
    link = os.link

    def add_page(source, destination):
        if Path(destination).name == PAGE.name:
            target.write_bytes(b"someone else's page")
        link(source, destination)

    monkeypatch.setattr(os, "link", add_page)
    assert main(["card", "order.json", "-o", "other"]) == 2
    assert target.read_bytes() == b"someone else's page"
    assert not target.with_name(CARD.name).exists()


@pytest.mark.skipif(os.name == "nt", reason="Links can require privileges")
def test_dangling_used_marker(card):
    assert main(card) == 0
    USED.symlink_to("absent")
    assert main(READY) == main(USE) == 2
    assert USED.is_symlink()


def test_publication_race_keeps_other_page(card, monkeypatch):
    link = os.link
    page = Path("other/card.html")
    manifest = page.with_name("card.json")

    def late_writer(source, destination):
        if Path(destination).name == manifest.name:
            page.unlink()
            page.write_bytes(b"new page")
            manifest.write_bytes(b"their card")
        link(source, destination)

    monkeypatch.setattr(os, "link", late_writer)
    assert main(["card", "order.json", "-o", "other"]) == 2
    assert manifest.read_bytes() == b"their card"
    assert page.read_bytes() == b"new page"


def test_cannot_claim_on_write_error(card, monkeypatch, capsys):
    assert main(card) == 0

    def fail(*args):
        raise OSError(str(Path.cwd()))

    with monkeypatch.context() as patch:
        patch.setattr(os, "link", fail)
        assert main(USE) == 2
    error = capsys.readouterr().err
    assert USED.name in error and str(Path.cwd()) not in error
    assert not USED.exists()
    assert main(USE) == 0


def test_words_that_are_not_text(card, capsys):
    broken = [*card]
    broken[5] = "yes \udcff"
    assert main(broken) == 2
    assert "not valid text" in capsys.readouterr().err
    assert not YES.exists()
    assert main(card) == 0
