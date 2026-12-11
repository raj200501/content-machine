"""The merged code on a database made by the production schema of 2026-12-09.

The live state DB was created by older code and only ever gains tables (CREATE TABLE IF
NOT EXISTS, no ALTERs). Its rows carry the old metadata shapes: scenes without worlds or
headlines, variants without a voice arm, renders without music plans. Everything the
automation does next must work on that: init_db, render, publish, learning.
"""

from __future__ import annotations

import json
import random
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

from app.config import Settings
from app.db import Database
from app.insight.performance import load_reels
from app.planning import experiments
from app.workflows.publish_batch import run_publish_batch
from app.workflows.render_batch import run_render_batch
from app.writing import formats

SCHEMA = Path(__file__).parent / "fixtures" / "prod_schema_2026_12_09.sql"
# Scene keys the visual, voice and publishing packages added after the snapshot.
NEW_SCENE_KEYS = {"world", "headline", "cover_text", "series", "role", "speaker", "speed", "pause_after", "interrupts",
                  "sounds", "mascot", "starter", "punch", "loop"}
OLD_VARIANT = {"caption_size": 78, "job_tip": True, "music_db": -24, "voice_speed": 1.08}


def _old_scenes(seed: int) -> tuple[list[str], list[dict]]:
    script = formats.chat(seed, random.Random(seed))
    scenes = [{k: v for k, v in scene.items() if k not in NEW_SCENE_KEYS} for scene in script.scenes]
    return list(script.lines), scenes


def _insert(conn: sqlite3.Connection, table: str, row: dict) -> int:
    cols = ", ".join(row)
    marks = ", ".join("?" for _ in row)
    return conn.execute(f"INSERT INTO {table}({cols}) VALUES ({marks})", list(row.values())).lastrowid


def _production_db(path: Path, day: datetime) -> None:
    """The 2026-12-09 schema with one reel published the old way and one script waiting to render."""

    conn = sqlite3.connect(path)
    conn.executescript(SCHEMA.read_text())
    for n, (status, when) in enumerate([("rendered", day - timedelta(days=3)), ("planned", day.replace(hour=12))]):
        lines, scenes = _old_scenes(3 + 8 * n)
        stamp = when.isoformat()
        topic = _insert(conn, "content_topics", {
            "day": stamp[:10], "slot_index": n, "scheduled_at": stamp, "category": "interview_prep", "hook_style": "",
            "title": "t", "angle": "", "company": "", "source_item_ids": "[]", "metadata_json": "{}", "created_at": stamp,
        })
        meta = {"format": "chat", "hook_id": "", "scenes": scenes, "source_item_ids": [], "word_count": 60,
                "variant": dict(OLD_VARIANT)}
        script = _insert(conn, "scripts", {
            "topic_id": topic, "script_date": stamp[:10], "scheduled_at": stamp, "hook": f"Old hook {n}",
            "beats_json": "[]", "cta": "", "full_script": "\n".join(lines), "caption": "caption", "hashtags": "",
            "source_notes": "", "compliance_notes": "", "fact_status": "passed", "evidence_json": "[]",
            "metadata_json": json.dumps(meta), "status": status, "created_at": stamp, "updated_at": stamp,
        })
        if status == "planned":
            _insert(conn, "publish_jobs", {"script_id": script, "scheduled_at": stamp, "status": "planned",
                                           "caption": "caption", "metadata_json": "{}", "created_at": stamp,
                                           "updated_at": stamp})
            continue
        render_meta = {"work_dir": "/tmp/old", "tts_engine": "kokoro", "scenes": [s["kind"] for s in scenes],
                       "thumb_offset_ms": 300, "style": "studio", "variant": dict(OLD_VARIANT)}
        render = _insert(conn, "render_jobs", {"script_id": script, "status": "completed", "provider": "local",
                                               "duration_seconds": 31.0, "metadata_json": json.dumps(render_meta),
                                               "created_at": stamp, "updated_at": stamp})
        job = _insert(conn, "publish_jobs", {"script_id": script, "render_job_id": render, "scheduled_at": stamp,
                                             "status": "published", "caption": "caption", "metadata_json": "{}",
                                             "created_at": stamp, "updated_at": stamp})
        _insert(conn, "published_posts", {"publish_job_id": job, "script_id": script, "instagram_media_id": "old-1",
                                          "published_at": stamp, "caption": "caption", "hook": "Old hook 0",
                                          "script_hash": "old-hash", "metadata_json": json.dumps({"mode": "live"})})
        fetched = (when + timedelta(hours=48)).isoformat()
        _insert(conn, "post_insights", {"instagram_media_id": "old-1", "script_id": script, "category": "interview_prep",
                                        "fetched_at": fetched, "reach": 140, "views": 0, "saved": 1, "shares": 0,
                                        "likes": 3, "comments": 0, "avg_watch_ms": 0, "raw_json": "{}"})
    conn.commit()
    conn.close()


def test_the_merged_pipeline_runs_on_a_production_schema_database(tmp_path: Path) -> None:
    path = tmp_path / "state.db"
    settings = Settings(_env_file=None, database_path=path, dry_run=True, output_dir=tmp_path / "output",
                        assets_dir=tmp_path / "assets", turso_database_url="", turso_auth_token="", tts_engine="silent",
                        render_fps=4, music_bed=False, sound_effects=False, capture_postings=False, posts_per_day=3)
    settings.ensure_directories()
    day = datetime.now(settings.tzinfo).replace(hour=0, minute=0, second=0, microsecond=0)
    _production_db(path, day)

    db = Database(path, settings=settings)
    db.init_db()  # only adds tables; running it twice changes nothing
    db.init_db()

    stats = run_render_batch(db, settings, count=1, run_date=day.date())
    assert stats["renders_succeeded"] == 1 and not stats["render_errors"], stats
    with sqlite3.connect(path) as conn:
        render_meta = json.loads(conn.execute(
            "SELECT metadata_json FROM render_jobs WHERE status = 'completed' ORDER BY id DESC LIMIT 1").fetchone()[0])
        variant = json.loads(conn.execute(
            "SELECT json_extract(metadata_json, '$.variant') FROM scripts WHERE status = 'rendered' ORDER BY id DESC"
        ).fetchone()[0])
    assert render_meta["world"] == "classic"  # scenes from before the worlds existed keep the old look
    assert render_meta["voice_mode"] == "tts" and render_meta["tts_engine"] == "silent"
    # The old arms survive the render. With no music bed, the bed level waits outside the
    # variant (Publishing v2) so it is not scored on a reel that had no bed.
    assert {k: variant[k] for k in ("caption_size", "job_tip", "voice_speed")} == {
        k: OLD_VARIANT[k] for k in ("caption_size", "job_tip", "voice_speed")}
    assert variant.get("music_db", OLD_VARIANT["music_db"]) == OLD_VARIANT["music_db"]

    published = run_publish_batch(db, settings, ignore_schedule=True)
    assert published["published"] == 1 and published["failed"] == 0, published

    reels = {reel.media_id: reel for reel in load_reels(db, min_age_hours=0)}
    assert reels["old-1"].variant == OLD_VARIANT and reels["old-1"].reach == 140
    assert experiments.summary(db)  # the experiments report reads old and new rows alike
