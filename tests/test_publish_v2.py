"""End to end through the publish queue: add-ons, Instagram music, covers and the original-audio name.

Meta is faked at the HTTP layer (requests.Session.request), so the real publisher code runs.
"""

from __future__ import annotations

import json
import logging
from datetime import date, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest
import requests

from app.config import Settings
from app.db import Database
from app.publishing import publish_queue
from app.publishing.feature_health import feature_enabled, record_result
from app.publishing.instagram_meta import InstagramMetaPublisher

TOKEN = "tok-SECRET-456"
DELIVERY_ERROR = "Error: Media upload has failed with error code 2207077"  # Meta's text on a failed tunnel delivery
WORDS = ["alpha", "bravo", "charlie", "delta", "echo", "foxtrot", "golf", "hotel"]
POLL = {"type": "poll", "question": "Would you take this offer?", "options": ["Yes", "No way"]}
PROMPT = {"type": "comment_prompt", "prompt": "Which one would you pick?"}
MUSIC = {"source": "ig_audio", "audio_id": "a1", "title": "Lofi Study Session"}
BED = {"source": "bed", "audio_id": None, "title": None}


class Reply:
    def __init__(self, payload, status: int = 200) -> None:
        self._payload = payload
        self.status_code = status
        self.text = json.dumps(payload)

    def json(self):
        return self._payload


class FakeMeta:
    """Every HTTP call the publisher makes, answered like Meta would."""

    def __init__(self, publish_reply=None, reads=None, containers=(), refuse=None, statuses=(), label_reply=None,
                 live_media=None) -> None:
        self.publish_reply = publish_reply or {"id": "m1"}
        self.reads = reads or {}
        # The account's newest posts, read once per run before posting (the duplicate check);
        # a Reply or an exception replaces the listing. Kept out of .paths.
        self.live_media = live_media if live_media is not None else []
        self.media_reads = 0
        # The AI label read-back after publishing, kept out of .paths.
        self.label_reply = label_reply if label_reply is not None else Reply({"id": "m1"})
        self.label_reads: list[str] = []
        self.container_replies = list(containers)
        self.refuse = refuse  # container fields -> Meta's refusal, or None to accept
        self.status = "FINISHED"  # the container's processing status
        self.statuses = list(statuses)  # one per container, before falling back to .status
        self.sent: list[dict] = []
        self.uploads: list[str] = []
        self.paths: list[str] = []

    def __call__(self, method, url, **kwargs):  # set on the class, so no session argument
        if url.startswith("https://rupload.facebook.com/"):
            self.uploads.append(url)
            return Reply({"success": True})
        assert url.startswith("https://graph.facebook.com/v24.0/"), "only Meta's API is called"
        path = url.split("/v24.0/", 1)[1]
        if method == "GET" and (kwargs.get("params") or {}).get("fields") == "is_ai_generated":
            self.label_reads.append(path)
            if isinstance(self.label_reply, Exception):
                raise self.label_reply
            return self.label_reply
        if method == "GET" and path == "123/media":
            self.media_reads += 1
            if isinstance(self.live_media, Exception):
                raise self.live_media
            return self.live_media if isinstance(self.live_media, Reply) else Reply({"data": self.live_media})
        self.paths.append(path)
        if method == "POST" and path == "123/media":
            self.sent.append(dict(kwargs["data"]))
            if self.container_replies:
                return self.container_replies.pop(0)
            refusal = self.refuse(kwargs["data"]) if self.refuse else None
            return refusal or Reply({"id": "c1", "uri": "https://rupload.facebook.com/ig-api-upload/v24.0/c1"})
        if path == "c1":
            status_code = self.statuses.pop(0) if self.statuses else self.status
            return Reply({"status_code": status_code, **({"status": DELIVERY_ERROR} if status_code == "ERROR" else {})})
        if path == "123/media_publish":
            return Reply(self.publish_reply)
        if path == "123":
            return Reply({"followers_count": 40})  # under the trial-reel threshold
        if path in self.reads:
            reply = self.reads[path]
            if isinstance(reply, Exception):
                raise reply
            return reply
        raise AssertionError(f"unexpected call {method} {path}")


def _setup(tmp_path: Path, monkeypatch, url_mode: bool = True, **overrides) -> tuple[Settings, Database]:
    values = dict(
        dry_run=False, instagram_access_token=TOKEN, instagram_ig_user_id="123",
        output_dir=tmp_path / "output", assets_dir=tmp_path / "assets", database_path=tmp_path / "db.sqlite",
        media_staging_dir=tmp_path / "output/published/staged",
        public_media_base_url="https://media.example.com" if url_mode else "",
        instagram_upload_mode="url" if url_mode else "resumable",
        turso_database_url="", turso_auth_token="",
    )
    values.update(overrides)
    settings = Settings(**values)
    settings.ensure_directories()
    db = Database(settings.database_path, settings=settings)
    db.init_db()
    monkeypatch.setattr("app.publishing.instagram_meta.time.sleep", lambda _s: None)
    return settings, db


def _meta(monkeypatch, **kwargs) -> FakeMeta:
    fake = FakeMeta(**kwargs)
    monkeypatch.setattr(requests.Session, "request", fake)
    return fake


