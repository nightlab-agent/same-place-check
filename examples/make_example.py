"""Draw a small guide film and two reference pictures to try same-place-check on.

    python make_example.py FOLDER          writes guide.mkv, before.png, after.png,
                                           order.json and prompt.txt
    python make_example.py --mark REVIEW   puts the example's boxes into REVIEW/pairs.json

In after.png the window has moved away from the lamp. Everything else is where the film has it.
"""

import json
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

SIZE = 960, 540
BOXES = {
    "window": [0.52, 0.10, 0.92, 0.58],
    "door": [0.08, 0.14, 0.32, 0.74],
    "floor": [0.0, 0.76, 1.0, 1.0],
}

# For the card command. The service and the price are made up.
ORDER = {
    "name": "Courtyard, the ball rolls",
    "service": "an example, no real service",
    "settings": {"seconds": 2, "size": "960x540"},
    "price": "48 credits",
    "prompt": "prompt.txt",
    "inputs": [
        {"file": "guide.mkv", "job": "the movement"},
        {"file": "before.png", "job": "the look, and the first picture"},
        {"file": "after.png", "job": "the last picture"},
    ],
    "check": "../review/report.json",
    "open": ["whether the lamp stays where it is"],
}


def scene(ball: int, window: int = 620, finished: bool = False) -> Image.Image:
    """The courtyard. Only the ball moves in the film."""
    image = Image.new("RGB", SIZE, "#d9c7a3")
    draw = ImageDraw.Draw(image)
    # the door, with a round window and planks
    draw.rectangle((110, 110, 270, 390), fill="#7b4a2d", outline="#2b1a10", width=6)
    for x in (150, 190, 230):
        draw.line((x, 200, x, 384), fill="#4a2a18", width=4)
    draw.ellipse((160, 130, 220, 190), fill="#a8d4e6", outline="#2b1a10", width=5)
    # the window with its bars, and the lamp beside it
    draw.rectangle((window, 90, window + 170, 270), fill="#8fc3dc", outline="#2b1a10", width=6)
    draw.line((window + 85, 90, window + 85, 270), fill="#2b1a10", width=5)
    draw.line((window, 180, window + 170, 180), fill="#2b1a10", width=5)
    draw.line((850, 70, 850, 130), fill="#222222", width=5)
    draw.ellipse((830, 130, 870, 170), fill="#ffd86b", outline="#222222", width=4)
    # the floor and its joints
    draw.rectangle((0, 400, 960, 540), fill="#8d8f98")
    for y in (400, 440, 490):
        draw.line((0, y, 960, y), fill="#4b4d57", width=4)
    for x in range(-600, 1600, 130):
        draw.line((480 + (x - 480) // 2, 400, x, 540), fill="#4b4d57", width=4)
    draw.ellipse((ball, 330, ball + 60, 390), fill="#d8402f", outline="#5a140c", width=4)
    if finished:  # light the picture has and the film does not
        draw.polygon([(300, 0), (420, 0), (560, 60), (440, 60)], fill="#ecdfc2")
        return image
    return image.filter(ImageFilter.GaussianBlur(1))


def make(folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    film = folder / "guide.mkv"
    command = [
        "ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
        "-s", f"{SIZE[0]}x{SIZE[1]}", "-r", "24", "-i", "-",
        "-c:v", "ffv1", "-pix_fmt", "bgr0", str(film),
    ]
    frames = b"".join(scene(300 + 4 * n).tobytes() for n in range(48))
    subprocess.run(command, input=frames, check=True)
    scene(300 + 4 * 12, finished=True).save(folder / "before.png")
    scene(300 + 4 * 36, window=540, finished=True).save(folder / "after.png")

    (folder / "order.json").write_text(json.dumps(ORDER, indent=2) + "\n", encoding="utf-8")
    (folder / "prompt.txt").write_text(
        "A red ball rolls across the courtyard. The camera stands still.\n", encoding="utf-8"
    )


def mark(review: Path) -> None:
    path = review / "pairs.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    for pair in data["pairs"]:
        pair["still"] = [{"name": name, "box": box} for name, box in BOXES.items()]
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--mark":
        mark(Path(sys.argv[2]))
    elif len(sys.argv) == 2 and not sys.argv[1].startswith("-"):
        make(Path(sys.argv[1]))
    else:
        sys.exit(__doc__)
