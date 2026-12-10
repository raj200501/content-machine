"""Asset quality gates: never ship a broken proof (creative spec, change 12).

- A page capture is dropped when its title or main heading names an error
  page, bot wall or sign-in page, when something still pinned over the page is
  a consent or sign-in wall, when more than 40% of what the reel would show is
  blank, or when the target text (the role title and the pay) was not found on
  it. The proof scene then falls back to the drawn posting card.
- Letter-avatar logos (the coloured square with an initial that logos.py makes
  when no real logo is available) never appear on frame 0; the studio draws a
  bold typographic wordmark instead.

Rejections are logged with the host and a reason only (the repo and its logs
are public), and returned for the render metadata.
"""

from __future__ import annotations

import logging
import re
from urllib.parse import urlparse

import numpy as np
from PIL import Image

LOG = logging.getLogger(__name__)


def _phrases(*phrases: str) -> re.Pattern:
    """Whole words only: "design intern" must never read as "sign in"."""

    return re.compile(r"\b(?:" + "|".join(re.escape(p).replace(r"\ ", r"\s+") for p in phrases) + r")\b")


# What an error page, bot wall or sign-in page puts in its title or main heading.
# Matched against the page title and the visible h1s only (PageCapture.text): a real
# posting's body mentions cookie policies, sign-in links and ids such as "R-25021",
# and those must not drop it.
ERROR_TEXT = _phrases(
    "bad gateway", "access denied", "just a moment", "attention required", "verify you are human",
    "page not found", "something went wrong", "service unavailable", "gateway time-out", "gateway timeout",
    "internal server error", "sign in", "sign up", "log in", "login", "before you continue", "cookie settings",
    "cookie preferences", "privacy choices",
)
ERROR_CODE = re.compile(r"\b(?:403|404|429|500|502|503|504)\b")  # only in a short title ("502 Bad Gateway")
# What a consent or sign-in wall says. Matched against what is still pinned over the
# page (fixed, sticky and dialog elements) after page_capture removed the overlays it
# recognises (PageCapture.overlay_text).
WALL_TEXT = _phrases(
    "accept all", "allow all", "reject all", "accept cookies", "cookie", "cookies", "consent", "sign in", "log in",
    "verify you are human",
)
BLANK_SHARE = 0.40  # more than this share of the visible area blank: reject
BAND = 72  # px: blank is measured on full-width rows of this height
BADGE_COLOR = (139, 92, 246)  # logos._badge fill


def _host(url: str) -> str:
    try:
        return urlparse(url or "").netloc.lower()[:80]
    except ValueError:
        return ""


def blank_share(image: Image.Image, top: int = 0, height: int | None = None) -> float:
    """Share of the window's full-width BAND-px rows that are a single flat colour.

    Whole rows, not tiles: side margins, short lines and the gaps between
    paragraphs are layout, not a blank page. Eleven live postings scored
    0.00-0.12 here (the old 72 px tile measure put a legible one at 0.48); a
    page that did not render scores 0.9-1.0.
    """

    gray = image.convert("L")
    bottom = gray.height if height is None else min(gray.height, top + height)
    top = max(0, min(top, max(bottom - BAND, 0)))
    window = np.asarray(gray.crop((0, top, gray.width, bottom)), dtype=np.float32)
    rows = window.shape[0] // BAND
    if rows == 0 or window.shape[1] == 0:
        return 1.0
    bands = window[: rows * BAND].reshape(rows, BAND * window.shape[1])
    return float((bands.std(axis=1) < 2.0).mean())


def text_problem(capture) -> str:
    """An error or wall phrase in the page's title, heading or pinned overlays, or ""."""

    heading = " ".join(str(getattr(capture, "text", "") or "").lower().split())
    found = ERROR_TEXT.search(heading)
    if found:
        return f"page title: {found.group(0)}"
    for part in heading.split(" | "):
        code = ERROR_CODE.search(part)
        if code and len(part.split()) <= 4:
            return f"page title: {code.group(0)}"
    overlay = " ".join(str(getattr(capture, "overlay_text", "") or "").lower().split())
    found = WALL_TEXT.search(overlay) or ERROR_TEXT.search(overlay)
    if found:
        return f"overlay: {found.group(0)}"
    return ""


def capture_problem(capture, view_height: int = 1920) -> str:
    """Why a page capture must not be shown, or "" when it is fine."""

    if capture is None:
        return "no capture"
    problem = text_problem(capture)
    if problem:
        return problem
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
