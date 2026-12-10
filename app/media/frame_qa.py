"""Frame QA for studio reels: frame-0 rules, contrast, text fit.

Frame 0 is the frame Instagram tests the reel with, so it gets a checklist
(creative spec, change 1):

- every element at full opacity
- a tension headline: 2-6 words, 120-150 px type, at most 2 lines of at most
  16 characters, top edge at y 300-380, contrast >= 7:1
- one proof object near (520, 960)
- no label, handle or word caption as the first read
- all text inside the safe zone (x 60-940, y 220-1500)
- text boxes cover well under half the frame (< 45%)

Drawing code reports each text block it draws (role, box, size, colours) to the
active recorder; `frame0_check` reads those records together with the rendered
pixels. In production the check is soft (logged and stored in the render
metadata); the tests run it as a hard gate for every format.
"""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Callable, Iterator

import numpy as np
from PIL import Image

from app.media.motion import ZOOM_CENTER, punch_in_zoom

W, H = 1080, 1920
SAFE = (60, 220, 940, 1500)
HEADLINE_SIZE = (120, 150)
HEADLINE_TOP = (300, 380)
HEADLINE_WORDS = (2, 6)
HEADLINE_LINES = 2
HEADLINE_CHARS = 16
MIN_CONTRAST = 7.0
MAX_TEXT_SHARE = 0.45
PROOF_CENTER = (520, 960)
LABEL_ROLES = {"label", "handle"}

RGB = tuple[int, int, int]


# --------------------------------------------------------------- contrast --


def relative_luminance(rgb) -> float:
    def channel(value: float) -> float:
        c = value / 255.0
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (channel(float(v)) for v in rgb[:3])
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast_ratio(a, b) -> float:
    la, lb = relative_luminance(a), relative_luminance(b)
    light, dark = max(la, lb), min(la, lb)
    return (light + 0.05) / (dark + 0.05)


def _luminance_array(pixels: np.ndarray) -> np.ndarray:
    c = pixels[..., :3].astype(np.float32) / 255.0
    c = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    return 0.2126 * c[..., 0] + 0.7152 * c[..., 1] + 0.0722 * c[..., 2]


def measured_contrast(frame: Image.Image, box, colors: list[RGB]) -> float | None:
    """Worst-case contrast of the text colours against what is actually behind them.

    Pixels near any text colour are glyphs (or their anti-aliasing); everything
    else in the box is background. The background is taken at its 10th/90th
    percentile, whichever is closer to the text, so a stray bright pixel does
    not hide a muddy backdrop.
    """

    x0, y0, x1, y1 = (int(round(v)) for v in box)
    x0, y0, x1, y1 = max(x0, 0), max(y0, 0), min(x1, frame.width), min(y1, frame.height)
    if x1 - x0 < 4 or y1 - y0 < 4 or not colors:
        return None
    pixels = np.asarray(frame.convert("RGB").crop((x0, y0, x1, y1)), dtype=np.float32)
    flat = pixels.reshape(-1, 3)
    far = np.ones(flat.shape[0], dtype=bool)
    for color in colors:
        far &= np.linalg.norm(flat - np.array(color[:3], dtype=np.float32), axis=1) > 110
    if far.sum() < 50:
        return None
    lum = _luminance_array(flat[far])
    worst = None
    for color in colors:
        text = relative_luminance(color)
        bg = float(np.percentile(lum, 90 if text >= np.median(lum) else 10))
        light, dark = max(text, bg), min(text, bg)
        ratio = (light + 0.05) / (dark + 0.05)
        worst = ratio if worst is None else min(worst, ratio)
    return worst


# ----------------------------------------------------------------- records --


@dataclass
class TextRecord:
    role: str  # headline | label | handle | caption | proof | text
    box: tuple[float, float, float, float]  # base canvas, before the global zoom
    text: str = ""
    size: int = 0  # nominal type size in px
    lines: list[str] = field(default_factory=list)
    colors: list[RGB] = field(default_factory=list)
    alpha: float = 1.0
    is_text: bool = True  # False for a proof object that is an image
    zoomed: bool = True  # False for overlays drawn after the camera (captions)

    def frame_box(self, zoom: float) -> tuple[float, float, float, float]:
        if not self.zoomed:
            return tuple(self.box)
        x0, y0 = _to_frame((self.box[0], self.box[1]), zoom)
        x1, y1 = _to_frame((self.box[2], self.box[3]), zoom)
        return x0, y0, x1, y1


