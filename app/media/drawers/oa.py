"""Intern vs the OA: the code card, the options and a three-second timer.

Scene kind ``oa``. Every scene carries the puzzle (``code``, ``options``, ``answer``) and
``stage`` says where the line is:

- ``ask``      frame 0: the question, the code and the options, the timer at 3
- ``count``    the timer runs 3, 2, 1; the intern sweats
- ``reveal``   the right option turns violet with a check, the others dim and get struck
- ``explain``  the right option stays, with one line on why under it
- ``close``    the closing question takes the headline; the reel loops to frame 0
"""

from __future__ import annotations

import math
import re
from functools import lru_cache

from PIL import Image, ImageDraw

from app.media import studio
from app.media.drawers import _desk as D
from app.media.frame_qa import note

CODE_BOX = (102, 650, 902)  # left, top, right; the height follows the code
OPTIONS_X = (430, 902)
OPTION_H, OPTION_GAP = 78, 12
FEET, SCALE = (262, 1648), 0.70
TIMER_CENTER, TIMER_R = (836, 640), 54
KEYWORDS = {"def", "return", "for", "in", "if", "else", "elif", "while", "print", "lambda", "not", "and", "or",
            "True", "False", "None", "import", "from", "class", "is", "len", "range", "list", "dict", "set", "sorted"}
TOKEN = re.compile(r"(\"[^\"]*\"|'[^']*'|#.*$|\b\d+(?:\.\d+)?\b|\b[A-Za-z_]\w*\b|\s+|.)")
CODE_INK = (236, 233, 255)
CODE_KEY = (180, 160, 255)
CODE_STR = (255, 225, 77)
CODE_NUM = (255, 160, 122)
CODE_DIM = (140, 134, 170)


def _code_font_size(code: str) -> int:
    lines = code.split("\n")
    widest = max((len(line) for line in lines), default=1)
    by_width = int((CODE_BOX[2] - CODE_BOX[0] - 72) / (0.61 * max(widest, 1)))
    by_height = {1: 52, 2: 52, 3: 50, 4: 46, 5: 42, 6: 38}.get(len(lines), 36)
    return max(26, min(52, by_width, by_height))


@lru_cache(maxsize=16)
def _code_tile(code: str) -> tuple[Image.Image, int]:
    size = _code_font_size(code)
    font = D.mono(size)
    lines = code.split("\n")
    pitch = int(size * 1.36)
    width = CODE_BOX[2] - CODE_BOX[0]
    height = 44 + 30 + pitch * len(lines) + 26
    tile, pad = D.sticker(width, height, radius=34, fill=D.CODE_BG)
    draw = ImageDraw.Draw(tile)
    x0, y0 = pad, pad
    for i, color in enumerate(((255, 95, 86), (255, 189, 46), (39, 201, 63))):
        draw.ellipse([x0 + 28 + i * 30, y0 + 20, x0 + 46 + i * 30, y0 + 38], fill=color)
    draw.text((x0 + 130, y0 + 14), "main.py", font=D.inter(24, 600), fill=CODE_DIM)
    y = y0 + 44 + 26
    for line in lines:
        x = x0 + 36
        for match in TOKEN.finditer(line):
            token = match.group(0)
            if token.startswith(("'", '"')):
                color = CODE_STR
            elif token.startswith("#"):
                color = CODE_DIM
            elif token[:1].isdigit():
                color = CODE_NUM
            elif token in KEYWORDS:
                color = CODE_KEY
            else:
                color = CODE_INK
            draw.text((x, y), token, font=font, fill=color)
            x += D.text_width(token, font)
        y += pitch
    return tile, height


