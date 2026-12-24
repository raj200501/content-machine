"""Before a live post, the account's newest posts are checked (GROWTH_PLAN.md §13.1 #5).

A reel whose caption already went live in the last 48 hours (a run that posted it but whose
state was never saved) is recorded, not posted a second time. If the check fails, the reel is
posted as usual.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from pathlib import Path

import pytest
import requests

from app.publishing import publish_queue
from app.publishing.addons import caption_for_addon, normalize_addon
from app.publishing.instagram_meta import InstagramMetaPublisher
from app.publishing.publish_queue import _live_time, caption_hash
from tests.test_publish_v2 import POLL, Reply, _job, _meta, _now, _publish, _setup

RECENT = "2026-12-09T17:00:00+0000"  # two hours before the run (14:00 New York = 19:00 UTC)
NEAR = "2026-12-09T18:20:00+0000"  # 40 minutes before the run: inside the 100-minute gap between posts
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


def test_a_failed_reel_that_went_live_is_recorded_before_a_fresh_reel_takes_the_run(tmp_path: Path, monkeypatch) -> None:
    # Meta published reel 1 40 minutes ago but its reply was lost, so its job counted a failed
    # publish. Reels with fewer failures go first, but a failed one is checked against the account's
    # newest posts before a fresh reel takes the run: it is recorded with its real time, and since it
    # went live within the gap between posts it takes the run's one turn; the next run's spacing
    # counts from it.
    settings, db = _setup(tmp_path, monkeypatch)
    fake = _meta(monkeypatch, live_media=[{"id": "m77", "caption": "cap 1", "timestamp": NEAR}])
    failed = _job(db, tmp_path, 1, {"format": "chat"}, {"format": "chat"}, attempts=1, failures=1)
    fresh = _job(db, tmp_path, 2, {"format": "chat"}, {"format": "chat"})

    stats = _publish(db, settings, limit=1)

    assert stats["published"] == 0 and stats["already_live"] == 1 and stats["failed"] == 0
    assert "123/media_publish" not in fake.paths and fake.media_reads == 1
    assert _job_row(db, failed)[:2] == ("published", "m77")
    assert _job_row(db, fresh)[:2] == ("ready", None)
    assert _posts(db) == [("m77", "2026-12-09T18:20:00+00:00", failed)]
    assert db.last_live_publish_at() == "2026-12-09T18:20:00+00:00"


def test_a_failed_reel_that_went_live_before_the_gap_is_recorded_and_the_fresh_reel_still_posts(tmp_path: Path,
                                                                                                monkeypatch) -> None:
    # Live two hours ago: the gap since then is kept, so recording it doesn't cost the fresh reel the
    # run (whose file this runner just rendered).
    settings, db = _setup(tmp_path, monkeypatch)
    fake = _meta(monkeypatch, live_media=[{"id": "m77", "caption": "cap 1", "timestamp": RECENT}])
    failed = _job(db, tmp_path, 1, {"format": "chat"}, {"format": "chat"}, attempts=1, failures=1)
    fresh = _job(db, tmp_path, 2, {"format": "chat"}, {"format": "chat"})

    stats = _publish(db, settings, limit=1)

    assert stats["published"] == 1 and stats["already_live"] == 1 and fake.media_reads == 1
    assert _job_row(db, failed)[:2] == ("published", "m77") and _job_row(db, fresh)[0] == "published"
    assert [post[2] for post in _posts(db)] == [failed, fresh]


def test_a_failed_reel_whose_caption_another_job_already_posted_never_takes_the_run(tmp_path: Path, monkeypatch) -> None:
    # The twin is a recorded post of another job: the run's spacing check already counted it, so the
    # duplicate is blocked and the fresh reel posts.
    settings, db = _setup(tmp_path, monkeypatch)
    fake = _meta(monkeypatch, live_media=[{"id": "m77", "caption": "cap 2", "timestamp": NEAR}])
    first = _job(db, tmp_path, 1, {"format": "chat"}, {"format": "chat"})
    db.insert_published_post(publish_job_id=first, script_id=first, instagram_media_id="m77", caption="cap 2",
                             hook="hook 1", script_hash="other", metadata={}, published_at="2026-12-09T15:00:00+00:00")
    with db.connect() as conn:
        conn.execute("UPDATE publish_jobs SET status = 'published' WHERE script_id = ?", (first,))
    failed = _job(db, tmp_path, 2, {"format": "chat"}, {"format": "chat"}, attempts=1, failures=1)
    fresh = _job(db, tmp_path, 3, {"format": "chat"}, {"format": "chat"})

    stats = _publish(db, settings, limit=1)

    assert stats["published"] == 1 and stats["blocked_duplicates"] == 1 and "already_live" not in stats
    assert _job_row(db, failed)[0] == "blocked_duplicate" and _job_row(db, fresh)[0] == "published"


def test_with_room_for_two_the_fresh_reel_still_posts_after_the_live_one_is_recorded(tmp_path: Path, monkeypatch) -> None:
    settings, db = _setup(tmp_path, monkeypatch)
    fake = _meta(monkeypatch, live_media=[{"id": "m77", "caption": "cap 1", "timestamp": RECENT}])
    failed = _job(db, tmp_path, 1, {"format": "chat"}, {"format": "chat"}, attempts=1, failures=2)
    fresh = _job(db, tmp_path, 2, {"format": "chat"}, {"format": "chat"})

    stats = _publish(db, settings, limit=2)

    assert stats["published"] == 1 and stats["already_live"] == 1 and fake.media_reads == 1
    assert [_job_row(db, script_id)[0] for script_id in (failed, fresh)] == ["published", "published"]
    assert [post[2] for post in _posts(db)] == [failed, fresh]


def test_a_failed_reel_that_is_not_live_still_waits_behind_the_fresh_one(tmp_path: Path, monkeypatch) -> None:
    settings, db = _setup(tmp_path, monkeypatch)
    fake = _meta(monkeypatch, live_media=[{"id": "m70", "caption": "something else", "timestamp": RECENT}])
    failed = _job(db, tmp_path, 1, {"format": "chat"}, {"format": "chat"}, attempts=1, failures=1)
    fresh = _job(db, tmp_path, 2, {"format": "chat"}, {"format": "chat"})

    stats = _publish(db, settings, limit=1)

    assert stats["published"] == 1 and "already_live" not in stats and fake.media_reads == 1
    assert _job_row(db, failed)[0] == "ready" and _job_row(db, fresh)[0] == "published"


@pytest.mark.parametrize("fmt", ["chat", "carousel"])
def test_a_direct_run_records_a_failed_post_that_went_live_whatever_its_format(tmp_path: Path, monkeypatch, fmt) -> None:
    # Recording a live post sends nothing to Meta, so a direct-upload run (which leaves carousels
    # for a run with a public URL) records a live carousel too, instead of posting past it.
    settings, db = _setup(tmp_path, monkeypatch, url_mode=False)
    fake = _meta(monkeypatch, live_media=[{"id": "m77", "caption": "cap 1", "timestamp": NEAR}])
    render_meta = {"format": "carousel", "slides": []} if fmt == "carousel" else {"format": "chat"}
    failed = _job(db, tmp_path, 1, {"format": fmt}, render_meta, attempts=1, failures=1)
    fresh = _job(db, tmp_path, 2, {"format": "chat"}, {"format": "chat"})

    stats = _publish(db, settings, limit=1)

    assert stats["published"] == 0 and stats["already_live"] == 1 and fake.uploads == []
    assert _job_row(db, failed)[:2] == ("published", "m77") and _job_row(db, fresh)[0] == "ready"


def test_a_check_that_fails_lets_the_fresh_reel_post(tmp_path: Path, monkeypatch) -> None:
    settings, db = _setup(tmp_path, monkeypatch)
    fake = _meta(monkeypatch, live_media=requests.ConnectionError("no route"))
    failed = _job(db, tmp_path, 1, {"format": "chat"}, {"format": "chat"}, attempts=1, failures=1)
    fresh = _job(db, tmp_path, 2, {"format": "chat"}, {"format": "chat"})

    stats = _publish(db, settings, limit=1)

    assert stats["published"] == 1 and fake.media_reads == 1
    assert _job_row(db, failed)[0] == "ready" and _job_row(db, fresh)[0] == "published"


def _goes_live_then_errors(monkeypatch, fake) -> list[str]:
    """publish_reel stand-in: Meta publishes the reel, then the reply is lost (the request errors)."""

    tried: list[str] = []

    def publish_reel(self, render_path, caption, slug, **kwargs):
        tried.append(caption)
        fake.live_media.insert(0, {"id": f"m-{caption}", "caption": caption, "timestamp": "2026-12-09T19:00:00+0000"})
        raise requests.ConnectionError("connection reset while reading the publish reply")

    monkeypatch.setattr("app.publishing.instagram_meta.InstagramMetaPublisher.publish_reel", publish_reel)
    return tried


def test_a_reels_last_try_that_went_live_is_recorded_not_failed(tmp_path: Path, monkeypatch) -> None:
    # No later run checks a failed reel, so on its last try the newest posts are read again.
    settings, db = _setup(tmp_path, monkeypatch)
    fake = _meta(monkeypatch, live_media=[])
    last = _job(db, tmp_path, 1, {"format": "chat"}, {"format": "chat"}, attempts=4, failures=4)
    tried = _goes_live_then_errors(monkeypatch, fake)

    stats = _publish(db, settings, limit=1)

    assert tried == ["cap 1"] and fake.media_reads == 2
    assert stats["failed"] == 0 and stats["already_live"] == 1
    assert _job_row(db, last)[:2] == ("published", "m-cap 1")
    assert _posts(db) == [("m-cap 1", "2026-12-09T19:00:00+00:00", last)]


def test_a_reels_last_try_that_failed_is_failed_after_one_more_read(tmp_path: Path, monkeypatch) -> None:
    settings, db = _setup(tmp_path, monkeypatch)
    fake = _meta(monkeypatch, live_media=[{"id": "m70", "caption": "something else", "timestamp": RECENT}])
    last = _job(db, tmp_path, 1, {"format": "chat"}, {"format": "chat"}, attempts=4, failures=4)
    monkeypatch.setattr("app.publishing.instagram_meta.InstagramMetaPublisher.publish_reel",
                        lambda self, *args, **kwargs: (_ for _ in ()).throw(RuntimeError("Meta refused the container")))

    stats = _publish(db, settings, limit=1)

    assert stats["failed"] == 1 and fake.media_reads == 2
    assert _job_row(db, last)[0] == "failed" and _posts(db) == []


def test_a_failed_try_that_went_live_is_recorded_in_the_same_run(tmp_path: Path, monkeypatch) -> None:
    # Recorded right away, so a reel that goes stale before the next run doesn't leave it unrecorded.
    settings, db = _setup(tmp_path, monkeypatch)
    fake = _meta(monkeypatch, live_media=[])
    job = _job(db, tmp_path, 1, {"format": "chat"}, {"format": "chat"}, attempts=1, failures=1)
    _goes_live_then_errors(monkeypatch, fake)

    stats = _publish(db, settings, limit=1)

    assert stats["failed"] == 0 and stats["already_live"] == 1 and fake.media_reads == 2
    assert _job_row(db, job)[:2] == ("published", "m-cap 1")
    assert _posts(db) == [("m-cap 1", "2026-12-09T19:00:00+00:00", job)]


def test_a_failed_try_that_isnt_live_stays_due_after_one_more_read(tmp_path: Path, monkeypatch) -> None:
    settings, db = _setup(tmp_path, monkeypatch)
    fake = _meta(monkeypatch, live_media=[])
    job = _job(db, tmp_path, 1, {"format": "chat"}, {"format": "chat"})
    monkeypatch.setattr("app.publishing.instagram_meta.InstagramMetaPublisher.publish_reel",
                        lambda self, *args, **kwargs: (_ for _ in ()).throw(RuntimeError("Meta refused the container")))

    stats = _publish(db, settings, limit=1)

    assert stats["failed"] == 1 and fake.media_reads == 2 and _job_row(db, job)[0] == "ready"


def test_a_check_after_a_failed_try_that_fails_still_records_the_failure(tmp_path: Path, monkeypatch) -> None:
    settings, db = _setup(tmp_path, monkeypatch)
    _meta(monkeypatch, live_media=[])
    job = _job(db, tmp_path, 1, {"format": "chat"}, {"format": "chat"})
    monkeypatch.setattr("app.publishing.instagram_meta.InstagramMetaPublisher.publish_reel",
                        lambda self, *args, **kwargs: (_ for _ in ()).throw(RuntimeError("Meta refused the container")))

    def broken_check(self, captions, now):
        raise OSError("disk read failed")

    monkeypatch.setattr("app.publishing.publish_queue.LiveTwins.find", broken_check)

    stats = _publish(db, settings, limit=1)

    assert stats["failed"] == 1 and stats["errors"] == ["Meta refused the container"]
    with db.connect() as conn:
        row = conn.execute("SELECT status, last_error FROM publish_jobs WHERE script_id = ?", (job,)).fetchone()
    assert tuple(row) == ("ready", "Meta refused the container")


# --- a try that went live while the newest posts couldn't be read --------------------------------

WINDOW_END = "2026-12-11T19:00:00+00:00"  # two days after the run


def _goes_live_once_unseen(monkeypatch, fake) -> list[dict]:
    """publish_reel stand-in, once: Meta publishes the reel, its reply is lost and the newest posts
    can't be read. Later calls publish as usual."""

    posted: list[dict] = []
    original = InstagramMetaPublisher.publish_reel

    def publish_reel(self, render_path, caption, slug, **kwargs):
        if posted:
            return original(self, render_path, caption, slug, **kwargs)
        posted.append({"id": f"m-{caption}", "caption": caption, "timestamp": "2026-12-09T19:00:00+0000"})
        fake.live_media = requests.Timeout("the newest posts can't be read")
        raise requests.ConnectionError("connection reset while reading the publish reply")

    monkeypatch.setattr("app.publishing.instagram_meta.InstagramMetaPublisher.publish_reel", publish_reel)
    return posted


