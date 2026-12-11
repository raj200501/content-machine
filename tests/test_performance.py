"""The shared score (app/insight/performance.py) on synthetic reels."""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

from app.insight import performance
from app.insight.performance import Reel, learning_start, library_source, load_reels, mark_learning_start, multipliers, score_groups
from tests.learning_data import NOW, add_format_history, add_reel, new_db


def _by_format(reel: Reel) -> str | None:
    return reel.format or None


def test_carousels_and_feed_posts_never_count(tmp_path: Path) -> None:
    db = new_db(tmp_path)
    add_format_history(db)
    add_reel(db, "feed-1", fmt="chat", reach=4, likes=3, post_meta={"media_product_type": "FEED"})
    reels = load_reels(db)
    ids = {reel.media_id for reel in reels}
    assert "carousel-1" not in ids and "feed-1" not in ids
    assert len(reels) == 24
    assert set(score_groups(reels, _by_format)) == {"hack", "redline", "chat"}


def test_format_ranking_follows_retention(tmp_path: Path) -> None:
    db = new_db(tmp_path)
    add_format_history(db)
    groups = score_groups(load_reels(db), _by_format)
    assert groups["hack"].score > groups["redline"].score > groups["chat"].score
    assert all(group.n == 8 and group.n_retention == 8 for group in groups.values())


def test_noise_leaves_out_terms_a_group_has_no_data_for(tmp_path: Path) -> None:
    db = new_db(tmp_path)
    for i in range(4):
        add_reel(db, f"m{i}", fmt="hack", reach=100, likes=2, skip_rate=80, avg_watch_ms=3000)
        add_reel(db, f"u{i}", fmt="chat", reach=100, likes=2)  # retention never returned
    groups = score_groups(load_reels(db), _by_format)
    chat, hack = groups["chat"], groups["hack"]
    assert hack.noise > 0 and chat.noise > 0
    assert chat.noise < chat.uncertainty  # the unmeasured retention is ignorance, not noise
    assert chat.uncertainty - chat.noise > hack.uncertainty - hack.noise


def test_missing_retention_is_never_imputed(tmp_path: Path) -> None:
    db = new_db(tmp_path)
    for i in range(4):
        add_reel(db, f"m{i}", fmt="hack", reach=100, likes=2, skip_rate=80, avg_watch_ms=3000)
        add_reel(db, f"u{i}", fmt="chat", reach=100, likes=2)  # retention never returned
    reels = load_reels(db)
    unmeasured = [reel for reel in reels if reel.format == "chat"]
    assert all(reel.hold is None and reel.watch is None and reel.views is None for reel in unmeasured)
    groups = score_groups(reels, _by_format)
    chat, hack = groups["chat"], groups["hack"]
    assert chat.n_retention == 0 and chat.median_skip is None and chat.median_watch_s is None
    assert chat.retention == 0.0  # no evidence either way, not a made-up 90% skip
    assert chat.uncertainty > hack.uncertainty


def test_a_measured_skip_rate_of_zero_is_kept() -> None:
    assert Reel("a", skip_rate=0.0).hold == 1.0
    assert Reel("a", skip_rate=None).hold is None


def test_retention_outranks_engagement(tmp_path: Path) -> None:
    db = new_db(tmp_path)
    for i in range(6):
        add_reel(db, f"hold{i}", fmt="hack", reach=100, likes=3, skip_rate=62, avg_watch_ms=6000)
        add_reel(db, f"like{i}", fmt="chat", reach=100, likes=5, skip_rate=86, avg_watch_ms=2500)
        add_reel(db, f"base{i}", fmt="redline", reach=100, likes=4, skip_rate=78, avg_watch_ms=3500)
    groups = score_groups(load_reels(db), _by_format)
    assert groups["chat"].engagement > groups["hack"].engagement
    assert groups["hack"].score > groups["chat"].score


