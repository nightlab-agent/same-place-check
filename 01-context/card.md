# The card: draft, nothing here is built yet

For the moment between "the film and the pictures agree" and "order the clip". An AI video clip is paid for by the
piece. Often one person, or an agent, prepares the order and another person says yes. This command puts the whole
order on one page and ties the yes to exactly those files. If a picture, the text or a setting changes afterwards,
the yes no longer counts.

## Commands

    same-place-check card order.json -o card-07
    same-place-check agree card-07/card.json --by "Mia" --words "yes, order it"
    same-place-check ready card-07/card.json
    same-place-check use card-07/card.json

- `card` reads the order and writes `card.png` (the page, to be read on a phone) and `card.json` (every file with its
  checksum, the settings, the price as typed). It never calls a video service.
- `agree` writes who said yes, the words exactly as given, and the time. It refuses if anything has changed since
  the page was made. It does not judge the words.
- `ready` only reads. Exit 0: nothing has changed, a yes is in it, it has not been used.
- `use` does what `ready` does and marks the card as used in the same step. Of two calls at the same moment,
  one gets exit 0. One card is one clip. If the order then fails, a new card and a new yes are needed.

## order.json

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

- Every input needs one job in words.
- `check` is the report of the check command. It counts only if it judged exactly these files, by checksum.
- The card shows what the check said, also a warning or "could not be judged". It does not refuse: the person decides.
- A film together with pictures and no matching check: the page says in the warning colour that nobody compared them,
  or gives the reason from `"not_compared": "..."`.
- `price` is text. The tool knows no price list and does no sums.

## What it must never do

- Say "approved", "safe", or that the clip will be good.
- Claim to be a lock. Whoever can write the folder can also write a yes into it. It catches mistakes, such as a file
  that was swapped after the yes. It does not catch cheating, and the page has to say so.
- Show a folder of the user's computer. File names only, paths relative to `card.json`.
- Show text differently from what will be sent. A character the page cannot draw must not vanish without a word.
