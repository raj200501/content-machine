"""Instagram music: picked per reel by mood, never off-brand or repeated, and the render drops the bed for it."""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.config import Settings
from app.db import Database
from app.models import RenderArtifact
from app.publishing import ig_audio
from app.publishing.feature_health import record_result
from app.publishing.ig_audio import (
    apply_music_plan,
    daily_tracks,
    default_mood,
    in_experiment_arm,
    music_plan,
    off_brand,
    pick_track,
    recent_audio_ids,
    script_mood,
)
from app.publishing.instagram_meta import InstagramMetaPublisher
from app.workflows.render_batch import run_render_batch

DAY = date(2026, 12, 9)


def _track(audio_id: str, title: str, artist: str = "Someone") -> dict:
    return {"audio_id": audio_id, "title": title, "artist": artist, "duration_ms": 60000}


TRACKS = [
    _track("1", "VOGUE (feat. Tame Impala & FKA Twigs)", "Don Toliver"),
    _track("2", "2 MUCH $ (feat. THE-DREAM)"),
    _track("3", "Calico Christmas", "Lana Del Rey"),
    _track("4", "December Magic", "Peaceful Reveries"),
    _track("5", "The End Of The World (From “Avengers: Doomsday”)", "SIENNA SPIRO"),
    _track("6", "Lofi Study Session", "Cafe Beats"),
    _track("7", "Money Run", "Big Boss"),
    _track("8", "Fuck It Up"),
    _track("9", "Crying in the Club"),
]
# What the Audio API returns: more fields than are kept.
RAW = [
    {"audio_id": t["audio_id"], "title": t["title"], "display_artist": t["artist"], "duration_in_ms": 60000,
     "download_url": "https://example.invalid/a.mp3", "on_platform_audio_preview_link": "https://example.invalid"}
    for t in TRACKS
]


def _ids(tracks: list[dict], mood: str, day: date = DAY, recent: set[str] = frozenset(), scripts=range(1, 80)) -> set[str]:
    return {pick_track(tracks, mood, set(recent), day, script)["audio_id"] for script in scripts}


# ------------------------------------------------------------------ picking --


def test_formats_have_default_moods_that_scripts_can_override() -> None:
    assert [default_mood(fmt) for fmt in ("pay_tiers", "guess_pay", "job_alert", "hack", "chat", "code_puzzle", "myth_data")] == [
        "hype", "hype", "upbeat", "chill", "chill", "tense", "tense"]
    assert default_mood("something_new") == "neutral"
    assert script_mood({"format": "chat", "audio_mood": "tense"}) == "tense"
    assert script_mood({"format": "chat", "audio_mood": "spooky"}) == "chill"


def test_tracks_fit_the_mood() -> None:
    assert _ids(TRACKS, "hype") == {"2", "7"}
    assert _ids(TRACKS, "chill") == {"4", "6"}  # "(feat. THE-DREAM)" is an artist, not a chill word
    assert _ids(TRACKS, "tense") == {"5"}
    assert _ids(TRACKS, "upbeat") == {"1", "3"}  # no upbeat track: words of no mood beat the wrong mood
    assert _ids(TRACKS, "neutral") == {"1", "3"}


def test_a_single_mood_beats_a_mixed_one() -> None:
    mixed = _track("m", "Dream Money")  # chill and hype words
    pure = _track("p", "Midnight Rain")  # chill only
    assert _ids([mixed, pure], "chill") == {"p"}
    assert _ids([mixed, pure], "hype") == {"m"}


def test_explicit_titles_and_artists_are_never_used() -> None:
    assert off_brand(_track("8", "Fuck It Up"), "chill", DAY) == "explicit"
    assert off_brand(_track("x", "Night Drive (Explicit)"), "chill", DAY) == "explicit"
    assert off_brand(_track("x", "Night Drive", "Lil Glock"), "chill", DAY) == "explicit"
    assert off_brand(_track("x", "Night Drive", "Moonlight"), "chill", DAY) == ""
    assert all("8" not in _ids(TRACKS, mood) for mood in ig_audio.MOODS)


@pytest.mark.parametrize(
    ("day", "allowed"),
    [(date(2026, 11, 30), False), (date(2026, 12, 1), True), (date(2026, 12, 26), True),
     (date(2026, 12, 27), False), (date(2027, 1, 5), False), (date(2027, 7, 4), False)],
)
def test_holiday_titles_only_from_december_1_to_26(day: date, allowed: bool) -> None:
    assert (off_brand(_track("3", "Calico Christmas"), "neutral", day) == "") is allowed
    assert (off_brand(_track("4", "December Magic"), "chill", day) == "") is allowed


