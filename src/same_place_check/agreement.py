"""Keep one immutable order, one reply and at most one claim per folder."""

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

from . import Refusal
from .sheet import checksum, link_new


def record_bytes(data: dict) -> bytes:
    # The checksum covers the fields. Requiring this exact spelling on read
    # also catches whitespace changes, repeated keys and edits to the checksum.
    body = json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False)
    digest = hashlib.sha256(body.encode("utf-8")).hexdigest()
    return (json.dumps(
        {**data, "sha256": digest}, indent=2, ensure_ascii=False, allow_nan=False
    ) + "\n").encode("utf-8")


def _read_record(path: Path) -> tuple[dict, str]:
    try:
        if path.is_symlink() or not path.is_file():
            raise ValueError
        original = path.read_bytes()
        data = json.loads(original.decode("utf-8"))
        if not isinstance(data, dict):
            raise ValueError
        data.pop("sha256", None)
        if record_bytes(data) != original:
            raise ValueError
    except (OSError, ValueError, RecursionError) as error:
        raise Refusal(f"{path.name} is missing, unreadable or changed.") from error
    return data, hashlib.sha256(original).hexdigest()


def verify_file(path: Path, expected: str) -> None:
    try:
        actual = checksum(path)
    except (Refusal, OSError, ValueError) as error:
        raise Refusal(f"Cannot read {path.name!r}.") from error
    if actual != expected:
        raise Refusal(f"{path.name!r} has changed.")


def verify_sources(folder: Path, card: dict) -> None:
    files = [card["order"], card["prompt"], *card["inputs"]]
    if card["check"]["exit"] is not None:
        files.extend([card["check"]["report"], card["check"]["pairs"]])
    for entry in files:
        verify_file(folder / entry["path"], entry["sha256"])


def _verified(path: Path) -> tuple[str, str]:
    if path.name != "card.json":
        raise Refusal("Give the card.json file.")
    card, digest = _read_record(path)
    verify_sources(path.parent, card)
    verify_file(path.with_name("card.html"), card["page_sha256"])
    verify_file(path, digest)
    return card["code"], digest


def _require_absent(path: Path) -> None:
    try:
        path.lstat()
    except FileNotFoundError:
        return
    except OSError as error:
        raise Refusal(f"Cannot check {path.name}.") from error
    if path.name == "used.json":
        raise Refusal("This card is already used. Make a new card for another order.")
    raise Refusal(f"{path.name} already exists. Keep the original and make a new card.")


def unused(folder: Path, *, new_card: bool = False) -> None:
    _require_absent(folder / "used.json")
    _require_absent(folder / "agreement.json")
    if new_card:
        _require_absent(folder / "card.json")
        _require_absent(folder / "card.html")


def _sync_folder(folder: Path) -> None:
    if os.name == "nt":
        # Windows cannot open a directory this way. Only the file is synced.
        return
    fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _save(path: Path, data: dict) -> None:
    unfinished = None
    try:
        with TemporaryDirectory(dir=path.parent, prefix=".card-") as temp:
            pending = Path(temp) / "pending"
            with pending.open("wb") as file:
                file.write(record_bytes({
                    **data, "time": datetime.now(timezone.utc).isoformat(),
                }))
                file.flush()
                os.fsync(file.fileno())
            # Only this link decides which caller wins. Never undo a claim,
            # even if cleanup or printing the result fails afterwards.
            link_new(pending, path)
            unfinished = "sync the folder to disk"
            _sync_folder(path.parent)
            unfinished = "remove the temporary folder"
    except (OSError, Refusal) as error:
        if unfinished:
            message = f"Created {path.name} but could not {unfinished}."
            if path.name == "used.json":
                message += " The card is spent. Do not order."
            raise Refusal(message) from error
        raise Refusal(
            f"Cannot create {path.name}. Check the drive and look for another writer."
        ) from error


def agree(path: Path, by: str, words: str, code: str) -> None:
    if not by.strip() or not words.strip():
        raise Refusal("Give a name and the exact words of the reply.")
    try:
        (by + words).encode("utf-8")
    except UnicodeEncodeError as error:
        raise Refusal("The name or the words hold a character that is not valid text.") from error
    expected, digest = _verified(path)
    if expected != code:
        raise Refusal("The reply code does not match this card.")
    unused(path.parent)
    _save(path.with_name("agreement.json"), {
        "code": code, "by": by, "words": words, "card_sha256": digest,
    })


def ready(path: Path, *, use: bool = False) -> str:
    code, digest = _verified(path)
    reply, _ = _read_record(path.with_name("agreement.json"))
    if reply.get("code") != code or reply.get("card_sha256") != digest:
        raise Refusal("The agreement.json belongs to a different card.")
    used = path.with_name("used.json")
    _require_absent(used)
    if use:
        _save(used, {"code": code})
    return code