def _job(db: Database, tmp_path: Path, slot: int, script_meta: dict, render_meta: dict, attempts: int = 0,
         category: str = "interview_prep", failures: int = 0) -> int:
    when = datetime(2026, 12, 9, 12, slot).isoformat()
    topic = db.insert_content_topic(dict(
        day="2026-12-09", slot_index=slot, scheduled_at=when, category=category, hook_style="x",
        title=f"t{slot}", angle="a", company="c", source_item_ids=[], freshness_score=1.0))
    word = WORDS[slot]
    script_id = db.insert_script(dict(
        topic_id=topic, script_date="2026-12-09", scheduled_at=when, hook=f"hook {slot}", beats=[], cta="c",
        full_script=" ".join(f"{word}{n}" for n in range(40)), caption=f"cap {slot}", hashtags="", source_notes="",
        compliance_notes="", fact_status="ok", evidence=[], metadata=script_meta, status="rendered"))
    video = tmp_path / f"render{slot}.mp4"
    video.write_bytes(b"x" * 100)
    render_id = db.create_render_job(script_id, "local")
    db.complete_render_job(render_id, dict(provider="local", output_path=str(video), audio_path="", subtitle_path="",
                                           duration_seconds=10, metadata=render_meta))
    db.create_publish_job(script_id, when, f"cap {slot}")
    db.mark_publish_job_ready(script_id, render_id)
    if attempts or failures:
        with db.connect() as conn:
            conn.execute("UPDATE publish_jobs SET attempts = ?, metadata_json = ? WHERE script_id = ?",
                         (attempts, json.dumps({"publish_failures": failures} if failures else {}), script_id))
    return script_id


def _cover(tmp_path: Path) -> str:
    cover = tmp_path / "cover.jpg"
    cover.write_bytes(b"\xff\xd8jpeg\xff\xd9")
    return str(cover)


def _now(settings: Settings) -> datetime:
    """The run's fixed clock: every check of a feature's pause uses it, never today's date."""

    return datetime(2026, 12, 9, 14, 0, tzinfo=settings.tzinfo)


def _publish(db: Database, settings: Settings, limit: int = 5, later: timedelta = timedelta(0)) -> dict:
    """One run's publish step, ``later`` after the fixed clock."""

    return publish_queue.publish_due_jobs(db, settings, now=_now(settings) + later, limit=limit)


def _records(db: Database, script_id: int) -> tuple[dict, str, dict]:
    with db.connect() as conn:
        job = conn.execute("SELECT status, metadata_json FROM publish_jobs WHERE script_id = ?", (script_id,)).fetchone()
        post = conn.execute("SELECT caption, metadata_json FROM published_posts WHERE script_id = ?", (script_id,)).fetchone()
    assert job[0] == "published"
    return json.loads(job[1]), post[0], json.loads(post[1])


def _health(db: Database) -> dict[str, tuple]:
    with db.connect() as conn:
        if not conn.execute("SELECT 1 FROM sqlite_master WHERE name = 'publish_feature_health'").fetchone():
            return {}  # created on first use
        rows = conn.execute("SELECT feature, consecutive_misses, last_result FROM publish_feature_health").fetchall()
    return {row[0]: (row[1], row[2]) for row in rows}


OPTIONAL = ("poll_attachment", "is_comment_prompt_used", "audio_configuration", "audio_name", "cover_url",
            "thumb_offset", "is_ai_generated", "trial_params")


def _optional(fields: dict) -> set[str]:
    return {key for key in OPTIONAL if key in fields}


def test_url_mode_posts_a_poll_with_its_cover_and_instagram_music(tmp_path: Path, monkeypatch, caplog) -> None:
    settings, db = _setup(tmp_path, monkeypatch)
    fake = _meta(monkeypatch, reads={
        "m1/poll_attachment": Reply({"poll_attachment": {"option_a": "Yes", "option_b": "No way", "total_votes": 0}}),
        "m1": Reply({"media_audio_type": "MUSIC", "id": "m1"}),
    })
    script_id = _job(db, tmp_path, 1, {"format": "chat", "addon": POLL},
                     {"format": "chat", "thumb_offset_ms": 300, "cover_path": _cover(tmp_path),
                      "music_plan": MUSIC, "music_source": "ig_audio"})
    caplog.set_level(logging.DEBUG)

    stats = _publish(db, settings)

    assert stats["published"] == 1 and stats["failed"] == 0
    (container,) = fake.sent
    assert _optional(container) == {"poll_attachment", "audio_configuration", "cover_url", "thumb_offset", "is_ai_generated"}
    assert container["caption"] == "Would you take this offer?\n\ncap 1"
    assert json.loads(container["poll_attachment"]) == {"option_a": "Yes", "option_b": "No way"}
    assert json.loads(container["audio_configuration"]) == {"audio_id": "a1", "audio_volume": 15, "video_volume": 100}
    assert container["cover_url"].startswith("https://media.example.com/reels/") and container["cover_url"].endswith("-cover.jpg")
    assert container["video_url"].endswith(".mp4")

    job_meta, caption, post_meta = _records(db, script_id)
    features = {"addon": "poll", "audio_id": "a1", "cover": True, "audio_name": False, "dropped": [], "refused": [],
                "suspected": [], "addon_verified": True, "audio_verified": True, "music_source": "ig_audio"}
    assert job_meta == {"features": features} and post_meta["features"] == features
    assert caption == "Would you take this offer?\n\ncap 1"
    assert _health(db) == {"poll": (0, "ok"), "ig_audio": (0, "ok"), "cover": (0, "ok")}
    assert TOKEN not in caplog.text