def test_a_tiny_reach_cannot_top_the_ranking(tmp_path: Path) -> None:
    db = new_db(tmp_path)
    add_reel(db, "tiny", fmt="spotlight", reach=5, likes=2)  # 40% like rate on a reach of 5
    for i in range(4):
        add_reel(db, f"solid{i}", fmt="hack", reach=400, likes=20, shares=2, skip_rate=70, avg_watch_ms=5000)
    for i in range(6):
        add_reel(db, f"base{i}", fmt="chat", reach=400, likes=4, skip_rate=80, avg_watch_ms=3500)
    groups = score_groups(load_reels(db), _by_format)
    assert groups["hack"].score > groups["spotlight"].score
    assert groups["spotlight"].uncertainty > groups["hack"].uncertainty


def test_multipliers_are_bounded_and_never_zero(tmp_path: Path) -> None:
    db = new_db(tmp_path)
    for i in range(5):
        add_reel(db, f"good{i}", fmt="hack", reach=3000, shares=90, saved=60, likes=200, skip_rate=40, avg_watch_ms=15000)
        add_reel(db, f"bad{i}", fmt="chat", reach=20, skip_rate=99, avg_watch_ms=300)
    groups = score_groups(load_reels(db), _by_format)
    weights = multipliers(groups, 0.6, 1.6)
    assert weights["hack"] == 1.6 and weights["chat"] == 0.6
    assert multipliers({"hack": groups["hack"]}, 0.6, 1.6) == {}  # nothing to compare yet
    assert score_groups([], _by_format) == {}


def test_multipliers_can_ask_for_clear_evidence() -> None:
    clear = performance.GroupScore(10, 10, 0.3, 0.3, 0, 0, 0, 1000, 100, 80, 3, 1, 1, 5, 0, noise=0.1)
    unclear = performance.GroupScore(10, 10, -0.15, 0.3, 0, 0, 0, 1000, 100, 80, 3, 1, 1, 5, 0, noise=0.1)
    groups = {"clear": clear, "unclear": unclear}
    assert multipliers(groups, 0.6, 1.6) == {"clear": 1.35, "unclear": 0.861}
    assert multipliers(groups, 0.6, 1.6, min_z=2) == {"clear": 1.35, "unclear": 1.0}


def test_watch_time_is_a_fraction_of_the_reels_duration(tmp_path: Path) -> None:
    assert Reel("a", avg_watch_ms=6000, duration_s=20).watch == 0.3
    assert Reel("a", avg_watch_ms=90000, duration_s=20).watch == performance.MAX_WATCH_FRACTION
    assert Reel("a", avg_watch_ms=6000, duration_s=None).watch is None
    db = new_db(tmp_path)
    add_reel(db, "r1", avg_watch_ms=4500, duration=18)
    add_reel(db, "r2", avg_watch_ms=None, duration=18)  # stored as 0: not measured
    reels = {reel.media_id: reel for reel in load_reels(db)}
    assert reels["r1"].duration_s == 18 and reels["r1"].watch == 0.25
    assert reels["r2"].watch_s is None and reels["r2"].watch is None


def test_reels_fetched_too_soon_after_posting_wait(tmp_path: Path) -> None:
    db = new_db(tmp_path)
    add_reel(db, "fresh", fetched_after_hours=2, age_days=0.2)
    add_reel(db, "settled", fetched_after_hours=30)
    assert [reel.media_id for reel in load_reels(db)] == ["settled"]
    assert {reel.media_id for reel in load_reels(db, min_age_hours=0)} == {"fresh", "settled"}


def test_reach_lift_compares_with_the_rolling_median() -> None:
    # The whole account grew from ~100 to ~400 reach a reel; a 400-reach reel in the
    # second month is ordinary, a 400-reach reel in the first month is a hit.
    reels = []
    for i in range(12):
        reels.append(Reel(f"old{i}", published_at=NOW - timedelta(days=40, hours=i * 12), fetched_at=NOW, reach=100))
        reels.append(Reel(f"new{i}", published_at=NOW - timedelta(days=5, hours=i * 12), fetched_at=NOW, reach=400))
    reels.append(Reel("early-hit", published_at=NOW - timedelta(days=40), fetched_at=NOW, reach=400))
    lifts = performance._reach_lifts(reels)
    assert abs(lifts["new3"]) < 0.01
    assert lifts["early-hit"] > 1.0


