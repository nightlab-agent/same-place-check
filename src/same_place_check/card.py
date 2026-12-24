"""Read a clip order and publish its page and file list together."""

import json
import os
import secrets
from contextlib import contextmanager, suppress
from dataclasses import asdict
from decimal import Decimal, InvalidOperation
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image, UnidentifiedImageError

from . import Refusal
from .agreement import record_bytes, unused, verify_sources
from .card_page import render, thumbnail
from .film import extract
from .grid import is_animation, read_picture
from .sheet import checksum, publish, source_file, writing


def _source(path: Path, folder: Path) -> dict:
    if not path.exists():
        raise Refusal(f"Cannot find {path.name!r}. Paths in the order start beside the order file.")
    try:
        return source_file(path, folder)
    except (Refusal, OSError, ValueError) as error:
        raise Refusal(
            f"Cannot include {path.name!r}. Check the file and keep the order "
            "and card on the same drive under your home folder."
        ) from error


def _text(value) -> bool:
    return isinstance(value, str) and bool(value.strip()) and "\x00" not in value


def _object(items: list) -> dict:
    data = dict(items)
    if len(data) != len(items):
        raise ValueError("repeated field")
    return data


def _number(text: str) -> float:
    value = float(text)
    exact = Decimal(text)
    if not exact.is_finite() or Decimal(str(value)) != exact:
        raise ValueError("number would change")
    return value


def _order(path: Path) -> dict:
    try:
        data = json.loads(
            path.read_bytes().decode("utf-8"), object_pairs_hook=_object,
            parse_float=_number, parse_constant=_number,
        )
        json.dumps(data, ensure_ascii=False).encode("utf-8")
    except (OSError, ValueError, RecursionError, InvalidOperation) as error:
        raise Refusal(
            "Check the order for invalid UTF-8 JSON, repeated fields or numbers "
            "that lose precision."
        ) from error
    if not isinstance(data, dict):
        raise Refusal("Give the order as one JSON object.")
    for key in ("name", "service", "price", "prompt"):
        if not _text(data.get(key)):
            raise Refusal(f"Give {key} as text in the order.")
    if not isinstance(data.get("settings"), dict):
        raise Refusal("Give settings as an object in the order.")
    points = data.get("open", [])
    if not isinstance(points, list) or not all(map(_text, points)):
        raise Refusal("Give open questions as a list of strings in the order.")
    for key in ("check", "not_compared"):
        if key in data and not _text(data[key]):
            raise Refusal(f"Give {key} as text in the order.")
    if data.keys() - {
        "name", "service", "settings", "price", "prompt", "inputs", "open",
        "check", "not_compared",
    }:
        raise Refusal("Remove unknown fields from the order.")
    inputs = data.get("inputs")
    if not isinstance(inputs, list) or not inputs:
        raise Refusal("Give the order at least one input.")
    for i, item in enumerate(inputs, 1):
        if (
            not isinstance(item, dict) or item.keys() != {"file", "job"}
            or not _text(item["file"]) or not _text(item["job"])
        ):
            raise Refusal(f"Give input {i} in the order a file and a job in words.")
    return data


def _preview(path: Path, stage: Path) -> tuple[dict, str]:
    try:
        # Identify pictures by content. A rejected picture (e.g. transparency)
        # must not get a second chance through the video decoder.
        try:
            with Image.open(path) as source:
                picture = not is_animation(source)
        except UnidentifiedImageError:
            picture = False
        if picture:
            image = read_picture(path)
            return {
                "kind": "picture", "width": image.width, "height": image.height,
            }, thumbnail(image)
        with TemporaryDirectory(dir=stage) as temp:
            film = extract(path, [0], Path(temp))
            image = read_picture(Path(temp) / "frame-0.png")
            return {"kind": "film", **asdict(film)}, thumbnail(image)
    except (Refusal, OSError, ValueError, SyntaxError, Image.DecompressionBombError) as error:
        # Decoder diagnostics may include the entire path.
        raise Refusal(
            f"Cannot read {path.name!r} as a film or opaque picture. "
            "Check the file and the media tools."
        ) from error


def _verdict(result: dict, *, whole: bool = False) -> dict:
    code = result["exit"]
    message = result["message"]
    if (code is not None or not whole) and (type(code) is not int or code not in (0, 1, 2)):
        raise ValueError("invalid exit")
    if result.repeated or not _text(message):
        raise ValueError("invalid result")
    if whole:
        return {"message": message, "exit": code}
    if not _text(result["name"]):
        raise ValueError("invalid box")
    return {"name": result["name"], "message": message, "exit": code}


def _result(row: dict, pair: dict, picture: str, frame_count: int) -> dict:
    from .report import review_exit

    frame = row["frame"]
    if (
        type(frame) is not int or not 0 <= frame < frame_count
        or type(pair["frame"]) is not int or frame != pair["frame"]
        or pair.repeated or pair["picture"].repeated
        or row["picture"] != Path(pair["picture"]["path"]).name
        or not isinstance(row["still"], list)
    ):
        raise ValueError("inconsistent pair")
    whole = _verdict(row["whole_picture"], whole=True)
    boxes = [_verdict(box) for box in row["still"]]
    if type(row["exit"]) is not int or row["exit"] != review_exit([*boxes, whole]):
        raise ValueError("inconsistent report")
    return {
        "frame": frame, "picture": picture, "exit": row["exit"],
        "whole": whole, "boxes": boxes,
    }


