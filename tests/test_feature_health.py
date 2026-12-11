"""A publishing feature verified missing 3 times in a row pauses for 7 days, then is tried again."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.config import Settings
from app.db import Database
from app.publishing.feature_health import disabled_until, feature_enabled, record_result

T0 = datetime(2026, 12, 9, 15, 0, tzinfo=timezone.utc)


def _db(tmp_path: Path) -> Database:
    settings = Settings(database_path=tmp_path / "db.sqlite", turso_database_url="", turso_auth_token="")
    db = Database(settings.database_path, settings=settings)
    db.init_db()
    return db


def test_three_verified_misses_pause_a_feature_for_seven_days(tmp_path: Path) -> None:
    db = _db(tmp_path)
    assert feature_enabled(db, "poll", T0)  # nothing recorded yet

    record_result(db, "poll", False, T0)
    record_result(db, "poll", False, T0 + timedelta(hours=3))
    assert feature_enabled(db, "poll", T0 + timedelta(hours=4))
    record_result(db, "poll", False, T0 + timedelta(hours=6))

    back = T0 + timedelta(hours=6, days=7)
    assert disabled_until(db, "poll", T0 + timedelta(hours=7)) == back
    assert not feature_enabled(db, "poll", back - timedelta(seconds=1))
    assert feature_enabled(db, "poll", back)
    assert feature_enabled(db, "comment_prompt", T0 + timedelta(hours=7))  # each feature on its own


def test_after_the_pause_one_miss_pauses_again_and_one_hit_resets(tmp_path: Path) -> None:
    db = _db(tmp_path)
    for hour in range(3):
        record_result(db, "ig_audio", False, T0 + timedelta(hours=hour))
    retry_day = T0 + timedelta(days=8)
    assert feature_enabled(db, "ig_audio", retry_day)

    record_result(db, "ig_audio", False, retry_day)  # still failing: straight back to a pause
    assert not feature_enabled(db, "ig_audio", retry_day + timedelta(days=6))
    assert feature_enabled(db, "ig_audio", retry_day + timedelta(days=7))

    record_result(db, "ig_audio", True, retry_day + timedelta(days=7))
    record_result(db, "ig_audio", False, retry_day + timedelta(days=7, hours=1))
    record_result(db, "ig_audio", False, retry_day + timedelta(days=7, hours=2))
    assert feature_enabled(db, "ig_audio", retry_day + timedelta(days=7, hours=3))  # 2 misses since the hit


def test_a_hit_in_between_resets_the_count_and_unknown_changes_nothing(tmp_path: Path) -> None:
    db = _db(tmp_path)
    record_result(db, "comment_prompt", False, T0)
    record_result(db, "comment_prompt", False, T0)
    record_result(db, "comment_prompt", None, T0)  # the check could not run
    record_result(db, "comment_prompt", True, T0)
    record_result(db, "comment_prompt", False, T0)
    record_result(db, "comment_prompt", None, T0)
    record_result(db, "comment_prompt", False, T0)
    assert feature_enabled(db, "comment_prompt", T0 + timedelta(minutes=1))

    with db.connect() as conn:
        row = conn.execute(
            "SELECT consecutive_misses, disabled_until, last_result FROM publish_feature_health WHERE feature = ?",
            ("comment_prompt",),
        ).fetchone()
    assert tuple(row) == (2, None, "miss")


def test_naive_times_are_treated_as_utc(tmp_path: Path) -> None:
    db = _db(tmp_path)
    naive = T0.replace(tzinfo=None)
    for _ in range(3):
        record_result(db, "poll", False, naive)
    assert not feature_enabled(db, "poll", T0 + timedelta(days=6))
    assert feature_enabled(db, "poll", naive + timedelta(days=7))
