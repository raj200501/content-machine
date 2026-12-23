"""Token hold mode (GROWTH_PLAN.md §13.1 #7): when Meta rejects the access token, hold.

Rendering and publishing stop while ingestion and reports go on, one alert goes out a day,
and a token that works again (checked through data_access_expires_at) lifts the hold.
"""

from __future__ import annotations

import importlib.util
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import requests

from app.publishing import insights, token_health, trends
from app.publishing.instagram_meta import InstagramMetaPublisher, MetaAPIError
from app.publishing.token_health import is_token_error, read_hold
from app.workflows import automation_tick
from tests.learning_data import live_settings, new_db
from tests.test_publish_v2 import TOKEN, Reply, _job, _meta, _publish, _setup

ROOT = Path(__file__).resolve().parents[1]
FUTURE = int(datetime(2027, 3, 1, tzinfo=timezone.utc).timestamp())
PAST = int(datetime(2026, 12, 1, tzinfo=timezone.utc).timestamp())


def _graph_error(code: int, subcode: int | None = None, message: str = "Error validating access token") -> Reply:
    error = {"type": "OAuthException", "code": code, "message": message}
    if subcode:
        error["error_subcode"] = subcode
    return Reply({"error": error}, 400)


@pytest.mark.parametrize(
    ("code", "subcode", "holds"),
    [
        (190, None, True), (190, 463, True), (190, 460, True), (190, 458, True), (190, 492, True),
        (190, 2069032, True), (102, None, True),
        (10, None, False), (200, None, False), (100, 463, False), (4, None, False), (17, None, False),
        (32, 460, False), (None, 190, False), (None, None, False),
    ],
)
def test_only_the_token_codes_hold(code, subcode, holds) -> None:
    assert is_token_error(MetaAPIError("x", code=code, subcode=subcode)) is holds


def test_other_kinds_of_error_never_hold() -> None:
    assert not is_token_error(RuntimeError("OAuthException 190"))
    assert not is_token_error(requests.HTTPError("Meta API 500: 190"))
    assert not is_token_error(TimeoutError("190"))


def test_a_rejected_token_starts_the_hold_without_counting_a_failure(tmp_path: Path, monkeypatch) -> None:
    settings, db = _setup(tmp_path, monkeypatch)
    fake = _meta(monkeypatch, containers=[_graph_error(190, 463)])
    first = _job(db, tmp_path, 1, {"format": "chat"}, {"format": "chat"})
    _job(db, tmp_path, 2, {"format": "chat"}, {"format": "chat"})

    stats = _publish(db, settings, limit=2)

    assert stats["token_hold"] == {"code": 190, "subcode": 463}
    assert stats["failed"] == 0 and stats["published"] == 0 and "errors" not in stats
    assert len(fake.sent) == 1  # the second reel was not tried with the same token
    with db.connect() as conn:
        status, attempts, meta = conn.execute(
            "SELECT status, attempts, metadata_json FROM publish_jobs WHERE script_id = ?", (first,)).fetchone()
    assert (status, attempts) == ("ready", 0) and "publish_failures" not in json.loads(meta or "{}")
    hold = read_hold(db)
    assert hold["code"] == 190 and hold["subcode"] == 463 and hold["held_since"].startswith("2026-12-09")
    # The state database is public: no token in it.
    assert TOKEN.encode() not in Path(settings.database_path).read_bytes()


@pytest.mark.parametrize(("code", "subcode"), [(10, None), (100, 463), (200, None)])
def test_other_errors_fail_as_before_and_never_hold(tmp_path: Path, monkeypatch, code, subcode) -> None:
    settings, db = _setup(tmp_path, monkeypatch, original_audio_name="")
    _meta(monkeypatch, containers=[_graph_error(code, subcode, "Application does not have permission")] * 3)
    _job(db, tmp_path, 1, {"format": "chat"}, {"format": "chat"})

    stats = _publish(db, settings)

    assert stats["failed"] == 1 and "token_hold" not in stats and read_hold(db) is None


def _tick_steps(monkeypatch, status: dict | Exception) -> list[str]:
    calls: list[str] = []

    def step(name, reply):
        return lambda *args, **kwargs: calls.append(name) or reply

    monkeypatch.setattr(automation_tick, "run_refresh_sources", step("refresh", {"items": 3}))
    monkeypatch.setattr(automation_tick, "run_plan_day", step("plan", {"scripts": 5}))
    monkeypatch.setattr(automation_tick, "collect_insights", step("insights", {"updated": 1}))
    monkeypatch.setattr(trends, "collect_trends", step("trends", {"posts": 2}))
    monkeypatch.setattr(token_health, "token_health", step("token", {"valid": False, "warn": True}))
    monkeypatch.setattr(automation_tick, "run_render_batch", step("render", {"renders_succeeded": 1}))
    monkeypatch.setattr(automation_tick, "run_publish_batch", step("publish", {"published": 1}))
    monkeypatch.setattr(insights, "collect_after_post", lambda *a, **k: calls.append("learning") or {})

    def token_status(self, self_check=False):
        calls.append("debug_token" + (" (self)" if self_check else ""))
        if isinstance(status, Exception):
            raise status
        return {"valid": True, "type": "USER", "expires_at": 0, "data_access_expires_at": FUTURE, "scopes": [],
                **status}

    monkeypatch.setattr(InstagramMetaPublisher, "token_status", token_status)
    return calls