def _end(db, script_id: int, status: str, meta: dict) -> None:
    with db.connect() as conn:
        conn.execute("UPDATE publish_jobs SET status = ?, metadata_json = ? WHERE script_id = ?",
                     (status, json.dumps(meta), script_id))


def test_a_last_try_that_went_live_unseen_is_recorded_by_a_later_run(tmp_path: Path, monkeypatch) -> None:
    # Failed for good, so never tried again, but checked against the newest posts for two days.
    settings, db = _setup(tmp_path, monkeypatch)
    fake = _meta(monkeypatch, live_media=[])
    last = _job(db, tmp_path, 1, {"format": "chat"}, {"format": "chat"}, attempts=4, failures=4)
    posted = _goes_live_once_unseen(monkeypatch, fake)

    stats = _publish(db, settings, limit=1)

    assert stats["failed"] == 1 and _posts(db) == []
    status, _media, meta = _job_row(db, last)
    assert status == "failed" and json.loads(meta) == {"publish_failures": 5, "live_check_until": WINDOW_END}

    # 15 minutes later the posts can be read: the post is recorded with its real time, and since it
    # went live within the gap between posts, the fresh reel waits for the next run.
    fake.live_media = posted
    fresh = _job(db, tmp_path, 2, {"format": "chat"}, {"format": "chat"})
    stats = _publish(db, settings, limit=1, later=timedelta(minutes=15))

    assert stats["published"] == 0 and stats["already_live"] == 1 and stats["failed"] == 0
    assert _job_row(db, last)[:2] == ("published", "m-cap 1") and _job_row(db, fresh)[0] == "ready"
    assert _posts(db) == [("m-cap 1", "2026-12-09T19:00:00+00:00", last)]


