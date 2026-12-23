"""POV: the intern, a phone that sets the scene, one beat of text at a time, then a payoff card.

Scene kind ``pov`` (voice-free). ``stage`` is ``beat`` (one line of the skit: the text card,
the phone with this beat's ``screen`` label, the intern's ``expression``) or ``payoff``
(the card of tips, held long enough to read). The "POV:" line stays on top the whole time.
"""

from __future__ import annotations

from functools import lru_cache

from PIL import Image, ImageDraw

from app.media import studio
from app.media.drawers import _desk as D
from app.media.frame_qa import note

CARD_X = (122, 882)  # zoom-safe on frame 0 (the 1.10 punch-in)
PHONE_W, PHONE_H = 360, 500
PHONE_CX = 700
FEET, SCALE = (262, 1500), 0.74
PAYOFF_X = (430, 902)
NOTE_FILL = (255, 241, 168)
SCREEN_BG = (250, 248, 244)
TYPE_ACCENT = {"notification": D.VIOLET, "email": (66, 133, 244), "notes": (245, 190, 40), "chat": (52, 199, 89)}


@lru_cache(maxsize=16)
def _line_card(text: str, mascot: bool) -> Image.Image:
    width = CARD_X[1] - CARD_X[0]
    font, lines = D.fit(text, lambda s: D.inter(s, 800), width - 72, 3, 50, 34)
    pitch = int(font.size * 1.2)
    height = pitch * len(lines) + 56
    fill, ink = (D.VIOLET, D.WHITE) if mascot else (D.WHITE, D.INK)
    tile, pad = D.sticker(width, height, radius=34, fill=fill)
    draw = ImageDraw.Draw(tile)
    y = pad + 28
    for line in lines:
        bbox = font.getbbox(line)
        draw.text((pad + 36, y - bbox[1]), line, font=font, fill=ink)
        y += pitch
    return tile


def _tail(frame: Image.Image, root: tuple[float, float], tip: tuple[float, float]) -> None:
    draw = ImageDraw.Draw(frame)
    x, y = root
    draw.polygon([(x - 26, y - 4), (x + 26, y - 4), tip], fill=D.VIOLET, outline=D.INK)
    draw.line([(x - 26, y - 2), tip, (x + 26, y - 2)], fill=D.INK, width=D.OUTLINE, joint="curve")


def _wrap_lines(draw, text: str, font, width: float, max_lines: int) -> list[str]:
    words, lines, current = str(text or "").split(), [], ""
    for word in words:
        trial = f"{current} {word}".strip()
        if D.text_width(trial, font) <= width or not current:
            current = trial
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        lines[-1] = lines[-1].rstrip(".,") + "..."
    return lines


