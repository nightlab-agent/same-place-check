# Spec

Two commands. Everything stays on the user's computer.

## 1. sheet

    same-place-check sheet guide.mp4 22=run.png 56=brake.png -o review

`22=run.png` means: run.png is the picture for frame 22 of the film. Frames count from 0, in the order they are shown.

It writes into the folder given with `-o`:

- `sheet.png`: one row per pair. Left the film frame, right the picture, same size, the same grid over both, the
  frame number and the file name above. The grid has numbers on its edges, so a person can read off a box.
- `frame-22.png`, `frame-56.png`: the exact frames, at the film's own size.
- `pairs.json`: the starter file. Film and pictures with their SHA-256, the frame numbers, the film's size, frame
  rate and frame count, and for each pair an empty list `still` for the boxes.

It refuses, with one plain sentence that names the file or number, and writes nothing:

- a film or picture that is missing or cannot be read;
- a frame the film does not have (the sentence gives the last one it has);
- a frame number that is negative, not a whole number, or given twice;
- a picture whose shape differs from the film's by more than one percent (it never stretches or crops);
- an output folder that already holds a `pairs.json`, because a person's boxes are in it. `--force` replaces it.

The film's display rotation and non-square pixels count: the frame must look the way a player shows it. If that
cannot be guaranteed, refuse.

## 2. check

    same-place-check check review/pairs.json

A person has put boxes into `still`, each with a name: `{"name": "floor", "box": [x0, y0, x1, y1]}`, as fractions of
the picture from 0 to 1. Each box is judged alone: outlines, amount of detail, light, colour. A small shift is allowed.

Exit 0: no warning. Exit 1: look here. Exit 2: no reliable comparison (missing or changed file, no box, a box too
small or too plain to judge). It writes `report.png` (pairs with the differences in red) and `report.json`.

Every limit used for a warning stands in the report beside the measured number.

## Built so far

Nothing. `sheet` is first, then `check`, then the report, then an example with pictures of its own.