def _comparison(order: dict, base: Path, folder: Path, inputs: list[dict]) -> dict:
    films = [item for item in inputs if item["kind"] == "film"]
    # A picture can stand for several frames. Match by content even if the
    # order uses a renamed copy. Show the order's filename on the page.
    pictures = {
        item["sha256"]: Path(item["path"]).name
        for item in inputs if item["kind"] == "picture"
    }
    if (not films or not pictures) and not order.keys() & {"check", "not_compared"}:
        return {"exit": None, "applicable": False, "message": "No film and picture pair."}
    missing = {"exit": None, "message": "Not compared here. No matching check."}
    if "not_compared" in order:
        missing["reason"] = order["not_compared"]
    if "check" not in order:
        return missing

    from .check import read_pairs, read_report
    from .report import review_exit

    path = base / order["check"]
    try:
        pairs = path.with_name("pairs.json")
        report_file = _source(path, folder)
        report = read_report(path)
        pairs_file = _source(pairs, folder)
        if pairs_file["sha256"] != report["pairs_sha256"]:
            return missing
        _, marked = read_pairs(pairs)
        if (
            len(films) != 1 or films[0]["sha256"] != marked["film"]["sha256"]
            or marked["film"].repeated
            or pictures.keys() != {p["picture"]["sha256"] for p in marked["pairs"]}
        ):
            return missing
        results = [
            _result(row, pair, pictures[pair["picture"]["sha256"]], films[0]["frame_count"])
            for row, pair in zip(report["pairs"], marked["pairs"], strict=True)
        ]
        if report["exit"] != review_exit(results):
            return missing
    except (Refusal, KeyError, TypeError, ValueError):
        return missing
    return {
        "kind": report["kind"], "exit": report["exit"], "results": results,
        "report": report_file, "pairs": pairs_file,
        "message": ("No warning", "Warning", "Could not be judged")[report["exit"]],
    }


def _prepare(path: Path, folder: Path, stage: Path) -> dict:
    source = _source(path, folder)
    order = _order(path)
    prompt_path = path.parent / order["prompt"]
    prompt_file = _source(prompt_path, folder)
    try:
        prompt = prompt_path.read_bytes().decode("utf-8")
        if not _text(prompt):
            raise ValueError
    except (OSError, ValueError) as error:
        raise Refusal(
            f"Give the order a nonempty UTF-8 prompt in {prompt_path.name!r} without NUL."
        ) from error

    inputs, previews = [], []
    for item in order["inputs"]:
        media = path.parent / item["file"]
        entry = _source(media, folder)
        info, preview = _preview(media, stage)
        inputs.append({**entry, **info, "job": item["job"]})
        previews.append(preview)
    card = {
        "code": secrets.token_hex(4).upper(),
        "name": order["name"], "service": order["service"],
        "settings": order["settings"], "price": order["price"],
        "open": order.get("open", []), "order": source, "prompt": prompt_file,
        "inputs": inputs, "check": _comparison(order, path.parent, folder, inputs),
    }
    page = stage / "card.html"
    page.write_bytes(render(card, prompt, previews).encode("utf-8"))
    try:
        card["page_sha256"] = checksum(page)
    except Refusal as error:
        raise Refusal("Cannot read the new card.html.") from error
    (stage / "pending").write_bytes(record_bytes(card))
    return card


@contextmanager
def _card_folder(folder: Path):
    missing = [folder]
    for parent in folder.parents:
        if parent.is_dir():
            break
        missing.append(parent)

    created = []
    try:
        for directory in reversed(missing):
            try:
                directory.mkdir()
            except FileExistsError:
                if not directory.is_dir():
                    raise
            else:
                created.append((directory, directory.lstat()))
        unused(folder, new_card=True)
        yield
    except (OSError, Refusal):
        # Keep replacements and anything another writer has added.
        for directory, original in reversed(created):
            with suppress(OSError):
                if os.path.samestat(original, directory.lstat()):
                    directory.rmdir()
        raise


def make_card(path: Path, folder: Path) -> str:
    """Return what the page says about the check."""
    try:
        with _card_folder(folder), TemporaryDirectory(dir=folder, prefix=".card-") as temp:
            stage = Path(temp)
            card = _prepare(path, folder, stage)
            verify_sources(folder, card)
            try:
                with writing(folder) as lock:
                    unused(folder, new_card=True)
                    publish(stage, lock, ["card.json", "card.html"], [], False)
            except Refusal as error:
                raise Refusal(
                    "Cannot publish card.json and card.html. Check for existing "
                    "files or a writer and use a new folder."
                ) from error
    except OSError as error:
        raise Refusal("Cannot write the card. Use a local folder with hard links.") from error
    return card["check"]["message"]