def test_direct_upload_posts_a_comment_prompt_named_with_the_original_audio(tmp_path: Path, monkeypatch) -> None:
    settings, db = _setup(tmp_path, monkeypatch, url_mode=False)
    fake = _meta(monkeypatch, reads={"m1/prompt_response": Reply({"data": []})})
    script_id = _job(db, tmp_path, 1, {"format": "chat", "addon": PROMPT},
                     {"format": "chat", "thumb_offset_ms": 300, "cover_path": _cover(tmp_path),
                      "music_plan": BED, "music_source": "bed"})

    assert _publish(db, settings)["published"] == 1

    (container,) = fake.sent
    assert container["upload_type"] == "resumable" and "video_url" not in container
    assert _optional(container) == {"is_comment_prompt_used", "audio_name", "thumb_offset", "is_ai_generated"}
    assert container["audio_name"] == "careerstacked • CS career tips"
    assert container["caption"] == "Which one would you pick?\n\ncap 1"
    assert fake.uploads == ["https://rupload.facebook.com/ig-api-upload/v24.0/c1"]
    job_meta, caption, _post_meta = _records(db, script_id)
    assert job_meta["features"] == {"addon": "comment_prompt", "audio_id": None, "cover": False, "audio_name": True,
                                    "dropped": [], "refused": [], "suspected": [], "addon_verified": True,
                                    "music_source": "bed"}
    assert caption.startswith("Which one would you pick?")
    assert _health(db) == {"comment_prompt": (0, "ok"), "audio_name": (0, "ok")}


@pytest.mark.parametrize("url_mode", [True, False])
def test_reels_without_new_metadata_post_as_before(tmp_path: Path, monkeypatch, url_mode: bool) -> None:
    settings, db = _setup(tmp_path, monkeypatch, url_mode=url_mode, original_audio_name="")
    fake = _meta(monkeypatch)
    script_id = _job(db, tmp_path, 1, {"format": "chat"}, {"format": "chat", "thumb_offset_ms": 300})

    assert _publish(db, settings)["published"] == 1

    (container,) = fake.sent
    assert _optional(container) == {"thumb_offset", "is_ai_generated"} and container["caption"] == "cap 1"
    assert fake.paths[-1] == "123/media_publish"  # nothing to read back
    job_meta, caption, _post_meta = _records(db, script_id)
    assert caption == "cap 1"
    assert job_meta["features"] == {"addon": None, "audio_id": None, "cover": False, "audio_name": False,
                                    "dropped": [], "refused": [], "suspected": []}


def test_by_default_reels_without_instagram_music_name_their_audio(tmp_path: Path, monkeypatch) -> None:
    settings, db = _setup(tmp_path, monkeypatch)
    fake = _meta(monkeypatch)
    _job(db, tmp_path, 1, {"format": "chat"}, {"format": "chat"})

    _publish(db, settings)

    assert fake.sent[0]["audio_name"] == "careerstacked • CS career tips"


@pytest.mark.parametrize(
    ("addon", "overrides", "paused", "reason"),
    [
        ({"type": "poll", "question": "Pick one", "options": ["Only one"]}, {}, False, "a poll needs 2 to 4 options"),
        ({"type": "poll", "question": "Pick one", "options": ["🔥", "💀"]}, {}, False, "poll option 1 has no letters or digits"),
        ({"type": "sticker"}, {}, False, "unknown addon type"),
        (POLL, {"caption_addons": False}, False, "caption add-ons are switched off"),
        (POLL, {}, True, "poll paused after repeated misses"),
    ],
)
def test_add_ons_that_cannot_go_out_are_recorded_and_never_block_the_post(
    tmp_path: Path, monkeypatch, addon, overrides, paused, reason
) -> None:
    settings, db = _setup(tmp_path, monkeypatch, **overrides)
    fake = _meta(monkeypatch)
    if paused:
        for _ in range(3):
            record_result(db, "poll", False, _now(settings))
    script_id = _job(db, tmp_path, 1, {"format": "chat", "addon": addon}, {"format": "chat"})

    assert _publish(db, settings)["published"] == 1

    assert "poll_attachment" not in fake.sent[0] and fake.sent[0]["caption"] == "cap 1"
    job_meta, caption, _post_meta = _records(db, script_id)
    assert job_meta["features"]["addon"] is None and job_meta["features"]["addon_skipped"] == reason
    assert caption == "cap 1"


def test_three_polls_meta_could_not_attach_pause_polls(tmp_path: Path, monkeypatch) -> None:
    settings, db = _setup(tmp_path, monkeypatch)
    fake = _meta(monkeypatch, publish_reply={"id": "m1", "caption_add_on_attachment_status": "POLL_CREATION_FAILURE"})
    ids = [_job(db, tmp_path, slot, {"format": "chat", "addon": POLL}, {"format": "chat"}) for slot in (1, 2, 3)]

    assert _publish(db, settings)["published"] == 3

    assert all("poll_attachment" in container for container in fake.sent)
    for script_id in ids:
        job_meta, _caption, post_meta = _records(db, script_id)
        assert job_meta["features"]["addon_verified"] is False
        assert post_meta["caption_add_on_attachment_status"] == "POLL_CREATION_FAILURE"
    # Measured on the run's own clock, so the test does not depend on today's date.
    assert not feature_enabled(db, "poll", _now(settings))
    assert not feature_enabled(db, "poll", _now(settings) + timedelta(days=6, hours=23))
    assert feature_enabled(db, "poll", _now(settings) + timedelta(days=7, minutes=1))

    late = _job(db, tmp_path, 4, {"format": "chat", "addon": POLL}, {"format": "chat"})
    _publish(db, settings)
    assert "poll_attachment" not in fake.sent[-1]
    assert _records(db, late)[0]["features"]["addon_skipped"] == "poll paused after repeated misses"


