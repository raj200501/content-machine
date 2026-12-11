"""Content for the new reel formats: hand-written items from app/writing/content/<kind>.json,
plus the items weekly library growth wrote and graded (library_growth.py), kept in the
database's generated_items table.

load(kind) returns the live hand-written items: not retired and passing content_lint (ids
are unique too, so by_id() is never ambiguous). items(kind, db) returns those first, then
the generated items that are still active, so a format needs one accessor for both. A bad
item is skipped, never fatal: one typo must not stop a posting run, and the content test in
CI catches it before it merges. Each library is read once per process; callers get copies,
so changing an item never changes the cache. Only counts are logged, never content.

Generated items have ids "g-" plus a short hash, which no hand-written id may use, so a hook
id (fmt:<format>:<id>, see hook_id) says where its item came from. Search hacks (hacks_v2)
are never generated: their facts are verified by hand.
"""

from __future__ import annotations

import copy
import json
import logging
from pathlib import Path

from app.writing.content_lint import GENERATED_PREFIX, HEADLINE, KINDS, _normalize, item_errors, read_items

LOG = logging.getLogger(__name__)
CONTENT_DIR = Path(__file__).with_name("content")
# The reel format each library feeds, as in hook ids: fmt:<format>:<item id>.
FORMATS = {
    "pov_memes": "pov_meme",
    "code_puzzles": "code_puzzle",
    "hot_takes": "hot_take",
    "resume_spot": "resume_spot",
    "answer_abc": "answer_abc",
    "hacks_v2": "hack",
    "playbooks": "playbook",
}
# Libraries that weekly growth adds to. hacks_v2 never: a search trick must be checked by hand.
HAND_ONLY = frozenset({"hacks_v2"})
GENERATED_KINDS = tuple(kind for kind in KINDS if kind not in HAND_ONLY)
# (folder, kind) -> (live items, retired items that still pass the linter, every item in the file)
_CACHE: dict[tuple[str, str], tuple[list[dict], list[dict], list[dict]]] = {}
# (kind, generated item as canonical JSON) -> whether it passes today's checks. Checking a code
# puzzle runs it, so each generated item is checked once per process.
_CHECKED: dict[tuple[str, str], bool] = {}


def _library(kind: str) -> tuple[list[dict], list[dict], list[dict]]:
    if kind not in KINDS:
        raise ValueError(f"unknown content library {kind!r}")
    key = (str(CONTENT_DIR), kind)
    if key not in _CACHE:
        _CACHE[key] = _read(kind, CONTENT_DIR / f"{kind}.json")
    return _CACHE[key]


def _read(kind: str, path: Path) -> tuple[list[dict], list[dict], list[dict]]:
    if not path.exists():
        return [], [], []
    try:
        items = read_items(path)
    except (OSError, ValueError) as exc:
        LOG.warning("Content library %s is unreadable (%s); using no items.", kind, type(exc).__name__)
        return [], [], []
    if not isinstance(items, list):
        LOG.warning("Content library %s is not a JSON array; using no items.", kind)
        return [], [], []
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
    return live, retired, [item for item in items if isinstance(item, dict)]


def load(kind: str) -> list[dict]:
    """The live hand-written items of a library, in file order ([] when its file doesn't exist yet)."""

    return copy.deepcopy(_library(kind)[0])


def all_handwritten(kind: str) -> list[dict]:
    """Every hand-written item in the file: live, retired or failing lint. Their ids and
    headlines stay taken, so generated items are checked against all of them."""

    return copy.deepcopy(_library(kind)[2])


def items(kind: str, db=None) -> list[dict]:
    """Every live item of a library: the hand-written ones (as load()), then, given the
    database, the active generated ones, oldest first.

    Generated items are checked again (content_lint plus the extra rules for model-written
    text, once per process), and one whose id or headline a hand-written item already has
    is left out. A database problem means hand-written items only, never an error.
    """

    handwritten = load(kind)
    if db is None or kind not in GENERATED_KINDS:
        return handwritten
    return handwritten + _generated(kind, db)


def by_id(kind: str, item_id: str, *, include_retired: bool = False, db=None) -> dict | None:
    """One item by its stable id. Retired hand-written items only on request (e.g. to explain an
    old post); generated items only given the database, and only while they are active."""

    live, retired, _every = _library(kind)
    for item in live + retired if include_retired else live:
        if item["id"] == item_id:
            return copy.deepcopy(item)
    if db is not None and kind in GENERATED_KINDS and is_generated(item_id):
        for item in _generated(kind, db):
            if item["id"] == item_id:
                return item
    return None


def hook_id(kind: str, item_id: str) -> str:
    """The hook id a reel built from this item carries: fmt:<format>:<item id>."""

    return f"fmt:{FORMATS[kind]}:{item_id}"


def is_generated(item_id: str) -> bool:
    """Whether an item id (or the last part of a hook id) belongs to a generated item."""

    return isinstance(item_id, str) and item_id.startswith(GENERATED_PREFIX)


def _generated(kind: str, db) -> list[dict]:
    # library_growth imports this module, so import it here, when it's needed.
    from app.writing.library_growth import check_generated, generated_items

    try:
        rows = generated_items(db, kind)
    except Exception as exc:  # the database is optional here: never fatal
        LOG.warning("Generated %s items are unreadable (%s); using hand-written ones only.", kind, type(exc).__name__)
        return []
    every = _library(kind)[2]
    field = HEADLINE[kind]
    taken_ids = {item.get("id") for item in every}
    taken_text = {_normalize(item[field]) for item in every if isinstance(item.get(field), str)}
    found, skipped = [], 0
    for key, item in rows:
        text = item.get(field)
        headline = _normalize(text) if isinstance(text, str) else ""
        if key in taken_ids or not headline or headline in taken_text or not _passes(kind, item, check_generated):
            skipped += 1
            continue
        taken_ids.add(key)
        taken_text.add(headline)
        found.append(item)
    log = LOG.info if skipped else LOG.debug
    log("Generated %s: %d active, %d skipped (failed checks or repeats).", kind, len(found), skipped)
    return found


def _passes(kind: str, item: dict, check) -> bool:
    key = (kind, json.dumps(item, sort_keys=True))
    if key not in _CHECKED:
        _CHECKED[key] = not check(kind, item)
    return _CHECKED[key]


def clear_cache() -> None:
    """Forget what was read and checked, so the next call reads the files again."""

    _CACHE.clear()
    _CHECKED.clear()