def test_a_reel_gone_stale_after_a_try_that_went_live_unseen_is_recorded_by_a_later_run(tmp_path: Path,
                                                                                       monkeypatch) -> None:
    settings, db = _setup(tmp_path, monkeypatch)
    fake = _meta(monkeypatch, live_media=[])
    job = _job(db, tmp_path, 1, {"format": "chat"}, {"format": "chat"}, attempts=1, failures=1)
    posted = _goes_live_once_unseen(monkeypatch, fake)
    _publish(db, settings, limit=1)
    assert _job_row(db, job)[0] == "ready"
    with db.connect() as conn:  # what expire_stale does to a ready reel 12 hours past its slot
        conn.execute("UPDATE publish_jobs SET status = 'expired' WHERE script_id = ?", (job,))

    # Three hours later (outside the gap): the post is recorded and the fresh reel still posts.
    fake.live_media = posted
    fresh = _job(db, tmp_path, 2, {"format": "chat"}, {"format": "chat"})
    stats = _publish(db, settings, limit=1, later=timedelta(hours=3))

    assert stats["already_live"] == 1 and stats["published"] == 1
    assert _job_row(db, job)[:2] == ("published", "m-cap 1") and _job_row(db, fresh)[0] == "published"
    assert [post[2] for post in _posts(db)] == [job, fresh]