def _to_frame(point, zoom):
    return ZOOM_CENTER[0] + (point[0] - ZOOM_CENTER[0]) * zoom, ZOOM_CENTER[1] + (point[1] - ZOOM_CENTER[1]) * zoom


class Recorder:
    def __init__(self) -> None:
        self.records: list[TextRecord] = []

    def add(self, record: TextRecord) -> None:
        self.records.append(record)


_ACTIVE: list[Recorder] = []


@contextmanager
def recording() -> Iterator[Recorder]:
    recorder = Recorder()
    _ACTIVE.append(recorder)
    try:
        yield recorder
    finally:
        _ACTIVE.remove(recorder)


def note(role: str, box, *, text: str = "", size: int = 0, lines=None, colors=None, alpha: float = 1.0, is_text: bool = True,
         zoomed: bool = True) -> None:
    """Report a drawn block to the active recorder (a no-op while not recording)."""

    if not _ACTIVE or alpha <= 0.01:
        return
    _ACTIVE[-1].add(
        TextRecord(role, tuple(float(v) for v in box), text, int(size), list(lines or []),
                   [tuple(int(c) for c in color[:3]) for color in (colors or [])], float(alpha), is_text, zoomed)
    )


# ------------------------------------------------------------------ fitting --


@dataclass(frozen=True)
class Fit:
    font: object
    size: int
    lines: list[str]
    truncated: bool = False


def _wrap(text: str, face, max_width: float) -> list[str]:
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


def _fits(lines: list[str], face, max_width: float, max_lines: int, max_chars: int | None) -> bool:
    if len(lines) > max_lines:
        return False
    if max_chars and any(len(line) > max_chars for line in lines):
        return False
    return all(face.getlength(line) <= max_width for line in lines)


def fit_text(
    text: str,
    make_font: Callable[[int], object],
    max_width: float,
    *,
    start: int,
    minimum: int,
    lines: int = 1,
    max_lines: int | None = None,
    max_chars: int | None = None,
    step: int = 2,
    wrapper: Callable[[str, object, float], list[str]] | None = None,
) -> Fit:
    """Fit text in a box: shrink first, then rewrap onto more lines, and only then
    truncate with an ellipsis. Never returns text wider than max_width.

    `wrapper(text, font, max_width)` replaces the word wrap, e.g. to break a link
    (no spaces) at any character."""

    text = " ".join(str(text or "").split())
    wrap = wrapper or _wrap
    max_lines = max(max_lines or lines, lines)
    for allowed in range(lines, max_lines + 1):
        size = start
        while size >= minimum:
            face = make_font(size)
            wrapped = wrap(text, face, max_width) if allowed > 1 else [text]
            if _fits(wrapped, face, max_width, allowed, max_chars):
                return Fit(face, size, wrapped)
            size -= step
    face = make_font(minimum)
    wrapped = wrap(text, face, max_width)[:max_lines] or [""]
    last = wrapped[-1]
    while last and (face.getlength(last + "…") > max_width or (max_chars and len(last) + 1 > max_chars)):
        # Drop whole words while there are any to drop; a link (one long token) loses characters.
        last = last.rsplit(" ", 1)[0].rstrip() if " " in last.strip() else last[:-1].rstrip()
    last = last.rstrip(",;:-–—")
    shown = sum(len(line.replace(" ", "")) for line in wrapped)
    if shown < len(text.replace(" ", "")) or last != wrapped[-1]:
        wrapped[-1] = (last + "…") if last else "…"
        return Fit(face, minimum, wrapped, True)
    return Fit(face, minimum, wrapped)


# ------------------------------------------------------------------- check --


