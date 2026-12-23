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

    same-place-check check review/pairs.json --kind finished
    same-place-check check review/pairs.json --kind flat

Choose one kind for the whole review. Use `finished` for a finished-looking guide, even a soft one.
Use `flat` for a layout that the picture fills in. **Flat checks only whether the picture contains
the film's outlines. Anything the picture adds is not checked.**

Edit only the `still` lists in `pairs.json`. Give every pair at least one box, for example

    "still": [
      {"name": "yard", "box": [0.05, 0.55, 0.2, 0.8]},
      {"name": "floor", "box": [0, 0.84, 0.35, 0.99]}
    ]

Use a different name for each box in a pair. The four numbers are left, top, right and bottom,
from 0 to 1 on the rulers. Mark areas that should stay still. Keep unrelated movement outside.
The command reads the marked file without writing to it. For broken JSON it gives the line and
column when available and uses nearby pair and box labels to help locate the error.

After reading the file, the tool checks the film and every picture against the recorded SHA-256
checksums before judging any boxes. A missing or changed source stops the whole check with exit 2.
It decodes the requested frames again with the same display rules as `sheet`. It ignores saved
frame PNGs. Before publishing, it checks the sources and the marked file again.

### Reading the results

- **0** means no warning in any box. A small change or a repeated pattern can still escape detection.
- **1** means look here. A warning wins even if another box or pair has no reliable comparison.
- **2** means no reliable comparison for at least one box or pair and no warning elsewhere,
  or the command could not run. A pair with no boxes counts as uncertain. An invalid, tiny,
  plain or noisy box cannot give an all-clear. Read the individual results even on exit 1.

The tool replaces `report.json` and `report.png` beside the marked file. JSON gives the kind,
the exit for the review, each pair and each box, and the measured numbers beside their limits.
It includes checksums of the marked file and report PNG. The PNG shows the frame on the left and
picture on the right. Numbers identify the boxes. Red marks show unmatched outline points and,
in finished mode, local light or colour differences. The marks stay inside the boxes. The text
gives the result even when a measure could not locate a particular difference.

A refusal before publication leaves any previous reports in place. Those reports belong to the
earlier run. Both commands use the same `.sheet-writing` lock. During replacement the old JSON
moves aside first and the new JSON appears last. If interrupted, wait until the writer has stopped,
save the lock folder outside the review as described for `sheet` and run again. The folder can hold
private frames and the previous reports as `report.json.old` and `report.png.old`.

### How the numbers work

These are starting limits. [The measurements](measured.md) cover one finished-looking case and
a separate flat plan trial. This implementation uses its own sampling grid and local checks.
The earlier scores give a comparison, not a calibration on other films.

Each pair uses a grid with up to 640 points on its longer side, capped by the smaller input.
The tool crops each box separately before filtering. It needs at least 40 points on each side,
mean grey edge strength of 0.05 on both sides, and at least 38 percent of that strength left
after a 3 by 3 average. The last check guards against noise. Positive shifts go right and down
from film to picture in grid points. Only the overlap after shifting is compared.

For a directional score, the strongest 9 percent of the asking side look for the strongest
24 percent of the other side within three points. Ties count and weak points below 0.05 are
excluded. Directions use eight bins over a half turn, accepting a neighbour. The tool estimates
chance matches by shifting 34 points horizontally, vertically or both, eight ways. The score is
the match fraction minus chance, divided by one minus chance. Fewer than 60 asking points or
60 control samples, or a chance fraction of 1, gives no answer.

- **Flat** chooses the most matched film points within six points per axis. A score at or below
  0.20 warns. At or above 0.35 gives no warning. The gap and a missing score give exit 2.
- **Finished** chooses the best correlation of horizontal and vertical edge strengths within five
  points per axis. Both directional scores use that same shift. For all three scores, low means
  at most 0.70 and high means at least 0.85. A missing score or a low correlation opposed by a high
  directional score, or vice versa, calls for a person's eye.
- The finished comparison also adjusts the film's brightness by up to a factor of 1.25 either way.
  It compares the strength of sharp edges after that adjustment using the smaller root mean square
  gradient divided by the larger. Below 0.50, blur alone could explain a large difference, so the
  box is uncertain. Up to 0.85, a match is described as softer.
- Subject to those uncertainty checks, three low scores warn. So does a strong local difference,
  even if the box mostly matches. The tool averages 13 by 13 patches and takes the largest absolute
  brightness difference and the largest spread between red, green and blue channel differences,
  in 8-bit channel units. Either at 75 or more warns. No warning requires both below 40 and all
  three outline scores high. Anything left over is uncertain.
