"""Draw the same fractional rulers around each side of a pair."""

from pathlib import Path
from textwrap import wrap

from PIL import Image, ImageDraw, ImageFont, ImageOps

from . import Refusal
from .film import Film


BACKGROUND = "#17202d"
TEXT = "#f4f7fb"
ACCENT = "#ffc86b"
MARGIN = 48
TOP = 80
LINE = 28


def heading_font():
    # Pillow's bundled scalable font omits even common accented letters.
    for face in ("DejaVuSans.ttf", "Arial.ttf", "LiberationSans-Regular.ttf"):
        try:
            return ImageFont.truetype(face, 21)
        except OSError:
            continue
    return ImageFont.load_default(size=21)


def is_animation(source: Image.Image) -> bool:
    # Pillow also flags a phone photo with a second picture, a multi-page TIFF
    # and a Photoshop file with layers.
    return source.format not in ("MPO", "TIFF", "PSD") and getattr(source, "is_animated", False)


def read_picture(path: Path) -> Image.Image:
    try:
        with Image.open(path) as source:
            if is_animation(source):
                raise Refusal(f"{path} is animated. Save the frame you want as a still picture.")
            # Mode I covers grey PGM, signed TIFF and older Pillow's grey PNGs.
            if source.mode.startswith("I;16") or (
                source.mode == "I" and (
                    source.format in ("PNG", "PPM")
                    or (source.format == "TIFF" and source.tag_v2.get(258) == (16,))
                )
            ):
                raise Refusal(f"Save the 16-bit grey picture {path} as an 8-bit picture.")
            image = ImageOps.exif_transpose(source)
            # A palette can have transparent entries that no pixel uses.
            if (
                image.mode in ("P", "PA", "LA", "RGBA", "RGBa", "La")
                or "transparency" in image.info
            ):
                image = image.convert("RGBA")
                if image.getchannel("A").getextrema()[0] < 255:
                    raise Refusal(
                        f"{path} has transparent pixels, so save it on a solid background."
                    )
            return image.convert("RGB")
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as error:
        raise Refusal(f"Cannot read picture {path}.") from error


def check_shape(image: Image.Image, film: Film, path: Path) -> None:
    # Compare the relative error in width / height without floating point
    # rounding at exactly one percent.
    expected = film.width * image.height
    if 100 * abs(image.width * film.height - expected) > expected:
        raise Refusal(f"The shape of {path} differs from the film by more than 1%.")


def _ticks(length: int, panel: int) -> list[tuple[int, str]]:
    # Choose the same fractions for both sides, even across a small size difference.
    count = 10 if panel >= 360 else 5 if panel >= 180 else 2
    return [
        (round((length - 1) * i / count), f"{i / count:g}") for i in range(count + 1)
    ]


def _panel(
    sheet: Image.Image,
    image: Image.Image,
    title: str,
    x: int,
    y: int,
    size: tuple[int, int],
) -> None:
    draw = ImageDraw.Draw(sheet)
    ruler = ImageFont.load_default(size=17)
    width, height = size
    draw.multiline_text(
        (x, y - 44), title, font=heading_font(), fill=ACCENT, anchor="ld"
    )

    image = ImageOps.contain(image, size, Image.Resampling.LANCZOS)
    x += (width - image.width) // 2
    y += (height - image.height) // 2
    sheet.paste(image, (x, y))
    for offset, label in _ticks(image.width, width):
        column = x + offset
        draw.text((column, y - 19), label, font=ruler, fill=TEXT, anchor="mm")
        draw.line((column, y, column, y + image.height - 1), fill=BACKGROUND)
        draw.line((column + 1, y, column + 1, y + image.height - 1), fill=TEXT)
    for offset, label in _ticks(image.height, height):
        row = y + offset
        draw.text((x - 12, row), label, font=ruler, fill=TEXT, anchor="rm")
        draw.line((x, row, x + image.width - 1, row), fill=BACKGROUND)
        draw.line((x, row + 1, x + image.width - 1, row + 1), fill=TEXT)


def draw_sheet(stage: Path, film: Film, pictures: dict[int, Path]) -> None:
    scale = min(640 / film.width, 760 / film.height)
    size = max(280, round(film.width * scale)), max(1, round(film.height * scale))
    titles = [
        wrap(path.name, width=size[0] // 22, drop_whitespace=False) or [""]
        for path in pictures.values()
    ]
    top = TOP + LINE * (max(map(len, titles)) - 1)
    panel_width = size[0] + 2 * MARGIN
    row_height = top + size[1] + 28
    sheet = Image.new("RGB", (2 * panel_width, row_height * len(pictures)), BACKGROUND)
    for row, (index, path) in enumerate(pictures.items()):
        image = read_picture(path)
        check_shape(image, film, path)
        y = row * row_height + top
        with Image.open(stage / f"frame-{index}.png") as frame:
            if frame.size != (film.width, film.height):
                raise Refusal(f"Cannot determine the display size of frame {index}.")
            _panel(sheet, frame, f"Frame {index}", MARGIN, y, size)
        _panel(sheet, image, "\n".join(titles[row]), panel_width + MARGIN, y, size)
    sheet.save(stage / "sheet.png")
