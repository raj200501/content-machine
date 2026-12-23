"""Before a live post, the account's newest posts are checked (GROWTH_PLAN.md §13.1 #5).

A reel whose caption already went live in the last 48 hours (a run that posted it but whose
state was never saved) is recorded, not posted a second time. If the check fails, the reel is
posted as usual.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import requests

from app.publishing.addons import caption_for_addon, normalize_addon
from app.publishing.publish_queue import _live_time, caption_hash
from tests.test_publish_v2 import POLL, Reply, _job, _meta, _publish, _setup

RECENT = "2026-12-09T17:00:00+0000"  # two hours before the run (14:00 New York = 19:00 UTC)
OLD = "2026-12-07T18:00:00+0000"  # 49 hours before


def _job_row(db, script_id: int) -> tuple:
    with db.connect() as conn:
        return tuple(conn.execute(
            "SELECT status, instagram_media_id, metadata_json FROM publish_jobs WHERE script_id = ?", (script_id,)
        ).fetchone())


def _posts(db) -> list[tuple]:
    with db.connect() as conn:
        rows = conn.execute("SELECT instagram_media_id, published_at, script_id FROM published_posts ORDER BY id").fetchall()
    return [tuple(row) for row in rows]


def test_captions_compare_with_their_whitespace_normalized() -> None:
    assert caption_hash("cap  1\n\n#tag ") == caption_hash("cap 1 #tag") != caption_hash("cap 2 #tag")
    assert caption_hash("") == caption_hash("  \n") == "" and caption_hash(None) == ""
    for stamp in ("2026-12-09T17:00:00+0000", "2026-12-09T17:00:00Z", "2026-12-09T17:00:00+00:00",
                  "2026-12-09T12:00:00-0500"):
        assert _live_time(stamp).isoformat() in {"2026-12-09T17:00:00+00:00", "2026-12-09T12:00:00-05:00"}
        assert _live_time(stamp).timestamp() == _live_time("2026-12-09T17:00:00+0000").timestamp()
    assert _live_time("yesterday") is None and _live_time("") is None


def test_a_reel_already_live_is_recorded_and_not_posted_again(tmp_path: Path, monkeypatch) -> None:
    settings, db = _setup(tmp_path, monkeypatch)
    fake = _meta(monkeypatch, live_media=[{"id": "m9", "caption": "older post", "timestamp": RECENT},
                                          {"id": "m77", "caption": "cap  1\n", "timestamp": RECENT}])
    script_id = _job(db, tmp_path, 1, {"format": "chat"}, {"format": "chat"})

    stats = _publish(db, settings)

    assert stats["published"] == 0 and stats["already_live"] == 1 and stats["failed"] == 0
    assert fake.sent == [] and "123/media_publish" not in fake.paths  # no second post
    status, media_id, meta = _job_row(db, script_id)
    assert (status, media_id) == ("published", "m77")
    assert json.loads(meta)["duplicate_guard"] == {"media_id": "m77", "live_at": "2026-12-09T17:00:00+00:00"}
    # Recorded with the time it really went live, so the gap between posts still holds.
    assert _posts(db) == [("m77", "2026-12-09T17:00:00+00:00", script_id)]
    assert db.last_live_publish_at() == "2026-12-09T17:00:00+00:00"


def test_the_caption_with_the_add_on_question_counts_too(tmp_path: Path, monkeypatch) -> None:
    settings, db = _setup(tmp_path, monkeypatch)
    addon, _ = normalize_addon(POLL)
    fake = _meta(monkeypatch, live_media=[{"id": "m78", "caption": caption_for_addon("cap 1", addon), "timestamp": RECENT}])
    script_id = _job(db, tmp_path, 1, {"format": "chat", "addon": POLL}, {"format": "chat"})

    assert _publish(db, settings)["already_live"] == 1

    assert fake.sent == [] and _job_row(db, script_id)[:2] == ("published", "m78")


@pytest.mark.parametrize(
    "live_media",
    [
        requests.ConnectionError("reset"),
        Reply({"error": {"type": "OAuthException", "code": 2, "message": "Service temporarily unavailable"}}, 500),
        Reply({"unexpected": True}),
    ],
)
def test_a_check_that_fails_never_stops_the_post(tmp_path: Path, monkeypatch, live_media) -> None:
    settings, db = _setup(tmp_path, monkeypatch)
    fake = _meta(monkeypatch, live_media=live_media)
    script_id = _job(db, tmp_path, 1, {"format": "chat"}, {"format": "chat"})

    assert _publish(db, settings)["published"] == 1

    assert fake.media_reads == 1 and fake.paths[-1] == "123/media_publish"
    assert _job_row(db, script_id)[:2] == ("published", "m1")


def test_a_twin_older_than_48_hours_does_not_stop_the_post(tmp_path: Path, monkeypatch) -> None:
    settings, db = _setup(tmp_path, monkeypatch)
    _meta(monkeypatch, live_media=[{"id": "m77", "caption": "cap 1", "timestamp": OLD}])
    script_id = _job(db, tmp_path, 1, {"format": "chat"}, {"format": "chat"})

    assert _publish(db, settings)["published"] == 1
    assert _job_row(db, script_id)[:2] == ("published", "m1")


def test_a_twin_whose_time_cannot_be_read_counts_as_recent(tmp_path: Path, monkeypatch) -> None:
    settings, db = _setup(tmp_path, monkeypatch)
    fake = _meta(monkeypatch, live_media=[{"id": "m77", "caption": "cap 1"}])
    _job(db, tmp_path, 1, {"format": "chat"}, {"format": "chat"})

    assert _publish(db, settings)["already_live"] == 1 and fake.sent == []
    assert _posts(db)[0][0] == "m77"  # recorded now, its real time unknown


def test_a_twin_another_job_already_claims_blocks_this_one(tmp_path: Path, monkeypatch) -> None:
    settings, db = _setup(tmp_path, monkeypatch)
    fake = _meta(monkeypatch, live_media=[{"id": "m77", "caption": "cap 2", "timestamp": RECENT}])
    first = _job(db, tmp_path, 1, {"format": "chat"}, {"format": "chat"})
    db.insert_published_post(publish_job_id=first, script_id=first, instagram_media_id="m77", caption="cap 2",
                             hook="hook 1", script_hash="other", metadata={})
    with db.connect() as conn:
        conn.execute("UPDATE publish_jobs SET status = 'published' WHERE script_id = ?", (first,))
    second = _job(db, tmp_path, 2, {"format": "chat"}, {"format": "chat"})

    stats = _publish(db, settings)

    assert stats["blocked_duplicates"] == 1 and stats["published"] == 0 and fake.sent == []
    assert _job_row(db, second)[0] == "blocked_duplicate"
    assert [row[0] for row in _posts(db)] == ["m77"]


def test_the_newest_posts_are_read_once_per_run_and_never_in_a_dry_run(tmp_path: Path, monkeypatch) -> None:
    settings, db = _setup(tmp_path, monkeypatch)
    fake = _meta(monkeypatch, live_media=[{"id": "m70", "caption": "something else", "timestamp": RECENT}])
    _job(db, tmp_path, 1, {"format": "chat"}, {"format": "chat"})
    _job(db, tmp_path, 2, {"format": "chat"}, {"format": "chat"})

    assert _publish(db, settings, limit=2)["published"] == 2
    assert fake.media_reads == 1

    dry, dry_db = _setup(tmp_path / "dry", monkeypatch, dry_run=True)
    (tmp_path / "dry").mkdir(exist_ok=True)
    quiet = _meta(monkeypatch)
    _job(dry_db, tmp_path / "dry", 1, {"format": "chat"}, {"format": "chat"})
    _publish(dry_db, dry)
    assert quiet.media_reads == 0
