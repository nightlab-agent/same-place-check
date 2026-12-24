# One order for one clip

Someone prepares a paid clip. Someone else decides whether to order it. Send the person
`card.html`, keep their original reply, and use one shared local folder for the commands.
Nothing here sends an order or checks a price with a service.

## Prepare the order

Save an order like this as `order.json`.

```json
{
  "name": "Clip 7, the run",
  "service": "the service and model, as you call them",
  "settings": {"seconds": 4, "size": "1080p"},
  "price": "48 credits",
  "prompt": "prompt.txt",
  "inputs": [
    {"file": "guide.mp4", "job": "the movement and the camera"},
    {"file": "run.png", "job": "the look, and the first picture"}
  ],
  "check": "review/report.json",
  "open": ["whether the coat keeps its colour"]
}
```

Use UTF-8. Relative paths start beside the order file. Give the name, service and price
as nonempty text. The price is what you type. Put the service options in `settings`,
an object that can be empty. Use a string for a number that needs more precision than
a JSON number can keep on a round trip through Python's float.

Give at least one input and a job in words for each. The tool uses the
[picture and film readers](spec.md) to make previews. A still picture must be opaque.
The page shows frame 0 for a film, including an animation it can decode as a film.
For a reference in `sheet` or `check`, save the frame you want as a still picture.
A phone photo with a second picture (MPO), a multi-page TIFF and a layered
Photoshop file count as pictures.
The inputs need not have the same shape. Watch the original film and inspect the full pictures too.

`prompt` names a nonempty text file without NUL characters. The optional `open` list
holds questions the person should see. The optional `check` names a report. You can
give a reason such as `"not_compared": "The backgrounds are meant to differ"` for
an order without a matching report. Repeated keys and unknown order or input fields
stop the command.

    same-place-check card order.json -o card-07

Use a new folder on a local drive that supports hard links. The command writes
`card.html` and publishes `card.json` last. It refuses to replace a card or its receipts.
On refusal it tries to remove only empty folders it created. It leaves an existing
folder in place even if it was empty.
Everywhere but in the prompt, the page spells out characters a reader cannot see and those
that turn text around, like `\u202e`. If the prompt holds one, its ASCII spelling is already open.
The page works offline. It contains the order text, file names and small previews.
The JSON records the settings, the quoted price, the jobs, and SHA-256 checksums of
the order, prompt, media, page and any report and marked file it used.
File paths in the JSON are relative to the card. Move the whole layout together.
Review your own text, box labels and file names for private information before sharing.

## Read the comparison

For one film with pictures, the report must have its original `pairs.json` beside it.
The card checks the marked file against the report's checksum, then matches the film
and the set of distinct picture contents by checksum. A renamed copy counts. One
picture can stand for several frames. The card reads the results from the JSON.
It does not rerun the comparison or require the PNG.

- **Exit 0** means no warning in what the check could judge.
- **Exit 1** means a warning. Read any uncertain results too.
- **Exit 2** in a matching report means something could not be judged.
- **Not compared here** appears in the warning colour for a film and pictures
  without a matching report. This includes a missing report, a stale marked file
  or a report for other inputs. The JSON gives `check.exit` as `null`.

These are results of `check`. The person can decide to proceed with any of them.
See [the limits of the comparison](spec.md#reading-the-results). The page puts
issues first. Expand the other results to see which whole picture checks ran.

## Record a reply

Open the page in a browser. Read the whole prompt. If the device lacks a font, shows
boxes, or hides characters, expand the ASCII spelling. It uses JSON escapes, including
for line breaks. Try another device if needed. **Do not agree to text you cannot read.**

Ask the person to reply with the price, their decision and the code at the bottom of
the page. Check the price and meaning yourself. Use the actual reply and its code
in place of the example below, only if they said yes.

    same-place-check agree card-07/card.json --by "Mia" --words "yes, 48 credits, 73BC92EA" --code 73BC92EA

The code helps catch a reply filed against another card. Anyone who can write to
the folder, including an agent, can invent a yes. Keep the original reply separately.
`agree` checks the code and records the name, exact words, card checksum and UTC time
in `agreement.json` once. It does not interpret the words or verify who spoke.

## Just before ordering

    same-place-check ready card-07/card.json
    same-place-check use card-07/card.json

All four order commands return 0 on success and 2 on refusal or output failure.
Files may already have been written when output fails. Each of `agree`, `ready`
and `use` checks the card, the page and the recorded sources again. Even a whitespace
edit to the order or card counts. Leave the files alone while checking and placing
the order. The tool cannot prevent another program changing them.

`ready` only reads. Two agents can both find the same card ready. **Place the order
only if your own `use` on that card exits 0.** It checks the reply, then publishes a
complete `used.json` with one hard link. Only one writer can create that name.
Separate copies of a folder cannot coordinate. Never delete the receipt to try again.

For both `agreement.json` and `used.json`, the tool flushes and syncs the file before
linking it, then syncs the card folder before printing. Windows skips the folder sync.
If the folder sync fails, the command exits 2 and leaves the receipt in place.
Its name may be lost in a power cut. **Do not order on exit 2**, even if you saw
part of the success message.

If `use` stops before creating the receipt, no claim was made. Once the receipt exists
the card is spent, even if output fails, the process dies before printing or the order fails.
If you cannot read the error either, look for `used.json` in the card folder.
Check with the service before risking a second order. Get a new card and a new yes
for another attempt. These files record local decisions only.

An interrupted writer can leave a private `.card-*` folder or a `.sheet-writing`
folder. Wait for writers to stop. Keep these files private and start a fresh card
if publication of the page and JSON was interrupted.
