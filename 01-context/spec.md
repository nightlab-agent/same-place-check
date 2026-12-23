# Spec

Two commands. Everything stays on the user's computer.

## 1. sheet

    same-place-check sheet guide.mp4 22=run.png 56=brake.png -o review

`22=run.png` means run.png is the picture for frame 22 of the film. Frame 0 is the first frame shown.
The tool counts decoded frames in the first video stream (skipping cover art). Frame 22 is the 23rd frame
even when the film starts late or the frame rate changes.

It writes into the folder given with `-o`:

- `sheet.png` has one row per pair in command order. The frame is on the left, the picture on the right, with
  the frame number and file name above. Both fit the same space without stretching or cropping. The rulers run
  from 0 to 1, right and down from the top left of each image. These are the numbers to use for boxes.
- `frame-22.png` and `frame-56.png` are the full frames at display size, without the grid.
- `pairs.json` holds `film` and a list of `pairs`. Each pair has `frame`, `picture` and an empty list `still` for boxes.
  Film and picture each have a `path` and `sha256` of the source file. The film also has display `width` and
  `height`, decoded `frame_count` and the reported average `frame_rate` (a ratio like `"25/1"`, or `null` if unknown).

Paths are relative to `pairs.json`. For the example above, the film is `../guide.mp4`. Move the review and
sources together, keeping their layout. The review contains the selected frames and sheet, with no copy of
the original film or picture files. Check names before sharing.

Success exits 0. A refusal exits 2 with one sentence naming the file or number and leaves the review unchanged.
It refuses the following inputs.

- a film or picture that is missing or cannot be read;
- a frame the film does not have (the sentence gives the last one it has);
- a frame number that is negative, not a whole number, or given twice;
- a picture whose shape differs from the film's by more than one percent (it never stretches or crops);
- paths that would have to include the user's home folder name or cross drives;
- an existing `pairs.json` or other file it would replace. `--force` replaces those files, **including a person's
  boxes**. It leaves other files alone, including frames from earlier runs with different numbers.
  It refuses to overwrite a source file or a symbolic link.

The tool corrects non-square pixels to the nearest whole display width before applying quarter turns.
It reads picture orientation from EXIF. It refuses uncertain display transforms and changes of size,
pixel format, pixel shape or orientation within a film.

The tool publishes `pairs.json` last. Without `--force` it uses a hard link so it cannot overwrite boxes
saved during the run. Use a local drive that supports hard links.
During replacement it moves the old file aside first. If a run stops
with a `.sheet-writing` folder, check that the writer has stopped and save that folder before retrying.
An earlier marked file may be inside as `pairs.json.old`. Move the folder out of the review to release the lock.

## 2. check

    same-place-check check review/pairs.json

A person has put boxes into `still`, each with a name: `{"name": "floor", "box": [x0, y0, x1, y1]}`, as fractions of
the picture from 0 to 1. Each box is judged alone: outlines, amount of detail, light, colour. A small shift is allowed.

Exit 0: no warning. Exit 1: look here. Exit 2: no reliable comparison (missing or changed file, no box, a box too
small or too plain to judge). It writes `report.png` (pairs with the differences in red) and `report.json`.

Every limit used for a warning stands in the report beside the measured number.

## Built so far

Only `sheet` is built. The comparison, report and example are planned.