def _held_db(tmp_path: Path):
    db = new_db(tmp_path)
    token_health.set_hold(db, MetaAPIError("x", code=190, subcode=463), datetime(2026, 12, 9, 20, 0, tzinfo=timezone.utc))
    return db


def _at(settings, day: int, hour: int) -> datetime:
    return datetime(2026, 12, day, hour, 0, tzinfo=settings.tzinfo)


def test_a_hold_stops_rendering_and_posting_but_not_ingestion_and_alerts_once_a_day(monkeypatch, tmp_path: Path) -> None:
    settings = live_settings(tmp_path, instagram_access_token="tok-HOLD-SECRET-789")
    db = _held_db(tmp_path)
    calls = _tick_steps(monkeypatch, {"valid": False})

    results = automation_tick.run_automation_tick(db, settings, now=_at(settings, 10, 12))

    assert calls == ["refresh", "plan", "insights", "trends", "token", "debug_token", "learning"]
    assert results["publish"]["published"] == 0 and "token hold" in results["publish"]["held"]
    hold = results["token_hold"]
    assert hold["held"] is True and hold["alert"] is True and hold["code"] == 190 and hold["valid"] is False
    # Printed in public logs and kept in the public state database: never the token.
    assert "tok-HOLD-SECRET-789" not in json.dumps(results)
    for suffix in ("", "-wal"):
        stored = Path(f"{tmp_path / 'db.sqlite'}{suffix}")
        assert not stored.exists() or b"tok-HOLD-SECRET-789" not in stored.read_bytes()

    calls.clear()
    again = automation_tick.run_automation_tick(db, settings, now=_at(settings, 10, 15))
    assert "render" not in calls and "publish" not in calls and "debug_token" in calls
    assert again["token_hold"]["alert"] is False  # one alert a day

    next_day = automation_tick.run_automation_tick(db, settings, now=_at(settings, 11, 9))
    assert next_day["token_hold"]["alert"] is True


@pytest.mark.parametrize("data_access", [FUTURE, 0])
def test_a_working_token_lifts_the_hold_and_posting_resumes(monkeypatch, tmp_path: Path, data_access) -> None:
    settings = live_settings(tmp_path)
    db = _held_db(tmp_path)
    calls = _tick_steps(monkeypatch, {"valid": True, "data_access_expires_at": data_access})

    results = automation_tick.run_automation_tick(db, settings, now=_at(settings, 10, 12))

    assert calls[-4:] == ["debug_token", "render", "publish", "learning"]
    assert results["publish"] == {"published": 1} and results["token_hold"]["cleared"] is True
    assert read_hold(db) is None


@pytest.mark.parametrize(
    "status",
    [
        {"valid": True, "data_access_expires_at": PAST},  # data access ran out: a new token is needed
        {"valid": False},
        requests.ConnectionError("down"),  # the check could not run: stay on hold
    ],
)
def test_the_hold_stays_until_the_token_really_works(monkeypatch, tmp_path: Path, status) -> None:
    settings = live_settings(tmp_path)
    db = _held_db(tmp_path)
    calls = _tick_steps(monkeypatch, status)

    results = automation_tick.run_automation_tick(db, settings, now=_at(settings, 10, 12))

    assert "render" not in calls and "publish" not in calls
    assert results["token_hold"]["held"] is True and read_hold(db) is not None


def test_a_failing_app_check_falls_back_to_the_token_checking_itself(monkeypatch, tmp_path: Path) -> None:
    settings = live_settings(tmp_path, instagram_app_id="1", instagram_app_secret="s")
    db = _held_db(tmp_path)
    calls = _tick_steps(monkeypatch, {})

    def token_status(self, self_check=False):
        calls.append("debug_token" + (" (self)" if self_check else ""))
        if not self_check:
            raise MetaAPIError("Invalid OAuth access token signature", code=190)
        return {"valid": True, "type": "USER", "expires_at": 0, "data_access_expires_at": FUTURE, "scopes": []}

    monkeypatch.setattr(InstagramMetaPublisher, "token_status", token_status)
    results = automation_tick.run_automation_tick(db, settings, now=_at(settings, 10, 12))

    assert "debug_token" in calls and "debug_token (self)" in calls and results["token_hold"]["cleared"] is True


