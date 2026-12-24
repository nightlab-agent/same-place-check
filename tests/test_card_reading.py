"""What the person reads is what the card holds."""

import json
import subprocess
from pathlib import Path

import pytest

from helpers import PAIRS, REPORT, YARD, check, review, scene
from same_place_check.cli import main


def make(**changes):
    Path("prompt.txt").write_text(changes.pop("text", "Run"), encoding="utf-8")
    Path("order.json").write_text(json.dumps({
        "name": "Run", "service": "Studio", "price": "48 credits", "settings": {},
        "prompt": "prompt.txt",
        "inputs": [{"file": "film.mkv", "job": "camera"}, {"file": "ref.jpg", "job": "look"}],
        **changes,
    }), encoding="utf-8")
    assert main(["card", "order.json", "-o", "card"]) == 0
    page = Path("card/card.html").read_text(encoding="utf-8")
    return json.loads(Path("card/card.json").read_bytes()), page


@pytest.mark.parametrize("kind", ["JPEG", "MPO", "TIFF"])
def test_failed_check_is_shown(kind):
    review(scene(), scene(False), [YARD])
    second = {"save_all": True, "append_images": [scene()]} if kind != "JPEG" else {}
    scene(False).save("ref.jpg", format=kind, **second)
    assert main(["sheet", "film.mkv", "0=ref.jpg", "-o", "review", "--force"]) == 0
    data = json.loads(PAIRS.read_bytes())
    data["pairs"][0]["still"] = [YARD]
    PAIRS.write_text(json.dumps(data), encoding="utf-8")
    check(1)
    card, page = make(check=str(REPORT))
    assert card["check"]["exit"] == 1
    assert '<section class="warn">' in page


def test_animation_preview_counts_as_film():
    scene().save("run.gif", save_all=True, append_images=[scene(False)], duration=100)
    card, page = make(inputs=[{"file": "run.gif", "job": "movement"}])
    assert card["inputs"][0]["kind"] == "film"
    assert "frame 0 of 2 frames" in page


def test_named_check_without_a_pair_warns():
    scene().save("ref.jpg")
    card, page = make(check="report.json", inputs=[{"file": "ref.jpg", "job": "look"}])
    assert card["check"]["exit"] is None
    assert '<section class="warn">' in page


@pytest.mark.parametrize("odd", ["\u202estiderc 84", "\u200b", "\u3164", "4\xa08"])
def test_unseen_characters_are_spelled(odd):
    scene().save("ref.jpg")
    only = [{"file": "ref.jpg", "job": "look"}]
    card, page = make(price=odd, settings={"size": odd}, inputs=only, text="Run" + odd)
    spelling = json.dumps(odd)[1:-1]
    assert card["price"] == odd
    assert page.count(spelling) == 4  # the price twice, the setting, the prompt in ASCII
    assert "<details open>" in page


def test_plain_text_stays_plain():
    scene().save("ref.jpg")
    only = [{"file": "ref.jpg", "job": "look"}]
    _, page = make(price="48 crédits, 明 🙂", inputs=only, text="Run\nto the door")
    assert page.count("48 crédits, 明 🙂") == 2
    assert "<details open>" not in page


def test_playlist_is_refused(capsys):
    review(scene(), scene())
    subprocess.run(
        ["ffmpeg", "-v", "error", "-i", "film.mkv", "-c:v", "mpeg2video", "-f", "hls", "p.m3u8"],
        check=True,
    )
    scene().save("ref.jpg")
    assert main(["sheet", "p.m3u8", "0=ref.jpg", "-o", "other"]) == 2
    assert "playlist" in capsys.readouterr().err