def test_an_ended_reel_in_its_window_is_never_posted(tmp_path: Path, monkeypatch) -> None:
    settings, db = _setup(tmp_path, monkeypatch)
    fake = _meta(monkeypatch, live_media=[])
    ended = _job(db, tmp_path, 1, {"format": "chat"}, {"format": "chat"})
    _end(db, ended, "failed", {"publish_failures": 5, "live_check_until": WINDOW_END})
    fresh = _job(db, tmp_path, 2, {"format": "chat"}, {"format": "chat"})

    stats = _publish(db, settings, limit=5)

    assert stats["published"] == 1 and [sent["caption"] for sent in fake.sent] == ["cap 2"]
    assert _job_row(db, ended)[0] == "failed" and _job_row(db, fresh)[0] == "published"
    assert fake.media_reads == 1


@pytest.mark.parametrize("meta", [
    {"publish_failures": 5, "live_check_until": "2026-12-09T18:59:00+00:00"},  # the window ended
    {"publish_failures": 5},  # failed before the window existed
    {"ai_label_refusals": 3},  # Meta refused the container: never live
    {"publish_failures": 5, "live_check_until": "soon"},
])
def test_an_ended_reel_is_checked_only_in_its_window(tmp_path: Path, monkeypatch, meta) -> None:
    settings, db = _setup(tmp_path, monkeypatch)
    fake = _meta(monkeypatch, live_media=[{"id": "m77", "caption": "cap 1", "timestamp": NEAR}])
    ended = _job(db, tmp_path, 1, {"format": "chat"}, {"format": "chat"})
    _end(db, ended, "failed", meta)

    stats = _publish(db, settings, limit=1)

    assert _job_row(db, ended)[0] == "failed" and _posts(db) == [] and "already_live" not in stats
    assert fake.media_reads == 0  # nothing due and nothing to check: the posts aren't read


def _wait(db, script_id: int, status: str, meta: dict) -> None:
    """A reel that isn't due, after a try that may have gone live: requeued for a file missing on a
    fresh runner ('planned', no render), skipped after a rejected re-render, or not due until 15:30
    (a manual run tried it early)."""

    _end(db, script_id, status, meta)
    with db.connect() as conn:
        if status == "planned":
            conn.execute("UPDATE publish_jobs SET render_job_id = NULL WHERE script_id = ?", (script_id,))
        if status == "ready":
            conn.execute("UPDATE publish_jobs SET scheduled_at = '2026-12-09T15:30:00' WHERE script_id = ?", (script_id,))
        if status == "publishing":  # tried again at 18:19 by a run that died
            conn.execute("UPDATE publish_jobs SET updated_at = '2026-12-09T18:19:00+00:00' WHERE script_id = ?", (script_id,))


@pytest.mark.parametrize("status", ["expired", "failed", "ready", "planned", "skipped", "publishing"])
def test_a_reel_that_isnt_due_whose_caption_is_on_a_recorded_post_is_left_as_it_is(tmp_path: Path, monkeypatch,
                                                                                   status) -> None:
    # Never blocked as a duplicate either: 'ready' here is a reel not due yet that a manual run tried early.
    settings, db = _setup(tmp_path, monkeypatch)
    _meta(monkeypatch, live_media=[{"id": "m77", "caption": "cap 1", "timestamp": NEAR}])
    other = _job(db, tmp_path, 2, {"format": "chat"}, {"format": "chat"})
    db.insert_published_post(publish_job_id=other, script_id=other, instagram_media_id="m77", caption="cap 1",
                             hook="hook 2", script_hash="other", metadata={})
    with db.connect() as conn:
        conn.execute("UPDATE publish_jobs SET status = 'published' WHERE script_id = ?", (other,))
    ended = _job(db, tmp_path, 1, {"format": "chat"}, {"format": "chat"})
    _wait(db, ended, status, {"publish_failures": 1, "live_check_until": WINDOW_END})

    stats = _publish(db, settings, limit=1)

    assert _job_row(db, ended)[0] == status and stats["blocked_duplicates"] == 0
    assert "already_live" not in stats and [post[0] for post in _posts(db)] == ["m77"]



