"""Studio renderer: the reel formats in app/writing/formats.py, drawn as motion graphics.

Visual kit v2 (research, Dec 2026):
- Frame 0 is a hook, not a label: a 2-6 word tension headline in heavy type,
  one proof object near the centre (a pay counter, a struck-out resume line, an
  interview question, a search link), everything at full opacity. Labels such as
  "STILL OPEN" and the handle arrive after 1 s; word captions wait until the
  headline is gone. `frame_qa.frame0_check` verifies this on every render.
- Each reel opens with one of four starters (slam, counter, strike, react) and a
  1.10 -> 1.00 punch-in, then keeps a pattern interrupt every 1.5-2.5 s.
- Formats live in visual worlds (app/media/worlds.py): alert for pay and job
  reels, paper for resume reels, phone for interview and search reels. Scripts
  without a world keep the classic purple look.
- No end card except a short one on job alerts: the send line sits on the
  payoff as a banner. Sounds are semantic (cash, buzzer, ding...), not a whoosh
  on every cut.
- A cover image (frame-0 composition, cover text, series badge) is written next
  to the video.
"""

from __future__ import annotations

import logging
import math
import re
import subprocess
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

from app.config import Settings
from app.media import frame_qa, motion
from app.media.asset_gates import gate_capture, gate_logo
from app.media.cover import badge_tile, save_cover
from app.media.frame_qa import note, relative_luminance
from app.media.motion import back_out, clamp, ease_in_out, ease_out, progress  # noqa: F401 (re-exported)
from app.media.voice import TimedLine, TimedWord, synthesize_timed_lines
from app.media.worlds import World, face, get_world, resolve_world
from app.media.worlds import background as world_background
from app.models import RenderArtifact
from app.utils import ensure_directory, hash_text, slugify
from app.writing import frame_copy

LOG = logging.getLogger(__name__)

W, H = 1080, 1920
CX = 520  # visual center, nudged left of Instagram's right-side buttons
MARGIN = 72
YELLOW = (255, 216, 77)
WHITE = (255, 255, 255)
MUTED = (178, 172, 208)
ACCENT = (139, 92, 246)
RED = (239, 68, 68)
GREEN = (34, 197, 94)
INK = (20, 18, 32)
PAPER_SHEET = (253, 252, 248)
CAPTION_Y = 1370
TRANSITION = 0.16
CAPTION_SIZE = [78]  # set per reel by the style experiment
HEAD_TOP = 380  # headline top edge once the punch-in settles (frame 0: ~322)
HEAD_LEFT = 104
COVER_TOP = 400
HOOK_CARD = (150, 716, 890, 1204)  # the proof object, centred on (520, 960)
# The safe zone (x 60-940, y 300+ for the headline) mapped back through the 1.10 punch-in.
SAFE_BASE = (106.0, 364.0, 894.0)
LABEL_AT = 1.0  # labels and the handle never show before 1 s
END_CARD_MAX = 1.2
BANNER_Y = 1365  # the send line's centre: clear of the hook card's pill, above Instagram's caption area
BANNER_TEXT = 680  # text width; with the padding the banner spans at most x 100-940


# ------------------------------------------------------------------ text --


def font(size: int, weight: int = 800) -> ImageFont.FreeTypeFont:
    from app.media.reel_renderer import font as base_font

    return base_font(size, weight)


@lru_cache(maxsize=16)
def mono(size: int) -> ImageFont.FreeTypeFont:
    for path in ("/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"):
        if Path(path).exists():
            return ImageFont.truetype(path, size=size)
    return font(size, 600)


def wrap(text: str, face, max_width: int) -> list[str]:
    words, lines, current = text.split(), [], ""
    for word in words:
        trial = f"{current} {word}".strip()
        if face.getlength(trial) <= max_width or not current:
            current = trial
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def wrap_chars(text: str, face, max_width: int) -> list[str]:
    """Wrap without spaces (URLs), breaking at any character."""

    lines, current = [], ""
    for char in text:
        if face.getlength(current + char) > max_width and current:
            lines.append(current)
            current = char
        else:
            current += char
    if current:
        lines.append(current)
    return lines


def wrap_words_then_chars(text: str, face, max_width: int) -> list[str]:
    """Wrap at spaces where possible; break long tokens (URLs) anywhere.
    Keeps every character (including spaces) so highlight offsets still line up."""

    if " " not in text:
        return wrap_chars(text, face, max_width)
    lines, current = [], ""
    for token in re.findall(r"\S+\s*", text):
        if face.getlength(current + token.rstrip()) <= max_width or not current:
            if face.getlength(token.rstrip()) > max_width and not current:
                parts = wrap_chars(token, face, max_width)
                lines.extend(parts[:-1])
                current = parts[-1]
            else:
                current += token
        else:
            lines.append(current)
            current = token
    if current:
        lines.append(current)
    return lines


def fit_font(text: str, max_width: int, start: int, minimum: int, weight: int = 900):
    size = start
    while size > minimum and font(size, weight).getlength(text) > max_width:
        size -= 4
    return font(size, weight)


def fit_face(world: World, role: str, text: str, max_width: float, start: int, minimum: int, weight: int | None = None):
    """The largest world font (from start down to minimum) that fits on one line."""

    fit = frame_qa.fit_text(text, lambda s: world.font(role, s, weight), max_width, start=start, minimum=minimum, step=2)
    return fit.font, fit.lines[0] if fit.lines else ""


def draw_center(draw, y: float, text: str, face, fill, stroke: int = 0, cx: float = CX) -> None:
    width = face.getlength(text)
    draw.text((cx - width / 2, y), text, font=face, fill=fill, stroke_width=stroke, stroke_fill=(0, 0, 0))


def ink_bottom(y: float, text: str, face) -> float:
    """Bottom of the inked glyphs of text drawn at y by draw_center."""

    return y + face.getbbox(text or "X")[3]


def draw_below(draw, above: float, text: str, face, fill, gap: float = 20) -> float:
    """Centre text so its glyph tops sit gap px under the ink bottom above; returns its ink bottom.
    Measured from the glyphs, so tall display faces (Anton) never collide with the line under them."""

    top = face.getbbox(text or "X")[1]
    y = above + gap - top
    draw_center(draw, y, text, face, fill)
    return ink_bottom(y, text, face)


def block_center(draw, top: float, text: str, face, fill, max_width: int, gap: int = 10, stroke: int = 0) -> float:
    ascent, descent = face.getmetrics()
    y = top
    for line in wrap(text, face, max_width):
        draw_center(draw, y, line, face, fill, stroke)
        y += ascent + descent + gap
    return y


def composite(frame: Image.Image, tile: Image.Image, x: float, y: float) -> None:
    """alpha_composite at any position, clipping tiles that hang off the frame."""

    x, y = int(round(x)), int(round(y))
    if x >= frame.width or y >= frame.height or x + tile.width <= 0 or y + tile.height <= 0:
        return
    frame.alpha_composite(tile, (max(x, 0), max(y, 0)), (max(-x, 0), max(-y, 0)))


def paste_scaled(frame: Image.Image, image: Image.Image, center: tuple[float, float], scale: float = 1.0, alpha: float = 1.0) -> None:
    if scale <= 0.01 or alpha <= 0.01:
        return
    if abs(scale - 1) > 0.005:
        image = image.resize((max(1, int(image.width * scale)), max(1, int(image.height * scale))), Image.BILINEAR)
    if alpha < 0.999:
        image = image.copy()
        image.putalpha(image.getchannel("A").point(lambda a: int(a * alpha)))
    composite(frame, image, center[0] - image.width / 2, center[1] - image.height / 2)


def translucent(frame: Image.Image, box, fill, radius: int = 24, outline=None, width: int = 0) -> None:
    """Rounded rectangle with real alpha blending (ImageDraw on RGBA overwrites alpha)."""

    x0, y0, x1, y1 = (int(v) for v in box)
    overlay = Image.new("RGBA", (x1 - x0 + 1, y1 - y0 + 1), (0, 0, 0, 0))
    ImageDraw.Draw(overlay).rounded_rectangle([0, 0, x1 - x0, y1 - y0], radius=radius, fill=fill, outline=outline, width=width)
    frame.alpha_composite(overlay, (x0, y0))


def layer() -> tuple[Image.Image, ImageDraw.ImageDraw]:
    image = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    return image, ImageDraw.Draw(image)