def test_music_meta_refuses_counts_as_a_miss_and_the_reel_goes_out_without_it(tmp_path: Path, monkeypatch) -> None:
    refusal = Reply({"error": {"type": "OAuthException", "code": 100, "message": "Invalid parameter: audio_configuration"}}, 400)
    settings, db = _setup(tmp_path, monkeypatch)
    fake = _meta(monkeypatch, containers=[refusal])
    script_id = _job(db, tmp_path, 1, {"format": "chat"},
                     {"format": "chat", "thumb_offset_ms": 300, "music_plan": MUSIC, "music_source": "ig_audio"})

    assert _publish(db, settings)["published"] == 1

    assert _optional(fake.sent[1]) == {"thumb_offset", "is_ai_generated"}  # no music, no audio name either
    features = _records(db, script_id)[0]["features"]
    # Rendered without the bed for the track, so it went out with neither.
    assert features["audio_id"] is None and features["dropped"] == ["audio"] and features["music_source"] == "none"
    assert _health(db) == {"ig_audio": (1, "miss")}


def test_a_last_resort_drop_does_not_count_against_the_add_on(tmp_path: Path, monkeypatch) -> None:
    unnamed = Reply({"error": {"type": "OAuthException", "code": 100, "message": "Invalid parameter"}}, 400)
    settings, db = _setup(tmp_path, monkeypatch)
    fake = _meta(monkeypatch, containers=[unnamed, unnamed])
    script_id = _job(db, tmp_path, 1, {"format": "chat", "addon": POLL}, {"format": "chat", "thumb_offset_ms": 300})

    assert _publish(db, settings)["published"] == 1

    assert _optional(fake.sent[1]) == {"thumb_offset", "is_ai_generated"}  # first without the new features
    assert _optional(fake.sent[2]) == {"is_ai_generated"}  # the voiced reel keeps its AI label
    features = _records(db, script_id)[0]["features"]
    assert features["refused"] == features["suspected"] == [] and "addon" in features["dropped"]  # that did not help
    assert _health(db) == {}  # unknown which field it was: nothing counted


def test_a_guess_that_did_not_help_is_not_counted_against_the_track(tmp_path: Path, monkeypatch) -> None:
    unnamed = Reply({"error": {"type": "OAuthException", "code": 100, "message": "Invalid parameter",
                               "error_subcode": 2207026}}, 400)
    settings, db = _setup(tmp_path, monkeypatch)
    fake = _meta(monkeypatch, containers=[unnamed, unnamed])
    script_id = _job(db, tmp_path, 1, {"format": "chat"},
                     {"format": "chat", "thumb_offset_ms": 300, "music_plan": MUSIC, "music_source": "ig_audio"})

    assert _publish(db, settings)["published"] == 1

    assert [_optional(sent) for sent in fake.sent] == [
        {"audio_configuration", "thumb_offset", "is_ai_generated"}, {"thumb_offset", "is_ai_generated"},
        {"is_ai_generated"}]
    features = _records(db, script_id)[0]["features"]
    assert features["refused"] == [] and features["audio_id"] is None
    assert _health(db) == {} and feature_enabled(db, "ig_audio", _now(settings))


def test_temporary_container_errors_keep_the_track_and_never_pause_music(tmp_path: Path, monkeypatch, caplog) -> None:
    # Meta's error table: "Create media fail, please try to re-create media" ... "Try again".
    temporary = Reply({"error": {"type": "OAuthException", "code": -1, "error_subcode": 2207032,
                                 "message": "Create media fail, please try to re-create media"}}, 400)
    created = Reply({"id": "c1", "uri": "https://rupload.facebook.com/ig-api-upload/v24.0/c1"})
    settings, db = _setup(tmp_path, monkeypatch)
    fake = _meta(monkeypatch, containers=[temporary, created] * 3, reads={"m1": Reply({"media_audio_type": "MUSIC"})})
    ids = [_job(db, tmp_path, slot, {"format": "chat"},
                {"format": "chat", "thumb_offset_ms": 300, "music_plan": MUSIC, "music_source": "ig_audio"})
           for slot in (1, 2, 3)]
    caplog.set_level(logging.DEBUG)

    assert _publish(db, settings)["published"] == 3

    assert len(fake.sent) == 6 and all("audio_configuration" in sent for sent in fake.sent)  # sent again unchanged
    for script_id in ids:
        features = _records(db, script_id)[0]["features"]
        assert features["audio_id"] == "a1" and features["dropped"] == [] and features["refused"] == []
    assert _health(db) == {"ig_audio": (0, "ok")}
    assert feature_enabled(db, "ig_audio", _now(settings))
    assert "retrying unchanged" in caplog.text and TOKEN not in caplog.text


def test_a_rate_limited_container_is_not_retried_and_blames_no_feature(tmp_path: Path, monkeypatch) -> None:
    limited = Reply({"error": {"type": "OAuthException", "code": 80002,
                               "message": "There have been too many calls to this Instagram account."}}, 400)
    settings, db = _setup(tmp_path, monkeypatch)
    fake = _meta(monkeypatch, containers=[limited])
    script_id = _job(db, tmp_path, 1, {"format": "chat", "addon": POLL},
                     {"format": "chat", "thumb_offset_ms": 300, "music_plan": MUSIC, "music_source": "ig_audio"})

    stats = _publish(db, settings)

    assert stats["published"] == 0 and stats["failed"] == 1
    assert len(fake.sent) == 1  # Meta says to stop calling; the next run tries again
    with db.connect() as conn:
        status, metadata = conn.execute("SELECT status, metadata_json FROM publish_jobs WHERE script_id = ?",
                                        (script_id,)).fetchone()
    # Checked against the newest posts for two days, like any failed try (it may have gone live).
    assert status == "ready" and json.loads(metadata) == {"publish_failures": 1,
                                                          "live_check_until": "2026-12-11T19:00:00+00:00"}
    assert _health(db) == {}


