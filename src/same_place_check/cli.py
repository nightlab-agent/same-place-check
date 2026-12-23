import sys
from pathlib import Path

from . import Refusal
from .sheet import make_sheet


HELP = """Usage: same-place-check sheet FILM FRAME=PICTURE ... -o FOLDER [--force]

Count from frame 0 in display order. Try this with your own files.
  same-place-check sheet guide.mp4 22=run.png 56=brake.png -o review

Read the grid from the top left. Enter boxes as fractions from 0 to 1 in
pairs.json. Move the sources with the review to keep relative paths intact.
--force replaces the sheet, requested frames and pairs.json, including your boxes.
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


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if args in (["--help"], ["-h"], ["sheet", "--help"], ["sheet", "-h"]):
        print(HELP, end="")
        return 0
    try:
        if not args or args[0] != "sheet":
            raise Refusal("Use same-place-check sheet --help for instructions.")
        _sheet(args[1:])
    except Refusal as error:
        print(" ".join(str(error).splitlines()), file=sys.stderr)
        return 2
    return 0
