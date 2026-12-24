"""Read a marked sheet, verify its inputs and publish a pair of reports."""

import hashlib
import json
import re
from decimal import Decimal, InvalidOperation
from pathlib import Path
from tempfile import TemporaryDirectory

from . import Refusal
from .film import extract
from .report import draw_report
from .sheet import checksum, publish, writing


class _Fields(dict):
    # json.loads normally drops the first value silently on a repeated key.
    def __init__(self, items):
        super().__init__(items)
        self.repeated = len(items) != len(self)


def _location(error: json.JSONDecodeError) -> str:
    # A broken document has no parse tree. Use nearby labels from the sheet
    # only as hints, and always give the decoder's exact line and column.
    prefix = error.doc[:error.pos]
    groups = re.split(r'"still"\s*:', prefix)
    hint = ""
    if len(groups) > 1:
        current = groups[-1].rsplit("{", 1)[-1]
        # A person may have put the name after the coordinates.
        current += re.split(r"[{}]", error.doc[error.pos:], maxsplit=1)[0]
        name = re.search(r'"name"\s*:\s*("(?:[^"\\]|\\.)*")', current)
        box = name[1] if name else str(max(1, groups[-1].count("{")))
        hint = f" near pair {len(groups) - 1}, box {box}"
    return f"{hint} at line {error.lineno}, column {error.colno}"


def read_pairs(path: Path) -> tuple[bytes, dict]:
    try:
        original = path.read_bytes()
        # A corner just outside 1 can already round to 1 as a binary float.
        data = json.loads(
            original.decode("utf-8"), object_pairs_hook=_Fields, parse_float=Decimal
        )
    except json.JSONDecodeError as error:
        raise Refusal(f"Check the JSON in {path}{_location(error)}.") from error
    except (OSError, ValueError, InvalidOperation, RecursionError) as error:
        raise Refusal(f"Cannot read {path} as UTF-8 JSON.") from error
    if not isinstance(data, _Fields) or data.repeated:
        raise Refusal(f"Give one film and one list of pairs in {path}.")
    if not isinstance(data.get("pairs"), list) or not data["pairs"]:
        raise Refusal(f"Give at least one pair in {path}.")
    return original, data


def _text(value) -> bool:
    return isinstance(value, str) and bool(value.strip()) and value.isprintable()


def _verify(folder: Path, data: dict) -> tuple[Path, list[Path]]:
    def source(record, label):
        if not isinstance(record, _Fields) or record.repeated:
            raise Refusal(f"Check the {label} file entry in pairs.json.")
        name = record.get("path")
        # Not _text: macOS puts a narrow no-break space in screenshot names.
        if not isinstance(name, str) or not name.strip() or Path(name).anchor:
            raise Refusal(f"Give a relative path for {label} in pairs.json.")
        path = folder / name
        if checksum(path) != record.get("sha256"):
            raise Refusal(f"{name} has changed or its checksum is wrong.")
        return path

    film = source(data.get("film"), "film")
    pictures = []
    for number, pair in enumerate(data["pairs"], 1):
        if not isinstance(pair, _Fields) or pair.repeated:
            raise Refusal(f"Check pair {number} for missing or repeated fields.")
        pictures.append(source(pair.get("picture"), f"picture in pair {number}"))
    return film, pictures


def _boxes(pair: dict) -> list[dict]:
    still = pair.get("still")
    if not isinstance(still, list):
        return []
    boxes = []
    names = set()
    for index, item in enumerate(still, 1):
        name = item.get("name") if isinstance(item, dict) else None
        rect = item.get("box") if isinstance(item, dict) else None
        if not _text(name):
            name = f"#{index}"
            message = "Give this box a name."
        elif item.repeated:
            message = "Remove the repeated field."
        elif name.strip() in names:
            message = "The same name appears twice."
        elif (
            not isinstance(rect, list) or len(rect) != 4
            or any(type(n) not in (int, Decimal) or not 0 <= n <= 1 for n in rect)
        ):
            message = "Give four numbers between 0 and 1."
        elif rect[0] >= rect[2] or rect[1] >= rect[3]:
            message = "Give the top left corner first and the bottom right last."
        else:
            names.add(name.strip())
            boxes.append({"name": name, "box": list(map(float, rect))})
            continue
        boxes.append({"name": name, "exit": 2, "message": message})
    return boxes


def _protect_reports(folder: Path) -> None:
    manifest = folder / "report.json"
    png = folder / "report.png"
    if not manifest.exists():
        if png.exists():
            raise Refusal(f"Cannot replace {png} without its report.json.")
        return
    if manifest.is_symlink() or not manifest.is_file():
        raise Refusal(f"Cannot replace {manifest}.")

    previous = read_report(manifest)
    if png.is_symlink() or (png.exists() and checksum(png) != previous["png_sha256"]):
        raise Refusal(f"Cannot replace {png} because it does not match {manifest}.")


def read_report(manifest: Path) -> dict:
    # Editing boxes changes pairs_sha256. Only the old PNG must still match.
    unknown = f"Cannot recognise {manifest} as a same-place-check report."
    try:
        _, previous = read_pairs(manifest)
    except Refusal as error:
        raise Refusal(unknown) from error
    if (
        previous.get("kind") not in ("flat", "finished")
        or type(previous.get("exit")) is not int
        or previous.get("exit") not in (0, 1, 2)
        or not _text(previous.get("note"))
        or not all(
            isinstance(previous.get(key), str)
            and re.fullmatch("[0-9a-f]{64}", previous[key])
            for key in ("pairs_sha256", "png_sha256")
        )
        or not all(
            isinstance(pair, _Fields) and not pair.repeated
            and {"frame", "picture", "still", "grid", "exit"} <= pair.keys()
            for pair in previous["pairs"]
        )
    ):
        raise Refusal(unknown)
    return previous


def _run(path: Path, kind: str, stage: Path, lock: Path) -> dict:
    original, data = read_pairs(path)
    film, pictures = _verify(path.parent, data)
    pairs = []
    numbers = []
    for number, (pair, picture) in enumerate(zip(data["pairs"], pictures), 1):
        frame = pair.get("frame")
        if type(frame) is not int or frame < 0 or frame in numbers:
            raise Refusal(f"Give pair {number} a unique whole frame number from 0.")
        numbers.append(frame)
        pairs.append({
            "frame": frame, "picture": picture.name, "still": _boxes(pair),
        })

    info = extract(film, numbers, stage)
    report = draw_report(stage, info, pictures, pairs, kind)
    report["pairs_sha256"] = hashlib.sha256(original).hexdigest()
    report["png_sha256"] = checksum(stage / "report.png")
    (stage / "pending").write_text(
        json.dumps(report, ensure_ascii=False, allow_nan=False, indent=2) + "\n",
        encoding="utf-8",
    )
    _verify(path.parent, data)
    _protect_reports(path.parent)
    if path.read_bytes() != original:
        raise Refusal(f"{path} changed during the check.")
    publish(stage, lock, ["report.json", "report.png"], [path, film, *pictures], True)
    return report


def check(path: Path, kind: str) -> dict:
    try:
        with writing(path.parent) as lock, TemporaryDirectory(dir=lock) as temp:
            return _run(path, kind, Path(temp), lock)
    except OSError as error:
        raise Refusal(
            f"Cannot read {path} or write its reports in {path.parent}."
        ) from error