def test_sad_titles_stay_off_upbeat_reels() -> None:
    end_of_world = TRACKS[4]
    assert off_brand(end_of_world, "hype", DAY) == off_brand(end_of_world, "upbeat", DAY) == "sad"
    assert off_brand(end_of_world, "tense", DAY) == ""
    assert off_brand(_track("x", "Broke Up With My Boss"), "upbeat", DAY) == "sad"
    assert "9" not in _ids(TRACKS, "hype")


def test_no_track_from_the_recent_reels_and_none_when_all_are_used() -> None:
    assert _ids(TRACKS, "hype", recent={"7"}) == {"2"}
    assert _ids(TRACKS, "hype", recent={"2", "7"}) == {"1", "3"}  # next tier: words of no mood beat the wrong mood
    assert _ids(TRACKS, "emotional") == {"9"} and _ids(TRACKS, "emotional", recent={"9"}) == {"1", "3"}
    assert pick_track(TRACKS, "chill", {t["audio_id"] for t in TRACKS}, DAY, 1) is None
    assert pick_track([], "chill", set(), DAY, 1) is None


def test_picks_are_deterministic_for_a_date_and_script() -> None:
    first = [pick_track(TRACKS, "chill", set(), DAY, script)["audio_id"] for script in range(1, 30)]
    again = [pick_track(list(TRACKS), "chill", set(), DAY, script)["audio_id"] for script in range(1, 30)]
    assert first == again
    assert set(first) == {"4", "6"}  # still spread over the best-fitting tracks
    next_day = [pick_track(TRACKS, "chill", set(), DAY + timedelta(days=1), script)["audio_id"] for script in range(1, 30)]
    assert next_day != first


def test_the_experiment_is_a_stable_half_of_the_scripts() -> None:
    arms = [in_experiment_arm(script) for script in range(1, 1001)]
    assert 430 <= sum(arms) <= 570
    assert arms == [in_experiment_arm(script) for script in range(1, 1001)]


# ------------------------------------------------------------- with the DB --


def _setup(tmp_path: Path, **overrides) -> tuple[Settings, Database]:
    values = dict(
        dry_run=False, instagram_access_token="tok", instagram_ig_user_id="123", ig_audio_mode="always",
        output_dir=tmp_path / "output", assets_dir=tmp_path / "assets", database_path=tmp_path / "db.sqlite",
        media_staging_dir=tmp_path / "output/published/staged", turso_database_url="", turso_auth_token="",
    )
    values.update(overrides)
    settings = Settings(**values)
    settings.ensure_directories()
    db = Database(settings.database_path, settings=settings)
    db.init_db()
    return settings, db


def _script(db: Database, slot: int, fmt: str = "chat", category: str = "interview_prep", **meta) -> dict:
    when = datetime(2026, 12, 9, 9 + slot % 12, 0).isoformat()
    topic = db.insert_content_topic(dict(
        day=DAY.isoformat(), slot_index=slot, scheduled_at=when, category=category, hook_style="x",
        title=f"t{slot}", angle="a", company="c", source_item_ids=[], freshness_score=1.0))
    script_id = db.insert_script(dict(
        topic_id=topic, script_date=DAY.isoformat(), scheduled_at=when, hook=f"hook {slot}", beats=[], cta="c",
        full_script=f"script {slot}", caption=f"cap {slot}", hashtags="", source_notes="", compliance_notes="",
        fact_status="ok", evidence=[], metadata={"format": fmt, **meta}))
    row = db.script_by_id(script_id)
    row["category"] = category
    return row


def _rendered(db: Database, script_id: int, audio_id: str | None, fmt: str = "chat", status: str = "completed") -> None:
    render_id = db.create_render_job(script_id, "local")
    if status != "completed":
        return
    plan = {"source": "ig_audio" if audio_id else "bed", "audio_id": audio_id, "title": None}
    db.complete_render_job(render_id, dict(provider="local", output_path="x.mp4", audio_path="", subtitle_path="",
                                           duration_seconds=10, metadata={"format": fmt, "music_plan": plan}))


def _music_list(monkeypatch, listing=RAW) -> list[int]:
    calls: list[int] = []
    monkeypatch.setattr(InstagramMetaPublisher, "trending_music", lambda self: calls.append(1) or listing)
    return calls


