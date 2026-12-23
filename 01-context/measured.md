# What has been measured

Two private cases, 2026-12-23. Their pictures are not in this repo. The first: a guide film and four reference pictures
of the same shot, and the finished clip at two of those moments. Rectangles were drawn by hand (yard, floor, racks,
wall), then each was moved 12 times by up to 3 percent of the picture on every edge.

| Compared | Boxes | Outline score | Same boxes, moved | Warning |
|---|---|---|---|---|
| guide film with pictures (known to disagree) | 12 | -0.04 to 0.65 | -0.06 to 0.66 | 12 of 12 |
| finished clip with pictures (known to agree) | 6 | 0.88 to 0.99 | 0.87 to 0.99 | 0 of 6 |

The limit used was 0.75 for outlines. Rough boxes are good enough here.

One picture against a changed copy of itself:

- 20 percent brighter: no warning. Moved by 10 pixels of 1280: no warning. Moved by 25: warning. Mirrored: warning.
- Slightly blurred: outlines still 0.87 to 0.93, but one of three boxes warned for "less detail". A guide film is often
  soft on purpose, so soft and different must be told apart in the report.
- A plain area against a plain area scores 0, which looks like a warning. With faint noise the detail ratio exploded to
  35718. Too plain to judge has to be its own answer (exit 2), measured before the score.

## Every box, before and after the allowed shift

The outline score is a correlation of local edge strength, upright and lying edges apart, over the box. The shift is
searched in steps of 5 pixels up to 10 either way, at 1280 x 720, and the best score counts. "Detail" is the mean edge
strength. "Soft only" is a picture against a blurred copy of itself (blur radius in pixels).

| Case | Box (x0 y0 x1 y1) | Expected | Before shift | Best | Shift dx,dy | Detail film | Detail picture |
|---|---|---|---|---|---|---|---|
| 1 yard | 0.05 0.55 0.2 0.8 | differs | 0.18 | 0.26 | -5,10 | 0.225 | 0.182 |
| 2 floor | 0 0.84 0.35 0.99 | differs | -0.06 | 0.02 | 10,5 | 0.367 | 0.419 |
| 3 racks | 0.72 0.05 0.87 0.75 | differs | 0.23 | 0.29 | -10,0 | 0.314 | 0.331 |
| 4 yard | 0.23 0.42 0.4 0.72 | differs | 0.23 | 0.32 | -5,10 | 0.257 | 0.209 |
| 5 floor | 0 0.77 0.98 0.98 | differs | 0.04 | 0.13 | 10,10 | 0.278 | 0.406 |
| 6 racks | 0.55 0.1 0.98 0.7 | differs | 0.64 | 0.65 | -5,0 | 0.328 | 0.455 |
| 7 yard | 0.36 0.15 0.6 0.45 | differs | 0.46 | 0.58 | 5,10 | 0.201 | 0.263 |
| 8 floor | 0 0.8 0.5 0.98 | differs | 0.11 | 0.19 | -10,-10 | 0.235 | 0.669 |
| 9 wall | 0.02 0.1 0.28 0.7 | differs | 0.07 | 0.33 | 10,5 | 0.129 | 0.221 |
| 10 yard | 0.36 0.12 0.55 0.42 | differs | 0.31 | 0.34 | 0,10 | 0.150 | 0.285 |
| 11 floor | 0.4 0.85 0.98 0.98 | differs | 0.09 | 0.11 | 0,10 | 0.282 | 0.574 |
| 12 wall | 0.02 0.1 0.3 0.7 | differs | -0.08 | -0.04 | -10,-10 | 0.090 | 0.225 |
| 13 yard | 0.36 0.15 0.6 0.45 | agrees | 0.89 | 0.90 | 0,-5 | 0.240 | 0.263 |
| 14 floor | 0 0.8 0.5 0.98 | agrees | 0.82 | 0.88 | 0,5 | 0.750 | 0.669 |
| 15 wall | 0.02 0.1 0.28 0.7 | agrees | 0.91 | 0.93 | 0,5 | 0.323 | 0.221 |
| 16 yard | 0.36 0.12 0.55 0.42 | agrees | 0.94 | 0.94 | 0,0 | 0.367 | 0.285 |
| 17 floor | 0.4 0.85 0.98 0.98 | agrees | 0.97 | 0.97 | 0,0 | 0.715 | 0.574 |
| 18 wall | 0.02 0.1 0.3 0.7 | agrees | 0.99 | 0.99 | 0,0 | 0.348 | 0.225 |
| blur 2 yard | 0.36 0.15 0.6 0.45 | soft only | 0.87 | 0.87 | 0,0 | 0.127 | 0.263 |
| blur 2 floor | 0 0.8 0.5 0.98 | soft only | 0.88 | 0.88 | 0,0 | 0.408 | 0.669 |
| blur 2 wall | 0.02 0.1 0.28 0.7 | soft only | 0.93 | 0.93 | 0,0 | 0.136 | 0.221 |
| blur 5 yard | 0.36 0.15 0.6 0.45 | soft only | 0.72 | 0.72 | 0,0 | 0.056 | 0.263 |
| blur 5 floor | 0 0.8 0.5 0.98 | soft only | 0.46 | 0.46 | 0,5 | 0.234 | 0.669 |
| blur 5 wall | 0.02 0.1 0.28 0.7 | soft only | 0.48 | 0.58 | -5,-5 | 0.061 | 0.221 |
| plain and plain | .1 .1 .4 .4 | cannot judge | 0.00 | 0.00 | -10,-10 | 0.0000 | 0.0000 |
| noise and plain | .1 .1 .4 .4 | cannot judge | 0.00 | 0.00 | -10,-10 | 0.0357 | 0.0000 |
| noise and other noise | .1 .1 .4 .4 | cannot judge | -0.02 | 0.01 | -10,0 | 0.0357 | 0.0359 |

