"""Health of optional publishing features: native polls, comment prompts, Instagram
music, covers and the original-audio name.

After each post, publishing reads back whether a feature really attached (covers and
audio names cannot be read back: Meta taking them counts). A feature verified as
missing 3 times in a row is switched off for 7 days and then tried again; one
verified success resets its count. A check that could not run (unknown) changes
nothing. The table holds feature names, counts and dates only (the DB is public on
the state branch).
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from app.db import Database

LOG = logging.getLogger(__name__)

MISSES_TO_DISABLE = 3
DISABLE_DAYS = 7


def _ensure_table(db: Database) -> None:
    with db.connect() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS publish_feature_health (
                feature TEXT PRIMARY KEY,
                consecutive_misses INTEGER NOT NULL DEFAULT 0,
                disabled_until TEXT,
                last_result TEXT,
                updated_at TEXT NOT NULL
            )
            """
        )


def _utc(when: datetime | None) -> datetime:
    when = when or datetime.now(timezone.utc)
    return when.replace(tzinfo=timezone.utc) if when.tzinfo is None else when.astimezone(timezone.utc)


def _row(db: Database, feature: str) -> dict | None:
    _ensure_table(db)
    with db.connect() as conn:
        row = conn.execute(
            "SELECT consecutive_misses, disabled_until FROM publish_feature_health WHERE feature = ?", (feature,)
        ).fetchone()
    return {"misses": int(row[0] or 0), "disabled_until": row[1]} if row else None


def disabled_until(db: Database, feature: str, now: datetime | None = None) -> datetime | None:
    """When a switched-off feature comes back, or None while it is on."""

    row = _row(db, feature)
    if not row or not row["disabled_until"]:
        return None
    try:
        until = _utc(datetime.fromisoformat(row["disabled_until"]))
    except ValueError:
        return None
    return until if _utc(now) < until else None


def feature_enabled(db: Database, feature: str, now: datetime | None = None) -> bool:
    return disabled_until(db, feature, now) is None


def record_result(db: Database, feature: str, ok: bool | None, now: datetime | None = None) -> None:
    """Count a verified hit (True) or miss (False); None (not verifiable) is ignored."""

    if ok is None:
        return
    current = _utc(now)
    row = _row(db, feature) or {"misses": 0, "disabled_until": None}
    misses = 0 if ok else row["misses"] + 1
    until = row["disabled_until"] if not ok else None
    if not ok and misses >= MISSES_TO_DISABLE:
        until = (current + timedelta(days=DISABLE_DAYS)).isoformat()
        LOG.warning(
            "Publishing feature %s switched off for %d days after %d verified misses in a row",
            feature, DISABLE_DAYS, misses,
        )
    with db.connect() as conn:
        conn.execute(
            """
            INSERT INTO publish_feature_health(feature, consecutive_misses, disabled_until, last_result, updated_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(feature) DO UPDATE SET
                consecutive_misses=excluded.consecutive_misses,
                disabled_until=excluded.disabled_until,
                last_result=excluded.last_result,
                updated_at=excluded.updated_at
            """,
            (feature, misses, until, "ok" if ok else "miss", current.isoformat()),
        )