# --- reels that aren't due: requeued, skipped, not due yet, or left 'publishing' ------------------

@pytest.mark.parametrize("status", ["planned", "skipped", "ready"])
def test_a_reel_that_isnt_due_is_recorded_in_its_window_and_never_posted(tmp_path: Path, monkeypatch, status) -> None:
    # Its last try went live unseen. A requeued reel is never rendered again once its day is over, so
    # this check is the only one it gets. The post went live within the gap: the due reel waits.
    settings, db = _setup(tmp_path, monkeypatch)
    fake = _meta(monkeypatch, live_media=[{"id": "m77", "caption": "cap 1", "timestamp": NEAR}])
    waiting = _job(db, tmp_path, 1, {"format": "chat"}, {"format": "chat"})
    _wait(db, waiting, status, {"publish_failures": 1, "live_check_until": WINDOW_END})
    due = _job(db, tmp_path, 2, {"format": "chat"}, {"format": "chat"})

    stats = _publish(db, settings, limit=1)

    assert stats["already_live"] == 1 and stats["published"] == 0 and fake.sent == []
    assert _job_row(db, waiting)[:2] == ("published", "m77") and _job_row(db, due)[0] == "ready"
    assert _posts(db) == [("m77", "2026-12-09T18:20:00+00:00", waiting)]


@pytest.mark.parametrize("status", ["planned", "skipped", "ready"])
def test_a_reel_that_isnt_due_and_isnt_live_is_left_as_it_is(tmp_path: Path, monkeypatch, status) -> None:
    settings, db = _setup(tmp_path, monkeypatch)
    fake = _meta(monkeypatch, live_media=[{"id": "m78", "caption": "something else", "timestamp": NEAR}])
    waiting = _job(db, tmp_path, 1, {"format": "chat"}, {"format": "chat"})
    _wait(db, waiting, status, {"publish_failures": 1, "live_check_until": WINDOW_END})
    due = _job(db, tmp_path, 2, {"format": "chat"}, {"format": "chat"})

    stats = _publish(db, settings, limit=1)

    assert stats["published"] == 1 and [sent["caption"] for sent in fake.sent] == ["cap 2"]
    assert _job_row(db, waiting)[0] == status and _job_row(db, due)[0] == "published"
    assert fake.media_reads == 1  # one read for the run, shared by the check and the due reel



@pytest.mark.parametrize("status", ["published", "blocked_duplicate"])
def test_a_settled_reel_is_never_checked(tmp_path: Path, monkeypatch, status) -> None:
    # Published (its post is recorded) or blocked as a duplicate, with a window from an earlier failed
    # try: nothing to check, so with nothing due the newest posts aren't read.
    settings, db = _setup(tmp_path, monkeypatch)
    fake = _meta(monkeypatch, live_media=[{"id": "m77", "caption": "cap 1", "timestamp": NEAR}])
    done = _job(db, tmp_path, 1, {"format": "chat"}, {"format": "chat"})
    _end(db, done, status, {"publish_failures": 1, "live_check_until": WINDOW_END})

    stats = _publish(db, settings, limit=1)

    assert fake.media_reads == 0 and _job_row(db, done)[0] == status and "already_live" not in stats


@pytest.mark.parametrize("status, changed", [
    ("expired", "2026-12-09T13:00:00+00:00"),  # going stale leaves updated_at at its last try
    ("planned", "2026-12-09T18:30:00+00:00"),  # requeued after the post went live: a change, not a try
    ("skipped", "2026-12-09T18:30:00+00:00"),
])
def test_a_reel_that_isnt_due_never_claims_a_post_that_went_live_after_its_last_try(tmp_path: Path, monkeypatch,
                                                                                   status, changed) -> None:
    # Two reels that aren't due share a caption. Reel 1's last try was at 18:15 and went live at 18:20
    # unseen. Reel 2's was at 13:00, so the 18:20 post can't be its own, whatever changed it since.
    # Reel 2 is checked first (the newest job), and leaves the post to reel 1.
    settings, db = _setup(tmp_path, monkeypatch)
    _meta(monkeypatch, live_media=[{"id": "m-1", "caption": "cap 1", "timestamp": NEAR}])
    owner = _job(db, tmp_path, 1, {"format": "chat"}, {"format": "chat"})
    _end(db, owner, "failed", {"publish_failures": 5, "live_check_until": "2026-12-11T18:15:00+00:00"})
    other = _job(db, tmp_path, 2, {"format": "chat"}, {"format": "chat"})
    _wait(db, other, status, {"publish_failures": 1, "live_check_until": "2026-12-11T13:00:00+00:00"})
    with db.connect() as conn:
        conn.execute("UPDATE publish_jobs SET caption = 'cap 1', updated_at = ? WHERE script_id = ?", (changed, other))

    stats = _publish(db, settings, limit=1)

    assert _job_row(db, other)[:2] == (status, None) and _job_row(db, owner)[:2] == ("published", "m-1")
    assert stats["already_live"] == 1


