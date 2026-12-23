"""Direct-upload runs (no tunnel) leave carousels for the next run and still post a reel."""

from __future__ import annotations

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