def test_the_track_list_is_read_once_a_day_and_keeps_only_what_is_needed(tmp_path: Path, monkeypatch) -> None:
    settings, db = _setup(tmp_path)
    calls = _music_list(monkeypatch)

    tracks = daily_tracks(settings, db, DAY)
    assert daily_tracks(settings, db, DAY) == tracks and len(calls) == 1
    assert tracks[0] == {"audio_id": "1", "title": TRACKS[0]["title"], "artist": "Don Toliver", "duration_ms": 60000}
    with db.connect() as conn:
        columns = [row[1] for row in conn.execute("PRAGMA table_info(ig_audio_tracks)")]
    assert columns == ["fetched_on", "position", "audio_id", "title", "artist", "duration_ms"]

    daily_tracks(settings, db, DAY + timedelta(days=1))
    assert len(calls) == 2
    with db.connect() as conn:
        days = {row[0] for row in conn.execute("SELECT fetched_on FROM ig_audio_tracks")}
    assert days == {(DAY + timedelta(days=1)).isoformat()}  # only the current list is kept


def test_a_failed_list_is_not_retried_the_same_day(tmp_path: Path, monkeypatch) -> None:
    settings, db = _setup(tmp_path)
    calls = _music_list(monkeypatch, listing=None)

    assert daily_tracks(settings, db, DAY) == [] and daily_tracks(settings, db, DAY) == []
    assert len(calls) == 1
    assert {"metric_name": "ig_audio_tracks", "metric_value": 0.0, "notes": "unavailable"} in db.metrics_for_day(DAY.isoformat())


def test_recent_tracks_come_from_the_last_ten_reels(tmp_path: Path) -> None:
    _settings, db = _setup(tmp_path)
    for slot in range(1, 13):  # tracks t1..t12, oldest first
        _rendered(db, _script(db, slot)["id"], f"t{slot}")
    _rendered(db, _script(db, 13, fmt="carousel", category="jobs_roundup")["id"], "t13", fmt="carousel")
    _rendered(db, _script(db, 14)["id"], "t14", status="failed")
    me = _script(db, 15)
    _rendered(db, me["id"], "t15")  # this reel's own earlier render

    assert recent_audio_ids(db, me["id"]) == {f"t{slot}" for slot in range(3, 13)}


def test_music_plan_follows_the_mode(tmp_path: Path, monkeypatch) -> None:
    settings, db = _setup(tmp_path, ig_audio_mode="experiment")
    calls = _music_list(monkeypatch)
    now = datetime(2026, 12, 9, 10, 0, tzinfo=settings.tzinfo)
    rows = [_script(db, slot) for slot in range(1, 9)]

    for row in rows:
        plan = music_plan(settings, db, row, now)
        assert plan["source"] == ("ig_audio" if in_experiment_arm(row["id"]) else "bed")
        if plan["source"] == "ig_audio":
            assert plan["audio_id"] in {t["audio_id"] for t in TRACKS} and plan["title"]
    assert {in_experiment_arm(row["id"]) for row in rows} == {True, False}

    settings.ig_audio_mode = "always"
    assert all(music_plan(settings, db, row, now)["source"] == "ig_audio" for row in rows)
    assert len(calls) == 1


@pytest.mark.parametrize(
    "change",
    [
        {"ig_audio_mode": "off"},
        {"ig_audio_mode": "sometimes"},
        {"dry_run": True},
        {"instagram_access_token": ""},
    ],
)
def test_no_instagram_music_and_no_network_when_off_dry_or_without_a_token(tmp_path: Path, monkeypatch, change) -> None:
    settings, db = _setup(tmp_path, **change)
    calls = _music_list(monkeypatch)

    assert music_plan(settings, db, _script(db, 1)) == {"source": "bed", "audio_id": None, "title": None}
    assert calls == []


def test_carousels_cards_and_paused_music_keep_the_bed(tmp_path: Path, monkeypatch) -> None:
    settings, db = _setup(tmp_path)
    _music_list(monkeypatch)
    now = datetime(2026, 12, 9, 10, 0, tzinfo=settings.tzinfo)

    assert music_plan(settings, db, _script(db, 1, fmt="carousel", category="jobs_roundup"), now)["source"] == "bed"
    settings.renderer = "cards"
    assert music_plan(settings, db, _script(db, 2, fmt="legacy"), now)["source"] == "bed"  # cards bring their own music
    assert music_plan(settings, db, _script(db, 3, fmt="chat"), now)["source"] == "ig_audio"  # studio formats mix the bed
    settings.renderer = "motion"

    for _ in range(3):
        record_result(db, "ig_audio", False, now)
    assert music_plan(settings, db, _script(db, 4), now)["source"] == "bed"
    assert music_plan(settings, db, _script(db, 5), now + timedelta(days=8))["source"] == "ig_audio"


