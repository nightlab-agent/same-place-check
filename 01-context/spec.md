# Spec

Everything stays on the user's computer. This page covers `sheet` and `check`.
The four commands for an order are in [the order card](card.md).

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

Success exits 0 and names the sheet and the file to mark. If earlier reports are present,
the command leaves them in place and warns that they have not been updated, even with `--force`.
An input refusal exits 2 with one line naming the file or number and leaves the review unchanged.
It refuses the following inputs.

- a film or picture that is missing or cannot be read;
- a source path that cannot be saved as UTF-8;
- an animated reference picture, including animated GIF, WebP and PNG (APNG).
  Save the frame you want as a still picture. A phone photo with a second picture
  (MPO), a multi-page TIFF and a layered Photoshop file count as pictures.
- a picture with transparent or partly transparent pixels. Save it on the background
  you want to compare. A fully opaque picture with an alpha channel is fine;
- a 16-bit grey picture. Convert it to 8-bit grey or RGB first;
- a playlist that only names other files (HLS, DASH or an ffmpeg concat list);
- a frame the film does not have (the message gives the last one it has);
- a frame number that is negative, not a whole number, or given twice;
- a picture whose shape differs from the film's by more than one percent (it never stretches or crops);
- paths that would have to include the user's home folder name or cross drives;
- an existing `pairs.json` or other file it would replace. `--force` replaces those files, **including a person's
  boxes**. It leaves other files alone, including frames from earlier runs with different numbers.
  It refuses to overwrite a source file or a symbolic link.

The tool corrects non-square pixels to the nearest whole display width before applying quarter turns.
It reads picture orientation from EXIF. It refuses uncertain display transforms and changes of size,
pixel format, pixel shape or orientation within a film.
For frame extraction it tries `-fps_mode passthrough` and retries with `-vsync 0`
only if ffmpeg reports that it does not recognise the option. Apart from that
retry, either media tool returning an error or writing to standard error stops
the review. The refusal includes the first error line when available.

The tool publishes `pairs.json` last. Without `--force` it uses hard links so it cannot overwrite boxes
or any other file saved during the run. Use a local drive that supports hard links.
During replacement it moves the old file aside first. If a run stops
with a `.sheet-writing` folder, check that the writer has stopped and save that folder before retrying.
An earlier marked file may be inside as `pairs.json.old`. Move the folder out of the review to release the lock.
A stopped run can also leave a private folder whose name starts with `.sheet-`. It holds unfinished
frames and can be deleted once the writer has stopped.

## 2. check

    same-place-check check review/pairs.json --kind finished
    same-place-check check review/pairs.json --kind flat

Choose one kind for the whole review. Use `finished` for a finished-looking guide, even a soft one.
Use `flat` for a layout that the picture fills in. **Flat looks for the film's outlines in the
picture. Anything the picture adds is not checked.** Both kinds use the shifts of matching
boxes to look for a turn or change of size across the picture.

Edit only the `still` lists in `pairs.json`. Give every pair at least one box, for example

    "still": [
      {"name": "yard", "box": [0.05, 0.55, 0.2, 0.8]},
      {"name": "floor", "box": [0, 0.84, 0.35, 0.99]}
    ]

Use a different name for each box in a pair. The four numbers are left, top, right and bottom,
from 0 to 1 on the rulers. Mark areas that should stay still. Keep unrelated movement outside.
For the whole picture check, spread at least three boxes across the frame.

**Mark small boxes around what matters.** In one flat test drawing, removing a sign between
posts still scored 0.994 over the whole frame and 0.782 in a close box that included a wire
and edges of two posts. Both gave no warning. With a larger sign in a clear gap, removing
it scored 0.911 over the whole frame. A box around just that sign gave exit 2 because the
picture was blank there. Check important objects by eye even in a small box.

The command reads the marked file without writing to it. For broken JSON it gives the line and
column when available and uses nearby pair and box labels to help locate the error.

After reading the file, the tool checks the film and every picture against the recorded SHA-256
checksums before judging any boxes. A missing or changed source stops the whole check with exit 2.
It reads pictures and decodes the requested frames again with the same rules as `sheet`. It ignores saved
frame PNGs. Before publishing, it checks the sources and the marked file again.

### Reading the results

- **0** means no warning in the boxes or in any whole picture check that ran. A small change
  or a repeated pattern can still escape detection.
- **1** means look here. A warning wins even if another box or pair has no reliable comparison.
- **2** means the command could not run, or at least one comparison is uncertain and
  none gave a warning. A possible turn or size change can be uncertain. So can a box
  that is invalid, tiny, plain or noisy. A pair with no boxes counts as uncertain.
  Read the individual results even on exit 1.

Both commands escape characters the console cannot show. An unexpected exception during
the command gives one error line and exit 2. If the command cannot write its output,
it also exits 2. The files may already have been written. In that case the exit in
`report.json` still describes the comparison.

The terminal and both reports give a separate whole picture result for each pair. If too
few boxes gave no warning or their centres are too close together, the result says the
whole picture was not checked for turning or size. Skipping this check leaves the box
results to decide the exit.

The tool writes `report.json` and `report.png` beside the marked file and prints the PNG path.
It recognises earlier reports by the fields and checksums in `report.json`. If `report.png`
exists, its checksum must match that report. The marked file can change between runs.
If the tool cannot identify the existing files, it refuses to replace them. Move them to
another folder before trying again.

JSON gives the kind, the exit for the review, each pair and each box, and box
measurements beside their limits.
It includes checksums of the marked file and report PNG.
Each pair's `whole_picture` gives `checked`, `exit` (null if skipped), `message`, the number
of distinct eligible centres (`centres`) and the number of eligible boxes at the shift limit
(`at_limit`).

The PNG shows the frame on the left and
picture on the right. Numbers identify the boxes. Red marks show unmatched outline points and,
in finished mode, local light or colour differences. The marks stay inside the boxes. The text
gives the result even when a measure could not locate a particular difference.
If only one side has too little detail, the message names that side and asks whether
something is missing. The box still gets exit 2. When the finished comparison calls
one side softer, it names the side with weaker edges after the brightness adjustment.

A refusal before publication leaves any previous reports in place. Those reports belong to the
earlier run. Both commands use the same `.sheet-writing` lock. During replacement the old JSON
moves aside first and the new JSON appears last. If interrupted, wait until the writer has stopped,
then save the lock folder outside the review as described for `sheet`. The folder can hold
private frames and the previous reports as `report.json.old` and `report.png.old`.
If `report.png` is left without `report.json`, move that PNG aside too before running again.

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

### Turning and size

Only boxes with exit 0 contribute. The tool averages shifts at the same grid centre and
needs at least three distinct centres. Their root mean square distance from their mean
position must be at least one sixth of the grid's longer side. It fits one translation,
turn and uniform scale by least squares. An equal shift in
every box gives no turn or size signal. In the trials, 3 of 24 pairs that were only pushed
sideways were still sent for a look by eye.

These starting limits apply to the fit. It tends to read low on the
[trial drawings](measured.md), so the reports give no estimate of the amount.

- A turn of at least 0.6 degrees or a size change of at least 1.4 percent either way
  calls for a look by eye (exit 2).
- At 1 degree or 2 percent and above, the result is a warning (exit 1), unless any
  contributing shift reached the search limit on either axis. Those shifts can stop
  short of the best match. They still count in the fit, but then even a strong signal
  gives exit 2. A separate box warning still wins.