@lru_cache(maxsize=32)
def _option_tile(letter: str, text: str, state: str) -> Image.Image:
    """state: "plain", "right" (violet, check) or "wrong" (dimmed, struck)."""

    width = OPTIONS_X[1] - OPTIONS_X[0]
    fill = {"right": D.VIOLET, "wrong": (232, 226, 214)}.get(state, D.WHITE)
    tile, pad = D.sticker(width, OPTION_H, radius=28, fill=fill, shadow=10 if state != "wrong" else 4)
    draw = ImageDraw.Draw(tile)
    x0, y0 = pad, pad
    ink = D.WHITE if state == "right" else ((150, 144, 136) if state == "wrong" else D.INK)
    circle = D.WHITE if state == "right" else (D.VIOLET if state == "plain" else (200, 194, 184))
    cy = y0 + OPTION_H / 2
    draw.ellipse([x0 + 14, cy - 25, x0 + 64, cy + 25], fill=circle, outline=D.INK, width=3)
    lfont = D.anton(34)
    lb = lfont.getbbox(letter)
    draw.text((x0 + 39 - (lb[2] - lb[0]) / 2 - lb[0], cy - (lb[3] - lb[1]) / 2 - lb[1]), letter, font=lfont,
              fill=D.VIOLET if state == "right" else D.WHITE)
    font, lines = D.fit(text, D.mono, width - 100 - (54 if state == "right" else 16), 1, 36, 22)
    tb = font.getbbox(lines[0])
    tx = x0 + 82
    draw.text((tx, cy - (tb[3] - tb[1]) / 2 - tb[1]), lines[0], font=font, fill=ink)
    if state == "wrong":
        draw.line([(tx - 6, cy), (tx + D.text_width(lines[0], font) + 6, cy)], fill=D.RED, width=5)
    if state == "right":
        cx = x0 + width - 40
        draw.line([(cx - 16, cy + 2), (cx - 4, cy + 14), (cx + 18, cy - 14)], fill=D.WHITE, width=8, joint="curve")
    return tile


@lru_cache(maxsize=8)
def _note_tile(text: str) -> Image.Image:
    width = OPTIONS_X[1] - OPTIONS_X[0]
    font, lines = D.fit(text, lambda s: D.inter(s, 700), width - 56, 5, 36, 26)
    pitch = int(font.size * 1.25)
    height = pitch * len(lines) + 52
    tile, pad = D.sticker(width, height, radius=26, fill=(255, 241, 168), shadow=10)
    draw = ImageDraw.Draw(tile)
    y = pad + 26
    for line in lines:
        bbox = font.getbbox(line)
        draw.text((pad + 28, y - bbox[1]), line, font=font, fill=D.INK)
        y += pitch
    return tile


def _timer(frame: Image.Image, value: str, k: float = 0.0) -> None:
    """A round timer chip; ``k`` is the fraction of the current second already gone."""

    size = TIMER_R * 2 + 16
    tile = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(tile)
    box = [8, 8, 8 + TIMER_R * 2, 8 + TIMER_R * 2]
    draw.ellipse(box, fill=D.WHITE, outline=D.INK, width=5)
    if k > 0:
        draw.pieslice([16, 16, TIMER_R * 2, TIMER_R * 2], -90, -90 + 360 * k, fill=(255, 205, 205))
    font = D.anton(64)
    bbox = font.getbbox(value)
    draw.text((8 + TIMER_R - (bbox[2] - bbox[0]) / 2 - bbox[0], 8 + TIMER_R - (bbox[3] - bbox[1]) / 2 - bbox[1]), value,
              font=font, fill=D.RED if value in ("1", "0") else D.INK)
    box = D.paste(frame, tile, TIMER_CENTER)
    note("timer", box, text=value, size=64, colors=[D.INK, D.WHITE])


