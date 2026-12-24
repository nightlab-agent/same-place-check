import json
import struct
import subprocess
from math import cos, radians, sin
from pathlib import Path

from PIL import Image, ImageDraw

from same_place_check.cli import main


PAIRS = Path("review/pairs.json")
REPORT = Path("review/report.json")
PNG = Path("review/report.png")
YARD = {"name": "yard", "box": [0.05, 0.1, 0.6, 0.9]}
WALL = {"name": "wall", "box": [0.65, 0.1, 0.95, 0.9]}
WHOLE = {"name": "hall", "box": [0, 0, 1, 1]}


def scene(lamp=True, colour="goldenrod"):
    image = Image.new("RGB", (1280, 720), "#253248")
    pen = ImageDraw.Draw(image)
    for x in (112, 284, 468, 640, 870, 985, 1100):
        pen.rectangle((x, 120, x + 72, 564), "#afb8c0")
        pen.rectangle((x + 14, 140, x + 58, 540), "#344455")
        pen.line((x, 240, x + 72, 350), "#ededed", 12)
    pen.polygon([(80, 540), (294, 346), (494, 588)], "#8196ae")
    if lamp:
        pen.ellipse((134, 150, 390, 406), colour)
    return image


def posts(sign):
    image = Image.new("RGB", (1280, 720), "#242424")
    pen = ImageDraw.Draw(image)
    for x in range(20, 1280, 80):
        pen.rectangle((x, 48, x + 19, 674), "#dddddd")
    if sign:
        pen.rectangle((614, 278, 644, 352), "white")
    return image


def review(film, picture, boxes=(YARD,)):
    film.save("original.png")
    subprocess.run([
        "ffmpeg", "-v", "error", "-i", "original.png", "-c:v", "ffv1", "film.mkv"
    ], check=True)
    picture.save("ref.png")
    assert main(["sheet", "film.mkv", "0=ref.png", "-o", "review"]) == 0
    data = json.loads(PAIRS.read_bytes())
    data["pairs"][0]["still"] = boxes
    PAIRS.write_text(json.dumps(data), encoding="utf-8")


def check(expected, kind="finished"):
    original = PAIRS.read_bytes()
    code = main(["check", str(PAIRS), "--kind", kind])
    assert PAIRS.read_bytes() == original
    assert code == expected
    data = json.loads(REPORT.read_bytes())
    assert data["exit"] == code and data["kind"] == kind
    assert "approved" not in str(data) and "passed" not in str(data)
    with Image.open(PNG) as image:
        image.verify()
    return data["pairs"][0]["still"]


def windows():
    image = Image.new("RGB", (600, 360), "#202830")
    pen = ImageDraw.Draw(image)
    for x in range(50, 600, 100):
        for y in range(45, 360, 90):
            pen.rectangle((x - 21, y - 24, x + 21, y + 24), "#dddddd")
            pen.rectangle((x - 16, y - 20, x - 4, y + 18), "#485360")
            pen.line((x + 3, y + 10, x + 15, y - 14), "#303030", 4)
    return image


def window_boxes(centres):
    return [
        {
            "name": f"window {x} {y}",
            "box": [(x - 42) / 600, (y - 40) / 360, (x + 42) / 600, (y + 40) / 360],
        }
        for x, y in centres
    ]


WINDOWS = [(x, y) for x in (150, 250, 350, 450) for y in (135, 225)]


def numbered_film(path, kind="normal", numbers=range(30), pix_fmt="yuv420p"):
    # Six bits across the top survive lossy encoding. The lower half is black.
    frames = []
    for n in numbers:
        image = Image.new("RGB", (192, 96))
        for bit in range(6):
            if n & (1 << bit):
                x = 32 * bit
                ImageDraw.Draw(image).rectangle((x, 0, x + 31, 47), "white")
        frames.append(image.tobytes())

    options = {
        "normal": [],
        "b": ["-bf", "3", "-x264-params", "b-adapt=0"],
        "variable": ["-vf", "setpts=PTS+10*gte(N\\,12)"],
        "offset": ["-output_ts_offset", "5"],
        "wide": ["-vf", "setsar=3/2"],
    }

    def encode(option, value):
        return subprocess.run(
            [
                "ffmpeg", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                "-s", "192x96", "-r", "25", "-i", "-", "-c:v", "libx264",
                "-pix_fmt", pix_fmt, option, value, *options[kind], str(path.absolute()),
            ],
            input=b"".join(frames), stderr=subprocess.PIPE,
        )

    result = encode("-fps_mode", "passthrough")
    if result.returncode and result.stderr.startswith(b"Unrecognized option 'fps_mode'."):
        result = encode("-vsync", "0")
    result.check_returncode()


def rotated_film(angle, output):
    # Older ffmpeg lacks -display_rotation. Set the display matrix in the
    # single MP4 track header, just before its final width and height.
    film = bytearray(Path("guide.mp4").read_bytes())
    header = film.index(b"tkhd") - 4
    length, = struct.unpack_from(">I", film, header)
    offset = header + length - 8 - 36
    unit = 1 << 16
    a, b = round(unit * cos(radians(angle))), round(unit * sin(radians(angle)))
    identity = (unit, 0, 0, 0, unit, 0, 0, 0, 1 << 30)
    assert struct.unpack_from(">9i", film, offset) == identity
    struct.pack_into(">9i", film, offset, a, -b, 0, b, a, 0, 0, 0, 1 << 30)
    Path(output).write_bytes(film)


def read_bits(path):
    with Image.open(path) as image:
        pixels = image.convert("L")
        return sum(1 << i for i in range(6) if pixels.getpixel((32 * i + 16, 24)) > 127)


def refuse(capsys, *args):
    assert main(["sheet", *args, "-o", "review"]) == 2
    error = capsys.readouterr().err
    assert len(error.splitlines()) == 1
    assert error.endswith(".\n")
    return error
