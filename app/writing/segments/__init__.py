"""Show segments: every segment the show planner can schedule, declared in one place.

A segment lives in its own module in this package and registers a ``SegmentSpec`` when
imported. ``segments()`` imports every module once, so a new segment is a new file: there
is no shared list to edit. A module that fails to import is logged and skipped, and
planning carries on with the other segments.

The planner calls ``spec.supply(ctx)`` to learn how many fresh reels the segment could
make today, and ``spec.build(ctx)`` for one of them. ``build`` returns a ``FormatScript``
(``app.writing.formats``) or ``None`` when it has nothing fresh: a slot is never filled
with a repeat. Builders must not raise for ordinary gaps in data; the planner still
guards every call.

Conventions every builder follows:
- ``FormatScript.format`` is the segment name; ``FormatScript.variant`` is a stable key of
  the material (a library item id, or a data key such as a posting chain id) with no
  ``:``, so the hook id is ``fmt:<segment>:<key>`` and repeats can be found later.
- ``FormatScript.meta`` carries the script-level keys the renderer and publisher read
  (for example ``voice_mode``, ``addon``, ``first_comment``, ``answer``, ``intern``);
  ``to_package`` copies them into the script's metadata.
- House rules (GROWTH_PLAN.md section 4.1): numbers only from a stored posting or a named
  source, full posted pay ranges with location, no emoji, no screenshots of real pages.
"""

from __future__ import annotations

import importlib
import logging
import pkgutil
import random
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from typing import Any

LOG = logging.getLogger(__name__)


@dataclass(frozen=True)
class SegmentSpec:
    name: str  # FormatScript.format and the middle of the hook id; no ":"
    build: Callable[[SegmentContext], Any]  # -> FormatScript | None
    supply: Callable[[SegmentContext], int]  # fresh reels it could make today (0 = sits out)
    category: str = "application_strategy"  # topic category stored with the script, for reports
    series: str = ""  # series badge on frame 0 and the cover (<= 18 characters)
    voice_mode: str = "tts"  # default voice mode; "none" is a voice-free reel
    fiction: bool = False  # True when the reel is a skit (the intern is fictional; facts stay real)
    intern: bool = True  # False when the segment never shows the intern
    launch: bool = True  # launch segment (False: bench, built but not scheduled)
    description: str = ""
    # A segment that draws on a content library (an item returns only after repeat_days):
    # the planner keeps it to size x 7 / repeat_days reels a week so the library never runs dry.
    library: str = ""
    repeat_days: int = 0


@dataclass
class SegmentContext:
    """The day's material, shared by every builder the planner calls that day."""

    run_date: date
    rng: random.Random
    jobs: list = field(default_factory=list)  # JobRecord: open intern and new-grad postings
    market: Any = None  # Market over the last 30 days of postings
    recent_hook_ids: list[str] = field(default_factory=list)  # newest first, at least 90 days
    used_urls: set[str] = field(default_factory=set)  # postings already used today
    db: Any = None  # Database, or None in tests and previews
    settings: Any = None
    day_number: int | None = None  # show day (DAY 12); None before day 1 or with the show off
    intern: bool = True  # False for the control arm: render this reel without the intern
    hook_dates: dict = field(default_factory=dict)  # hook id -> date it last ran (for cooldowns in days)

    def available(self) -> list:
        """Postings not used by an earlier reel today."""

        return [job for job in self.jobs if getattr(job, "url", None) not in self.used_urls]

    def series_number(self, segment: str) -> int | None:
        """This reel's number in the segment's series: one more than the segment's reels stored so far.
        No script is ever deleted and the planner stores each before it builds the next, so no two
        share a number. None without a database."""

        if self.db is None:
            return None
        try:
            return int(self.db.count_scripts_by_hook_prefix(f"fmt:{segment}:")) + 1
        except Exception:  # the caption goes without it (the planner still keeps it distinct)
            LOG.warning("Series number for %s not read", segment, exc_info=True)
            return None

    def used_keys(self, segment: str) -> list[str]:
        """Material keys this segment used in the recent window, newest first."""

        prefix = f"fmt:{segment}:"
        return [hook_id[len(prefix):] for hook_id in self.recent_hook_ids if hook_id.startswith(prefix)]

    def used_within(self, segment: str, days: int) -> set[str]:
        """Material keys this segment used in the last ``days`` days. A key with no known
        date counts as used (the cautious reading)."""

        keys = set()
        for key in self.used_keys(segment):
            when = self.hook_dates.get(f"fmt:{segment}:{key}")
            if when is None or (self.run_date - when).days < days:
                keys.add(key)
        return keys

    def fresh_items(self, segment: str, items: list[dict], days: int | None = None) -> list[dict]:
        """Library items (each with a stable ``id``) this segment has not used in the recent
        window (or in the last ``days`` days), in a day-stable shuffled order. Empty when
        every item ran recently: the segment sits out rather than repeat itself."""

        used = self.used_within(segment, days) if days else set(self.used_keys(segment))
        fresh = [item for item in items if str(item.get("id", "")) and str(item["id"]) not in used]
        self.rng.shuffle(fresh)
        return fresh


_REGISTRY: dict[str, SegmentSpec] = {}
_LOADED = False


def register(spec: SegmentSpec) -> SegmentSpec:
    """Add a segment. Registering the same spec object again is a no-op; a different spec
    under a name already taken is an error (two modules claiming one segment)."""

    if not spec.name or ":" in spec.name:
        raise ValueError(f"segment name {spec.name!r} must be non-empty and contain no ':'")
    if spec.voice_mode not in {"tts", "none"}:
        raise ValueError(f"segment {spec.name}: unknown voice mode {spec.voice_mode!r}")
    if len(spec.series) > 18:
        raise ValueError(f"segment {spec.name}: series badge longer than 18 characters")
    existing = _REGISTRY.get(spec.name)
    if existing is not None and existing is not spec:
        raise ValueError(f"segment {spec.name} registered twice")
    _REGISTRY[spec.name] = spec
    return spec


def _discover() -> None:
    global _LOADED
    if _LOADED:
        return
    _LOADED = True
    for info in sorted(pkgutil.iter_modules(__path__), key=lambda module: module.name):
        if info.name.startswith("_"):
            continue
        try:
            importlib.import_module(f"{__name__}.{info.name}")
        except Exception:  # one broken segment must not stop planning
            LOG.exception("segment module %s failed to load; it is skipped", info.name)


def segments(*, include_bench: bool = True) -> list[SegmentSpec]:
    """Every registered segment, sorted by name; bench segments only when asked."""

    _discover()
    return sorted((spec for spec in _REGISTRY.values() if include_bench or spec.launch), key=lambda spec: spec.name)


def get(name: str) -> SegmentSpec | None:
    _discover()
    return _REGISTRY.get(name)
