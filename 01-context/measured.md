# What has been measured

One real case, 2026-12-23. Its pictures are private and are not in this repo. A guide film and four reference pictures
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

## What this does not show

- That the limit 0.75 holds for other pictures, other styles or live action.
- That the agreeing case is typical: that clip had been made from those very pictures, so it is close to a copy.
- That anybody saves money.