def test_a_token_rejected_mid_run_holds_from_that_run_on(monkeypatch, tmp_path: Path) -> None:
    settings = live_settings(tmp_path)
    db = new_db(tmp_path)
    calls = _tick_steps(monkeypatch, {"valid": False})

    def publish(db_, settings_, **kwargs):
        calls.append("publish")
        token_health.set_hold(db_, MetaAPIError("x", code=190, subcode=460), kwargs["now"])
        return {"published": 0, "failed": 0, "missing_media": 1, "token_hold": {"code": 190, "subcode": 460}}

    monkeypatch.setattr(automation_tick, "run_publish_batch", publish)
    results = automation_tick.run_automation_tick(db, settings, now=_at(settings, 10, 12))

    assert calls.count("render") == 1 and calls.count("publish") == 1  # no retry render with a dead token
    assert results["token_hold"]["new"] is True and results["token_hold"]["alert"] is True

    calls.clear()
    later = automation_tick.run_automation_tick(db, settings, now=_at(settings, 10, 14))
    assert "render" not in calls and later["token_hold"]["alert"] is False


def test_fake_databases_without_a_hold_table_are_never_held(monkeypatch, tmp_path: Path) -> None:
    assert read_hold(object()) is None
    assert token_health.check_hold(new_db(tmp_path), live_settings(tmp_path), _at(live_settings(tmp_path), 10, 12)) == {}


def _health_module():
    spec = importlib.util.spec_from_file_location("health_issue_hold", ROOT / "scripts" / "health_issue.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _run_health(monkeypatch, tmp_path: Path, stats: dict, open_token=(), open_broken=()) -> list[tuple]:
    module = _health_module()
    calls: list[tuple] = []

    def fake_gh(*args: str) -> str:
        calls.append(args)
        if args[:2] == ("issue", "list"):
            label = args[args.index("--label") + 1]
            numbers = open_token if label == module.TOKEN_LABEL else open_broken
            return json.dumps([{"number": n} for n in numbers])
        return ""

    monkeypatch.setattr(module, "gh", fake_gh)
    path = tmp_path / "last_tick.json"
    path.write_text(json.dumps(stats))
    module.main(str(path))
    return calls


def test_the_health_check_sends_one_hold_alert_a_day_and_nothing_else(monkeypatch, tmp_path: Path) -> None:
    held = {"held": True, "alert": True, "since": "2026-12-09T20:00:00+00:00", "code": 190, "subcode": 463}
    stats = {"token_hold": held, "publish": {"published": 0, "failed": 1, "errors": ["OAuthException 190"]},
             "token": {"warn": True, "valid": False, "days_left": -1}}

    calls = _run_health(monkeypatch, tmp_path, stats)
    created = [call for call in calls if call[:2] == ("issue", "create")]
    assert len(created) == 1 and "on hold" in created[0][created[0].index("--title") + 1]
    assert created[0][created[0].index("--label") + 1] == "instagram-access-expiring"

    calls = _run_health(monkeypatch, tmp_path, stats, open_token=(7,))
    assert [call[:3] for call in calls if call[0] == "issue" and call[1] != "list"] == [("issue", "comment", "7")]

    quiet = {**stats, "token_hold": {**held, "alert": False}}
    calls = _run_health(monkeypatch, tmp_path, quiet)
    assert [call for call in calls if call[:2] != ("issue", "list")] == []  # no issue, no comment, no other alarm


@pytest.mark.parametrize(("days_left", "closes"), [(70, True), (None, True), (10, False)])
def test_the_access_issue_closes_when_the_hold_lifts(monkeypatch, tmp_path: Path, days_left, closes) -> None:
    cleared = {"cleared": True, "held_since": "2026-12-09T20:00:00+00:00", "valid": True}
    if days_left is not None:
        cleared["days_left"] = days_left
    calls = _run_health(monkeypatch, tmp_path, {"token_hold": cleared, "publish": {"published": 1}}, open_token=(7,))
    assert (("issue", "close", "7") in [call[:3] for call in calls]) is closes


def test_the_hold_start_is_recorded_with_its_own_time(tmp_path: Path) -> None:
    db = new_db(tmp_path)
    first = datetime(2026, 12, 9, 20, 0, tzinfo=timezone.utc)
    token_health.set_hold(db, MetaAPIError("x", code=190, subcode=463), first)
    token_health.set_hold(db, MetaAPIError("x", code=102), first + timedelta(hours=3))
    hold = read_hold(db)
    assert hold["held_since"] == first.isoformat() and (hold["code"], hold["subcode"]) == (102, None)
    token_health.clear_hold(db)
    assert read_hold(db) is None