What it says:

- The shift lifted disagreeing boxes by 0.01 to 0.26 and none came near 0.75. Repeated uprights (6) are the highest, 0.65.
- **A strong blur alone fails the outline limit**: radius 5 gives 0.46 to 0.72. Outlines cannot tell soft from different there.
- Detail does not decide by itself: agreeing boxes have 0.91 to 1.55 times the picture's detail, disagreeing ones 0.35 to 1.24.
- A plain area with noise has a detail of 0.036. The least real box has 0.090, a strongly blurred one 0.056.

## A second measure: which outlines of one side does the other have too?

Measured 2026-12-23 at 640 x 360. An outline counts as found when the other side has one within 3 points
that runs the same way (eight directions, a neighbour counts). Minus luck: the same count with the other side pushed
aside by 34 points, eight ways. 0 is luck, 1 is all there. Fewer than 60 outline points: no answer. Strongest 9 percent
of the asking side, strongest 24 percent of the answering side, a shift of up to 6 points.

The 18 boxes above, asked both ways:

| Boxes | Film's outlines in the picture | Picture's outlines in the film |
|---|---|---|
| differs, 12 | 0.04 to 0.94, two without an answer | -0.11 to 1.00, one without an answer |
| agrees, 6 | 0.83 to 1.00, one without an answer | 0.89 to 1.00, one without an answer |
| blur 2, 5 and 8 of one picture, yard and floor | 1.00 in all six | 0.57 to 1.00 |
| the same blurs, wall | no answer | 0.91, 0.14, 0.14 |

- **Soft and different can be told apart, one way round**: what a soft film still shows is in the picture (1.00), what it
  has lost shows only the other way round.
- **Alone it gives a false all-clear**: racks 6 is known to differ and scores 0.94 and 0.84. The outline score above
  caught it (0.65 against 0.75).
- 0.77 (racks 3, differs) and 0.83 (wall 15, agrees) are close. No limit between them is safe on this evidence.

A second case, also private: four plain coloured layout pictures, each with the detailed drawing made over it, and each with
the drawing of another place. Six equal boxes a pair, nobody left out. "Edge score" here is a short stand-in written for
this test, close to the outline score above but not the same code.

| Pairs | Film's outlines in the picture | Edge score |
|---|---|---|
| right, 24 boxes | 0.24 to 0.97, one without an answer | 0.01 to 0.57 |
| wrong, 24 boxes | -0.15 to 0.27, one without an answer | -0.14 to 0.16 |

- **With a flat plan the edge score would warn on every right box.** The second measure separates most of them; the ranges
  touch at 0.24 to 0.27.
- So a flat plan and a finished-looking film need different questions and different limits.

## The finished command, run on the private cases

2026-12-23. `check` as built, through its command line, on lossless films made from the same stills.

