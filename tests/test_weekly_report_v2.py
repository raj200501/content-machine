"""Weekly report v2: reach, retention, followers, growth gates and honest experiment status."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from app.insight.performance import Reel, mark_learning_start
from app.workflows.weekly_report import build_weekly_report, growth_gates
from tests.learning_data import add_reel, live_settings, new_db


def _account_day(db, day: date, followers: int, follower_reach: float | None = None, other_reach: float | None = None) -> None:
    with db.connect() as conn:
        conn.execute(
            "INSERT INTO account_daily(date, followers_count, reach_follower, reach_non_follower, fetched_at)"
            " VALUES (?, ?, ?, ?, ?)",
            (day.isoformat(), followers, follower_reach, other_reach, datetime.now(timezone.utc).isoformat()),
        )


def test_report_shows_reach_retention_followers_and_gates(tmp_path: Path) -> None:
    db = new_db(tmp_path)
    settings = live_settings(tmp_path)
    today = datetime.now(settings.tzinfo).date()
    mark_learning_start(db, today - timedelta(days=20))
    _account_day(db, today - timedelta(days=8), 100)
    _account_day(db, today, 130, follower_reach=100, other_reach=300)
    add_reel(db, "best", fmt="hack", hook="Most reach | this week", reach=600, skip_rate=70, avg_watch_ms=5000,
             shares=6, saved=3, comments=2, likes=20, age_days=1)
    add_reel(db, "mid", fmt="chat", hook="Second hook", reach=300, skip_rate=80, avg_watch_ms=3000, age_days=2)
    add_reel(db, "blind", fmt="redline", reach=100, age_days=3)  # no retention data
    add_reel(db, "carousel", fmt="carousel", category="jobs_roundup", reach=5, likes=2, age_days=2)
    add_reel(db, "older", fmt="hack", reach=800, skip_rate=72, avg_watch_ms=5200, age_days=10)

    report = build_weekly_report(db, settings, followers=None)

    assert report.startswith("# @careerstacked weekly report (")
    assert "Written automatically by the posting workflow every Monday." in report
    assert f"- Followers: **130** (+30 since {(today - timedelta(days=8)).isoformat()})" in report
    assert "Reels and posts published in the last 7 days: **4** (3 reels with insights)" in report
    assert "Summed reach of this week's reels: **1,000**" in report
    assert "Median skip rate: **75%** (2 reels with data)" in report
    assert "Median average watch: **4.0 s** (2 reels with data)" in report
    assert "Per 1,000 reach: **6.0** sends, **3.0** saves, **2.0** comments" in report
    assert "Non-follower share of the account's reach: **75%**" in report
    # +30 over 8 days is +26.25 a week, against this week's 1,000 reach
    assert "Followers gained per 1,000 reach: **26.25** (follower change over 8 days, scaled to 7)" in report

    assert "## Growth gates" in report and "| Day 14 (" in report and "| Day 90 (" in report
    assert "| median skip ≤ 75% | 72% | met |" in report
    assert "| at least 1 reel ≥ 500 reach | best 800 | met |" in report
    assert "not met yet" in report and "window opens" in report

    best = report.split("## Best reels this week")[1]
    by_reach, by_retention = best.split("By retention (lowest skip rate):")
    assert by_reach.index("Most reach / this week") < by_reach.index("Second hook") < by_reach.index("Hook blind")
    assert by_retention.index("Most reach / this week") < by_retention.index("Second hook")
    assert "Hook blind" not in by_retention.split("## Formats")[0]
    assert "Sunday roundup" not in report and "| carousel |" not in report

    assert "| hack | 2 | 2 |" in report and "| redline | 1 | 0 |" in report
    assert "## Style A/B tests" in report and "no winner yet" in report
    start = today - timedelta(days=20)
    assert f"Only reels planned after the day retention-first learning went live ({start:%b %d}) count toward a winner" in report
    assert f'<!-- {{"generated_at": "{today.isoformat()}' in report


def test_followers_gained_compares_a_week_with_a_week(tmp_path: Path) -> None:
    db = new_db(tmp_path)
    settings = live_settings(tmp_path)
    today = datetime.now(settings.tzinfo).date()
    add_reel(db, "r1", reach=2000, skip_rate=80, age_days=1)
    _account_day(db, today - timedelta(days=2), 50)  # history began two days ago
    report = build_weekly_report(db, settings, followers=54)
    assert "- Followers: **54** (+4" in report
    assert "Followers gained per 1,000 reach: **7.00** (follower change over 2 days, scaled to 7)" in report

    _account_day(db, today - timedelta(days=7), 40)
    report = build_weekly_report(db, settings, followers=54)
    assert "Followers gained per 1,000 reach: **7.00**\n" in report  # a full week: no scaling
    assert "Followers gained per 1,000 reach: **-**" in build_weekly_report(new_db(tmp_path / "empty"), settings, 54)


def _outperformer(db) -> None:
    from app.publishing.trends import _ensure_table

    _ensure_table(db)
    with db.connect() as conn:
        conn.execute("INSERT INTO trend_posts VALUES ('p1', 'acct', 'A caption', 90, 9, 1000, 3.0, 'resume', 'REELS', NULL, 'now')")


def test_a_failing_ab_summary_costs_no_other_section(monkeypatch, tmp_path: Path) -> None:
    from app.planning import experiments

    db = new_db(tmp_path)
    settings = live_settings(tmp_path)
    mark_learning_start(db, datetime.now(settings.tzinfo).date() - timedelta(days=10))
    _outperformer(db)
    monkeypatch.setitem(experiments.DIMENSIONS, "voice_mode", ["tts"])  # a single value: reported, not tested
    for i in range(21):
        add_reel(db, f"vm-{i}", variant={"voice_mode": "tts"}, skip_rate=80, avg_watch_ms=3000, age_days=1 + i / 8)
    report = build_weekly_report(db, settings, followers=None)
    assert "## Style A/B tests" in report and "a single value so far, nothing to compare" in report
    assert "## Working for other accounts in the niche" in report

    monkeypatch.setattr(experiments, "summary", lambda db: 1 / 0)
    report = build_weekly_report(db, settings, followers=None)
    assert "(A/B test summary unavailable: ZeroDivisionError.)" in report
    assert "## Working for other accounts in the niche" in report


def test_report_without_any_data_still_renders(tmp_path: Path) -> None:
    db = new_db(tmp_path)
    report = build_weekly_report(db, live_settings(tmp_path), followers=57)
    assert "- Followers: **57**" in report
    assert "Summed reach of this week's reels: **0**" in report and "Median skip rate: **-**" in report
    assert "The gates start counting on the first live run" in report
    assert "No category differs clearly from the others yet, so the default posting mix stays." in report
    assert "(no reels with insights yet)" in report and "generated_at" in report


def test_growth_gates_are_met_not_met_or_pending() -> None:
    settings = live_settings(Path("unused"))
    start = date(2026, 12, 1)
    at = lambda day: datetime(2026, 12, day, 18, 0, tzinfo=timezone.utc)  # noqa: E731
    reels = [
        Reel("a", published_at=at(5), reach=800, skip_rate=72, avg_watch_ms=5200, views=1500, shares=10),
        Reel("b", published_at=at(10), reach=300, skip_rate=74, avg_watch_ms=4800, views=600),
    ]
    rows = {(gate.split(" (")[0], name): (value, status) for gate, name, value, status in growth_gates(reels, start, date(2026, 12, 16), settings)}
    assert rows[("Day 14", "median skip ≤ 75%")] == ("73%", "met")
    assert rows[("Day 14", "at least 1 reel ≥ 500 reach")] == ("best 800", "met")
    assert rows[("Day 30", "median skip ≤ 70%")] == ("-", "window opens Dec 17")
    assert rows[("Day 90", "sends ≥ 1% of reach")][1] == "window opens Jan 30"

    early = {(gate.split(" (")[0], name): status for gate, name, _, status in growth_gates(reels[:1], start, date(2026, 12, 6), settings)}
    assert early[("Day 14", "median skip ≤ 75%")] == "met so far"
    late = {(gate.split(" (")[0], name): status for gate, name, _, status in growth_gates([], start, date(2026, 12, 20), settings)}
    assert late[("Day 14", "at least 1 reel ≥ 500 reach")] == "not met"
