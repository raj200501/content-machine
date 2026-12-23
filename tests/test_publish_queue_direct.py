"""Direct-upload runs (no tunnel) leave carousels for the next run and still post a reel; a reel
Meta refused waits behind the due reels it would otherwise hold back."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import pytest

from app.config import Settings
from app.db import Database
from app.publishing import publish_queue
from app.publishing.instagram_meta import InstagramMetaPublisher


@pytest.fixture(autouse=True)
def _no_meta_reads(monkeypatch):
    # The best-effort reads (the duplicate check, the AI label read-back) stay offline too.
    monkeypatch.setattr(InstagramMetaPublisher, "_read_once", lambda self, *args, **kwargs: None)


def _setup(tmp_path: Path, **overrides) -> tuple[Settings, Database]:
    values = dict(
        dry_run=False, instagram_access_token="tok", instagram_ig_user_id="123",
        output_dir=tmp_path / "output", assets_dir=tmp_path / "assets", database_path=tmp_path / "db.sqlite",
        media_staging_dir=tmp_path / "output/published/staged", public_media_base_url="",
        instagram_upload_mode="resumable", turso_database_url="", turso_auth_token="",
    )
    values.update(overrides)
    settings = Settings(**values)
    settings.ensure_directories()
    db = Database(settings.database_path, settings=settings)
    db.init_db()
    return settings, db


def _job(db: Database, tmp_path: Path, slot: int, when: str, fmt: str) -> None:
    topic = db.insert_content_topic(dict(
        day="2026-12-13", slot_index=slot, scheduled_at=when,
        category="jobs_roundup" if fmt == "carousel" else "interview_prep",
        hook_style="x", title=f"t{slot}", angle="a", company="c", source_item_ids=[], freshness_score=1.0))
    script_id = db.insert_script(dict(
        topic_id=topic, script_date="2026-12-13", scheduled_at=when, hook=f"hook {slot}", beats=[], cta="c",
        full_script=f"completely different script number {slot} " * (slot + 3), caption=f"cap {slot}", hashtags="",
        source_notes="", compliance_notes="", fact_status="ok", evidence=[], status="rendered"))
    out = tmp_path / f"render{slot}.mp4"
    out.write_bytes(b"x" * 100)
    slides = []
    if fmt == "carousel":
        for index in range(3):
            slide = tmp_path / f"slide{slot}_{index}.jpg"
            slide.write_bytes(b"jpg")
            slides.append(str(slide))
    render_id = db.create_render_job(script_id, "local")
    db.complete_render_job(render_id, dict(
        provider="local", output_path=str(out), audio_path="", subtitle_path="", duration_seconds=10,
        metadata={"format": fmt, "slides": slides} if fmt == "carousel" else {"format": "chat"}))
    db.create_publish_job(script_id, when, f"cap {slot}")
    db.mark_publish_job_ready(script_id, render_id)


def _fake_meta(monkeypatch) -> list[str]:
    calls: list[str] = []

    def fake_request(self, method, path, **kwargs):
        calls.append(path)
        if path.endswith("/media"):
            return {"id": "c1", "uri": "https://rupload.facebook.com/ig-api-upload/v24.0/c1"}
        if path == "c1":
            return {"status_code": "FINISHED"}
        if path.endswith("media_publish"):
            return {"id": "m1"}
        return {}

    monkeypatch.setattr(InstagramMetaPublisher, "_request", fake_request)
    monkeypatch.setattr(InstagramMetaPublisher, "upload_video_bytes", lambda self, *a, **k: calls.append("upload"))
    return calls


def test_direct_run_defers_the_carousel_and_posts_the_next_reel(monkeypatch, tmp_path: Path) -> None:
    settings, db = _setup(tmp_path)
    tz = settings.tzinfo
    _job(db, tmp_path, 1, datetime(2026, 12, 13, 12, 0, tzinfo=tz).isoformat(), "carousel")
    _job(db, tmp_path, 2, datetime(2026, 12, 13, 13, 40, tzinfo=tz).isoformat(), "reel")
    calls = _fake_meta(monkeypatch)

    stats = publish_queue.publish_due_jobs(db, settings, now=datetime(2026, 12, 13, 14, 0, tzinfo=tz), limit=1)

    assert stats["published"] == 1 and stats["deferred"] == 1 and stats["failed"] == 0
    assert "upload" in calls
    with db.connect() as conn:
        rows = dict(conn.execute("SELECT script_id, status || ':' || attempts FROM publish_jobs").fetchall())
    assert sorted(rows.values()) == ["published:1", "ready:0"]  # the carousel kept its retries


def test_url_runs_still_take_jobs_in_order(monkeypatch, tmp_path: Path) -> None:
    settings, db = _setup(tmp_path, public_media_base_url="https://media.example.com")
    tz = settings.tzinfo
    _job(db, tmp_path, 1, datetime(2026, 12, 13, 12, 0, tzinfo=tz).isoformat(), "carousel")
    _job(db, tmp_path, 2, datetime(2026, 12, 13, 13, 40, tzinfo=tz).isoformat(), "reel")
    seen = []
    monkeypatch.setattr(InstagramMetaPublisher, "publish_carousel",
                        lambda self, slides, caption, slug: seen.append("carousel") or {"instagram_media_id": "m9"})
    monkeypatch.setattr(InstagramMetaPublisher, "publish_reel", lambda self, *a, **k: seen.append("reel") or {"instagram_media_id": "m8"})

    stats = publish_queue.publish_due_jobs(db, settings, now=datetime(2026, 12, 13, 14, 0, tzinfo=tz), limit=1)
    assert seen == ["carousel"] and stats["published"] == 1 and "deferred" not in stats


def _set_failures(db: Database, slot: int, failures: int) -> None:
    with db.connect() as conn:
        conn.execute(
            "UPDATE publish_jobs SET metadata_json = ?, attempts = ? WHERE caption = ?",
            (json.dumps({"publish_failures": failures}), failures, f"cap {slot}"),
        )


def _jobs(db: Database) -> dict[str, tuple[str, int, int]]:
    """caption -> (status, attempts, failed publishes)."""

    with db.connect() as conn:
        rows = conn.execute("SELECT caption, status, attempts, metadata_json FROM publish_jobs").fetchall()
    return {caption: (status, attempts, int((json.loads(meta or "{}") or {}).get("publish_failures", 0)))
            for caption, status, attempts, meta in rows}


def _posting(monkeypatch, refused: set[str]) -> list[str]:
    """publish_reel stand-in: Meta refuses the reels with these captions, takes the rest."""

    tried: list[str] = []

    def publish_reel(self, render_path, caption, slug, **kwargs):
        tried.append(caption)
        if caption in refused:
            raise RuntimeError("Meta refused the container (2207026)")
        return {"instagram_media_id": f"m-{caption}", "mode": "live"}

    monkeypatch.setattr(InstagramMetaPublisher, "publish_reel", publish_reel)
    return tried


@pytest.mark.parametrize("direct", [False, True])
def test_a_reel_meta_refused_before_waits_behind_a_due_reel(monkeypatch, tmp_path: Path, direct: bool) -> None:
    settings, db = _setup(tmp_path, public_media_base_url="" if direct else "https://media.example.com")
    tz = settings.tzinfo
    _job(db, tmp_path, 1, datetime(2026, 12, 13, 12, 0, tzinfo=tz).isoformat(), "reel")
    _job(db, tmp_path, 2, datetime(2026, 12, 13, 13, 40, tzinfo=tz).isoformat(), "reel")
    _set_failures(db, 1, 1)
    tried = _posting(monkeypatch, refused=set())

    stats = publish_queue.publish_due_jobs(db, settings, now=datetime(2026, 12, 13, 14, 0, tzinfo=tz), limit=1)

    assert tried == ["cap 2"] and stats["published"] == 1
    assert _jobs(db) == {"cap 1": ("ready", 1, 1), "cap 2": ("published", 1, 0)}  # untouched, still due


def test_due_reels_go_by_fewest_failed_publishes_then_by_slot(monkeypatch, tmp_path: Path) -> None:
    settings, db = _setup(tmp_path, public_media_base_url="https://media.example.com")
    tz = settings.tzinfo
    for slot, hour in ((1, 9), (2, 10), (3, 11), (4, 12)):
        _job(db, tmp_path, slot, datetime(2026, 12, 13, hour, 0, tzinfo=tz).isoformat(), "reel")
    _set_failures(db, 1, 2)
    _set_failures(db, 2, 1)
    _set_failures(db, 4, 1)
    tried = _posting(monkeypatch, refused=set())

    publish_queue.publish_due_jobs(db, settings, now=datetime(2026, 12, 13, 14, 0, tzinfo=tz), limit=4)

    assert tried == ["cap 3", "cap 2", "cap 4", "cap 1"]


def test_a_reel_meta_always_refuses_no_longer_holds_back_the_days_reels(monkeypatch, tmp_path: Path) -> None:
    # One live run posts at most one reel. Before, the refused reel kept its early slot and took
    # every run until it was failed for good (5 runs), and the reels behind it waited that long.
    settings, db = _setup(tmp_path, public_media_base_url="https://media.example.com")
    tz = settings.tzinfo
    for slot, hour in ((1, 12), (2, 13), (3, 14)):
        _job(db, tmp_path, slot, datetime(2026, 12, 13, hour, 0, tzinfo=tz).isoformat(), "reel")
    tried = _posting(monkeypatch, refused={"cap 1"})

    runs = {}
    for hour in range(12, 20):
        before = len(tried)
        publish_queue.publish_due_jobs(db, settings, now=datetime(2026, 12, 13, hour, 5, tzinfo=tz), limit=1)
        runs[hour] = tried[before:]

    assert runs == {12: ["cap 1"], 13: ["cap 2"], 14: ["cap 3"], 15: ["cap 1"], 16: ["cap 1"], 17: ["cap 1"],
                    18: ["cap 1"], 19: []}
    jobs = _jobs(db)
    assert jobs["cap 1"] == ("failed", 5, publish_queue.MAX_PUBLISH_FAILURES)
    assert jobs["cap 2"][0] == jobs["cap 3"][0] == "published"


def test_reels_that_keep_failing_take_turns(monkeypatch, tmp_path: Path) -> None:
    # Meta down for a while: each run tries the reel with the fewest failed publishes, so no one
    # reel uses up its tries while the others wait.
    settings, db = _setup(tmp_path, public_media_base_url="https://media.example.com")
    tz = settings.tzinfo
    _job(db, tmp_path, 1, datetime(2026, 12, 13, 12, 0, tzinfo=tz).isoformat(), "reel")
    _job(db, tmp_path, 2, datetime(2026, 12, 13, 12, 30, tzinfo=tz).isoformat(), "reel")
    tried = _posting(monkeypatch, refused={"cap 1", "cap 2"})

    for hour in range(13, 17):
        publish_queue.publish_due_jobs(db, settings, now=datetime(2026, 12, 13, hour, 5, tzinfo=tz), limit=1)

    assert tried == ["cap 1", "cap 2", "cap 1", "cap 2"]
    assert {caption: failures for caption, (_status, _attempts, failures) in _jobs(db).items()} == {"cap 1": 2, "cap 2": 2}
