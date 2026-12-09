"""Render review sheets for the mascot ("the intern"), so its look can be checked
without rendering a reel.

Writes into the target folder (default output/rendered/mascot_sheet, which git
ignores):

- mascot_expressions.png   every expression with every mouth shape
- mascot_props.png         every prop with several expressions
- mascot_blinks.png        every expression's eyes closing, in the pose
                           cache's blink steps
- placement_dark.png, placement_paper.png, placement_phone_ui.png,
  placement_classic.png    1080x1920 frames with the mascot at the standard
                           placement (lower-left third) on dark, paper and
                           light phone-UI backgrounds and on today's purple
                           studio background
- placement_phone_size.png those frames at phone size, plain and with guides
- lipsync_strip.png        3 seconds of lip sync, blinks and bob from word
                           timings like the voice's (money included), with
                           every 30 fps frame's mouth on a timeline

Usage: python scripts/mascot_sheet.py [out_dir]
"""

from __future__ import annotations

import sys
import time
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.media import mascot as M  # noqa: E402
from app.media.voice import TimedWord  # noqa: E402

FONT_PATH = ROOT / "assets" / "fonts" / "Montserrat-Variable.ttf"
W, H = 1080, 1920

INK = (28, 22, 46)
MUTED = (118, 110, 134)
PAPER = (246, 241, 231)
PAPER_ALT = (239, 233, 220)
RULE = (222, 214, 198)
DARK = (10, 10, 10)
PHONE_GREY = (238, 238, 242)
WHITE = (255, 255, 255)
YELLOW = (255, 204, 51)
CORAL = (255, 94, 80)
BLUE = (48, 120, 246)

MOUTH_COLORS = {"closed": (214, 208, 196), "small": (178, 164, 250), "open": (108, 84, 250), "wide": CORAL, "o": YELLOW}


@lru_cache(maxsize=32)
def font(size: int, weight: int = 700) -> ImageFont.FreeTypeFont:
    """Montserrat at ``weight``; Pillow's default font if the file is missing."""

    try:
        face = ImageFont.truetype(str(FONT_PATH), size)
    except OSError:
        return ImageFont.load_default()
    try:
        face.set_variation_by_axes([weight])
    except Exception:
        pass
    return face


def header(draw: ImageDraw.ImageDraw, x: int, y: int, title: str, subtitle: str) -> None:
    draw.text((x, y), title, font=font(40, 800), fill=INK)
    draw.text((x, y + 54), subtitle, font=font(22, 500), fill=MUTED)


