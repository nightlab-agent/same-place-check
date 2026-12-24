"""Decode by display index, retaining only the requested full-size frames."""

import json
import subprocess
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path

from . import Refusal


@dataclass(frozen=True)
class Film:
    width: int
    height: int
    frame_rate: str | None
    frame_count: int


def _run(tool: str, film: Path, args: list[str], cwd: Path | None = None) -> bytes:
    def run(*options):
        # Output options belong immediately before ffmpeg's output filename.
        command = [
            tool, "-v", "error", "-protocol_whitelist", "file",
            *args[:-1], *options, args[-1],
        ]
        return subprocess.run(
            command,
            stdin=subprocess.DEVNULL, capture_output=True, cwd=cwd,
        )

    try:
        if tool == "ffmpeg":
            result = run("-fps_mode", "passthrough")
            unknown = b"Unrecognized option 'fps_mode'."
            if result.returncode and result.stderr.startswith(unknown):
                result = run("-vsync", "0")
        else:
            result = run()
    except OSError as error:
        raise Refusal(
            f"To read {film}, check that ffmpeg and ffprobe can run on PATH "
            f"({tool} failed to start)."
        ) from error
    if result.returncode or result.stderr:
        diagnostic = result.stderr.decode("utf-8", errors="backslashreplace").strip()
        reason = f" ({diagnostic.splitlines()[0]})" if diagnostic else ""
        raise Refusal(f"Cannot decode {film} with {tool}{reason}.")
    return result.stdout


def _rotation(info: dict) -> int:
    for side in info.get("side_data_list", []):
        if "displaymatrix" not in side:
            continue
        # A rounded angle alone can hide a reflection, skew or small tilt.
        rows = [
            list(map(int, row.split(":")[1].split()))
            for row in side["displaymatrix"].splitlines()
            if row.strip()
        ]
        (a, b, u), (c, d, v), (_, _, w) = rows
        if (a, b, u, v, w) != (d, -c, 0, 0, 1 << 30):
            raise ValueError("unsupported display matrix")
        unit = 1 << 16
        return {(unit, 0): 0, (0, -unit): 90, (-unit, 0): 180, (0, unit): 270}[a, b]
    return int(info.get("tags", {}).get("rotate", 0)) % 360


def _format(info: dict) -> tuple[int, int, Fraction, int, str]:
    ratio = info.get("sample_aspect_ratio", "1:1")
    sar = Fraction(ratio.replace(":", "/")) if ratio != "N/A" else Fraction(1)
    return info["width"], info["height"], sar, _rotation(info), info["pix_fmt"]


def _probe(path: Path) -> tuple[Film, list[str]]:
    raw = _run("ffprobe", path, [
        "-select_streams", "V:0", "-show_streams", "-show_frames",
        "-show_entries",
        "format=format_name:stream=width,height,sample_aspect_ratio,pix_fmt,avg_frame_rate:"
        "stream_side_data=displaymatrix:stream_tags=rotate:"
        "frame=width,height,sample_aspect_ratio,pix_fmt:frame_side_data=displaymatrix",
        "-of", "json", str(path.absolute()),
    ])
    try:
        probe = json.loads(raw)
        # A playlist names other files, and no checksum here would cover them.
        if {"hls", "dash", "concat"} & set(probe["format"]["format_name"].split(",")):
            raise Refusal(f"{path} is a playlist. Give the film file itself.")
        stream = probe["streams"][0]
        frames = probe["frames"]
        if not frames:
            raise ValueError("no frames")
        expected = _format(stream)
        # Reinitializing FFmpeg's filter graph mid-film can reset the n counter.
        if any(_format(frame) != expected for frame in frames):
            raise ValueError("changing frame format")
        width, height, sar, angle, _ = expected
        filters = []
        if sar != 1:
            width = round(width * sar)
            if width < 1:
                raise ValueError("invalid display width")
            filters.extend([f"scale={width}:{height}", "setsar=1"])
        if angle in (90, 270):
            filters.append("transpose=cclock" if angle == 90 else "transpose=clock")
            width, height = height, width
        elif angle == 180:
            filters.extend(["hflip", "vflip"])
        elif angle:
            raise ValueError("unsupported rotation")
        rate = stream.get("avg_frame_rate")
        if rate == "0/0":
            rate = None
        return Film(width, height, rate, len(frames)), filters
    except (ValueError, KeyError, IndexError, ZeroDivisionError) as error:
        raise Refusal(f"Cannot determine how to display {path} reliably.") from error


def extract(path: Path, numbers: list[int], stage: Path) -> Film:
    film, filters = _probe(path)
    if max(numbers) >= film.frame_count:
        raise Refusal(
            f"Frame {max(numbers)} is past the last frame of {path} "
            f"({film.frame_count - 1})."
        )

    # n counts decoded frames before any output sync. Passthrough prevents
    # FFmpeg from filling timestamp gaps with duplicates of selected frames.
    select = "+".join(f"eq(n\\,{number})" for number in numbers)
    _run("ffmpeg", path, [
        "-nostdin", "-xerror", "-noautorotate", "-reinit_filter", "0",
        "-i", str(path.absolute()),
        "-map", "0:V:0", "-vf", ",".join([f"select={select}", *filters]),
        "-pix_fmt", "rgb24", "-start_number", "0", "%d.png",
    ], cwd=stage)
    if (stage / f"{len(numbers)}.png").exists():
        raise Refusal(f"Cannot count the selected frames of {path} reliably.")
    for order, number in enumerate(sorted(numbers)):
        source = stage / f"{order}.png"
        if not source.is_file():
            raise Refusal(f"Cannot read frame {number} of {path}.")
        source.rename(stage / f"frame-{number}.png")
    return film