def test_young_reels_do_not_count_for_reach_lift() -> None:
    young = Reel("young", published_at=NOW - timedelta(hours=10), fetched_at=NOW, reach=30)
    old = [Reel(f"o{i}", published_at=NOW - timedelta(days=3), fetched_at=NOW, reach=300) for i in range(6)]
    assert "young" not in performance._reach_lifts([young, *old])


def test_reach_lift_is_zero_for_an_average_group_of_any_size() -> None:
    # One reel in eight reaches almost nobody (5), the rest the usual 100: raw log lifts
    # average below 0. A group with the account's own mix is average, big or small.
    reels = [
        Reel(f"r{i}", published_at=NOW - timedelta(days=3, hours=i), fetched_at=NOW, reach=5 if i % 8 == 0 else 100,
             format="big" if i < 32 else "small")
        for i in range(40)
    ]
    assert sum(performance._reach_lifts(reels).values()) < -1  # the heavy lower tail
    groups = score_groups(reels, _by_format)
    assert abs(groups["big"].reach_lift) < 1e-9 and abs(groups["small"].reach_lift) < 1e-9
    split = score_groups(reels, lambda reel: "tiny" if reel.reach < 20 else "usual")
    assert split["usual"].reach_lift > 0 > split["tiny"].reach_lift


def test_render_time_variant_keys_join_the_script_variant(tmp_path: Path) -> None:
    db = new_db(tmp_path)
    add_reel(db, "v1", variant={"voice_speed": 1.08}, render_variant={"music_source": "library"})
    (reel,) = load_reels(db)
    assert reel.variant == {"voice_speed": 1.08, "music_source": "library"}


def test_render_time_choices_saved_beside_the_variant_count_as_arms(tmp_path: Path) -> None:
    db = new_db(tmp_path)
    add_reel(db, "a", variant={"voice_speed": 1.0}, render_meta={"music_source": "ig_audio", "voice_mode": "none",
                                                                  "tts_engine": "engine:voice-a"})
    add_reel(db, "b", render_variant={"music_source": "bed"}, render_meta={"music_source": "none"})
    reels = {reel.media_id: reel for reel in load_reels(db)}
    assert reels["a"].variant == {"voice_speed": 1.0, "music_source": "ig_audio", "voice_mode": "none"}
    assert reels["b"].variant == {"music_source": "bed"}  # the variant dict wins


def test_the_music_a_reel_posted_with_beats_the_render_plan(tmp_path: Path) -> None:
    """A planned Instagram track that did not attach leaves a voice-only reel: it must
    not be scored in the Instagram-music arm because the render still says so."""

    db = new_db(tmp_path)
    add_reel(db, "missed", variant={"music_source": "none"}, render_variant={"music_source": "ig_audio"},
             render_meta={"music_source": "ig_audio"}, post_meta={"features": {"music_source": "none"}})
    add_reel(db, "attached", render_variant={"music_source": "ig_audio"},
             post_meta={"features": {"music_source": "ig_audio", "audio_id": "77"}})
    add_reel(db, "unplanned", render_variant={"music_source": "bed"}, post_meta={"features": {"poll": True}})
    reels = {reel.media_id: reel for reel in load_reels(db)}
    assert reels["missed"].variant["music_source"] == "none"
    assert reels["attached"].variant["music_source"] == "ig_audio"
    assert reels["unplanned"].variant["music_source"] == "bed"


def test_library_source_reads_hook_ids() -> None:
    assert library_source("fmt:chat:g12") == "generated"
    assert library_source("fmt:redline:7") == "handwritten"
    for other in ("gen:Why recruiters", "pack:Resume", "fmt:chat:x1", "fmt:chat", "", "name:alert"):
        assert library_source(other) is None


def test_learning_start_is_recorded_once(tmp_path: Path) -> None:
    db = new_db(tmp_path)
    assert learning_start(db) is None
    assert mark_learning_start(db, date(2026, 12, 10)) == date(2026, 12, 10)
    assert mark_learning_start(db, date(2026, 12, 11)) == date(2026, 12, 10)
    assert learning_start(db) == date(2026, 12, 10)