def test_a_reel_that_isnt_due_claims_its_own_post_from_before_its_last_try(tmp_path: Path, monkeypatch) -> None:
    # Its first try at 17:45 went live unseen; the one at 18:20 failed (the read failed too): the 17:45
    # post is its own.
    settings, db = _setup(tmp_path, monkeypatch)
    _meta(monkeypatch, live_media=[{"id": "m-1", "caption": "cap 1", "timestamp": "2026-12-09T17:45:00+0000"}])
    stale = _job(db, tmp_path, 1, {"format": "chat"}, {"format": "chat"})
    _end(db, stale, "expired", {"publish_failures": 2, "live_check_until": "2026-12-11T18:20:00+00:00"})

    stats = _publish(db, settings, limit=1)

    assert stats["already_live"] == 1 and _job_row(db, stale)[:2] == ("published", "m-1")
    assert _posts(db) == [("m-1", "2026-12-09T17:45:00+00:00", stale)]


def test_a_post_whose_time_cant_be_read_counts_as_the_reels_own(tmp_path: Path, monkeypatch) -> None:
    # As everywhere in the duplicate check, a post whose time can't be read counts as recent.
    settings, db = _setup(tmp_path, monkeypatch)
    _meta(monkeypatch, live_media=[{"id": "m-1", "caption": "cap 1", "timestamp": "soon"}])
    stale = _job(db, tmp_path, 1, {"format": "chat"}, {"format": "chat"})
    _end(db, stale, "expired", {"publish_failures": 1, "live_check_until": WINDOW_END})

    stats = _publish(db, settings, limit=1)

    assert stats["already_live"] == 1 and _job_row(db, stale)[:2] == ("published", "m-1")

@pytest.mark.parametrize("started, checked, its_own", [
    ("2026-12-09T18:19:00+00:00", True, True),  # 41 minutes before the run, a minute before the post
    ("2026-12-09T16:00:00+00:00", True, False),  # the 18:20 post went live too long after this try
    ("2026-12-07T19:01:00+00:00", True, False),  # 47 hours 59 minutes before: still checked
    ("2026-12-07T19:00:00+00:00", False, False),  # exactly 48 hours before: its window ended
])
def test_a_reel_left_publishing_by_a_run_that_died_is_checked_for_two_days(tmp_path: Path, monkeypatch, started,
                                                                          checked, its_own) -> None:
    # The run died between "publishing" and the outcome (no failure was caught, so no window was
    # written): the post may be live. It is recorded if so, and never tried again either way.
    settings, db = _setup(tmp_path, monkeypatch)
    fake = _meta(monkeypatch, live_media=[{"id": "m77", "caption": "cap 1", "timestamp": NEAR}])
    stuck = _job(db, tmp_path, 1, {"format": "chat"}, {"format": "chat"})
    with db.connect() as conn:
        conn.execute("UPDATE publish_jobs SET status = 'publishing', attempts = 1, updated_at = ? WHERE script_id = ?",
                     (started, stuck))

    stats = _publish(db, settings, limit=1)

    if its_own:
        assert stats["already_live"] == 1 and _job_row(db, stuck)[:2] == ("published", "m77")
    else:
        assert "already_live" not in stats and _job_row(db, stuck)[0] == "publishing"
    assert fake.media_reads == (1 if checked else 0)
    assert fake.sent == []


def test_a_reel_left_publishing_counts_from_that_try_not_an_older_window(tmp_path: Path, monkeypatch) -> None:
    settings, db = _setup(tmp_path, monkeypatch)
    _meta(monkeypatch, live_media=[{"id": "m77", "caption": "cap 1", "timestamp": NEAR}])
    stuck = _job(db, tmp_path, 1, {"format": "chat"}, {"format": "chat"})
    with db.connect() as conn:  # failed at 13:00, then tried again at 18:19 by a run that died
        conn.execute("UPDATE publish_jobs SET status = 'publishing', attempts = 2, updated_at = ?, metadata_json = ?"
                     " WHERE script_id = ?", ("2026-12-09T18:19:00+00:00",
                                              json.dumps({"publish_failures": 1, "live_check_until": "2026-12-11T13:00:00+00:00"}),
                                              stuck))

    stats = _publish(db, settings, limit=1)

    assert stats["already_live"] == 1 and _job_row(db, stuck)[:2] == ("published", "m77")


def test_a_reel_left_publishing_is_checked_after_an_older_window_ended(tmp_path: Path, monkeypatch) -> None:
    settings, db = _setup(tmp_path, monkeypatch)
    _meta(monkeypatch, live_media=[{"id": "m77", "caption": "cap 1", "timestamp": NEAR}])
    stuck = _job(db, tmp_path, 1, {"format": "chat"}, {"format": "chat"})
    with db.connect() as conn:  # failed two days ago (window over at 10:00), tried again at 18:19 by a run that died
        conn.execute("UPDATE publish_jobs SET status = 'publishing', attempts = 2, updated_at = ?, metadata_json = ?"
                     " WHERE script_id = ?", ("2026-12-09T18:19:00+00:00",
                                              json.dumps({"publish_failures": 1, "live_check_until": "2026-12-09T10:00:00+00:00"}),
                                              stuck))

    stats = _publish(db, settings, limit=1)

    assert stats["already_live"] == 1 and _job_row(db, stuck)[:2] == ("published", "m77")


