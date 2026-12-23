"""Higher or Lower: two posting cards, the second one's pay covered, the intern side-eyeing it.

Scene kind ``hl``; every scene of the reel carries the whole chain (``cards``: three
postings) and the two answers (``d1``, ``d2``: "higher" or "lower"), and ``stage`` says
where the line is in the game:

- ``ask``      frame 0: the tension line, card A (pay shown) and card B (pay covered)
- ``reveal1``  card B's cover flips, its pay rolls in, a HIGHER/LOWER stamp lands
- ``ask2``     card B slides into A's place, card C comes in covered
- ``lock``     "Lock it in.": the cover pulses, the intern sweats
- ``reveal2``  card C's pay, full posted range, and the final stamp
- ``close``    the result stays up, the intern asks how you did; the reel loops to frame 0

Pay is shown as posted (the full range, never "up to"), each card names its city and
where the pay was posted. Company names are set in our own type, no logos.
"""

from __future__ import annotations

import math
from functools import lru_cache

from PIL import Image, ImageDraw

from app.media import studio
from app.media.drawers import _desk as D
from app.media.frame_qa import note

CARD_W, CARD_H = 380, 420
SLOT_Y = 902
LEFT_X, RIGHT_X = 292, 712  # cards span x 102-482 and 522-902: inside the safe zone even at the 1.10 punch-in
OFF_LEFT, OFF_RIGHT = -260, 1340
FEET = (286, 1668)
SCALE = 0.80
BUBBLE = (548, 1226, 900, 1446)
TAIL = (418, 1340)
STAMP_AT = (RIGHT_X + 24, SLOT_Y + CARD_H / 2 + 26)  # on the card's bottom edge, never over the pay
NO_INTERN_BUBBLE = (262, 1226, 742, 1446)  # the control arm: words centred under the cards
STAGES = ("ask", "reveal1", "ask2", "lock", "reveal2", "close")


def _pay_parts(text: str) -> tuple[str, str]:
    """"$42–$50/hr" -> ("$42–$50", "/hr")."""

    text = str(text or "")
    if "/" in text:
        head, _, unit = text.rpartition("/")
        return head, "/" + unit
    return text, ""


@lru_cache(maxsize=48)
def _card_tile(company: str, role: str, location: str, pay: str, source: str, covered: bool, cover_scale: float) -> Image.Image:
    tile, pad = D.sticker(CARD_W, CARD_H, radius=40)
    draw = ImageDraw.Draw(tile)
    x0, y0 = pad, pad
    inner = CARD_W - 56
    left = x0 + 28
    font, lines = D.fit(company.upper(), D.anton, inner, 1, 66, 40)
    draw.text((left, y0 + 22 - font.getbbox(lines[0])[1] + 4), lines[0], font=font, fill=D.INK)
    role_font, role_lines = D.fit(role, lambda s: D.inter(s, 800), inner, 2, 28, 21)
    y = y0 + 102
    for line in role_lines:
        draw.text((left, y), line, font=role_font, fill=D.INK)
        y += int(role_font.size * 1.2)
    loc_font, loc_lines = D.fit(location, lambda s: D.inter(s, 600), inner - 28, 1, 25, 19)
    ly = y0 + 176
    draw.ellipse([left + 1, ly + 8, left + 15, ly + 22], fill=D.RED, outline=D.INK, width=2)
    draw.text((left + 26, ly), loc_lines[0], font=loc_font, fill=D.SUB)
    draw.line([(left, y0 + 222), (x0 + CARD_W - 28, y0 + 222)], fill=(222, 216, 204), width=3)
    number, unit = _pay_parts(pay)
    area_top, area_bottom = y0 + 236, y0 + 364
    unit_font = D.anton(48)
    unit_w = D.text_width(unit, unit_font)
    num_font, num_lines = D.fit(number, D.anton, inner - unit_w - 10, 1, 112, 56)
    num_w = D.text_width(num_lines[0], num_font)
    total = num_w + 8 + unit_w
    nx = x0 + (CARD_W - total) / 2
    bbox = num_font.getbbox(num_lines[0])
    ny = (area_top + area_bottom) / 2 - (bbox[3] - bbox[1]) / 2 - bbox[1]
    draw.rounded_rectangle([nx - 12, ny + bbox[1] + (bbox[3] - bbox[1]) * 0.45, nx + num_w + 12, ny + bbox[3] + 9], radius=10, fill=D.YELLOW)
    draw.text((nx, ny), num_lines[0], font=num_font, fill=D.INK)
    ubox = unit_font.getbbox(unit)
    draw.text((nx + num_w + 8, ny + bbox[3] - ubox[3]), unit, font=unit_font, fill=D.INK)
    src_font, src_lines = D.fit(source, lambda s: D.inter(s, 600), inner, 1, 20, 16)
    draw.text((left, y0 + CARD_H - 40), src_lines[0], font=src_font, fill=D.SUB)
    if covered and cover_scale > 0.01:
        cover_h = int(136 * cover_scale)
        cy = (area_top + area_bottom) / 2
        box = [x0 + 26, cy - cover_h / 2, x0 + CARD_W - 26, cy + cover_h / 2]
        draw.rounded_rectangle(box, radius=22, fill=D.VIOLET, outline=D.INK, width=5)
        if cover_scale > 0.55:
            qfont = D.anton(int(108 * min(1.0, cover_scale)))
            qb = qfont.getbbox("?")
            draw.text((x0 + CARD_W / 2 - (qb[2] - qb[0]) / 2 - qb[0], cy - (qb[3] - qb[1]) / 2 - qb[1]), "?", font=qfont, fill=D.WHITE)
    return tile


