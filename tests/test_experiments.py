"""Style A/B tests: balanced within the day, retention decides, honest summaries."""

from __future__ import annotations

import json
import random
from collections import Counter
from pathlib import Path

from app.planning import experiments
from app.planning.experiments import DIMENSIONS, choose_variant, permutation_p, summary
from tests.learning_data import add_reel, new_db


def _keys(values: list) -> list[str]:
    return sorted(json.dumps(value) for value in values)


def test_each_day_uses_every_value_in_turn() -> None:
    for day in range(739_000, 739_020):
        rng = random.Random(day)
        picks = [choose_variant(None, rng) for _ in range(10)]
        for dim, values in DIMENSIONS.items():
            column = [pick[dim] for pick in picks]
            for start in range(0, len(column), len(values)):
                assert _keys(column[start:start + len(values)]) == _keys(values)
        five = Counter(json.dumps(pick["voice_speed"]) for pick in picks[:5])
        assert max(five.values()) - min(five.values()) == 1  # five reels a day: 3 and 2


def test_the_order_changes_from_day_to_day_but_repeats_for_the_same_day() -> None:
    firsts = {json.dumps(choose_variant(None, random.Random(day))["voice_speed"]) for day in range(739_000, 739_020)}
    assert firsts == set(_keys(DIMENSIONS["voice_speed"]))
    rng_a, rng_b = random.Random(42), random.Random(42)
    day_a = [choose_variant(None, rng_a) for _ in range(5)]
    assert day_a == [choose_variant(None, rng_b) for _ in range(5)]
    assert choose_variant(None, random.Random(42), slot=3) == day_a[3]


def _arm(db, dim: str, value, skip: float, count: int, **extra) -> None:
    for i in range(count):
        add_reel(db, f"{dim}-{value}-{i}", variant={dim: value}, skip_rate=skip + (i % 5) - 2, avg_watch_ms=3000,
                 reach=100, likes=3, age_days=1 + i / 4, **extra)


def test_no_winner_before_twenty_reels_with_retention(tmp_path: Path) -> None:
    db = new_db(tmp_path)
    _arm(db, "voice_speed", 1.0, 88, 19)
    _arm(db, "voice_speed", 1.08, 60, 19)
    assert experiments._winners(db) == {}
    (line,) = [line for line in summary(db) if line.startswith("voice_speed")]
    assert "no winner yet; balanced test until each value has 20 reels with retention (now 1.0: 19, 1.08: 19)" in line
    assert "1.08: 19 reels (19 with retention), median skip 60%" in line


def test_a_clear_winner_is_used_eighty_percent_of_the_time(tmp_path: Path) -> None:
    db = new_db(tmp_path)
    _arm(db, "voice_speed", 1.0, 88, 25)
    _arm(db, "voice_speed", 1.08, 60, 25)
    assert experiments._winners(db) == {"voice_speed": 1.08}
    rng = random.Random(7)
    picks = Counter(choose_variant(db, rng)["voice_speed"] for _ in range(400))
    assert 0.72 <= picks[1.08] / 400 <= 0.88 and picks[1.0] > 0
    (line,) = [line for line in summary(db) if line.startswith("voice_speed")]
    assert "winner 1.08 (p=0.000), now used 80% of the time" in line


def test_engagement_alone_never_picks_a_winner(tmp_path: Path) -> None:
    db = new_db(tmp_path)
    for i in range(30):
        add_reel(db, f"loud-{i}", variant={"music_db": -24}, reach=100, likes=20, shares=5)
        add_reel(db, f"soft-{i}", variant={"music_db": -30}, reach=100, likes=1)
    assert experiments._winners(db) == {}
    (line,) = [line for line in summary(db) if line.startswith("music_db")]
    assert "no skip data" in line and "(now -24: 0, -30: 0)" in line


def test_job_tip_is_judged_on_job_alerts_only(tmp_path: Path) -> None:
    db = new_db(tmp_path)
    _arm(db, "job_tip", True, 60, 25, fmt="chat")
    _arm(db, "job_tip", False, 88, 25, fmt="chat")
    assert experiments._winners(db) == {}


def test_summary_reports_keys_added_at_render_time(tmp_path: Path) -> None:
    db = new_db(tmp_path)
    assert all("no reels with insights yet" in line and "no winner yet" in line for line in summary(db))
    add_reel(db, "m1", variant={"voice_speed": 1.0}, render_variant={"music_source": "library"}, skip_rate=80)
    lines = {line.split(" → ")[0]: line for line in summary(db)}
    assert set(lines) == set(DIMENSIONS) | {"music_source"}
    assert '"library": 1 reel (1 with retention)' in lines["music_source"]
    assert lines["music_source"].endswith("Status: observed only (not assigned by the planner)")


def test_permutation_p_is_deterministic() -> None:
    same = [0.2, 0.3, 0.25, 0.22]
    assert permutation_p(same, list(same)) == 1.0
    high, low = [0.4 + i / 1000 for i in range(20)], [0.1 + i / 1000 for i in range(20)]
    assert permutation_p(high, low) < 0.01
    assert permutation_p(high, low) == permutation_p(high, low)
    assert permutation_p([], low) == 1.0