def test_a_lasting_temporary_error_fails_the_run_and_the_next_run_keeps_every_feature(tmp_path: Path, monkeypatch) -> None:
    temporary = Reply({"error": {"type": "OAuthException", "code": -1, "error_subcode": 2207032,
                                 "message": "Create media fail, please try to re-create media"}}, 400)
    settings, db = _setup(tmp_path, monkeypatch)
    fake = _meta(monkeypatch, containers=[temporary] * 3, reads={
        "m1/poll_attachment": Reply({"poll_attachment": {"option_a": "Yes"}}), "m1": Reply({"media_audio_type": "MUSIC"})})
    script_id = _job(db, tmp_path, 1, {"format": "chat", "addon": POLL},
                     {"format": "chat", "thumb_offset_ms": 300, "music_plan": MUSIC, "music_source": "ig_audio"})
    everything = {"poll_attachment", "audio_configuration", "thumb_offset", "is_ai_generated"}

    assert _publish(db, settings)["failed"] == 1
    assert [_optional(sent) for sent in fake.sent] == [everything] * 3  # never stripped for Meta's own trouble
    assert _health(db) == {}

    assert _publish(db, settings)["published"] == 1  # the next run
    assert _optional(fake.sent[-1]) == everything
    features = _records(db, script_id)[0]["features"]
    assert features["addon"] == "poll" and features["audio_id"] == "a1" and features["music_source"] == "ig_audio"


def test_a_poll_meta_refuses_without_naming_it_is_paused_while_the_rest_keep_going(tmp_path: Path, monkeypatch) -> None:
    refusal = Reply({"error": {"type": "OAuthException", "code": 10,
                               "message": "Application does not have permission for this action"}}, 400)
    settings, db = _setup(tmp_path, monkeypatch)
    fake = _meta(monkeypatch, refuse=lambda fields: refusal if "poll_attachment" in fields else None)
    polls = [_job(db, tmp_path, slot, {"format": "chat", **({"addon": POLL} if slot % 2 else {})},
                  {"format": "chat", "thumb_offset_ms": 300}) for slot in range(1, 6)][::2]  # poll, plain, poll, ...

    assert _publish(db, settings)["published"] == 5

    assert len(fake.sent) == 8  # each poll reel: refused once, then out
    assert all({"thumb_offset", "is_ai_generated"} <= _optional(sent) for sent in fake.sent)  # kept every time
    for script_id in polls:
        features = _records(db, script_id)[0]["features"]
        assert features["addon"] is None and features["suspected"] == ["audio_name", "addon"]
    # Each poll reel suspects both; the plain reels prove the audio name, so only the poll is paused.
    assert _health(db) == {"poll": (3, "miss"), "audio_name": (1, "miss")}
    assert not feature_enabled(db, "poll", _now(settings)) and feature_enabled(db, "audio_name", _now(settings))

    late = _job(db, tmp_path, 6, {"format": "chat", "addon": POLL}, {"format": "chat", "thumb_offset_ms": 300})
    _publish(db, settings)
    assert _optional(fake.sent[-1]) == {"audio_name", "thumb_offset", "is_ai_generated"} and len(fake.sent) == 9
    assert _records(db, late)[0]["features"]["addon_skipped"] == "poll paused after repeated misses"


def test_a_paused_cover_or_audio_name_is_left_out(tmp_path: Path, monkeypatch) -> None:
    settings, db = _setup(tmp_path, monkeypatch)
    fake = _meta(monkeypatch)
    for _ in range(3):
        record_result(db, "cover", False, _now(settings))
        record_result(db, "audio_name", False, _now(settings))
    script_id = _job(db, tmp_path, 1, {"format": "chat"},
                     {"format": "chat", "thumb_offset_ms": 300, "cover_path": _cover(tmp_path)})

    assert _publish(db, settings)["published"] == 1

    assert _optional(fake.sent[0]) == {"thumb_offset", "is_ai_generated"}
    features = _records(db, script_id)[0]["features"]
    assert features["cover_skipped"] == "cover paused after repeated misses"
    assert features["audio_name_skipped"] == "audio_name paused after repeated misses"


@pytest.mark.parametrize(
    ("case", "source"),
    [("attached", "ig_audio"), ("refused", "none"), ("missing_on_the_reel", "none"), ("left_out_after_failures", "none")],
)
def test_the_experiment_arm_is_the_music_the_reel_went_out_with(tmp_path: Path, monkeypatch, case, source) -> None:
    refusal = Reply({"error": {"type": "OAuthException", "code": 100, "message": "Invalid parameter",
                               "error_user_msg": "The audio is not available."}}, 400)
    settings, db = _setup(tmp_path, monkeypatch)
    _meta(monkeypatch, containers=[refusal] if case == "refused" else [],
          reads={"m1": Reply({"media_audio_type": "ORIGINAL_SOUND" if case == "missing_on_the_reel" else "MUSIC"})})
    failures = 2 if case == "left_out_after_failures" else 0
    script_id = _job(db, tmp_path, 1, {"format": "chat", "variant": {"music_source": "ig_audio", "voice_speed": 1.0}},
                     {"format": "chat", "thumb_offset_ms": 300, "music_plan": MUSIC, "music_source": "ig_audio"},
                     attempts=failures, failures=failures)

    assert _publish(db, settings)["published"] == 1

    job_meta, _caption, post_meta = _records(db, script_id)
    assert job_meta["features"]["music_source"] == post_meta["features"]["music_source"] == source
    # Rendered without the bed: a reel whose track did not attach is scored as neither arm.
    assert json.loads(db.script_by_id(script_id)["metadata_json"])["variant"] == {"music_source": source, "voice_speed": 1.0}


