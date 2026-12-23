"""Visual worlds: the palette, type and moving background a reel is drawn in.

Every reel used to sit on the same purple gradient, which the feed learns to skip.
Each format now gets its own world, so the look changes with the content:

- classic  the original purple gradient, glow and grid (scripts without a world),
           with Anton headlines
- alert    near-black with a slow red vignette pulse and film grain; Anton
           headlines, yellow numbers, red pills. Pay and job formats.
- paper    cream paper with grain that drifts; an editorial serif (Newsreader),
           ink, highlighter and red marker. Resume formats.
- phone    a light phone UI surface over a soft drifting wash; Inter, chat
           bubbles and a browser bar. Chat and search formats.

Backgrounds are built once per reel (numpy, then cached) and only cropped or
copied per frame, so a world costs about the same per frame as the old gradient.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

W, H = 1080, 1920
CX = 520
# Kept in a subfolder: the older card renderer picks the first *.ttf in assets/fonts.
FONT_DIR = Path(__file__).resolve().parents[2] / "assets" / "fonts" / "kit"
FONT_FILES = {
    "anton": "Anton-Regular.ttf",
    "inter": "Inter-Variable.ttf",
    "newsreader": "Newsreader-Variable.ttf",
    "jetbrains": "JetBrainsMono-Bold.ttf",  # code in the show's OA segment
}
WORLD_NAMES = ("classic", "alert", "paper", "phone")

RGB = tuple[int, int, int]


# ------------------------------------------------------------------- type --


def _montserrat(size: int, weight: int) -> ImageFont.FreeTypeFont:
    from app.media.reel_renderer import font as base_font

    return base_font(size, weight)


@lru_cache(maxsize=512)
def face(family: str, size: int, weight: int = 800) -> ImageFont.FreeTypeFont:
    """A cached font. Unknown or missing families fall back to Montserrat."""

    size = max(int(size), 1)
    if family not in FONT_FILES:
        return _montserrat(size, weight)
    path = FONT_DIR / FONT_FILES[family]
    try:
        loaded = ImageFont.truetype(str(path), size=size)
    except OSError:
        return _montserrat(size, weight)
    try:
        axes = loaded.get_variation_axes()
    except Exception:  # static font (Anton)
        return loaded
    values = []
    for axis in axes:
        name = axis["name"].decode("ascii", "ignore") if isinstance(axis["name"], bytes) else str(axis["name"])
        lowered = name.lower()
        if "weight" in lowered:
            value = weight
        elif "optical" in lowered:
            value = size * 0.75  # px to the nominal point size the axis expects
        else:
            value = axis["default"]
        values.append(max(axis["minimum"], min(axis["maximum"], value)))
    try:
        loaded.set_variation_by_axes(values)
    except Exception:
        pass
    return loaded


# ---------------------------------------------------------------- palette --


@dataclass(frozen=True)
class World:
    name: str
    bg: RGB  # dominant background colour (what text is checked against)
    ink: RGB  # main text on the background
    sub: RGB  # secondary text on the background (>= 4.5:1)
    accent: RGB  # numbers and highlights
    on_accent: RGB
    brand: RGB  # chips and pills
    on_brand: RGB
    alert: RGB
    good: RGB
    card: RGB
    card_ink: RGB
    card_sub: RGB
    card_line: RGB
    display: tuple[str, int]  # headline family and weight
    text: tuple[str, int]  # UI and body text
    number: tuple[str, int]  # big numbers
    upper: bool  # headlines set in capitals
    align: str  # "center" or "left"
    headline_size: int
    headline_stroke: int = 0
    highlight: RGB | None = None  # highlighter swipe behind a headline word
    caption: dict = field(default_factory=dict)

    def font(self, role: str, size: int, weight: int | None = None) -> ImageFont.FreeTypeFont:
        family, default = {"display": self.display, "number": self.number}.get(role, self.text)
        return face(family, size, weight or default)


WORLDS: dict[str, World] = {
    "classic": World(
        name="classic",
        bg=(16, 11, 36),
        ink=(255, 255, 255),
        sub=(178, 172, 208),
        accent=(255, 216, 77),
        on_accent=(20, 18, 32),
        brand=(139, 92, 246),
        on_brand=(255, 255, 255),
        alert=(239, 68, 68),
        good=(34, 197, 94),
        card=(36, 27, 74),
        card_ink=(255, 255, 255),
        card_sub=(190, 184, 222),
        card_line=(72, 60, 124),
        display=("anton", 400),
        text=("montserrat", 800),
        number=("montserrat", 900),
        upper=True,
        align="center",
        headline_size=144,
        caption={"family": "montserrat", "weight": 900, "fill": (255, 255, 255), "active": (255, 216, 77),
                 "stroke": 9, "stroke_fill": (0, 0, 0), "box": None, "upper": False},
    ),
    "alert": World(
        name="alert",
        bg=(10, 10, 10),
        ink=(255, 255, 255),
        sub=(163, 163, 163),
        accent=(255, 214, 10),
        on_accent=(10, 10, 10),
        brand=(255, 59, 48),
        on_brand=(255, 255, 255),
        alert=(255, 59, 48),
        good=(48, 209, 88),
        card=(22, 22, 22),
        card_ink=(255, 255, 255),
        card_sub=(163, 163, 163),
        card_line=(48, 48, 48),
        display=("anton", 400),
        text=("inter", 700),
        number=("anton", 400),
        upper=True,
        align="center",
        headline_size=144,
        caption={"family": "inter", "weight": 900, "fill": (255, 255, 255), "active": (255, 214, 10),
                 "stroke": 8, "stroke_fill": (0, 0, 0), "box": None, "upper": False},
    ),
    "paper": World(
        name="paper",
        bg=(246, 241, 231),
        ink=(17, 17, 17),
        sub=(74, 69, 64),
        accent=(255, 225, 77),
        on_accent=(17, 17, 17),
        brand=(17, 17, 17),
        on_brand=(246, 241, 231),
        alert=(229, 56, 59),
        good=(30, 123, 70),
        card=(255, 255, 255),
        card_ink=(17, 17, 17),
        card_sub=(87, 83, 78),
        card_line=(222, 216, 204),
        display=("newsreader", 800),
        text=("inter", 600),
        number=("newsreader", 800),
        upper=False,
        align="left",
        headline_size=134,
        highlight=(255, 225, 77),
        caption={"family": "inter", "weight": 800, "fill": (17, 17, 17), "active": (17, 17, 17),
                 "stroke": 0, "stroke_fill": (0, 0, 0), "box": (255, 225, 77), "upper": False},
    ),
    "phone": World(
        name="phone",
        bg=(242, 242, 247),
        ink=(11, 11, 15),
        sub=(99, 99, 104),
        accent=(10, 132, 255),
        on_accent=(255, 255, 255),
        brand=(10, 132, 255),
        on_brand=(255, 255, 255),
        alert=(255, 59, 48),
        good=(52, 199, 89),
        card=(255, 255, 255),
        card_ink=(11, 11, 15),
        card_sub=(99, 99, 104),
        card_line=(229, 229, 234),
        display=("inter", 800),
        text=("inter", 500),
        number=("inter", 800),
        upper=False,
        align="left",
        headline_size=132,
        caption={"family": "inter", "weight": 800, "fill": (11, 11, 15), "active": (255, 255, 255),
                 "stroke": 0, "stroke_fill": (0, 0, 0), "box": (255, 255, 255), "upper": False},
    ),
}


def get_world(name: str | None) -> World:
    return WORLDS.get(str(name or "classic"), WORLDS["classic"])


def resolve_world(spec: dict | None, meta: dict | None) -> World:
    """Scene override, then the script's world; anything else is classic."""

    for source in (spec or {}, meta or {}):
        name = source.get("world") if isinstance(source, dict) else None
        if name in WORLDS:
            return WORLDS[name]
    return WORLDS["classic"]


