"""The intern: the account's recurring 2D cartoon mascot, drawn in code with Pillow.

Faceless reels lose viewers in the first seconds because nobody is there. A
stylized cartoon drawn by code gives the account a face without faking a human
or using generated imagery. "The intern" is a gender-neutral college student
with a jaw-length bob, in a hoodie with an intern badge on a lanyard, drawn as a
flat vector sticker: bold ink outlines, flat fills with one soft shade, a white
die-cut border, and big expressive eyes and brows.

How it is drawn
- Every part is a vector path in design units: x from the character's center
  line, y downward with the soles at y = 668. One unit is 0.905 px at scale 1,
  which leaves headroom above the hair for effects like the shock lines.
- Parts are painted back to front, each with its own ink outline, on a canvas
  2-3x larger than the output, then box-reduced for smooth anti-aliased edges.
- The white sticker border is the silhouette grown by blur and threshold, which
  rounds it like a die-cut sticker. A soft drop shadow sits under it.
- Rendered poses go into an LRU cache, so a format that composites the mascot
  on every frame pays the drawing cost once per distinct pose.

Animation helpers for formats: ``mouth_at`` (lip sync from ``TimedWord``
timings), ``blink_at``, ``idle_offset``, ``pop_scale``, and ``draw_mascot``,
which combines them at the standard placement: the lower-left third of the
reel, clear of Instagram's buttons on the right.
"""

from __future__ import annotations

import math
import random
import re
import threading
import zlib
from collections import OrderedDict
from dataclasses import dataclass, fields, replace
from functools import lru_cache
from statistics import NormalDist
from typing import Mapping, Sequence

from PIL import Image, ImageChops, ImageDraw, ImageFilter

from app.media.voice import TimedWord

RGB = tuple[int, int, int]
Point = tuple[float, float]

EXPRESSIONS: tuple[str, ...] = (
    "neutral",
    "shocked",
    "smug",
    "crying",
    "sweating",
    "side_eye",
    "happy",
    "thinking",
    "dead_inside",
)
MOUTHS: tuple[str, ...] = ("closed", "small", "open", "wide", "o")
PROPS: tuple[str | None, ...] = (None, "laptop", "phone", "coffee", "resume")

#: Mouth to show for a reaction without speech (no words to lip-sync to).
REST_MOUTHS: dict[str, str] = {
    "neutral": "closed",
    "shocked": "o",
    "smug": "closed",
    "crying": "open",
    "sweating": "closed",
    "side_eye": "closed",
    "happy": "open",
    "thinking": "closed",
    "dead_inside": "closed",
}

#: Loose names a script might use, mapped to an expression (see resolve_expression).
#: Keys are normalized: lower case, with spaces and hyphens as underscores.
EXPRESSION_ALIASES: dict[str, str] = {
    "sideeye": "side_eye",
    "suspicious": "side_eye",
    "skeptical": "side_eye",
    "surprised": "shocked",
    "shock": "shocked",
    "wow": "shocked",
    "confident": "smug",
    "proud": "smug",
    "sad": "crying",
    "cry": "crying",
    "nervous": "sweating",
    "anxious": "sweating",
    "stressed": "sweating",
    "excited": "happy",
    "joy": "happy",
    "think": "thinking",
    "confused": "thinking",
    "tired": "dead_inside",
    "deadpan": "dead_inside",
    "dead": "dead_inside",
    "bored": "dead_inside",
}

#: Loose prop names a script might use, mapped to a prop (see resolve_prop).
PROP_ALIASES: dict[str, str] = {
    "paper": "resume",
    "cv": "resume",
    "résumé": "resume",
    "computer": "laptop",
    "cellphone": "phone",
    "mobile": "phone",
    "smartphone": "phone",
    "mug": "coffee",
    "cup": "coffee",
}

#: Size of every pose image at scale 1. All poses at one scale share a size and a
#: feet point, so swapping poses never makes the character jump.
BASE_SIZE: tuple[int, int] = (600, 700)
#: Where the soles touch the ground inside the image at scale 1.
FEET_POINT: Point = (300.0, 662.0)
#: Design units: x from the center line, y down from the hair top region, soles at
#: y = 668. One unit is _UNIT px at scale 1, which leaves headroom for the hair
#: tuft and effects above the head.
_UNIT = 0.905
_SOLE_Y = 668.0

#: Standard placement on a 1080x1920 reel: feet at (300, 1400), so the character
#: fills about x 140-460 and y 980-1400, the lower-left third, clear of
#: Instagram's buttons at x > 940. Studio captions sit at y ~1370, over the feet,
#: so a format showing both draws its captions after the mascot (or moves them).
STANDARD_SCALE = 0.65
STANDARD_FEET: Point = (300.0, 1400.0)
STANDARD_BOX: tuple[int, int, int, int] = (140, 980, 460, 1400)

OUTLINE = 7.0  # ink outline width at scale 1
BORDER = 10.0  # white sticker border outside the ink, at scale 1


# ------------------------------------------------------------------ palette --


@dataclass(frozen=True)
class Palette:
    """The intern's colors. Each ``*_shade`` is the same hue, darker and cooler."""

    ink: RGB = (28, 22, 46)
    sticker: RGB = (255, 255, 255)
    skin: RGB = (243, 190, 150)
    skin_shade: RGB = (222, 152, 118)
    blush: RGB = (247, 136, 128)
    hair: RGB = (52, 38, 62)
    hair_shade: RGB = (36, 26, 46)
    hair_shine: RGB = (98, 80, 120)
    hoodie: RGB = (108, 84, 250)
    hoodie_shade: RGB = (84, 62, 214)
    hoodie_dark: RGB = (64, 46, 176)
    pants: RGB = (46, 52, 78)
    pants_shade: RGB = (34, 38, 60)
    shoes: RGB = (252, 252, 255)
    shoe_shade: RGB = (212, 214, 230)
    sole: RGB = (255, 94, 80)
    lanyard: RGB = (255, 204, 51)
    badge: RGB = (255, 255, 255)
    badge_band: RGB = (255, 94, 80)
    sclera: RGB = (255, 255, 255)
    iris: RGB = (34, 26, 58)
    iris_glow: RGB = (96, 80, 168)
    mouth: RGB = (110, 28, 52)
    tongue: RGB = (255, 122, 136)
    teeth: RGB = (255, 255, 255)
    tear: RGB = (104, 196, 255)
    sweat: RGB = (150, 218, 255)
    accent: RGB = (255, 204, 51)
    gloom: RGB = (122, 110, 168)
    cloud: RGB = (150, 146, 178)
    metal: RGB = (214, 219, 232)
    metal_shade: RGB = (172, 178, 202)
    paper: RGB = (255, 255, 255)
    paper_line: RGB = (200, 204, 220)
    phone: RGB = (44, 46, 66)
    phone_case: RGB = (255, 94, 80)
    cup: RGB = (255, 255, 255)
    cup_sleeve: RGB = (198, 140, 94)
    cup_lid: RGB = (64, 56, 74)
    shadow: RGB = (16, 12, 28)
    shadow_alpha: int = 70  # 0 disables the drop shadow
    border: float = BORDER  # 0 disables the sticker border

    def key(self) -> tuple:
        """A hashable identity of every color, for caches."""

        return tuple(getattr(self, item.name) for item in fields(self))


def _shade(color: RGB, k: float) -> RGB:
    """A darker, slightly cooler version of ``color``."""

    r, g, b = (c * k for c in color)
    return (int(r * 0.96), int(g * 0.97), int(min(255.0, b * 1.04 + 6)))


def _hoodie(color: RGB) -> dict[str, RGB]:
    return {"hoodie": color, "hoodie_shade": _shade(color, 0.82), "hoodie_dark": _shade(color, 0.66)}


PALETTES: dict[str, Palette] = {
    "violet": Palette(),
    "cobalt": Palette(**_hoodie((58, 104, 255))),
    "tangerine": Palette(**_hoodie((255, 124, 48)), sole=(58, 104, 255), badge_band=(58, 104, 255), lanyard=(40, 40, 60)),
    "mint": Palette(**_hoodie((36, 186, 138)), lanyard=(255, 94, 80)),
}
DEFAULT_PALETTE = "violet"


def resolve_palette(palette: Palette | str | Mapping[str, object] | None) -> Palette:
    """Return a Palette from a Palette, a name in PALETTES, a dict of overrides, or None.

    A dict that sets ``hoodie`` without its shades gets matching shades derived
    from it. Unknown names or fields raise ValueError.
    """

    if palette is None:
        return PALETTES[DEFAULT_PALETTE]
    if isinstance(palette, Palette):
        return palette
    if isinstance(palette, str):
        if palette not in PALETTES:
            raise ValueError(f"unknown mascot palette {palette!r}; known: {sorted(PALETTES)}")
        return PALETTES[palette]
    overrides = {name: (tuple(value) if isinstance(value, (list, tuple)) else value) for name, value in dict(palette).items()}
    unknown = set(overrides) - {item.name for item in fields(Palette)}
    if unknown:
        raise ValueError(f"unknown palette fields: {sorted(unknown)}")
    if "hoodie" in overrides:
        for name, value in _hoodie(overrides["hoodie"]).items():  # type: ignore[arg-type]
            overrides.setdefault(name, value)
    return replace(PALETTES[DEFAULT_PALETTE], **overrides)


def _name_key(name: object) -> str:
    """Lower case, trimmed, with runs of spaces and hyphens as one underscore ("Side-Eye" -> "side_eye")."""

    return re.sub(r"[\s\-]+", "_", str(name or "").strip().lower())


def resolve_expression(name: str | None) -> str:
    """Map a loose expression name from a script to one of EXPRESSIONS ("neutral" if unknown)."""

    key = _name_key(name)
    if key in EXPRESSIONS:
        return key
    return EXPRESSION_ALIASES.get(key, "neutral")


def resolve_prop(name: str | None) -> str | None:
    """Map a loose prop name from a script to one of PROPS (None if empty or unknown)."""

    key = _name_key(name)
    if key in PROPS:
        return key
    return PROP_ALIASES.get(key)


# ----------------------------------------------------------------- geometry --


