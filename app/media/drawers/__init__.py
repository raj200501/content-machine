"""Scene drawers for show segments, one module per segment family.

Each module registers its drawers with ``studio.register_drawer(kind, fn, hook=...)``
when imported. ``app.media.studio`` calls ``load_all()`` at the end of its own module,
so every drawer here is in ``studio.DRAWERS`` before the first frame is drawn. A module
that fails to import is logged and skipped: its scene kinds then fall back to the plain
tip card instead of crashing the render. Modules whose name starts with ``_`` are skipped.

A drawer has the studio signature ``fn(frame, shot, u)``: ``frame`` is the 1080x1920 PIL
image to draw on, ``shot`` the Shot (``shot.spec`` is the scene dict, ``shot.world`` the
visual world, ``shot.index`` the line index) and ``u`` the seconds since the line started.
"""

from __future__ import annotations

import importlib
import logging
import pkgutil

LOG = logging.getLogger(__name__)
_LOADED = False


def load_all() -> None:
    global _LOADED
    if _LOADED:
        return
    _LOADED = True
    for info in sorted(pkgutil.iter_modules(__path__), key=lambda module: module.name):
        if info.name.startswith("_"):
            continue
        try:
            importlib.import_module(f"{__name__}.{info.name}")
        except Exception:  # one broken family must not stop every render
            LOG.exception("drawer module %s failed to load; its scene kinds fall back to the tip card", info.name)
