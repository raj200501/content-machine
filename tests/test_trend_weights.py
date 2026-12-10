"""Niche trend weights (lift over the base outperformer rate) and how the planner combines them."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

from app.planning.format_planner import DayPlanner
from app.publishing.trends import TREND_BOUNDS, _ensure_table, trend_format_weights
from tests.learning_data import new_db


def _niche(tmp_path: Path, groups: list[tuple[str, int, int]], posted_at: str | None = None):
    """groups: (topics, posts, outperformers among them)."""

    db = new_db(tmp_path)
    _ensure_table(db)
    with db.connect() as conn:
        n = 0
        for topics, posts, hits in groups:
            for i in range(posts):
                n += 1
                conn.execute(
                    "INSERT INTO trend_posts VALUES (?, 'acct', 'caption', 10, 1, 1000, ?, ?, 'REELS', ?, 'now')",
                    (f"p{n}", 3.0 if i < hits else 1.0, topics, posted_at),
                )
    return db


def test_no_weights_without_enough_tagged_outperformers(tmp_path: Path) -> None:
    db = _niche(tmp_path, [("resume", 6, 4), ("", 40, 30)])  # 30 outperformers, but only 4 with a topic
    assert trend_format_weights(db) == {}


def test_a_topic_that_beats_the_base_rate_lifts_its_formats_within_bounds(tmp_path: Path) -> None:
    db = _niche(tmp_path, [("resume", 20, 12), ("interview", 20, 4), ("job_list", 20, 4), ("search_hack", 20, 4), ("", 20, 4)])
    weights = trend_format_weights(db)
    low, high = TREND_BOUNDS
    assert all(low <= value <= high for value in weights.values())
    assert weights["redline"] == high
    assert weights["chat"] < 1 and weights["hack"] < 1 and weights["job_alert"] < 1
    assert "pay_tiers" not in weights  # no posts on its topics: neutral (absent)


def test_noise_between_topics_stays_neutral(tmp_path: Path) -> None:
    db = _niche(tmp_path, [("resume", 20, 5), ("interview", 20, 3), ("job_list", 20, 4), ("search_hack", 20, 4)])
    assert trend_format_weights(db) == {}


def test_topics_that_are_alike_stay_neutral_whatever_untagged_posts_do(tmp_path: Path) -> None:
    # Every topic outperforms 3 times in 20; posts with no topic do far better. That gap
    # says nothing about which of our formats' topics works: no evidence, no tilt.
    alike = [("job_list", 20, 3), ("pay", 20, 3), ("interview", 20, 3), ("search_hack", 20, 3), ("resume", 20, 3)]
    assert trend_format_weights(_niche(tmp_path, alike + [("", 60, 27)])) == {}


def test_untagged_outperformers_only_raise_the_base(tmp_path: Path) -> None:
    tagged = [("resume", 10, 5), ("interview", 10, 5), ("", 10, 0)]
    before = trend_format_weights(_niche(tmp_path / "a", tagged))
    after = trend_format_weights(_niche(tmp_path / "b", tagged + [("", 20, 20)]))
    assert set(before) == set(after) == {"redline", "chat"}
    assert after["redline"] < before["redline"] and after["chat"] < before["chat"]


def test_old_niche_posts_age_out(tmp_path: Path) -> None:
    old = (datetime.now(timezone.utc) - timedelta(days=60)).isoformat()
    db = _niche(tmp_path, [("resume", 10, 8), ("interview", 10, 2)], posted_at=old)
    assert trend_format_weights(db) == {}


def test_planner_multiplies_own_and_niche_weights_once() -> None:
    planner = DayPlanner([], [], date(2026, 12, 10))
    planner.set_format_weights({"hack": 1.5, "chat": 0.7}, {"hack": 1.2, "redline": 0.85})
    assert planner.format_weight == {"hack": pytest.approx(1.8), "chat": 0.7, "redline": 0.85}
