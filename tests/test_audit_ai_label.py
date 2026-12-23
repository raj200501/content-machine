"""scripts/audit_ai_label.py: a read-only, by-hand list of live reels without the AI label."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

from tests.test_publish_v2 import _job, _setup

ROOT = Path(__file__).resolve().parents[1]


def _audit():
    spec = importlib.util.spec_from_file_location("audit_ai_label", ROOT / "scripts" / "audit_ai_label.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_it_refuses_to_run_in_ci(monkeypatch) -> None:
    audit = _audit()
    assert audit.refuse_in_ci({"GITHUB_ACTIONS": "true"})
    assert audit.refuse_in_ci({"CI": "1"})
    assert audit.refuse_in_ci({}) == "" and audit.refuse_in_ci({"CI": "false"}) == ""

    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.setattr("requests.Session.request", lambda *a, **k: pytest.fail("no call in CI"))
    assert audit.main([]) == 2


def test_no_workflow_runs_it() -> None:
    for workflow in (ROOT / ".github" / "workflows").glob("*.yml"):
        assert "audit_ai_label" not in workflow.read_text(), workflow.name


def test_reels_are_listed_page_by_page_with_the_cursor_only() -> None:
    audit = _audit()
    calls = []
    pages = {
        "": {"data": [{"id": "1", "media_product_type": "REELS", "timestamp": "2026-12-20T10:00:00+0000"},
                      {"id": "2", "media_product_type": "FEED"}],
             "paging": {"cursors": {"after": "c1"}, "next": "https://graph.facebook.com/next?access_token=SECRET"}},
        "c1": {"data": [{"id": "3", "media_product_type": "REELS"}], "paging": {"cursors": {"before": "c1"}}},
    }

    def fetch(path, params):
        calls.append((path, dict(params)))
        if "is_ai_generated" in params["fields"]:
            return None  # Meta refuses the field
        return pages[params.get("after", "")]

    reels, has_field = audit.list_reels(fetch, "123", None)

    assert [reel["id"] for reel in reels] == ["1", "3"] and has_field is False
    assert [params.get("after") for _path, params in calls[1:]] == [None, "c1"]
    assert all(path == "123/media" and "SECRET" not in str(params) for path, params in calls)

    limited, _ = audit.list_reels(fetch, "123", 1)
    assert [reel["id"] for reel in limited] == ["1"]


def test_a_listing_meta_will_not_answer_stops_with_a_message() -> None:
    audit = _audit()
    with pytest.raises(RuntimeError, match="did not list"):
        audit.list_reels(lambda path, params: None, "123", None)


def test_reels_are_sorted_by_what_meta_or_the_state_database_says(tmp_path: Path, monkeypatch) -> None:
    audit = _audit()
    settings, db = _setup(tmp_path, monkeypatch)
    sent = _job(db, tmp_path, 1, {"format": "chat"}, {"tts_engine": "kokoro:af_heart", "voice_mode": "tts"})
    not_sent = _job(db, tmp_path, 2, {"format": "chat"}, {"tts_engine": "none", "voice_mode": "none"})
    dropped = _job(db, tmp_path, 3, {"format": "chat"}, {"tts_engine": "kokoro:af_heart"})
    for script_id, media_id, meta in (
        (sent, "m1", {"mode": "live", "ai_label_sent": True}),
        (not_sent, "m2", {"mode": "live", "ai_label_sent": False}),
        (dropped, "m3", {"mode": "live", "features": {"dropped": ["audio", "ai_label"]}}),
    ):
        db.insert_published_post(publish_job_id=script_id, script_id=script_id, instagram_media_id=media_id,
                                 caption="c", hook="h", script_hash=f"hash-{media_id}", metadata=meta)

    records = audit.db_records(Path(settings.database_path))
    assert records["m1"] == {"sent": True, "voice_free": False}
    assert records["m2"] == {"sent": False, "voice_free": True}
    assert records["m3"]["sent"] is False

    reels = [{"id": media_id, "timestamp": "2026-12-20T10:00:00+0000", "permalink": f"https://ig/{media_id}"}
             for media_id in ("m1", "m2", "m3", "m4")]
    groups = audit.classify(reels, records, api_has_field=False)
    assert [e["id"] for e in groups["labelled"]] == ["m1"]
    assert [e["id"] for e in groups["lacking"]] == ["m2", "m3"]
    assert [e["id"] for e in groups["unconfirmed"]] == ["m4"]

    # Meta's own answer, where the listing carries it, wins over the records.
    with_field = [{**reels[0], "is_ai_generated": False}, {**reels[3], "is_ai_generated": "true"}]
    groups = audit.classify(with_field, records, api_has_field=True)
    assert [e["id"] for e in groups["lacking"]] == ["m1"] and [e["id"] for e in groups["labelled"]] == ["m4"]

    text = audit.report(audit.classify(reels, records, api_has_field=False), api_has_field=False)
    assert "Reels without the AI label (2)" in text and "voice-free" in text
    assert "4 reels checked, 1 labelled, 2 without the label, 1 unconfirmed" in text


def test_a_missing_database_gives_no_records(tmp_path: Path) -> None:
    assert _audit().db_records(tmp_path / "nothing.db") == {}
