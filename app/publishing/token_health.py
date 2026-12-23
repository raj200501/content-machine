"""Daily check of how long the Instagram access keeps working.

A long-lived token can say "never expires" while Meta's *data access* for it
still runs out about 90 days after the owner last logged in to the app. When it
does, publishing stops. The automation reads both dates once a day; the health
check opens a GitHub issue (GitHub emails the owner) three weeks ahead.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone

from app.config import Settings
from app.publishing.instagram_meta import InstagramMetaPublisher, MetaAPIError

LOG = logging.getLogger(__name__)

WARN_DAYS = 21

# Hold mode (GROWTH_PLAN.md §13.1 #7). Meta's OAuthException code 190 is an access token
# that expired, was revoked or lost its session (subcodes 458 app removed, 459 checkpoint,
# 460 password changed, 463 expired, 464 unconfirmed user, 467 invalid token, 492 invalid
# session; any subcode under 190 holds), and code 102 a lost API session. Only these codes
# hold, matched exactly: every other error is handled where it happens, as before.
TOKEN_ERROR_CODES = frozenset({190, 102})
TOKEN_ERROR_SUBCODES = frozenset({458, 459, 460, 463, 464, 467, 492})  # under 190; listed for reference
HOLD_TABLE = """
CREATE TABLE IF NOT EXISTS token_hold (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    held_since TEXT NOT NULL,
    code INTEGER,
    subcode INTEGER,
    alerted_on TEXT NOT NULL DEFAULT '',
    checked_at TEXT NOT NULL DEFAULT ''
)
"""


def _date(timestamp: int) -> str:
    return datetime.fromtimestamp(timestamp, timezone.utc).date().isoformat()


def token_health(settings: Settings, now: datetime) -> dict:
    status = InstagramMetaPublisher(settings).token_status()
    if not status:
        return {}
    deadlines = {"token": status["expires_at"], "data access": status["data_access_expires_at"]}
    live = {kind: ts for kind, ts in deadlines.items() if ts}
    kind, soonest = min(live.items(), key=lambda item: item[1]) if live else ("", 0)
    current = now if now.tzinfo else now.replace(tzinfo=timezone.utc)
    days_left = int((datetime.fromtimestamp(soonest, timezone.utc) - current).total_seconds() // 86400) if soonest else None
    return {
        "valid": status["valid"],
        "expires": _date(status["expires_at"]) if status["expires_at"] else "never",
        "data_access_expires": _date(status["data_access_expires_at"]) if status["data_access_expires_at"] else "never",
        "deadline": _date(soonest) if soonest else "",
        "deadline_kind": kind,
        "days_left": days_left,
        "warn": (not status["valid"]) or (days_left is not None and days_left <= WARN_DAYS),
        "scopes": status["scopes"],
    }


# --- hold mode -----------------------------------------------------------------------
# While held, the automation renders and publishes nothing; ingestion, planning and
# reports go on. Every live tick re-checks the token with debug_token and lifts the hold
# by itself once Meta says the token is valid and its data access has not run out. The
# state database is public: the hold keeps codes and dates only, never a token.


def is_token_error(exc: BaseException) -> bool:
    """True for a Graph API error that means the access token itself no longer works."""

    if not isinstance(exc, MetaAPIError):
        return False
    try:
        return int(exc.code) in TOKEN_ERROR_CODES
    except (TypeError, ValueError):
        return False


def _hold_table_exists(conn) -> bool:
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'token_hold'").fetchone() is not None


def read_hold(db) -> dict | None:
    """The active hold, or None. Any problem reading it counts as no hold."""

    try:
        with db.connect() as conn:
            if not _hold_table_exists(conn):
                return None
            row = conn.execute(
                "SELECT held_since, code, subcode, alerted_on, checked_at FROM token_hold WHERE id = 1"
            ).fetchone()
    except Exception as exc:
        LOG.info("Token hold not read (%s)", type(exc).__name__)
        return None
    if row is None:
        return None
    since, code, subcode, alerted_on, checked_at = tuple(row)
    return {"held_since": since, "code": code, "subcode": subcode, "alerted_on": alerted_on or "",
            "checked_at": checked_at or ""}


def set_hold(db, exc: MetaAPIError, now: datetime) -> None:
    """Start the hold (or keep the one already on, with the latest code)."""

    with db.connect() as conn:
        conn.execute(HOLD_TABLE)
        conn.execute(
            "INSERT INTO token_hold(id, held_since, code, subcode) VALUES (1, ?, ?, ?) "
            "ON CONFLICT(id) DO UPDATE SET code = excluded.code, subcode = excluded.subcode",
            (now.astimezone(timezone.utc).isoformat(), exc.code, exc.subcode),
        )
    LOG.warning("Token hold on: Meta rejected the access token (code %s, subcode %s)", exc.code, exc.subcode)


def clear_hold(db) -> None:
    with db.connect() as conn:
        if _hold_table_exists(conn):
            conn.execute("DELETE FROM token_hold WHERE id = 1")
    LOG.warning("Token hold lifted: the access token works again")


def _local_day(settings: Settings, now: datetime) -> str:
    current = now if now.tzinfo else now.replace(tzinfo=timezone.utc)
    return current.astimezone(settings.tzinfo).date().isoformat()


def _note_check(db, settings: Settings, now: datetime, hold: dict) -> bool:
    """Record this run's check; True when today's one alert is still due (and mark it sent)."""

    today = _local_day(settings, now)
    alert = hold.get("alerted_on") != today
    with db.connect() as conn:
        conn.execute(
            "UPDATE token_hold SET checked_at = ?, alerted_on = ? WHERE id = 1",
            (now.astimezone(timezone.utc).isoformat(), today),
        )
    return alert


def token_usable(settings: Settings, now: datetime) -> tuple[bool | None, dict]:
    """(True, facts) when Meta's debug_token says the token is valid and its data access has
    not run out (or has no end); (False, facts) when it says otherwise; (None, facts) when
    the check itself could not run. Facts are dates and yes/no answers only."""

    publisher = InstagramMetaPublisher(settings)
    try:
        status = publisher.token_status()
    except Exception as exc:
        if not (settings.instagram_app_id and settings.instagram_app_secret):
            return None, {"check": type(exc).__name__}
        try:  # the app credentials may be what failed: let the token check itself
            status = publisher.token_status(self_check=True)
        except Exception as second:
            return None, {"check": type(second).__name__}
    if not status:
        return None, {"check": "no token"}
    data_access = int(status.get("data_access_expires_at") or 0)
    current = now if now.tzinfo else now.replace(tzinfo=timezone.utc)
    facts: dict = {
        "valid": bool(status.get("valid")),
        "data_access_expires": _date(data_access) if data_access else "never",
    }
    if data_access:
        facts["days_left"] = int((data_access - current.timestamp()) // 86400)
    return facts["valid"] and (not data_access or data_access > current.timestamp()), facts


def check_hold(db, settings: Settings, now: datetime) -> dict:
    """Each live run, before rendering: {} without a hold; {"cleared": True, ...} when the
    token works again (the hold is lifted); {"held": True, "alert": ..., ...} otherwise,
    with "alert" True at most once a local day."""

    hold = read_hold(db)
    if not hold:
        return {}
    usable, facts = token_usable(settings, now)
    if usable:
        clear_hold(db)
        return {"cleared": True, "held_since": hold["held_since"], **facts}
    alert = _note_check(db, settings, now, hold)
    return {"held": True, "since": hold["held_since"], "code": hold["code"], "subcode": hold["subcode"],
            "alert": alert, **facts}


def note_new_hold(db, settings: Settings, now: datetime) -> dict:
    """After a run's publish step started a hold: its summary, with today's alert if not sent yet."""

    hold = read_hold(db)
    if not hold:
        return {}
    alert = _note_check(db, settings, now, hold)
    return {"held": True, "since": hold["held_since"], "code": hold["code"], "subcode": hold["subcode"],
            "alert": alert, "new": True}