# ------------------------------------------------------------- backgrounds --


def _smooth(values: np.ndarray, low: float, high: float) -> np.ndarray:
    x = np.clip((values - low) / max(high - low, 1e-6), 0.0, 1.0)
    return x * x * (3 - 2 * x)


def _field(width: int, height: int, cx: float, cy: float, sx: float, sy: float) -> np.ndarray:
    ys, xs = np.mgrid[0:height, 0:width].astype(np.float32)
    return np.sqrt(((xs - cx) / sx) ** 2 + ((ys - cy) / sy) ** 2)


def _upsample(small: np.ndarray, size: tuple[int, int]) -> np.ndarray:
    image = Image.fromarray(np.clip(small, 0, 255).astype(np.uint8))
    return np.asarray(image.resize(size, Image.BICUBIC), dtype=np.float32)


@lru_cache(maxsize=4)
def _classic_strip(seed: int) -> Image.Image:
    import random

    rng = random.Random(seed)
    strip = Image.new("RGB", (W, H + 600), (12, 9, 26))
    draw = ImageDraw.Draw(strip)
    for y in range(0, H + 600, 6):
        mix = y / (H + 600)
        draw.rectangle([0, y, W, y + 6], fill=(int(16 - 8 * mix), int(11 - 6 * mix), int(36 - 20 * mix)))
    glow = Image.new("RGB", strip.size, (0, 0, 0))
    gdraw = ImageDraw.Draw(glow)
    for _ in range(5):
        x, y, r = rng.randint(-100, W + 100), rng.randint(0, H + 600), rng.randint(260, 520)
        color = rng.choice([(110, 52, 230), (40, 90, 230), (180, 60, 200)])
        gdraw.ellipse([x - r, y - r, x + r, y + r], fill=color)
    glow = glow.filter(ImageFilter.GaussianBlur(160))
    strip = ImageChops.add(strip, ImageChops.multiply(glow, Image.new("RGB", glow.size, (110, 110, 110))))
    grid = ImageDraw.Draw(strip)
    for x in range(0, W, 90):
        grid.line([(x, 0), (x, H + 600)], fill=(30, 26, 52), width=1)
    for y in range(0, H + 600, 90):
        grid.line([(0, y), (W, y)], fill=(30, 26, 52), width=1)
    return strip.convert("RGBA")