def draw_oa(frame: Image.Image, shot, u: float) -> None:
    spec = shot.spec
    stage = str(spec.get("stage") or "ask")
    reel = studio.reel_of(shot)
    cover = bool(getattr(reel, "cover_mode", False))
    code = str(spec.get("code") or "")
    options = [str(option) for option in (spec.get("options") or [])]
    answer = int(spec.get("answer") or 0)
    show_intern = bool(spec.get("intern", True))
    if not cover:
        D.day_badge(frame, spec.get("day"), str(spec.get("series") or "INTERN VS THE OA"))
    headline = str(spec.get("headline") or spec.get("question") or "What does this print?")
    if stage == "close":
        headline = str(spec.get("closer") or headline)
    elif stage != "ask":
        headline = str(spec.get("question") or headline)
    D.tension_line(frame, headline, sizes=(120, 104))

    tile, height = _code_tile(code)
    cx = (CODE_BOX[0] + CODE_BOX[2]) / 2
    box = D.paste(frame, tile, (cx, CODE_BOX[1] + height / 2))
    note("proof", (CODE_BOX[0], CODE_BOX[1], CODE_BOX[2], CODE_BOX[1] + height), text=code, size=_code_font_size(code),
         is_text=False)
    top = CODE_BOX[1] + height + 22
    ox = (OPTIONS_X[0] + OPTIONS_X[1]) / 2

    if stage in ("ask", "count"):
        for i, option in enumerate(options):
            D.paste(frame, _option_tile(D.LETTERS[i], option, "plain"), (ox, top + i * (OPTION_H + OPTION_GAP) + OPTION_H / 2))
        if stage == "ask":
            _timer(frame, "3")
        else:
            # The line is "Three seconds." (about 0.9 s), then the 1.5 s pause: 3 -> 2 -> 1 on the ticks.
            ticks = [0.6, 1.2, 1.8]
            value = "3" if u < ticks[0] else ("2" if u < ticks[1] else "1")
            since = max((at for at in ticks if u >= at), default=0.0)
            _timer(frame, value, k=min(1.0, (u - since) / 0.45) if u >= ticks[0] else 0.0)
    elif stage == "reveal" or stage == "close":
        light = D.progress(u, 0.0, 0.14) if stage == "reveal" else 1.0
        for i, option in enumerate(options):
            state = "right" if i == answer else "wrong"
            if light < 1.0 and i != answer:
                state = "plain"
            pop = 1.0 + (0.08 * math.sin(math.pi * D.progress(u, 0.0, 0.22)) if (stage == "reveal" and i == answer) else 0.0)
            D.paste(frame, _option_tile(D.LETTERS[i], option, state if light >= 0.5 or i == answer else "plain"),
                    (ox, top + i * (OPTION_H + OPTION_GAP) + OPTION_H / 2), scale=pop)
        _timer(frame, "0")
    elif stage == "explain":
        D.paste(frame, _option_tile(D.LETTERS[answer], options[answer] if answer < len(options) else "", "right"),
                (ox, top + OPTION_H / 2))
        note_tile = _note_tile(" ".join(shot.line.text.split()))
        D.paste(frame, note_tile, (ox, top + OPTION_H + 18 + note_tile.height / 2), alpha=D.progress(u, 0.0, 0.2))
        note("note", (OPTIONS_X[0], top + OPTION_H + 18, OPTIONS_X[1], top + OPTION_H + 18 + note_tile.height),
             text=shot.line.text, size=32, colors=[D.INK, (255, 241, 168)])
        _timer(frame, "0")

    if show_intern:
        expression, look, sweat = "sweating", (0.5, -0.6), True
        if stage == "ask":
            expression = D.frame0_expression(shot, u, "neutral", "sweating")
        elif stage == "reveal":
            expression, look, sweat = "shocked", (0.4, -0.3), False
        elif stage == "explain":
            expression, look, sweat = "thinking", (0.3, -0.2), False
        elif stage == "close":
            expression, look, sweat = "smug", (0.0, 0.0), False
        D.intern(frame, shot, u, expression=expression, feet=FEET, scale=SCALE, look=look, sweat=sweat, pop=not cover)


studio.register_drawer("oa", draw_oa, hook=True)
