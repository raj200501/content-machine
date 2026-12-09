"""Hand-written content for the new reel formats, read from app/writing/content/<kind>.json.

load(kind) returns the live items: not retired and passing content_lint (ids are
unique too, so by_id() is never ambiguous). A bad item is skipped, never fatal:
one typo must not stop a posting run, and the content test in CI catches it
before it merges. Each library is read once per process; callers get copies, so
changing an item never changes the cache. Only counts are logged, never content.
"""

from __future__ import annotations

import copy
import logging
from pathlib import Path

from app.writing.content_lint import KINDS, item_errors, read_items

LOG = logging.getLogger(__name__)
CONTENT_DIR = Path(__file__).with_name("content")
# (folder, kind) -> (live items, retired items that still pass the linter)
_CACHE: dict[tuple[str, str], tuple[list[dict], list[dict]]] = {}


def _library(kind: str) -> tuple[list[dict], list[dict]]:
    if kind not in KINDS:
        raise ValueError(f"unknown content library {kind!r}")
    key = (str(CONTENT_DIR), kind)
    if key not in _CACHE:
        _CACHE[key] = _read(kind, CONTENT_DIR / f"{kind}.json")
    return _CACHE[key]


def _read(kind: str, path: Path) -> tuple[list[dict], list[dict]]:
    if not path.exists():
        return [], []
    try:
        items = read_items(path)
    except (OSError, ValueError) as exc:
        LOG.warning("Content library %s is unreadable (%s); using no items.", kind, type(exc).__name__)
        return [], []
    if not isinstance(items, list):
        LOG.warning("Content library %s is not a JSON array; using no items.", kind)
        return [], []
    live, retired, retired_count, skipped = [], [], 0, 0
    for item, errors in zip(items, item_errors(kind, items)):
        if isinstance(item, dict) and item.get("retired") is True:
            retired_count += 1
            if not errors:
                retired.append(item)
        elif errors:
            skipped += 1
        else:
            live.append(item)
    log = LOG.warning if skipped else LOG.info
    log("Content library %s: %d live, %d retired, %d skipped (failed lint).", kind, len(live), retired_count, skipped)
    return live, retired


def load(kind: str) -> list[dict]:
    """The live items of a library, in file order ([] when its file doesn't exist yet)."""

    return copy.deepcopy(_library(kind)[0])


def by_id(kind: str, item_id: str, *, include_retired: bool = False) -> dict | None:
    """One item by its stable id. Retired items only on request (e.g. to explain an old post)."""

    live, retired = _library(kind)
    for item in live + retired if include_retired else live:
        if item["id"] == item_id:
            return copy.deepcopy(item)
    return None


def clear_cache() -> None:
    """Forget what was read, so the next call reads the files again."""

    _CACHE.clear()