@lru_cache(maxsize=384)
def text_tile(text: str, face, fill, pad: tuple[int, int] = (0, 0), bg=None, radius: int = 24, stroke: int = 0, stroke_fill=(0, 0, 0)) -> Image.Image:
    """A cached RGBA tile of text (optionally on a rounded background). Do not draw on it."""

    box = face.getbbox(text, stroke_width=stroke)
    width, height = box[2] - box[0] + pad[0] * 2, box[3] - box[1] + pad[1] * 2
    tile = Image.new("RGBA", (max(width, 1), max(height, 1)), (0, 0, 0, 0))
    draw = ImageDraw.Draw(tile)
    if bg:
        draw.rounded_rectangle([0, 0, width - 1, height - 1], radius=min(radius, height // 2), fill=bg)
    draw.text((pad[0] - box[0], pad[1] - box[1]), text, font=face, fill=fill, stroke_width=stroke, stroke_fill=stroke_fill)
    return tile


def tracked(text: str) -> str:
    """Thin spaces between capitals, for small kicker labels."""

    return " ".join(text.upper())


@lru_cache(maxsize=64)
def card_tile(width: int, height: int, radius: int, fill: tuple, outline: tuple | None = None, shadow: int = 0) -> Image.Image:
    """A rounded card, optionally with a soft drop shadow (light worlds). Cached."""

    pad = shadow * 2
    tile = Image.new("RGBA", (width + pad * 2, height + pad * 2), (0, 0, 0, 0))
    if shadow:
        mask = Image.new("L", tile.size, 0)
        ImageDraw.Draw(mask).rounded_rectangle([pad, pad + shadow // 2, pad + width - 1, pad + height - 1 + shadow // 2], radius=radius, fill=70)
        mask = mask.filter(ImageFilter.GaussianBlur(shadow))
        tile.putalpha(mask)
    ImageDraw.Draw(tile).rounded_rectangle([pad, pad, pad + width - 1, pad + height - 1], radius=radius, fill=fill,
                                           outline=outline, width=2 if outline else 0)
    return tile


def draw_card(frame: Image.Image, world: World, box, radius: int = 44, fill=None, shadow: bool | None = None) -> None:
    x0, y0, x1, y1 = (int(v) for v in box)
    light = not is_dark(world)
    fill = tuple(fill or world.card)
    outline = None if light else world.card_line
    blur = 18 if (light if shadow is None else shadow) else 0
    tile = card_tile(x1 - x0, y1 - y0, radius, fill, outline, blur)
    composite(frame, tile, x0 - blur * 2, y0 - blur * 2)


def is_dark(world: World) -> bool:
    return relative_luminance(world.bg) < 0.2


def number_color(world: World) -> tuple:
    return world.accent if is_dark(world) else world.ink


# ---------------------------------------------------------------- reels --


@dataclass
class Reel:
    """What every shot of one reel shares: format, world, starter and frame-0 copy."""

    fmt: str = ""
    meta: dict = field(default_factory=dict)
    seed: int = 0
    handle: str = ""
    starter: str = "slam"
    headline: str = ""
    series: str = ""
    cover_text: str = ""
    loop: bool = False
    duration: float = 0.0
    interrupts: list = field(default_factory=list)
    shots: list = field(default_factory=list)
    rejections: list = field(default_factory=list)
    cover_mode: bool = False


@dataclass
class Shot:
    spec: dict
    line: TimedLine
    index: int
    assets: dict = field(default_factory=dict)
    reel: Reel | None = None

    @property
    def kind(self) -> str:
        return str(self.spec.get("kind", "statement"))

    @property
    def stage(self) -> str:
        return str(self.spec.get("stage", ""))

    @property
    def world(self) -> World:
        return resolve_world(self.spec, self.reel.meta if self.reel else {})


_DEFAULT_REELS: dict[int, Reel] = {}


def reel_of(shot: Shot) -> Reel:
    if shot.reel is not None:
        return shot.reel
    key = id(shot)
    if key not in _DEFAULT_REELS:
        _DEFAULT_REELS.clear()
        _DEFAULT_REELS[key] = Reel(headline=frame_copy.headline_for("", [shot.spec]), shots=[shot],
                                   starter=default_starter("", shot.spec))
    return _DEFAULT_REELS[key]


KIND_STARTERS = {
    "alert_hook": "counter", "spotlight_intro": "counter", "countdown_intro": "slam", "tier_board": "slam",
    "redline": "strike", "chat": "react", "hack": "slam",
}


def default_starter(fmt: str, spec: dict) -> str:
    if spec.get("starter") in motion.STARTERS:
        return str(spec["starter"])
    return frame_copy.FORMAT_STARTERS.get(fmt) or KIND_STARTERS.get(str(spec.get("kind", "")), "slam")


def choose_starter(fmt: str, spec: dict, variant: dict | None = None) -> str:
    """The frame-0 starter to render. An experiment's variant["frame0_starter"] wins over
    the scene key when the hook can play it (see frame_copy.starters_for); otherwise
    the reel keeps its usual starter, so every value renders."""

    wanted = str((variant or {}).get("frame0_starter") or "")
    if wanted in motion.STARTERS and frame_copy.starter_plays(wanted, str(spec.get("kind", ""))):
        return wanted
    return default_starter(fmt, spec)


def normalize_handle(handle: str) -> str:
    handle = re.sub(r"\s+", "", str(handle or ""))
    if not handle:
        return ""
    return handle if handle.startswith("@") else f"@{handle}"


def is_last(shot: Shot) -> bool:
    reel = reel_of(shot)
    return bool(reel.shots) and shot.index == len(reel.shots) - 1 and shot.index > 0


def is_close(shot: Shot) -> bool:
    """The closing line: it carries the send line, shown as a banner on the payoff."""

    if not is_last(shot):
        return False
    return (frame_copy.line_role(shot.spec) == "close" or shot.kind == "cta" or shot.stage == "cta"
            or (shot.kind == "tier_board" and bool(shot.spec.get("final"))))


def has_hook(shot: Shot) -> bool:
    return shot.index == 0 and shot.kind in HOOKS and bool(reel_of(shot).headline)


NO_CAPTION_STAGES = {"weak", "strong", "question", "bad", "good", "edit"}


def wants_captions(shot: Shot) -> bool:
    if shot.spec.get("captions") is False:
        return False  # the scene shows its own words (a code card, a quote)
    if has_hook(shot) or str(shot.spec.get("headline") or "").strip() and shot.index > 0:
        return False  # the headline is on screen; never the same words twice
    if is_close(shot):
        return False  # the send banner carries this line
    if shot.kind in {"redline", "chat", "hack"} and shot.stage in NO_CAPTION_STAGES:
        return False
    return True


FREE_TOP = 300  # under the handle


def block_top(shot: Shot, height: float, top: float = FREE_TOP) -> float:
    """Top y that centres a block of content in the frame's free band: under the handle,
    above the word captions or the send banner, and clear of Instagram's bottom overlay."""

    bottom = 1230.0 if is_close(shot) else (1320.0 if wants_captions(shot) else 1430.0)
    return max(top, min((top + bottom - height) / 2, bottom - height))


# ---------------------------------------------------------------- icons ---


def icon_pin(draw, x, y, size, color, hole=(20, 18, 40)) -> None:
    r = size * 0.32
    draw.ellipse([x - r, y - r - size * 0.12, x + r, y + r - size * 0.12], fill=color)
    draw.polygon([(x - r * 0.8, y), (x + r * 0.8, y), (x, y + size * 0.45)], fill=color)
    draw.ellipse([x - r * 0.4, y - r * 0.4 - size * 0.12, x + r * 0.4, y + r * 0.4 - size * 0.12], fill=hole)


def icon_check(draw, x, y, size, color, bg) -> None:
    draw.ellipse([x - size / 2, y - size / 2, x + size / 2, y + size / 2], fill=bg)
    draw.line([(x - size * 0.22, y), (x - size * 0.05, y + size * 0.18), (x + size * 0.25, y - size * 0.2)], fill=color, width=max(4, size // 9))


def icon_cross(draw, x, y, size, color, bg) -> None:
    draw.ellipse([x - size / 2, y - size / 2, x + size / 2, y + size / 2], fill=bg)
    d = size * 0.2
    draw.line([(x - d, y - d), (x + d, y + d)], fill=color, width=max(4, size // 9))
    draw.line([(x - d, y + d), (x + d, y - d)], fill=color, width=max(4, size // 9))


def icon_plane(draw, x, y, size, color) -> None:
    draw.polygon([(x - size / 2, y), (x + size / 2, y - size / 2), (x + size * 0.1, y + size / 2), (x - size * 0.05, y + size * 0.1)], fill=color)


def icon_bulb(draw, x, y, size, color) -> None:
    draw.ellipse([x - size * 0.35, y - size * 0.45, x + size * 0.35, y + size * 0.25], fill=color)
    draw.rectangle([x - size * 0.16, y + size * 0.2, x + size * 0.16, y + size * 0.42], fill=color)


def icon_calendar(draw, x, y, size, color) -> None:
    draw.rounded_rectangle([x - size * 0.4, y - size * 0.32, x + size * 0.4, y + size * 0.4], radius=6, outline=color, width=6)
    draw.rectangle([x - size * 0.4, y - size * 0.32, x + size * 0.4, y - size * 0.1], fill=color)


def icon_cap(draw, x, y, size, color) -> None:
    draw.polygon([(x - size * 0.5, y - size * 0.05), (x, y - size * 0.3), (x + size * 0.5, y - size * 0.05), (x, y + size * 0.2)], fill=color)
    draw.rectangle([x - size * 0.25, y + size * 0.02, x + size * 0.25, y + size * 0.3], fill=color)


def icon_cash(draw, x, y, size, color) -> None:
    draw.rounded_rectangle([x - size * 0.45, y - size * 0.28, x + size * 0.45, y + size * 0.28], radius=8, outline=color, width=6)
    draw.ellipse([x - size * 0.13, y - size * 0.13, x + size * 0.13, y + size * 0.13], outline=color, width=5)


def icon_person(draw, x, y, size, color, bg) -> None:
    draw.ellipse([x - size / 2, y - size / 2, x + size / 2, y + size / 2], fill=bg)
    draw.ellipse([x - size * 0.17, y - size * 0.3, x + size * 0.17, y + size * 0.04], fill=color)
    draw.chord([x - size * 0.32, y + size * 0.08, x + size * 0.32, y + size * 0.62], 180, 360, fill=color)


# -------------------------------------------------------------- captions --


def caption_chunks(words: list[TimedWord], max_words: int = 3, max_chars: int = 18) -> list[list[int]]:
    chunks, current, length = [], [], 0
    for index, word in enumerate(words):
        if current and (len(current) >= max_words or length + len(word.text) > max_chars):
            chunks.append(current)
            current, length = [], 0
        current.append(index)
        length += len(word.text) + 1
        if word.text.endswith((".", "?", "!", ":")) and current:
            chunks.append(current)
            current, length = [], 0
    if current:
        chunks.append(current)
    return chunks


def draw_captions(frame: Image.Image, shot: Shot, t: float) -> None:
    words = shot.line.words
    if not words:
        return
    chunks = shot.assets.setdefault("chunks", caption_chunks(words))
    current = None
    for chunk in chunks:
        if words[chunk[0]].start - 0.05 <= t:
            current = chunk
    if current is None:
        current = chunks[0]
    if t > shot.line.speech_end + 0.25:
        return
    world = shot.world
    style = world.caption or {}
    weight = int(style.get("weight", 900))
    stroke = int(style.get("stroke", 9))
    box_fill = style.get("box")
    base = CAPTION_SIZE[0]
    cap = lambda size: face(style.get("family", "montserrat"), size, weight)  # noqa: E731
    face_ = cap(base)
    texts = [words[i].text for i in current]
    space = face_.getlength(" ")
    widths = [face_.getlength(text) for text in texts]
    total = sum(widths) + space * (len(texts) - 1)
    scale = min(1.0, (840 if box_fill else 900) / max(total, 1))
    if scale < 1:
        face_ = cap(int(base * scale))
        widths = [face_.getlength(text) for text in texts]
        space = face_.getlength(" ")
        total = sum(widths) + space * (len(texts) - 1)
    draw = ImageDraw.Draw(frame)
    x = CX - total / 2
    appear = progress(t, words[current[0]].start - 0.05, 0.12)
    y = CAPTION_Y + (1 - ease_out(appear)) * 18
    ascent, descent = face_.getmetrics()
    spoken = [i for i in current if words[i].start <= t]
    active_index = max(spoken) if spoken else None
    fill = tuple(style.get("fill", WHITE))
    active = tuple(style.get("active", YELLOW))
    if box_fill:
        pad_x, pad_y = 26, 14
        box = [x - pad_x, y - pad_y + ascent * 0.12, x + total + pad_x, y + ascent + descent * 0.35 + pad_y]
        translucent(frame, box, tuple(box_fill) + (255,), radius=22)
        draw = ImageDraw.Draw(frame)
    # Captions ride above the camera (drawn after punch-ins and shakes), so the box is in frame space.
    note("caption", (x, y, x + total, y + ascent + descent), text=" ".join(texts), size=face_.size, zoomed=False)
    for index, text, width in zip(current, texts, widths):
        color = fill
        if index == active_index:
            if box_fill and world.name == "phone":
                draw.rounded_rectangle([x - 8, y + ascent * 0.14, x + width + 8, y + ascent + descent * 0.3], radius=14, fill=world.brand)
                color = (255, 255, 255)
            elif box_fill:
                draw.rectangle([x, y + ascent + descent * 0.05, x + width, y + ascent + descent * 0.05 + 7], fill=world.alert)
            else:
                color = active
        draw.text((x, y), text, font=face_, fill=color, stroke_width=stroke, stroke_fill=tuple(style.get("stroke_fill", (0, 0, 0))))
        x += width + space


# ----------------------------------------------------------- page assets --


def page_assets(capture, url: str) -> dict:
    """A captured posting with browser chrome, plus a blurred backdrop version."""

    from app.media.reel_renderer import BROWSER_HEADER, _with_browser_chrome

    raw = Image.open(capture.image_path).convert("RGB")
    page = _with_browser_chrome(raw, capture.url or url)
    shift = lambda box: (box[0], box[1] + BROWSER_HEADER, box[2], box[3]) if box else None  # noqa: E731
    title = shift(capture.title)
    pay = shift(capture.pay)
    rects = [shift(box) for box in capture.pay_rects] if capture.pay_rects else ([pay] if pay else [])
    top = page.crop((0, 0, W, min(page.height, H))).resize((W // 4, min(page.height, H) // 4))
    blurred = top.filter(ImageFilter.GaussianBlur(10)).resize((W, min(page.height, H)))
    if blurred.height < H:
        canvas = Image.new("RGB", (W, H), (12, 9, 26))
        canvas.paste(blurred, (0, 0))
        blurred = canvas
    dark = Image.blend(blurred, Image.new("RGB", blurred.size, (16, 10, 38)), 0.88).convert("RGBA")
    return {"page": page, "title": title, "pay": pay, "rects": rects, "backdrop": dark}


# --------------------------------------------------------------- headline --


def _split_lines(words: list[str], face_, max_width: float, lines: int) -> list[str] | None:
    """The most balanced split of words into `lines` lines (1 or 2) that fits."""

    def ok(line: str) -> bool:
        return len(line) <= frame_qa.HEADLINE_CHARS and face_.getlength(line) <= max_width

    if lines == 1:
        line = " ".join(words)
        return [line] if ok(line) else None
    best, best_width = None, None
    for cut in range(1, len(words)):
        first, second = " ".join(words[:cut]), " ".join(words[cut:])
        if ok(first) and ok(second):
            widest = max(face_.getlength(first), face_.getlength(second))
            if best_width is None or widest < best_width:
                best, best_width = [first, second], widest
    return best


KEY_WORDS = {"never", "stop", "cut", "don't", "rejected", "wrong", "this", "instead", "answer"}


def _key_word(words: list[str]) -> int:
    for index, word in enumerate(words):
        if re.sub(r"[^a-z']", "", word.lower()) in KEY_WORDS - {"this", "answer"}:
            return index
    for index, word in enumerate(words):
        if re.sub(r"[^a-z']", "", word.lower()) in {"this", "answer"}:
            return index
    return len(words) - 1


@lru_cache(maxsize=96)
def headline_art(world_name: str, text: str, starter: str, cover: bool = False):
    """Render a headline once: (tile, ink box in tile, size, lines, colours, pad)."""

    world = get_world(world_name)
    text = " ".join(str(text).split())
    text = text.upper() if world.upper else text
    words = text.split()
    slam = starter == "slam"
    # A slam headline is set narrower so the slam has room to grow; when that would
    # force it under the minimum size it widens step by step (and slams less).
    widths = (640, 730, 780) if world.align == "left" else (630, 700, 750)
    low, high = frame_qa.HEADLINE_SIZE
    start = min(high, world.headline_size)
    best = None
    for max_width in (widths if slam else widths[-1:]):
        for count in (1, 2):
            for size in range(start, low - 1, -2):
                face_ = world.font("display", size)
                lines = _split_lines(words, face_, max_width, count)
                if lines:
                    if best is None or size > best[0]:
                        best = (size, lines)
                    break
        if best is not None:
            break
    if best is None:
        fit = frame_qa.fit_text(text, lambda s: world.font("display", s), max_width, start=low, minimum=low,
                                lines=2, max_lines=2, max_chars=frame_qa.HEADLINE_CHARS)
        best = (low, fit.lines)
    size, lines = best
    face_ = world.font("display", size)
    pitch = size * (0.98 if world.upper else 1.06)
    pad = int(size * 0.35)
    tile_w = int(max(face_.getlength(line) for line in lines) + pad * 2)
    tile_h = int(pitch * (len(lines) - 1) + size * 1.3 + pad * 2)
    tile = Image.new("RGBA", (tile_w, tile_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(tile)
    colors = {world.ink}
    key = _key_word(words) if world.highlight else -1
    word_index = 0
    for row, line in enumerate(lines):
        baseline = pad + size + row * pitch
        width = face_.getlength(line)
        x = (tile_w - width) / 2 if world.align == "center" else pad
        for token in line.split(" "):
            token_w = face_.getlength(token)
            if word_index == key:
                draw.rounded_rectangle([x - size * 0.08, baseline - size * 0.52, x + token_w + size * 0.08, baseline + size * 0.12],
                                       radius=int(size * 0.08), fill=world.highlight)
            color = world.ink
            if world.upper and re.search(r"[\d$#]", token):
                color = world.accent
            colors.add(color)
            draw.text((x, baseline), token, font=face_, fill=color, anchor="ls",
                      stroke_width=world.headline_stroke, stroke_fill=(0, 0, 0))
            x += token_w + face_.getlength(" ")
            word_index += 1
    ink = tile.getbbox() or (0, 0, tile_w, tile_h)
    return tile, ink, size, lines, sorted(colors), pad


def headline_text(shot: Shot) -> str:
    reel = reel_of(shot)
    if reel.cover_mode:
        return reel.cover_text or reel.headline
    if shot.index == 0:
        return reel.headline
    return frame_copy.clean_headline(shot.spec.get("headline", ""))


SLAM_GAP = 28  # px a slammed headline always keeps above the proof object under it


def _headline_layout(shot: Shot):
    """The headline art and its settled position: (tile, ink, size, lines, colors, ox, oy, starter, text)."""

    reel = reel_of(shot)
    world = shot.world
    text = headline_text(shot)
    if not text:
        return None
    starter = reel.starter if (shot.index == 0 and not reel.cover_mode) else ""
    tile, ink, size, lines, colors, _pad = headline_art(world.name, text, starter, reel.cover_mode)
    top = COVER_TOP if reel.cover_mode else HEAD_TOP
    ox = CX - tile.width / 2 if world.align == "center" else HEAD_LEFT - ink[0]
    oy = top - ink[1]
    return tile, ink, size, lines, colors, ox, oy, starter, text


def headline_bottom(shot: Shot) -> float:
    """Where the settled headline ends (HEAD_TOP when there is none); lay the proof out from this."""

    layout = _headline_layout(shot)
    if layout is None:
        return HEAD_TOP
    _tile, ink, _size, _lines, _colors, _ox, oy, _starter, _text = layout
    return oy + ink[3]


def slam_room(width: float, height: float, floor: float) -> float:
    """How much of the slam (0..1) fits: at its peak the scaled, tilted headline must stay
    inside the safe zone and above `floor` (the proof object's top minus SLAM_GAP)."""

    span_w = SAFE_BASE[2] - SAFE_BASE[0]
    span_h = floor - SAFE_BASE[1]
    for step in range(10, -1, -1):
        k = step / 10
        scale = 1.0 + (motion.SLAM_SCALE - 1.0) * k
        theta = math.radians(motion.SLAM_TILT * k)
        cos, sin = math.cos(theta), abs(math.sin(theta))
        if scale * (width * cos + height * sin) <= span_w and scale * (width * sin + height * cos) <= span_h:
            return k
    return 0.0


def draw_headline(frame: Image.Image, shot: Shot, u: float, floor: float | None = None) -> float:
    """Draw the tension headline (with the slam starter on frame 0). Returns its settled
    bottom y, so whatever is laid out under it stays still while it slams. `floor` is
    the lowest y the slam may reach (default: SLAM_GAP above the hook card)."""

    layout = _headline_layout(shot)
    if layout is None:
        return HEAD_TOP
    tile, ink, size, lines, colors, ox, oy, starter, text = layout
    settled = (ox + ink[0], oy + ink[1], ox + ink[2], oy + ink[3])
    state = motion.slam(u) if starter == "slam" else motion.SlamState(1.0, 0.0, 0.0)
    if abs(state.scale - 1.0) > 1e-3 or abs(state.tilt) > 1e-3:
        floor = HOOK_CARD[1] - SLAM_GAP if floor is None else floor
        k = slam_room(ink[2] - ink[0], ink[3] - ink[1], max(floor, settled[3]))
        scale, tilt = 1.0 + (state.scale - 1.0) * k, state.tilt * k
        scaled = tile.resize((max(1, int(tile.width * scale)), max(1, int(tile.height * scale))), Image.BICUBIC)
        rotated = scaled.rotate(tilt, resample=Image.BICUBIC, expand=True)
        pivot_tile = ((ink[0] + ink[2]) / 2, ink[1])
        theta = math.radians(tilt)
        dx = pivot_tile[0] * scale - scaled.width / 2
        dy = pivot_tile[1] * scale - scaled.height / 2
        px = rotated.width / 2 + math.cos(theta) * dx + math.sin(theta) * dy
        py = rotated.height / 2 - math.sin(theta) * dx + math.cos(theta) * dy
        x, y = ox + pivot_tile[0] - px, oy + pivot_tile[1] - py
        bbox = rotated.getbbox() or (0, 0, rotated.width, rotated.height)
        # Inside the safe zone even at the 1.10 punch-in, and clear of the proof below.
        x += max(0.0, SAFE_BASE[0] - (x + bbox[0])) - max(0.0, (x + bbox[2]) - SAFE_BASE[2])
        y -= max(0.0, (y + bbox[3]) - max(floor, settled[3]))
        y += max(0.0, SAFE_BASE[1] - (y + bbox[1]))
        composite(frame, rotated, x, y)
        box = (x + bbox[0], y + bbox[1], x + bbox[2], y + bbox[3])
    else:
        composite(frame, tile, ox, oy)
        box = settled
    note("headline", box, text=text, size=size, lines=lines, colors=colors)
    return settled[3]


def draw_series_badge(frame: Image.Image, world: World) -> None:
    reel = reel_of(frame_owner[0]) if frame_owner else None
    series = reel.series if reel else ""
    if not series:
        return
    fill = world.brand if world.name != "paper" else world.ink
    tile = badge_tile(series, world.font("text", 46, 800), fill, world.on_brand if world.name != "paper" else world.bg)
    if world.align == "center":
        composite(frame, tile, CX - tile.width / 2, COVER_TOP - tile.height - 34)
    else:
        composite(frame, tile, HEAD_LEFT, COVER_TOP - tile.height - 34)


frame_owner: list[Shot] = []


def draw_label(frame: Image.Image, world: World, text: str, center: tuple[float, float], u: float, fill=None, ink=None) -> None:
    """A pill label (STILL OPEN, 5 INTERNSHIPS...). Never before 1 s, never on covers."""

    if u < LABEL_AT or (frame_owner and reel_of(frame_owner[0]).cover_mode):
        return
    pop = back_out(progress(u, LABEL_AT, 0.25))
    fill = tuple(fill or world.brand)
    ink = tuple(ink or world.on_brand)
    tile = text_tile(text, world.font("text", 40, 800), ink, pad=(32, 18), bg=fill, radius=40)
    paste_scaled(frame, tile, center, 0.6 + 0.4 * pop)
    note("label", (center[0] - tile.width / 2, center[1] - tile.height / 2, center[0] + tile.width / 2, center[1] + tile.height / 2), text=text)


# ------------------------------------------------------------- money/counter --


@lru_cache(maxsize=192)
def money_tile(world_name: str, text: str, size: int, color: tuple, unit_color: tuple) -> Image.Image:
    """'$61.90/hr' with fixed-width digit cells (so a rolling counter never jitters)
    and the unit set small on the same baseline."""

    world = get_world(world_name)
    pre, number, post = motion.split_money(text)
    if world.upper:
        post = post.upper()
    big = world.font("number", size)
    small = world.font("number", max(int(size * 0.44), 12))
    lead = re.match(r"^[^/\s]*", post).group(0) if post else ""  # "K" in "K/yr", "+" in "+/hr"
    unit = post[len(lead):]
    cell = max(big.getlength(d) for d in "0123456789")
    parts: list[tuple[str, object, tuple, float]] = []
    if pre:
        parts.append((pre, big, color, big.getlength(pre)))
    for char in number:
        parts.append((char, big, color, cell if char.isdigit() else big.getlength(char)))
    if lead:
        parts.append((lead, big, color, big.getlength(lead)))
    if unit:
        parts.append((unit, small, unit_color, small.getlength(unit) + size * 0.04))
    if not number:
        parts = [(text, big, color, big.getlength(text))]
    width = int(sum(p[3] for p in parts) + size * 0.2)
    height = int(size * 1.25)
    tile = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(tile)
    x, baseline = size * 0.1, size * 1.02
    for index, (chars, face_, fill, advance) in enumerate(parts):
        if face_ is small and index > 0:
            x += size * 0.04
            advance -= size * 0.04
        offset = (advance - face_.getlength(chars)) / 2 if (len(chars) == 1 and chars.isdigit()) else 0
        draw.text((x + offset, baseline), chars, font=face_, fill=fill, anchor="ls")
        x += advance
    return tile.crop(tile.getbbox() or (0, 0, width, height))


def money_size(world: World, text: str, max_width: float, start: int = 210, minimum: int = 110) -> int:
    size = start
    while size > minimum and money_tile(world.name, text, size, (0, 0, 0), (0, 0, 0)).width > max_width:
        size -= 8
    return size


def rolled(text: str, k: float) -> str:
    pre, number, post = motion.split_money(text)
    if not number:
        return text
    return f"{pre}{motion.rolled_number(number, k)}{post}"


# ------------------------------------------------------------------ hooks --


def _hook_u(shot: Shot, u: float) -> float:
    """Shot time for the hook; covers and payoffs show the settled composition."""

    return 9.0 if reel_of(shot).cover_mode else u


def _logo_or_wordmark(frame, shot: Shot, world: World, center_y: float, show_name: bool, max_width: int = 600) -> float:
    """A real logo, or (when the name is not already in the headline) a bold wordmark.
    Returns the height used."""

    logo = shot.assets.get("logo")
    if logo is not None:
        paste_scaled(frame, logo, (CX, center_y), 112 / max(logo.width, 1))
        return 124
    if show_name:
        name = str(shot.spec.get("company", ""))
        face_, line = fit_face(world, "text", name, max_width, 64, 36, 900)
        tile = text_tile(line, face_, world.card_ink)
        composite(frame, tile, CX - tile.width / 2, center_y - tile.height / 2)
        note("text", (CX - tile.width / 2, center_y - tile.height / 2, CX + tile.width / 2, center_y + tile.height / 2), text=line)
        return tile.height + 24
    return 0


def _counter(frame, shot: Shot, world: World, pay: str, center_y: float, u: float, counting: bool) -> None:
    color = world.accent if is_dark(world) else world.card_ink
    size = money_size(world, pay, 660, 210)
    shown = rolled(pay, motion.counter_fraction(u)) if counting else pay
    tile = money_tile(world.name, shown, size, color, world.card_sub)
    x, y = CX - tile.width / 2, center_y - tile.height / 2
    composite(frame, tile, x, y)
    note("text", (x, y, x + tile.width, y + tile.height), text=shown, size=size, colors=[color])


def hook_pay_card(frame, shot: Shot, u: float, *, pay: str, kicker: str, show_name: bool, label: str, sub: str) -> None:
    """Shared counter composition: headline, a card with the logo or wordmark, a
    kicker and the pay rolling up from $00."""

    world = shot.world
    reel = reel_of(shot)
    hu = _hook_u(shot, u)
    draw_headline(frame, shot, u)
    x0, y0, x1, y1 = HOOK_CARD
    draw_card(frame, world, HOOK_CARD, radius=48)
    note("proof", HOOK_CARD, is_text=False)
    used = _logo_or_wordmark(frame, shot, world, y0 + 96, show_name)
    kicker_face = world.font("text", 38, 800)
    kicker_tile = text_tile(tracked(kicker), kicker_face, world.card_sub)
    ky = y0 + 60 + used + (10 if used else 40)
    composite(frame, kicker_tile, CX - kicker_tile.width / 2, ky)
    note("text", (CX - kicker_tile.width / 2, ky, CX + kicker_tile.width / 2, ky + kicker_tile.height), text=kicker)
    bottom_space = y1 - 86 if sub else y1 - 40
    center = (ky + kicker_tile.height + bottom_space) / 2 + 6
    counting = reel.starter == "counter" and shot.index == 0
    _counter(frame, shot, world, pay, center, hu, counting)
    if sub and hu >= LABEL_AT and not reel.cover_mode:
        k = ease_out(progress(hu, LABEL_AT, 0.3))
        face_, line = fit_face(world, "text", sub, 640, 38, 28, 600)
        tile = text_tile(line, face_, world.card_sub)
        composite(frame, tile, CX - tile.width / 2, y1 - 70 + (1 - k) * 12)
    if label:
        draw_label(frame, world, label, (CX, y1 + 4), hu, fill=world.alert, ink=(255, 255, 255))


def scene_alert_hook(frame: Image.Image, shot: Shot, u: float) -> None:
    spec = shot.spec
    reel = reel_of(shot)
    company = str(spec.get("company", ""))
    in_headline = company.lower() in headline_text(shot).lower() if company else True
    role = frame_copy.job_role(spec)
    sub = " · ".join(x for x in [role[:1].upper() + role[1:], str(spec.get("location", ""))] if x)
    badge = str(spec.get("badge") or "STILL OPEN")
    hook_pay_card(frame, shot, u, pay=str(spec.get("pay", "")), kicker="up to", show_name=not in_headline,
                  label=badge, sub=sub)


def scene_spotlight_intro(frame: Image.Image, shot: Shot, u: float) -> None:
    spec = shot.spec
    reel = reel_of(shot)
    items = [s.spec for s in reel.shots[1:] if s.kind == "countdown_item"]
    noun = str(spec.get("noun", "roles"))
    n = spec.get("n", len(items))
    company = str(spec.get("company", ""))
    in_headline = company.lower() in headline_text(shot).lower() if company else True
    if items and items[0].get("pay"):
        first = items[0]
        mixed = noun not in {"internships", "new grad roles"}
        kicker = f"{frame_copy.job_role(first)} · up to" if mixed else "up to"
        hook_pay_card(frame, shot, u, pay=str(first["pay"]), kicker=kicker, show_name=not in_headline,
                      label=f"{n} {noun} open".upper(), sub="")
        return
    hook_pay_card(frame, shot, u, pay=str(n), kicker=f"{noun} open", show_name=True, label="", sub="")


def _countdown_rows(shot: Shot) -> list[tuple[int, float]]:
    """(rank, share of the top pay) for each item, from the reel's own item scenes."""

    reel = reel_of(shot)
    rows = []
    for other in reel.shots:
        spec = other.spec
        if other.kind == "countdown_item" and not spec.get("label"):
            try:
                share = float(spec.get("top_pay_value") or 0) / max(float(spec.get("max_pay") or 1), 1e-6)
            except (TypeError, ValueError):
                share = 0.0
            rows.append((int(spec.get("rank", 0) or 0), clamp(share, 0.05, 1.0)))
    return sorted(rows, key=lambda r: -r[0])


def scene_countdown_intro(frame: Image.Image, shot: Shot, u: float) -> None:
    spec = shot.spec
    world = shot.world
    hu = _hook_u(shot, u)
    draw_headline(frame, shot, u)
    draw_card(frame, world, HOOK_CARD, radius=48)
    note("proof", HOOK_CARD, is_text=False)
    n = int(spec.get("n", 5) or 5)
    rows = _countdown_rows(shot) or [(rank, 1.0 - 0.1 * (rank - 1)) for rank in range(n, 0, -1)]
    known = bool(_countdown_rows(shot))
    x0, y0, x1, y1 = HOOK_CARD
    pitch = min(92, (y1 - y0 - 60) / max(len(rows), 1))
    rank_face = world.font("number", 64)
    q_face = world.font("number", 48)
    draw = ImageDraw.Draw(frame)
    for index, (rank, share) in enumerate(rows):
        cy = y0 + 30 + pitch * index + pitch / 2
        top_row = rank == 1
        rank_color = world.accent if top_row else world.card_sub
        label = f"#{rank}"
        draw.text((x0 + 44, cy), label, font=rank_face, fill=rank_color, anchor="lm")
        tile_x = x0 + 170
        draw.rounded_rectangle([tile_x, cy - 32, tile_x + 64, cy + 32], radius=16, fill=world.card_line)
        draw.text((tile_x + 32, cy + 2), "?", font=q_face, fill=world.card_ink, anchor="mm")
        grow = 0.84 + 0.16 * ease_out(progress(hu, 0.05 * index, 0.45))
        bar_x0, bar_x1 = tile_x + 92, x1 - 44
        length = (bar_x1 - bar_x0) * (share if known else 0.0) * grow
        draw.rounded_rectangle([bar_x0, cy - 13, bar_x1, cy + 13], radius=13, fill=world.card_line)
        if length > 26:
            draw.rounded_rectangle([bar_x0, cy - 13, bar_x0 + length, cy + 13], radius=13, fill=world.accent if top_row else world.sub)
    note("text", (x0 + 44, y0 + 30, x0 + 150, y0 + 30 + pitch * len(rows)), text="ranks")
    level = str(spec.get("level", "roles"))
    draw_label(frame, world, f"{n} {level} still hiring".upper(), (CX, y1 + 4), hu, fill=world.alert, ink=(255, 255, 255))


TIER_COLORS = {"S": (255, 127, 127), "A": (255, 191, 127), "B": (255, 223, 127), "C": (191, 255, 127)}


def _tier_hook(frame: Image.Image, shot: Shot, u: float) -> None:
    world = shot.world
    hu = _hook_u(shot, u)
    draw_headline(frame, shot, u)
    draw_card(frame, world, HOOK_CARD, radius=48)
    note("proof", HOOK_CARD, is_text=False)
    rows = shot.spec.get("rows", [])[:4]
    x0, y0, x1, y1 = HOOK_CARD
    pitch = (y1 - y0 - 56) / max(len(rows), 1)
    size = int(min(104, pitch - 14))
    letter_face = world.font("number", int(size * 0.62))
    q_face = world.font("number", int(size * 0.5))
    draw = ImageDraw.Draw(frame)
    for index, row in enumerate(rows):
        top = y0 + 28 + index * pitch + (pitch - size) / 2
        tier = str(row.get("tier", "?"))
        draw.rounded_rectangle([x0 + 40, top, x0 + 40 + size, top + size], radius=18, fill=TIER_COLORS.get(tier, (200, 200, 200)))
        draw.text((x0 + 40 + size / 2, top + size / 2 + 2), tier, font=letter_face, fill=INK, anchor="mm")
        count = min(len(row.get("members", [])), 3)
        for slot in range(count):
            pop = back_out(progress(hu, 0.04 * (index * 4 + slot), 0.3))
            sx = x0 + 40 + size + 32 + slot * (size + 24)
            grow = (0.82 + 0.18 * pop)
            inset = size * (1 - grow) / 2
            draw.rounded_rectangle([sx + inset, top + inset, sx + size - inset, top + size - inset], radius=18, fill=world.card_line)
            draw.text((sx + size / 2, top + size / 2 + 2), "?", font=q_face, fill=world.card_ink, anchor="mm")
    note("text", (x0 + 40, y0 + 28, x0 + 40 + size, y1 - 28), text="tiers")
    draw_label(frame, world, "INTERN PAY · HIRING NOW", (CX, y1 + 4), hu, fill=world.alert, ink=(255, 255, 255))


# ---------------------------------------------------------------- scenes --


def scene_proof(frame: Image.Image, shot: Shot, u: float) -> None:
    page = shot.assets.get("page")
    if page is None:
        _proof_card(frame, shot, u)
        return
    world = shot.world
    title, pay, rects = shot.assets.get("title"), shot.assets.get("pay"), shot.assets.get("rects") or []
    start_y = max((title[1] - 380) if title else 0, 0)
    target_y = (pay[1] - 760) if pay else start_y + 900
    max_y = max(page.height - H, 0)
    start_y, target_y = min(start_y, max_y), clamp(target_y, 0, max_y)
    move = ease_in_out(progress(u, 0.35, 0.8))
    y = int(start_y + (target_y - start_y) * move)
    zoom = 1.0 + 0.035 * clamp(u / 3)
    view = page.crop((0, y, W, y + int(H / zoom))).resize((W, H)).convert("RGBA")
    if pay and u >= 1.15:
        sweep = ease_out(progress(u, 1.15, 0.35))
        total = sum(box[2] for box in rects) or 1
        done = 0.0
        for px, py, pw, ph in rects:
            share = clamp((sweep * total - done) / max(pw, 1))
            done += pw
            if share <= 0:
                continue
            left, top = (px - 8) * zoom, (py - y - 4) * zoom
            box = [int(max(left, 0)), int(max(top, 0)), int(min(left + (pw + 16) * zoom * share, W)), int(min(top + (ph + 8) * zoom, H))]
            if box[2] > box[0] and box[3] > box[1]:
                region = view.crop(box).convert("RGB")
                view.paste(ImageChops.multiply(region, Image.new("RGB", region.size, (255, 222, 70))).convert("RGBA"), box[:2])
    frame.alpha_composite(view)
    band, draw = layer()
    draw.rectangle([0, 0, W, 200], fill=tuple(world.bg) + (215,))
    frame.alpha_composite(band)
    chip = text_tile("THE REAL POSTING", world.font("text", 36, 900), world.on_accent, pad=(28, 16), bg=world.accent, radius=40)
    paste_scaled(frame, chip, (CX, 300), back_out(progress(u, 0, 0.3)))


def _proof_card(frame: Image.Image, shot: Shot, u: float) -> None:
    spec = shot.spec
    world = shot.world
    top = 380
    box = (MARGIN, top, W - MARGIN - 40, top + 760)
    draw_card(frame, world, box, radius=40, fill=PAPER_SHEET, shadow=True)
    draw = ImageDraw.Draw(frame)
    x = MARGIN + 54
    kicker = text_tile(tracked("from the posting"), world.font("text", 28, 800), (110, 110, 125))
    composite(frame, kicker, x, top + 52)
    face_, line = fit_face(world, "text", str(spec.get("company", "")), 780, 68, 44, 900)
    draw.text((x, top + 104), line, font=face_, fill=INK)
    y = top + 200
    body = world.font("text", 44, 700)
    for row in wrap(str(spec.get("title", "")), body, 780)[:3]:
        draw.text((x, y), row, font=body, fill=(60, 60, 78))
        y += 58
    draw.text((x, y + 16), str(spec.get("location", "")), font=world.font("text", 38, 600), fill=(105, 105, 120))
    pay = str(spec.get("pay_range") or spec.get("pay", ""))
    pay_face = world.font("text", 72, 900)
    sweep = ease_out(progress(u, 0.6, 0.35))
    pay_y = y + 120
    width = pay_face.getlength(pay)
    draw.rectangle([x - 10, pay_y - 4, x + 10 + width * sweep, pay_y + 92], fill=(255, 226, 80))
    draw.text((x, pay_y), pay, font=pay_face, fill=INK)


def scene_market(frame: Image.Image, shot: Shot, u: float) -> None:
    spec = shot.spec
    world = shot.world
    draw = ImageDraw.Draw(frame)
    title = "How it compares"
    title_face = world.font("display", 96 if world.upper else 76)
    draw_center(draw, 300, title.upper() if world.upper else title, title_face, world.ink)
    pool = "intern roles" if spec.get("level") == "intern" else "new grad roles"
    draw_center(draw, 430, f"vs. {spec.get('count', 0)} {pool} I track", world.font("text", 42, 600), world.sub)
    median = float(spec.get("median") or 0)
    pct = float(spec.get("pct") or 0)
    value = median * (1 + pct / 100)
    unit = "/hr" if spec.get("level") == "intern" else "/yr"

    def money(v: float) -> str:
        return f"${v / 1000:.0f}K{unit}" if unit == "/yr" else f"${v:.0f}{unit}"

    biggest = max(value, median, 1)
    rows = [("This role", value, number_color(world), spec.get("pay_range") or money(value)), ("Median", median, world.sub, money(median))]
    grow = ease_out(progress(u, 0.1, 0.7))
    for index, (label, amount, color, text) in enumerate(rows):
        y = 560 + index * 230
        draw.text((MARGIN + 32, y), label, font=world.font("text", 46, 800), fill=world.ink)
        value_face = world.font("text", 46, 900)
        draw.text((W - MARGIN - 72 - value_face.getlength(text), y), text, font=value_face, fill=color)
        track = [MARGIN + 32, y + 76, W - MARGIN - 72, y + 150]
        draw.rounded_rectangle(track, radius=37, fill=world.card if is_dark(world) else world.card_line)
        length = (track[2] - track[0]) * (amount / biggest) * grow
        draw.rounded_rectangle([track[0], track[1], track[0] + max(length, 40), track[3]], radius=37, fill=color)
    badge = f"{'+' if pct >= 0 else '−'}{abs(round(pct))}%"
    good = world.good if pct >= 0 else (251, 146, 60)
    tile = text_tile(badge, world.font("number", 190), good)
    paste_scaled(frame, tile, (CX, 1130), back_out(progress(u, 0.65, 0.35)))


def scene_facts(frame: Image.Image, shot: Shot, u: float) -> None:
    spec = shot.spec
    world = shot.world
    rows = []
    if spec.get("who"):
        rows.append((icon_cap, str(spec["who"]).capitalize()))
    if spec.get("location"):
        rows.append((icon_pin, spec["location"]))
    days = spec.get("posted_days")
    if days is not None:
        rows.append((icon_calendar, "Posted today" if days == 0 else f"Posted {days} day{'s' if days != 1 else ''} ago"))
    if spec.get("pay_range") or spec.get("pay"):
        rows.append((icon_cash, spec.get("pay_range") or spec.get("pay")))
    draw = ImageDraw.Draw(frame)
    face_, line = fit_face(world, "display", str(spec.get("company", "")), 860, 104 if world.upper else 84, 52)
    line = line.upper() if world.upper else line
    draw_center(draw, 300, line, face_, world.ink)
    role = frame_copy.job_role(spec)
    draw_below(draw, ink_bottom(300, line, face_), role[:1].upper() + role[1:], world.font("text", 46, 700), world.sub, gap=22)
    for index, (icon, text) in enumerate(rows):
        appear = back_out(progress(u, 0.1 + index * 0.28, 0.3))
        if appear <= 0.01:
            continue
        tile = _fact_tile(world.name, icon.__name__, str(text))
        paste_scaled(frame, tile, (CX, 600 + index * 176), 0.85 + 0.15 * appear, alpha=clamp(appear))


@lru_cache(maxsize=64)
def _fact_tile(world_name: str, icon_name: str, text: str) -> Image.Image:
    world = get_world(world_name)
    tile = Image.new("RGBA", (900, 150), (0, 0, 0, 0))
    draw = ImageDraw.Draw(tile)
    draw.rounded_rectangle([0, 0, 899, 149], radius=32, fill=world.card, outline=world.card_line, width=2)
    icon = globals()[icon_name]
    if icon is icon_pin:
        icon(draw, 80, 75, 70, number_color(world), world.card)
    else:
        icon(draw, 80, 75, 70, number_color(world))
    face_, line = fit_face(world, "text", text, 700, 52, 32, 800)
    draw.text((150, 75), line, font=face_, fill=world.card_ink, anchor="lm")
    return tile


def scene_tip(frame: Image.Image, shot: Shot, u: float) -> None:
    text = str(shot.spec.get("text", "") or shot.line.text)
    world = shot.world
    box = (MARGIN, 380, W - MARGIN - 40, 1220)
    draw_card(frame, world, box, radius=48)
    draw = ImageDraw.Draw(frame)
    accent = number_color(world)
    icon_bulb(draw, CX, 500, 120, accent)
    draw_center(draw, 590, tracked("tip"), world.font("text", 44, 900), accent)
    fit = frame_qa.fit_text(text, lambda s: world.font("text", s, 800), 760, start=64, minimum=44, lines=6, max_lines=7)
    pitch = fit.size * 1.28
    y = 680 + max(0, (6 - len(fit.lines)) * pitch / 2) * 0.5
    for line in fit.lines:
        draw_center(draw, y, line, fit.font, world.card_ink)
        y += pitch


def scene_cta(frame: Image.Image, shot: Shot, u: float) -> None:
    """The end card, only for job alerts: at most 1.2 s, then the payoff and the send line."""

    reel = reel_of(shot)
    if reel.fmt != "job_alert" and not (reel.shots and reel.shots[0].kind == "alert_hook"):
        _payoff(frame, shot, u)
        return
    cut = end_card_seconds(shot)
    if u >= cut:
        _payoff(frame, shot, u, banner_from=cut)
        return
    world = shot.world
    pop = back_out(progress(u, 0, 0.25))
    big = world.font("display", 132 if world.upper else 110)
    first, second = ("APPLY LINK", "IN MY BIO") if world.upper else ("Apply link", "in my bio")
    paste_scaled(frame, text_tile(first, big, world.ink), (CX, 600), 0.9 + 0.1 * pop)
    paste_scaled(frame, text_tile(second, big, number_color(world)), (CX, 760), 0.9 + 0.1 * pop)
    if reel.handle:
        pill = _handle_pill(world.name, reel.handle)
        paste_scaled(frame, pill, (CX, 960), back_out(progress(u, 0.12, 0.25)))


@lru_cache(maxsize=8)
def _handle_pill(world_name: str, handle: str) -> Image.Image:
    world = get_world(world_name)
    face_ = world.font("text", 48, 800)
    width = int(face_.getlength(handle) + 170)
    pill = Image.new("RGBA", (width, 120), (0, 0, 0, 0))
    draw = ImageDraw.Draw(pill)
    draw.rounded_rectangle([0, 0, width - 1, 119], radius=60, fill=(255, 255, 255))
    draw.ellipse([22, 18, 106, 102], fill=world.brand)
    draw.text((128, 60), handle, font=face_, fill=INK, anchor="lm")
    return pill


def end_card_seconds(shot: Shot) -> float:
    """The job-alert end card lasts until the first sentence ends, at most 1.2 s."""

    for word in shot.line.words:
        if word.text.endswith((".", "!", "?")):
            return min(max(word.end - shot.line.start, 0.4), END_CARD_MAX)
    return END_CARD_MAX


PAYOFF_HOOKS = ("alert_hook", "spotlight_intro")


def payoff_source(shot: Shot) -> Shot | None:
    """The shot whose visual stays up under the send line. Job alerts and spotlights end
    on their hook card, the strongest number of the reel (a spotlight's roles run from
    highest to lowest pay, so the shot before the close is the weakest); others on the
    shot before the close."""

    reel = reel_of(shot)
    if reel.shots and reel.shots[0].kind in PAYOFF_HOOKS:
        return reel.shots[0]
    if shot.index > 0 and reel.shots and shot.index - 1 < len(reel.shots):
        return reel.shots[shot.index - 1]
    return None


def _payoff(frame: Image.Image, shot: Shot, u: float, banner_from: float = 0.0) -> None:
    """The payoff visual stays up while the send line plays on top of it."""

    source = payoff_source(shot)
    if source is not None and source is not shot:
        su = shot.line.start - source.line.start + u
        DRAWERS.get(source.kind, scene_tip)(frame, source, max(su, 9.0) if source.index == 0 else su)
    draw_send_banner(frame, shot, u - banner_from)


def draw_send_banner(frame: Image.Image, shot: Shot, u: float) -> None:
    text = frame_copy.send_sentence(shot.line.text)
    if not text or u < 0:
        return
    world = shot.world
    tile = _banner_tile(world.name, text)
    pop = back_out(progress(u, 0.05, 0.3))
    scale = 0.7 + 0.3 * pop
    paste_scaled(frame, tile, (CX, BANNER_Y), scale, alpha=clamp(pop * 1.5))
    half_w, half_h = tile.width * scale / 2, tile.height * scale / 2
    note("banner", (CX - half_w, BANNER_Y - half_h, CX + half_w, BANNER_Y + half_h), text=text)


@lru_cache(maxsize=16)
def _banner_tile(world_name: str, text: str) -> Image.Image:
    world = get_world(world_name)
    fill, ink = {
        "alert": (world.accent, world.on_accent),
        "paper": (world.ink, world.bg),
        "phone": (world.brand, world.on_brand),
    }.get(world.name, (world.brand, world.on_brand))
    fit = frame_qa.fit_text(text, lambda s: world.font("text", s, 800), BANNER_TEXT, start=52, minimum=38, lines=1, max_lines=2)
    pitch = fit.size * 1.22
    height = int(pitch * len(fit.lines) + 52)
    width = int(max(fit.font.getlength(line) for line in fit.lines) + 160)
    tile = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(tile)
    draw.rounded_rectangle([0, 0, width - 1, height - 1], radius=min(44, height // 2), fill=fill)
    icon_plane(draw, 62, height / 2, 50, ink)
    y = height / 2 - pitch * (len(fit.lines) - 1) / 2
    for line in fit.lines:
        draw.text((112, y), line, font=fit.font, fill=ink, anchor="lm")
        y += pitch
    return tile


def scene_countdown_item(frame: Image.Image, shot: Shot, u: float) -> None:
    spec = shot.spec
    world = shot.world
    rank = int(spec.get("rank", 1) or 0)
    label = spec.get("label") or f"#{rank}"
    top_item = rank == 1
    rank_face = world.font("number", 250 if not spec.get("label") else 170)
    rank_color = world.accent if (top_item or spec.get("label")) else world.ink
    rank_tile = text_tile(str(label), rank_face, rank_color)
    scale = 1.15 - 0.15 * ease_out(progress(u, 0, 0.25))
    logo = shot.assets.get("logo")
    if logo is not None:
        paste_scaled(frame, rank_tile, (330, 430), scale)
        paste_scaled(frame, logo, (720, 430), back_out(progress(u, 0.05, 0.3)) * 170 / max(logo.width, 1))
    else:
        paste_scaled(frame, rank_tile, (CX, 430), scale)
    draw = ImageDraw.Draw(frame)
    role = frame_copy.job_role(spec)
    role = role[:1].upper() + role[1:]
    lead = role if spec.get("label") else str(spec.get("company", ""))
    face_, line = fit_face(world, "display", lead, 860, 110 if world.upper else 92, 56)
    line = line.upper() if world.upper else line
    draw_center(draw, 600, line, face_, world.ink)
    sub = str(spec.get("location", "")) if spec.get("label") else " · ".join(x for x in [role, str(spec.get("location", ""))] if x)
    sub_face, sub_line = fit_face(world, "text", sub, 860, 44, 30, 600)
    draw_below(draw, ink_bottom(600, line, face_), sub_line, sub_face, world.sub, gap=22)
    pay = str(spec.get("pay", ""))
    size = money_size(world, pay, 860, 200)
    shown = rolled(pay, ease_out(progress(u, 0.05, 0.4)))
    tile = money_tile(world.name, shown, size, number_color(world), world.sub)
    composite(frame, tile, CX - tile.width / 2, 980 - tile.height / 2)
    fill = float(spec.get("top_pay_value") or 0) / max(float(spec.get("max_pay") or 1), 1)
    grow = ease_out(progress(u, 0.15, 0.6))
    track = [MARGIN + 32, 1130, W - MARGIN - 72, 1176]
    draw.rounded_rectangle(track, radius=23, fill=world.card if is_dark(world) else world.card_line)
    draw.rounded_rectangle([track[0], track[1], track[0] + max((track[2] - track[0]) * fill * grow, 46), track[3]], radius=23,
                           fill=world.accent if top_item else world.sub)
    n = int(spec.get("n", 5) or 5)
    if not spec.get("label"):
        for index in range(n):
            x = CX - (n - 1) * 30 + index * 60
            filled = (n - index) >= rank
            draw.ellipse([x - 13, 1226, x + 13, 1252], fill=world.accent if filled else world.card_line)


def scene_tier_board(frame: Image.Image, shot: Shot, u: float) -> None:
    if shot.index == 0 and has_hook(shot):
        _tier_hook(frame, shot, u)
        return
    spec = shot.spec
    world = shot.world
    stage = int(spec.get("stage", 0) or 0)
    rows = spec.get("rows", [])[:4]
    draw = ImageDraw.Draw(frame)
    current = rows[stage - 1] if 0 < stage <= len(rows) else None
    title = f"{current['tier']} TIER" if current and not spec.get("final") else "INTERN PAY TIERS"
    if not world.upper:
        title = title.title().replace("Tier", "tier")
    title_face = world.font("display", 110 if world.upper else 84)
    draw_center(draw, 290, title, title_face, world.ink)
    draw_below(draw, ink_bottom(290, title, title_face), "companies hiring right now · top of posted range",
               world.font("text", 34, 600), world.sub, gap=18)
    logos = shot.assets.get("logos", {})
    row_h = 176
    for row_index, row in enumerate(rows):
        y = 500 + row_index * (row_h + 14)
        tier = row["tier"]
        lit = row_index + 1 <= stage
        fresh = row_index + 1 == stage
        draw = ImageDraw.Draw(frame)
        draw.rounded_rectangle([MARGIN, y, MARGIN + 170, y + row_h], radius=26, fill=TIER_COLORS.get(tier, (200, 200, 200)))
        draw.text((MARGIN + 85, y + row_h / 2 + 4), tier, font=world.font("number", 120), fill=INK, anchor="mm")
        draw.rounded_rectangle([MARGIN + 186, y, W - MARGIN - 40, y + row_h], radius=26,
                               fill=world.card if lit else tuple(int(c * 0.6 + b * 0.4) for c, b in zip(world.card, world.bg)),
                               outline=world.accent if fresh else world.card_line, width=3 if fresh else 2)
        for index, member in enumerate(row["members"][:3]):
            appear = back_out(progress(u, 0.1 + index * 0.18, 0.28)) if fresh else 1.0
            alpha = 1.0 if lit else 0.22
            x = MARGIN + 300 + index * 225
            logo = logos.get(member["company"])
            if logo is not None:
                paste_scaled(frame, logo, (x, y + 58), 0.85 * appear * 92 / max(logo.width, 1), alpha=alpha)
                name_y = y + 116
            else:
                name_y = y + 72
            if appear > 0.6:
                name = member["company"]
                face_, line = fit_face(world, "text", name, 210, 40 if logo is None else 34, 24, 800)
                paste_scaled(frame, text_tile(line, face_, world.card_ink), (x, name_y), alpha=alpha)
                paste_scaled(frame, text_tile(member["pay"], world.font("number", 48), number_color(world)), (x, name_y + 52), alpha=alpha)
    if is_close(shot):
        draw_send_banner(frame, shot, u)


# ----------------------------------------------------------------- resume --


SHEET_BODY = 50
SHEET_PITCH = 66


def _sheet_layout(weak: str) -> tuple[list[str], int]:
    body = face("inter", SHEET_BODY, 500)
    lines = wrap(weak, body, 650)[:4]
    return lines, 282 + len(lines) * SHEET_PITCH


def _resume_sheet(spec: dict, stage: str, u: float) -> tuple[Image.Image, dict]:
    """An example resume (not anyone's): name line, section, role, the bullet.
    The returned tile is cached and shared: composite it, never draw on it."""

    strong = str(spec.get("strong", ""))
    reveal = len(strong) if stage != "strong" else int(len(strong) * clamp((u - 0.35) / 1.4))
    return _resume_sheet_tile(str(spec.get("weak", "")), strong, stage, reveal)


@lru_cache(maxsize=96)
def _resume_sheet_tile(weak: str, strong: str, stage: str, reveal: int) -> tuple[Image.Image, dict]:
    weak_lines, bullet_bottom = _sheet_layout(weak)
    strong_face = face("inter", 46, 700)
    strong_lines = wrap(strong, strong_face, 620) if stage in {"strong", "why", "cta"} else []
    height = max(560, bullet_bottom + 40 + (len(strong_lines) * 62 + 70 if strong_lines else 110))
    sheet = Image.new("RGBA", (804, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(sheet)
    draw.rounded_rectangle([0, 0, 803, height - 1], radius=18, fill=PAPER_SHEET)
    ink, sub, line = (17, 17, 17), (110, 104, 98), (226, 220, 208)
    draw.text((56, 40), "Your Name", font=face("newsreader", 54, 700), fill=ink)
    draw.rounded_rectangle([56, 118, 440, 130], radius=6, fill=line)
    draw.text((56, 160), tracked("experience"), font=face("inter", 24, 700), fill=sub)
    draw.line([(56, 198), (748, 198)], fill=line, width=3)
    draw.text((56, 216), "Software Engineering Intern", font=face("inter", 34, 700), fill=ink)
    date_face = face("inter", 28, 500)
    draw.text((748 - date_face.getlength("Summer 2026"), 222), "Summer 2026", font=date_face, fill=sub)
    body = face("inter", SHEET_BODY, 500)
    weak_color = ink if stage in {"hook", "weak"} else (138, 132, 126)
    for index, text in enumerate(weak_lines):
        draw.text((96, 282 + index * SHEET_PITCH), text, font=body, fill=weak_color)
    draw.ellipse([58, 304, 76, 322], fill=weak_color)
    info = {"weak_lines": [(96, 282 + i * SHEET_PITCH, body.getlength(text)) for i, text in enumerate(weak_lines)],
            "height": height, "bullet_bottom": bullet_bottom}
    y = bullet_bottom + 36
    if strong_lines:
        typed = strong[:reveal]
        shown_lines = wrap(typed, strong_face, 620) if typed else []
        for index, text in enumerate(shown_lines):
            ly = y + index * 62
            if stage in {"why", "cta"}:
                x = 110
                for word in text.split():
                    width = strong_face.getlength(word)
                    if re.search(r"\d", word) or word == strong.split()[0]:
                        draw.rounded_rectangle([x - 5, ly + 6, x + width + 5, ly + 58], radius=6, fill=(255, 225, 77))
                    x += width + strong_face.getlength(" ")
            draw.text((110, ly), text, font=strong_face, fill=(22, 101, 52))
        if typed:
            icon_check(draw, 74, y + 30, 44, WHITE, (30, 123, 70))
        info["strong_top"] = y
        y += max(len(strong_lines), 1) * 62 + 30
    for width in (600, 470):
        if y + 14 > height - 30:
            break
        draw.rounded_rectangle([96, y, 96 + width, y + 14], radius=7, fill=line)
        y += 36
    return sheet, info


def _draw_strike(frame: Image.Image, info: dict, origin: tuple[float, float], fraction: float, color) -> None:
    draw = ImageDraw.Draw(frame)
    lines = info["weak_lines"]
    total = sum(width for _x, _y, width in lines) or 1
    done = 0.0
    for x, y, width in lines:
        share = clamp((fraction * total - done) / max(width, 1))
        done += width
        if share <= 0:
            break
        ox, oy = origin[0] + x - 6, origin[1] + y + SHEET_BODY * 0.62
        draw.line([(ox, oy), (ox + (width + 12) * share, oy - 3 * share)], fill=color, width=10)


def _stamp(world: World, text: str) -> Image.Image:
    return _stamp_tile(world.name, text)


@lru_cache(maxsize=8)
def _stamp_tile(world_name: str, text: str) -> Image.Image:
    world = get_world(world_name)
    face_ = face("anton", 104)
    width = int(face_.getlength(text) + 72)
    tile = Image.new("RGBA", (width, 156), (0, 0, 0, 0))
    draw = ImageDraw.Draw(tile)
    draw.rounded_rectangle([4, 4, width - 5, 151], radius=18, outline=world.alert, width=9)
    draw.text((width / 2, 80), text, font=face_, fill=world.alert, anchor="mm")
    return tile.rotate(8, resample=Image.BICUBIC, expand=True)


# What a red pen circles on a weak bullet: the vague verbs and fillers the "why" lines
# warn about. Longer phrases first, so "helped improve" wins over "helped".
VAGUE_PHRASES = frame_copy.VAGUE_PHRASES
VAGUE = frame_copy.VAGUE
CLOSE_SIZE = 84
CLOSE_PITCH = 112
CLOSE_TEXT_TOP = 168
CLOSE_INDENT = 120
CLOSE_ROOM = 64  # px kept right of the text, so a pen loop never runs off the card
PEN_SECONDS = 0.22


def vague_spans(text: str, limit: int = 3) -> list[tuple[int, int]]:
    """Character spans of the vague phrases in a weak bullet (at most `limit` loops).
    Phrases that touch ("Worked on" + "a team") share one loop."""

    spans: list[tuple[int, int]] = []
    text = str(text or "")
    for match in VAGUE.finditer(text):
        if spans and not text[spans[-1][1]:match.start()].strip():
            spans[-1] = (spans[-1][0], match.end())
        else:
            spans.append((match.start(), match.end()))
    return spans[:limit]


def _line_ranges(text: str, lines: list[str]) -> list[tuple[int, int]]:
    """Character range of each wrapped line within the original text."""

    ranges, offset = [], 0
    for line in lines:
        start = text.find(line.split(" ")[0], offset) if line else offset
        start = offset if start < 0 else start
        ranges.append((start, start + len(line)))
        offset = start + len(line)
    return ranges


def _closeup_layout(weak: str, measure: int) -> tuple[int, list[str]]:
    """The largest size (CLOSE_SIZE down to 60 px) that sets the bullet in at most three
    lines without breaking a circled phrase across lines; smaller type as the last resort."""

    spans = vague_spans(weak)
    first = None
    for size in range(CLOSE_SIZE, 58, -2):
        lines = wrap(weak, face("inter", size, 600), measure)
        if len(lines) > 3:
            continue
        ranges = _line_ranges(weak, lines)
        whole = all(any(a <= s and e <= b + 1 for a, b in ranges) for s, e in spans)
        if whole:
            return size, lines
        first = first or (size, lines)
    if first:
        return first
    fit = frame_qa.fit_text(weak, lambda s: face("inter", s, 600), measure, start=56, minimum=44, lines=3, max_lines=4)
    return fit.size, fit.lines


@lru_cache(maxsize=16)
def _closeup_tile(weak: str) -> tuple[Image.Image, tuple]:
    """The weak bullet close up, as if the camera pushed in on the resume line.
    Returns the cached tile and each word's (char start, char end, box) for the pen marks."""

    width = 840
    size, lines = _closeup_layout(weak, width - CLOSE_INDENT - CLOSE_ROOM)
    body = face("inter", size, 600)
    pitch = int(size * CLOSE_PITCH / CLOSE_SIZE)
    height = CLOSE_TEXT_TOP + len(lines) * pitch + 56
    tile = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(tile)
    draw.rounded_rectangle([0, 0, width - 1, height - 1], radius=22, fill=PAPER_SHEET)
    draw.text((64, 52), "Software Engineering Intern", font=face("inter", 38, 700), fill=(110, 104, 98))
    draw.line([(64, 120), (width - 64, 120)], fill=(226, 220, 208), width=3)
    ascent, descent = body.getmetrics()
    words, offset = [], 0
    for row, line in enumerate(lines):
        y = CLOSE_TEXT_TOP + row * pitch
        x = CLOSE_INDENT
        for token in line.split(" "):
            start = weak.find(token, offset)
            start = offset if start < 0 else start
            offset = start + len(token)
            token_w = body.getlength(token)
            draw.text((x, y), token, font=body, fill=(17, 17, 17))
            words.append((start, offset, (x, y + ascent * 0.2, x + token_w, y + ascent + descent * 0.3)))
            x += token_w + body.getlength(" ")
    dot_y = CLOSE_TEXT_TOP + ascent * 0.6
    draw.ellipse([52, dot_y - 12, 76, dot_y + 12], fill=(17, 17, 17))
    return tile, tuple(words)


def _mark_boxes(words: tuple, span: tuple[int, int]) -> list[tuple[tuple, tuple, tuple]]:
    """One (box, pads, others) per text line covered by the span. pads is the room a pen
    loop has left and right of the box before the neighbouring word; others are the
    boxes of every word the loop must stay clear of."""

    rows: dict[float, list] = {}
    for start, end, box in words:
        if start < span[1] and end > span[0]:
            rows.setdefault(box[1], []).append(box)
    marked = {box for boxes in rows.values() for box in boxes}
    others = tuple(box for _s, _e, box in words if box not in marked)
    marks = []
    for row, boxes in rows.items():
        box = (min(b[0] for b in boxes), row, max(b[2] for b in boxes), max(b[3] for b in boxes))
        before = [box[0] - b[2] for b in others if b[1] == row and b[2] <= box[0]]
        after = [b[0] - box[2] for b in others if b[1] == row and b[0] >= box[2]]
        pads = tuple(min(LOOP_PAD[0], max(6.0, min(gaps) - 10)) if gaps else float(LOOP_PAD[0]) for gaps in (before, after))
        marks.append((box, pads, others))
    return marks


def _spoken_at(shot: Shot, text: str, char: int) -> float:
    """Seconds into the line at which the voice reaches `char` of the quoted text."""

    words = shot.line.words
    end = max(shot.line.speech_end - shot.line.start, 0.4)
    first = (text.split() or [""])[0]
    clean = lambda w: re.sub(r"[^a-z0-9]", "", w.lower())  # noqa: E731
    lead = None
    for index, word in enumerate(words):
        if clean(word.text) == clean(first) and (index == 0 or words[index - 1].text.endswith(":")):
            lead = word.start - shot.line.start
            break
    if lead is None:
        lead = end * 0.35
    target = clean(text[char:].split()[0]) if text[char:].split() else ""
    for word in words:
        at = word.start - shot.line.start
        if at >= lead - 0.01 and clean(word.text) == target:
            return at
    return lead + (end - lead) * char / max(len(text), 1)


LOOP_PAD = (26, 16)  # px the loop clears the phrase by, sideways (at most) and up/down
LOOP_SHAPES = (4.5, 5.5, 7.0)  # superellipse exponents, roundest first
LOOP_TILTS = (-2.0, -1.5, -1.0, -0.5, 0.0)  # degrees, most hand-drawn first
LOOP_SWEEP = 385  # degrees: once around, then a short overshoot
LOOP_CLEAR = 5.0  # px between the loop's centre line and any word (the stroke is 8 px)


def _loop_points(shape: tuple, k: float) -> list[tuple[float, float]]:
    cx, cy, a, b, n, tilt = shape
    c, s = math.cos(tilt), math.sin(tilt)
    sweep = LOOP_SWEEP * clamp(k)
    steps = max(2, int(sweep / 3))
    points = []
    for step in range(steps + 1):
        angle = 210 + sweep * step / steps
        over = clamp((angle - 570) / (LOOP_SWEEP - 360))
        cos_t, sin_t = math.cos(math.radians(angle)), math.sin(math.radians(angle))
        ex = (a + 3 * over) * math.copysign(abs(cos_t) ** (2 / n), cos_t)
        ey = (b + 7 * over) * math.copysign(abs(sin_t) ** (2 / n), sin_t)
        points.append((cx + ex * c - ey * s, cy + ex * s + ey * c))
    return points


def _clearance(points, box) -> float:
    return min(math.hypot(max(box[0] - x, 0.0, x - box[2]), max(box[1] - y, 0.0, y - box[3])) for x, y in points)


@lru_cache(maxsize=64)
def _loop_shape(box: tuple, pads: tuple, others: tuple) -> tuple:
    """(cx, cy, a, b, n, tilt) of the roundest, most hand-drawn loop that keeps LOOP_CLEAR
    from the phrase and from every other word; taller only when it has to be."""

    x0, y0, x1, y1 = box
    left, right = x0 - pads[0], x1 + pads[1]
    cx, cy = (left + right) / 2, (y0 + y1) / 2
    a, b = (right - left) / 2, (y1 - y0) / 2 + LOOP_PAD[1]
    for taller in (1.0, 1.08, 1.16, 1.25):
        for n in LOOP_SHAPES:
            for degrees in LOOP_TILTS:
                shape = (cx, cy, a, b * taller, n, math.radians(degrees))
                points = _loop_points(shape, 1.0)
                if all(_clearance(points, other) >= LOOP_CLEAR for other in (box,) + others):
                    return shape
    return (cx, cy, a, b, LOOP_SHAPES[-1], 0.0)


def pen_loop(box, k: float, pads: tuple = (LOOP_PAD[0], LOOP_PAD[0]), others: tuple = ()) -> list[tuple[float, float]]:
    """Points of a red-pen loop around `box`, drawn to fraction k (0..1).

    A superellipse, not an ellipse: an ellipse inside the padded box is thin at its
    ends and cuts through the first and last letters. `pads` is the room left and
    right (less where a neighbouring word is close) and `others` are the word boxes
    it must not touch. The loop is as round and as tilted (hand-drawn) as that room
    allows, and its overshoot drifts out by a few pixels.
    """

    return _loop_points(_loop_shape(tuple(box), tuple(pads), tuple(others)), k)


def _pen_circle(draw: ImageDraw.ImageDraw, box, k: float, color, pads=(LOOP_PAD[0], LOOP_PAD[0]), others=()) -> None:
    """A red-pen loop around a phrase, drawn on over PEN_SECONDS with a little overshoot."""

    if k <= 0:
        return
    points = pen_loop(box, k, pads, others)
    draw.line(points, fill=color, width=8, joint="curve")
    for px, py in (points[0], points[-1]):  # round pen ends
        draw.ellipse([px - 4, py - 4, px + 4, py + 4], fill=color)


def _redline_closeup(frame: Image.Image, shot: Shot, u: float) -> None:
    """The weak stage: push in on the bullet, then circle each vague phrase as it is said."""

    world = shot.world
    weak = str(shot.spec.get("weak", ""))
    base, words = _closeup_tile(weak)
    spans = vague_spans(weak)
    tile = base
    marks = [(span, _spoken_at(shot, weak, span[0])) for span in spans]
    if not marks:  # nothing to circle: underline the whole bullet as it is read
        marks = [((0, len(weak)), _spoken_at(shot, weak, 0))]
    if any(u >= at for _span, at in marks):
        tile = base.copy()
        draw = ImageDraw.Draw(tile)
        for (span, at), is_line in zip(marks, [not spans] * len(marks)):
            k = progress(u, at, PEN_SECONDS if not is_line else 0.8)
            for box, pads, others in _mark_boxes(words, span):
                if is_line:
                    if k > 0:
                        draw.line([(box[0], box[3] + 6), (box[0] + (box[2] - box[0]) * ease_out(k), box[3] + 2)], fill=world.alert, width=9)
                else:
                    _pen_circle(draw, box, ease_out(k), world.alert, pads, others)
    label = text_tile("BEFORE", world.font("text", 44, 800), (255, 255, 255), pad=(30, 16), bg=world.alert, radius=14)
    top = block_top(shot, tile.height + 116) + 116
    slide = (1 - ease_out(progress(u, 0, 0.3))) * 36
    composite(frame, label, HEAD_LEFT, top - 72 - label.height / 2 + 4 * (1 - back_out(progress(u, 0, 0.3))))
    x = CX - tile.width / 2
    draw_card(frame, world, (x, top + slide, x + tile.width, top + slide + tile.height), radius=22, fill=PAPER_SHEET, shadow=True)
    composite(frame, tile, x, top + slide)


def scene_redline(frame: Image.Image, shot: Shot, u: float) -> None:
    spec, stage = shot.spec, shot.stage
    world = shot.world
    if stage == "weak" and shot.index > 0:
        _redline_closeup(frame, shot, u)
        if is_close(shot):
            draw_send_banner(frame, shot, u)
        return
    hook = shot.index == 0 and has_hook(shot)
    if hook or (stage == "hook" and shot.index == 0):
        hu = _hook_u(shot, u)
        bottom = headline_bottom(shot) if hook else HEAD_TOP
        sheet, info = _resume_sheet(spec, "hook", hu)
        x = CX - sheet.width / 2
        top = max(bottom + 36, 960 - sheet.height / 2)
        if hook:
            draw_headline(frame, shot, u, floor=top - SLAM_GAP)
        draw_card(frame, world, (x, top, x + sheet.width, top + sheet.height), radius=18, fill=PAPER_SHEET, shadow=True)
        composite(frame, sheet, x, top)
        note("proof", (x, top, x + sheet.width, top + sheet.height), is_text=False)
        for lx, ly, width in info["weak_lines"]:
            note("text", (x + lx, top + ly, x + lx + width, top + ly + 50), text="bullet")
        if reel_of(shot).starter == "strike":
            _draw_strike(frame, info, (x, top), motion.strike_fraction(hu), world.alert)
            scale = motion.stamp_scale(hu)
            if scale > 0:
                stamp = _stamp(world, str(spec.get("stamp") or "WEAK"))
                paste_scaled(frame, stamp, (x + sheet.width - 190, top + info["bullet_bottom"] + 56), scale)
        return
    labels = {"weak": ("BEFORE", world.alert), "strong": ("AFTER", world.good), "why": ("WHY IT WORKS", world.ink),
              "cta": ("WHY IT WORKS", world.ink)}
    label, color = labels.get(stage, ("", world.ink))
    sheet, info = _resume_sheet(spec, stage, u)
    x = CX - sheet.width / 2
    top = block_top(shot, sheet.height + 116) + 116
    if label:
        tile = text_tile(label, world.font("text", 44, 800), (255, 255, 255) if color != world.ink else world.bg, pad=(30, 16), bg=color, radius=14)
        composite(frame, tile, HEAD_LEFT, top - 72 - tile.height / 2 + 4 * (1 - back_out(progress(u, 0, 0.3))))
    settle = 0.97 + 0.03 * ease_out(progress(u, 0, 0.3))
    draw_card(frame, world, (x, top, x + sheet.width, top + sheet.height), radius=18, fill=PAPER_SHEET, shadow=True)
    composite(frame, sheet, x, top)
    if stage in {"weak", "strong", "why", "cta"}:
        # The strong stage strikes the old bullet again (0.35 s) before the rewrite types in.
        fraction = ease_out(progress(u, 0.0, 0.35)) if stage == "strong" else 1.0
        _draw_strike(frame, info, (x, top), fraction, world.alert)
    if stage == "weak":
        stamp = _stamp(world, str(spec.get("stamp") or "WEAK"))
        paste_scaled(frame, stamp, (x + sheet.width - 170, top + info["bullet_bottom"] + 40), 0.8 * settle)
    if is_close(shot):
        draw_send_banner(frame, shot, u)


# ------------------------------------------------------------------- chat --


@lru_cache(maxsize=48)
def _bubble(text: str, side: str, tone: str, max_width: int = 760, size: int = 44, max_lines: int = 0) -> Image.Image:
    """A chat bubble. With max_lines, long text shrinks a little, then ends in an ellipsis."""

    face_ = face("inter", size, 600)
    lines = wrap(text, face_, max_width - 76)
    if max_lines and len(lines) > max_lines:
        fit = frame_qa.fit_text(text, lambda s: face("inter", s, 600), max_width - 76, start=size,
                                minimum=max(int(size * 0.8), 12), lines=max_lines, max_lines=max_lines)
        face_, lines, size = fit.font, fit.lines, fit.size
    pitch = int(size * 1.3)
    height = len(lines) * pitch + 56
    width = int(max(face_.getlength(line) for line in lines) + 76) if lines else 200
    fill = {"them": (233, 233, 235), "bad": (255, 224, 224), "good": (10, 132, 255)}[tone]
    ink = WHITE if tone == "good" else (11, 11, 15)
    tile = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(tile)
    draw.rounded_rectangle([0, 0, width - 1, height - 1], radius=40, fill=fill)
    y = 28
    for line in lines:
        draw.text((38, y), line, font=face_, fill=ink)
        y += pitch
    return tile


def _dots(side: str, u: float) -> Image.Image:
    dots = Image.new("RGBA", (170, 90), (0, 0, 0, 0))
    draw = ImageDraw.Draw(dots)
    draw.rounded_rectangle([0, 0, 169, 89], radius=45, fill=(233, 233, 235) if side == "left" else (10, 132, 255))
    for d in range(3):
        bounce = 8 * math.sin(u * 14 + d)
        draw.ellipse([32 + d * 40, 34 - bounce, 56 + d * 40, 58 - bounce], fill=(140, 140, 150) if side == "left" else WHITE)
    return dots


CHAT_INK, CHAT_SUB, CHAT_LINE = (11, 11, 15), (99, 99, 104), (229, 229, 234)


def _chat_header(frame: Image.Image, world: World, x: float, y: float, subtitle: str = "Video interview") -> None:
    draw = ImageDraw.Draw(frame)
    icon_person(draw, x + 40, y + 40, 80, WHITE, (174, 174, 178))
    draw.text((x + 100, y + 6), "Interviewer", font=face("inter", 38, 700), fill=CHAT_INK)
    draw.text((x + 100, y + 52), subtitle, font=face("inter", 28, 500), fill=CHAT_SUB)


def _chat_hook(frame: Image.Image, shot: Shot, u: float) -> None:
    spec = shot.spec
    world = shot.world
    hu = _hook_u(shot, u)
    bottom = headline_bottom(shot)
    question = str(spec.get("question", ""))
    bubble = _bubble(question, "left", "them", 740, 56, HOOK_BUBBLE_LINES)
    panel_h = max(420, 150 + bubble.height + 150)
    top = max(bottom + 40, 960 - panel_h / 2)
    draw_headline(frame, shot, u, floor=top - SLAM_GAP)
    buzz = 0.0
    if reel_of(shot).starter == "react" and 0 < hu < 0.18:
        buzz = 7 * math.sin(hu * 2 * math.pi * 3 / 0.18) * (1 - hu / 0.18)
    box = (110 + buzz, top, 930 + buzz, top + panel_h)
    draw_card(frame, world, box, radius=44, fill=(255, 255, 255), shadow=True)
    note("proof", box, is_text=False)
    _chat_header(frame, world, box[0] + 36, top + 30, "now")
    draw = ImageDraw.Draw(frame)
    draw.line([(box[0] + 36, top + 136), (box[2] - 36, top + 136)], fill=CHAT_LINE, width=2)
    scale = motion.react_scale(hu) if reel_of(shot).starter == "react" else 1.0
    bx, by = box[0] + 40, top + 166
    scaled = bubble if abs(scale - 1) < 1e-3 else bubble.resize((max(1, int(bubble.width * scale)), max(1, int(bubble.height * scale))), Image.BILINEAR)
    composite(frame, scaled, bx, by)
    note("text", (bx, by, bx + bubble.width, by + bubble.height), text=question)
    if hu >= 0.45:
        dots = _dots("right", hu)
        composite(frame, dots, box[2] - 40 - dots.width, by + bubble.height + 24)


def scene_chat(frame: Image.Image, shot: Shot, u: float) -> None:
    spec, stage = shot.spec, shot.stage
    if shot.index == 0 and has_hook(shot):
        _chat_hook(frame, shot, u)
        return
    world = shot.world
    order = ["hook", "question", "bad", "good", "why", "cta"]
    position = order.index(stage) if stage in order else 0
    bad = str(spec.get("bad", ""))
    bubbles = [("question", str(spec.get("question", "")), "left", "them"),
               ("bad", bad if bad.strip(". ") else "...", "right", "bad"),
               ("good", str(spec.get("good", "")), "right", "good")]
    items = []  # (kind, side, tone, tile or None for typing dots, current, settled height)
    for key, text, side, tone in bubbles:
        index = order.index(key)
        if position < index and not (stage == "hook" and key == "question"):
            continue
        current = position == index or (stage == "hook" and key == "question")
        typing = current and u < 0.35 and stage != "hook"
        tile = _bubble(text, side, tone, 680, 46)
        items.append((key, side, tone, None if typing else tile, current, tile.height))
    # Laid out from the settled bubbles, so the panel never moves while a reply types in.
    content = sum(height + 30 for *_rest, height in items)
    chip = 96 if stage == "why" else 0
    height = max(380, 176 + content + 40)
    top = block_top(shot, height + chip) + chip
    panel = (90, top, 950, top + height)
    draw_card(frame, world, panel, radius=48, fill=(255, 255, 255), shadow=True)
    _chat_header(frame, world, panel[0] + 40, panel[1] + 34)
    draw = ImageDraw.Draw(frame)
    draw.line([(panel[0] + 40, panel[1] + 140), (panel[2] - 40, panel[1] + 140)], fill=CHAT_LINE, width=2)
    y = panel[1] + 176
    left, right = panel[0] + 40, panel[2] - 40
    for _key, side, tone, bubble, current, settled in items:
        if bubble is None:
            dots = _dots(side, u)
            composite(frame, dots, left if side == "left" else right - dots.width, y)
            y += settled + 30
            continue
        pop = back_out(progress(u, 0.35 if current and stage != "hook" else 0, 0.25)) if current else 1.0
        x = left + bubble.width / 2 if side == "left" else right - bubble.width / 2
        paste_scaled(frame, bubble, (x, y + bubble.height / 2), 0.9 + 0.1 * pop, alpha=clamp(pop * 1.2))
        if tone in {"bad", "good"} and pop > 0.5:
            badge = ImageDraw.Draw(frame)
            bx, by = x - bubble.width / 2 - 6, y + 18
            if tone == "bad":
                icon_cross(badge, bx, by, 60, WHITE, world.alert)
            else:
                icon_check(badge, bx, by, 60, WHITE, world.good)
        y += bubble.height + 30
    if stage == "why":
        tile = text_tile("WHY IT WORKS", face("inter", 38, 800), world.on_brand, pad=(28, 16), bg=world.brand, radius=40)
        paste_scaled(frame, tile, (CX, top - 54), back_out(progress(u, 0, 0.3)))
    if is_close(shot):
        draw_send_banner(frame, shot, u)


# ------------------------------------------------------------------- hack --


def _url_parts(before: str, after: str) -> tuple[str, list[tuple[int, int]]]:
    """The link to show and the character spans to highlight (the trick)."""

    if after.startswith(before) and len(after) > len(before):
        return after, [(len(before), len(after))]
    spans = [(m.start(), m.end()) for m in re.finditer(r"(?:site|after|before|intitle|inurl):\S+", after)]
    return after, spans or [(0, len(after))]


URL_LINES = 4  # a link never takes more than this many lines; the rest ends in an ellipsis


def _url_block(text: str, spans: list[tuple[int, int]], width: int, typed: int | None = None, size: int = 38,
               highlight=(255, 225, 77), max_lines: int = URL_LINES) -> tuple[Image.Image, tuple[float, float] | None]:
    face_ = mono(size)
    shown = text if typed is None else text[:typed]
    lines = wrap_words_then_chars(shown or " ", face_, width)
    if max_lines and len(lines) > max_lines:
        last = lines[max_lines - 1]
        while last and face_.getlength(last + "\u2026") > width:
            last = last[:-1]
        lines = lines[: max_lines - 1] + [last + "\u2026"]
    ascent, descent = face_.getmetrics()
    pitch = ascent + descent + 8
    tile = Image.new("RGBA", (width + 8, len(lines) * pitch + 8), (0, 0, 0, 0))
    draw = ImageDraw.Draw(tile)
    count, y, cursor = 0, 2, None
    for line in lines:
        x = 2
        for char in line:
            char_w = face_.getlength(char)
            if any(a <= count < b for a, b in spans):
                draw.rectangle([x, y - 2, x + char_w + 0.5, y + ascent + descent], fill=highlight)
            draw.text((x, y), char, font=face_, fill=(11, 11, 15))
            x += char_w
            count += 1
        cursor = (x, y)
        y += pitch
    return tile, cursor


def _browser(frame: Image.Image, world: World, box, url_tile: Image.Image, text_height: float | None = None) -> float:
    x0, y0, x1, y1 = box
    draw_card(frame, world, box, radius=40, fill=(255, 255, 255), shadow=True)
    draw = ImageDraw.Draw(frame)
    for index in range(3):
        draw.ellipse([x0 + 36 + index * 34, y0 + 34, x0 + 56 + index * 34, y0 + 54], fill=(209, 209, 214))
    bar = (x0 + 28, y0 + 80, x1 - 28, y0 + 80 + (text_height or url_tile.height) + 40)
    draw.rounded_rectangle(bar, radius=26, fill=(242, 242, 247))
    composite(frame, url_tile, bar[0] + 24, bar[1] + 20)
    return bar[3]


HOOK_BUBBLE_LINES = 4
TRICK_WIDTH = 660


@lru_cache(maxsize=16)
def _trick_chip(trick: str) -> tuple[Image.Image, int]:
    """The highlighted trick under the link: shrink to fit, then two lines, then an ellipsis."""

    fit = frame_qa.fit_text(trick, mono, TRICK_WIDTH, start=64, minimum=34, lines=1, max_lines=2,
                            wrapper=wrap_words_then_chars)
    ascent, descent = fit.font.getmetrics()
    pitch = ascent + descent + 6
    width = int(max(fit.font.getlength(line) for line in fit.lines)) + 40
    height = pitch * len(fit.lines) - 6 + 28
    tile = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(tile)
    draw.rounded_rectangle([0, 0, width - 1, height - 1], radius=12, fill=(255, 225, 77))
    for row, line in enumerate(fit.lines):
        draw.text((20, 14 + row * pitch), line, font=fit.font, fill=(11, 11, 15))
    return tile, fit.size


def _hack_hook(frame: Image.Image, shot: Shot, u: float) -> None:
    spec = shot.spec
    world = shot.world
    hu = _hook_u(shot, u)
    bottom = headline_bottom(shot)
    text, spans = _url_parts(str(spec.get("before", "")), str(spec.get("after", "")))
    url_tile, _cursor = _url_block(text, spans, 690, size=34)
    trick = " ".join(text[a:b].strip() for a, b in spans[:2]).strip() or text
    trick_tile, size = _trick_chip(trick)
    height = 80 + url_tile.height + 40 + 44 + trick_tile.height + 56
    top = max(bottom + 44, 960 - height / 2)
    draw_headline(frame, shot, u, floor=top - SLAM_GAP)
    box = (110, top, 930, top + height)
    bar_bottom = _browser(frame, world, box, url_tile)
    note("proof", box, is_text=False)
    note("text", (box[0] + 52, top + 100, box[0] + 52 + url_tile.width, top + 100 + url_tile.height), text=text)
    pop = 0.94 + 0.06 * back_out(progress(hu, 0.05, 0.2))
    paste_scaled(frame, trick_tile, (CX, bar_bottom + 44 + trick_tile.height / 2), pop)
    ty = bar_bottom + 44
    note("text", (CX - trick_tile.width / 2, ty, CX + trick_tile.width / 2, ty + trick_tile.height), text=trick, size=size)
    site = str(spec.get("site", "")).split("/")[0]
    if site:
        draw_label(frame, world, f"WORKS ON {site.upper()}", (CX, box[3] + 4), hu, fill=world.brand, ink=world.on_brand)


def scene_hack(frame: Image.Image, shot: Shot, u: float) -> None:
    spec, stage = shot.spec, shot.stage
    if shot.index == 0 and has_hook(shot):
        _hack_hook(frame, shot, u)
        return
    world = shot.world
    order = ["hook", "before", "edit", "explain", "why", "cta"]
    position = order.index(stage) if stage in order else 0
    before, after = str(spec.get("before", "")), str(spec.get("after", ""))
    appended = after.startswith(before)
    if position < 2:
        shown, spans, typed = before, [], None
    else:
        k = 1.0 if position > 2 else clamp((u - 0.15) / 1.3)
        if appended:
            suffix = after[len(before):]
            shown = before + suffix[: int(len(suffix) * k)]
            spans = [(len(before), len(shown))]
        else:
            shown = after[: int(len(after) * k)] if position == 2 else after
            spans = _url_parts(before, after)[1]
        typed = None
    url_tile, cursor = _url_block(shown, spans, 700, typed, size=44)
    # Laid out from the finished link and results, so nothing moves while the link types.
    final, _ = _url_block(before if position < 2 else after, [] if position < 2 else _url_parts(before, after)[1], 700, size=44)
    height = final.height + 160
    top = block_top(shot, 84 + height + (530 if position >= 3 else 0)) + 84
    draw = ImageDraw.Draw(frame)
    if stage == "why":
        tile = text_tile("WHY IT WORKS", face("inter", 38, 800), world.on_brand, pad=(28, 16), bg=world.brand, radius=40)
        paste_scaled(frame, tile, (CX, top - 46), back_out(progress(u, 0, 0.3)))
    else:
        draw_center(draw, top - 70, str(spec.get("site", "")), face("inter", 42, 700), world.sub)
    box = (100, top, 940, top + height)
    bar_bottom = _browser(frame, world, box, url_tile, final.height)
    if cursor and position == 2 and int(u * 3) % 2 == 0:
        cx, cy = box[0] + 52 + cursor[0], top + 100 + cursor[1]
        draw = ImageDraw.Draw(frame)
        draw.rectangle([cx + 2, cy, cx + 6, cy + 46], fill=world.brand)
    if position >= 3:
        results = [("Software Engineer Intern", "Posted 14 minutes ago"), ("New Grad Software Engineer", "Posted 38 minutes ago"), ("Backend Engineer, Early Career", "Posted 52 minutes ago")]
        if "fromage" in after:
            results = [(r, "Posted today") for r, _ in results]
        elif "f_E" in after:
            results = [(r, label) for (r, _), label in zip(results, ["Internship", "Entry level", "Entry level"])]
        elif not appended:
            results = [(r, "Company job board") for r, _ in results]
        elif "f_WT" in after:
            results = [(r, "Remote") for r, _ in results]
        for index, (role, meta) in enumerate(results):
            appear = back_out(progress(u, 0.1 + index * 0.15, 0.3)) if position == 3 else 1.0
            card = _result_card(role, meta)
            paste_scaled(frame, card, (CX, box[3] + 110 + index * 170), 0.9 + 0.1 * appear, alpha=clamp(appear))
    if is_close(shot):
        draw_send_banner(frame, shot, u)


@lru_cache(maxsize=16)
def _result_card(role: str, meta: str) -> Image.Image:
    card = card_tile(860, 150, 28, (255, 255, 255), None, 12).copy()
    draw = ImageDraw.Draw(card)
    ox = oy = 24
    draw.rounded_rectangle([ox + 26, oy + 34, ox + 108, oy + 116], radius=18, fill=(229, 229, 234))
    draw.text((ox + 136, oy + 30), role, font=face("inter", 40, 700), fill=(11, 11, 15))
    draw.text((ox + 136, oy + 86), meta, font=face("inter", 32, 600), fill=(22, 128, 61))
    return card


# ---------------------------------------------------------------- drawers --


DRAWERS = {
    "alert_hook": scene_alert_hook,
    "proof": scene_proof,
    "market_bar": scene_market,
    "facts": scene_facts,
    "tip": scene_tip,
    "cta": scene_cta,
    "countdown_intro": scene_countdown_intro,
    "spotlight_intro": scene_spotlight_intro,
    "countdown_item": scene_countdown_item,
    "tier_board": scene_tier_board,
    "redline": scene_redline,
    "chat": scene_chat,
    "hack": scene_hack,
}
# Kinds whose first scene is drawn as a designed frame-0 hook (headline + proof object).
HOOKS = {"alert_hook", "spotlight_intro", "countdown_intro", "tier_board", "redline", "chat", "hack"}


def register_drawer(kind: str, fn, *, hook: bool = False) -> None:
    """Add a scene drawer from a module in ``app/media/drawers/``. ``hook=True`` draws the
    kind's first scene as a designed frame-0 hook. A kind gets one drawer: registering a
    different function for a kind that already has one is an error."""

    if not kind:
        raise ValueError("scene kind must be non-empty")
    existing = DRAWERS.get(kind)
    if existing is not None and existing is not fn:
        raise ValueError(f"scene kind {kind!r} already has a drawer")
    DRAWERS[kind] = fn
    if hook:
        HOOKS.add(kind)


def background(seed: int, t: float, world: World | str = "classic") -> Image.Image:
    return world_background(world, seed, t)


def draw_handle(frame: Image.Image, shot: Shot, t: float) -> None:
    reel = reel_of(shot)
    if not reel.handle or reel.cover_mode or t < LABEL_AT or shot.spec.get("show"):
        return  # show segments carry their own DAY badge; Instagram shows the handle anyway
    world = shot.world
    alpha = ease_out(progress(t, LABEL_AT, 0.3))
    tile = text_tile(reel.handle, world.font("text", 30, 700), world.sub)
    paste_scaled(frame, tile, (MARGIN + tile.width / 2, 236 + tile.height / 2), 1.0, alpha=alpha)
    note("handle", (MARGIN, 236, MARGIN + tile.width, 236 + tile.height), text=reel.handle, alpha=alpha)


def draw_shot(shot: Shot, t: float, seed: int, captions: bool = True) -> Image.Image:
    world = shot.world
    frame = background(seed, t, world)
    u = t - shot.line.start
    frame_owner.append(shot)
    try:
        if shot.index > 0 and str(shot.spec.get("headline") or "").strip() and not shot.spec.get("show"):
            draw_headline(frame, shot, u)  # show segments draw their own tension line
        DRAWERS.get(shot.kind, scene_tip)(frame, shot, u)
        if reel_of(shot).cover_mode and not shot.spec.get("show"):
            draw_series_badge(frame, world)
        elif captions and wants_captions(shot):
            draw_captions(frame, shot, t)
        draw_handle(frame, shot, t)
    finally:
        frame_owner.pop()
    return frame


def _apply_camera(frame: Image.Image, cam: motion.Camera, world: World) -> Image.Image:
    if cam.still:
        return frame
    zoom = cam.zoom
    shake = max(abs(cam.dx), abs(cam.dy))
    if shake > 0.5:
        zoom = max(zoom, 1.0 + 2.2 * shake / W)
    if abs(zoom - 1.0) > 1e-3 or shake > 0.5:
        cx, cy = motion.ZOOM_CENTER
        left = cx - cx / zoom - cam.dx / zoom
        top = cy - cy / zoom - cam.dy / zoom
        frame = frame.resize((W, H), Image.BILINEAR, box=(left, top, left + W / zoom, top + H / zoom))
    if cam.flash > 0.01:
        tint = Image.new("RGBA", frame.size, tuple(world.accent) + (255,))
        frame = Image.blend(frame, tint, 0.2 * cam.flash)
    return frame


def compose(shots: list[Shot], index: int, t: float, seed: int) -> Image.Image:
    shot = shots[index]
    reel = reel_of(shot)
    if reel.loop and reel.duration and t >= reel.duration - 0.3 and index == len(shots) - 1 and len(shots) > 1:
        # Seamless loop: the last 0.3 s returns to the frame-0 composition.
        k = ease_in_out((t - (reel.duration - 0.3)) / 0.3)
        frame = draw_shot(shots[0], 0.0, seed, captions=False)
        cam = motion.Camera(1.0 + (motion.PUNCH_IN - 1.0) * k)
        return _overlay_captions(_apply_camera(frame, cam, shots[0].world), shots[0], 0.0)
    frame = draw_shot(shot, t, seed, captions=False)
    since = t - shot.line.start
    if index > 0 and since < TRANSITION:
        # Quick push-in from the previous shot.
        previous = draw_shot(shots[index - 1], shot.line.start - 0.001, seed, captions=False)
        k = ease_out(since / TRANSITION)
        offset = int(W * 0.35 * (1 - k))
        canvas = Image.blend(previous, Image.new("RGBA", previous.size, (0, 0, 0, 255)), 0.25 * k)
        canvas.alpha_composite(frame, (offset, 0), (0, 0))
        frame = canvas
    starter = reel.starter if shots and shots[0].kind in HOOKS else ""
    cam = motion.camera(t, reel.interrupts, starter, shots[0].line.start if shots else 0.0)
    return _overlay_captions(_apply_camera(frame, cam, shot.world), shot, t)


def _overlay_captions(frame: Image.Image, shot: Shot, t: float) -> Image.Image:
    """Word captions sit above the camera: punch-ins and shakes never move or crop them."""

    if not reel_of(shot).cover_mode and wants_captions(shot):
        draw_captions(frame, shot, t)
    return frame


# ------------------------------------------------------------ assets/audio --


def prepare_assets(shots: list[Shot], settings: Settings, work_dir: Path) -> None:
    from app.media.logos import logo as company_logo

    reel = reel_of(shots[0]) if shots else Reel()
    rejections = reel.rejections
    cache = settings.assets_dir / "logos"
    gated: dict[tuple[str, int], Image.Image | None] = {}

    def logo_for(name: str, url: str, size: int) -> Image.Image | None:
        """The company logo, gated once per reel: a letter avatar is dropped and logged once."""

        key = (name, size)
        if key not in gated:
            found: list[dict] = []
            gated[key] = gate_logo(company_logo(name, url, size, cache), name, found)
            rejections.extend(entry for entry in found if entry not in rejections)
        return gated[key]
    jobs: dict[str, dict] = {}
    for shot in shots:
        url = shot.spec.get("url")
        if url and shot.kind in {"proof", "alert_hook", "cta"}:
            jobs.setdefault(url, {"url": url, "alt_url": shot.spec.get("alt_url", ""), "pay": shot.spec.get("pay_range") or shot.spec.get("pay", "")})
    captures = {}
    if jobs and settings.capture_postings:
        try:
            from app.media.page_capture import capture_pages

            ordered = list(jobs.values())
            found = capture_pages(ordered, work_dir / "pages")
            for index, job in enumerate(ordered):
                capture = found.get(index)
                if capture is not None and gate_capture(capture, job["url"], rejections):
                    captures[job["url"]] = page_assets(capture, job["url"])
        except Exception as exc:
            LOG.warning("Page capture unavailable: %s", str(exc)[:200])
    for shot in shots:
        spec = shot.spec
        url = spec.get("url", "")
        if url in captures:
            assets = captures[url]
            if shot.kind == "proof":
                shot.assets.update(assets)
            elif shot.kind in {"alert_hook", "cta"}:
                shot.assets["backdrop"] = assets["backdrop"]
        if shot.kind in {"alert_hook", "countdown_item", "spotlight_intro"} and spec.get("company"):
            size = 210 if shot.kind == "alert_hook" else 230
            shot.assets["logo"] = logo_for(str(spec["company"]), url, size)
        if shot.kind == "tier_board":
            logos = {}
            for row in spec.get("rows", []):
                for member in row.get("members", []):
                    name = str(member.get("company", ""))
                    if name and name not in logos:
                        logos[name] = logo_for(name, member.get("url", ""), 120)
            shot.assets["logos"] = {name: image for name, image in logos.items() if image is not None}


REVEAL_STAGES = {"strong", "good", "edit"}


def reveal_lines(shots: list[Shot]) -> set[int]:
    found = set()
    for shot in shots:
        role = frame_copy.line_role(shot.spec)
        if role == "reveal" or (not role and (shot.stage in REVEAL_STAGES or shot.kind == "market_bar"
                                                  or (shot.kind == "countdown_item" and int(shot.spec.get("rank", 0) or 0) == 1))):
            found.add(shot.index)
    return found


# Until the sound renderer can play a name, a basic sound stands in for it, so a reel
# never goes quieter than before. Stand-ins stop on their own once a name is playable.
STAND_IN = {"thud": "pop", "tick": "click", "cash": "pop", "buzzer": "pop", "ding": "pop", "notify": "pop",
            "stamp": "pop", "boom": "pop", "rejection": "pop", "scratch": "whoosh", "swoosh": "whoosh",
            "siren": "whoosh", "riser": "whoosh", "typing": "click"}


def playable_sounds() -> set[str] | None:
    """Names the installed sound renderer can play, or None when it does not list them."""

    try:
        from app.media import sfx
    except Exception:  # pragma: no cover - a renderer without a registry plays every name it knows
        return None
    # Voice v2's renderer plays every contract name (SOUND_NAMES) but keeps SOUNDS to the
    # three basic generators; counting only SOUNDS would double every semantic sound.
    names = set(getattr(sfx, "SOUNDS", {})) | set(getattr(sfx, "SOUND_NAMES", ()))
    return {str(name) for name in names}


def stand_ins(events: list[tuple[float, str]]) -> list[tuple[float, str]]:
    playable = playable_sounds()
    if playable is None:
        return []
    extra: list[tuple[float, str]] = []
    for at, name in events:
        stand_in = STAND_IN.get(name)
        if name in playable or stand_in not in playable:
            continue
        if name == "typing":
            extra += [(at + step * 0.13, "click") for step in range(10)]
        else:
            extra.append((at, stand_in))
    return extra


CUT_LEAD = 0.3  # s before a cut that a sound still reads as the cut's own
CUT_COVER = 0.75  # s into the incoming shot: its opening sound is the cut's sound


def cut_covered(events: list[tuple[float, str]], cut: float, audible: set[str] | None) -> bool:
    """True when something audible plays from just before the cut to CUT_COVER after it."""

    return any(-CUT_LEAD < at - cut < CUT_COVER and (audible is None or name in audible) for at, name in events)


def sound_events(shots: list[Shot]) -> list[tuple[float, str]]:
    """(time, name) sound events, names only from motion.SFX_NAMES (CONTRACTS section 3)."""

    events: list[tuple[float, str]] = []
    if not shots:
        return events
    reel = reel_of(shots[0])
    if shots[0].kind in HOOKS:
        events += motion.starter_sfx(reel.starter, shots[0].line.start)
    for shot in shots:
        start = shot.line.start
        spec = shot.spec
        kind, stage = shot.kind, shot.stage
        if kind == "countdown_item":
            events.append((start + 0.45, "cash" if int(spec.get("rank", 0) or 0) == 1 else "pop"))
        elif kind == "market_bar":
            events.append((start + 0.65, "ding" if float(spec.get("pct") or 0) >= 0 else "pop"))
        elif kind == "proof":
            events += [(start + 0.35, "swoosh"), (start + 1.15, "pop")]
        elif kind == "facts":
            events.append((start + 0.1, "pop"))
        elif kind == "tip":
            events.append((start + 0.05, "pop"))
        elif kind == "tier_board" and int(spec.get("stage", 0) or 0) > 0 and not spec.get("final"):
            row = spec.get("rows", [])[int(spec["stage"]) - 1] if int(spec["stage"]) - 1 < len(spec.get("rows", [])) else {}
            for index, _member in enumerate(row.get("members", [])[:3]):
                events.append((start + 0.1 + index * 0.18, "pop"))
        elif kind == "chat" and shot.index > 0:
            if stage == "question":
                events.append((start + 0.35, "notify"))
            elif stage == "bad":
                events.append((start + 0.4, "buzzer"))
            elif stage == "good":
                events.append((start + 0.4, "ding"))
        elif kind == "hack" and shot.index > 0:
            if stage == "before":
                events.append((start + 0.1, "click"))
            elif stage == "edit":
                events.append((start + 0.15, "typing"))
                events.append((start + 1.45, "ding"))
            elif stage == "explain":
                events.append((start + 0.1, "pop"))
        elif kind == "redline" and shot.index > 0:
            if stage == "weak":
                events.append((start + 0.1, "buzzer"))
            elif stage == "strong":
                events.append((start + 0.35, "typing"))
                events.append((start + 1.8, "ding"))
        if is_close(shot):
            delay = end_card_seconds(shot) if kind == "cta" and reel.fmt == "job_alert" else 0.0
            events.append((start + delay + 0.05, "pop"))
        for mark in spec.get("sfx") or []:
            if isinstance(mark, dict) and mark.get("name") in motion.SFX_NAMES:
                try:
                    offset = float(mark.get("at", 0.0))
                except (TypeError, ValueError):
                    continue
                if math.isfinite(offset):  # json allows NaN/Infinity; never let one fail a render
                    events.append((start + max(0.0, offset), str(mark["name"])))
    for mark in reel.interrupts:
        if mark.sfx:
            events.append((mark.at, mark.sfx))
        elif mark.kind == "shake":
            events.append((mark.at, "buzzer"))
    events += stand_ins(events)
    # A shot that opens with its own sound (the cash register as the pay lands, the
    # buzzer on the bad answer) needs nothing on its cut. Only a cut that would stay
    # silent gets a soft whoosh, never a whoosh plus a second hit a moment later.
    audible = playable_sounds()
    for shot in shots[1:]:
        if not cut_covered(events, shot.line.start, audible):
            events.append((shot.line.start, "whoosh"))
    seen, unique = set(), []
    for at, name in sorted(events):
        key = (round(at, 2), name)
        if name in motion.SFX_NAMES and key not in seen and at >= 0:
            seen.add(key)
            unique.append((at, name))
    return unique


# ----------------------------------------------------------------- render --


def build_reel(settings: Settings, script_row: dict, work_dir: Path):
    """Voice, shots and the shared reel context for a script (no video encoded)."""

    from app.utils import json_loads

    meta = json_loads(script_row.get("metadata_json"), default={}) or {}
    script_text = script_row["full_script"]
    lines = [line.strip() for line in script_text.splitlines() if line.strip()]
    seed = int(hash_text(script_text)[:8], 16) % 1000
    variant = meta.get("variant") if isinstance(meta.get("variant"), dict) else {}
    # Voice v2: scene roles and speakers, the voice experiment arm, dialogue voices and voice-free mode.
    voice = synthesize_timed_lines(
        lines, work_dir, "voiceover", settings,
        scenes=meta.get("scenes"), voice=variant.get("voice"), voices=meta.get("voices"), voice_mode=meta.get("voice_mode"),
    )
    specs = [dict(spec) for spec in (meta.get("scenes") or []) if isinstance(spec, dict)]
    fmt = str(meta.get("format") or "")
    first = specs[0] if specs else {}
    reel = Reel(
        fmt=fmt,
        meta=meta,
        seed=seed,
        handle=normalize_handle(getattr(settings, "brand_handle", "")),
        starter=choose_starter(fmt, first, meta.get("variant") if isinstance(meta.get("variant"), dict) else {}),
        headline=frame_copy.headline_for(fmt, specs, str(meta.get("hook_id", ""))),
        series=frame_copy.series_for(fmt, str(meta.get("series") or first.get("series") or "")),
        cover_text=str(meta.get("cover_text") or "").strip() or frame_copy.cover_text_for(fmt, specs, str(meta.get("hook_id", ""))),
        loop=bool(meta.get("loop") or first.get("loop")),
        duration=voice.duration,
    )
    reel.cover_text = " ".join(reel.cover_text.split()[:4])
    shots = []
    for index, line in enumerate(voice.lines):
        spec = specs[index] if index < len(specs) else (specs[-1] if specs else {"kind": "tip", "text": line.text})
        shots.append(Shot(dict(spec), line, index, reel=reel))
    reel.shots = shots
    prepare_assets(shots, settings, work_dir)
    settle = motion.SETTLED_MS.get(reel.starter, 300) / 1000 + 0.3
    reel.interrupts = motion.plan_interrupts(voice.lines, [s.spec for s in shots], reveal_lines(shots),
                                             quiet=[(0.0, settle)], duration=voice.duration)
    return reel, shots, voice


def check_frame0(shots: list[Shot], seed: int) -> tuple[Image.Image, dict]:
    with frame_qa.recording() as recorder:
        frame = compose(shots, 0, 0.0, seed)
    shots[0].assets["qa_records"] = recorder.records
    return frame, frame_qa.frame0_check(frame, shots[0])


def render_cover(shots: list[Shot], seed: int, path: Path) -> Path | None:
    if not shots:
        return None
    reel = reel_of(shots[0])
    at = shots[0].line.start + motion.SETTLED_MS.get(reel.starter, 300) / 1000 + 0.6
    reel.cover_mode = True
    try:
        frame = draw_shot(shots[0], at, seed)
    finally:
        reel.cover_mode = False
    return save_cover(frame, path)


def render_studio(settings: Settings, script_row: dict, output_root: Path) -> RenderArtifact:
    from app.media.reel_renderer import AUDIO_INPUT_FLAGS, MP4_FLAGS, mix_audio, spec_video_flags, write_word_srt
    from app.media.sfx import render_sfx_track
    from app.media.voice import voice_arm  # Voice v2

    from app.utils import json_loads

    meta = json_loads(script_row.get("metadata_json"), default={}) or {}
    script_text = script_row["full_script"]
    slug = slugify(f"{script_row['id']}-{hash_text(script_text)[:10]}")
    work_dir = ensure_directory(output_root / slug)
    final_path = output_root / f"{slug}.mp4"
    variant = meta.get("variant") or {}
    updates = {}
    if variant.get("voice_speed"):
        updates["kokoro_speed"] = float(variant["voice_speed"])
    if variant.get("music_db") is not None:
        updates["music_bed_volume_db"] = float(variant["music_db"])
    if updates:
        settings = settings.model_copy(update=updates)
    CAPTION_SIZE[0] = int(variant.get("caption_size") or 78)
    reel, shots, voice = build_reel(settings, script_row, work_dir)
    seed = reel.seed
    if "voice" in variant:  # learning credits the voice that actually ran (e.g. Kokoro after a fallback)
        variant = {**variant, "voice": voice_arm(voice.engine)}
    sfx = render_sfx_track(sound_events(shots), voice.duration, work_dir / "sfx.wav", seed=seed) if settings.sound_effects else None
    audio = mix_audio(settings, voice, work_dir, seed, sfx)
    subtitles = write_word_srt(voice.lines, work_dir / "captions.srt")

    # Frame-0 QA is soft in production: it is logged and stored, never blocks a post.
    try:
        _frame0, check = check_frame0(shots, seed)
    except Exception as exc:  # pragma: no cover - QA must never break a render
        check = {"passed": False, "issues": [f"check failed: {type(exc).__name__}"], "metrics": {}}
    if not check["passed"]:
        LOG.warning("Frame-0 check (%s): %s", reel.fmt or "studio", "; ".join(check["issues"])[:400])
    cover_path = None
    try:
        cover_path = render_cover(shots, seed, work_dir / "cover.jpg")
    except Exception as exc:  # pragma: no cover - the cover is optional; thumb_offset stays the fallback
        LOG.warning("Cover render failed: %s", str(exc)[:200])

    fps = settings.render_fps
    total = int(math.ceil(voice.duration * fps))
    command = [
        settings.ffmpeg_binary, "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(fps),
        "-i", "-", *AUDIO_INPUT_FLAGS, "-i", str(audio), "-map", "0:v", "-map", "1:a", "-c:v", "libx264",
        "-preset", "veryfast", "-crf", "19", "-pix_fmt", "yuv420p", "-profile:v", "high", *spec_video_flags(fps),
        "-c:a", "copy", "-shortest", *MP4_FLAGS, str(final_path),
    ]
    process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    index = 0
    try:
        for number in range(total):
            t = number / fps
            while index < len(shots) - 1 and t >= shots[index].line.end:
                index += 1
            frame = compose(shots, index, t, seed).convert("RGB")
            assert process.stdin is not None
            process.stdin.write(frame.tobytes())
    finally:
        if process.stdin:
            process.stdin.close()
        stderr = process.stderr.read().decode("utf-8", "ignore") if process.stderr else ""
        code = process.wait()
    if code != 0:
        raise RuntimeError(f"ffmpeg encode failed: {stderr[-800:]}")
    metadata = {
        "tts_engine": voice.engine,
        "work_dir": str(work_dir),
        "thumb_offset_ms": int(shots[0].line.start * 1000) + motion.SETTLED_MS.get(reel.starter, 300) if shots else 300,
        "scenes": [shot.kind for shot in shots],
        "style": f"studio:{meta.get('format', '')}",
        "variant": variant,
        "world": shots[0].world.name if shots else "classic",
        "frame0_starter": reel.starter,
        "headline": reel.headline,
        "frame0_check": {"passed": bool(check["passed"]), "issues": list(check["issues"])},
        # Voice v2
        "voice_mode": "none" if voice.engine == "none" else "tts",
    }
    if getattr(voice, "stats", None):
        metadata["voice_stats"] = voice.stats
    if cover_path:
        metadata["cover_path"] = str(cover_path)
    if reel.rejections:
        metadata["asset_rejections"] = reel.rejections
    return RenderArtifact(
        script_id=script_row["id"],
        provider="studio",
        video_path=final_path,
        audio_path=voice.path,
        subtitle_path=subtitles,
        duration_seconds=voice.duration,
        metadata=metadata,
        fallback_used=False,
    )


# Show segments add their scene drawers from app/media/drawers/ (imported last: they use the names above).
from app.media import drawers as _drawers  # noqa: E402

_drawers.load_all()
