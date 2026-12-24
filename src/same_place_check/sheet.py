"""Build a review in private and publish the editable file last."""

import hashlib
import json
import os
from contextlib import contextmanager, suppress
from dataclasses import asdict
from pathlib import Path
from tempfile import TemporaryDirectory

from . import Refusal
from .film import extract
from .grid import draw_sheet


def checksum(path: Path) -> str:
    try:
        if not path.is_file():
            raise Refusal(f"Cannot read file {path}.")
        digest = hashlib.sha256()
        with path.open("rb") as file:
            for block in iter(lambda: file.read(1024 * 1024), b""):
                digest.update(block)
    except OSError as error:
        raise Refusal(f"Cannot read file {path}.") from error
    return digest.hexdigest()


def source_file(path: Path, folder: Path) -> dict[str, str]:
    try:
        # Resolve directories before computing '..' through a possible link.
        source = path.parent.resolve() / path.name
        root = folder.resolve()
        relative = Path(os.path.relpath(source, root))
        # A relative path can still spell out a login when it crosses home.
        home = Path.home().resolve()
        if source.is_relative_to(home) and not root.is_relative_to(home):
            raise Refusal(
                f"Put {folder} under your home folder to keep your login out of "
                f"the path to {path}."
            )
    except (OSError, RuntimeError) as error:
        raise Refusal(f"Cannot read file {path}.") from error
    except ValueError as error:
        raise Refusal(f"Keep {path} and {folder} on the same drive.") from error
    try:
        relative.as_posix().encode("utf-8")
    except UnicodeEncodeError as error:
        raise Refusal(f"Rename {path} so its path can be saved as UTF-8.") from error
    return {"path": relative.as_posix(), "sha256": checksum(path)}


def _protect(folder: Path, names: list[str], sources: list[Path], force: bool) -> None:
    for name in names:
        target = folder / name
        if target.is_symlink() or target.exists():
            if not force:
                raise Refusal(
                    f"{target} exists. Replacing it with --force deletes "
                    "any boxes in pairs.json."
                )
            if target.is_symlink() or not target.is_file():
                raise Refusal(f"Only a regular file can be replaced at {target}.")
            if any(source.exists() and source.samefile(target) for source in sources):
                raise Refusal(f"Cannot replace input file {target}.")


@contextmanager
def writing(folder: Path):
    lock = folder / ".sheet-writing"
    try:
        lock.mkdir()
    except FileExistsError as error:
        raise Refusal(f"Check {lock} for a running or interrupted review.") from error

    try:
        yield lock
    finally:
        # Keep backups for recovery if rollback itself was interrupted.
        if not any(lock.iterdir()):
            lock.rmdir()


def link_new(source: Path, target: Path) -> None:
    """Publish a complete file without replacing even a late arrival."""
    try:
        os.link(source, target)
    except FileExistsError as error:
        raise Refusal(f"Found a new {target.name} in {target.parent}.") from error


def publish(
    stage: Path, lock: Path, names: list[str], sources: list[Path], force: bool
) -> None:
    folder = lock.parent
    manifest = folder / names[0]
    # Retire the old manifest first, before replacing any PNG. A killed
    # writer leaves its backups under the lock, never a mixed review.
    saved = []
    installed = []
    try:
        _protect(folder, names, sources, force)
        for name in names:
            target = folder / name
            if force and target.exists():
                target.replace(lock / (name + ".old"))
                saved.append(name)
        for name in names[1:]:
            if force:
                (stage / name).replace(folder / name)
            else:
                link_new(stage / name, folder / name)
            installed.append(name)
        if force:
            (stage / "pending").replace(manifest)
        else:
            link_new(stage / "pending", manifest)
    except (OSError, Refusal):
        for name in installed:
            target = folder / name
            if not force:
                # The staged link lets us recognise our own file on rollback.
                # Leave a page another writer put in its place alone.
                try:
                    if not os.path.samestat(target.lstat(), (stage / name).stat()):
                        continue
                except FileNotFoundError:
                    continue
            target.unlink()
        for name in reversed(saved):
            (lock / (name + ".old")).replace(folder / name)
        raise
    for name in saved:
        (lock / (name + ".old")).unlink()


def make_sheet(
    path: Path, pictures: dict[int, Path], folder: Path, force: bool
) -> None:
    sources = list(dict.fromkeys([path, *pictures.values()]))
    names = ["pairs.json", "sheet.png", *(f"frame-{n}.png" for n in pictures)]
    try:
        _protect(folder, ["pairs.json"], sources, force)
        files = {source: source_file(source, folder) for source in sources}
        parent = folder
        missing = []
        while not parent.is_dir():
            if parent.exists() or parent == parent.parent:
                raise Refusal(f"Cannot use {folder} as the output folder.")
            missing.append(parent)
            parent = parent.parent
        with TemporaryDirectory(dir=parent, prefix=".sheet-") as temp:
            stage = Path(temp)
            film = extract(path, list(pictures), stage)
            draw_sheet(stage, film, pictures)
            for source, original in files.items():
                if source_file(source, folder) != original:
                    raise Refusal(f"{source} changed while making the sheet.")
            data = {
                "film": {**files[path], **asdict(film)},
                "pairs": [
                    {"frame": index, "picture": files[picture], "still": []}
                    for index, picture in pictures.items()
                ],
            }
            (stage / "pending").write_text(
                json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
            try:
                folder.mkdir(parents=True, exist_ok=True)
                with writing(folder) as lock:
                    publish(stage, lock, names, sources, force)
            except (OSError, Refusal):
                # rmdir leaves any concurrent writer's files and lock intact.
                for directory in missing:
                    with suppress(OSError):
                        directory.rmdir()
                raise
    except OSError as error:
        raise Refusal(f"Cannot write the review in {folder}.") from error
