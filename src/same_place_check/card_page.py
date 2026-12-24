"""An offline page for the person deciding whether to order one clip."""

import json
import unicodedata
from base64 import b64encode
from html import escape
from io import BytesIO
from pathlib import Path

from PIL import Image


_HEAD = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy"
      content="default-src 'none'; style-src 'unsafe-inline'; img-src data:">
<title>Clip order</title>
<style>
* { box-sizing: border-box }
body { margin: auto; padding: 1.2rem; max-width: 42rem; background: #17202d;
       color: #f4f7fb; font: 1.05rem/1.5 system-ui, sans-serif; overflow-wrap: anywhere }
h1, h2, h3, p, figure { margin: 0 0 .6rem }
h1 { font-size: 1.8rem; line-height: 1.2 }
h2 { margin-top: 1.6rem; font-size: 1.25rem; color: #ffc86b }
h3 { font-size: 1.05rem }
small, summary { color: #c7d6e9 }
summary { cursor: pointer; padding: .6rem 0 }
section, figure, #prompt, pre { margin: 1rem 0; background: #243247;
    border-radius: .6rem; padding: 1rem }
.warn { background: #502917; border-left: .3rem solid #ffc86b; color: #fff0da }
img { display: block; margin: .6rem auto; max-width: 100%; max-height: 24rem }
pre, #prompt, bdi { white-space: pre-wrap; white-space: break-spaces }
pre { font-size: .95rem; word-break: break-word }
#prompt { unicode-bidi: plaintext }
strong, code { color: #ffc86b; font-size: 1.35rem }
code { letter-spacing: .09em }
</style></head><body>
<small>ONE CLIP · ORDER REVIEW</small>
"""


def thumbnail(image: Image.Image) -> str:
    image.thumbnail((800, 800), Image.Resampling.LANCZOS)
    # Leave metadata, including possible location tags, out of the page.
    image.info.clear()
    stream = BytesIO()
    image.save(stream, format="JPEG", quality=90)
    return b64encode(stream.getvalue()).decode("ascii")


def _literal(text: str) -> str:
    # A literal carriage return in HTML would be folded into a newline.
    return escape(text).replace("\r", "&#13;")


# Letters and symbols with no ink of their own, beyond the categories below.
_BLANK = "\u034f\u115f\u1160\u17b4\u17b5\u2800\u3164\uffa0"


def spelled(text: str) -> str:
    """Spell out what a reader cannot see, or what turns text around."""
    return "".join(
        json.dumps(char)[1:-1]
        if char in _BLANK or char not in " \n" and unicodedata.category(char)
        in ("Cc", "Cf", "Cn", "Co", "Zl", "Zp", "Zs")
        else char
        for char in text
    )


def _text(text: str) -> str:
    return f"<bdi>{_literal(spelled(text))}</bdi>"


def _check(check: dict) -> str:
    code = check["exit"]
    warn = code != 0 and check.get("applicable", True)
    style = ' class="warn"' if warn else ""
    parts = [f'<section{style}><h3>{escape(check["message"])}</h3>']
    if code is None:
        if "reason" in check:
            parts.append(f'<p>{_text(check["reason"])}</p>')
    else:
        parts.append(f'<p>{check["kind"].capitalize()} comparison · exit {code}</p>')
        if check["kind"] == "flat":
            parts.append("<p>Anything the picture adds is not checked.</p>")
        details = []
        for pair in check["results"]:
            label = f'Frame {pair["frame"]} · {_text(pair["picture"])}'
            issues = []
            details.append(f"<h3>{label}</h3>")
            if not pair["boxes"]:
                issues.append("<p>No boxes to judge.</p>")
            for result in [pair["whole"], *pair["boxes"]]:
                name = _text(result["name"]) + " · " if "name" in result else ""
                line = f'<p>{name}{_text(result["message"])}</p>'
                if result["exit"]:
                    issues.append(line)
                else:
                    details.append(line)
            if issues:
                parts.extend([f"<h3>{label}</h3>", *issues])
        parts.extend([
            "<small>See report.png for any red marks. Check people by eye.</small>",
            "<details><summary>Other results and skipped checks</summary>",
            *details, "</details>",
        ])
    return "".join(parts) + "</section>"


def render(card: dict, prompt: str, previews: list[str]) -> str:
    settings = json.dumps(card["settings"], ensure_ascii=False, indent=2)
    # Open the ASCII spelling at once if the text holds something unseen.
    unseen = " open" if spelled(prompt) != prompt else ""
    parts = [
        _HEAD, f'<h1>{_text(card["name"])}</h1>',
        f'<p>{_text(card["service"])}</p>',
        f'<strong>{_text(card["price"])}</strong> · quoted price',
        _check(card["check"]),
    ]
    if card["open"]:
        parts.append("<h2>Still open</h2>")
        parts.extend(f"<p>{_text(point)}</p>" for point in card["open"])
    parts.append(f"<h2>Settings</h2><pre>{_literal(spelled(settings))}</pre><h2>Inputs</h2>")
    for item, preview in zip(card["inputs"], previews, strict=True):
        name = Path(item["path"]).name
        description = f'{item["width"]} × {item["height"]}'
        if item["kind"] == "film":
            description += f' · frame 0 of {item["frame_count"]} frames'
        parts.append(
            f'<figure><h3>{_text(name)}</h3><p>{_text(item["job"])}</p>'
            f'<img alt="Preview of {escape(name)}" src="data:image/jpeg;base64,{preview}">'
            f'<figcaption><small>{description} · SHA-256 {item["sha256"][:12]}…'
            '</small></figcaption></figure>'
        )
    parts.extend([
        f'<h2>Prompt · {len(prompt)} characters</h2>',
        '<p>Do not agree if any text is unclear. For missing symbols, boxes or '
        'invisible characters, check the escaped spelling or use another device.</p>',
        f'<div id="prompt" dir="auto">{_literal(prompt)}</div>',
        f'<details{unseen}><summary>Exact prompt in ASCII (JSON escapes)</summary>',
        f'<pre>{escape(json.dumps(prompt))}</pre></details>',
        '<h2>Before you reply</h2>',
        '<p>Watch the original film if there is one. These previews show stills only.</p>',
        '<p>Anyone who can write to the folder, including an agent, can record a yes '
        'in your name. The code identifies the card. Keep your original reply separately.</p>',
        f'<section>One clip · <strong>{_text(card["price"])}</strong>'
        '<p>If you agree, reply with the price, your words and this code.</p>'
        f'<code>{card["code"]}</code></section></body></html>\n',
    ])
    return "".join(parts)
