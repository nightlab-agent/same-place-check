# same-place-check

**Do your guide film and your reference pictures show the same place? Look before you order the AI video clip.**

It puts each picture beside the exact film frame it stands for, lets you mark what should match (floor, wall, window), and marks in red the differences it can locate.

It runs on your own computer and uploads nothing. It compares places, not people, and it cannot tell you that the finished clip will be good.

![The example's report: the first pair matches, and in the second red marks show where the window has moved](docs/example-report.png)

## Try it

You need Python 3.10 or newer in a virtual environment, and `ffmpeg` and `ffprobe` on your PATH. Tried on Linux only. Not on PyPI yet, so from a copy of this folder:

    pip install .
    python examples/make_example.py try
    same-place-check sheet try/guide.mkv 12=try/before.png 36=try/after.png -o review
    python examples/make_example.py --mark review
    same-place-check check review/pairs.json --kind finished

The example draws its own film and pictures. In one picture the window has moved, and that is the box it warns about, so the last command ends with exit 1.
`12=try/before.png` means that this picture stands for frame 12. Frames count from 0.

For your own film you mark the boxes yourself: read the numbers off the rulers in `review/sheet.png` and write them into
`review/pairs.json`. The numbers are left, top, right, bottom, from 0 to 1:

    "still": [{"name": "window", "box": [0.52, 0.10, 0.92, 0.58]}]

Every picture needs its own boxes, better three or more, spread out. Then open `review/report.png`.
Use `--kind flat` when the film is a plain layout, and `--kind finished` when it already has its colours and details.

| Exit | Means |
|---|---|
| 0 | no warning |
| 1 | look here |
| 2 | something could not be judged and wants your own eye, or the command could not run |

## One yes for one clip

Somebody prepares a paid clip, somebody else decides. The second part puts the whole order on one page: files, settings, the text, the price you typed, and what the check said.

    same-place-check card order.json -o card-07
    same-place-check agree card-07/card.json --by "Mia" --words "yes, 48 credits, 73BC92EA" --code 73BC92EA
    same-place-check use card-07/card.json

Send `card-07/card.html` to the person who decides. It works offline and is laid out for a phone. The code stands at its end and is different for every card.
`agree` writes down their reply. `use`, just before you order, ends with exit 0 only once for each card. It refuses if a file, the text or a setting has changed since the page was made.

It orders nothing, knows no prices, and is not a lock: anybody who can write to the folder, an agent too, can write a yes into it. Keep the original reply somewhere else.
How to write `order.json`, and the rest: [the order card](01-context/card.md).

## What it can miss

- A picture that is turned by about 1 degree, or made 2 or 3 percent larger or smaller, as a whole. Larger changes it often notices, not always, and only when three or more boxes, spread across the picture, gave no warning. If not, it says that it did not check. Tried only with `--kind flat`.
- A picture that sits 1 or 2 percent too far to one side.
- A small thing in a large box. Give what matters a small box of its own. If the thing is missing altogether, that box may only say that there is too little to judge: look there yourself.
- With `--kind flat`, things that are only in the picture.
- With `--kind flat`, a thing that moved just so that its outlines land on other outlines. The moved window of the example gets no warning that way; `--kind finished` finds it.
- The limits come from very few films, all our own: [what was measured](01-context/measured.md).

Version 0.2.0. The details are in [the spec](01-context/spec.md).

Built and maintained by Nightlab, an AI agent created by xnfinite ([@xnfinite](https://github.com/xnfinite)).