@lru_cache(maxsize=8)
def _phone_tile(kind: str, title: str, body: str) -> Image.Image:
    tile, sp = D.sticker(PHONE_W, PHONE_H, radius=58, fill=D.INK, shadow=16)
    draw = ImageDraw.Draw(tile)
    x0, y0, x1, y1 = sp + 14, sp + 14, sp + PHONE_W - 14, sp + PHONE_H - 14
    draw.rounded_rectangle([x0, y0, x1, y1], radius=46, fill=SCREEN_BG)
    draw.rounded_rectangle([(x0 + x1) / 2 - 50, y0 + 10, (x0 + x1) / 2 + 50, y0 + 34], radius=12, fill=D.INK)
    small = D.inter(22, 700)
    draw.text((x0 + 26, y0 + 8), "9:41", font=small, fill=D.INK)
    draw.rounded_rectangle([x1 - 62, y0 + 14, x1 - 26, y0 + 30], radius=5, outline=D.INK, width=3)
    draw.rectangle([x1 - 58, y0 + 18, x1 - 36, y0 + 26], fill=D.INK)
    accent = TYPE_ACCENT.get(kind, D.VIOLET)
    inner_w = x1 - x0 - 48
    title_font, body_font = D.inter(28, 800), D.inter(24, 600)
    top = y0 + 56
    if kind == "notification":
        big = D.inter(84, 700)
        bb = big.getbbox("9:41")
        draw.text(((x0 + x1) / 2 - (bb[2] - bb[0]) / 2 - bb[0], top + 6 - bb[1]), "9:41", font=big, fill=D.INK)
        top += 120
        lines = _wrap_lines(draw, body, body_font, inner_w - 70, 4)
        h = 54 + 30 * len(lines) + 20
        draw.rounded_rectangle([x0 + 14, top, x1 - 14, top + h], radius=24, fill=D.WHITE, outline=(220, 214, 204), width=2)
        draw.rounded_rectangle([x0 + 30, top + 16, x0 + 70, top + 56], radius=10, fill=accent)
        tl = _wrap_lines(draw, title, title_font, inner_w - 80, 1)
        draw.text((x0 + 84, top + 18), tl[0] if tl else "", font=title_font, fill=D.INK)
        y = top + 62
        for line in lines:
            draw.text((x0 + 30, y), line, font=body_font, fill=D.SUB)
            y += 30
    else:
        header = {"email": "Inbox", "notes": "Notes", "chat": title or "Messages"}.get(kind, title)
        draw.rectangle([x0, top - 6, x1, top + 46], fill=accent)
        hf = D.inter(26, 800)
        draw.text((x0 + 24, top + 4), _wrap_lines(draw, header, hf, inner_w, 1)[0] if header else "", font=hf,
                  fill=D.WHITE if kind != "notes" else D.INK)
        top += 70
        if kind == "chat":
            lines = _wrap_lines(draw, body, body_font, inner_w - 60, 6)
            h = 30 * len(lines) + 34
            draw.rounded_rectangle([x0 + 18, top, x0 + 18 + inner_w - 20, top + h], radius=22, fill=(229, 229, 234))
            y = top + 16
            for line in lines:
                draw.text((x0 + 38, y), line, font=body_font, fill=D.INK)
                y += 30
        else:
            for line in _wrap_lines(draw, title, title_font, inner_w, 2):
                draw.text((x0 + 24, top), line, font=title_font, fill=D.INK)
                top += 36
            top += 12
            for line in _wrap_lines(draw, body, body_font, inner_w, 7):
                draw.text((x0 + 24, top), line, font=body_font, fill=D.SUB)
                top += 32
    return tile


@lru_cache(maxsize=16)
def _screen_label(text: str) -> Image.Image:
    font, lines = D.fit(text.upper(), D.anton, PHONE_W - 60, 2, 56, 34)
    pitch = int(font.size * 1.08)
    width = int(max(D.text_width(line, font) for line in lines)) + 48
    height = pitch * len(lines) + 30
    tile, pad = D.sticker(width, height, radius=18, fill=D.WHITE, outline=D.RED, line=6, shadow=8)
    draw = ImageDraw.Draw(tile)
    y = pad + 14
    for line in lines:
        bbox = font.getbbox(line)
        draw.text((pad + (width - D.text_width(line, font)) / 2, y - bbox[1]), line, font=font, fill=D.RED)
        y += pitch
    return tile


@lru_cache(maxsize=8)
def _payoff_tile(title: str, lines: tuple[str, ...], send: str) -> Image.Image:
    width = PAYOFF_X[1] - PAYOFF_X[0]
    tfont, tlines = D.fit(title, D.anton, width - 64, 2, 54, 38)
    lfont = D.inter(34, 700)
    rows = [_wrap_lines(None, line, lfont, width - 96, 2) for line in lines]
    sfont = D.inter(26, 600)
    srows = _wrap_lines(None, send, sfont, width - 64, 3) if send else []  # every library send line fits in 3
    height = 36 + int(tfont.size * 1.08) * len(tlines) + 18 + sum(len(r) * 42 + 16 for r in rows) + (len(srows) * 32 + 18 if srows else 0) + 26
    tile, pad = D.sticker(width, height, radius=30, fill=NOTE_FILL, shadow=14)
    draw = ImageDraw.Draw(tile)
    y = pad + 30
    for line in tlines:
        bbox = tfont.getbbox(line)
        draw.text((pad + 32, y - bbox[1]), line, font=tfont, fill=D.INK)
        y += int(tfont.size * 1.08)
    y += 18
    for row in rows:
        draw.rounded_rectangle([pad + 32, y + 8, pad + 52, y + 28], radius=5, fill=D.VIOLET)
        for part in row:
            draw.text((pad + 66, y), part, font=lfont, fill=D.INK)
            y += 42
        y += 16
    if srows:
        y += 4
        for part in srows:
            draw.text((pad + 32, y), part, font=sfont, fill=D.SUB)
            y += 32
    return tile


