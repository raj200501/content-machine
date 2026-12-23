"""The tick's time limit (GROWTH_PLAN.md §13.1 #5): optional steps give way, posting never does."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import pytest

from app.config import Settings
from app.deadline import Deadline
from app.publishing import account_insights, comments, insights, instagram_meta, trends
from app.publishing import token_health as token_health_module
from app.workflows import automation_tick
from app.writing import library_growth
from tests.learning_data import live_settings, new_db
from tests.test_publish_v2 import _job, _meta, _now, _setup


class Clock:
    def __init__(self, start: float = 1000.0) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += seconds


def _deadline(clock: Clock, minutes: float, used_seconds: float) -> Deadline:
    deadline = Deadline(minutes, clock=clock)
    clock.now += used_seconds
    return deadline


def test_a_deadline_counts_down_and_caps_budgets() -> None:
    clock = Clock()
    deadline = Deadline(22, clock=clock)
    assert deadline.limited and deadline.left() == 22 * 60 and not deadline.passed()
    clock.now += 21 * 60
    assert deadline.left() == 60 and deadline.passed(margin=60) and not deadline.passed(margin=59)
    assert deadline.budget(240, margin=30) == 30 and deadline.budget(None) == 60 and deadline.budget(10) == 10
    clock.now += 600
    assert deadline.left() == 0 and deadline.passed() and deadline.budget(240) == 0

    for off in (Deadline(0), Deadline(None), Deadline(-5), Deadline("x")):
        assert not off.limited and off.left() == float("inf") and not off.passed(10**9)
        assert off.budget(240, margin=60) == 240 and off.budget(None) is None


def test_the_limit_is_22_minutes_unless_tick_deadline_min_says_otherwise(monkeypatch) -> None:
    assert Settings(turso_database_url="", turso_auth_token="").tick_deadline_min == 22
    monkeypatch.setenv("TICK_DEADLINE_MIN", "5")
    assert Settings(turso_database_url="", turso_auth_token="").tick_deadline_min == 5


def _patch_steps(monkeypatch) -> list[str]:
    calls: list[str] = []

    def step(name, reply):
        def run(*args, **kwargs):
            calls.append(name if "budget_seconds" not in kwargs or kwargs["budget_seconds"] is None
                         else f"{name} budget={round(kwargs['budget_seconds'])}")
            return reply
        return run

    monkeypatch.setattr(automation_tick, "run_render_batch", step("render", {"renders_succeeded": 1}))
    monkeypatch.setattr(automation_tick, "run_publish_batch", step("publish", {"published": 1}))
    monkeypatch.setattr(automation_tick, "collect_insights", step("insights", {"updated": 2}))
    monkeypatch.setattr(trends, "collect_trends", step("trends", {"posts": 3}))
    monkeypatch.setattr(token_health_module, "token_health", step("token", {"valid": True, "warn": False}))
    monkeypatch.setattr(account_insights, "collect_account_daily", step("account", {"saved": 1}))
    monkeypatch.setattr(insights, "collect_insights", step("insights_pm", {"updated": 1}))
    monkeypatch.setattr(insights, "backfill_insights", step("backfill", {"updated": 0}))
    monkeypatch.setattr(comments, "sync_and_reply", step("comments", {"replied": 0}))
    monkeypatch.setattr(library_growth, "grow_libraries", step("growth", {"added": 0}))
    return calls


def _settings(tmp_path: Path) -> Settings:
    return live_settings(tmp_path, comment_replies=True, posts_per_day=5)


def _metrics(db, day: str) -> set[str]:
    return {row["metric_name"] for row in db.metrics_for_day(day)}


def test_a_long_run_skips_the_optional_steps_but_still_posts_the_due_reel(monkeypatch, tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    db = new_db(tmp_path)
    calls = _patch_steps(monkeypatch)
    for name in ("sources_ingested",):
        db.set_metric("2026-12-10", name, 1.0)
    monkeypatch.setattr(db, "count_scripts_for_day", lambda _day: 5)
    now = datetime(2026, 12, 10, 19, 40, tzinfo=settings.tzinfo)

    results = automation_tick.run_automation_tick(db, settings, now=now, deadline=_deadline(Clock(), 22, 23 * 60))

    assert calls == ["render", "publish"]  # the due reel, and nothing optional
    assert results["publish"] == {"published": 1}
    assert results["deadline"] == {
        "skipped": ["insights", "trends", "token", "account", "insights_pm", "comments"],
        "passed": True, "minutes": 22.0,
    }
    assert "insights" not in results and "trends" not in results and "library_growth" not in results
    # Skipped steps leave their daily markers unset, so a later run does them.
    assert not _metrics(db, "2026-12-10") & {"insights_collected", "trends_collected", "token_checked",
                                              "account_collected", "insights_collected_pm"}


def test_with_time_to_spare_every_step_runs_as_before(monkeypatch, tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    db = new_db(tmp_path)
    calls = _patch_steps(monkeypatch)
    db.set_metric("2026-12-10", "sources_ingested", 1.0)
    monkeypatch.setattr(db, "count_scripts_for_day", lambda _day: 5)
    now = datetime(2026, 12, 10, 19, 40, tzinfo=settings.tzinfo)

    results = automation_tick.run_automation_tick(db, settings, now=now, deadline=_deadline(Clock(), 22, 0))

    # The morning insights may use the run's time less the 10 minutes kept for the post.
    assert calls[:5] == ["insights budget=720", "trends", "token", "render", "publish"]
    # The morning insights ran in this same run; growth caps the 21 minutes it is offered at its own 7.
    assert calls[5:] == ["account", "backfill budget=240", "comments", "growth budget=1260"]
    assert "deadline" not in results


def test_the_steps_before_the_post_leave_room_for_it(monkeypatch, tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    db = new_db(tmp_path)
    calls = _patch_steps(monkeypatch)
    db.set_metric("2026-12-10", "sources_ingested", 1.0)
    monkeypatch.setattr(db, "count_scripts_for_day", lambda _day: 5)
    now = datetime(2026, 12, 10, 12, 0, tzinfo=settings.tzinfo)

    # 5 minutes left: too little for the morning steps, enough for those after the post.
    results = automation_tick.run_automation_tick(db, settings, now=now, deadline=_deadline(Clock(), 22, 17 * 60))

    assert calls == ["render", "publish", "account", "comments"]
    assert results["deadline"] == {"skipped": ["insights", "trends", "token"], "minutes": 22.0}


def test_growth_gets_only_the_time_the_tick_has_left(monkeypatch, tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    db = new_db(tmp_path)
    calls = _patch_steps(monkeypatch)
    db.set_metric("2026-12-10", "sources_ingested", 1.0)
    monkeypatch.setattr(db, "count_scripts_for_day", lambda _day: 5)
    now = datetime(2026, 12, 10, 12, 0, tzinfo=settings.tzinfo)
    clock = Clock()
    deadline = Deadline(22, clock=clock)

    def slow_publish(*args, **kwargs):
        clock.now += 17 * 60 + 30  # rendering and publishing took most of the run
        calls.append("publish")
        return {"published": 1}

    monkeypatch.setattr(automation_tick, "run_publish_batch", slow_publish)
    automation_tick.run_automation_tick(db, settings, now=now, deadline=deadline)

    assert calls[:5] == ["insights budget=720", "trends", "token", "render", "publish"]
    assert calls[-1] == "growth budget=210"  # 4.5 minutes left, less a minute's margin

    calls.clear()
    clock = Clock()
    deadline = Deadline(22, clock=clock)

    def slower_publish(*args, **kwargs):
        clock.now += 19 * 60  # 3 minutes left: under the 150 s one library needs once the margin is kept
        calls.append("publish")
        return {"published": 1}

    monkeypatch.setattr(automation_tick, "run_publish_batch", slower_publish)
    second = tmp_path / "second"
    second.mkdir()
    db2 = new_db(second)
    db2.set_metric("2026-12-10", "sources_ingested", 1.0)
    monkeypatch.setattr(db2, "count_scripts_for_day", lambda _day: 5)
    results = automation_tick.run_automation_tick(db2, live_settings(second, comment_replies=True),
                                                  now=now, deadline=deadline)
    assert not any(call.startswith("growth") for call in calls)
    assert results["deadline"] == {"skipped": ["library_growth"], "minutes": 22.0}


def test_the_tick_measures_the_limit_from_its_start(monkeypatch, tmp_path: Path) -> None:
    seen = {}

    def fake_tick(db, settings, now=None, deadline=None):
        seen["minutes"] = deadline.minutes
        return {}

    monkeypatch.setattr(automation_tick, "_tick", fake_tick)
    monkeypatch.setattr(insights, "collect_after_post", lambda *a, **k: {})
    automation_tick.run_automation_tick(object(), live_settings(tmp_path, tick_deadline_min=7))
    assert seen["minutes"] == 7


def test_container_polling_stops_before_the_limit(monkeypatch, tmp_path: Path) -> None:
    clock = Clock()
    monkeypatch.setattr(instagram_meta.time, "time", clock)
    monkeypatch.setattr(instagram_meta.time, "sleep", clock.sleep)
    settings = live_settings(tmp_path)
    checks = []

    publisher = instagram_meta.InstagramMetaPublisher(settings, deadline=_deadline(clock, 22, 22 * 60 - 100))
    monkeypatch.setattr(publisher, "_request", lambda *a, **k: checks.append(clock.now) or {"status_code": "IN_PROGRESS"})
    started = clock.now
    with pytest.raises(TimeoutError, match="time limit is near"):
        publisher.poll_until_ready("c1")
    assert clock.now - started == pytest.approx(70)  # 100 s were left; it stops 30 s before the limit
    assert len(checks) == 7  # every 10 s, the last 10 s before it stops

    # Past the limit already: one check still happens, and a finished container is published.
    late = instagram_meta.InstagramMetaPublisher(settings, deadline=_deadline(clock, 1, 120))
    monkeypatch.setattr(late, "_request", lambda *a, **k: {"status_code": "FINISHED"})
    assert late.poll_until_ready("c1") == {"status_code": "FINISHED"}

    # Without a deadline the usual 600 s timeout holds.
    free = instagram_meta.InstagramMetaPublisher(settings)
    monkeypatch.setattr(free, "_request", lambda *a, **k: {"status_code": "IN_PROGRESS"})
    started = clock.now
    with pytest.raises(TimeoutError, match="Timed out"):
        free.poll_until_ready("c1")
    assert clock.now - started == pytest.approx(600)


def test_a_reel_stopped_by_the_limit_goes_back_to_ready(monkeypatch, tmp_path: Path) -> None:
    settings, db = _setup(tmp_path, monkeypatch)
    clock = Clock()
    monkeypatch.setattr(instagram_meta.time, "time", clock)
    monkeypatch.setattr(instagram_meta.time, "sleep", clock.sleep)
    fake = _meta(monkeypatch)
    fake.status = "IN_PROGRESS"
    script_id = _job(db, tmp_path, 1, {"format": "chat"}, {"format": "chat"})

    from app.workflows.publish_batch import run_publish_batch

    stats = run_publish_batch(db, settings, now=_now(settings), limit=1, deadline=_deadline(clock, 22, 22 * 60 - 90))

    assert stats["published"] == 0 and stats["failed"] == 1 and "time limit is near" in stats["errors"][0]
    assert "123/media_publish" not in fake.paths
    with db.connect() as conn:
        assert conn.execute("SELECT status FROM publish_jobs WHERE script_id = ?", (script_id,)).fetchone()[0] == "ready"


def test_growth_never_runs_longer_than_its_budget(monkeypatch, tmp_path: Path) -> None:
    seen = []
    monkeypatch.setattr(library_growth, "_grow", lambda *a, **k: seen.append(library_growth.DEADLINE[0]) or {})
    clock = Clock()
    monkeypatch.setattr(library_growth.time, "monotonic", clock)
    library_growth.grow_libraries(object(), live_settings(tmp_path), budget_seconds=200)
    library_growth.grow_libraries(object(), live_settings(tmp_path))
    library_growth.grow_libraries(object(), live_settings(tmp_path), budget_seconds=10_000)
    assert [round(at - clock.now) for at in seen] == [200, 420, 420]
