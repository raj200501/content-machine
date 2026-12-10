"""Reel covers: a 1080x1920 sRGB JPEG built from the frame-0 composition.

The studio draws the settled hook composition with the cover text (at most four
words) in place of the headline and a series badge above it, then saves it here.
The cover keeps its words inside the profile grid's 3:4 centre crop
(y 240-1680), so it reads on the grid as well as in the Reels tab.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw

W, H = 1080, 1920
MAX_BYTES = 8 * 1024 * 1024
GRID_CROP = (0, 240, 1080, 1680)  # 3:4 centre crop the profile grid shows


@lru_cache(maxsize=1)
def srgb_profile() -> bytes | None:
    try:
        from PIL import ImageCms

        return ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    except Exception:  # Pillow built without littlecms: plain JPEG is still sRGB by convention
        return None


def save_cover(image: Image.Image, path: Path, quality: int = 90) -> Path:
    """Write an RGB baseline-compatible JPEG under 8 MB, tagged sRGB when possible."""

    rgb = image.convert("RGB")
    if rgb.size != (W, H):
        rgb = rgb.resize((W, H), Image.LANCZOS)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    profile = srgb_profile()
    while True:
        options = {"quality": quality, "optimize": True, "progressive": True}
        if profile:
            options["icc_profile"] = profile
        rgb.save(path, "JPEG", **options)
        if path.stat().st_size < MAX_BYTES or quality <= 40:
            return path
        quality -= 10


def badge_tile(text: str, face, fill, ink, pad: tuple[int, int] = (30, 14)) -> Image.Image:
    """A pill with the series name, e.g. "PAY CHECK"."""

    text = str(text or "").upper()
    box = face.getbbox(text)
    width, height = box[2] - box[0] + pad[0] * 2, box[3] - box[1] + pad[1] * 2
    tile = Image.new("RGBA", (max(width, 1), max(height, 1)), (0, 0, 0, 0))
    draw = ImageDraw.Draw(tile)
    draw.rounded_rectangle([0, 0, width - 1, height - 1], radius=height // 2, fill=fill)
    draw.text((pad[0] - box[0], pad[1] - box[1]), text, font=face, fill=ink)
    return tile
