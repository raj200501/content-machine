"""The desk: the one world every show segment is drawn in (GROWTH_PLAN.md section 6.1).

One look for every segment, so the account is recognisable before a word is read:
cream paper, ink outlines, the intern's violet as the only accent, yellow only
behind numbers and red only for strikes and "lower". Cards, stamps and bubbles
are drawn as stickers, like the intern: a white face, a thick ink outline and a
soft shadow, so the character and the props read as one style.

Layout on the 1080x1920 frame (Instagram's buttons sit right of x 940 and its
caption under y 1500):

- the DAY badge, top left at y 228
- the tension line: Anton capitals, at most 2 lines of 16 characters, top edge at y 318
- the stage: y 520-1480, with the proof object centred near (520, 960)
- the intern: bottom left, feet near y 1590, at least 25% of the frame height
- the intern's speech bubble: right of the intern's head

Every helper reports what it draws to frame QA (``note``), so the frame-0 check
sees the tension line, the proof object and how much of the frame is text.

This module starts with ``_`` so ``drawers.load_all`` does not import it as a
drawer family; the segment drawers import it.
"""

from __future__ import annotations

import math
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFilter

from app.media import mascot as M
from app.media.frame_qa import note
from app.media.motion import back_out, clamp, ease_in_out, ease_out, progress  # noqa: F401 (re-exported)
from app.media.worlds import face

W, H = 1080, 1920
CX = 520  # visual centre, left of Instagram's buttons
SAFE_LEFT, SAFE_RIGHT = 60, 940

PAPER = (246, 241, 231)
INK = (17, 17, 17)
SUB = (84, 78, 72)
VIOLET = (108, 84, 250)
VIOLET_DEEP = (74, 56, 196)
YELLOW = (255, 225, 77)
RED = (229, 56, 59)
WHITE = (255, 255, 255)
CODE_BG = (24, 22, 38)
LETTERS = "ABCD"
OUTLINE = 6

TENSION_TOP = 380  # base canvas; the 1.10 punch-in puts it at y ~322 on frame 0
TENSION_SIZES = (140, 120)
INTERN_FEET = (300, 1650)
INTERN_SCALE = 0.84  # about 560 px tall: well over 25% of the frame
BUBBLE_BOX = (548, 1150, 900, 1370)
# Frame 0 is drawn at a 1.10 zoom about (520, 960), so text drawn inside this base box lands inside
# Instagram's safe zone (x 60-940, y 220-1500) even on the first frame.
BASE_SAFE = (102, 287, 902, 1451)


# -------------------------------------------------------------------- type --


def anton(size: int):
    return face("anton", int(size), 400)


def inter(size: int, weight: int = 700):
    return face("inter", int(size), weight)


def mono(size: int):
    return face("jetbrains", int(size), 700)


def text_width(text: str, font) -> float:
    return float(font.getlength(text)) if text else 0.0


def line_height(font) -> int:
    ascent, descent = font.getmetrics()
    return ascent + descent


def wrap(text: str, font, max_width: float, max_lines: int) -> list[str] | None:
    """Greedy word wrap; None when the text needs more than ``max_lines`` lines or one
    word is wider than ``max_width``."""

    lines: list[str] = []
    current = ""
    for word in text.split():
        trial = f"{current} {word}".strip()
        if text_width(trial, font) <= max_width:
            current = trial
            continue
        if not current or text_width(word, font) > max_width:
            return None
        lines.append(current)
        current = word
    if current:
        lines.append(current)
    return lines if len(lines) <= max_lines else None


