"""Learning v2 collection: snapshots, no lost retention, the evening run, backfill and consumers."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.publishing import account_insights, insights
from app.publishing.instagram_meta import InstagramMetaPublisher
from tests.learning_data import add_format_history, add_reel, live_settings, new_db

FULL = {"reach": 100, "views": 300, "saved": 2, "shares": 1, "likes": 5, "comments": 1,
        "ig_reels_avg_watch_time": 4000, "reels_skip_rate": 78}


def _serve(monkeypatch, responses: dict) -> list[tuple[str, str]]:
    """Fake Graph API: media id -> the metrics Meta returns for it right now (or an exception)."""

    asked: list[tuple[str, str]] = []

    def fake_request(self, method, path, **kwargs):
        media_id = path.split("/")[0]
        requested = kwargs["params"]["metric"]
        asked.append((media_id, requested))
        found = responses[media_id]
        if isinstance(found, Exception):
            raise found
        return {"data": [{"name": name, "values": [{"value": value}]} for name, value in found.items()
                         if name in requested.split(",")]}

    monkeypatch.setattr(InstagramMetaPublisher, "publish_credentials", lambda self: ("token", "123"))
    monkeypatch.setattr(InstagramMetaPublisher, "_request", fake_request)
    return asked


def _row(db, table: str, media_id: str) -> dict:
    with db.connect() as conn:
        cursor = conn.execute(f"SELECT * FROM {table} WHERE instagram_media_id = ? ORDER BY rowid", (media_id,))
        return db._fetchall_dicts(cursor)


def test_every_fetch_is_kept_and_retention_is_never_erased(monkeypatch, tmp_path: Path) -> None:
    db = new_db(tmp_path)
    settings = live_settings(tmp_path)
    add_reel(db, "r1", insights=False, age_days=2)
    responses = {"r1": FULL}
    _serve(monkeypatch, responses)
    assert insights.collect_insights(db, settings)["updated"] == 1

    # Later fetch: Meta leaves out watch time and skip rate and reports views as 0.
    responses["r1"] = {"reach": 150, "views": 0, "saved": 3, "shares": 1, "likes": 6, "comments": 1}
    insights.collect_insights(db, settings)

    snapshots = _row(db, "insight_snapshots", "r1")
    assert len(snapshots) == 2
    assert snapshots[0]["skip_rate"] == 78 and snapshots[0]["avg_watch_ms"] == 4000
    assert snapshots[1]["skip_rate"] is None and snapshots[1]["avg_watch_ms"] is None and snapshots[1]["reach"] == 150
    assert 47 < snapshots[0]["age_hours"] < 49
    with db.connect() as conn:
        post_id = conn.execute("SELECT id FROM published_posts WHERE instagram_media_id = 'r1'").fetchone()[0]
    assert snapshots[0]["post_id"] == post_id

    (latest,) = _row(db, "post_insights", "r1")
    assert latest["reach"] == 150 and latest["likes"] == 6  # fresh values win
    assert latest["skip_rate"] == 78 and latest["avg_watch_ms"] == 4000 and latest["views"] == 300  # kept
    assert '"reels_skip_rate": 78' in latest["raw_json"]

    responses["r1"] = {**FULL, "reach": 160, "reels_skip_rate": 75}
    insights.collect_insights(db, settings)
    (latest,) = _row(db, "post_insights", "r1")
    assert latest["skip_rate"] == 75 and latest["reach"] == 160
    assert len(_row(db, "insight_snapshots", "r1")) == 3


def test_a_lost_snapshot_never_costs_the_latest_values(monkeypatch, tmp_path: Path) -> None:
    db = new_db(tmp_path)
    add_reel(db, "r1", insights=False, age_days=2)
    _serve(monkeypatch, {"r1": FULL})
    monkeypatch.setattr(insights, "_save_snapshot", lambda *args: (_ for _ in ()).throw(RuntimeError("disk")))
    assert insights.collect_insights(db, live_settings(tmp_path))["updated"] == 1
    assert _row(db, "post_insights", "r1")[0]["skip_rate"] == 78


def test_collection_stops_at_its_time_budget(monkeypatch, tmp_path: Path) -> None:
    db = new_db(tmp_path)
    for i in range(3):
        add_reel(db, f"r{i}", insights=False, age_days=1 + i)
    _serve(monkeypatch, {f"r{i}": FULL for i in range(3)})
    ticks = iter(range(0, 1000, 50))
    monkeypatch.setattr(insights, "clock", SimpleNamespace(monotonic=lambda: next(ticks)))
    stats = insights.collect_insights(db, live_settings(tmp_path), budget_seconds=60)
    assert stats == {"posts": 3, "updated": 1, "skipped": 2, "timed_out": 1}


def _hooks(monkeypatch, *, account=None, evening=None) -> list[str]:
    calls: list[str] = []

    def fake_account(db, settings, current):
        calls.append("account")
        if isinstance(account, Exception):
            raise account
        return account or {"saved": 1, "values": 7}

    def fake_insights(db, settings, **kwargs):
        calls.append(f"insights budget={kwargs.get('budget_seconds')}")
        return evening or {"posts": 4, "updated": 4, "skipped": 0}

    def fake_backfill(db, settings, **kwargs):
        calls.append("backfill")
        return {"posts": 0, "updated": 0, "skipped": 0}

    monkeypatch.setattr(account_insights, "collect_account_daily", fake_account)
    monkeypatch.setattr(insights, "collect_insights", fake_insights)
    monkeypatch.setattr(insights, "backfill_insights", fake_backfill)
    return calls


def test_after_post_steps_run_once_a_day_at_their_times(monkeypatch, tmp_path: Path) -> None:
    db = new_db(tmp_path)
    settings = live_settings(tmp_path)
    calls = _hooks(monkeypatch)
    at = lambda hour, minute, day=10: datetime(2026, 12, day, hour, minute, tzinfo=settings.tzinfo)  # noqa: E731

    assert insights.collect_after_post(db, settings, at(7, 2)) == {}
    assert insights.collect_after_post(db, live_settings(tmp_path, dry_run=True), at(9, 2)) == {}
    assert calls == []

    assert set(insights.collect_after_post(db, settings, at(8, 2))) == {"account"}
    assert insights.collect_after_post(db, settings, at(11, 32)) == {}
    assert calls == ["account"]

    out = insights.collect_after_post(db, settings, at(19, 32))
    assert set(out) == {"insights_pm", "insights_backfill"}
    assert calls[1:] == [f"insights budget={insights.EVENING_BUDGET_SECONDS}", "backfill"]
    assert insights.collect_after_post(db, settings, at(22, 2)) == {}
    metrics = {row["metric_name"]: row["metric_value"] for row in db.metrics_for_day("2026-12-10")}
    assert metrics["account_collected"] == 1 and metrics["insights_collected_pm"] == 4
    assert metrics["learning_v2_started"] == 1

    # A day whose first run is in the evening: the morning collection of this same
    # run already read every post, so the evening one is not repeated.
    calls.clear()
    out = insights.collect_after_post(db, settings, at(19, 32, day=11), ran_insights=True)
    assert out["insights_pm"] == {"same_run": 1}
    assert calls == ["account", "backfill"]


def test_after_post_steps_never_raise(monkeypatch, tmp_path: Path) -> None:
    db = new_db(tmp_path)
    settings = live_settings(tmp_path)
    calls = _hooks(monkeypatch, account=RuntimeError("boom"), evening={"posts": 9, "updated": 2, "rate_limited": 1})
    out = insights.collect_after_post(db, settings, datetime(2026, 12, 10, 19, 32, tzinfo=settings.tzinfo))
    assert out["account"] == {"error": "RuntimeError"}
    assert "insights_backfill" not in out  # Meta said slow down
    assert "backfill" not in calls
    assert {row["metric_name"] for row in db.metrics_for_day("2026-12-10")} >= {"account_collected", "insights_collected_pm"}


def test_backfill_reads_older_blind_reels_once(monkeypatch, tmp_path: Path) -> None:
    db = new_db(tmp_path)
    add_reel(db, "old-blind", age_days=20)
    add_reel(db, "old-measured", age_days=20, skip_rate=80)
    add_reel(db, "old-carousel", fmt="carousel", age_days=20)
    add_reel(db, "recent", age_days=3)
    add_reel(db, "ancient", age_days=120)
    add_reel(db, "dryrun-1", age_days=20)
    add_reel(db, "old-no-insights", age_days=20, insights=False)
    assert [row["instagram_media_id"] for row in insights._backfill_candidates(db, 14, 30)] == ["old-blind"]

    no_skip = {name: value for name, value in FULL.items() if name != "reels_skip_rate"}
    asked = _serve(monkeypatch, {"old-blind": no_skip})  # Meta no longer has it
    stats = insights.backfill_insights(db, live_settings(tmp_path))
    assert stats["updated"] == 1 and [media for media, _ in asked] == ["old-blind"]
    assert len(_row(db, "insight_snapshots", "old-blind")) == 1
    assert insights._backfill_candidates(db, 14, 30) == []  # read once, never again


GONE = "Meta API 400 on {0}/insights: GraphMethodException 100: Unsupported get request. Object with ID '{0}' does not " \
       "exist, cannot be loaded due to missing permissions, or does not support this operation."


def test_a_deleted_reel_never_holds_up_the_backfill(monkeypatch, tmp_path: Path) -> None:
    from app.publishing.instagram_meta import MetaAPIError

    db = new_db(tmp_path)
    add_reel(db, "deleted", age_days=20)  # the newest candidate, removed by the owner
    for i in range(5):
        add_reel(db, f"old-{i}", age_days=21 + i)
    responses = {"deleted": MetaAPIError(GONE.format("deleted"), code=100), **{f"old-{i}": FULL for i in range(5)}}
    asked = _serve(monkeypatch, responses)
    stats = insights.backfill_insights(db, live_settings(tmp_path))
    assert stats["updated"] == 5 and stats["missing"] == 1 and stats["skipped"] == 1 and "no_access" not in stats
    assert [media for media, _ in asked] == ["deleted"] + [f"old-{i}" for i in range(5)]
    (empty,) = _row(db, "insight_snapshots", "deleted")
    assert empty["reach"] is None and empty["skip_rate"] is None
    assert insights._backfill_candidates(db, 14, 30) == []  # tried once, never again


def test_posts_that_never_load_stop_the_run(monkeypatch, tmp_path: Path) -> None:
    from app.publishing.instagram_meta import MetaAPIError

    db = new_db(tmp_path)
    for i in range(6):
        add_reel(db, f"r{i}", insights=False, age_days=1 + i)
    asked = _serve(monkeypatch, {f"r{i}": MetaAPIError(GONE.format(f"r{i}"), code=100) for i in range(6)})
    stats = insights.collect_insights(db, live_settings(tmp_path))
    assert stats == {"posts": 6, "updated": 0, "skipped": 6, "missing": insights.MISSING_LIMIT, "no_access": 1}
    assert len(asked) == insights.MISSING_LIMIT


def test_no_backfill_after_an_evening_run_that_could_not_load_posts(monkeypatch, tmp_path: Path) -> None:
    db = new_db(tmp_path)
    settings = live_settings(tmp_path)
    calls = _hooks(monkeypatch, evening={"posts": 9, "updated": 0, "skipped": 9, "missing": 3, "no_access": 1})
    out = insights.collect_after_post(db, settings, datetime(2026, 12, 10, 19, 32, tzinfo=settings.tzinfo))
    assert "insights_backfill" not in out and "backfill" not in calls


def test_format_weights_follow_retention_and_skip_carousels(tmp_path: Path) -> None:
    db = new_db(tmp_path)
    add_format_history(db)
    weights = insights.format_weights(db)
    assert set(weights) == {"hack", "redline", "chat"}
    assert weights["hack"] > weights["redline"] > weights["chat"]
    assert all(0.6 <= value <= 1.6 for value in weights.values())
    hooks = insights.hook_weights(db, min_posts=1)
    assert "fmt:carousel" not in " ".join(hooks) and all(0.5 <= value <= 1.8 for value in hooks.values())


def test_hook_examples_rank_by_the_shared_score(tmp_path: Path) -> None:
    db = new_db(tmp_path)
    add_format_history(db)
    for media_id, hook in (("dup-1", "Same  hook twice"), ("dup-2", "Same hook twice")):
        add_reel(db, media_id, fmt="hack", hook=hook, reach=95, skip_rate=74, avg_watch_ms=4200, duration=25,
                 shares=1, saved=2, likes=4)
    winners, losers = insights.hook_examples(db)
    texts = [row["hook"] for row in winners + losers]
    assert "Sunday roundup" not in texts  # the tiny-reach carousel never wins
    assert not {row["hook"] for row in winners} & {row["hook"] for row in losers}
    assert all(row["hook"].startswith(("hack", "Same")) for row in winners)
    assert all(row["hook"].startswith("chat") for row in losers)
    assert next(row for row in winners if row["hook"] == "Same hook twice")["posts"] == 2
    assert {"hook", "score", "reach", "posts", "uncertainty"} <= set(winners[0])


def _library(db, fmt: str, source: str, *, reach: float, skip: float, likes: float) -> None:
    for i in range(5):
        key = f"g{i + 1}" if source == "generated" else str(i)
        add_reel(db, f"{fmt}-{source}-{i}", fmt=fmt, hook_id=f"fmt:{fmt}:{key}", reach=reach, skip_rate=skip,
                 avg_watch_ms=3000, likes=likes, duration=25, age_days=2 + i)


def test_generated_items_earn_their_share(tmp_path: Path) -> None:
    db = new_db(tmp_path)
    assert insights.generated_share(db) == 0.5
    _library(db, "chat", "handwritten", reach=89, skip=78, likes=4)
    _library(db, "chat", "generated", reach=49, skip=86, likes=1)
    share = insights.generated_share(db)
    assert 0.25 <= share < 0.5

    db = new_db(tmp_path / "better")
    _library(db, "chat", "handwritten", reach=49, skip=86, likes=1)
    _library(db, "chat", "generated", reach=89, skip=78, likes=4)
    assert 0.5 < insights.generated_share(db) <= 0.85


def test_generated_share_compares_like_with_like(tmp_path: Path) -> None:
    db = new_db(tmp_path)
    _library(db, "chat", "handwritten", reach=70, skip=80, likes=3)
    _library(db, "chat", "generated", reach=70, skip=80, likes=3)
    _library(db, "hack", "handwritten", reach=30, skip=95, likes=0)  # no generated hacks: not compared
    assert insights.generated_share(db) == 0.5


def test_tilt_generated_scales_generated_items_only() -> None:
    performance = {"fmt:chat:g1": 1.5, "fmt:chat:0": 1.2}
    insights.tilt_generated(performance, {"chat": {"g1": {}, "g2": {}}, "redline": {}}, 0.25)
    assert performance == {"fmt:chat:g1": pytest.approx(0.5), "fmt:chat:0": 1.2, "fmt:chat:g2": pytest.approx(1 / 3)}
    unchanged = {"fmt:chat:g1": 1.5}
    insights.tilt_generated(unchanged, {"chat": {"g1": {}}}, 0.5)
    assert unchanged == {"fmt:chat:g1": 1.5}


def test_category_weights_need_two_categories(tmp_path: Path) -> None:
    db = new_db(tmp_path)
    for i in range(3):
        add_reel(db, f"a{i}", category="openings_job_alert", fmt="job_alert", reach=500, shares=20, saved=10, likes=30,
                 skip_rate=72, avg_watch_ms=5000)
    assert insights.category_weights(db) == {}
    for i in range(3):
        add_reel(db, f"b{i}", category="interview_prep", reach=500, shares=1, likes=5, skip_rate=85, avg_watch_ms=2500)
    weights = insights.category_weights(db)
    assert weights["openings_job_alert"] > 1 > weights["interview_prep"] >= 0.6


def test_noise_between_categories_leaves_the_daily_mix_alone(tmp_path: Path) -> None:
    # Five categories from the same kind of reels; job alerts happen to skip a point or two
    # more. At 5 posts a day the second job alert and the market slot tie exactly, so any
    # tilt from noise would swap them every day.
    from app.planning.taxonomy import scaled_daily_buckets

    db = new_db(tmp_path)
    categories = ["openings_job_alert", "application_strategy", "interview_prep", "resume_portfolio", "market_context"]
    for c, category in enumerate(categories):
        for i in range(6):
            wobble = (i + c) % 3 - 1
            add_reel(db, f"{category}-{i}", category=category, reach=90 + 5 * wobble, likes=1 + (i + c) % 2,
                     skip_rate=82 + wobble + (1.5 if c == 0 else 0), avg_watch_ms=3000 + 100 * wobble, age_days=1 + i)
    assert insights.category_weights(db) == {}
    assert scaled_daily_buckets(5, insights.category_weights(db)) == scaled_daily_buckets(5)


def test_old_reels_age_out_of_category_weights(tmp_path: Path) -> None:
    db = new_db(tmp_path)
    for i in range(3):
        add_reel(db, f"a{i}", category="openings_job_alert", fmt="job_alert", reach=500, shares=20, age_days=40)
        add_reel(db, f"b{i}", category="interview_prep", reach=500, shares=1, age_days=40 + i)
    assert insights.category_weights(db) == {}