@pytest.mark.parametrize(("failures", "source"), [(0, "ig_audio"), (1, "ig_audio"), (2, "bed"), (3, "bed")])
def test_a_reel_whose_publish_failed_twice_keeps_the_bed(tmp_path: Path, monkeypatch, failures, source) -> None:
    settings, db = _setup(tmp_path)
    _music_list(monkeypatch)
    now = datetime(2026, 12, 9, 10, 0, tzinfo=settings.tzinfo)
    row = _script(db, 1)
    db.create_publish_job(row["id"], now.isoformat(), "cap")
    with db.connect() as conn:  # a requeue for missing media adds attempts, not failures
        conn.execute("UPDATE publish_jobs SET attempts = 4, metadata_json = ? WHERE script_id = ?",
                     (json.dumps({"publish_failures": failures}), row["id"]))

    assert music_plan(settings, db, row, now)["source"] == source  # publishing leaves the track out from then on


def test_no_usable_track_keeps_the_bed_and_no_bed_at_all_is_none(tmp_path: Path, monkeypatch) -> None:
    settings, db = _setup(tmp_path)
    _music_list(monkeypatch, listing=[RAW[7]])  # only an explicit track
    now = datetime(2026, 12, 9, 10, 0, tzinfo=settings.tzinfo)

    assert music_plan(settings, db, _script(db, 1), now)["source"] == "bed"
    settings.music_bed = False
    assert music_plan(settings, db, _script(db, 2), now)["source"] == "none"


# ------------------------------------------------------------ render path --


def _fake_render(monkeypatch) -> dict[int, dict]:
    seen: dict[int, dict] = {}

    def fake_render_with_fallback(local_settings, script_row, output_root):
        output_root.mkdir(parents=True, exist_ok=True)
        video = output_root / f"{script_row['id']}.mp4"
        video.write_bytes(b"video")
        meta = json.loads(script_row.get("metadata_json") or "{}")
        seen[script_row["id"]] = {"music_bed": local_settings.music_bed, "variant": meta.get("variant")}
        return RenderArtifact(script_id=script_row["id"], provider="local", video_path=video, audio_path=video,
                              subtitle_path=video, duration_seconds=18.0,
                              metadata={"format": meta.get("format"), "variant": meta.get("variant")}, fallback_used=False)

    monkeypatch.setattr("app.workflows.render_batch.render_with_fallback", fake_render_with_fallback)
    monkeypatch.setattr("app.workflows.render_batch.validate_render", lambda *a, **k: SimpleNamespace(passed=True, issues=[]))
    return seen


def _render_meta(db: Database, script_id: int) -> dict:
    with db.connect() as conn:
        row = conn.execute("SELECT metadata_json FROM render_jobs WHERE script_id = ? AND status = 'completed'",
                           (script_id,)).fetchone()
    return json.loads(row[0])


def _variant(db: Database, script_id: int) -> dict:
    return json.loads(db.script_by_id(script_id)["metadata_json"]).get("variant")


def test_the_render_drops_the_bed_only_for_reels_planned_for_instagram_music(tmp_path: Path, monkeypatch) -> None:
    settings, db = _setup(tmp_path, ig_audio_mode="experiment")
    neutral = [r for r in RAW if r["audio_id"] in {"1", "2", "6", "7"}]  # nothing seasonal or explicit
    _music_list(monkeypatch, listing=neutral)
    seen = _fake_render(monkeypatch)
    ids = [_script(db, slot, variant={"music_db": -30})["id"] for slot in (1, 2)]
    assert [in_experiment_arm(script_id) for script_id in ids] == [True, False]

    stats = run_render_batch(db, settings, count=2, run_date=DAY)

    assert stats["renders_succeeded"] == 2
    music, bed = ids
    assert seen[music]["music_bed"] is False and seen[bed]["music_bed"] is True
    planned = _render_meta(db, music)
    assert planned["music_source"] == "ig_audio" and planned["music_plan"]["audio_id"] in {"1", "2", "6", "7"}
    assert _render_meta(db, bed)["music_plan"] == {"source": "bed", "audio_id": None, "title": None}
    # No bed, so no bed level: the music_db experiment only learns from reels that had the bed.
    assert _variant(db, music) == {"music_source": "ig_audio"}
    assert _variant(db, bed) == {"music_db": -30, "music_source": "bed"}
    assert seen[music]["variant"] == {"music_source": "ig_audio"}  # the render sees it too
    assert settings.music_bed is True  # the shared settings are untouched