ALERT_PHASES = 12
ALERT_PERIOD = 2.4  # seconds for one vignette pulse


@lru_cache(maxsize=1)
def _alert_layers(seed: int) -> tuple[np.ndarray, np.ndarray]:
    """Base (radial lift on near-black) and the red edge mask, at full size."""

    small_w, small_h = W // 8, H // 8
    d = _field(small_w, small_h, CX / 8, 860 / 8, small_w * 0.62, small_h * 0.55)
    lift = 15.0 * (1.0 - _smooth(d, 0.0, 1.15))
    base_small = np.repeat((10.0 + lift)[..., None], 3, axis=2)
    base = _upsample(base_small, (W, H))
    edge = _smooth(_field(small_w, small_h, small_w / 2, small_h / 2, small_w * 0.5, small_h * 0.5), 0.62, 1.42)
    mask = _upsample(edge * 255.0, (W, H)) / 255.0
    return base, mask


@lru_cache(maxsize=ALERT_PHASES + 2)
def _alert_phase(seed: int, phase: int) -> Image.Image:
    base, mask = _alert_layers(seed)
    pulse = 0.5 + 0.5 * math.sin(2 * math.pi * phase / ALERT_PHASES)
    strength = (0.08 + 0.09 * pulse) * mask[..., None]
    red = np.array([255.0, 59.0, 48.0], dtype=np.float32)
    rng = np.random.default_rng(seed * 101 + phase)
    grain = rng.normal(0.0, 3.2, size=(H, W, 1)).astype(np.float32)
    pixels = base * (1 - strength) + red * strength + grain
    return Image.fromarray(np.clip(pixels, 0, 255).astype(np.uint8), "RGB").convert("RGBA")


PAPER_EXTRA = 260


