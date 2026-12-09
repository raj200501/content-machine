"""Asset quality gates: never ship a broken proof (creative spec, change 12).

- A page capture is dropped when it shows an error, bot wall or consent page,
  when most of what the reel would show is blank, or when the target text (the
  role title and the pay) was not found on it. The proof scene then falls back
  to the drawn posting card.
- Letter-avatar logos (the coloured square with an initial that logos.py makes
  when no real logo is available) never appear on frame 0; the studio draws a
  bold typographic wordmark instead.

Rejections are logged with the host and a reason only (the repo and its logs
are public), and returned for the render metadata.
"""

from __future__ import annotations

import logging
from urllib.parse import urlparse

import numpy as np
from PIL import Image

LOG = logging.getLogger(__name__)

# Text that marks a page we must not show as "the real posting".
BAD_PAGE_TEXT = (
    "502", "bad gateway", "access denied", "just a moment", "attention required", "verify you are human",
    "accept all", "cookie", "sign in", "log in to", "page not found", "something went wrong",
)
BLANK_SHARE = 0.40  # more than this share of the visible area blank: reject
TILE = 72
BADGE_COLOR = (139, 92, 246)  # logos._badge fill


def _host(url: str) -> str:
    try:
        return urlparse(url or "").netloc.lower()[:80]
    except ValueError:
        return ""


def blank_share(image: Image.Image, top: int = 0, height: int | None = None) -> float:
    """Share of TILE x TILE tiles in the window that are a single flat colour."""

    gray = image.convert("L")
    bottom = gray.height if height is None else min(gray.height, top + height)
    top = max(0, min(top, max(bottom - TILE, 0)))
    window = np.asarray(gray.crop((0, top, gray.width, bottom)), dtype=np.float32)
    rows, cols = window.shape[0] // TILE, window.shape[1] // TILE
    if rows == 0 or cols == 0:
        return 1.0
    tiles = window[: rows * TILE, : cols * TILE].reshape(rows, TILE, cols, TILE)
    spread = tiles.std(axis=(1, 3))
    return float((spread < 2.0).mean())


def capture_problem(capture, view_height: int = 1920) -> str:
    """Why a page capture must not be shown, or "" when it is fine."""

    if capture is None:
        return "no capture"
    text = str(getattr(capture, "text", "") or "").lower()
    for flag in BAD_PAGE_TEXT:
        if flag in text:
            return f"page text: {flag}"
    if not getattr(capture, "title", None):
        return "title not found"
    if not getattr(capture, "pay", None):
        return "pay not found"
    try:
        with Image.open(capture.image_path) as image:
            pay = capture.pay
            focus = int(pay[1]) - view_height // 2 if pay else 0
            share = blank_share(image, max(focus, 0), view_height)
    except (OSError, ValueError) as exc:
        return f"unreadable image: {type(exc).__name__}"
    if share > BLANK_SHARE:
        return f"mostly blank ({share:.0%})"
    return ""


def gate_capture(capture, url: str, rejections: list[dict]) -> bool:
    """True when the capture may be shown; otherwise logs and records why not."""

    problem = capture_problem(capture)
    if not problem:
        return True
    entry = {"asset": "page_capture", "host": _host(url), "reason": problem}
    rejections.append(entry)
    LOG.info("Dropping page capture from %s: %s", entry["host"] or "unknown host", problem)
    return False


def is_letter_avatar(image: Image.Image | None) -> bool:
    """True for the lettered placeholder badge logos.py draws when a logo is missing."""

    if image is None:
        return False
    rgba = image.convert("RGBA")
    size = min(rgba.size)
    if size < 8:
        return False
    points = [(rgba.width // 2, 2), (2, rgba.height // 2), (rgba.width // 2, rgba.height - 3), (rgba.width - 3, rgba.height // 2)]
    hits = 0
    for point in points:
        r, g, b, a = rgba.getpixel(point)
        if a > 200 and abs(r - BADGE_COLOR[0]) < 12 and abs(g - BADGE_COLOR[1]) < 12 and abs(b - BADGE_COLOR[2]) < 12:
            hits += 1
    return hits >= 3


def gate_logo(image: Image.Image | None, company: str, rejections: list[dict]) -> Image.Image | None:
    """The logo when it is real; None (and a log entry) for a letter avatar."""

    if image is None or not is_letter_avatar(image):
        return image
    rejections.append({"asset": "logo", "company": str(company)[:60], "reason": "letter avatar"})
    return None
