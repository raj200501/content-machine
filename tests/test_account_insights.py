"""The daily account read: followers and reach by follower / non-follower (Graph API mocked)."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from app.publishing import account_insights
from app.publishing.account_insights import account_history, collect_account_daily
from app.publishing.instagram_meta import InstagramMetaPublisher, MetaAPIError
from tests.learning_data import live_settings, new_db

SECRET = "EAAG-not-a-real-token"
PROFILE = {"followers_count": 412, "follows_count": 9, "media_count": 140, "id": "17841400000000000"}
REACH = {
    "data": [{
        "name": "reach", "period": "day", "title": "Accounts reached",
        "total_value": {"value": 900, "breakdowns": [{"dimension_keys": ["follow_type"], "results": [
            {"dimension_values": ["FOLLOWER"], "value": 180},
            {"dimension_values": ["NON_FOLLOWER"], "value": 700},
            {"dimension_values": ["UNKNOWN"], "value": 20},
        ]}]},
        "id": "17841400000000000/insights/reach/day",
    }],
    "paging": {"next": f"https://graph.facebook.com/v24.0/17841400000000000/insights?access_token={SECRET}"},
}
VIEWS = {"data": [{"name": "views", "period": "day", "total_value": {"value": 2500}}]}


def _serve(monkeypatch, answers: dict) -> list[tuple[str, dict]]:
    asked: list[tuple[str, dict]] = []

    def fake_request(self, method, path, **kwargs):
        params = dict(kwargs["params"])
        asked.append((path, params))
        key = "profile" if "fields" in params else params["metric"]
        answer = answers[key]
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(InstagramMetaPublisher, "publish_credentials", lambda self: (SECRET, "17841400000000000"))
    monkeypatch.setattr(InstagramMetaPublisher, "_request", fake_request)
    return asked


def _when(tmp_path: Path) -> datetime:
    return datetime(2026, 12, 10, 8, 2, tzinfo=live_settings(tmp_path).tzinfo)


def test_reads_followers_and_reach_by_follow_type(monkeypatch, tmp_path: Path) -> None:
    db = new_db(tmp_path)
    asked = _serve(monkeypatch, {"profile": PROFILE, "reach": REACH, "views": VIEWS})
    stats = collect_account_daily(db, live_settings(tmp_path), _when(tmp_path))
    assert stats == {"saved": 1, "values": 8, "followers": 412}

    paths = [path for path, _ in asked]
    assert paths == ["17841400000000000", "17841400000000000/insights", "17841400000000000/insights"]
    assert asked[0][1]["fields"] == "followers_count,follows_count,media_count"
    reach_params, views_params = asked[1][1], asked[2][1]
    assert {key: reach_params[key] for key in ("metric", "period", "metric_type", "breakdown")} == {
        "metric": "reach", "period": "day", "metric_type": "total_value", "breakdown": "follow_type"}
    assert views_params["metric"] == "views" and "breakdown" not in views_params

    (row,) = account_history(db)
    assert row == {"date": "2026-12-10", "followers_count": 412, "follows_count": 9, "media_count": 140, "reach": 900,
                   "reach_follower": 180, "reach_non_follower": 700, "views": 2500}


def test_one_refused_read_keeps_the_others_and_nothing_secret_is_stored(monkeypatch, tmp_path: Path) -> None:
    db = new_db(tmp_path)
    refused = MetaAPIError("Meta API 400 on insights: OAuthException 100: (#100) breakdown not supported", code=100)
    _serve(monkeypatch, {"profile": PROFILE, "reach": refused, "views": VIEWS})
    stats = collect_account_daily(db, live_settings(tmp_path), _when(tmp_path))
    assert stats["saved"] == 1 and stats["errors"] == {"reach": "code 100"}
    (row,) = account_history(db)
    assert row["followers_count"] == 412 and row["views"] == 2500 and row["reach"] is None

    _serve(monkeypatch, {"profile": PROFILE, "reach": REACH, "views": VIEWS})
    collect_account_daily(db, live_settings(tmp_path), _when(tmp_path))
    with db.connect() as conn:
        raw = conn.execute("SELECT raw_json FROM account_daily").fetchone()[0]
    assert SECRET not in raw and "paging" not in raw and "graph.facebook.com" not in raw
    assert SECRET not in repr(stats)


def test_a_second_read_on_the_same_day_never_blanks_a_value(monkeypatch, tmp_path: Path) -> None:
    db = new_db(tmp_path)
    _serve(monkeypatch, {"profile": PROFILE, "reach": REACH, "views": VIEWS})
    collect_account_daily(db, live_settings(tmp_path), _when(tmp_path))
    _serve(monkeypatch, {"profile": RuntimeError("timeout"), "reach": {"data": []}, "views": {"data": []}})
    stats = collect_account_daily(db, live_settings(tmp_path), _when(tmp_path))
    assert stats["saved"] == 0 and stats["errors"] == {"profile": "RuntimeError", "reach": "empty", "views": "empty"}
    (row,) = account_history(db)
    assert row["followers_count"] == 412 and row["reach_non_follower"] == 700


def test_breakdown_without_a_total_is_summed() -> None:
    payload = {"data": [{"name": "reach", "total_value": {"breakdowns": [{"results": [
        {"dimension_values": ["follower"], "value": 30}, {"dimension_values": ["NON_FOLLOWER"], "value": 70}]}]}}]}
    assert account_insights._total(payload, "reach") == {"reach:FOLLOWER": 30, "reach:NON_FOLLOWER": 70, "reach": 100}
    assert account_insights._total({"data": []}, "reach") == {}


def test_no_calls_in_dry_run_or_without_a_token(monkeypatch, tmp_path: Path) -> None:
    db = new_db(tmp_path)
    asked = _serve(monkeypatch, {})
    assert collect_account_daily(db, live_settings(tmp_path, dry_run=True), _when(tmp_path))["skipped"] == 1
    assert collect_account_daily(db, live_settings(tmp_path, instagram_access_token=""), _when(tmp_path))["skipped"] == 1
    assert asked == [] and account_history(db) == []