def _card(spec: dict, index: int, *, covered: bool, cover_scale: float = 1.0, pay: str | None = None) -> Image.Image:
    cards = spec.get("cards") or []
    card = cards[index] if index < len(cards) else {}
    return _card_tile(str(card.get("company", "")), str(card.get("role", "")), str(card.get("location", "")),
                      str(pay if pay is not None else card.get("pay", "")), str(card.get("source", "")), bool(covered),
                      round(float(cover_scale), 2))


def _rolled_pay(spec: dict, index: int, k: float) -> str:
    """The pay text partway through its roll-up from the previous card's number."""

    cards = spec.get("cards") or []
    card = cards[index]
    if k >= 1.0:
        return str(card.get("pay", ""))
    start = float(cards[index - 1].get("value") or 0.0) if index > 0 else 0.0
    lows = card.get("low") or card.get("value") or 0.0
    highs = card.get("high") or card.get("value") or 0.0
    eased = D.ease_out(k)
    low = start + (float(lows) - start) * eased
    high = start + (float(highs) - start) * eased
    unit = _pay_parts(str(card.get("pay", "")))[1]
    if abs(float(highs) - float(lows)) < 0.01:
        return f"${low:.0f}{unit}"
    return f"${low:.0f}–${high:.0f}{unit}"


def _vs(frame: Image.Image, center: tuple[float, float], alpha: float = 1.0) -> None:
    size = 92
    tile = Image.new("RGBA", (size + 8, size + 8), (0, 0, 0, 0))
    draw = ImageDraw.Draw(tile)
    draw.ellipse([4, 4, 4 + size, 4 + size], fill=D.INK)
    font = D.anton(44)
    bbox = font.getbbox("VS")
    draw.text((4 + size / 2 - (bbox[2] - bbox[0]) / 2 - bbox[0], 4 + size / 2 - (bbox[3] - bbox[1]) / 2 - bbox[1]), "VS", font=font, fill=D.YELLOW)
    D.paste(frame, tile, center, alpha=alpha)


def _verdict(direction: str) -> tuple[str, tuple]:
    return ("HIGHER", D.VIOLET) if direction == "higher" else ("LOWER", D.RED)


