"""Synthetic reels for the learning-loop tests. No production data."""

from __future__ import annotations

import itertools
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.config import Settings
from app.db import Database
from app.utils import json_dumps

NOW = datetime.now(timezone.utc)
_ids = itertools.count(1)


def new_db(tmp_path: Path) -> Database:
    db = Database(tmp_path / "db.sqlite")
    db.init_db()
    return db


def live_settings(tmp_path: Path, **overrides) -> Settings:
    values = dict(
        dry_run=False,
        instagram_access_token="token",
        instagram_ig_user_id="17841400000000000",
        public_media_base_url="https://media.example.com",
        output_dir=tmp_path / "output",
        assets_dir=tmp_path / "assets",
        database_path=tmp_path / "db.sqlite",
        turso_database_url="",
        turso_auth_token="",
    )
    values.update(overrides)
    return Settings(**values)


def add_reel(
    db: Database,
    media_id: str,
    *,
    fmt: str = "chat",
    hook_id: str = "",
    hook: str | None = None,
    category: str = "interview_prep",
    reach: float = 100,
    views: float | None = None,
    shares: float = 0,
    saved: float = 0,
    likes: float = 0,
    comments: float = 0,
    skip_rate: float | None = None,
    avg_watch_ms: float | None = None,
    duration: float | None = 30.0,
    age_days: float = 3,
    fetched_after_hours: float = 48,
    variant: dict | None = None,
    render_variant: dict | None = None,
    render_meta: dict | None = None,
    post_meta: dict | None = None,
    insights: bool = True,
) -> None:
    """A published reel with its script, render and (unless insights=False) latest insights.

    Missing views and watch time are stored as 0 and a missing skip rate as NULL,
    the way the collector stored them before Learning v2.
    """

    n = next(_ids)
    published = NOW - timedelta(days=age_days)
    fetched = min(published + timedelta(hours=fetched_after_hours), NOW)
    stamp = published.isoformat()
    script_meta = {"format": fmt, "hook_id": hook_id}
    if variant is not None:
        script_meta["variant"] = variant
    with db.connect() as conn:
        topic = conn.execute(
            "INSERT INTO content_topics(day, slot_index, scheduled_at, category, hook_style, title, angle, company,"
            " source_item_ids, metadata_json, created_at) VALUES (?, ?, ?, ?, '', '', '', '', '[]', '{}', ?)",
            (f"day-{n}", n, stamp, category, stamp),
        ).lastrowid
        script = conn.execute(
            "INSERT INTO scripts(topic_id, script_date, scheduled_at, hook, beats_json, cta, full_script, caption, hashtags,"
            " source_notes, compliance_notes, fact_status, evidence_json, metadata_json, status, created_at, updated_at)"
            " VALUES (?, ?, ?, ?, '[]', '', '', '', '', '', '', 'passed', '[]', ?, 'published', ?, ?)",
            (topic, stamp[:10], stamp, hook if hook is not None else f"Hook {media_id}", json_dumps(script_meta), stamp, stamp),
        ).lastrowid
        render = conn.execute(
            "INSERT INTO render_jobs(script_id, status, provider, duration_seconds, metadata_json, created_at, updated_at)"
            " VALUES (?, 'completed', 'test', ?, ?, ?, ?)",
            (script, duration, json_dumps({**({"variant": render_variant} if render_variant else {}), **(render_meta or {})}),
             stamp, stamp),
        ).lastrowid
        job = conn.execute(
            "INSERT INTO publish_jobs(script_id, render_job_id, scheduled_at, status, caption, metadata_json, created_at,"
            " updated_at) VALUES (?, ?, ?, 'published', '', '{}', ?, ?)",
            (script, render, stamp, stamp, stamp),
        ).lastrowid
        conn.execute(
            "INSERT INTO published_posts(publish_job_id, script_id, instagram_media_id, published_at, caption, hook,"
            " script_hash, metadata_json) VALUES (?, ?, ?, ?, '', '', ?, ?)",
            (job, script, media_id, stamp, f"hash-{n}", json_dumps({"format": fmt, **(post_meta or {})})),
        )
    if insights:
        db.upsert_post_insights(
            {
                "instagram_media_id": media_id,
                "script_id": script,
                "category": category,
                "fetched_at": fetched.isoformat(),
                "reach": reach,
                "views": views or 0,
                "saved": saved,
                "shares": shares,
                "likes": likes,
                "comments": comments,
                "avg_watch_ms": avg_watch_ms or 0,
                "skip_rate": skip_rate,
                "raw_json": "{}",
            }
        )


def add_format_history(db: Database) -> None:
    """Shaped like the account in December 2026 (synthetic numbers): hacks hold viewers
    best, redlines next, chats skip most; a carousel with a tiny reach has the best
    like rate of all and must not count."""

    shapes = {
        #          reach, skip, watch ms, shares, saved, likes
        "hack": (95, 74, 4200, 1, 2, 4),
        "redline": (85, 79, 3300, 0, 1, 3),
        "chat": (80, 86, 2500, 0, 0, 2),
    }
    for fmt, (reach, skip, watch, shares, saved, likes) in shapes.items():
        for i in range(8):
            wobble = (i % 3) - 1  # -1, 0, 1
            add_reel(
                db, f"{fmt}-{i}", fmt=fmt, hook_id=f"fmt:{fmt}:{i}", hook=f"{fmt} hook {i}",
                reach=reach + 10 * wobble, skip_rate=skip + 2 * wobble, avg_watch_ms=watch + 200 * wobble,
                shares=shares, saved=saved, likes=likes, duration=25, age_days=2 + i,
            )
    add_reel(db, "carousel-1", fmt="carousel", category="jobs_roundup", hook="Sunday roundup", reach=5, likes=2,
             age_days=4)
