"""Warn the owner weeks before Meta's access for the token runs out."""

from __future__ import annotations

import importlib.util
import json
from datetime import datetime, timezone
from pathlib import Path

from app.config import Settings
from app.publishing import token_health
from app.publishing.instagram_meta import InstagramMetaPublisher

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc)


def _status(monkeypatch, **overrides) -> None:
    status = {"valid": True, "type": "USER", "expires_at": 0,
              "data_access_expires_at": int(datetime(2027, 2, 5, tzinfo=timezone.utc).timestamp()),
              "scopes": ["instagram_basic", "instagram_manage_comments"]}
    status.update(overrides)
    monkeypatch.setattr(InstagramMetaPublisher, "token_status", lambda self: status)


def test_days_left_counts_data_access_expiry(monkeypatch) -> None:
    _status(monkeypatch)
    health = token_health.token_health(Settings(instagram_access_token="t"), NOW)
    assert health["expires"] == "never" and health["data_access_expires"] == "2027-02-05"
    assert health["days_left"] == 57 and health["warn"] is False
    assert "instagram_manage_comments" in health["scopes"]


def test_warns_three_weeks_ahead_or_when_invalid(monkeypatch) -> None:
    _status(monkeypatch, data_access_expires_at=int(datetime(2026, 12, 25, tzinfo=timezone.utc).timestamp()))
    assert token_health.token_health(Settings(instagram_access_token="t"), NOW)["warn"] is True
    _status(monkeypatch, valid=False)
    assert token_health.token_health(Settings(instagram_access_token="t"), NOW)["warn"] is True


def _health_module():
    spec = importlib.util.spec_from_file_location("health_issue", ROOT / "scripts" / "health_issue.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_health_check_opens_then_closes_the_access_issue(monkeypatch) -> None:
    module = _health_module()
    calls: list[tuple[str, ...]] = []
    open_issues: list[dict] = []

    def fake_gh(*args: str) -> str:
        calls.append(args)
        if args[:2] == ("issue", "list"):
            return json.dumps(open_issues)
        return ""

    monkeypatch.setattr(module, "gh", fake_gh)
    module.token_alert({"token": {"warn": True, "data_access_expires": "2026-12-25", "days_left": 16}}, "run")
    created = [c for c in calls if c[:2] == ("issue", "create")]
    assert len(created) == 1 and "2026-12-25" in " ".join(created[0])

    calls.clear()
    open_issues.append({"number": 7})
    module.token_alert({"token": {"warn": True, "days_left": 15}}, "run")
    assert not [c for c in calls if c[:2] == ("issue", "create")]  # no duplicates

    module.token_alert({"token": {"warn": False, "days_left": 80}}, "run")
    assert ("issue", "close", "7", "--comment", "Instagram access renewed. Run log: run") in calls

    calls.clear()
    module.token_alert({"publish": {"published": 1}}, "run")  # runs without the daily check
    assert calls == []


def test_soonest_deadline_wins_for_a_sixty_day_token(monkeypatch) -> None:
    _status(monkeypatch, expires_at=int(datetime(2026, 12, 19, tzinfo=timezone.utc).timestamp()),
            data_access_expires_at=int(datetime(2027, 2, 27, tzinfo=timezone.utc).timestamp()))
    health = token_health.token_health(Settings(instagram_access_token="t"), NOW)
    assert health["deadline"] == "2026-12-19" and health["deadline_kind"] == "token"
    assert health["days_left"] == 9 and health["warn"] is True


def test_issue_names_the_soonest_date(monkeypatch) -> None:
    module = _health_module()
    created: list[tuple[str, ...]] = []
    monkeypatch.setattr(module, "gh", lambda *args: created.append(args) or ("[]" if args[:2] == ("issue", "list") else ""))
    token = {"warn": True, "deadline": "2026-12-19", "deadline_kind": "token", "days_left": 9,
             "data_access_expires": "2027-02-27", "valid": True}
    module.token_alert({"token": token}, "run")
    issue = next(args for args in created if args[:2] == ("issue", "create"))
    text = " ".join(issue)
    assert "before 2026-12-19" in text and "2027-02-27" not in text and "The access token" in text
