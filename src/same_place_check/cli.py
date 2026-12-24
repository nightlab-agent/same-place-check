import sys
from contextlib import suppress
from pathlib import Path

from . import Refusal
from .sheet import make_sheet


HELP = """Usage: same-place-check sheet FILM FRAME=PICTURE ... -o FOLDER [--force]
       same-place-check check PAIRS.json --kind finished|flat
       same-place-check card ORDER.json -o FOLDER
       same-place-check agree CARD/card.json --by NAME --words WORDS --code CODE
       same-place-check ready CARD/card.json
       same-place-check use CARD/card.json

Count from frame 0 in display order. Try this with your own files.
  same-place-check sheet guide.mp4 22=run.png 56=brake.png -o review
For an animated reference, save the frame you want as a still picture first.

Read the grid from the top left. Add boxes to each still list in pairs.json.
Use left, top, right, bottom from 0 to 1, not width and height.
  {"name": "window", "box": [0.52, 0.10, 0.92, 0.58]}
Move the sources with the review to keep relative paths intact.
--force deletes your boxes and replaces pairs.json, the sheet and requested
frames. Earlier reports stay in place until you run check again.

  same-place-check check review/pairs.json --kind finished

Choose finished for a finished-looking film. Choose flat for a layout where
only the plan outlines matter. Anything the picture adds is not checked in flat mode.
Mark small boxes around important details. Checking for a turn or change of size
needs at least three widely spaced boxes with no warning. If skipped, that check
does not change the exit.
Check writes report.json and report.png beside pairs.json. It replaces only
reports it recognises. Exit 0 means no warning, 1 means look here, 2 means
the comparison is uncertain or unavailable.

For a paid clip, make a new card and read card.html. Ask for the price and
the code at the end of the page in the reply. Agree records the exact words.
Anyone with write access can do this. Keep the original reply separately.
Ready only reads. Run use just before ordering and proceed only on exit 0.
Use marks one card used once. Even a failed order needs a new card and yes.
These commands exit 2 on refusal. None sends an order.
Output errors also exit 2. If used.json exists, the card is spent.
"""


def _write(text: str, *, error: bool = False) -> None:
    stream = sys.stderr if error else sys.stdout
    if stream is None:
        raise Refusal("Cannot write output.")
    try:
        print(text, file=stream, flush=True)
    except (OSError, ValueError) as cause:
        # A second flush at interpreter shutdown can replace our exit with 120.
        with suppress(OSError, ValueError):
            stream.close()
        raise Refusal("Cannot write output.") from cause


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
    folder = Path(output)
    make_sheet(Path(positional[0]), pictures, folder, force)
    _write(f"Wrote {folder / 'sheet.png'}. Next, put boxes in {folder / 'pairs.json'}.")
    if (folder / "report.json").exists() or (folder / "report.png").exists():
        _write(
            f"The earlier report files in {folder} are unchanged. "
            "Run check again after marking the boxes.",
            error=True,
        )


def _check(args: list[str]) -> int:
    from .check import check

    if len(args) == 3 and args[0] == "--kind":
        args = [args[2], *args[:2]]
    if len(args) != 3 or args[1] != "--kind" or args[2] not in ("finished", "flat"):
        raise Refusal("Give a pairs.json file and choose --kind finished or --kind flat.")
    path = Path(args[0])
    report = check(path, args[2])
    if report["kind"] == "flat":
        _write(report["note"])
    for number, pair in enumerate(report["pairs"], 1):
        label = f'Pair {number} (frame {pair["frame"]})'
        whole = pair["whole_picture"]
        _write(f'{label} - {whole["message"]}', error=bool(whole["exit"]))
        if not pair["still"]:
            _write(label + ", no boxes to judge.", error=True)
        for index, box in enumerate(pair["still"], 1):
            name = box["name"]
            _write(f'{label}, box {index} {name!r} - {box["message"]}', error=bool(box["exit"]))
    _write(f"Report: {path.parent / 'report.png'}")
    return report["exit"]


def _card(command: str, args: list[str]) -> None:
    from .agreement import agree, ready

    if command == "card":
        from .card import make_card

        if len(args) == 3 and args[0] == "-o":
            args = [args[2], *args[:2]]
        if len(args) != 3 or args[1] != "-o" or not all(args):
            raise Refusal("Give an order.json file and -o FOLDER.")
        result = make_card(Path(args[0]), Path(args[2]))
        _write(f"Check: {result}")
        _write("Wrote card.json and card.html. Read card.html before agreeing.")
    elif command == "agree":
        if len(args) != 7 or set(args[1::2]) != {"--by", "--words", "--code"}:
            raise Refusal("Give card.json, --by NAME, --words WORDS and --code CODE.")
        options = dict(zip(args[1::2], args[2::2]))
        agree(Path(args[0]), options["--by"], options["--words"], options["--code"])
        _write("Recorded the reply in agreement.json.")
    else:
        if len(args) != 1:
            raise Refusal("Give one card.json file.")
        code = ready(Path(args[0]), use=command == "use")
        if command == "use":
            try:
                _write(f"Card {code} marked used for one order.")
            except Refusal as error:
                raise Refusal(f"{error} The card is spent (used.json). Do not order.") from error
        else:
            _write(f"Card {code} is ready. Run use just before ordering.")


def main(argv: list[str] | None = None) -> int:
    try:
        for stream in (sys.stdout, sys.stderr):
            if hasattr(stream, "reconfigure") and not stream.closed:
                stream.reconfigure(errors="backslashreplace")
        args = sys.argv[1:] if argv is None else argv
        orders = ("card", "agree", "ready", "use")
        if args and args[-1] in ("--help", "-h") and (
            len(args) == 1 or len(args) == 2 and args[0] in ("sheet", "check", *orders)
        ):
            _write(HELP.rstrip())
            return 0
        if args and args[0] in orders:
            _card(args[0], args[1:])
            return 0
        if args and args[0] == "check":
            return _check(args[1:])
        if not args or args[0] != "sheet":
            raise Refusal("Use same-place-check --help for instructions.")
        _sheet(args[1:])
        return 0
    except Refusal as error:
        message = " ".join(str(error).splitlines())
    except Exception as error:
        # Exit 1 is reserved for a comparison warning.
        message = f"Unexpected error ({type(error).__name__})."
    with suppress(Refusal):
        _write(message, error=True)
    return 2
