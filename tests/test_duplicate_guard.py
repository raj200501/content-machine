"""Before a live post, the account's newest posts are checked (GROWTH_PLAN.md §13.1 #5).

A reel whose caption already went live in the last 48 hours (a run that posted it but whose
state was never saved) is recorded, not posted a second time. If the check fails, the reel is
posted as usual.
"""

from __future__ import annotations

import json
from datetime import timedelta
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


def test_an_ended_reel_whose_caption_is_on_a_recorded_post_is_left_as_it_is(tmp_path: Path, monkeypatch) -> None:
    settings, db = _setup(tmp_path, monkeypatch)
    _meta(monkeypatch, live_media=[{"id": "m77", "caption": "cap 1", "timestamp": NEAR}])
    other = _job(db, tmp_path, 2, {"format": "chat"}, {"format": "chat"})
    db.insert_published_post(publish_job_id=other, script_id=other, instagram_media_id="m77", caption="cap 1",
                             hook="hook 2", script_hash="other", metadata={})
    with db.connect() as conn:
        conn.execute("UPDATE publish_jobs SET status = 'published' WHERE script_id = ?", (other,))
    ended = _job(db, tmp_path, 1, {"format": "chat"}, {"format": "chat"})
    _end(db, ended, "expired", {"publish_failures": 1, "live_check_until": WINDOW_END})

    stats = _publish(db, settings, limit=1)

    assert _job_row(db, ended)[0] == "expired" and stats["blocked_duplicates"] == 0
    assert "already_live" not in stats and [post[0] for post in _posts(db)] == ["m77"]


def test_a_failed_lookup_of_ended_reels_never_stops_a_post(tmp_path: Path, monkeypatch) -> None:
    settings, db = _setup(tmp_path, monkeypatch)
    _meta(monkeypatch, live_media=[])
    fresh = _job(db, tmp_path, 1, {"format": "chat"}, {"format": "chat"})

    def broken():
        raise OSError("disk read failed")

    monkeypatch.setattr(db, "ended_publish_jobs_to_check", broken)

    stats = _publish(db, settings, limit=1)

    assert stats["published"] == 1 and _job_row(db, fresh)[0] == "published"