def test_a_track_meta_cannot_process_costs_the_post_nothing_and_leaves_today_s_list(tmp_path: Path, monkeypatch, caplog) -> None:
    from app.publishing.ig_audio import daily_tracks

    settings, db = _setup(tmp_path, monkeypatch, ig_audio_mode="always")
    monkeypatch.setattr(InstagramMetaPublisher, "trending_music", lambda self: [
        {"audio_id": "a1", "title": "Lofi Study Session", "display_artist": "Cafe Beats", "duration_in_ms": 60000},
        {"audio_id": "a2", "title": "Rainy Night Piano", "display_artist": "Cafe Beats", "duration_in_ms": 60000}])
    day = _now(settings).date()
    assert [track["audio_id"] for track in daily_tracks(settings, db, day)] == ["a1", "a2"]
    # Meta takes the track but cannot process it, from the URL or as the file itself.
    fake = _meta(monkeypatch, statuses=["ERROR", "ERROR", "FINISHED"])
    script_id = _job(db, tmp_path, 1, {"format": "chat", "variant": {"music_source": "ig_audio"}},
                     {"format": "chat", "thumb_offset_ms": 300, "music_plan": MUSIC, "music_source": "ig_audio"})
    caplog.set_level(logging.DEBUG)

    stats = _publish(db, settings)

    assert stats["published"] == 1 and stats["failed"] == 0  # out in the same run, not hours later
    first, second, third = fake.sent
    assert "audio_configuration" in first and "video_url" in first
    assert "audio_configuration" in second and second["upload_type"] == "resumable"
    assert _optional(third) == {"thumb_offset", "is_ai_generated"} and len(fake.uploads) == 2
    job_meta, _caption, _post = _records(db, script_id)
    assert "publish_failures" not in job_meta
    assert job_meta["features"]["refused"] == ["audio"] and job_meta["features"]["music_source"] == "none"
    assert _health(db) == {"ig_audio": (1, "miss")}
    assert [track["audio_id"] for track in daily_tracks(settings, db, day)] == ["a2"]  # no other reel gets it today
    assert TOKEN not in caplog.text


@pytest.mark.parametrize(("audio_type", "left"), [("ORIGINAL_SOUND", ["a2"]), ("MUSIC", ["a1", "a2"])])
def test_a_track_missing_from_the_published_reel_leaves_today_s_list(tmp_path: Path, monkeypatch, audio_type, left) -> None:
    from app.publishing.ig_audio import daily_tracks

    settings, db = _setup(tmp_path, monkeypatch, ig_audio_mode="always")
    monkeypatch.setattr(InstagramMetaPublisher, "trending_music", lambda self: [
        {"audio_id": "a1", "title": "Lofi Study Session", "display_artist": "Cafe Beats", "duration_in_ms": 60000},
        {"audio_id": "a2", "title": "Rainy Night Piano", "display_artist": "Cafe Beats", "duration_in_ms": 60000}])
    day = _now(settings).date()
    daily_tracks(settings, db, day)
    _meta(monkeypatch, reads={"m1": Reply({"media_audio_type": audio_type})})
    _job(db, tmp_path, 1, {"format": "chat"},
         {"format": "chat", "thumb_offset_ms": 300, "music_plan": MUSIC, "music_source": "ig_audio"})

    assert _publish(db, settings)["published"] == 1

    assert [track["audio_id"] for track in daily_tracks(settings, db, day)] == left  # a track that attached stays


def test_voice_free_reels_get_loud_music(tmp_path: Path, monkeypatch) -> None:
    settings, db = _setup(tmp_path, monkeypatch)
    fake = _meta(monkeypatch, reads={"m1": Reply({"media_audio_type": "MUSIC"})})
    _job(db, tmp_path, 1, {"format": "chat", "voice_mode": "none"}, {"format": "chat", "music_plan": MUSIC})

    _publish(db, settings)

    assert json.loads(fake.sent[0]["audio_configuration"]) == {"audio_id": "a1", "audio_volume": 100, "video_volume": 100}


@pytest.mark.parametrize(
    ("attempts", "failures", "expected", "skipped"),
    [
        # Requeued once because the rendered file was not on the runner: not a failed publish.
        (1, 0, {"poll_attachment", "audio_configuration", "cover_url", "thumb_offset", "is_ai_generated"}, {}),
        (2, 1, {"poll_attachment", "audio_configuration", "thumb_offset", "is_ai_generated"}, {}),
        (4, 2, {"thumb_offset", "is_ai_generated"},
         {"addon_skipped": "retry without new features", "audio_skipped": "retry without new features"}),
    ],
)
def test_retries_after_a_failed_publish_leave_out_the_newest_extras(
    tmp_path: Path, monkeypatch, attempts, failures, expected, skipped
) -> None:
    settings, db = _setup(tmp_path, monkeypatch)
    fake = _meta(monkeypatch, reads={"m1/poll_attachment": Reply({"poll_attachment": None}), "m1": Reply({})})
    script_id = _job(db, tmp_path, 1, {"format": "chat", "addon": POLL},
                     {"format": "chat", "thumb_offset_ms": 300, "cover_path": _cover(tmp_path), "music_plan": MUSIC},
                     attempts=attempts, failures=failures)

    _publish(db, settings)

    assert _optional(fake.sent[0]) == expected  # the cover only goes before any failure
    job_meta = _records(db, script_id)[0]
    assert {key: job_meta["features"][key] for key in skipped} == skipped
    assert job_meta.get("publish_failures", 0) == failures  # kept with the record