def test_a_reel_that_isnt_due_claims_its_own_post_that_went_out_with_its_poll_question(tmp_path: Path,
                                                                                       monkeypatch) -> None:
    settings, db = _setup(tmp_path, monkeypatch)
    addon, _ = normalize_addon(POLL)
    _meta(monkeypatch, live_media=[{"id": "m78", "caption": caption_for_addon("cap 1", addon), "timestamp": NEAR}])
    ended = _job(db, tmp_path, 1, {"format": "chat", "addon": POLL}, {"format": "chat"})
    _end(db, ended, "failed", {"publish_failures": 5, "live_check_until": "2026-12-11T18:15:00+00:00"})

    stats = _publish(db, settings, limit=1)

    assert stats["already_live"] == 1 and _job_row(db, ended)[:2] == ("published", "m78")


def test_the_job_time_limit_leaves_room_inside_the_hour_after_a_try() -> None:
    # A window is stamped from the run's start, and a try's post goes live before the job ends.
    text = (Path(__file__).resolve().parents[1] / ".github" / "workflows" / "automation.yml").read_text()
    limits = [int(value) for value in re.findall(r"^    timeout-minutes: (\d+)", text, re.MULTILINE)]
    assert limits and 2 * max(limits) <= publish_queue.LIVE_AFTER_TRY.total_seconds() / 60