class _Pts(list):
    """Points of a path plus its corner points, which get round joins when stroked."""

    __slots__ = ("corners",)

    def __init__(self, points: Sequence[Point] = (), corners: Sequence[Point] = ()) -> None:
        super().__init__(points)
        self.corners = list(corners)


def _ellipse(cx: float, cy: float, rx: float, ry: float, n: int = 40) -> list[Point]:
    step = 2 * math.pi / n
    return [(cx + rx * math.cos(i * step), cy + ry * math.sin(i * step)) for i in range(n)]


def _blob(cx: float, cy: float, rx: float, top: float, bottom: float, p_top: float = 2.4, p_bottom: float = 2.2, n: int = 72) -> list[Point]:
    """A superellipse with its own radius and squareness for the upper and lower half."""

    points = []
    for i in range(n):
        a = 2 * math.pi * i / n
        c, s = math.cos(a), math.sin(a)
        lower = s > 0
        e = 2.0 / (p_bottom if lower else p_top)
        ry = bottom if lower else top
        points.append((cx + rx * math.copysign(abs(c) ** e, c), cy + ry * math.copysign(abs(s) ** e, s)))
    return points


def _cubic(p0: Point, p1: Point, p2: Point, p3: Point, n: int = 9) -> list[Point]:
    out = []
    for i in range(1, n + 1):
        t = i / n
        a, b, c, d = (1 - t) ** 3, 3 * (1 - t) ** 2 * t, 3 * (1 - t) * t * t, t**3
        out.append((a * p0[0] + b * p1[0] + c * p2[0] + d * p3[0], a * p0[1] + b * p1[1] + c * p2[1] + d * p3[1]))
    return out


def _quad(p0: Point, p1: Point, p2: Point, n: int = 8) -> list[Point]:
    out = []
    for i in range(1, n + 1):
        t = i / n
        a, b, c = (1 - t) ** 2, 2 * (1 - t) * t, t * t
        out.append((a * p0[0] + b * p1[0] + c * p2[0], a * p0[1] + b * p1[1] + c * p2[1]))
    return out


def _path(start: Point, *segments: tuple) -> _Pts:
    """A path from ``start``: each segment is (c1, c2, end) cubic, (c, end) quadratic or (end,) line.

    Segment joints are remembered as corners so outlines get round joins there.
    """

    points: list[Point] = [start]
    corners: list[Point] = [start]
    for segment in segments:
        here = points[-1]
        if len(segment) == 3:
            points.extend(_cubic(here, *segment))
        elif len(segment) == 2:
            points.extend(_quad(here, *segment))
        else:
            points.append(segment[0])
        corners.append(points[-1])
    return _Pts(points, corners)


def _map(points: Sequence[Point], fn) -> list[Point]:
    out = [fn(x, y) for x, y in points]
    if isinstance(points, _Pts):
        return _Pts(out, [fn(x, y) for x, y in points.corners])
    return out


def _move(points: Sequence[Point], dx: float = 0.0, dy: float = 0.0) -> list[Point]:
    return _map(points, lambda x, y: (x + dx, y + dy))


def _rotate(points: Sequence[Point], degrees: float, pivot: Point, dx: float = 0.0, dy: float = 0.0) -> list[Point]:
    """Rotate clockwise on screen by ``degrees`` about ``pivot``, then move."""

    if not degrees:
        return _move(points, dx, dy) if (dx or dy) else points  # type: ignore[return-value]
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    px, py = pivot
    return _map(points, lambda x, y: (px + (x - px) * c - (y - py) * s + dx, py + (x - px) * s + (y - py) * c + dy))


def _scale_about(points: Sequence[Point], anchor: Point, k: float) -> list[Point]:
    ax, ay = anchor
    return _map(points, lambda x, y: (ax + (x - ax) * k, ay + (y - ay) * k))


def _mirror(points: Sequence[Point]) -> list[Point]:
    return _map(points, lambda x, y: (-x, y))


def _half_plane(points: Sequence[Point], a: float, b: float, c: float) -> list[Point]:
    """Clip a polygon to the half-plane a*x + b*y + c >= 0."""

    out: list[Point] = []
    n = len(points)
    for i in range(n):
        p, q = points[i], points[(i + 1) % n]
        dp, dq = a * p[0] + b * p[1] + c, a * q[0] + b * q[1] + c
        if dp >= 0:
            out.append(p)
        if (dp >= 0) != (dq >= 0):
            k = dp / (dp - dq)
            out.append((p[0] + (q[0] - p[0]) * k, p[1] + (q[1] - p[1]) * k))
    return out


def _clip_convex(subject: Sequence[Point], clipper: Sequence[Point]) -> list[Point]:
    """Sutherland-Hodgman: clip ``subject`` to the convex polygon ``clipper``."""

    n = len(clipper)
    area = sum(clipper[i][0] * clipper[(i + 1) % n][1] - clipper[(i + 1) % n][0] * clipper[i][1] for i in range(n))
    sign = 1.0 if area > 0 else -1.0
    out = list(subject)
    for i in range(n):
        if not out:
            break
        (x0, y0), (x1, y1) = clipper[i], clipper[(i + 1) % n]
        a, b = -(y1 - y0) * sign, (x1 - x0) * sign
        out = _half_plane(out, a, b, -(a * x0 + b * y0))
    return out


def _star(cx: float, cy: float, r: float, points: int = 4, inner: float = 0.36, spin: float = 0.0) -> list[Point]:
    out = []
    for i in range(points * 2):
        a = -math.pi / 2 + spin + i * math.pi / points
        rr = r if i % 2 == 0 else r * inner
        out.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
    return out


def _offset(points: Sequence[Point], d: float) -> list[Point]:
    """Push each vertex of a closed polygon ``d`` outward along its normal.

    Accurate on convex stretches. Concave stretches can fold over themselves (and
    Pillow fills even-odd), so callers also stroke the edge, which covers them.
    """

    n = len(points)
    area = sum(points[i][0] * points[(i + 1) % n][1] - points[(i + 1) % n][0] * points[i][1] for i in range(n))
    d = d if area > 0 else -d
    out = []
    for i in range(n):
        x0, y0 = points[i - 1]
        x1, y1 = points[i]
        x2, y2 = points[(i + 1) % n]
        tx, ty = x2 - x0, y2 - y0
        length = math.hypot(tx, ty) or 1.0
        out.append((x1 + ty / length * d, y1 - tx / length * d))
    return out


def _ribbon(points: Sequence[Point], half: float) -> list[Point]:
    """The outline polygon of an open polyline of half-width ``half`` (caps not included)."""

    n = len(points)
    left, right = [], []
    for i in range(n):
        x0, y0 = points[max(i - 1, 0)]
        x2, y2 = points[min(i + 1, n - 1)]
        tx, ty = x2 - x0, y2 - y0
        length = math.hypot(tx, ty) or 1.0
        nx, ny = -ty / length * half, tx / length * half
        x1, y1 = points[i]
        left.append((x1 + nx, y1 + ny))
        right.append((x1 - nx, y1 - ny))
    return left + right[::-1]


def _drop(cx: float, cy: float, r: float, tilt: float = 0.0) -> _Pts:
    """A water drop: round bottom centered at (cx, cy), tip up, tilted ``tilt`` degrees."""

    tip = (cx, cy - r * 2.3)
    shape = _path(tip, ((cx + r * 0.35, cy - r * 1.5), (cx + r, cy - r * 0.9), (cx + r, cy)),
                  ((cx + r, cy + r * 0.56), (cx + r * 0.56, cy + r), (cx, cy + r)),
                  ((cx - r * 0.56, cy + r), (cx - r, cy + r * 0.56), (cx - r, cy)),
                  ((cx - r, cy - r * 0.9), (cx - r * 0.35, cy - r * 1.5), tip))
    return _rotate(shape, tilt, (cx, cy))  # type: ignore[return-value]


# ------------------------------------------------------------------ painter --