def _script_meta(db: Database, script_id: int) -> dict:
    return json.loads(db.script_by_id(script_id)["metadata_json"])


def _fail_publishes(db: Database, script_id: int, failures: int) -> None:
    db.create_publish_job(script_id, datetime(2026, 12, 9, 10, 0).isoformat(), "cap")
    with db.connect() as conn:
        conn.execute("UPDATE publish_jobs SET metadata_json = ? WHERE script_id = ?",
                     (json.dumps({"publish_failures": failures}), script_id))


def test_the_bed_level_comes_back_when_a_reel_is_rendered_with_the_bed_again(tmp_path: Path, monkeypatch) -> None:
    settings, db = _setup(tmp_path)
    _music_list(monkeypatch, listing=[r for r in RAW if r["audio_id"] == "6"])
    seen = _fake_render(monkeypatch)
    script_id = _script(db, 1, variant={"music_db": -30, "voice_speed": 1.0})["id"]

    run_render_batch(db, settings, count=1, run_date=DAY)
    assert seen[script_id] == {"music_bed": False, "variant": {"music_source": "ig_audio", "voice_speed": 1.0}}
    assert _script_meta(db, script_id)["music_db_planned"] == -30  # out of the scored variant, not lost

    _fail_publishes(db, script_id, 2)  # publishing now leaves the track out: rendered again with the bed
    _row, render_settings, plan = apply_music_plan(settings, db, db.script_by_id(script_id))

    assert plan["source"] == "bed" and render_settings.music_bed is True
    meta = _script_meta(db, script_id)
    assert meta["variant"] == {"music_db": -30, "music_source": "bed", "voice_speed": 1.0}  # the bandit's level
    assert "music_db_planned" not in meta


def test_switching_music_off_resets_a_stale_label_and_brings_the_bed_level_back(tmp_path: Path, monkeypatch) -> None:
    settings, db = _setup(tmp_path)
    _music_list(monkeypatch, listing=[r for r in RAW if r["audio_id"] == "6"])
    seen = _fake_render(monkeypatch)
    script_id = _script(db, 1, variant={"music_db": -30})["id"]
    apply_music_plan(settings, db, db.script_by_id(script_id))  # planned for a track on an earlier run
    assert _variant(db, script_id) == {"music_source": "ig_audio"}

    settings.ig_audio_mode = "off"
    run_render_batch(db, settings, count=1, run_date=DAY)  # rendered again on a fresh runner

    assert seen[script_id] == {"music_bed": True, "variant": {"music_db": -30, "music_source": "bed"}}
    assert "music_plan" not in _render_meta(db, script_id)
    assert _variant(db, script_id) == {"music_db": -30, "music_source": "bed"}
    assert "music_db_planned" not in _script_meta(db, script_id)


def test_the_label_after_publishing_changes_only_planned_scripts(tmp_path: Path) -> None:
    from app.publishing.ig_audio import set_music_source

    _settings, db = _setup(tmp_path)
    planned = _script(db, 1, variant={"music_source": "ig_audio", "voice_speed": 1.0})["id"]
    unplanned = _script(db, 2, variant={"voice_speed": 1.0})["id"]
    plain = _script(db, 3)["id"]

    for script_id in (planned, unplanned, plain):
        set_music_source(db, script_id, "none")

    assert _variant(db, planned) == {"music_source": "none", "voice_speed": 1.0}
    assert _variant(db, unplanned) == {"voice_speed": 1.0} and _variant(db, plain) is None


def test_the_render_is_unchanged_when_music_is_off_or_planning_fails(tmp_path: Path, monkeypatch) -> None:
    settings, db = _setup(tmp_path, ig_audio_mode="off")
    calls = _music_list(monkeypatch)
    seen = _fake_render(monkeypatch)
    off = _script(db, 1)["id"]

    run_render_batch(db, settings, count=1, run_date=DAY)

    assert seen[off]["music_bed"] is True and calls == []
    assert "music_plan" not in _render_meta(db, off) and _variant(db, off) is None

    settings.ig_audio_mode = "always"
    broken = _script(db, 2)["id"]

    def boom(*args, **kwargs):
        raise RuntimeError("planning failed")

    monkeypatch.setattr(ig_audio, "apply_music_plan", boom)
    stats = run_render_batch(db, settings, count=1, run_date=DAY)

    assert stats["renders_succeeded"] == 1 and seen[broken]["music_bed"] is True
    assert "music_plan" not in _render_meta(db, broken)
