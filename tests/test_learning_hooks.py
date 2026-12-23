"""Learning v2 wiring: the tick's after-post steps, the run gate's evening rule, plan_day and the CLI view."""

from __future__ import annotations

import importlib.util
import sqlite3
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from app.publishing import insights
from app.workflows import automation_tick
from tests.learning_data import add_format_history, live_settings, new_db

NY = ZoneInfo("America/New_York")


def test_gate_script_wakes_up_for_the_evening_insights(tmp_path: Path) -> None:
    spec = importlib.util.spec_from_file_location("needs_work", Path(__file__).parents[1] / "scripts" / "needs_work.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    new_db(tmp_path)
    path = tmp_path / "db.sqlite"
    with sqlite3.connect(path) as conn:
        for _ in range(module.POSTS_PER_DAY):
            conn.execute(
                "INSERT INTO scripts(topic_id, script_date, scheduled_at, hook, beats_json, cta, full_script, caption, hashtags,"
                " source_notes, compliance_notes, fact_status, evidence_json, metadata_json, status, created_at, updated_at)"
                " VALUES (1, '2026-12-10', '2026-12-10T13:00:00+00:00', '', '[]', '', '', '', '', '', '', 'passed', '[]',"
                " '{}', 'published', 'x', 'x')"
            )
        conn.execute("INSERT INTO daily_metrics(metric_date, metric_name, metric_value, notes, created_at)"
                     " VALUES ('2026-12-10', 'insights_collected', 3, '', 'x')")
    evening = datetime(2026, 12, 10, 19, 32, tzinfo=NY)
    assert module.decide(path, datetime(2026, 12, 10, 18, 32, tzinfo=NY)) == (False, "nothing due")
    assert module.decide(path, evening) == (True, "evening insights not collected")
    with sqlite3.connect(path) as conn:
        conn.execute("INSERT INTO daily_metrics(metric_date, metric_name, metric_value, notes, created_at)"
                     " VALUES ('2026-12-10', 'insights_collected_pm', 3, '', 'x')")
    assert module.decide(path, evening) == (False, "nothing due")


def test_tick_reports_a_failed_learning_step_and_carries_on(monkeypatch, tmp_path: Path) -> None:
    settings = live_settings(tmp_path)
    seen = {}
    monkeypatch.setattr(automation_tick, "_tick", lambda db, s, now=None, **kw: {"insights": {"updated": 3}})

    def fake_after(db, s, current, ran_insights=False, **kw):
        seen["ran_insights"] = ran_insights
        return {"insights_pm": {"same_run": 1}}

    monkeypatch.setattr(insights, "collect_after_post", fake_after)
    now = datetime(2026, 12, 10, 19, 32, tzinfo=settings.tzinfo)
    results = automation_tick.run_automation_tick(object(), settings, now=now)
    assert results == {"insights": {"updated": 3}, "insights_pm": {"same_run": 1}} and seen["ran_insights"] is True

    monkeypatch.setattr(insights, "collect_after_post", lambda *args, **kwargs: 1 / 0)
    results = automation_tick.run_automation_tick(object(), settings, now=now)
    assert results["learning"] == {"error": "ZeroDivisionError"}


def test_plan_day_tilts_generated_library_items_by_the_share(monkeypatch, tmp_path: Path) -> None:
    from app.workflows import plan_day

    settings = live_settings(tmp_path, dry_run=True, posts_per_day=3)
    db = new_db(tmp_path)
    source_id = db.upsert_source("seed", "job_board", {"name": "seed", "source_type": "job_board"})
    now = datetime.now(settings.tzinfo).isoformat()
    for index, company in enumerate(["Datadog", "Cloudflare", "Asana", "Figma"], start=1):
        db.insert_source_item(source_id, {
            "source_type": "job_board", "source_url": f"https://example.com/{index}", "title": f"{company} Software Engineer Intern",
            "normalized_title": f"{company.lower()} software engineer intern", "published_at": now, "fetched_at": now,
            "text_content": f"{company} posted a software engineering internship.", "summary": f"{company} internship.",
            "extracted_entities": [company], "extracted_roles": ["software_engineering", "internship"],
            "freshness_score": 95, "relevance_score": 95, "duplicate_hash": f"seed-{index}", "metadata": {},
        })
    seen = []
    monkeypatch.setattr(plan_day, "generated_share", lambda db: 0.3)
    monkeypatch.setattr(insights, "tilt_generated", lambda performance, generated, share: seen.append((set(generated), share)))
    assert plan_day.run_plan_day(db, settings)["scripts_generated"] == 3
    assert seen == [({"redline", "chat"}, 0.3)]


def test_learning_command_reads_the_state_without_network(monkeypatch, tmp_path: Path) -> None:
    from typer.testing import CliRunner

    from app import cli

    db = new_db(tmp_path)
    add_format_history(db)
    monkeypatch.setattr(cli, "get_settings", lambda: live_settings(tmp_path))
    result = CliRunner().invoke(cli.app, ["learning"])
    assert result.exit_code == 0, result.output
    assert "24 reels with insights, 24 with a skip rate" in result.output
    assert result.output.index("hack") < result.output.index("redline") < result.output.index("chat")
    assert "carousel" not in result.output