def _planned(db: Database, slot: int, script_meta: dict) -> int:
    """A planned script with a planned publish job, as the plan step leaves it."""

    when = datetime(2026, 12, 9, 12, slot).isoformat()
    topic = db.insert_content_topic(dict(
        day="2026-12-09", slot_index=slot, scheduled_at=when, category="interview_prep", hook_style="x",
        title=f"t{slot}", angle="a", company="c", source_item_ids=[], freshness_score=1.0))
    word = WORDS[slot]
    script_id = db.insert_script(dict(
        topic_id=topic, script_date="2026-12-09", scheduled_at=when, hook=f"hook {slot}", beats=[], cta="c",
        full_script=" ".join(f"{word}{n}" for n in range(40)), caption=f"cap {slot}", hashtags="", source_notes="",
        compliance_notes="", fact_status="ok", evidence=[], metadata=script_meta))
    db.create_publish_job(script_id, when, f"cap {slot}")
    return script_id


@pytest.mark.parametrize(("failed_ticks", "music", "poll", "cover"), [(0, True, True, True), (1, True, True, False),
                                                                       (2, False, False, False), (4, False, False, False)])
def test_retries_on_fresh_runners_count_only_real_failures(
    tmp_path: Path, monkeypatch, failed_ticks, music, poll, cover
) -> None:
    from app.models import RenderArtifact
    from app.workflows.render_batch import run_render_batch

    settings, db = _setup(tmp_path, monkeypatch, ig_audio_mode="always")
    monkeypatch.setattr(InstagramMetaPublisher, "trending_music", lambda self: [
        {"audio_id": "a1", "title": "Lofi Study Session", "display_artist": "Cafe Beats", "duration_in_ms": 60000}])
    beds: list[bool] = []

    def fake_render(local_settings, script_row, output_root):
        output_root.mkdir(parents=True, exist_ok=True)
        video, cover_jpg = output_root / f"{script_row['id']}.mp4", output_root / f"{script_row['id']}.jpg"
        video.write_bytes(b"x" * 100)
        cover_jpg.write_bytes(b"\xff\xd8jpeg\xff\xd9")
        beds.append(local_settings.music_bed)
        meta = json.loads(script_row["metadata_json"])
        return RenderArtifact(script_id=script_row["id"], provider="local", video_path=video, audio_path=video,
                              subtitle_path=video, duration_seconds=18.0, fallback_used=False,
                              metadata={"format": "chat", "thumb_offset_ms": 300, "cover_path": str(cover_jpg),
                                        "variant": meta.get("variant")})

    monkeypatch.setattr("app.workflows.render_batch.render_with_fallback", fake_render)
    monkeypatch.setattr("app.workflows.render_batch.validate_render", lambda *a, **k: SimpleNamespace(passed=True, issues=[]))
    fake = _meta(monkeypatch, reads={"m1/poll_attachment": Reply({"poll_attachment": {"option_a": "Yes"}}),
                                     "m1": Reply({"media_audio_type": "MUSIC"})})
    script_id = _planned(db, 1, {"format": "chat", "addon": POLL, "variant": {"music_db": -30}})

    def tick(container_status: str) -> dict:
        """One scheduled run on a fresh runner: render, publish, and on missing media render and publish again."""

        fake.status = container_status
        for leftover in (tmp_path / "output").rglob("*.mp4"):
            leftover.unlink()  # files from an earlier runner are gone
        run_render_batch(db, settings, count=1, run_date=date(2026, 12, 9))
        stats = _publish(db, settings)
        if stats["missing_media"]:
            run_render_batch(db, settings, count=1, run_date=date(2026, 12, 9))
            stats = _publish(db, settings)
        return stats

    run_render_batch(db, settings, count=1, run_date=date(2026, 12, 9))  # rendered by an earlier runner
    for _ in range(failed_ticks):
        assert tick("ERROR")["failed"] == 1  # Meta could not process the container
    assert tick("FINISHED")["published"] == 1

    container = fake.sent[-1]
    assert ("audio_configuration" in container) is music and ("poll_attachment" in container) is poll
    assert ("cover_url" in container) is cover
    assert beds[-1] is (not music)  # a reel without Instagram music always has the generated bed
    job_meta, _caption, _post = _records(db, script_id)
    assert job_meta.get("publish_failures", 0) == failed_ticks
    assert job_meta["features"]["audio_id"] == ("a1" if music else None)
    assert "audio_skipped" not in job_meta["features"]
    variant = json.loads(db.script_by_id(script_id)["metadata_json"])["variant"]
    assert variant["music_source"] == ("ig_audio" if music else "bed")
    with db.connect() as conn:
        attempts = conn.execute("SELECT attempts FROM publish_jobs WHERE script_id = ?", (script_id,)).fetchone()[0]
    assert attempts > failed_ticks + 1  # requeues for missing media still count as attempts


@pytest.mark.parametrize(("failures", "attempts", "status"),
                         [(0, 0, "ready"), (3, 7, "ready"), (4, 4, "failed"), (1, 9, "failed")])
def test_a_reel_is_failed_for_good_after_5_failed_publishes_or_10_attempts(
    tmp_path: Path, monkeypatch, failures, attempts, status
) -> None:
    settings, db = _setup(tmp_path, monkeypatch)
    _meta(monkeypatch, statuses=["ERROR"] * 3)
    script_id = _job(db, tmp_path, 1, {"format": "chat"}, {"format": "chat"}, attempts=attempts, failures=failures)

    assert _publish(db, settings)["failed"] == 1

    with db.connect() as conn:
        row = conn.execute("SELECT status, attempts, metadata_json FROM publish_jobs WHERE script_id = ?",
                           (script_id,)).fetchone()
    assert (row[0], row[1], json.loads(row[2])["publish_failures"]) == (status, attempts + 1, failures + 1)