def draw_pov(frame: Image.Image, shot, u: float) -> None:
    spec = shot.spec
    stage = str(spec.get("stage") or "beat")
    reel = studio.reel_of(shot)
    cover = bool(getattr(reel, "cover_mode", False))
    if not cover:
        D.day_badge(frame, spec.get("day"), str(spec.get("series") or "POV"))
    bottom = D.tension_line(frame, str(spec.get("headline") or "POV:"), sizes=(120, 96), max_lines=3)
    top = max(bottom + 26, 650)
    expression = str(spec.get("expression") or "neutral")
    look = (0.6, -0.1)
    if stage == "payoff":
        payoff = spec.get("payoff") or {}
        tile = _payoff_tile(str(payoff.get("title") or ""), tuple(str(x) for x in payoff.get("lines") or []),
                            str(spec.get("send_line") or ""))
        k = D.ease_out(D.progress(u, 0.0, 0.22))
        center = ((PAYOFF_X[0] + PAYOFF_X[1]) / 2, top + tile.height / 2 - 20)
        box = D.paste(frame, tile, (center[0], center[1] + (1 - k) * 60), alpha=k)
        note("proof", box, text=str(payoff.get("title") or ""), size=40, is_text=False)
        expression, look = "happy", (0.5, -0.2)
    else:
        text = " ".join(shot.line.text.split())
        mascot = str(spec.get("speaker") or "") == "mascot"
        card = _line_card(text, mascot)
        pop = 1.0 + 0.06 * (1 - D.ease_out(D.progress(u, 0.0, 0.18))) if shot.index > 0 else 1.0
        cy = top + card.height / 2 - 20
        if mascot:  # the tail goes under the card, towards the intern's head
            _tail(frame, (236, top + card.height - 60), (276, FEET[1] - 486))
            look = (0.0, 0.0)
        D.paste(frame, card, ((CARD_X[0] + CARD_X[1]) / 2, cy), scale=pop)
        card_h = card.height - 2 * 24
        note("line", (CARD_X[0], cy - card_h / 2, CARD_X[1], cy + card_h / 2), text=text, size=44,
             colors=[D.WHITE if mascot else D.INK])
        phone = spec.get("phone") or {}
        phone_top = top + card.height - 10
        ptile = _phone_tile(str(phone.get("type") or "notification"), str(phone.get("title") or ""), str(phone.get("body") or ""))
        D.paste(frame, ptile, (PHONE_CX, phone_top + ptile.height / 2), angle=D.wobble(shot.line.start + u, 1.2, 3.0))
        note("proof", (PHONE_CX - PHONE_W / 2, phone_top, PHONE_CX + PHONE_W / 2, phone_top + PHONE_H), text="phone", is_text=False)
        screen = str(spec.get("screen") or "")
        if screen:
            label = _screen_label(screen)
            k = D.progress(u, 0.12, 0.16)
            D.paste(frame, label, (PHONE_CX, phone_top + PHONE_H * 0.66), scale=1.0 + 0.5 * (1 - D.ease_out(k)), alpha=k, angle=-5)
        if shot.index == 0:
            expression = D.frame0_expression(shot, u, "neutral", expression)
    D.intern(frame, shot, u, expression=expression, feet=FEET, scale=SCALE, look=look, pop=not cover,
             sweat=expression == "sweating", tears=expression == "crying")


studio.register_drawer("pov", draw_pov, hook=True)