def _union_share(boxes: list[tuple[float, float, float, float]]) -> float:
    if not boxes:
        return 0.0
    mask = np.zeros((H // 4, W // 4), dtype=bool)
    for x0, y0, x1, y1 in boxes:
        mask[max(int(y0 // 4), 0): max(int(np.ceil(y1 / 4)), 0), max(int(x0 // 4), 0): max(int(np.ceil(x1 / 4)), 0)] = True
    return float(mask.mean())


def frame0_check(frame: Image.Image, shot, records: list[TextRecord] | None = None) -> dict:
    """Check frame 0 against the hook rules. Returns {"passed", "issues", "metrics"}."""

    if records is None:
        assets = getattr(shot, "assets", {}) or {}
        records = assets.get("qa_records") or []
    zoom = punch_in_zoom(0.0)
    issues: list[str] = []
    metrics: dict = {}

    if frame.mode == "RGBA":
        alpha = np.asarray(frame.getchannel("A"))
        if int(alpha.min()) < 255:
            issues.append("frame has transparent pixels")
    faded = [r.role for r in records if r.alpha < 0.999]
    if faded:
        issues.append(f"not full opacity at t=0: {', '.join(sorted(set(faded)))}")

    headlines = [r for r in records if r.role == "headline"]
    if not headlines:
        issues.append("no headline on frame 0")
    else:
        head = headlines[0]
        words = len(" ".join(head.lines or [head.text]).split())
        top = head.frame_box(zoom)[1]
        metrics.update({"headline": " / ".join(head.lines), "headline_size": head.size, "headline_top": round(top, 1)})
        if not HEADLINE_WORDS[0] <= words <= HEADLINE_WORDS[1]:
            issues.append(f"headline has {words} words (want 2-6)")
        if len(head.lines) > HEADLINE_LINES:
            issues.append(f"headline runs {len(head.lines)} lines (max 2)")
        if any(len(line) > HEADLINE_CHARS for line in head.lines):
            issues.append("headline line over 16 characters")
        if not HEADLINE_SIZE[0] <= head.size <= HEADLINE_SIZE[1]:
            issues.append(f"headline type {head.size} px (want 120-150)")
        if not HEADLINE_TOP[0] <= top <= HEADLINE_TOP[1]:
            issues.append(f"headline top at y {top:.0f} (want 300-380)")
        ratio = measured_contrast(frame, head.frame_box(zoom), head.colors)
        metrics["headline_contrast"] = round(ratio, 2) if ratio else None
        if ratio is not None and ratio < MIN_CONTRAST:
            issues.append(f"headline contrast {ratio:.1f}:1 (want >= 7:1)")

    proofs = [r for r in records if r.role == "proof"]
    if not proofs:
        issues.append("no proof object on frame 0")
    else:
        x0, y0, x1, y1 = proofs[0].frame_box(zoom)
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        metrics["proof_center"] = (round(cx), round(cy))
        if abs(cx - PROOF_CENTER[0]) > 200 or abs(cy - PROOF_CENTER[1]) > 260:
            issues.append(f"proof object centred at ({cx:.0f}, {cy:.0f}), not near (520, 960)")

    labels = sorted({r.role for r in records if r.role in LABEL_ROLES})
    if labels:
        issues.append(f"label shown first: {', '.join(labels)}")
    if any(r.role == "caption" for r in records) and headlines:
        issues.append("word captions shown with the headline")

    text_boxes = []
    for record in records:
        if not record.is_text:
            continue
        box = record.frame_box(zoom)
        text_boxes.append(box)
        if box[0] < SAFE[0] - 0.5 or box[2] > SAFE[2] + 0.5 or box[1] < SAFE[1] - 0.5 or box[3] > SAFE[3] + 0.5:
            issues.append(f"{record.role} outside the safe zone: {tuple(round(v) for v in box)}")
    share = _union_share(text_boxes)
    metrics["text_share"] = round(share, 3)
    if share >= MAX_TEXT_SHARE:
        issues.append(f"text covers {share:.0%} of the frame (want < 45%)")
    return {"passed": not issues, "issues": issues, "metrics": metrics}