@lru_cache(maxsize=2)
def _paper_strip(seed: int) -> Image.Image:
    rng = np.random.default_rng(seed + 7)
    height = H + PAPER_EXTRA
    cream = np.array([246.0, 241.0, 231.0], dtype=np.float32)
    mottle = rng.normal(0.0, 1.0, size=(height // 24 + 2, W // 24 + 2)).astype(np.float32)
    mottle_img = Image.fromarray(np.clip(128 + mottle * 40, 0, 255).astype(np.uint8), "L")
    mottle_img = mottle_img.resize((W, height), Image.BICUBIC).filter(ImageFilter.GaussianBlur(18))
    mottle = (np.asarray(mottle_img, dtype=np.float32) - 128.0) / 40.0
    grain = rng.normal(0.0, 2.4, size=(height, W)).astype(np.float32)
    fibers = np.zeros((height, W), dtype=np.float32)
    for _ in range(90):  # short faint fibres, like recycled paper
        x0, y0 = rng.integers(0, W), rng.integers(0, height)
        length, angle = rng.integers(20, 70), rng.uniform(0, math.pi)
        for step in range(int(length)):
            x = int(x0 + step * math.cos(angle))
            y = int(y0 + step * math.sin(angle))
            if 0 <= x < W and 0 <= y < height:
                fibers[y, x] -= 7.0
    shade = 1.0 - 0.05 * _smooth(_field(W // 8, height // 8, W / 16, height / 16, W / 16, height / 16), 0.7, 1.5)
    shade = _upsample(shade * 255.0, (W, height)) / 255.0
    luma = mottle * 3.2 + grain + fibers
    pixels = cream[None, None, :] * shade[..., None] + luma[..., None]
    return Image.fromarray(np.clip(pixels, 0, 255).astype(np.uint8), "RGB").convert("RGBA")


PHONE_EXTRA = 420


@lru_cache(maxsize=2)
def _phone_strip(seed: int) -> Image.Image:
    rng = np.random.default_rng(seed + 11)
    height = H + PHONE_EXTRA
    small_w, small_h = W // 10, height // 10
    pixels = np.ones((small_h, small_w, 3), dtype=np.float32) * np.array([242.0, 242.0, 247.0])
    tints = [(206, 222, 255), (232, 214, 252), (204, 238, 232), (255, 228, 214)]
    ys, xs = np.mgrid[0:small_h, 0:small_w].astype(np.float32)
    for index in range(5):
        cx, cy = rng.uniform(0, small_w), rng.uniform(0, small_h)
        radius = rng.uniform(small_w * 0.35, small_w * 0.6)
        weight = np.exp(-(((xs - cx) ** 2 + (ys - cy) ** 2) / (2 * radius**2)))
        tint = np.array(tints[index % len(tints)], dtype=np.float32)
        pixels = pixels * (1 - 0.55 * weight[..., None]) + tint * 0.55 * weight[..., None]
    full = _upsample(pixels, (W, height))
    grain = rng.normal(0.0, 1.1, size=(height, W, 1)).astype(np.float32)
    return Image.fromarray(np.clip(full + grain, 0, 255).astype(np.uint8), "RGB").convert("RGBA")


def background(world: World | str, seed: int, t: float) -> Image.Image:
    """A fresh RGBA frame of the world's moving background at time t."""

    world = get_world(world) if isinstance(world, str) else world
    if world.name == "alert":
        phase = int((t % ALERT_PERIOD) / ALERT_PERIOD * ALERT_PHASES) % ALERT_PHASES
        return _alert_phase(seed % 1000, phase).copy()
    if world.name == "paper":
        offset = int(PAPER_EXTRA / 2 + (PAPER_EXTRA / 2 - 10) * math.sin(t / 7.0))
        return _paper_strip(seed % 1000).crop((0, offset, W, offset + H))
    if world.name == "phone":
        offset = int(PHONE_EXTRA / 2 + (PHONE_EXTRA / 2 - 10) * math.sin(t / 5.0))
        return _phone_strip(seed % 1000).crop((0, offset, W, offset + H))
    offset = int(300 + 260 * math.sin(t / 6.0))
    return _classic_strip(seed).crop((0, offset, W, offset + H))