| Case | Boxes | No warning | Warning | Look yourself |
|---|---|---|---|---|
| finished, known to differ | 12 | 0 | 8 | 4 |
| finished, known to agree | 6 | 3 | 0 | 3 |
| finished, blur 2, 5 and 8 | 9 | 1 | 0 | 8 |
| flat, right drawings | 24 | 18 | 0 | 6 |
| flat, drawings of another place | 24 | 0 | 16 | 8 |

The limits were chosen on these cases, so this shows that the code does what was meant, not that the limits hold.

**Six new plan and drawing pairs, never used for the limits** (from the same film as the flat case, six equal boxes a pair):

| Case | Boxes | No warning | Warning | Look yourself | Score |
|---|---|---|---|---|---|
| right | 36 | 32 | 0 | 4 | 0.39 to 0.99 |
| another place | 36 | 0 | 29 | 7 | -0.11 to 0.28 |

**The right drawing, slightly wrong** (the same 36 boxes, the drawing changed as a whole):

| Change | No warning | Warning | Look yourself |
|---|---|---|---|
| pushed 1 percent of the width | 31 | 0 | 5 |
| pushed 2 percent | 25 | 2 | 9 |
| pushed 3 percent | 13 | 7 | 16 |
| pushed 5 percent | 3 | 20 | 13 |
| zoomed to 105 percent | 30 | 1 | 5 |
| zoomed to 110 percent | 23 | 6 | 7 |
| tilted 3 degrees | 30 | 1 | 5 |
| mirrored | 0 | 22 | 14 |

- **The boxes alone let a small zoom or tilt of the whole picture through**, because every box may slide by itself.
  The whole picture check below was added for this.
- The slides show it. One zoom and one tilt fitted to the slides of a pair's boxes that gave no warning (pairs with three or more):
  right pairs (10) tilt up to 0.2 degrees, zoom up to 1.1 percent either way; tilted 3 degrees (6) reads 1.1 to 1.6;
  zoomed to 105 (6) reads 1.7 to 2.9. At 110 percent the fit is no use (-0.8 to 4.2), there the boxes themselves begin to warn.
- The fit reads low, so it can say "the whole picture seems turned or enlarged", never by how much.
- One thing missing from an otherwise right drawing in flat mode was tried only on simple test drawings (see the spec), not on these pairs.

2026-12-23, later. **The whole picture check** (a turn or a change of size, read from the shifts of all boxes), through the command line. No box result changed.

The pairs its limits were chosen on: all 10 right ones no warning; all 6 tilted 3 degrees and all 6 zoomed to 105 percent "check it by eye".

The same six drawings, changed by amounts not used for the limits (pairs of 6 that were flagged):

| Tilt 1 degree | Tilt 2 | Tilt 3 the other way | Tilt 5 | Zoom 102 percent | Zoom 103 | Shrunk to 97 | Shrunk to 95 |
|---|---|---|---|---|---|---|---|
| 3 | 6 | 5 | 5, and one not checked | 2 | 4 | 2 | 4 |

The shrunk drawings kept the unshrunk picture round their edge, which may have hidden part of the change.

Pushed sideways only, by 1, 2, 3 and 5 percent: 3 of 24 pairs were called turned although they were not.

**Two more plan and drawing pairs** (same film, six equal boxes a pair): one new view, and one view already used for the limits, with a new drawing over it:

| Case | Boxes: no warning / warning / look yourself | Whole picture |
|---|---|---|
| right | 8 / 0 / 4 | one no warning, **one "seems enlarged, check it by eye"** |
| the two swapped | 0 / 8 / 4 | not checked |
| tilted 3 degrees, either way | 15 / 0 / 9 | 4 of 4 flagged |
| zoomed to 103 and 105 percent | 15 / 0 / 9 | 4 of 4 flagged |

- One of the two right drawings was flagged, the one over the view used before. An earlier drawing over that view was not. Whether the new one is really drawn a little larger than its plan has not been measured.
- A turn of 1 degree or a change of size of 2 to 3 percent often gets through. At 5 percent smaller, 2 of 6 did.
- One of the shifts had nearly always reached the search limit, so the answer is nearly always "check it by eye" and hardly ever a warning.

## What this does not show

- That the tool's limits hold for other pictures, other styles or live action.
- That the agreeing case is typical: that clip had been made from those very pictures, so it is close to a copy.
- That anybody saves money.
