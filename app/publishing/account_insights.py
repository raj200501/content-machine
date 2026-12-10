"""The account once a day: followers, and reach split by followers and non-followers.

Follower history used to live only in old REPORT.md commits, so growth could not
be measured. Once a day this reads (Graph API, IG User and IG User Insights):

  GET /{ig-user-id}?fields=followers_count,follows_count,media_count
  GET /{ig-user-id}/insights?metric=reach&period=day&metric_type=total_value&breakdown=follow_type
  GET /{ig-user-id}/insights?metric=views&period=day&metric_type=total_value

Without since/until Meta reports the last 24 hours, and its data can lag up to
48 hours. ``views`` is asked for separately because it does not take the
follow_type breakdown, and a request with an unsupported breakdown fails as a
whole. Each read stands alone: one that Meta refuses leaves the others in place.
Only counts are stored (table account_daily, one row per local date) and only
counts and error codes are reported, since the run logs are public.
"""

from __future__ import annotations

import logging
import time as clock
from datetime import datetime, timezone

from app.config import Settings
from app.db import Database
from app.publishing.instagram_meta import InstagramMetaPublisher
from app.utils import json_dumps, json_loads

LOG = logging.getLogger(__name__)

PROFILE_FIELDS = ("followers_count", "follows_count", "media_count")
REACH_PARAMS = {"metric": "reach", "period": "day", "metric_type": "total_value", "breakdown": "follow_type"}
VIEWS_PARAMS = {"metric": "views", "period": "day", "metric_type": "total_value"}
COLUMNS = ("followers_count", "follows_count", "media_count", "reach", "reach_follower", "reach_non_follower", "views")
BUDGET_SECONDS = 60.0


def _number(value) -> float | None:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def _profile(payload: dict) -> dict[str, float]:
    return {name: _number(payload.get(name)) for name in PROFILE_FIELDS if _number(payload.get(name)) is not None}


def _total(payload: dict, metric: str) -> dict[str, float]:
    """{metric: total, "metric:DIMENSION": value per breakdown value} from a total_value response."""

    for item in payload.get("data") or []:
        if not isinstance(item, dict) or item.get("name") != metric:
            continue
        out: dict[str, float] = {}
        total = item.get("total_value") or {}
        for breakdown in total.get("breakdowns") or []:
            for result in breakdown.get("results") or []:
                dimensions = result.get("dimension_values") or []
                if dimensions and _number(result.get("value")) is not None:
                    out[f"{metric}:{str(dimensions[0]).upper()}"] = _number(result["value"])
        if _number(total.get("value")) is not None:
            out[metric] = _number(total["value"])
        elif out:
            out[metric] = sum(out.values())
        else:
            points = item.get("values") or []
            if points and isinstance(points[-1], dict) and _number(points[-1].get("value")) is not None:
                out[metric] = _number(points[-1]["value"])
        return out
    return {}


def _error_code(exc: Exception) -> str:
    code = getattr(exc, "code", None)
    return f"code {code}" if code is not None else type(exc).__name__


def _save(db: Database, day: str, values: dict[str, float], errors: dict[str, str], fetched_at: datetime) -> None:
    columns = {
        "followers_count": values.get("followers_count"),
        "follows_count": values.get("follows_count"),
        "media_count": values.get("media_count"),
        "reach": values.get("reach"),
        "reach_follower": values.get("reach:FOLLOWER"),
        "reach_non_follower": values.get("reach:NON_FOLLOWER"),
        "views": values.get("views"),
    }
    with db.connect() as conn:
        old = conn.execute("SELECT raw_json FROM account_daily WHERE date = ?", (day,)).fetchone()
        raw = json_loads(old[0], default={}) if old else {}
        raw = raw if isinstance(raw, dict) else {}
        raw.update(values)
        raw["errors"] = errors
        # A second read on the same day only fills in or refreshes values; it never blanks one.
        conn.execute(
            f"""
            INSERT INTO account_daily(date, {', '.join(COLUMNS)}, raw_json, fetched_at)
            VALUES (?, {', '.join('?' for _ in COLUMNS)}, ?, ?)
            ON CONFLICT(date) DO UPDATE SET
                {', '.join(f'{name} = COALESCE(excluded.{name}, account_daily.{name})' for name in COLUMNS)},
                raw_json = excluded.raw_json, fetched_at = excluded.fetched_at
            """,
            (day, *(columns[name] for name in COLUMNS), json_dumps(raw), fetched_at.isoformat()),
        )


def collect_account_daily(
    db: Database, settings: Settings, current: datetime, budget_seconds: float = BUDGET_SECONDS
) -> dict:
    """Read and store today's account numbers. Returns counts and error codes only."""

    stats: dict = {"saved": 0, "values": 0}
    if settings.dry_run or not settings.instagram_access_token:
        stats["skipped"] = 1
        return stats
    publisher = InstagramMetaPublisher(settings)
    try:
        token, user_id = publisher.publish_credentials()
    except Exception as exc:
        stats["error"] = _error_code(exc)
        return stats
    reads = (
        ("profile", user_id, {"fields": ",".join(PROFILE_FIELDS)}, _profile),
        ("reach", f"{user_id}/insights", REACH_PARAMS, lambda payload: _total(payload, "reach")),
        ("views", f"{user_id}/insights", VIEWS_PARAMS, lambda payload: _total(payload, "views")),
    )
    deadline = clock.monotonic() + budget_seconds
    values: dict[str, float] = {}
    errors: dict[str, str] = {}
    for name, path, params, parse in reads:
        if clock.monotonic() > deadline:
            errors[name] = "time budget"
            continue
        try:
            found = parse(publisher._request("GET", path, params={**params, "access_token": token}))
        except Exception as exc:  # one refused metric must not cost the others
            errors[name] = _error_code(exc)
            continue
        if not found:
            errors[name] = "empty"  # Meta returns an empty set, not 0, when it has no data
        values.update(found)
    if errors:
        LOG.warning("Account insights incomplete: %s", ", ".join(f"{name} ({why})" for name, why in sorted(errors.items())))
    stats["values"] = len(values)
    if errors:
        stats["errors"] = errors
    if values:
        _save(db, current.date().isoformat(), values, errors, datetime.now(timezone.utc))
        stats["saved"] = 1
        if "followers_count" in values:
            stats["followers"] = int(values["followers_count"])
    return stats


def account_history(db: Database, since: str | None = None) -> list[dict]:
    """account_daily rows (oldest first), optionally from the date ``since`` (YYYY-MM-DD) on."""

    with db.connect() as conn:
        cursor = conn.execute(
            f"SELECT date, {', '.join(COLUMNS)} FROM account_daily WHERE date >= ? ORDER BY date",
            (since or "",),
        )
        return db._fetchall_dicts(cursor)
