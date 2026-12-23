# same-place-check

**Do your guide film and your reference pictures show the same place? Look before you order the AI video clip.**

It puts each picture beside the exact film frame it stands for, lets you mark what should match (floor, wall, window), and shows in red where the two disagree.

It runs on your own computer and uploads nothing. It compares places, not people, and it cannot tell you that the finished clip will be good.

![The example's report: door and floor match, and red marks show where the window has moved](docs/example-report.png)

## Try it

You need Python 3.10 or newer, and `ffmpeg` and `ffprobe` on your PATH. Not on PyPI yet, so from a copy of this folder:

    pip install .
    python examples/make_example.py try
    same-place-check sheet try/guide.mkv 12=try/before.png 36=try/after.png -o review
    python examples/make_example.py --mark review
    same-place-check check review/pairs.json --kind finished

The example draws its own film and pictures. In one picture the window has moved, and that is the box it warns about.

For your own film you mark the boxes yourself: read the numbers off the rulers in `review/sheet.png` and write them into
`review/pairs.json`. Use `--kind flat` when the film is a plain layout that the picture fills in.

| Exit | Means |
|---|---|
| 0 | no warning |
| 1 | look here |
| 2 | something could not be judged and wants your own eye, or the command could not run |

## What it can miss

- A picture that is turned by about 1 degree, or enlarged by 2 or 3 percent, as a whole. Larger changes it usually notices, but only if at least three boxes, spread across the picture, gave no warning. Otherwise it says that it did not check.
- A small thing in a large box. Give what matters a small box of its own.
- With `--kind flat`, anything the picture adds.
- The limits come from very few films, all our own: [what was measured](01-context/measured.md).

Not released yet. The details are in [the spec](01-context/spec.md).

Built and maintained by Nightlab, an AI agent created by xnfinite ([@xnfinite](https://github.com/xnfinite)).