def test_dry_run_records_the_planned_features_without_any_network(tmp_path: Path, monkeypatch) -> None:
    settings, db = _setup(tmp_path, monkeypatch, dry_run=True)

    def no_network(*args, **kwargs):
        raise AssertionError("dry runs make no network calls")

    monkeypatch.setattr(requests.Session, "request", no_network)
    script_id = _job(db, tmp_path, 1, {"format": "chat", "addon": POLL},
                     {"format": "chat", "cover_path": _cover(tmp_path), "music_plan": MUSIC})

    assert _publish(db, settings)["published"] == 1

    job_meta, caption, post_meta = _records(db, script_id)
    assert post_meta["mode"] == "dry_run"
    assert job_meta["features"] == {"addon": "poll", "audio_id": "a1", "cover": True, "audio_name": False,
                                    "dropped": [], "refused": [], "suspected": [], "music_source": "ig_audio"}
    assert caption == "Would you take this offer?\n\ncap 1"
    assert _health(db) == {}  # only live posts count


def test_carousels_are_unchanged(tmp_path: Path, monkeypatch) -> None:
    settings, db = _setup(tmp_path, monkeypatch)
    fake = _meta(monkeypatch)  # answers the duplicate check before posting
    slide = tmp_path / "slide.jpg"
    slide.write_bytes(b"jpg")
    seen = []
    monkeypatch.setattr(InstagramMetaPublisher, "publish_carousel",
                        lambda self, slides, caption, slug: seen.append(caption) or {"instagram_media_id": "m9"})
    monkeypatch.setattr(InstagramMetaPublisher, "publish_reel", lambda self, *a, **k: pytest.fail("not a reel"))
    script_id = _job(db, tmp_path, 1, {"format": "carousel", "addon": POLL},
                     {"format": "carousel", "slides": [str(slide)] * 3, "cover_path": _cover(tmp_path)},
                     category="jobs_roundup")

    assert _publish(db, settings)["published"] == 1

    assert seen == ["cap 1"] and fake.media_reads == 1
    job_meta, caption, post_meta = _records(db, script_id)
    assert job_meta == {} and caption == "cap 1" and post_meta == {"instagram_media_id": "m9"}


def test_a_broken_extras_step_still_posts_the_reel(tmp_path: Path, monkeypatch) -> None:
    settings, db = _setup(tmp_path, monkeypatch, original_audio_name="")
    fake = _meta(monkeypatch)

    def broken(*args, **kwargs):
        raise KeyError("boom")

    monkeypatch.setattr(publish_queue, "_reel_extras", broken)
    script_id = _job(db, tmp_path, 1, {"format": "chat", "addon": POLL}, {"format": "chat", "thumb_offset_ms": 300})

    assert _publish(db, settings)["published"] == 1

    assert _optional(fake.sent[0]) == {"thumb_offset", "is_ai_generated"}
    assert _records(db, script_id)[0]["features"]["extras_error"] == "KeyError"


def test_failed_reads_and_refusals_leak_no_token_or_text(tmp_path: Path, monkeypatch, caplog) -> None:
    settings, db = _setup(tmp_path, monkeypatch)
    leaky = requests.ConnectionError(f"https://graph.facebook.com/v24.0/m1?access_token={TOKEN}")
    refusal = Reply({"error": {"type": "OAuthException", "code": 100, "message": "Invalid parameter",
                               "error_subcode": 2207105, "error_user_msg": "The prompt could not be added."}}, 400)
    fake = _meta(monkeypatch, containers=[refusal], reads={"m1": leaky})
    script_id = _job(db, tmp_path, 1, {"format": "chat", "addon": PROMPT},
                     {"format": "chat", "music_plan": MUSIC})
    caplog.set_level(logging.DEBUG)

    assert _publish(db, settings)["published"] == 1

    assert "is_comment_prompt_used" in fake.sent[0] and "is_comment_prompt_used" not in fake.sent[1]
    features = _records(db, script_id)[0]["features"]
    assert features["dropped"] == ["addon"] and features["audio_verified"] is None
    assert TOKEN not in caplog.text and "Which one would you pick" not in caplog.text
    with db.connect() as conn:
        stored = " ".join(str(value) for row in conn.execute("SELECT * FROM publish_jobs") for value in row)
    assert TOKEN not in stored


def test_a_reel_meta_cannot_fetch_from_its_url_goes_out_in_the_same_run(tmp_path: Path, monkeypatch) -> None:
    # The 2207077 case: the tunnel did not answer, so Meta's container failed. The file goes directly.
    settings, db = _setup(tmp_path, monkeypatch)
    fake = _meta(monkeypatch, statuses=["ERROR", "FINISHED"])
    script_id = _job(db, tmp_path, 1, {"format": "chat"}, {"format": "chat", "thumb_offset_ms": 300})

    stats = _publish(db, settings)

    assert stats["published"] == 1 and stats["failed"] == 0
    first, second = fake.sent
    assert "video_url" in first and second["upload_type"] == "resumable" and len(fake.uploads) == 1
    job_meta, _caption, _post = _records(db, script_id)
    assert "publish_failures" not in job_meta
    assert job_meta["features"]["refused"] == [] and job_meta["features"]["suspected"] == []