def test_a_window_lasts_exactly_two_days_and_covers_a_post_up_to_an_hour_after_its_try() -> None:
    run = datetime(2027, 3, 13, 12, 0, tzinfo=ZoneInfo("America/New_York"))  # the clocks go forward that night
    until = publish_queue._check_until(run)
    assert until == "2027-03-15T17:00:00+00:00"
    job = {"status": "failed", "metadata_json": json.dumps({"live_check_until": until})}

    def live(minutes: int) -> dict:
        return {"timestamp": (run + timedelta(minutes=minutes)).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S+0000")}

    assert all(publish_queue._could_be_its_post(job, live(minutes)) for minutes in (-600, 0, 30, 60))
    assert not publish_queue._could_be_its_post(job, live(61))


def test_due_reels_with_failures_are_checked_before_reels_that_arent_due(tmp_path: Path, monkeypatch) -> None:
    # Both went live within the gap: the due reel is recorded and takes the run's turn first. The
    # check stops there (the reel that isn't due is recorded by the next run).
    settings, db = _setup(tmp_path, monkeypatch)
    _meta(monkeypatch, live_media=[{"id": "m-1", "caption": "cap 1", "timestamp": NEAR},
                                   {"id": "m-2", "caption": "cap 2", "timestamp": NEAR}])
    due = _job(db, tmp_path, 1, {"format": "chat"}, {"format": "chat"}, failures=1)
    _end(db, due, "ready", {"publish_failures": 1, "live_check_until": "2026-12-11T17:02:00+00:00"})
    ended = _job(db, tmp_path, 2, {"format": "chat"}, {"format": "chat"})
    _end(db, ended, "expired", {"publish_failures": 1, "live_check_until": WINDOW_END})

    stats = _publish(db, settings, limit=1)

    assert stats["already_live"] == 1 and _job_row(db, due)[:2] == ("published", "m-1")
    assert _job_row(db, ended)[0] == "expired"


def test_every_reel_in_its_window_is_checked_on_a_busy_account(tmp_path: Path, monkeypatch) -> None:
    # More reels in their windows than a quiet day has (none went live within the gap).
    settings, db = _setup(tmp_path, monkeypatch)
    _meta(monkeypatch, live_media=[{"id": f"m{slot}", "caption": f"cap {slot}", "timestamp": RECENT} for slot in range(8)])
    ended = [_job(db, tmp_path, slot, {"format": "chat"}, {"format": "chat"}) for slot in range(8)]
    for job in ended:
        _end(db, job, "expired", {"publish_failures": 1, "live_check_until": "2026-12-11T17:00:00+00:00"})

    stats = _publish(db, settings, limit=1)

    assert stats["already_live"] == 8 and {_job_row(db, job)[0] for job in ended} == {"published"}


@pytest.mark.parametrize("found", ["isnt_due", "due_with_failures"])
def test_a_manual_run_that_finds_an_unseen_post_within_the_gap_records_it_and_posts_nothing(tmp_path: Path,
                                                                                            monkeypatch, found) -> None:
    # The post it was asked for is already live (an earlier try's, never recorded): no second post 40
    # minutes after it. The run reports it as already live.
    settings, db = _setup(tmp_path, monkeypatch)
    fake = _meta(monkeypatch, live_media=[{"id": "m77", "caption": "cap 1", "timestamp": NEAR}])
    live = _job(db, tmp_path, 1, {"format": "chat"}, {"format": "chat"}, failures=1)
    if found == "isnt_due":
        _end(db, live, "expired", {"publish_failures": 1, "live_check_until": WINDOW_END})
    _job(db, tmp_path, 2, {"format": "chat"}, {"format": "chat"})

    stats = publish_queue.publish_due_jobs(db, settings, now=_now(settings), ignore_schedule=True, limit=1)

    assert stats["already_live"] == 1 and stats["published"] == 0
    assert fake.sent == [] and _job_row(db, live)[:2] == ("published", "m77")

def test_the_newest_reels_in_their_window_are_checked_behind_many_old_ones(tmp_path: Path, monkeypatch) -> None:
    # A year leaves many ended windows behind (the key stays on the job). The lookup reads the newest
    # 50, and the windows still open belong to the newest jobs.
    settings, db = _setup(tmp_path, monkeypatch)
    _meta(monkeypatch, live_media=[{"id": "m2", "caption": "cap 2", "timestamp": RECENT},
                                   {"id": "m3", "caption": "cap 3", "timestamp": RECENT}])
    first = _job(db, tmp_path, 1, {"format": "chat"}, {"format": "chat"})
    _end(db, first, "failed", {"publish_failures": 5, "live_check_until": "2026-12-01T00:00:00+00:00"})
    with db.connect() as conn:
        for _ in range(55):
            conn.execute(
                "INSERT INTO publish_jobs(script_id, scheduled_at, status, caption, metadata_json, created_at, updated_at)"
                " VALUES (?, '2026-11-29T12:00:00', 'failed', 'cap 1', ?, '', '')",
                (first, json.dumps({"publish_failures": 5, "live_check_until": "2026-12-01T00:00:00+00:00"})))
    open_ = [_job(db, tmp_path, slot, {"format": "chat"}, {"format": "chat"}) for slot in (2, 3)]
    for job in open_:
        _end(db, job, "expired", {"publish_failures": 1, "live_check_until": WINDOW_END})

    stats = _publish(db, settings, limit=5)

    assert stats["already_live"] == 2 and [_job_row(db, job)[0] for job in open_] == ["published", "published"]


def test_the_newest_fifty_reels_in_their_window_are_checked(tmp_path: Path, monkeypatch) -> None:
    settings, db = _setup(tmp_path, monkeypatch)
    _meta(monkeypatch, live_media=[{"id": "m-0", "caption": "c0", "timestamp": RECENT},
                                   {"id": "m-1", "caption": "c1", "timestamp": RECENT}])
    first = _job(db, tmp_path, 1, {"format": "chat"}, {"format": "chat"})
    _end(db, first, "failed", {"publish_failures": 5, "live_check_until": "2026-12-01T00:00:00+00:00"})
    with db.connect() as conn:  # 51 reels in their windows, oldest first: c0 is the 51st newest
        for number in range(51):
            conn.execute(
                "INSERT INTO publish_jobs(script_id, scheduled_at, status, caption, metadata_json, created_at, updated_at)"
                " VALUES (?, '2026-12-09T08:00:00', 'expired', ?, ?, '', '')",
                (first, f"c{number}", json.dumps({"publish_failures": 1, "live_check_until": WINDOW_END})))

    stats = _publish(db, settings, limit=5)

    with db.connect() as conn:
        status = dict(conn.execute("SELECT caption, status FROM publish_jobs WHERE caption IN ('c0', 'c1')").fetchall())
    assert stats["already_live"] == 1 and status == {"c0": "expired", "c1": "published"}


@pytest.mark.parametrize("status", ["published", "failed", "expired", "skipped", "blocked_duplicate", "ready"])
def test_a_re_render_queues_only_a_reel_waiting_for_its_render(tmp_path: Path, monkeypatch, status) -> None:
    # A requeued reel whose post was recorded while it waited stays published if its script is
    # rendered again: queued, it would be posted twice whenever the duplicate check failed.
    settings, db = _setup(tmp_path, monkeypatch)
    job = _job(db, tmp_path, 1, {"format": "chat"}, {"format": "chat"})
    with db.connect() as conn:
        conn.execute("UPDATE publish_jobs SET status = ?, render_job_id = NULL WHERE script_id = ?", (status, job))
    render_id = db.create_render_job(job, "local")

    db.mark_publish_job_ready(job, render_id)

    with db.connect() as conn:
        row = conn.execute("SELECT status, render_job_id FROM publish_jobs WHERE script_id = ?", (job,)).fetchone()
    assert tuple(row) == (status, None)
    planned = _job(db, tmp_path, 2, {"format": "chat"}, {"format": "chat"})  # the usual path: planned -> ready
    assert _job_row(db, planned)[0] == "ready"

def test_a_failed_lookup_of_ended_reels_never_stops_a_post(tmp_path: Path, monkeypatch) -> None:
    settings, db = _setup(tmp_path, monkeypatch)
    _meta(monkeypatch, live_media=[])
    fresh = _job(db, tmp_path, 1, {"format": "chat"}, {"format": "chat"})

    def broken():
        raise OSError("disk read failed")

    monkeypatch.setattr(db, "publish_jobs_to_live_check", broken)

    stats = _publish(db, settings, limit=1)

    assert stats["published"] == 1 and _job_row(db, fresh)[0] == "published"