def grid_sheet(mascot: M.Mascot, rows: list[tuple[str, str]], columns: list[str], cell, title: str, subtitle: str,
               scale: float) -> Image.Image:
    """A labeled grid: ``cell(row_key, column_key)`` gives the render keywords."""

    cw, ch = M.Mascot.size(scale)
    left, top, margin = 230, 170, 40
    sheet = Image.new("RGB", (left + cw * len(columns) + margin, top + ch * len(rows) + margin), PAPER)
    draw = ImageDraw.Draw(sheet)
    header(draw, margin, 34, title, subtitle)
    for c, name in enumerate(columns):
        label = name if name else "none"
        x = left + c * cw + cw // 2
        draw.text((x, top - 22), label, font=font(24, 700), fill=INK, anchor="ms")
    for r, (key, note) in enumerate(rows):
        y0 = top + r * ch
        if r % 2:
            draw.rectangle((margin // 2, y0, sheet.width - margin // 2, y0 + ch - 1), fill=PAPER_ALT)
        draw.text((margin, y0 + ch // 2 - 6), key.replace("_", " ") if key else "no prop", font=font(26, 800), fill=INK, anchor="ls")
        if note:
            draw.text((margin, y0 + ch // 2 + 26), note, font=font(19, 500), fill=MUTED, anchor="ls")
        for c, column in enumerate(columns):
            pose = mascot.render(scale=scale, **cell(key, column))
            sheet.paste(pose, (left + c * cw, y0), pose)
    return sheet


def expressions_sheet(mascot: M.Mascot) -> Image.Image:
    rows = [(name, f"rest mouth: {M.REST_MOUTHS[name]}") for name in M.EXPRESSIONS]
    return grid_sheet(
        mascot, rows, list(M.MOUTHS), lambda expression, mouth: {"expression": expression, "mouth": mouth},
        "The intern: expressions × mouths", "9 expressions × 5 mouth shapes, transparent RGBA stickers at scale 0.36", 0.36,
    )


def props_sheet(mascot: M.Mascot) -> Image.Image:
    columns = ["neutral", "happy", "shocked", "sweating", "smug", "side_eye", "thinking"]
    rows = [(prop or "", "both hands" if prop in {"laptop", "resume"} else ("right hand" if prop else "")) for prop in M.PROPS]

    def cell(prop: str, expression: str) -> dict:
        return {"expression": expression, "prop": prop or None, "mouth": M.REST_MOUTHS[expression]}

    return grid_sheet(mascot, rows, columns, cell, "The intern: props",
                      "Each prop with several expressions; the free arm keeps the expression's gesture", 0.36)


# ------------------------------------------------------------- placement ---


def rounded(draw: ImageDraw.ImageDraw, box, radius: int, fill, outline=None, width: int = 0) -> None:
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)


def text_lines(draw: ImageDraw.ImageDraw, x: int, y: int, lines: list[tuple[str, int, int, tuple]], gap: int = 12) -> int:
    for text, size, weight, color in lines:
        draw.text((x, y), text, font=font(size, weight), fill=color)
        y += size + gap
    return y


def speech_bubble(frame: Image.Image, x: int, y: int, tail: tuple[int, int], lines: list[str]) -> None:
    """A white speech bubble with an ink outline whose tail points at ``tail``."""

    face, line_h, pad_x, pad_y, ink = font(44, 800), 56, 34, 24, 5
    width = int(max(face.getlength(line) for line in lines)) + 2 * pad_x
    height = line_h * len(lines) + 2 * pad_y
    ss = 3
    left, top = min(x, tail[0]) - 20, min(y, tail[1]) - 20
    size = (max(x + width, tail[0]) + 20 - left, max(y + height, tail[1]) + 20 - top)
    layer = Image.new("RGBA", (size[0] * ss, size[1] * ss), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    box = [(x - left) * ss, (y - top) * ss, (x - left + width) * ss, (y - top + height) * ss]
    base = (y - top + height * 0.62) * ss
    triangle = [(box[0] + 40 * ss, base - 22 * ss), (box[0] + 40 * ss, base + 18 * ss), ((tail[0] - left) * ss, (tail[1] - top) * ss)]
    o = ink * ss
    draw.rounded_rectangle([box[0] - o, box[1] - o, box[2] + o, box[3] + o], radius=34 * ss + o, fill=INK)
    draw.polygon(triangle, fill=INK)
    draw.line(triangle + triangle[:1], fill=INK, width=2 * o, joint="curve")
    for corner in triangle:
        draw.ellipse((corner[0] - o, corner[1] - o, corner[0] + o, corner[1] + o), fill=INK)
    draw.rounded_rectangle(box, radius=34 * ss, fill=WHITE)
    draw.polygon(triangle, fill=WHITE)
    frame.alpha_composite(layer.reduce(ss), (left, top))
    text = ImageDraw.Draw(frame)
    for i, line in enumerate(lines):
        text.text((x + pad_x, y + pad_y + i * line_h), line, font=face, fill=INK)


def frame_dark(mascot: M.Mascot) -> Image.Image:
    frame = Image.new("RGBA", (W, H), DARK + (255,))
    draw = ImageDraw.Draw(frame)
    rounded(draw, (80, 250, 330, 304), 27, (34, 30, 52))
    draw.text((205, 278), "INTERN TIP", font=font(28, 800), fill=YELLOW, anchor="mm")
    text_lines(draw, 80, 350, [("Never say", 92, 900, WHITE), ("“I’m just", 92, 900, YELLOW), ("the intern.”", 92, 900, YELLOW)], gap=10)
    rounded(draw, (80, 700, 940, 900), 36, (26, 24, 34))
    text_lines(draw, 124, 736, [("Say this instead", 30, 700, (170, 164, 190)),
                                ("“I own the onboarding docs", 42, 800, WHITE),
                                ("and fixed 12 broken links.”", 42, 800, WHITE)], gap=14)
    M.draw_mascot(frame, 0.0, expression="smug", prop="coffee", mascot=mascot)
    speech_bubble(frame, 476, 1000, (414, 1150), ["main character", "energy only."])
    return frame


def frame_paper(mascot: M.Mascot) -> Image.Image:
    frame = Image.new("RGBA", (W, H), PAPER + (255,))
    draw = ImageDraw.Draw(frame)
    rounded(draw, (88, 268, 948, 930), 28, (226, 218, 202))
    rounded(draw, (80, 256, 940, 918), 28, WHITE)
    draw.rectangle((132, 312, 430, 340), fill=(52, 46, 70))
    draw.rectangle((132, 360, 560, 376), fill=(206, 210, 224))
    draw.text((132, 418), "EXPERIENCE", font=font(26, 800), fill=(108, 84, 250))
    for i, width in enumerate((690, 610)):
        draw.ellipse((134, 476 + i * 56, 146, 488 + i * 56), fill=(150, 150, 170))
        draw.rectangle((168, 474 + i * 56, 168 + width, 490 + i * 56), fill=(214, 216, 228))
    struck_y = 600
    draw.text((168, struck_y), "Responsible for various tasks", font=font(38, 700), fill=(150, 146, 160))
    draw.line((160, struck_y + 24, 790, struck_y + 20), fill=CORAL, width=8)
    draw.text((168, struck_y + 66), "Shipped 3 features used by 40k students", font=font(34, 800), fill=(24, 150, 96))
    for i, width in enumerate((640, 520)):
        draw.ellipse((134, 790 + i * 56, 146, 802 + i * 56), fill=(150, 150, 170))
        draw.rectangle((168, 788 + i * 56, 168 + width, 804 + i * 56), fill=(214, 216, 228))
    M.draw_mascot(frame, 0.0, expression="thinking", mascot=mascot)
    speech_bubble(frame, 476, 1000, (414, 1140), ["“various tasks”", "is doing a lot."])
    return frame


def frame_phone(mascot: M.Mascot) -> Image.Image:
    frame = Image.new("RGBA", (W, H), PHONE_GREY + (255,))
    draw = ImageDraw.Draw(frame)
    draw.rectangle((0, 0, W, 210), fill=WHITE)
    draw.line((0, 210, W, 210), fill=(214, 214, 222), width=2)
    draw.line((70, 140, 50, 160, 70, 180), fill=BLUE, width=7, joint="curve")
    draw.ellipse((110, 122, 186, 198), fill=(196, 200, 214))
    draw.text((148, 160), "R", font=font(36, 800), fill=WHITE, anchor="mm")
    draw.text((206, 154), "Recruiter", font=font(36, 800), fill=INK, anchor="ls")
    draw.text((206, 190), "active now", font=font(24, 500), fill=MUTED, anchor="ls")

    def bubble(y: int, lines: list[str], mine: bool) -> int:
        face = font(40, 600)
        width = max(face.getlength(line) for line in lines) + 64
        height = 52 * len(lines) + 40
        x0 = 940 - width if mine else 80
        rounded(draw, (x0, y, x0 + width, y + height), 38, BLUE if mine else WHITE)
        for i, line in enumerate(lines):
            draw.text((x0 + 32, y + 22 + i * 52), line, font=face, fill=WHITE if mine else INK)
        return y + height + 26

    y = bubble(290, ["Hi! Are you open to an", "unpaid internship?"], False)
    y = bubble(y, ["how unpaid", "are we talking"], True)
    y = bubble(y, ["Fully. But great exposure!"], False)
    draw.text((940, y + 4), "Seen", font=font(24, 600), fill=MUTED, anchor="ra")
    M.draw_mascot(frame, 0.0, expression="shocked", prop="phone", mascot=mascot)
    return frame


def frame_classic(mascot: M.Mascot) -> Image.Image:
    """Today's purple studio background (the "classic" world), from studio.py."""

    from app.media.studio import background

    frame = background(0, 0.0)
    draw = ImageDraw.Draw(frame)
    text_lines(draw, 80, 300, [("3 things interns", 84, 900, WHITE), ("forget to ask", 84, 900, WHITE),
                               ("on day one", 84, 900, YELLOW)], gap=12)
    M.draw_mascot(frame, 0.0, expression="happy", prop="laptop", mascot=mascot)
    return frame


def guides(frame: Image.Image) -> Image.Image:
    """The frame with the standard box, the safe zone and Instagram's button column marked."""

    out = frame.copy()
    layer = Image.new("RGBA", out.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    draw.rectangle((940, 900, W, 1700), fill=(255, 94, 80, 70))
    draw.rectangle((0, 1500, W, H), fill=(255, 94, 80, 40))
    draw.rectangle((60, 220, 940, 1500), outline=(48, 120, 246, 230), width=6)
    x0, y0, x1, y1 = M.STANDARD_BOX
    for i in range(x0, x1, 36):
        draw.line((i, y0, min(i + 20, x1), y0), fill=(255, 204, 51, 255), width=6)
        draw.line((i, y1, min(i + 20, x1), y1), fill=(255, 204, 51, 255), width=6)
    for j in range(y0, y1, 36):
        draw.line((x0, j, x0, min(j + 20, y1)), fill=(255, 204, 51, 255), width=6)
        draw.line((x1, j, x1, min(j + 20, y1)), fill=(255, 204, 51, 255), width=6)
    out.alpha_composite(layer)
    return out


def phone_size_sheet(frames: list[tuple[str, Image.Image]]) -> Image.Image:
    pw, ph, gap, left, top = 360, 640, 36, 40, 150
    sheet = Image.new("RGB", (left * 2 + pw * len(frames) + gap * (len(frames) - 1), top + (ph + 70) * 2), (222, 217, 208))
    draw = ImageDraw.Draw(sheet)
    header(draw, left, 30, "Standard placement at phone size",
           "Plain, then with guides: yellow = standard box, blue = safe zone, red = Instagram UI")
    for row in range(2):
        for i, (label, frame) in enumerate(frames):
            x = left + i * (pw + gap)
            y = top + row * (ph + 70) + 40
            image = (guides(frame) if row else frame).convert("RGB").resize((pw, ph), Image.LANCZOS)
            sheet.paste(image, (x, y))
            draw.rectangle((x - 1, y - 1, x + pw, y + ph), outline=(160, 154, 142))
            draw.text((x, y - 12), label, font=font(22, 700), fill=INK, anchor="ls")
    return sheet


# ----------------------------------------------------------------- blinks ---


def head_crop(pose: Image.Image) -> Image.Image:
    w, h = pose.size
    return pose.crop((int(w * 0.16), int(h * 0.04), int(w * 0.84), int(h * 0.62)))


def blinks_sheet(mascot: M.Mascot) -> Image.Image:
    """Each expression with its eyes closing: the lids sweep the eyes shut."""

    scale, steps = 0.5, (0.0, 0.25, 0.5, 0.75, 1.0)
    sample = head_crop(mascot.render(scale=scale))
    cw, ch = sample.size
    left, top, margin = 230, 170, 40
    sheet = Image.new("RGB", (left + cw * len(steps) + margin, top + ch * len(M.EXPRESSIONS) + margin), PAPER)
    draw = ImageDraw.Draw(sheet)
    header(draw, margin, 34, "The intern: blinks", "Every expression at the pose cache's blink steps, 0 (open) to 1 (shut)")
    for c, blink in enumerate(steps):
        draw.text((left + c * cw + cw // 2, top - 22), f"blink {blink:g}", font=font(24, 700), fill=INK, anchor="ms")
    for r, expression in enumerate(M.EXPRESSIONS):
        y0 = top + r * ch
        if r % 2:
            draw.rectangle((margin // 2, y0, sheet.width - margin // 2, y0 + ch - 1), fill=PAPER_ALT)
        draw.text((margin, y0 + ch // 2), expression.replace("_", " "), font=font(26, 800), fill=INK, anchor="ls")
        for c, blink in enumerate(steps):
            pose = head_crop(mascot.render(expression, mouth=M.REST_MOUTHS[expression], blink=blink, scale=scale))
            sheet.paste(pose, (left + c * cw, y0), pose)
    return sheet


# --------------------------------------------------------------- lip sync ---

# Timed the way the voice times words (voice._time_words at about 2.9 words a
# second): each word's slot is proportional to its length and includes the
# pause after a comma or question mark.
LIPSYNC_WORDS = [
    TimedWord("Wait,", 0.10, 0.52),
    TimedWord("they", 0.52, 0.79),
    TimedWord("paid", 0.79, 1.06),
    TimedWord("the", 1.06, 1.28),
    TimedWord("intern", 1.28, 1.65),
    TimedWord("$58/hr?", 1.65, 2.17),
    TimedWord("How", 2.17, 2.39),
    TimedWord("much?", 2.39, 2.86),
]


def lipsync_strip(mascot: M.Mascot, seed: int = 4) -> Image.Image:
    scale, columns, fps, seconds = 0.5, 10, 10, 3.0
    sample = head_crop(mascot.render(scale=scale))
    cw, ch = sample.size
    label_h, left, top = 64, 40, 150
    rows = int(seconds * fps) // columns
    timeline_top = top + rows * (ch + label_h) + 30
    width = left * 2 + cw * columns
    sheet = Image.new("RGB", (width, timeline_top + 300), PAPER)
    draw = ImageDraw.Draw(sheet)
    header(draw, left, 30, "Lip sync: “Wait, they paid the intern $58/hr? How much?”",
           f"Frames every 0.1 s from voice-style word timings; blink seed {seed}; the bar chart below has every 30 fps frame")
    for index in range(rows * columns):
        t = index / fps
        mouth = M.mouth_at(t, LIPSYNC_WORDS)
        blink = M.blink_at(t, seed)
        pose = head_crop(mascot.render("neutral", mouth=mouth, blink=blink, scale=scale))
        x = left + (index % columns) * cw
        y = top + (index // columns) * (ch + label_h)
        if (index // columns) % 2:
            draw.rectangle((x, y, x + cw - 1, y + ch + label_h - 8), fill=PAPER_ALT)
        bob = int(round(M.idle_offset(t)))
        sheet.paste(pose, (x, y + bob), pose)
        word = next((w.text for w in LIPSYNC_WORDS if w.start <= t < w.end), "")
        draw.text((x + 10, y + ch + 6), f"{t:.1f}s", font=font(19, 600), fill=MUTED)
        draw.text((x + cw - 10, y + ch + 6), word, font=font(19, 600), fill=MUTED, anchor="ra")
        draw.text((x + 10, y + ch + 30), mouth, font=font(22, 800), fill=MOUTH_COLORS[mouth] if mouth != "closed" else INK)
        if blink:
            draw.text((x + cw - 10, y + ch + 33), f"blink {blink:.2f}", font=font(18, 700), fill=INK, anchor="ra")
    # Timeline: word chips over a time axis, then one bar per 30 fps frame.
    x0, x1 = left, width - left
    span = x1 - x0
    to_x = lambda t: x0 + span * t / seconds  # noqa: E731
    y = timeline_top
    for word in LIPSYNC_WORDS:
        a, b = to_x(word.start), to_x(word.end)
        rounded(draw, (a + 2, y, b - 2, y + 44), 12, (255, 255, 255), outline=RULE, width=2)
        draw.text(((a + b) / 2, y + 22), word.text, font=font(20, 700), fill=INK, anchor="mm")
    y += 64
    frames = int(seconds * 30)
    bar = span / frames
    for i in range(frames):
        t = i / 30
        mouth = M.mouth_at(t, LIPSYNC_WORDS)
        height = {"closed": 10, "small": 34, "open": 62, "wide": 70, "o": 56}[mouth]
        draw.rectangle((x0 + i * bar + 1, y + 76 - height, x0 + (i + 1) * bar - 2, y + 76), fill=MOUTH_COLORS[mouth])
        blink = M.blink_at(t, seed)
        if blink:
            draw.rectangle((x0 + i * bar + 1, y + 92, x0 + (i + 1) * bar - 2, y + 92 + 22 * blink), fill=INK)
    for s in range(int(seconds) + 1):
        draw.line((to_x(s), y + 80, to_x(s), y + 88), fill=MUTED, width=2)
        draw.text((to_x(s), y + 140), f"{s} s", font=font(20, 600), fill=MUTED, anchor="ms")
    lx = x0
    for name, color in MOUTH_COLORS.items():
        draw.rectangle((lx, y + 168, lx + 26, y + 190), fill=color)
        draw.text((lx + 36, y + 188), name, font=font(20, 700), fill=INK, anchor="ls")
        lx += 150
    draw.rectangle((lx, y + 168, lx + 26, y + 190), fill=INK)
    draw.text((lx + 36, y + 188), "blink", font=font(20, 700), fill=INK, anchor="ls")
    return sheet


def main(target: str | None = None) -> None:
    out = Path(target) if target else ROOT / "output" / "rendered" / "mascot_sheet"
    out.mkdir(parents=True, exist_ok=True)
    mascot = M.Mascot(cache_size=512, cache_mb=256)
    start = time.perf_counter()
    expressions_sheet(mascot).save(out / "mascot_expressions.png")
    props_sheet(mascot).save(out / "mascot_props.png")
    blinks_sheet(mascot).save(out / "mascot_blinks.png")
    frames = [("dark #0A0A0A", frame_dark(mascot)), ("paper #F6F1E7", frame_paper(mascot)), ("phone UI #EEEEF2", frame_phone(mascot)),
              ("classic studio", frame_classic(mascot))]
    for name, (_, frame) in zip(("placement_dark", "placement_paper", "placement_phone_ui", "placement_classic"), frames):
        frame.convert("RGB").save(out / f"{name}.png")
    phone_size_sheet(frames).save(out / "placement_phone_size.png")
    lipsync_strip(mascot).save(out / "lipsync_strip.png")
    print(f"Wrote mascot sheets to {out} in {time.perf_counter() - start:.1f}s")


if __name__ == "__main__":
    main(*sys.argv[1:2])
