"""The AI label is pinned on every reel with a synthetic voice (GROWTH_PLAN.md §13.1 #2, §6.6).

The optional-field fallback may leave out anything else, never the label. When Meta refuses a
container that carries only the required fields and the label, the reel is not published: it
goes back to ready with the refusal counted, and after three refusals it is failed for good.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest
import requests

from app.publishing import publish_queue
from app.publishing.publish_queue import AI_LABEL_MAX_REFUSALS, ai_label_required
from tests.test_publish_v2 import TOKEN, Reply, _job, _meta, _optional, _publish, _records, _setup

VOICED = {"format": "chat", "tts_engine": "kokoro:af_heart", "voice_mode": "tts"}
VOICE_FREE = {"format": "chat", "tts_engine": "none", "voice_mode": "none"}
UNNAMED = {"error": {"type": "OAuthException", "code": 100, "message": "Invalid parameter"}}


def _refuse_label(data: dict):
    return Reply(UNNAMED, 400) if "is_ai_generated" in data else None


def _job_row(db, script_id: int) -> dict:
    with db.connect() as conn:
        row = conn.execute("SELECT status, attempts, last_error, metadata_json FROM publish_jobs WHERE script_id = ?",
                           (script_id,)).fetchone()
    return {"status": row[0], "attempts": row[1], "last_error": row[2], "meta": json.loads(row[3] or "{}")}


def _posts(db) -> int:
    with db.connect() as conn:
        return conn.execute("SELECT COUNT(*) FROM published_posts").fetchone()[0]


@pytest.mark.parametrize(
    ("render_meta", "pinned"),
    [
        ({"tts_engine": "kokoro:af_heart", "voice_mode": "tts"}, True),
        ({"tts_engine": "gemini:Laomedeia"}, True),
        ({"voice_mode": "tts"}, True),
        ({"tts_engine": "silent", "voice_mode": "tts"}, True),
        ({"tts_engine": "none", "voice_mode": "tts"}, True),  # a voice mode other than none still counts
        ({}, True),  # a render that records nothing is treated as voiced
        ({"tts_engine": "none", "voice_mode": "none"}, False),
        ({"tts_engine": "", "voice_mode": "none"}, False),
        ({"voice_mode": "NONE"}, False),
    ],
)
def test_a_synthetic_voice_pins_the_label(render_meta: dict, pinned: bool) -> None:
    assert ai_label_required(render_meta) is pinned


def test_a_refused_label_holds_the_reel_and_three_refusals_fail_it_for_good(tmp_path: Path, monkeypatch) -> None:
    settings, db = _setup(tmp_path, monkeypatch)
    fake = _meta(monkeypatch, refuse=_refuse_label)
    script_id = _job(db, tmp_path, 1, {"format": "chat", "addon": {"type": "poll", "question": "Q?",
                                                                    "options": ["Yes", "No"]}},
                     {**VOICED, "thumb_offset_ms": 300})

    stats = _publish(db, settings)

    assert stats["published"] == 0 and stats["failed"] == 1 and stats["ai_label_refused"] == 1
    assert "is_ai_generated" in stats["errors"][0] and TOKEN not in stats["errors"][0]
    assert all(sent.get("is_ai_generated") == "true" for sent in fake.sent)  # never sent without it
    assert _optional(fake.sent[-1]) == {"is_ai_generated"}  # everything else went first
    assert "123/media_publish" not in fake.paths and _posts(db) == 0
    row = _job_row(db, script_id)
    assert row["status"] == "ready" and row["meta"]["ai_label_refusals"] == 1 and row["meta"]["publish_failures"] == 1
    assert "1 of 3" in row["last_error"]

    assert _publish(db, settings)["ai_label_refused"] == 1
    assert _job_row(db, script_id)["status"] == "ready"
    assert _job_row(db, script_id)["meta"]["ai_label_refusals"] == 2

    stats = _publish(db, settings)
    row = _job_row(db, script_id)
    assert stats["ai_label_refused"] == 1 and AI_LABEL_MAX_REFUSALS == 3
    assert row["status"] == "failed" and row["meta"]["ai_label_refusals"] == 3 and row["attempts"] == 3
    assert "not tried again" in row["last_error"]
    assert "123/media_publish" not in fake.paths and _posts(db) == 0

    fake.sent.clear()
    assert _publish(db, settings)["published"] == 0 and fake.sent == []  # failed jobs are not retried


@pytest.mark.parametrize(("attempts", "failures", "status"), [(4, 2, "ready"), (9, 1, "failed"), (6, 4, "failed")])
def test_a_label_refusal_counts_against_the_same_budget_as_any_failed_publish(
    tmp_path: Path, monkeypatch, attempts: int, failures: int, status: str
) -> None:
    # A retry on a fresh runner spends an attempt on a requeue for the missing file first, so
    # attempts run ahead of real tries: the hold fails a reel on 5 failed publishes (or 10
    # attempts), like the generic path, not on 5 attempts.
    settings, db = _setup(tmp_path, monkeypatch)
    _meta(monkeypatch, refuse=_refuse_label)
    script_id = _job(db, tmp_path, 1, {"format": "chat"}, {**VOICED, "thumb_offset_ms": 300},
                     attempts=attempts, failures=failures)

    assert _publish(db, settings)["ai_label_refused"] == 1

    row = _job_row(db, script_id)
    assert (row["status"], row["attempts"], row["meta"]["publish_failures"], row["meta"]["ai_label_refusals"]) == (
        status, attempts + 1, failures + 1, 1)


def test_a_voice_free_reel_may_go_out_without_the_label(tmp_path: Path, monkeypatch) -> None:
    settings, db = _setup(tmp_path, monkeypatch, label_ai_generated=True)  # the optional label, when switched on
    fake = _meta(monkeypatch, refuse=_refuse_label)
    script_id = _job(db, tmp_path, 1, {"format": "chat"}, {**VOICE_FREE, "thumb_offset_ms": 300})

    assert _publish(db, settings)["published"] == 1

    assert "is_ai_generated" in fake.sent[0] and "is_ai_generated" not in fake.sent[-1]
    _job_meta, _caption, post = _records(db, script_id)
    assert post["ai_label_sent"] is False and post["ai_label_read"] is None
    assert fake.label_reads == []  # nothing to read back


def test_voiced_reels_carry_the_label_even_with_the_setting_off(tmp_path: Path, monkeypatch) -> None:
    settings, db = _setup(tmp_path, monkeypatch, label_ai_generated=False)
    fake = _meta(monkeypatch)
    voiced = _job(db, tmp_path, 1, {"format": "chat"}, VOICED)
    quiet = _job(db, tmp_path, 2, {"format": "chat"}, VOICE_FREE)

    assert _publish(db, settings)["published"] == 2

    assert [sent.get("is_ai_generated") for sent in fake.sent] == ["true", None]
    assert _records(db, voiced)[2]["ai_label_sent"] is True
    assert _records(db, quiet)[2]["ai_label_sent"] is False


@pytest.mark.parametrize(
    ("label_reply", "read"),
    [
        (Reply({"is_ai_generated": True, "id": "m1"}), True),
        (Reply({"is_ai_generated": "true", "id": "m1"}), True),
        (Reply({"is_ai_generated": False, "id": "m1"}), False),
        (Reply({"id": "m1"}), None),  # the API does not return the field
        (Reply({"error": {"code": 100, "message": "Tried accessing nonexisting field (is_ai_generated)"}}, 400), None),
        (requests.ConnectionError("reset"), None),
    ],
)
def test_the_post_records_the_label_sent_and_meta_s_read_back(tmp_path: Path, monkeypatch, label_reply, read) -> None:
    settings, db = _setup(tmp_path, monkeypatch)
    fake = _meta(monkeypatch, label_reply=label_reply)
    script_id = _job(db, tmp_path, 1, {"format": "chat"}, VOICED)

    assert _publish(db, settings)["published"] == 1  # a read-back never fails the publish

    _job_meta, _caption, post = _records(db, script_id)
    assert post["ai_label_sent"] is True and post["ai_label_read"] is read
    assert fake.label_reads == ["m1"]


def test_temporary_errors_on_the_label_only_container_are_not_label_refusals(tmp_path: Path, monkeypatch) -> None:
    transient = Reply({"error": {"type": "OAuthException", "code": 2, "message": "Service temporarily unavailable"}}, 400)
    settings, db = _setup(tmp_path, monkeypatch, original_audio_name="")
    fake = _meta(monkeypatch, containers=[transient, transient, transient])
    script_id = _job(db, tmp_path, 1, {"format": "chat"}, VOICED)

    stats = _publish(db, settings)

    assert stats["failed"] == 1 and "ai_label_refused" not in stats
    assert len(fake.sent) == 3 and all(_optional(sent) == {"is_ai_generated"} for sent in fake.sent)
    row = _job_row(db, script_id)
    assert row["status"] == "ready" and "ai_label_refusals" not in row["meta"]


def test_a_label_named_in_meta_s_error_is_still_never_dropped(tmp_path: Path, monkeypatch) -> None:
    named = Reply({"error": {"type": "OAuthException", "code": 100, "message": "Invalid parameter: is_ai_generated"}}, 400)
    settings, db = _setup(tmp_path, monkeypatch, original_audio_name="")
    fake = _meta(monkeypatch, refuse=lambda data: named if "is_ai_generated" in data else None)
    script_id = _job(db, tmp_path, 1, {"format": "chat"}, {**VOICED, "thumb_offset_ms": 300})

    assert _publish(db, settings)["ai_label_refused"] == 1

    assert [_optional(sent) for sent in fake.sent] == [{"thumb_offset", "is_ai_generated"}, {"is_ai_generated"}]
    assert _job_row(db, script_id)["status"] == "ready"


def test_the_health_issue_explains_a_label_refusal() -> None:
    path = Path(__file__).resolve().parents[1] / "scripts" / "health_issue.py"
    spec = importlib.util.spec_from_file_location("health_issue_ai_label", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    error = ("Reel not published: Meta refused its container even with only the required fields and "
             "is_ai_generated, and a reel never goes out without is_ai_generated. (AI label refusal 1 of 3)")

    published, failed, errors = module.publish_summary({"publish": {"published": 0, "failed": 1, "errors": [error]}})

    assert (published, failed) == (0, 1)  # so the posting-broken issue opens
    assert "AI label" in module.advice(errors, False) and "token" not in module.advice(errors, False).lower()
    assert "access token" in module.advice(["Meta API 400: OAuthException 190: Error validating access token"], False)


def test_publish_queue_exports_the_refusal_limit() -> None:
    assert publish_queue.AI_LABEL_MAX_REFUSALS == 3



def test_voice_free_reels_carry_no_label_by_default(tmp_path: Path, monkeypatch) -> None:
    settings, db = _setup(tmp_path, monkeypatch)
    assert settings.label_ai_generated is False
    fake = _meta(monkeypatch)
    voiced = _job(db, tmp_path, 1, {"format": "chat"}, VOICED)
    quiet = _job(db, tmp_path, 2, {"format": "pov"}, VOICE_FREE)
    assert _publish(db, settings)["published"] == 2
    assert [sent.get("is_ai_generated") for sent in fake.sent] == ["true", None]
    assert _records(db, voiced)[2]["ai_label_sent"] is True and _records(db, quiet)[2]["ai_label_sent"] is False
