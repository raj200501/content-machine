"""Daily check of how long the Instagram access keeps working.

A long-lived token can say "never expires" while Meta's *data access* for it
still runs out about 90 days after the owner last logged in to the app. When it
does, publishing stops. The automation reads both dates once a day; the health
check opens a GitHub issue (GitHub emails the owner) three weeks ahead.
"""

from __future__ import annotations

from datetime import datetime, timezone

from app.config import Settings
from app.publishing.instagram_meta import InstagramMetaPublisher

WARN_DAYS = 21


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
