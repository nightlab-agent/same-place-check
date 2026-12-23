import sys
from pathlib import Path

from . import Refusal
from .sheet import make_sheet


HELP = """Usage: same-place-check sheet FILM FRAME=PICTURE ... -o FOLDER [--force]
       same-place-check check PAIRS.json --kind finished|flat

Count from frame 0 in display order. Try this with your own files.
  same-place-check sheet guide.mp4 22=run.png 56=brake.png -o review

Read the grid from the top left. Enter boxes as fractions from 0 to 1 in
pairs.json. Move the sources with the review to keep relative paths intact.
--force replaces the sheet, requested frames and pairs.json, including your boxes.

  same-place-check check review/pairs.json --kind finished

Choose finished for a finished-looking film. Choose flat for a layout where
only the plan outlines matter. Anything the picture adds is not checked in flat mode.
Mark small boxes around important details. Checking for a turn or change of size
needs at least three widely spaced boxes with no warning. If skipped, that check
does not change the exit.
Check replaces report.json and report.png beside pairs.json. Exit 0 means
no warning, 1 means look here, 2 means the comparison is uncertain or unavailable.
"""


def _sheet(args: list[str]) -> None:
    # A leading dash can also belong to a filename or a negative frame.
    positional = []
    output = None
    force = False
    tokens = iter(args)
    for token in tokens:
        if token == "--":
            positional.extend(tokens)
            break
        if token == "--force":
            force = True
        elif token == "-o":
            if output is not None:
                raise Refusal("Give only one output folder with -o.")
            output = next(tokens, None)
        else:
            positional.append(token)
    if not output or len(positional) < 2:
        raise Refusal("Give a film, at least one FRAME=PICTURE and -o FOLDER.")

    pictures = {}
    for pair in positional[1:]:
        number, sep, name = pair.partition("=")
        if not sep or not number or not name:
            raise Refusal(f"Write {pair!r} as FRAME=PICTURE.")
        if not number.isascii() or not number.isdecimal():
            raise Refusal(f"Frame {number!r} must be a whole number starting at 0.")
        try:
            index = int(number)
        except ValueError as error:
            raise Refusal(f"Frame number {number!r} is too long.") from error
        if index in pictures:
            raise Refusal(f"Frame {index} was given twice.")
        pictures[index] = Path(name)
    make_sheet(Path(positional[0]), pictures, Path(output), force)


def _check(args: list[str]) -> int:
    from .check import check

    if len(args) == 3 and args[0] == "--kind":
        args = [args[2], *args[:2]]
    if len(args) != 3 or args[1] != "--kind" or args[2] not in ("finished", "flat"):
        raise Refusal("Give a pairs.json file and choose --kind finished or --kind flat.")
    report = check(Path(args[0]), args[2])
    if report["kind"] == "flat":
        print(report["note"])
    for number, pair in enumerate(report["pairs"], 1):
        label = f'Pair {number} (frame {pair["frame"]})'
        whole = pair["whole_picture"]
        stream = sys.stderr if whole["exit"] else sys.stdout
        print(f'{label} - {whole["message"]}', file=stream)
        if not pair["still"]:
            print(label + ", no boxes to judge.", file=sys.stderr)
        for index, box in enumerate(pair["still"], 1):
            stream = sys.stderr if box["exit"] else sys.stdout
            name = box["name"]
            print(f'{label}, box {index} {name!r} - {box["message"]}', file=stream)
    return report["exit"]


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if args and args[-1] in ("--help", "-h") and args[:-1] in ([], ["sheet"], ["check"]):
        print(HELP, end="")
        return 0
    try:
        if args and args[0] == "check":
            return _check(args[1:])
        if not args or args[0] != "sheet":
            raise Refusal("Use same-place-check --help for instructions.")
        _sheet(args[1:])
    except Refusal as error:
        print(" ".join(str(error).splitlines()), file=sys.stderr)
        return 2
    return 0