def draw_hl(frame: Image.Image, shot, u: float) -> None:
    spec = shot.spec
    stage = str(spec.get("stage") or "ask")
    reel = studio.reel_of(shot)
    cover = bool(getattr(reel, "cover_mode", False))
    d1, d2 = str(spec.get("d1") or "higher"), str(spec.get("d2") or "lower")
    t = shot.line.start + u
    if not cover:
        D.day_badge(frame, spec.get("day"), str(spec.get("series") or "HIGHER OR LOWER"))

    # The tension line stays for the first round; round two swaps in its own short line.
    if stage in ("ask", "reveal1"):
        D.tension_line(frame, str(spec.get("headline") or "Higher or lower?"), highlight=str(spec.get("highlight") or ""))
    else:
        D.tension_line(frame, str(spec.get("headline2") or "Final round"), highlight="")

    proof_box = (LEFT_X - CARD_W / 2, SLOT_Y - CARD_H / 2, RIGHT_X + CARD_W / 2, SLOT_Y + CARD_H / 2)
    expression, look, sweat = "side_eye", (0.6, -0.2), False
    if stage == "ask":
        wob = 0.0 if cover else D.wobble(u, 1.6)
        D.paste(frame, _card(spec, 0, covered=False), (LEFT_X, SLOT_Y))
        D.paste(frame, _card(spec, 1, covered=True), (RIGHT_X, SLOT_Y), angle=wob)
        _vs(frame, ((LEFT_X + RIGHT_X) / 2, SLOT_Y - 40))
        expression = D.frame0_expression(shot, u, "neutral", "side_eye")
    elif stage == "reveal1":
        flip = D.progress(u, 0.06, 0.16)
        roll = D.progress(u, 0.20, 0.38)
        D.paste(frame, _card(spec, 0, covered=False), (LEFT_X, SLOT_Y))
        if flip < 1.0:
            D.paste(frame, _card(spec, 1, covered=True, cover_scale=1.0 - flip), (RIGHT_X, SLOT_Y))
        else:
            D.paste(frame, _card(spec, 1, covered=False, pay=_rolled_pay(spec, 1, roll)), (RIGHT_X, SLOT_Y))
        _vs(frame, ((LEFT_X + RIGHT_X) / 2, SLOT_Y - 40))
        word, color = _verdict(d1)
        D.stamp(frame, word, color, STAMP_AT, u, at=0.50, angle=-8, size=80)
        expression, look = ("happy" if d1 == "higher" else "shocked"), (0.5, 0.0)
    elif stage == "ask2":
        k = D.ease_in_out(D.progress(u, 0.0, 0.42))
        enter = D.ease_out(D.progress(u, 0.12, 0.42))
        D.paste(frame, _card(spec, 0, covered=False), (D.lerp(LEFT_X, OFF_LEFT, k), SLOT_Y), alpha=1.0 - k)
        D.paste(frame, _card(spec, 1, covered=False), (D.lerp(RIGHT_X, LEFT_X, k), SLOT_Y))
        D.paste(frame, _card(spec, 2, covered=True), (D.lerp(OFF_RIGHT, RIGHT_X, enter), SLOT_Y), angle=D.wobble(u, 1.6) * enter)
        _vs(frame, ((LEFT_X + RIGHT_X) / 2, SLOT_Y - 40), alpha=D.progress(u, 0.35, 0.15))
        expression, look = "thinking", (0.6, -0.3)
    elif stage == "lock":
        pulse = 1.0 + 0.035 * abs(math.sin(u * 7.0))
        D.paste(frame, _card(spec, 1, covered=False), (LEFT_X, SLOT_Y))
        D.paste(frame, _card(spec, 2, covered=True), (RIGHT_X, SLOT_Y), scale=pulse)
        _vs(frame, ((LEFT_X + RIGHT_X) / 2, SLOT_Y - 40))
        expression, look, sweat = "sweating", (0.7, -0.2), True
    elif stage in ("reveal2", "close"):
        flip = D.progress(u, 0.06, 0.16) if stage == "reveal2" else 1.0
        roll = D.progress(u, 0.20, 0.42) if stage == "reveal2" else 1.0
        D.paste(frame, _card(spec, 1, covered=False), (LEFT_X, SLOT_Y))
        if flip < 1.0:
            D.paste(frame, _card(spec, 2, covered=True, cover_scale=1.0 - flip), (RIGHT_X, SLOT_Y))
        else:
            D.paste(frame, _card(spec, 2, covered=False, pay=_rolled_pay(spec, 2, roll)), (RIGHT_X, SLOT_Y))
        _vs(frame, ((LEFT_X + RIGHT_X) / 2, SLOT_Y - 40))
        word, color = _verdict(d2)
        D.stamp(frame, word, color, STAMP_AT, u if stage == "reveal2" else 9.0, at=0.52, angle=-8, size=80)
        if stage == "reveal2":
            expression, look = ("happy" if d2 == "higher" else "shocked"), (0.5, 0.0)
        else:
            expression, look = "smug", (0.0, 0.0)
    note("proof", proof_box, text="posting cards", is_text=False)

    with_intern = bool(spec.get("intern", True))
    if with_intern:
        D.intern(frame, shot, u, expression=expression, feet=FEET, scale=SCALE, look=look, sweat=sweat, pop=not cover)
    if not cover:
        said = D.spoken_chunk(shot, t)
        if said:  # without the intern (the control arm) the words sit centred under the cards
            D.bubble(frame, said, box=BUBBLE if with_intern else NO_INTERN_BUBBLE, tail=TAIL if with_intern else None)


studio.register_drawer("hl", draw_hl, hook=True)