def fit(text: str, family, max_width: float, max_lines: int, start: int, minimum: int, step: int = 4):
    """(font, lines) at the largest size from ``start`` down to ``minimum`` where the text
    fits; at ``minimum`` the last line is cut with an ellipsis instead of overflowing."""

    size = start
    while size >= minimum:
        font = family(size)
        lines = wrap(text, font, max_width, max_lines)
        if lines:
            return font, lines
        size -= step
    font = family(minimum)
    words = text.split()
    lines: list[str] = []
    current = ""
    for word in words:
        trial = f"{current} {word}".strip()
        if text_width(trial, font) <= max_width or not current:
            current = trial
        else:
            lines.append(current)
            current = word
        if len(lines) == max_lines:
            break
    if current and len(lines) < max_lines:
        lines.append(current)
    lines = lines[:max_lines] or [text]
    last = lines[-1]
    while last and text_width(last + "...", font) > max_width:
        last = last[:-1].rstrip()
    lines[-1] = (last + "...") if last != lines[-1] else last
    return font, lines


# ----------------------------------------------------------------- tiles --


@lru_cache(maxsize=96)
def _sticker(width: int, height: int, radius: int, fill: tuple, outline: tuple, line: int, shadow: int) -> Image.Image:
    pad = shadow + 8
    tile = Image.new("RGBA", (width + 2 * pad, height + 2 * pad), (0, 0, 0, 0))
    if shadow:
        mask = Image.new("L", tile.size, 0)
        ImageDraw.Draw(mask).rounded_rectangle([pad, pad + shadow // 2, pad + width, pad + height + shadow // 2], radius=radius, fill=70)
        mask = mask.filter(ImageFilter.GaussianBlur(shadow / 2))
        tile.paste((0, 0, 0, 255), (0, 0), mask)
    draw = ImageDraw.Draw(tile)
    draw.rounded_rectangle([pad, pad, pad + width, pad + height], radius=radius, fill=fill, outline=outline, width=line)
    return tile


def sticker(width: int, height: int, *, radius: int = 40, fill=WHITE, outline=INK, line: int = OUTLINE, shadow: int = 16) -> tuple[Image.Image, int]:
    """A sticker card: (tile, pad). The card's top-left corner is at (pad, pad) in the tile."""

    tile = _sticker(int(width), int(height), int(radius), tuple(fill), tuple(outline), int(line), int(shadow))
    return tile.copy(), int(shadow) + 8


def paste(frame: Image.Image, tile: Image.Image, center: tuple[float, float], *, scale: float = 1.0, alpha: float = 1.0,
          angle: float = 0.0) -> tuple[float, float, float, float]:
    """Composite ``tile`` centred on ``center`` (scaled, rotated, faded); returns its box."""

    if alpha <= 0.003 or scale <= 0.01:
        return (center[0], center[1], center[0], center[1])
    image = tile
    if abs(scale - 1.0) > 1e-3:
        image = image.resize((max(1, round(image.width * scale)), max(1, round(image.height * scale))), Image.BICUBIC)
    if abs(angle) > 0.05:
        image = image.rotate(angle, resample=Image.BICUBIC, expand=True)
    if alpha < 0.997:
        image = image.copy()
        image.putalpha(image.getchannel("A").point(lambda v: int(v * alpha)))
    x = round(center[0] - image.width / 2)
    y = round(center[1] - image.height / 2)
    x0, y0 = max(x, 0), max(y, 0)
    x1, y1 = min(x + image.width, frame.width), min(y + image.height, frame.height)
    if x1 <= x0 or y1 <= y0:
        return (x, y, x + image.width, y + image.height)
    if (x0, y0, x1, y1) != (x, y, x + image.width, y + image.height):
        image = image.crop((x0 - x, y0 - y, x1 - x, y1 - y))
    if frame.mode == "RGBA":
        frame.alpha_composite(image, (x0, y0))
    else:
        frame.paste(image, (x0, y0), image)
    return (x, y, x + image.width * 1.0, y + image.height * 1.0)


# ------------------------------------------------------------- elements --


def day_badge(frame: Image.Image, day: int | None, series: str = "") -> None:
    """Top-left show badge: "DAY 12" in a violet pill, then the segment's name. Before day 1
    (or with no day number) only the segment's name shows."""

    label = f"DAY {int(day)}" if isinstance(day, int) and day > 0 else ""
    series = (series or "").upper()
    if not label and not series:
        return
    draw = ImageDraw.Draw(frame)
    x, y = 104, 298
    if label:
        font = anton(46)
        width = text_width(label, font) + 44
        draw.rounded_rectangle([x, y, x + width, y + 66], radius=33, fill=VIOLET, outline=INK, width=4)
        draw.text((x + 22, y + 6), label, font=font, fill=WHITE)
        note("badge", (x, y, x + width, y + 66), text=label, size=46, colors=[WHITE, VIOLET])
        x += width + 16
    if series:
        font = inter(30, 800)
        draw.text((x, y + 15), series, font=font, fill=INK)
        note("badge", (x, y + 15, x + text_width(series, font), y + 51), text=series, size=30, colors=[INK, PAPER])


def _lead_in_first(text: str, font, max_width: float, lines: list[str]) -> list[str]:
    """Three lines that open with a lead-in ("POV:") get it on a line of its own and the rest
    on two, at the same size: "POV: YOU SOLVED / THE WRONG / PROBLEM" reads as
    "POV: / YOU SOLVED THE / WRONG PROBLEM". Any other wrap is kept, as is a rest that
    needs more than two lines."""

    lead, _, rest = text.partition(" ")
    if len(lines) != 3 or not lead.endswith(":") or lines[0] == lead or not rest:
        return lines
    below = _two_lines(rest, font, max_width)
    return [lead, *below] if below else lines


def _two_lines(text: str, font, max_width: float) -> list[str] | None:
    """The text on two lines that fit: broken after a comma or full stop where one fits (a
    closing quote or bracket after it counts: 'SHIP IT!"'), else where the longer line is
    shortest ("AN ENTRY-LEVEL / JOB POSTING"). None if no split fits."""

    words = text.split()
    best = None
    for cut in range(1, len(words)):
        top, bottom = " ".join(words[:cut]), " ".join(words[cut:])
        longest = max(text_width(top, font), text_width(bottom, font))
        if longest > max_width:
            continue
        key = (not words[cut - 1].rstrip("'\")]\u2018\u2019\u201c\u201d").endswith((",", ".", "!", "?", ";")), longest)
        if best is None or key < best[0]:
            best = (key, [top, bottom])
    return best[1] if best else None


def tension_line(frame: Image.Image, text: str, *, top: float = TENSION_TOP, highlight: str = "", color=INK,
                 max_width: float = 740, sizes: tuple[int, int] = TENSION_SIZES, max_lines: int = 2) -> float:
    """The frame-0 tension line, drawn at full opacity from the first frame (the studio's
    punch-in camera supplies the starter motion). A ``highlight`` word gets a yellow
    marker swipe behind it. Returns the bottom edge."""

    text = " ".join(str(text or "").upper().split())
    if not text:
        return top
    font, lines = None, None
    for size in range(sizes[0], sizes[1] - 1, -6):
        trial = anton(size)
        wrapped = wrap(text, trial, max_width, 2)
        if wrapped and all(len(line) <= 16 for line in wrapped):
            font, lines = trial, wrapped
            break
    if font is None:  # longer lines (or a third one) at a smaller size, never cut off
        font, lines = fit(text, anton, max_width, max_lines, sizes[1], 84)
        lines = _lead_in_first(text, font, max_width, lines)
    draw = ImageDraw.Draw(frame)
    pitch = int(font.size * 1.02)
    mark = highlight.upper().strip()
    y = top
    left_edge, right_edge = W, 0
    for line in lines:
        width = text_width(line, font)
        x = CX - width / 2
        left_edge, right_edge = min(left_edge, x), max(right_edge, x + width)
        if mark and mark in line:
            start = text_width(line[: line.index(mark)], font)
            span = text_width(mark, font)
            box = [x + start - 12, y + font.size * 0.46, x + start + span + 12, y + font.size * 1.02]
            draw.rounded_rectangle(box, radius=10, fill=YELLOW)
        bbox = font.getbbox(line)
        draw.text((x, y - bbox[1] + font.size * 0.06), line, font=font, fill=color)
        y += pitch
    note("headline", (left_edge, top, right_edge, top + pitch * len(lines)), text=text, size=font.size, lines=lines,
         colors=[color])
    return top + pitch * len(lines)


def source_line(frame: Image.Image, text: str, center: tuple[float, float], *, size: int = 30, alpha: float = 1.0,
                color=SUB, max_width: float = 860) -> None:
    """A source line under a number (Inter, at least 30 px, readable contrast)."""

    if not text or alpha <= 0.01:
        return
    font, lines = fit(text, lambda s: inter(s, 600), max_width, 1, size, 24)
    line = lines[0]
    width = text_width(line, font)
    layer = Image.new("RGBA", (int(width) + 8, line_height(font) + 8), (0, 0, 0, 0))
    ImageDraw.Draw(layer).text((4, 2), line, font=font, fill=color)
    box = paste(frame, layer, center, alpha=alpha)
    note("source", box, text=line, size=font.size, colors=[color, PAPER], alpha=alpha)


@lru_cache(maxsize=32)
def _stamp_tile(text: str, color: tuple, size: int) -> Image.Image:
    font = anton(size)
    width = int(text_width(text, font)) + 56
    height = int(size * 1.25) + 24
    tile = Image.new("RGBA", (width + 16, height + 16), (0, 0, 0, 0))
    draw = ImageDraw.Draw(tile)
    draw.rounded_rectangle([8, 8, 8 + width, 8 + height], radius=18, fill=WHITE + (235,), outline=color, width=9)
    bbox = font.getbbox(text)
    draw.text((8 + (width - (bbox[2] - bbox[0])) / 2 - bbox[0], 8 + (height - (bbox[3] - bbox[1])) / 2 - bbox[1]), text, font=font, fill=color)
    return tile


def stamp(frame: Image.Image, text: str, color, center: tuple[float, float], u: float, *, at: float = 0.0,
          angle: float = -9.0, size: int = 92) -> None:
    """A rubber stamp that slams onto the card at ``at`` seconds: big and faint, then down."""

    k = progress(u, at, 0.16)
    if k <= 0:
        return
    tile = _stamp_tile(text.upper(), tuple(color), int(size))
    scale = 1.0 + 0.9 * (1 - ease_out(k))
    box = paste(frame, tile, center, scale=scale, alpha=min(1.0, k * 2.5), angle=angle)
    note("stamp", box, text=text, size=size, colors=[tuple(color), WHITE])


def bubble(frame: Image.Image, text: str, *, box: tuple[float, float, float, float] = BUBBLE_BOX,
           tail: tuple[float, float] | None = (470, 1240), alpha: float = 1.0, size: int = 54) -> None:
    """The intern's speech bubble: white sticker, ink outline, tail towards the intern
    (``tail=None``: a plain caption bubble, for reels without the intern)."""

    text = " ".join(str(text or "").split())
    if not text or alpha <= 0.01:
        return
    x0, y0, x1, y1 = box
    font, lines = fit(text, lambda s: inter(s, 800), (x1 - x0) - 60, 3, size, 36)
    pitch = int(font.size * 1.18)
    height = pitch * len(lines) + 52
    cy = (y0 + y1) / 2
    top = cy - height / 2
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    left = x0
    # tail first, so the bubble's outline covers its root
    if tail is not None:
        root_y = min(max(tail[1], top + 30), top + height - 30)
        draw.polygon([(left + 4, root_y - 26), (left + 4, root_y + 26), tail], fill=WHITE, outline=INK)
        draw.line([(left + 4, root_y - 26), tail, (left + 4, root_y + 26)], fill=INK, width=OUTLINE, joint="curve")
    draw.rounded_rectangle([left, top, x1, top + height], radius=38, fill=WHITE, outline=INK, width=OUTLINE)
    if tail is not None:
        draw.rectangle([left + OUTLINE // 2 + 1, root_y - 22, left + OUTLINE + 6, root_y + 22], fill=WHITE)
    y = top + 26
    for line in lines:
        width = text_width(line, font)
        bbox = font.getbbox(line)
        draw.text(((left + x1) / 2 - width / 2, y - bbox[1] + font.size * 0.08), line, font=font, fill=INK)
        y += pitch
    if alpha < 0.997:
        layer.putalpha(layer.getchannel("A").point(lambda v: int(v * alpha)))
    frame.alpha_composite(layer) if frame.mode == "RGBA" else frame.paste(layer, (0, 0), layer)
    note("bubble", (left, top, x1, top + height), text=" / ".join(lines), size=font.size, colors=[INK, WHITE], alpha=alpha)


def spoken_chunk(shot, t: float, max_words: int = 4, max_chars: int = 24) -> str:
    """The words being said at reel time ``t`` (2-4 words at a time, like captions), or ""."""

    words = getattr(shot.line, "words", None) or []
    if not words or t > shot.line.speech_end + 0.3:
        return ""
    chunks: list[list[int]] = []
    current: list[int] = []
    length = 0
    for index, word in enumerate(words):
        if current and (len(current) >= max_words or length + len(word.text) > max_chars):
            chunks.append(current)
            current, length = [], 0
        current.append(index)
        length += len(word.text) + 1
        if word.text.endswith((".", "?", "!", ":")):
            chunks.append(current)
            current, length = [], 0
    if current:
        chunks.append(current)
    chosen = chunks[0]
    for chunk in chunks:
        if words[chunk[0]].start - 0.05 <= t:
            chosen = chunk
    return " ".join(words[i].text for i in chosen)


def intern(frame: Image.Image, shot, u: float, *, expression: str = "neutral", feet: tuple[float, float] = INTERN_FEET,
           scale: float = INTERN_SCALE, look: tuple[float, float] = (0.0, 0.0), prop: str | None = None,
           speaking: bool = True, pop: bool = True, sweat: bool = False, tears: bool = False, slide: float = 1.0) -> None:
    """The intern at the standard placement. Lip sync follows the line's words when the reel
    is voiced and ``speaking``; a new line pops the pose (the starter motion on frame 0 is the
    expression change at 160 ms). ``slide`` (0-1) moves the intern in from off the left edge."""

    t = shot.line.start + u
    words = (getattr(shot.line, "words", None) or []) if speaking and not _voice_free(shot) else ()
    seed = int(getattr(getattr(shot, "reel", None), "seed", 0) or 0)
    x = feet[0] - (1 - ease_out(clamp(slide, 0.0, 1.0))) * 700
    M.draw_mascot(frame, t, words=words, expression=expression, prop=prop, seed=seed, feet=(x, feet[1]), scale=scale,
                  look=look, pop_at=(shot.line.start + (0.16 if shot.index == 0 else 0.0)) if pop else None,
                  sweat=sweat, tears=tears, mouth=None, pause_in_slot=True)
    width, height = M.Mascot.size(scale)
    fx, fy = M.Mascot.feet(scale)
    note("intern", (x - fx, feet[1] - fy, x - fx + width, feet[1] - fy + height), is_text=False)


def frame0_expression(shot, u: float, start: str, settled: str) -> str:
    """Frame 0 opens on ``start`` and turns to ``settled`` at 160 ms: the starter motion."""

    return start if shot.index == 0 and u < 0.16 else settled


def _voice_free(shot) -> bool:
    reel = getattr(shot, "reel", None)
    meta = getattr(reel, "meta", None) or {}
    return str(meta.get("voice_mode") or "").lower() == "none"


def voice_free(shot) -> bool:
    return _voice_free(shot)


def lerp(a: float, b: float, k: float) -> float:
    return a + (b - a) * k


def wobble(u: float, amount: float = 2.5, period: float = 1.4) -> float:
    """A slow sticker wobble (degrees), so a covered card never sits dead still."""

    return amount * math.sin(2 * math.pi * u / period)