class _Canvas:
    """Paints design-unit paths on a supersampled RGBA canvas with ink outlines."""

    def __init__(self, scale: float, ss: int, ink: RGB) -> None:
        self.ss = ss
        self.size = Mascot.size(scale)
        self.k = scale * ss * _UNIT  # canvas px per design unit
        self.ox = FEET_POINT[0] * scale * ss
        self.oy = FEET_POINT[1] * scale * ss - _SOLE_Y * self.k
        self.image = Image.new("RGBA", (self.size[0] * ss, self.size[1] * ss), (255, 255, 255, 0))
        self.draw = ImageDraw.Draw(self.image)
        self.ink = ink
        self.o = OUTLINE * scale * ss  # outlines keep their width in output px

    def px(self, points: Sequence[Point]) -> list[Point]:
        k, ox, oy = self.k, self.ox, self.oy
        return [(ox + x * k, oy + y * k) for x, y in points]

    def _dots(self, points: Sequence[Point], radius: float, fill: RGB) -> None:
        for x, y in points:
            self.draw.ellipse((x - radius, y - radius, x + radius, y + radius), fill=fill)

    def shape(self, points: Sequence[Point], fill: RGB, outline: float = 1.0) -> None:
        """A filled shape with an ink outline ``outline`` times the standard width.

        The ink is the outward-offset polygon (smooth on convex curves), the
        stroked edge (covers concave turns) and round dots at path corners.
        """

        if len(points) < 3:
            return
        pts = self.px(points)
        if outline > 0:
            o = self.o * outline
            self.draw.polygon(_offset(pts, o), fill=self.ink)
            self.draw.line(pts + pts[:1], fill=self.ink, width=max(1, round(2 * o)))
            corners = getattr(points, "corners", None)
            if corners:
                self._dots(self.px(corners), o, self.ink)
        self.draw.polygon(pts, fill=fill)

    def fill(self, points: Sequence[Point], fill: RGB) -> None:
        """A flat fill with no outline (shades and details inside a part)."""

        if len(points) >= 3:
            self.draw.polygon(self.px(points), fill=fill)

    def stroke(self, points: Sequence[Point], color: RGB, width: float, outline: float = 0.0) -> None:
        """A thick polyline with round caps and joints, optionally ink-outlined."""

        pts = self.px(points)
        if not pts:
            return
        corners = getattr(points, "corners", None)
        joints = pts if len(pts) <= 4 else ([pts[0], pts[-1]] + (self.px(corners) if corners else []))
        layers = [(width * self.k + 2 * self.o * outline, self.ink)] if outline > 0 else []
        layers.append((width * self.k, color))
        for wide, fill in layers:
            if len(pts) > 1:
                self.draw.line(pts, fill=fill, width=max(1, round(wide)))
            if len(pts) > 2:
                self.draw.polygon(_ribbon(pts, wide / 2), fill=fill)
            self._dots(joints, wide / 2, fill)

    def dot(self, center: Point, radius: float, fill: RGB, outline: float = 0.0) -> None:
        (x, y), r = self.px([center])[0], radius * self.k
        if outline > 0:
            o = self.o * outline
            self.draw.ellipse((x - r - o, y - r - o, x + r + o, y + r + o), fill=self.ink)
        self.draw.ellipse((x - r, y - r, x + r, y + r), fill=fill)

    def finish(self, palette: Palette, scale: float) -> Image.Image:
        """Reduce to the output size and add the sticker border and drop shadow."""

        parts = self.image.reduce(self.ss) if self.ss > 1 else self.image
        if parts.size != self.size:
            parts = parts.resize(self.size, Image.LANCZOS)
        alpha = parts.getchannel("A")
        silhouette = _grow(alpha, palette.border * scale) if palette.border > 0 else alpha
        out = Image.new("RGBA", self.size, palette.shadow + (0,))
        if palette.shadow_alpha > 0:
            soft = silhouette.filter(ImageFilter.GaussianBlur(max(1.0, 5.0 * scale)))
            soft = soft.point(lambda v, a=palette.shadow_alpha: v * a // 255)
            shadow = Image.new("L", self.size, 0)
            shadow.paste(soft, (0, max(1, round(7 * scale))))
            out.putalpha(shadow)
        if palette.border > 0:
            sticker = Image.new("RGBA", self.size, palette.sticker + (0,))
            sticker.putalpha(silhouette)
            out.alpha_composite(sticker)
        out.alpha_composite(parts)
        return out


_NORMAL = NormalDist()


@lru_cache(maxsize=64)
def _grow_lut(ratio: float, sigma: float) -> tuple[int, ...]:
    """Lookup table that turns a Gaussian-blurred mask into the mask grown by ratio * sigma px."""

    table = []
    for v in range(256):
        x = min(max(v / 255.0, 1e-6), 1 - 1e-6)
        distance_outside = sigma * _NORMAL.inv_cdf(1 - x)  # signed px from the original edge
        cover = 0.5 - (distance_outside - ratio * sigma)  # 1 px wide ramp at the grown edge
        table.append(int(round(255 * min(1.0, max(0.0, cover)))))
    return tuple(table)


def _grow(alpha: Image.Image, distance: float) -> Image.Image:
    """Grow a mask by about ``distance`` px; small gaps fill in like a die-cut sticker."""

    if distance < 0.5:
        return alpha
    sigma = max(0.8, distance * 0.7)
    blurred = alpha.filter(ImageFilter.GaussianBlur(sigma))
    grown = blurred.point(list(_grow_lut(round(distance / sigma, 3), round(sigma, 2))))
    return ImageChops.lighter(grown, alpha)


# --------------------------------------------------------------- expression --


@dataclass(frozen=True)
class _Expr:
    """Everything an expression changes, resolved before drawing."""

    brows: tuple[tuple[float, float, float], tuple[float, float, float]] = ((0, 0, 4), (0, 0, 4))  # (inner dy, outer dy, arch) for viewer-left, viewer-right
    lids: tuple[float, float] = (0.0, 0.0)  # upper lid closure 0..1
    lid_slant: float = 0.0  # + angry (inner corner lower), - sad
    lower_lids: float = 0.0  # 0..1 lower lid raise
    iris: float = 1.0  # iris scale
    eyes: str = "open"  # open | happy | squeeze
    eye_scale: float = 1.0
    gaze: Point = (0.0, 0.0)
    turn: float | None = None  # face turn -1..1 (+ toward the viewer's right); None follows the gaze
    smile: float = 0.45  # -1 frown .. 1 smile
    mouth_dx: float = 0.0
    mouth_tilt: float = 0.0  # raises the viewer-right corner (+)
    mouth_scale: float = 1.0
    closed: str = "curve"  # closed-mouth style: curve | smirk | wobble | flat | grit
    blush: float = 0.55
    arms: tuple[str, str] = ("down", "down")  # viewer-left arm, viewer-right arm
    free_arm: str = "down"  # what the free arm does while the other holds a prop
    tilt: float = 0.0  # head tilt, degrees clockwise
    body_dy: float = 0.0  # - jump, + slump
    tuft: str = "curl"  # curl | up | droop
    effects: tuple[str, ...] = ()
    bags: bool = False


_EXPRESSIONS: dict[str, _Expr] = {
    "neutral": _Expr(),
    "shocked": _Expr(brows=((-30, -22, 10), (-30, -22, 10)), iris=0.42, eye_scale=1.12, smile=-0.25, mouth_scale=1.25,
                     blush=0.25, arms=("cheek", "cheek"), free_arm="cheek", body_dy=-8, tuft="up", effects=("shock",)),
    "smug": _Expr(brows=((-2, -6, 4), (-14, -26, 10)), lids=(0.5, 0.5), lower_lids=0.26, gaze=(0.1, 0.0), smile=0.7, mouth_dx=8,
                  mouth_tilt=1.0, closed="smirk", blush=0.8, arms=("hip", "hip"), free_arm="hip", tilt=6),
    "crying": _Expr(brows=((-20, 10, -2), (-20, 10, -2)), eyes="squeeze", smile=-0.9, mouth_scale=1.08, closed="wobble", blush=0.9,
                    arms=("fist", "fist"), free_arm="fist", body_dy=4, effects=("tears",)),
    "sweating": _Expr(brows=((-16, 6, -2), (-16, 6, -2)), iris=0.72, gaze=(-0.55, 0.0), smile=0.35, closed="grit", blush=0.35,
                      arms=("down", "scratch"), free_arm="scratch", tilt=4, effects=("sweat",)),
    "side_eye": _Expr(brows=((12, 0, -2), (12, 0, -2)), lids=(0.42, 0.42), lid_slant=0.5, lower_lids=0.3, iris=0.85, gaze=(1.0, 0.0),
                      turn=-0.8, smile=-0.35, mouth_dx=-6, mouth_scale=0.8, closed="curve", blush=0.15,
                      arms=("cross", "cross"), free_arm="hip", tilt=-4),
    "happy": _Expr(brows=((-12, -14, 6), (-12, -14, 6)), eyes="happy", smile=1.0, mouth_scale=1.15, blush=1.0,
                   arms=("cheer", "cheer"), free_arm="cheer", body_dy=-6, tuft="up", effects=("sparkle",)),
    "thinking": _Expr(brows=((6, 8, 0), (-20, -18, 8)), lids=(0.12, 0.12), gaze=(0.6, -0.8), smile=-0.05, mouth_dx=-14,
                      mouth_tilt=-0.4, mouth_scale=0.8, closed="flat", blush=0.4, arms=("across", "chin"), free_arm="chin",
                      tilt=-4, effects=("question",)),
    "dead_inside": _Expr(brows=((8, 8, 0), (8, 8, 0)), lids=(0.5, 0.5), iris=0.34, gaze=(0.0, 0.12), smile=-0.1, mouth_scale=0.85,
                         closed="flat", blush=0.0, arms=("limp", "limp"), free_arm="limp", tilt=-6, body_dy=8, tuft="droop",
                         effects=("gloom",), bags=True),
}


# ---------------------------------------------------------------- the mascot --


class Mascot:
    """The intern. ``render`` returns one pose as an RGBA sticker image.

    Rendered poses stay in a least-recently-used cache of at most ``cache_size``
    poses and ``cache_mb`` megabytes (a 20-25 s reel needs about 30-60 poses).

    >>> Mascot().render("shocked", mouth="o").size
    (600, 700)
    """

    def __init__(self, palette: Palette | str | Mapping[str, object] | None = None, cache_size: int = 160, cache_mb: float = 96.0) -> None:
        self.palette = resolve_palette(palette)
        self._cache: OrderedDict[tuple, Image.Image] = OrderedDict()
        self._cache_size = max(0, int(cache_size))
        self._cache_bytes = int(cache_mb * 1024 * 1024)
        self._bytes = 0
        self._lock = threading.Lock()
        self.hits = 0
        self.misses = 0

    def render(
        self,
        expression: str = "neutral",
        mouth: str = "closed",
        blink: float = 0.0,
        look: tuple[float, float] = (0.0, 0.0),
        prop: str | None = None,
        scale: float = 1.0,
        sweat: bool = False,
        tears: bool = False,
    ) -> Image.Image:
        """Render one pose: an RGBA image with a transparent background.

        expression: one of EXPRESSIONS. mouth: one of MOUTHS. blink: 0 (open) to 1
        (closed). look: pupil offset, each axis -1..1, added to the expression's own
        gaze (+x is the viewer's right, +y is down). prop: one of PROPS. scale: 1.0
        is 600x700 px. sweat/tears add those effects to any expression.

        Every pose at one scale has the same size and its feet at
        ``Mascot.feet(scale)``. Unknown names raise ValueError. Returns a new image
        the caller may modify.
        """

        if expression not in _EXPRESSIONS:
            raise ValueError(f"unknown expression {expression!r}; known: {EXPRESSIONS}")
        if mouth not in MOUTHS:
            raise ValueError(f"unknown mouth {mouth!r}; known: {MOUTHS}")
        if prop not in PROPS:
            raise ValueError(f"unknown prop {prop!r}; known: {PROPS}")
        if not 0.1 <= float(scale) <= 3.0:
            raise ValueError("scale must be between 0.1 and 3")
        key = (
            expression,
            mouth,
            round(min(1.0, max(0.0, float(blink))) * 4) / 4,
            round(min(1.0, max(-1.0, float(look[0]))) * 8) / 8,
            round(min(1.0, max(-1.0, float(look[1]))) * 8) / 8,
            prop,
            round(float(scale), 3),
            bool(sweat),
            bool(tears),
        )
        with self._lock:
            cached = self._cache.get(key)
            if cached is not None:
                self._cache.move_to_end(key)
                self.hits += 1
                return cached.copy()
        image = _draw_pose(self.palette, *key)
        with self._lock:
            self.misses += 1
            if self._cache_size and key not in self._cache:
                self._cache[key] = image
                self._bytes += image.width * image.height * 4
                while self._cache and (len(self._cache) > self._cache_size or self._bytes > self._cache_bytes):
                    _, old = self._cache.popitem(last=False)
                    self._bytes -= old.width * old.height * 4
        return image.copy()

    @staticmethod
    def size(scale: float = 1.0) -> tuple[int, int]:
        """Size of every pose image at ``scale``."""

        return (max(1, int(round(BASE_SIZE[0] * scale))), max(1, int(round(BASE_SIZE[1] * scale))))

    @staticmethod
    def feet(scale: float = 1.0) -> Point:
        """Where the soles touch the ground inside a pose image at ``scale``."""

        return (FEET_POINT[0] * scale, FEET_POINT[1] * scale)

    def cache_info(self) -> dict[str, float]:
        """Pose cache counters: hits, misses, poses held and their size in MB."""

        with self._lock:
            return {"hits": self.hits, "misses": self.misses, "poses": len(self._cache), "megabytes": round(self._bytes / 2**20, 1)}

    def clear_cache(self) -> None:
        """Drop every cached pose (the hit and miss counters keep counting)."""

        with self._lock:
            self._cache.clear()
            self._bytes = 0


def _draw_pose(pal: Palette, expression: str, mouth: str, blink: float, look_x: float, look_y: float, prop: str | None,
               scale: float, sweat: bool, tears: bool) -> Image.Image:
    expr = _EXPRESSIONS[expression]
    canvas = _Canvas(scale, 3 if scale <= 0.8 else 2, pal.ink)
    effects = set(expr.effects) | ({"sweat"} if sweat else set()) | ({"tears"} if tears else set())
    arms = _arms_for(expr, prop)
    dy = expr.body_dy
    # A fist on the jaw pushes the mouth to the other side of the face.
    head = _Head(expr, mouth, blink, (look_x, look_y), pal, mirror_mouth=(-1, "chin") in arms)
    _draw_tuft(canvas, pal, head)
    _draw_legs(canvas, pal, dy)
    _draw_torso(canvas, pal, dy)
    folded = (1, "cross") in arms  # folded arms: the badge hangs in front of them, so it stays visible
    if not folded:
        _draw_lanyard(canvas, pal, dy)
    behind = [arm for arm in arms if arm[1] not in _OVER_HEAD]
    over = [arm for arm in arms if arm[1] in _OVER_HEAD]
    _draw_arms(canvas, pal, behind, dy, prop)
    if folded:
        _draw_lanyard(canvas, pal, dy)
    _draw_hood(canvas, pal, dy)
    if "gloom" in effects:
        _draw_cloud(canvas, pal, head)
    head.draw(canvas, effects)
    _draw_arms(canvas, pal, over, dy, None)
    _draw_effects(canvas, pal, effects, head)
    return canvas.finish(pal, scale)


# ------------------------------------------------------------------- body ---

_HEM_Y = 562.0


def _draw_legs(c: _Canvas, pal: Palette, dy: float) -> None:
    top = _HEM_Y - 14 + dy
    for side in (-1, 1):
        leg = _path((8 * side, top), ((50 * side, top),), ((54 * side, 622),), ((54 * side, 634), (44 * side, 640), (30 * side, 640)),
                    ((10 * side, 640), (6 * side, 632), (6 * side, 622)), ((8 * side, top),))
        c.shape(leg, pal.pants)
        c.fill([(10 * side, top + 8), (22 * side, top + 8), (20 * side, 634), (10 * side, 630)], pal.pants_shade)
        shoe = _path((4 * side, 640),
                     ((4 * side, 624), (40 * side, 618), (62 * side, 626)),
                     ((84 * side, 634), (92 * side, 652), (84 * side, 662)),
                     ((76 * side, 670), (20 * side, 670), (6 * side, 664)),
                     ((2 * side, 660), (2 * side, 650), (4 * side, 640)))
        c.shape(shoe, pal.shoes)
        sole = _path((4 * side, 655), ((90 * side, 655),), ((88 * side, 666), (78 * side, 670), (40 * side, 670)),
                     ((14 * side, 670), (4 * side, 668), (4 * side, 655)))
        c.fill(sole, pal.sole)
        c.stroke([(4 * side, 655), (88 * side, 655)], pal.ink, 4.5)
        c.stroke([(38 * side, 628), (56 * side, 634)], pal.shoe_shade, 6)


def _torso_path(dy: float) -> _Pts:
    return _path(
        (-58, 342 + dy),
        ((-92, 344 + dy), (-110, 366 + dy), (-112, 398 + dy)),
        ((-118, _HEM_Y - 20),),
        ((-120, _HEM_Y - 4), (-110, _HEM_Y + 4), (-96, _HEM_Y + 4)),
        ((96, _HEM_Y + 4),),
        ((110, _HEM_Y + 4), (120, _HEM_Y - 4), (118, _HEM_Y - 20)),
        ((112, 398 + dy),),
        ((110, 366 + dy), (92, 344 + dy), (58, 342 + dy)),
    )


def _draw_torso(c: _Canvas, pal: Palette, dy: float) -> None:
    torso = _torso_path(dy)
    c.shape(torso, pal.hoodie_shade)
    c.fill(_scale_about(torso, (-96.0, 352.0 + dy), 0.9), pal.hoodie)
    hem = [(-119, _HEM_Y - 18), (119, _HEM_Y - 18), (120, _HEM_Y - 4), (110, _HEM_Y + 4), (-110, _HEM_Y + 4), (-120, _HEM_Y - 4)]
    c.fill(hem, pal.hoodie_dark)
    c.stroke([(-118, _HEM_Y - 18), (118, _HEM_Y - 18)], pal.ink, 4.5)
    pocket = _path((-58, 488 + dy * 0.5), ((58, 488 + dy * 0.5),), ((74, _HEM_Y - 18),), ((-74, _HEM_Y - 18),), ((-58, 488 + dy * 0.5),))
    c.fill(pocket, pal.hoodie_shade)
    c.stroke([pocket[3], pocket[0], pocket[1], pocket[2]], pal.ink, 4.5)


def _draw_lanyard(c: _Canvas, pal: Palette, dy: float) -> None:
    """Lanyard straps from under the hood to the badge clip, then the intern badge."""

    clip = (0.0, 436.0 + dy * 0.7)
    for side in (-1, 1):
        c.stroke([(50 * side, 352 + dy), (30 * side, 400 + dy * 0.8), clip], pal.lanyard, 9, outline=0.55)
    c.stroke([clip, (clip[0], clip[1] + 12)], pal.metal_shade, 8, outline=0.55)
    bx, by = 0.0, 446.0 + dy * 0.7
    badge = _path((bx - 24, by), ((bx + 24, by),), ((bx + 30, by), (bx + 30, by + 6), (bx + 30, by + 8)), ((bx + 30, by + 58),),
                  ((bx + 30, by + 64), (bx + 24, by + 66), (bx + 22, by + 66)), ((bx - 22, by + 66),),
                  ((bx - 28, by + 66), (bx - 30, by + 60), (bx - 30, by + 58)), ((bx - 30, by + 8),),
                  ((bx - 30, by + 2), (bx - 26, by), (bx - 24, by)))
    c.shape(badge, pal.badge, outline=0.7)
    band = _half_plane(_half_plane(badge, 0, 1, -(by + 9)), 0, -1, by + 21)
    c.fill(band, pal.badge_band)
    c.dot((bx - 13, by + 38), 8, pal.hoodie)
    c.stroke([(bx + 2, by + 33), (bx + 18, by + 33)], pal.paper_line, 4.5)
    c.stroke([(bx + 2, by + 45), (bx + 14, by + 45)], pal.paper_line, 4.5)


def _draw_hood(c: _Canvas, pal: Palette, dy: float) -> None:
    """The hood bunched around the neck, visible as a collar under the chin."""

    hood = _blob(0, 350 + dy, 92, 24, 30, 2.2, 2.0, 48)
    c.shape(hood, pal.hoodie_dark)
    c.fill(_blob(0, 346 + dy, 64, 14, 18, 2.2, 2.0, 40), pal.hoodie_shade)


# ------------------------------------------------------------------- arms ---

_SHOULDER: Point = (84.0, 388.0)  # viewer-right shoulder joint; the left one mirrors it
_SLEEVE = 44.0  # sleeve thickness
# Elbow and hand of the viewer-right arm for each pose; the left arm mirrors them.
_ARM_POSES: dict[str, tuple[Point, Point]] = {
    "down": ((124, 450), (128, 516)),
    "limp": ((112, 462), (110, 540)),
    "hip": ((164, 436), (118, 494)),
    "cheek": ((168, 400), (134, 300)),
    "cheer": ((178, 330), (214, 240)),
    "fist": ((136, 470), (74, 424)),
    "scratch": ((186, 320), (140, 204)),  # hand behind the head: the sheepish, nervous one
    "chin": ((96, 474), (74, 360)),  # fist on the jaw corner, clear of the mouth
    "across": ((116, 494), (-56, 490)),  # forearm under the chin arm, covering the badge
    "hold": ((144, 460), (116, 474)),
    "phone": ((150, 486), (118, 500)),  # gripping the lower half of the phone
    "coffee": ((148, 462), (104, 440)),
}
_OVER_HEAD = {"cheek", "chin", "cheer"}  # drawn after the head; the rest go behind it
_PROP_ARMS: dict[str, tuple[str | None, str | None]] = {
    "laptop": ("hold", "hold"),
    "resume": ("hold", "hold"),
    "phone": (None, "phone"),
    "coffee": (None, "coffee"),
}


def _arms_for(expr: _Expr, prop: str | None) -> list[tuple[int, str]]:
    """(side, pose) for each arm, viewer-left (-1) first. "cross" needs both arms."""

    left, right = expr.arms
    if prop:
        want_left, want_right = _PROP_ARMS[prop]
        free = expr.free_arm if expr.free_arm not in {"cross", "across"} else "down"
        left = want_left or free
        right = want_right or free
    if "cross" in (left, right):
        return [(-1, "cross"), (1, "cross")]
    return [(-1, left), (1, right)]


def _sleeve(c: _Canvas, pal: Palette, points: Sequence[Point], side: int) -> None:
    """A hoodie sleeve along a polyline: shaded tube with a lighter stripe toward the light."""

    c.stroke(points, pal.hoodie_shade, _SLEEVE, outline=1.0)
    c.stroke(_move(points, -5 * side, -4), pal.hoodie, _SLEEVE - 16)


def _cuff_and_hand(c: _Canvas, pal: Palette, elbow: Point, wrist: Point, side: int) -> None:
    ex, ey = elbow
    hx, hy = wrist
    length = math.hypot(hx - ex, hy - ey) or 1.0
    ux, uy = (hx - ex) / length, (hy - ey) / length
    c.stroke([(hx - ux * 18, hy - uy * 18), (hx - ux * 6, hy - uy * 6)], pal.hoodie_dark, _SLEEVE, outline=1.0)
    x, y = hx + ux * 12, hy + uy * 12
    c.dot((x, y), 22, pal.skin, outline=1.0)
    c.fill(_ellipse(x + 7 * side, y + 6, 9, 7, 16), pal.skin_shade)


def _draw_arms(c: _Canvas, pal: Palette, arms: list[tuple[int, str]], dy: float, prop: str | None) -> None:
    if any(pose == "cross" for _, pose in arms):
        _draw_crossed_arms(c, pal, dy)
        return
    joints = []
    for side, pose in arms:
        elbow, hand = _ARM_POSES[pose]
        shoulder = (_SHOULDER[0] * side, _SHOULDER[1] + dy)
        elbow = (elbow[0] * side, elbow[1] + dy * 0.6)
        hand = (hand[0] * side, hand[1] + dy * 0.4)
        _sleeve(c, pal, [shoulder, elbow, hand], side)
        joints.append((side, elbow, hand))
    if prop:
        _draw_prop(c, pal, prop, dy)
    for side, elbow, hand in joints:
        _cuff_and_hand(c, pal, elbow, hand, side)


def _draw_crossed_arms(c: _Canvas, pal: Palette, dy: float) -> None:
    """Arms folded across the chest in a shallow X, each fist gripping the other upper arm.

    Back to front (sides as the viewer sees them): the right arm, whose forearm runs
    up and left under everything; the left upper arm; the right fist, on the left
    upper arm; the left forearm, up and right over the other one; the left fist, on
    the right upper arm. The badge is drawn after this, hanging in front of the fold.
    """

    left_shoulder, right_shoulder = (-_SHOULDER[0], _SHOULDER[1] + dy), (_SHOULDER[0], _SHOULDER[1] + dy)
    left_elbow, right_elbow = (-122.0, 460 + dy * 0.6), (124.0, 470 + dy * 0.6)
    right_wrist, left_wrist = (-96.0, 432 + dy * 0.5), (92.0, 430 + dy * 0.5)
    _sleeve(c, pal, [right_shoulder, right_elbow, right_wrist], 1)
    _sleeve(c, pal, [left_shoulder, left_elbow], -1)
    _cuff_and_hand(c, pal, right_elbow, right_wrist, -1)
    _sleeve(c, pal, [left_elbow, left_wrist], -1)
    _cuff_and_hand(c, pal, left_elbow, left_wrist, 1)


# ------------------------------------------------------------------- head ---

_HEAD_C: Point = (0.0, 226.0)
_PIVOT: Point = (0.0, 350.0)  # head tilt pivot (the neck)
_EYE_X, _EYE_Y = 62.0, 250.0
_MOUTH_TOP, _MOUTH_BOTTOM = 299.0, 342.0  # an open mouth stays between the nose and the chin (y 356)


@lru_cache(maxsize=1)
def _hair_shapes() -> tuple[_Pts, _Pts, _Pts]:
    """Back hair, front hair (a jaw-length bob with curtain bangs parted in the middle) and the shine.

    Both hair shapes share the scalloped top outline and the outer edge of the side
    locks, so their outlines coincide and no seam shows where they meet. The back
    hair closes behind the neck; the front hair runs up the inside of each lock.
    """

    dome = _path((-190, 232),
                 ((-200, 182), (-196, 150), (-178, 126)),
                 ((-176, 84), (-140, 54), (-96, 48)),
                 ((-62, 22), (10, 14), (48, 34)),
                 ((96, 26), (160, 52), (170, 102)),
                 ((196, 124), (200, 182), (190, 232)))
    right_lock = (((186, 252), (190, 296), (182, 318)),  # outer edge, down past the ear
                  ((176, 334), (164, 344), (148, 342)))  # the rounded end, tucked under
    left_lock = (((-164, 344), (-176, 334), (-182, 318)),
                 ((-190, 296), (-186, 252), (-190, 232)))
    back = _path((190, 232), *right_lock, ((-148, 342),), *left_lock)
    back = _Pts(list(dome) + list(back)[1:], dome.corners + back.corners[1:])
    fringe = _path((190, 232), *right_lock,
                   ((136, 340), (132, 324), (134, 304)),  # the end curls in at the jaw line
                   ((138, 256), (142, 196), (112, 164)),  # inner edge of the lock, up to the bangs
                   ((82, 150), (40, 140), (14, 120)),  # right curtain, up to the part
                   ((6, 140), (-2, 140), (-14, 120)),  # the little dip at the part
                   ((-40, 140), (-82, 150), (-112, 164)),
                   ((-142, 196), (-138, 256), (-134, 304)),
                   ((-132, 324), (-136, 340), (-148, 342)),
                   *left_lock)
    front = _Pts(list(dome) + list(fringe)[1:], dome.corners + fringe.corners[1:])
    shine = _path((-140, 108), ((-120, 74), (-80, 56), (-38, 50)), ((-74, 66), (-108, 84), (-124, 116)), ((-140, 108),))
    return back, front, shine


def _face_shape() -> list[Point]:
    return _blob(_HEAD_C[0], _HEAD_C[1], 156, 140, 130, 2.5, 2.2, 80)


@lru_cache(maxsize=1)
def _forehead_shade() -> tuple[Point, ...]:
    """The soft shade the bangs and locks cast on the face, kept inside the face."""

    return tuple(_clip_convex(_move(_hair_shapes()[1], 4, 12), _face_shape()))


_TUFTS: dict[str, _Pts] = {
    "curl": _path((-14, 52), ((-18, 18), (4, -8), (40, -6)), ((62, -4), (64, 22), (44, 24)), ((54, 12), (40, 4), (26, 10)),
                  ((10, 18), (8, 34), (14, 52))),
    "up": _path((-16, 52), ((-18, 18), (-8, -12), (2, -30)), ((10, -8), (18, 20), (18, 52))),
    "droop": _path((-12, 50), ((-8, 26), (22, 14), (52, 28)), ((70, 38), (72, 60), (64, 70)), ((56, 52), (40, 40), (16, 50))),
}


class _Head:
    """The head group (hair and face). Tilted and moved together."""

    def __init__(self, expr: _Expr, mouth: str, blink: float, look: Point, pal: Palette, mirror_mouth: bool = False) -> None:
        self.expr, self.mouth, self.blink, self.pal = expr, mouth, blink, pal
        self.mouth_side = -1.0 if mirror_mouth else 1.0  # -1 mirrors the mouth's offset and tilt
        gx = max(-1.0, min(1.0, expr.gaze[0] + look[0]))
        gy = max(-1.0, min(1.0, expr.gaze[1] + look[1]))
        self.gaze = (gx, gy)
        turn = gx if expr.turn is None else expr.turn
        self.shift = (turn * 8.0, gy * 4.0)  # facial features drift with the turn: a hint of 3D
        self.dy = expr.body_dy

    def t(self, points: Sequence[Point]) -> list[Point]:
        return _rotate(points, self.expr.tilt, _PIVOT, 0.0, self.dy)

    def f(self, points: Sequence[Point]) -> list[Point]:
        """Transform for facial features (with the gaze drift)."""

        return _rotate(_move(points, *self.shift), self.expr.tilt, _PIVOT, 0.0, self.dy)

    def draw(self, c: _Canvas, effects: set[str]) -> None:
        pal, expr, t, f = self.pal, self.expr, self.t, self.f
        back, front, shine = _hair_shapes()
        c.shape(t(back), pal.hair_shade)  # the bob covers the ears
        face = _face_shape()
        c.shape(t(face), pal.skin_shade)
        c.fill(t(_scale_about(face, (-70.0, 150.0), 0.935)), pal.skin)
        c.fill(t(_forehead_shade()), pal.skin_shade)
        if "gloom" in effects:
            for i, x in enumerate((-96, -66, -36, -6, 24, 54, 84)):
                top = 150 + (i % 2) * 8
                c.stroke(t([(x, top), (x, 214 - (i % 3) * 10)]), _mix(pal.skin, pal.gloom, 0.6), 7)
        if expr.blush > 0:
            tone = _mix(pal.skin, pal.blush, 0.25 + 0.6 * expr.blush)
            for side in (-1, 1):
                c.fill(f(_ellipse(106 * side, 302, 24, 13, 24)), tone)
        self._eyes(c)
        c.stroke(f(_quad((-7, 286), (0, 292), (7, 286), 6)), pal.skin_shade, 6)
        self._mouth(c)
        c.shape(t(front), pal.hair)
        for side in (-1, 1):  # a strand line down each lock, so the bob reads as hair, not a helmet
            c.stroke(t(_quad((168 * side, 222), (176 * side, 282), (160 * side, 332), 10)), pal.hair_shade, 5)
        c.fill(t(shine), pal.hair_shine)
        self._brows(c)

    # -- eyes ---------------------------------------------------------------

    def _eyes(self, c: _Canvas) -> None:
        pal, expr, f = self.pal, self.expr, self.f
        for index, side in enumerate((-1, 1)):
            cx, cy = _EYE_X * side, _EYE_Y
            if expr.eyes == "happy":
                c.stroke(f(_quad((cx - 30, cy + 10), (cx, cy - 30), (cx + 30, cy + 10), 12)), pal.ink, 11)
                continue
            if expr.eyes == "squeeze":
                c.stroke(f([(cx - 28 * side, cy - 18), (cx + 16 * side, cy + 1), (cx - 28 * side, cy + 18)]), pal.ink, 11)
                continue
            lid = expr.lids[index]
            lid = lid + self.blink * (1 - lid)
            rx, ry = 33 * expr.eye_scale, 41 * expr.eye_scale
            if 2 * ry * (1 - lid) - ry * expr.lower_lids < 0.24 * ry:  # the lids (nearly) meet: a shut eye
                c.stroke(f(_quad((cx - 32, cy + 6), (cx, cy + 22), (cx + 32, cy + 6), 12)), pal.ink, 10)
                continue
            sclera = _ellipse(cx, cy, rx, ry, 44)
            # Only the part of the eye between the lids is drawn (and outlined), so a
            # lowering lid sweeps the eye shut instead of leaving an empty ring.
            eye, lid_edge, lower_edge = sclera, [], []
            if lid > 0.02:
                y = cy - ry + 2 * ry * lid
                slope = expr.lid_slant * 0.4 * -side  # inner corner (toward the nose) lower when angry
                a, cc = -slope, slope * cx - y  # lid line: a*x + y + cc = 0; the eye is where it is >= 0
                eye = _half_plane(eye, a, 1.0, cc)
                lid_edge = sorted(p for p in eye if abs(a * p[0] + p[1] + cc) < 1e-6)
            if expr.lower_lids > 0:
                y = cy + ry - 2 * ry * expr.lower_lids * 0.5
                eye = _half_plane(eye, 0.0, -1.0, y)
                lower_edge = sorted(p for p in eye if abs(p[1] - y) < 1e-6)
            if len(eye) < 3:
                continue
            c.shape(f(eye), pal.sclera, outline=0.75)
            irx, iry = 23 * expr.iris, 28 * expr.iris
            gx, gy = self.gaze
            norm = math.hypot(gx, gy)
            if norm > 1:
                gx, gy = gx / norm, gy / norm
            ix, iy = cx + gx * (rx - irx - 2), cy + gy * (ry - iry - 2)
            c.fill(f(_clip_convex(_ellipse(ix, iy, irx, iry, 36), eye)), pal.iris)
            if expr.iris >= 0.6:
                glow = _clip_convex(_ellipse(ix, iy + iry * 0.42, irx * 0.66, iry * 0.42, 24), eye)
                c.fill(f(glow), pal.iris_glow)
            hl = max(4.5, 9.0 * expr.iris)
            c.fill(f(_clip_convex(_ellipse(ix - irx * 0.34, iy - iry * 0.38, hl, hl, 20), eye)), pal.sclera)
            c.fill(f(_clip_convex(_ellipse(ix + irx * 0.4, iy + iry * 0.34, hl * 0.42, hl * 0.42, 12), eye)), pal.sclera)
            if len(lid_edge) >= 2:
                (x0, y0), (x1, y1) = lid_edge[0], lid_edge[-1]
                c.stroke(f([(x0 - 3, y0 - 3 * slope), (x1 + 3, y1 + 3 * slope)]), pal.ink, 9)
            if len(lower_edge) >= 2:
                c.stroke(f([lower_edge[0], lower_edge[-1]]), pal.ink, 5)
            if expr.bags:
                c.stroke(f(_quad((cx - 24, cy + ry + 8), (cx, cy + ry + 18), (cx + 24, cy + ry + 8), 8)), _mix(pal.skin_shade, pal.gloom, 0.4), 6)

    # -- brows --------------------------------------------------------------

    def _brows(self, c: _Canvas) -> None:
        pal, expr, f = self.pal, self.expr, self.f
        for index, side in enumerate((-1, 1)):
            inner_dy, outer_dy, arch = expr.brows[index]
            inner = (26 * side, 190 + inner_dy)
            outer = (96 * side, 186 + outer_dy)
            mid = ((inner[0] + outer[0]) / 2, (inner[1] + outer[1]) / 2 - 8 - arch)
            line = _quad(inner, mid, outer, 12)
            line.insert(0, inner)
            # Tapered: thick at the inner end, thin at the outer end.
            poly_top, poly_bottom = [], []
            for i, (x, y) in enumerate(line):
                u = i / (len(line) - 1)
                j = min(i + 1, len(line) - 1)
                k = max(i - 1, 0)
                tx, ty = line[j][0] - line[k][0], line[j][1] - line[k][1]
                n = math.hypot(tx, ty) or 1.0
                nx, ny = -ty / n, tx / n
                half = 6.5 - 3.0 * u
                poly_top.append((x + nx * half, y + ny * half))
                poly_bottom.append((x - nx * half, y - ny * half))
            c.fill(f(poly_top + poly_bottom[::-1]), pal.ink)
            c.dot(f([inner])[0], 6.5, pal.ink)
            c.dot(f([outer])[0], 3.5, pal.ink)

    # -- mouth --------------------------------------------------------------

    def _mouth(self, c: _Canvas) -> None:
        pal, expr, f = self.pal, self.expr, self.f
        mx, my = expr.mouth_dx * self.mouth_side, 320.0
        k = expr.mouth_scale
        smile, tilt = expr.smile, expr.mouth_tilt * self.mouth_side
        if self.mouth == "closed":
            w = 40 * k
            style = expr.closed
            if style == "grit":
                self._grit(c, mx, my, w * 1.35)
                return
            if style == "wobble":
                pts = [(mx - w / 2 + w * i / 18, my + 4 + math.sin(i / 18 * math.pi * 3) * 4) for i in range(19)]
            elif style == "flat":
                pts = [(mx - w * 0.42, my + 2 - tilt * 4), (mx + w * 0.42, my + 2 + tilt * 4)]
            elif style == "smirk":
                pts = _quad((mx - w / 2, my + 2), (mx + w * 0.05, my + 10), (mx + w / 2, my - 10), 12)
                c.stroke(f(pts), pal.ink, 8)
                c.stroke(f(_quad((mx + w / 2 - 4, my - 18), (mx + w / 2 + 6, my - 10), (mx + w / 2 + 2, my - 2), 6)), pal.ink, 6)
                return
            else:
                lift = smile * 11
                pts = _quad((mx - w / 2, my - lift - tilt * 8), (mx, my + lift), (mx + w / 2, my - lift + tilt * 8), 12)
            c.stroke(f(pts), pal.ink, 8)
            return
        # Sized to read at phone size: "wide" spans about a third of the jaw at mouth height.
        dims = {"small": (36.0, 22.0), "open": (56.0, 44.0), "wide": (76.0, 52.0), "o": (36.0, 44.0)}[self.mouth]
        w, h = dims[0] * k, dims[1] * k
        if self.mouth == "o":
            top_k, s = 0.5, 0.0
        else:
            s = max(-1.0, min(1.0, smile))
            top_k = 0.5 - 0.36 * s
        bottom_k = 1.0 - top_k
        # Keep clear of the chin and the nose: move up first, then flatten what is left over.
        over = my + h * bottom_k - _MOUTH_BOTTOM
        if over > 0:
            my -= min(over, max(0.0, my - h * top_k - _MOUTH_TOP))
            if my + h * bottom_k > _MOUTH_BOTTOM:
                h = (_MOUTH_BOTTOM - my) / bottom_k
        corner = 0.32 * h * s
        top, bottom = [], []
        n = 16
        for i in range(n + 1):
            u = -1 + 2 * i / n
            bulge = math.sqrt(max(0.0, 1 - u * u)) ** 0.9
            lift = corner * u * u + tilt * 6 * u
            x = mx + u * w / 2
            top.append((x, my - h * top_k * bulge - lift))
            bottom.append((x, my + h * bottom_k * bulge - lift))
        outline = top + bottom[::-1][1:-1]
        c.shape(f(outline), pal.mouth, outline=0.8)
        tongue = bottom[3:-3]
        if tongue:
            tongue_top = [(x, y - h * 0.38 * (1 - ((x - mx) / (w * 0.36)) ** 2) - 1) for (x, y) in tongue]
            tongue_top = [(x, min(y, yb)) for (x, y), (_, yb) in zip(tongue_top, tongue)]
            c.fill(f(tongue + tongue_top[::-1]), pal.tongue)
        if self.mouth == "wide":
            band = top[2:-2]
            lower = [(x, min(y + h * 0.24, my)) for (x, y) in band]
            c.fill(f(band + lower[::-1]), pal.teeth)

    def _grit(self, c: _Canvas, mx: float, my: float, w: float) -> None:
        """A nervous grimace: clenched teeth in a wobbly rounded box."""

        pal, f = self.pal, self.f
        h = 24.0
        box = _path((mx - w / 2 + 8, my - h / 2), ((mx + w / 2 - 8, my - h / 2 - 4),),
                    ((mx + w / 2, my - h / 2 - 4), (mx + w / 2 + 2, my - 4), (mx + w / 2, my + 2)),
                    ((mx + w / 2 - 2, my + h / 2 + 2), (mx + w / 2 - 10, my + h / 2 + 2), (mx + w / 2 - 14, my + h / 2)),
                    ((mx - w / 2 + 14, my + h / 2 + 2),),
                    ((mx - w / 2 + 4, my + h / 2 + 2), (mx - w / 2, my + 6), (mx - w / 2, my)),
                    ((mx - w / 2, my - h / 2 + 2), (mx - w / 2 + 2, my - h / 2), (mx - w / 2 + 8, my - h / 2)))
        c.shape(f(box), pal.teeth, outline=0.8)
        c.stroke(f([(mx - w / 2 + 3, my), (mx + w / 2 - 3, my - 1)]), pal.ink, 4)
        for x in (-0.25, 0.0, 0.25):
            c.stroke(f([(mx + x * w, my - h / 2 + 1), (mx + x * w, my + h / 2 - 1)]), pal.ink, 3.5)


def _mix(a: RGB, b: RGB, k: float) -> RGB:
    return (int(round(a[0] + (b[0] - a[0]) * k)), int(round(a[1] + (b[1] - a[1]) * k)), int(round(a[2] + (b[2] - a[2]) * k)))


def _draw_tuft(c: _Canvas, pal: Palette, head: _Head) -> None:
    c.shape(head.t(_TUFTS[head.expr.tuft]), pal.hair)


# ------------------------------------------------------------------ props ---


def _draw_prop(c: _Canvas, pal: Palette, prop: str, dy: float) -> None:
    oy = dy * 0.5
    if prop == "laptop":
        lid = _path((-104, 404 + oy), ((104, 404 + oy),), ((116, 404 + oy), (118, 410 + oy), (118, 418 + oy)), ((118, 520 + oy),),
                    ((118, 528 + oy), (114, 532 + oy), (106, 532 + oy)), ((-106, 532 + oy),),
                    ((-114, 532 + oy), (-118, 528 + oy), (-118, 520 + oy)), ((-118, 418 + oy),),
                    ((-118, 410 + oy), (-116, 404 + oy), (-104, 404 + oy)))
        c.shape(lid, pal.metal_shade)
        c.fill(_scale_about(lid, (-110.0, 404.0 + oy), 0.95), pal.metal)
        tag = _path((-82, 438 + oy), ((-24, 438 + oy),), ((-24, 474 + oy),), ((-82, 474 + oy),), ((-82, 438 + oy),))
        c.shape(tag, pal.ink, outline=0.0)
        for pts in (((-64, 446), (-72, 456), (-64, 466)), ((-42, 446), (-34, 456), (-42, 466)), ((-50, 444), (-56, 468))):
            c.stroke(_move(list(pts), 0, oy), pal.lanyard, 4.5)
        c.shape(_star(48, 470 + oy, 22, 5, 0.45), pal.sole, outline=0.6)
        c.dot((-40, 508 + oy), 11, pal.hoodie, outline=0.5)
    elif prop == "resume":
        pivot = (0.0, 476.0 + oy)
        sheet = _rotate([(-86, 392 + oy), (86, 392 + oy), (86, 562 + oy), (-86, 562 + oy)], -3, pivot)
        c.shape(sheet, pal.paper, outline=0.8)

        def row(y: float, x0: float, x1: float, color: RGB, width: float) -> None:
            c.stroke(_rotate([(x0, y + oy), (x1, y + oy)], -3, pivot), color, width)

        c.fill(_rotate(_ellipse(-50, 424 + oy, 16, 16, 20), -3, pivot), pal.hoodie)
        row(416, -24, 50, pal.ink, 9)
        row(434, -24, 28, pal.paper_line, 6)
        for i, y in enumerate((466, 486, 506, 526, 546)):
            row(y, -62, 62 - (i % 3) * 22, pal.paper_line, 6.5)
    elif prop == "phone":
        # Seen from the back, in a bright case so it reads against the hoodie. Held at
        # belly height, so the hood collar and the chin never cover the camera.
        ox, oy = 14.0, oy + 40.0

        def place(points: Sequence[Point]) -> list[Point]:
            return _rotate(_move(points, ox, oy), 10, (96.0 + ox, 404.0 + oy))

        body = _path((64, 336), ((126, 336),), ((138, 336), (142, 342), (142, 352)), ((142, 462),),
                     ((142, 472), (138, 478), (126, 478)), ((64, 478),),
                     ((54, 478), (50, 472), (50, 462)), ((50, 352),),
                     ((50, 342), (54, 336), (64, 336)))
        c.shape(place(body), pal.phone_case)
        bump = _path((62, 348), ((92, 348),), ((96, 348), (98, 350), (98, 354)), ((98, 384),),
                     ((98, 388), (96, 390), (92, 390)), ((62, 390),), ((58, 390), (56, 388), (56, 384)),
                     ((56, 354),), ((56, 350), (58, 348), (62, 348)))
        c.shape(place(bump), pal.phone, outline=0.5)
        for lens in ((70, 360), (84, 375)):
            c.dot(place([lens])[0], 8, pal.metal_shade, outline=0.45)
    elif prop == "coffee":
        cup = [(64, 372 + oy), (144, 372 + oy), (134, 478 + oy), (74, 478 + oy)]
        c.shape(cup, pal.cup)
        c.fill([(68, 404 + oy), (140, 404 + oy), (136, 444 + oy), (72, 444 + oy)], pal.cup_sleeve)
        c.fill(_ellipse(104, 424 + oy, 9, 9, 16), pal.cup)
        lid = _path((58, 378 + oy), ((150, 378 + oy),), ((150, 362 + oy),), ((138, 350 + oy), (70, 350 + oy), (58, 362 + oy)), ((58, 378 + oy),))
        c.shape(lid, pal.cup_lid)


# ---------------------------------------------------------------- effects ---


def _draw_cloud(c: _Canvas, pal: Palette, head: _Head) -> None:
    t = head.t
    bumps = ((150, 26, 24), (182, 12, 30), (216, 26, 24), (198, 44, 24), (162, 44, 22))
    # Outline every bump, then fill them all again so only the outer outline stays.
    for x, y, r in bumps:
        c.shape(t(_ellipse(x, y, r, r * 0.86, 28)), pal.cloud)
    for x, y, r in bumps:
        c.fill(t(_ellipse(x, y, r, r * 0.86, 28)), pal.cloud)
    for x in (160, 188, 214):
        c.stroke(t([(x, 76), (x - 6, 96)]), pal.tear, 6.5, outline=0.5)


def _draw_effects(c: _Canvas, pal: Palette, effects: set[str], head: _Head) -> None:
    t, f = head.t, head.f
    if "shock" in effects:
        for side in (-1, 1):
            for angle, r0, r1 in ((-158, 214, 252), (-136, 214, 258), (-114, 216, 252)):
                a = math.radians(angle if side < 0 else -180 - angle)
                p0 = (math.cos(a) * r0, 214 + math.sin(a) * r0)
                p1 = (math.cos(a) * r1, 214 + math.sin(a) * r1)
                c.stroke(t([p0, p1]), pal.ink, 10)
    if "sparkle" in effects:
        for x, y, r in ((-214, 108, 28), (222, 82, 22), (206, 198, 15)):
            c.shape(t(_star(x, y, r)), pal.accent, outline=0.6)
    if "question" in effects:
        q = _path((200, 62), ((200, 30), (250, 24), (252, 58)), ((254, 84), (222, 90), (224, 116)))
        c.stroke(t(q), pal.accent, 15, outline=0.7)
        c.dot(t([(224, 142)])[0], 10, pal.accent, outline=0.7)
    if "sweat" in effects:
        c.shape(t(_drop(-176, 176, 17, -24)), pal.sweat)
        c.fill(t(_ellipse(-180, 180, 5, 7, 12)), pal.sticker)
        c.shape(t(_drop(-206, 228, 8, -30)), pal.sweat, outline=0.7)
    if "tears" in effects:
        for side in (-1, 1):
            x0 = _EYE_X * side + 16 * side
            stream = _path((x0, 262), ((x0 + 10 * side, 286), (x0 - 2 * side, 316), (x0 + 8 * side, 352)))
            c.stroke(f(stream), pal.tear, 20, outline=0.6)
            c.shape(f(_drop(x0 + 52 * side, 230, 9, 40 * side)), pal.tear, outline=0.6)
            c.shape(f(_drop(x0 + 64 * side, 272, 6, 56 * side)), pal.tear, outline=0.6)


# -------------------------------------------------------------- animation --

_VOWELS = re.compile(r"[aeiouy]+")
_PUNCT_PAUSE = {",": 3.0, ";": 3.0, ":": 3.0, ".": 4.0, "!": 4.0, "?": 4.0}


@lru_cache(maxsize=4096)
def _syllables(word: str) -> int:
    """A rough syllable count for a written word, including numbers and money."""

    bare = word.lower().strip()
    digits = sum(ch.isdigit() for ch in bare)
    if digits:
        count = max(1, round(digits * 1.4))
        count += 1 if "$" in bare else 0
        count += 2 if re.search(r"/(hr|yr|mo|h)\b", bare) else 0
        count += 2 if "%" in bare else 0
        count += 1 if re.search(r"\dk\b", bare) else 0
        return count
    letters = re.sub(r"[^a-z]", "", bare)
    if not letters:
        return 0
    count = len(_VOWELS.findall(letters))
    if letters.endswith("e") and count > 1 and not letters.endswith(("le", "ee", "ye")):
        count -= 1
    return max(1, count)


#: Mouth shapes cycled through the syllables of a spoken number ("one hundred eighty-five thousand").
_NUMBER_SHAPES = ("open", "wide", "open", "o")
#: Shortest syllable the mouth animates: at most about 7-8 open-close flaps a second.
_MIN_SYLLABLE = 0.13


def _vowel_shape(group: str, after: str, short: bool, index: int) -> str:
    """The open mouth shape for one vowel group of a written word.

    ``after`` is the rest of the word after the group. Rounded vowels (you, how,
    new, true, go, code) give "o"; a short 'u' or 'o' (much, but, job) opens
    without rounding; "ee"/"ea"/"ai" sounds spread wide; short function words
    (the, and, is) stay small.
    """

    nxt = after[:1]
    single = len(group) == 1
    rounded = (
        group.startswith(("oo", "ou", "oa", "oe", "oi", "oy"))
        or group in {"ue", "ui", "eu"}
        or (nxt == "w" and group[-1] in "aeo")  # how, new, law
        or (single and group in "ou" and (not after or re.fullmatch(r"[^aeiouy]e[sd]?", after) is not None))  # go, to, code, rule
        or (group == "o" and re.fullmatch(r"(st|ld|lt|th)s?", after) is not None)  # most, old, both
    )
    if rounded:
        return "o"
    if short and single:
        return "small"
    if group[0] == "a" and group != "au":
        return "wide" if index % 2 == 0 else "open"
    if group in {"ee", "ea", "ei", "ie", "ey"}:
        return "wide"
    return "open"


@lru_cache(maxsize=4096)
def _syllable_plan(word: str, n: int) -> tuple[tuple[str, bool], ...]:
    """For each of ``n`` syllables of a written word: its open mouth shape, and whether
    it starts on pressed lips (an m, b or p onset, as in "money", "paid", "people")."""

    if re.search(r"\d", word):
        return tuple((_NUMBER_SHAPES[i % len(_NUMBER_SHAPES)], False) for i in range(n))
    letters = re.sub(r"[^a-z]", "", word.lower())
    short = len(letters) <= 3
    groups: list[tuple[str, bool]] = []
    previous_end = 0
    for match in _VOWELS.finditer(letters):
        start, group = match.start(), match.group()
        if len(group) > 1 and ((start == 0 and group[0] == "y") or (group[0] == "u" and letters[start - 1:start] == "q")):
            start, group = start + 1, group[1:]  # "you", "year", "quick": the y and the u are consonants
        onset = letters[previous_end:start].replace("ph", "")
        shape = _vowel_shape(group, letters[match.end():], short, len(groups))
        groups.append((shape, any(ch in "mbp" for ch in onset)))
        previous_end = match.end()
    if not groups:  # no vowels to go by ("CS", "HR"): spelled out letter by letter
        return tuple((_NUMBER_SHAPES[i % len(_NUMBER_SHAPES)], False) for i in range(n))
    return tuple(groups[min(i * len(groups) // max(n, 1), len(groups) - 1)] for i in range(n))


def _speaking_fraction(text: str) -> float:
    """Share of a word's timing slot that is speech; the rest is the pause at a comma or period."""

    pause = _PUNCT_PAUSE.get(text.rstrip("\"')]”’")[-1:] if text else "", 0.0)
    if not pause:
        return 1.0
    letters = max(1, sum(ch.isalnum() for ch in text))
    return (letters + 1.5) / (letters + 1.5 + pause)


def pause_in_slot_for(engine: str | None) -> bool:
    """Whether the word timings of a voiceover from this engine hold the pause after a
    comma or period inside the punctuated word's slot (pass it to mouth_at/draw_mascot).

    Estimated timings (``voice._time_words``: Kokoro, the older engines and voice-free
    reels) do; forced-aligned timings (``TimedVoiceover.engine`` "gemini:...") end each
    word when its sound ends, so pauses are gaps between words.
    """

    return not str(engine or "").strip().lower().startswith("gemini")


def mouth_at(t: float, words: Sequence[TimedWord], *, pause_in_slot: bool = True, fps: float = 30.0) -> str:
    """Mouth shape at time ``t`` (seconds) for speech with these word timings.

    Closed outside words. While a word is spoken the mouth opens and closes once
    per estimated syllable (at most about 7-8 times a second): a "small" onset
    (lips pressed "closed" before m, b or p), an open peak shaped by the vowel
    ("o" for rounded vowels like you/how/go, "wide" for a stressed a or ee,
    "small" for short words, a cycle of big shapes for numbers like $185k), then
    "small" again and a close that lasts at least one frame at ``fps`` so every
    syllable visibly shuts. ``pause_in_slot`` (the default, matching
    ``voice._time_words``) keeps the mouth shut for the pause after a comma or
    period inside that word's slot; pass False for forced-aligned timings (see
    pause_in_slot_for). Deterministic.
    """

    for word in words:
        if word.start <= t < word.end:
            break
    else:
        return "closed"
    span = word.end - word.start
    if pause_in_slot:
        span *= _speaking_fraction(word.text)
    n = _syllables(word.text)
    if n == 0 or span <= 0 or t >= word.start + span:
        return "closed"
    n = max(1, min(n, int(span / _MIN_SYLLABLE) or 1))
    syllable = span / n
    position = (t - word.start) / syllable
    k = min(int(position), n - 1)
    phase = position - k
    shape, lips_pressed = _syllable_plan(word.text, n)[k]
    if phase < (0.24 if lips_pressed else 0.16):
        return "closed" if lips_pressed else "small"
    if phase < 0.64:
        return shape
    closing = min(0.3, max(0.14, 1.0 / (max(float(fps), 1.0) * syllable)))
    return "small" if phase < 1.0 - closing else "closed"


BLINK_SECONDS = 0.12


@lru_cache(maxsize=128)
def _blink_times(seed: int, first: float | None) -> tuple[float, ...]:
    rng = random.Random(zlib.crc32(f"mascot-blink:{seed}".encode()))
    t = first if first is not None else 0.9 + rng.random() * 1.2
    times = []
    while t < 600.0:
        times.append(t)
        if rng.random() < 0.12:  # an occasional double blink
            t += 0.26
            times.append(t)
        t += 2.5 + rng.random() * 1.5
    return tuple(times)


def blink_at(t: float, seed: int = 0, first: float | None = None) -> float:
    """Eyelid closure at time ``t``: 0 open, 1 closed.

    Blinks come every 2.5-4 s on a schedule fixed by ``seed``, each about 120 ms
    (40 ms closing, 40 ms closed, 40 ms opening). The first blink lands at
    ``first`` seconds if given, else between 0.9 and 2.1 s, so frame 0 always has
    open eyes. The schedule covers the first 10 minutes, far longer than a reel.
    """

    if t <= 0:
        return 0.0
    times = _blink_times(int(seed), None if first is None else round(float(first), 3))
    lo, hi = 0, len(times)
    while lo < hi:  # last blink that started at or before t
        mid = (lo + hi) // 2
        if times[mid] <= t:
            lo = mid + 1
        else:
            hi = mid
    if lo == 0:
        return 0.0
    u = (t - times[lo - 1]) / BLINK_SECONDS
    if u >= 1.0:
        return 0.0
    if u < 1 / 3:
        return u * 3
    if u < 2 / 3:
        return 1.0
    return (1.0 - u) * 3


def idle_offset(t: float, amplitude: float = 4.0, period: float = 3.2, phase: float = 0.0) -> float:
    """Vertical breathing bob in pixels, between -amplitude and +amplitude."""

    return amplitude * math.sin(2 * math.pi * (t / period + phase))


def pop_scale(u: float, peak: float = 1.06, duration: float = 0.2) -> float:
    """Reaction pop: 1.0 -> ``peak`` -> 1.0 over ``duration`` seconds.

    ``u`` is seconds since the reaction started; 1.0 outside the window. Fast
    attack over the first 35%, eased release.
    """

    if u <= 0 or u >= duration:
        return 1.0
    x = u / duration
    if x < 0.35:
        k = 1 - (1 - x / 0.35) ** 2
    else:
        r = (1 - x) / 0.65
        k = r * r * (3 - 2 * r)
    return 1.0 + (peak - 1.0) * k


@lru_cache(maxsize=1)
def default_mascot() -> Mascot:
    """The process-wide Mascot with the default palette (one shared pose cache)."""

    return Mascot()


def draw_mascot(
    frame: Image.Image,
    t: float,
    *,
    words: Sequence[TimedWord] = (),
    expression: str = "neutral",
    prop: str | None = None,
    seed: int = 0,
    feet: Point = STANDARD_FEET,
    scale: float = STANDARD_SCALE,
    look: tuple[float, float] = (0.0, 0.0),
    pop_at: float | None = None,
    sweat: bool = False,
    tears: bool = False,
    mouth: str | None = None,
    first_blink: float | None = None,
    mascot: Mascot | None = None,
    pause_in_slot: bool = True,
    fps: float = 30.0,
) -> Image.Image:
    """Composite the animated mascot onto ``frame`` (RGBA or RGB) in place and return it.

    The mouth follows ``words`` (or REST_MOUTHS for the expression when there are
    no words and ``mouth`` is None), the eyes blink on the ``seed`` schedule
    (first blink at ``first_blink`` seconds if given), the body breathes, and
    ``pop_at`` (seconds) starts a quick reaction pop. Pass ``words`` only for
    lines the mascot speaks; ``pause_in_slot`` and ``fps`` go to mouth_at (see
    pause_in_slot_for). ``feet`` may put the sticker partly or entirely off the
    frame, e.g. for a slide-in: only the visible part is drawn. Lenient on values
    from scripts: loose expression and prop names go through resolve_expression
    and resolve_prop (an unknown prop is dropped), and a None ``look`` or
    ``seed`` means the default.
    """

    mascot = mascot or default_mascot()
    expression = resolve_expression(expression)
    prop = resolve_prop(prop)
    seed = int(seed) if seed is not None else 0
    look = look if look is not None else (0.0, 0.0)
    width, height = Mascot.size(scale)
    fx, fy = Mascot.feet(scale)
    k = pop_scale(t - pop_at) if pop_at is not None else 1.0
    if abs(k - 1.0) > 1e-3:
        width, height = max(1, round(width * k)), max(1, round(height * k))
        fx, fy = fx * k, fy * k
    x = int(round(feet[0] - fx))
    y = int(round(feet[1] - fy + idle_offset(t, phase=(seed % 97) / 97)))
    # The part of the sticker that lands on the frame; nothing to draw if none does.
    x0, y0 = max(x, 0), max(y, 0)
    x1, y1 = min(x + width, frame.width), min(y + height, frame.height)
    if x1 <= x0 or y1 <= y0:
        return frame
    if mouth not in MOUTHS:
        mouth = mouth_at(t, words, pause_in_slot=pause_in_slot, fps=fps) if words else REST_MOUTHS[expression]
    pose = mascot.render(expression, mouth=mouth, blink=blink_at(t, seed, first_blink), look=look, prop=prop, scale=scale, sweat=sweat, tears=tears)
    if pose.size != (width, height):
        pose = pose.resize((width, height), Image.BILINEAR)
    if (x0, y0, x1, y1) != (x, y, x + width, y + height):
        pose = pose.crop((x0 - x, y0 - y, x1 - x, y1 - y))
    if frame.mode == "RGBA":
        frame.alpha_composite(pose, (x0, y0))
    else:
        frame.paste(pose, (x0, y0), pose)
    return frame
