"""The show: segments (Higher or Lower, Intern vs the OA, POV), the show planner and its
learning on escapes, plan_day in show mode, voice-free holds and the job tracker's caps."""

from __future__ import annotations

import json
import random
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

from app.config import Settings
from app.db import Database
from app.insight.job_stats import JobRecord
from app.media import studio
from app.planning import show_planner as sp
from app.planning.format_planner import to_package
from app.source_ingest.pay import PayRange
from app.writing import segments
from app.writing.formats import FormatScript
from app.writing.segments import SegmentContext, SegmentSpec
from app.writing.segments import higher_lower as hl
from app.writing.segments import oa, pov

RUN = date(2026, 12, 23)


def _job(item_id: int, company: str, low: float, high: float | None = None, *, title: str = "Software Engineer Intern",
         unit: str = "hour", level: str = "intern", days_old: int = 3) -> JobRecord:
    return JobRecord(
        item_id=item_id, company=company, title=title, level=level, location="San Francisco, CA",
        url=f"https://boards.greenhouse.io/{company.lower()}/jobs/{item_id}", alt_url="",
        pay=PayRange(low, high if high is not None else low, unit), posted=RUN - timedelta(days=days_old),
        metadata={"pay": ""},
    )


def _ctx(jobs=(), hook_ids=(), hook_dates=None, intern=True, db=None) -> SegmentContext:
    return SegmentContext(run_date=RUN, rng=random.Random(5), jobs=list(jobs), market=None,
                          recent_hook_ids=list(hook_ids), db=db, day_number=4, intern=intern,
                          hook_dates=dict(hook_dates or {}))


CHAIN_JOBS = [
    _job(1, "Robinhood", 45),
    _job(2, "Coinbase", 60),
    _job(3, "Anduril", 42, 50, title="Firmware Engineer Intern"),
    _job(4, "Figma", 61, 61.5),  # not whole dollars: never used
    _job(5, "Airbnb", 46),  # within 10% of Robinhood's 45: never paired with it
]


# ------------------------------------------------------------- registry --


def test_launch_segments_are_registered() -> None:
    names = {spec.name for spec in segments.segments(include_bench=False)}
    assert {"higher_lower", "oa", "pov"} <= names
    for name in ("hl", "oa", "pov"):
        assert name in studio.DRAWERS and name in studio.HOOKS


# --------------------------------------------------------- higher/lower --


def test_chains_follow_the_data_rules() -> None:
    found = hl.chains(_ctx(CHAIN_JOBS))
    assert found
    for a, b, c, d1, d2 in found:
        assert len({a.company, b.company, c.company}) == 3
        assert hl._single(a) and hl._single(b)
        for left, right, direction in ((a, b, d1), (b, c, d2)):
            if direction == "higher":
                assert right.pay.low >= left.pay.high * hl.GAP
            else:
                assert right.pay.high * hl.GAP <= left.pay.low
        assert all(job.company != "Figma" for job in (a, b, c))  # $61.50 is not whole dollars
        assert {a.company, b.company} != {"Robinhood", "Airbnb"}  # 45 vs 46 is a tie under the 10% rule


def test_higher_or_lower_script_shape() -> None:
    script = hl.build(_ctx(CHAIN_JOBS))
    assert script is not None and script.format == "higher_lower"
    assert len(script.lines) == len(script.scenes) == 6
    from app.media.drawers import higher_lower as hl_drawer

    assert [scene["stage"] for scene in script.scenes] == list(hl_drawer.STAGES)
    assert all(scene["kind"] == "hl" and scene["captions"] is False and scene["show"] for scene in script.scenes)
    assert "$" not in " ".join(script.lines)  # the voice reads bare numbers
    assert len(script.lines[0].split()) <= 6  # "Higher or lower than 45?"
    assert script.meta["addon"] == {"type": "poll", "question": script.meta["addon"]["question"], "options": ["Higher", "Lower"]}
    assert len(script.meta["addon"]["question"]) <= 120
    assert script.meta["loop"] is True and script.variant.count("-") == 2
    for card in script.scenes[0]["cards"]:
        assert card["location"] and card["pay"].startswith("$") and card["pay"].endswith("/hr")
    package = to_package(_topic(), script, [])
    assert package.metadata["format"] == "higher_lower" and package.metadata["addon"]["type"] == "poll"
    assert package.metadata["hook_id"] == script.hook_id


def test_higher_or_lower_cooldowns() -> None:
    first = hl.build(_ctx(CHAIN_JOBS))
    key = first.variant
    hook = f"fmt:higher_lower:{key}"
    # The same chain is never repeated within 90 days, and its postings rest for a week.
    again = hl.chains(_ctx(CHAIN_JOBS, [hook], {hook: RUN - timedelta(days=3)}))
    used = {int(part) for part in key.split("-")}
    assert all(not ({a.item_id, b.item_id, c.item_id} & used) for a, b, c, _d1, _d2 in again)
    # After a week the postings may come back, but never in the same chain (90 days).
    later = hl.chains(_ctx(CHAIN_JOBS, [hook], {hook: RUN - timedelta(days=20)}))
    assert all(hl.chain_key(a, b, c) != key for a, b, c, _d1, _d2 in later)
    # The poll answer (the last card) is not reused within 30 days.
    assert all(c.item_id != int(key.split("-")[-1]) for _a, _b, c, _d1, _d2 in later)


def test_higher_or_lower_sits_out_without_a_valid_chain() -> None:
    assert hl.build(_ctx([_job(1, "A", 45), _job(2, "B", 47)])) is None
    assert hl.supply(_ctx([])) == 0


def test_title_and_location_cleaning() -> None:
    assert hl.clean_title("Software Engineer Intern (Summer 2027)") == "Software Engineer Intern"
    assert hl.clean_location("San Francisco, California, United States") == "San Francisco, CA"
    assert hl.clean_location("US-CA-Menlo Park") == "Menlo Park, CA"
    assert hl.pay_text(_job(9, "X", 42, 50)) == "$42–$50/hr" and hl.spoken_pay(_job(9, "X", 42, 50)) == "42 to 50"


# --------------------------------------------------------------- the OA --


def test_oa_script_matches_its_puzzle() -> None:
    script = oa.build(_ctx())
    assert script is not None and script.format == "oa"
    assert len(script.lines) == len(script.scenes) == 5
    scene = script.scenes[0]
    letter = "ABCD"[scene["answer"]]
    assert script.lines[2] == f"It's {letter}."
    assert script.meta["addon"]["options"] in (scene["options"], list("ABCD"[:len(scene["options"])]))
    assert all(len(option) <= 25 for option in scene["options"])
    assert oa._headline_ok(scene["headline"])
    assert script.scenes[1]["pause_after"] <= 1.5  # the voice engine's longest pause


def test_library_segments_respect_their_repeat_window() -> None:
    first = oa.build(_ctx())
    hook = first.hook_id
    recent = oa.candidates(_ctx(hook_ids=[hook], hook_dates={hook: RUN - timedelta(days=10)}))
    assert all(str(item["id"]) != first.variant for item in recent)
    old = oa.candidates(_ctx(hook_ids=[hook], hook_dates={hook: RUN - timedelta(days=oa.REPEAT_DAYS + 1)}))
    assert any(str(item["id"]) == first.variant for item in old)


def test_every_puzzle_headline_fits_frame0() -> None:
    from app.writing import content_library

    for item in content_library.items("code_puzzles"):
        if oa.usable(item):
            assert oa._headline_ok(oa.headline(item)), item["id"]


# ------------------------------------------------------------------ POV --


def _tension_lines(text: str, **kwargs) -> tuple[list[str], int]:
    """The lines and type size the desk draws a frame-0 tension line with."""

    from PIL import Image

    from app.media import frame_qa
    from app.media.drawers import _desk

    with frame_qa.recording() as recorder:
        _desk.tension_line(Image.new("RGB", (1080, 1920)), text, **kwargs)
    (head,) = [record for record in recorder.records if record.role == "headline"]
    return head.lines, head.size


def test_a_three_line_pov_headline_gives_its_lead_in_a_line_of_its_own() -> None:
    from app.media.drawers import _desk

    pov_sizes = {"sizes": (120, 96), "max_lines": 3}  # as the POV drawer draws it
    assert _tension_lines("POV: you solved the wrong problem", **pov_sizes) == (
        ["POV:", "YOU SOLVED THE", "WRONG PROBLEM"], 96)  # was "POV: YOU SOLVED / THE WRONG / PROBLEM"
    # Two lines that fit: broken after a comma or full stop where that fits (a closing quote after
    # it counts, straight or curly), else where the lines are most even. Each of these has a
    # more even split that fits, so they hold only while punctuation comes first.
    assert _tension_lines("POV: the offer came in, it's unpaid", **pov_sizes)[0] == ["POV:", "THE OFFER CAME IN,", "IT'S UNPAID"]
    assert _tension_lines('POV: HR wrote "ship it!" then ghosted', **pov_sizes)[0] == ["POV:", 'HR WROTE "SHIP IT!"', "THEN GHOSTED"]
    assert _tension_lines("POV: HR wrote \u201cship it!\u201d then ghosted", **pov_sizes)[0] == [
        "POV:", "HR WROTE \u201cSHIP IT!\u201d", "THEN GHOSTED"]
    assert _tension_lines("POV: they ghosted you, then came back", **pov_sizes)[0] == ["POV:", "THEY GHOSTED YOU,", "THEN CAME BACK"]
    assert _tension_lines("POV: an entry-level job posting", **pov_sizes)[0] == ["POV:", "AN ENTRY-LEVEL", "JOB POSTING"]
    # Kept as it was: a headline on two lines, a rest that won't fit two lines, or no lead-in.
    assert _tension_lines("POV: the OA timer just started", **pov_sizes)[0] == ["POV: THE OA TIMER", "JUST STARTED"]
    assert _tension_lines("POV: you understand 0% of the codebase", **pov_sizes)[0] == [
        "POV: YOU", "UNDERSTAND 0% OF", "THE CODEBASE"]
    font = _desk.anton(96)
    assert _desk._lead_in_first("THE OFFER FEELS LIKE A MISTAKE", font, 740, ["THE OFFER", "FEELS LIKE A", "MISTAKE"]) == [
        "THE OFFER", "FEELS LIKE A", "MISTAKE"]
    # Other segments draw at most two lines, so nothing changes for them.
    assert len(_tension_lines("POV: you solved the wrong problem")[0]) <= 2


def test_every_pov_headline_keeps_its_size_and_fits_the_safe_width() -> None:
    from app.media.drawers import _desk
    from app.writing import content_library

    for item in content_library.items("pov_memes"):
        text = " ".join(str(item["first_frame_text"]).upper().split())
        lines, size = _tension_lines(text, sizes=(120, 96), max_lines=3)
        font = _desk.anton(size)
        assert " ".join(lines) == text and len(lines) <= 3, item["id"]
        assert all(_desk.text_width(line, font) <= 740 for line in lines), item["id"]
        if len(lines) == 3:  # the change only moves line breaks: the size is the one the plain wrap picks
            assert size == _desk.fit(text, _desk.anton, 740, 3, 96, 84)[0].size, item["id"]


def test_pov_is_voice_free_with_holds_and_a_payoff() -> None:
    script = pov.build(_ctx())
    assert script is not None and script.meta["voice_mode"] == "none"
    assert script.scenes[-1]["stage"] == "payoff"
    assert 2.8 <= script.scenes[-1]["hold"] <= 6.0
    assert sum(scene["hold"] for scene in script.scenes) >= pov.MIN_SECONDS - 0.01
    assert all(1.2 <= scene["hold"] <= 2.8 for scene in script.scenes[:-1])
    addon = script.meta.get("addon")
    assert addon is None or addon["type"] in {"poll", "comment_prompt"}
    assert script.caption.startswith("POV")


def test_voice_free_scene_holds(tmp_path: Path) -> None:
    from app.media.voice import VOICE_FREE_HOLD, _voice_free

    voice = _voice_free(["One beat here.", "The card."], tmp_path / "v.wav", [{"hold": 1.7}, {"hold": 99}])
    durations = [round(line.end - line.start, 2) for line in voice.lines]
    assert durations == [1.7, VOICE_FREE_HOLD[1]]
    plain = _voice_free(["One beat here."], tmp_path / "w.wav")
    assert plain.lines[0].end > 1.0


# ------------------------------------------------------------- renders --


def _settings(tmp_path: Path, **extra) -> Settings:
    values = dict(output_dir=tmp_path, assets_dir=tmp_path / "assets", tts_engine="silent", capture_postings=False,
                  render_fps=6, music_bed=False, sound_effects=False, brand_handle="@careerstacked")
    values.update(extra)
    return Settings(**values)


def _row(script: FormatScript) -> dict:
    meta = {"format": script.format, "scenes": script.scenes, "hook_id": script.hook_id, **script.meta}
    return {"id": 7, "full_script": "\n".join(script.lines), "metadata_json": json.dumps(meta)}


@pytest.mark.parametrize("build", [lambda: hl.build(_ctx(CHAIN_JOBS)), lambda: hl.build(_ctx(CHAIN_JOBS, intern=False)),
                                   lambda: oa.build(_ctx()), lambda: pov.build(_ctx())])
def test_show_reels_build_and_frame0_keeps_its_rules(tmp_path: Path, build) -> None:
    script = build()
    reel, shots, _voice = studio.build_reel(_settings(tmp_path), _row(script), tmp_path / "r")
    assert len(shots) == len(script.lines)
    for shot in shots:  # every stage of every scene draws without error
        frame = studio.draw_shot(shot, shot.line.start + 0.3, reel.seed)
        assert frame.size == (1080, 1920)


def test_one_show_reel_renders_end_to_end_on_the_production_path(tmp_path: Path) -> None:
    from app.media.video_provider import render_with_fallback

    script = oa.build(_ctx())
    row = {**_row(script), "hook": script.lines[0], "category": "interview_prep"}
    artifact = render_with_fallback(_settings(tmp_path), row, tmp_path / "out")
    assert artifact.video_path.exists() and artifact.duration_seconds > 5
    assert "frame0_check" in artifact.metadata  # the studio drew it, not the old caption renderer


@pytest.mark.parametrize("name", ["higher_lower", "oa", "pov"])
def test_production_router_sends_every_show_segment_to_the_studio(tmp_path: Path, monkeypatch, name) -> None:
    from app.media import video_provider
    from app.writing.formats import is_studio_format

    seen = []
    monkeypatch.setattr("app.media.studio.render_studio", lambda settings, row, out: seen.append(row) or "studio")
    row = {"id": 1, "hook": "h", "full_script": "a\nb", "category": "interview_prep", "metadata_json": json.dumps({"format": name})}
    assert video_provider.render_with_fallback(_settings(tmp_path), row, tmp_path / "out") == "studio" and seen
    assert is_studio_format(name) and is_studio_format("redline") and not is_studio_format("carousel") and not is_studio_format(None)


def test_pov_cover_text_never_cuts_mid_phrase() -> None:
    from app.writing import content_library

    assert pov.cover_text("POV: 'so impressed!' Still rejected.") == "POV: 'so impressed!'"
    assert pov.cover_text("POV: 12/15 tests passed. 3 hidden.") == "POV: 12/15 tests passed."
    assert pov.cover_text("POV: the OA timer just started") == "POV"
    for item in content_library.items("pov_memes"):
        cover = pov.cover_text(item["first_frame_text"])
        assert len(cover.split()) <= 4 and item["first_frame_text"].startswith(cover.rstrip(".!?'\""))


# ------------------------------------------------------------- planner --


def _topic(slot: int = 0, category: str = "interview_prep"):
    from app.models import PlannedTopic

    return PlannedTopic(day=RUN.isoformat(), slot_index=slot, scheduled_at=f"{RUN}T{8 + 3 * slot:02d}:00:00-05:00",
                        category=category, hook_style="", title="t", angle="", company="", source_item_ids=[],
                        freshness_score=1.0)


def test_escape_threshold() -> None:
    assert sp.escape_threshold([]) == 300
    assert sp.escape_threshold([50, 100, 120]) == 300
    assert sp.escape_threshold([200, 250, 400]) == 750


def test_statuses_scale_retire_and_keep_three_active() -> None:
    stats = {
        "a": sp.ArmStats("a", trials=15, escapes=3, early_escapes=3),
        "b": sp.ArmStats("b", trials=30, escapes=0, score=-0.5, scored=True),
        "c": sp.ArmStats("c", trials=16, escapes=0, score=-0.4, scored=True),
        "d": sp.ArmStats("d", trials=4, escapes=0, score=0.3, scored=True),
        "e": sp.ArmStats("e", trials=20, escapes=1, score=0.2, scored=True),
        "f": sp.ArmStats("f", trials=5, escapes=0, score=0.4, scored=True),
        "g": sp.ArmStats("g", trials=6, escapes=1, score=0.5, scored=True),
    }
    sp._statuses(stats, RUN)
    assert stats["a"].status == "scale"
    assert stats["b"].status == "retired"
    assert stats["c"].status == "rework"
    assert stats["d"].status == "launch" and stats["e"].status == "live"
    lonely = {"x": sp.ArmStats("x", trials=30, scored=True, score=-1), "y": sp.ArmStats("y", trials=30, scored=True, score=-2),
              "z": sp.ArmStats("z", trials=30, scored=True, score=-3)}
    sp._statuses(lonely, RUN)
    assert sum(entry.status != "retired" for entry in lonely.values()) >= sp.MIN_ACTIVE


def test_caps() -> None:
    retired = sp.ArmStats("redline", status="retired", last_post=RUN - timedelta(days=3))
    assert sp.caps_for(retired, RUN, 5) == (0, 0)
    retired.last_post = RUN - timedelta(days=sp.PROBE_DAYS)
    assert sp.caps_for(retired, RUN, 5) == (1, 1)
    assert sp.caps_for(sp.ArmStats("pov", status="scale"), RUN, 5) == (3, None)
    late_oa = sp.ArmStats("oa", status="launch", first_post=RUN - timedelta(days=30))
    assert sp.caps_for(late_oa, RUN, 5)[1] == 2


def test_draws_follow_the_posterior() -> None:
    rng = random.Random(1)
    winner = sp.ArmStats("w", trials=15, escapes=4)
    loser = sp.ArmStats("l", trials=30, escapes=0)
    wins = sum(winner.draw(rng) > loser.draw(rng) for _ in range(400))
    assert wins > 360
    assert abs(sp.ArmStats("n").mean - 0.05) < 1e-9


class _FakePlanner:
    def __init__(self, built=None):
        self.jobs, self.market, self.used_urls, self.recent_hook_ids = [], None, set(), []
        self.built = built or {}
        self.asked: list[str] = []

    def build_format(self, fmt):
        self.asked.append(fmt)
        return self.built.get(fmt)


def _stub_script(name: str) -> FormatScript:
    return FormatScript(format=name, variant="k1", lines=["Hook line.", "Close."], scenes=[{"kind": "tip"}, {"kind": "tip"}],
                        caption="c", hashtags=[])


def _db(tmp_path: Path) -> Database:
    settings = Settings(database_path=tmp_path / "db.sqlite", turso_database_url="", turso_auth_token="", output_dir=tmp_path)
    db = Database(settings.database_path, settings=settings)
    db.init_db()
    return db


def _planner(tmp_path: Path, specs: dict, built=None) -> sp.ShowPlanner:
    show = sp.ShowPlanner(_db(tmp_path), Settings(posts_per_day=5), RUN, _FakePlanner(built))
    show.specs = specs
    show.arms = sorted(specs) + [arm for arm in sp.CLASSIC_ARMS if arm not in specs]
    show.stats = {arm: show.stats.get(arm, sp.ArmStats(arm)) for arm in show.arms}
    return show


def test_planner_tries_the_next_arm_and_never_repeats_back_to_back(tmp_path: Path) -> None:
    def broken(ctx):
        raise RuntimeError("bad data")

    specs = {
        "alpha": SegmentSpec(name="alpha", build=lambda ctx: _stub_script("alpha"), supply=lambda ctx: 1, category="interview_prep"),
        "broken": SegmentSpec(name="broken", build=broken, supply=lambda ctx: 1),
        "empty": SegmentSpec(name="empty", build=lambda ctx: None, supply=lambda ctx: 0),
    }
    show = _planner(tmp_path, specs, built={"chat": _stub_script("chat")})
    picked = []
    for slot in range(4):
        script, topic = show.next(_topic(slot))
        picked.append(script.format if script else None)
        if script:
            assert topic.angle == f"show:{script.format}" and script.meta["show_arm"] == script.format
    assert "broken" not in picked and "empty" not in picked
    assert all(a != b for a, b in zip(picked, picked[1:]) if a and b)
    assert picked.count("alpha") <= sp.DEFAULT_CAPS[0]  # its day cap


def test_planner_respects_weekly_caps_and_retirement(tmp_path: Path) -> None:
    specs = {"alpha": SegmentSpec(name="alpha", build=lambda ctx: _stub_script("alpha"), supply=lambda ctx: 1)}
    show = _planner(tmp_path, specs, built={arm: _stub_script(arm) for arm in sp.CLASSIC_ARMS})
    show.stats["alpha"].posts_7d = 4  # DEFAULT_CAPS: 4 a week
    show.stats["redline"].status = "retired"
    show.stats["redline"].last_post = RUN - timedelta(days=2)
    order = show.order()
    assert "alpha" not in order and "redline" not in order
    assert "alpha" in show.order(relax=True) and "redline" not in show.order(relax=True)


def test_launch_floor_puts_new_segments_first(tmp_path: Path) -> None:
    specs = {"alpha": SegmentSpec(name="alpha", build=lambda ctx: _stub_script("alpha"), supply=lambda ctx: 1)}
    show = _planner(tmp_path, specs, built={arm: _stub_script(arm) for arm in sp.CLASSIC_ARMS})
    for arm in sp.CLASSIC_ARMS:
        show.stats[arm].trials = 3
        show.stats[arm].last_post = RUN - timedelta(days=1)
        show.stats[arm].posts_7d = 1
    assert show.order()[0] == "alpha"


def test_show_day_counts_from_the_first_planned_day(tmp_path: Path) -> None:
    db = _db(tmp_path)
    assert sp.show_day(db, RUN) == 1
    assert sp.show_day(db, RUN + timedelta(days=9)) == 10


def test_outcomes_use_the_72h_snapshot(tmp_path: Path, monkeypatch) -> None:
    from app.insight.performance import Reel

    now = datetime(2026, 12, 23, tzinfo=timezone.utc)
    reels = [
        Reel(media_id=str(i), published_at=now - timedelta(days=20 - i), fetched_at=now, format="chat", reach=100.0)
        for i in range(10)
    ] + [
        Reel(media_id="hit", published_at=now - timedelta(days=5), fetched_at=now, format="oa", reach=900.0),
        Reel(media_id="new", published_at=now - timedelta(hours=10), fetched_at=now, format="pov", reach=40.0),
    ]
    monkeypatch.setattr("app.insight.performance.load_reels", lambda db, days=None, min_age_hours=0: reels)
    monkeypatch.setattr(sp, "_snapshots_72h", lambda db: {"hit": 650.0})
    outcomes = {o.media_id: o for o in sp.reel_outcomes(object(), now)}
    assert outcomes["hit"].escaped and outcomes["hit"].reach72 == 650.0 and outcomes["hit"].threshold == 300
    assert not outcomes["new"].resolved
    assert not outcomes["3"].escaped


# ------------------------------------------------------------- plan_day --


def test_plan_day_show_mode_never_plans_generic_reels_and_is_idempotent(tmp_path: Path) -> None:
    from app.workflows.plan_day import run_plan_day

    settings = Settings(dry_run=True, posts_per_day=5, output_dir=tmp_path / "output", assets_dir=tmp_path / "assets",
                        database_path=tmp_path / "db.sqlite", turso_database_url="", turso_auth_token="", show_mode="on")
    settings.ensure_directories()
    db = Database(settings.database_path, settings=settings)
    db.init_db()
    first = run_plan_day(db, settings, run_date=RUN)
    rows = db.scripts_for_day(RUN.isoformat())
    assert first["scripts_generated"] == len(rows) >= sp.MIN_DAILY
    formats = [json.loads(row["metadata_json"]).get("format") for row in rows]
    assert all(formats), formats  # no generic fallback reels in show mode
    assert len(set(row["scheduled_at"] for row in rows)) == len(rows)
    again = run_plan_day(db, settings, run_date=RUN)
    assert again["scripts_generated"] == 0 and len(db.scripts_for_day(RUN.isoformat())) == len(rows)


def _store(db: Database, slot: int, caption: str, metadata: dict, when: str = "") -> int:
    """A planned reel: its script (with metadata) and its publish job."""

    when = when or datetime(2026, 12, 9, 8 + slot).isoformat()
    topic = db.insert_content_topic(dict(day="2026-12-09", slot_index=slot, scheduled_at=when, category="interview_prep",
                                         hook_style="x", title=f"t{slot}", angle="a", company="c", source_item_ids=[],
                                         freshness_score=1.0))
    script_id = db.insert_script(dict(
        topic_id=topic, script_date="2026-12-09", scheduled_at=when, hook=f"hook {slot}", beats=[], cta="c",
        full_script="x", caption=caption, hashtags="", source_notes="", compliance_notes="", fact_status="ok",
        evidence=[], metadata=metadata, status="planned"))
    db.create_publish_job(script_id, when, caption)
    return script_id


def test_oa_numbers_its_rounds_so_puzzles_that_share_a_question_keep_distinct_captions(tmp_path: Path,
                                                                                      monkeypatch) -> None:
    # Generated puzzles have no source and most ask "What does this print?": without the round their
    # captions would match, and the duplicate check would take one's post for the other's.
    from app.writing import content_library

    db = _db(tmp_path)
    puzzles = [dict(item, source="", question=oa.DEFAULT_QUESTION)
               for item in content_library.items("code_puzzles") if oa.usable(item)][:2]
    captions = []
    for slot, puzzle in enumerate(puzzles):
        monkeypatch.setattr(oa, "candidates", lambda ctx, puzzle=puzzle: [puzzle])
        script = oa.build(_ctx(db=db))
        captions.append(script.caption)
        _store(db, slot, script.caption, {"hook_id": script.hook_id})
    assert captions[0].split("\n") == [
        f"Intern vs the OA, round 1: {oa.DEFAULT_QUESTION}", "", "Three seconds. Lock in your answer, then check the poll.",
        "", "The intern is fictional. The code runs exactly as shown (Python 3)."]  # no source: no Source line
    assert captions[1].startswith(f"Intern vs the OA, round 2: {oa.DEFAULT_QUESTION}\n\n")
    _store(db, 5, "something else", {"hook_id": "fmt:pov:p1", "note": "fmt:oa: in passing"})  # not a round
    assert _ctx(db=db).series_number("oa") == 3
    monkeypatch.undo()
    sourced = oa.build(_ctx())  # no database (a preview): no round; a source gets its own line
    assert sourced.caption.startswith("Intern vs the OA: ") and "\n\nSource: http" in sourced.caption


def test_plan_day_numbers_a_caption_already_scheduled_within_a_week(tmp_path: Path) -> None:
    from app.workflows.plan_day import distinct_caption

    db = _db(tmp_path)
    slot = "2026-12-12T08:00:00"
    assert distinct_caption(db, "Same words", "#tag", slot) == "Same words"
    _store(db, 0, "Same words\n\n#tag", {}, when="2026-12-09T08:00:00")  # three days before
    second = distinct_caption(db, "Same  words", "#tag", slot)  # matched as the duplicate check matches: whitespace aside
    assert second == "Same  words\n\n(2)"
    _store(db, 1, f"{second}\n\n#tag", {}, when="2026-12-12T09:00:00")
    assert distinct_caption(db, "Same words", "#tag", slot) == "Same words\n\n(3)"
    assert distinct_caption(db, "Other words", "#tag", slot) == "Other words"
    # A week is counted from the reel's slot, not the clock: the same state always gives the same caption.
    assert distinct_caption(db, "Same words", "#tag", "2026-12-16T08:00:00") == "Same words\n\n(3)"  # both within
    assert distinct_caption(db, "Same words", "#tag", "2026-12-16T09:00:00") == "Same words"  # the first: 7 d 1 h back

    class Broken:
        def publish_captions_near(self, scheduled_at, days):
            raise RuntimeError("db gone")

    assert distinct_caption(Broken(), "Same words", "#tag", slot) == "Same words"


def _plan_sourceless_oa(tmp_path: Path, monkeypatch, days: int = 2) -> list[tuple[str, str, str]]:
    """Plan show days where every OA puzzle asks the default question with no source (as library-grown
    ones do) and OA may run twice a day: (publish caption, script caption + hashtags, format) per reel."""

    from app.workflows.plan_day import run_plan_day
    from app.writing import content_library

    real_items = content_library.items
    sourceless = [dict(item, source="", question=oa.DEFAULT_QUESTION)
                  for item in real_items("code_puzzles") if oa.usable(item)]
    monkeypatch.setattr(content_library, "items",
                        lambda kind, db=None: sourceless if kind == "code_puzzles" else real_items(kind, db))
    monkeypatch.setitem(sp.CAPS, "oa", (2, None))
    settings = Settings(dry_run=True, posts_per_day=5, output_dir=tmp_path / "output", assets_dir=tmp_path / "assets",
                        database_path=tmp_path / "db.sqlite", turso_database_url="", turso_auth_token="", show_mode="on")
    settings.ensure_directories()
    db = Database(settings.database_path, settings=settings)
    db.init_db()
    for offset in range(days):
        run_plan_day(db, settings, run_date=RUN + timedelta(days=offset))
    with db.connect() as conn:
        return [(row[0], f"{row[1]}\n\n{row[2]}", json.loads(row[3]).get("format")) for row in conn.execute(
            "SELECT p.caption, s.caption, s.hashtags, s.metadata_json FROM publish_jobs p"
            " JOIN scripts s ON s.id = p.script_id ORDER BY p.id")]


def test_oa_reels_planned_close_together_never_share_a_caption(tmp_path: Path, monkeypatch) -> None:
    from app.publishing.publish_queue import caption_hash

    rows = _plan_sourceless_oa(tmp_path, monkeypatch)
    assert len([fmt for _, _, fmt in rows if fmt == "oa"]) >= 2  # the case happens
    assert len({caption_hash(caption) for caption, _, _ in rows}) == len(rows)
    assert all(posted == stored for posted, stored, _ in rows)  # the script keeps the caption that posts


def test_plan_day_numbers_a_repeated_caption_when_a_segment_doesnt(tmp_path: Path, monkeypatch) -> None:
    from app.publishing.publish_queue import caption_hash

    monkeypatch.setattr(SegmentContext, "series_number", lambda self, segment: None)  # no rounds
    rows = _plan_sourceless_oa(tmp_path, monkeypatch)
    captions = [caption for caption, _, fmt in rows if fmt == "oa"]
    assert len(captions) >= 2 and len({caption_hash(caption) for caption in captions}) == len(captions)
    assert any("\n\n(2)\n\n" in caption for caption in captions)
    assert all(posted == stored for posted, stored, _ in rows)


def test_plan_day_classic_mode_is_unchanged(tmp_path: Path) -> None:
    from app.workflows.plan_day import run_plan_day

    settings = Settings(dry_run=True, posts_per_day=3, output_dir=tmp_path / "output", assets_dir=tmp_path / "assets",
                        database_path=tmp_path / "db.sqlite", turso_database_url="", turso_auth_token="")
    settings.ensure_directories()
    db = Database(settings.database_path, settings=settings)
    db.init_db()
    assert settings.show_mode == "off"
    result = run_plan_day(db, settings, run_date=RUN)
    assert result["scripts_generated"] == 3 and "show_arms" not in result


def test_weekly_report_has_the_show_section(tmp_path: Path) -> None:
    from app.workflows.weekly_report import build_weekly_report

    settings = Settings(dry_run=True, database_path=tmp_path / "db.sqlite", output_dir=tmp_path,
                        turso_database_url="", turso_auth_token="", show_mode="on")
    db = Database(settings.database_path, settings=settings)
    db.init_db()
    report = build_weekly_report(db, settings, followers=11)
    assert "## The show: segments judged on escapes" in report and "| higher_lower |" in report


# ------------------------------------------------------------- ingest --


def test_board_caps_keep_us_roles_first() -> None:
    from app.source_ingest.jobs_ingest import _us_first

    jobs = [{"loc": "Dublin, Ireland"}, {"loc": "Sydney"}, {"loc": "San Francisco, CA"}, {"loc": "New York, NY"}, {"loc": "Remote - US"}]
    ordered = [job["loc"] for job in _us_first(jobs, lambda job: job["loc"])]
    assert ordered[:3] == ["San Francisco, CA", "New York, NY", "Remote - US"]


def test_new_job_boards_are_well_formed() -> None:
    data = json.loads(Path("app/source_ingest/source_definitions.json").read_text())
    boards = [source for source in data["sources"] if source.get("source_type") == "job_board"]
    names = [board["name"] for board in boards]
    assert len(names) == len(set(names)) and len(boards) >= 77
    for board in boards:
        assert board["board_type"] in {"greenhouse", "lever", "ashby"} and board["company"] and board["filters"]
        assert board["max_items"] >= 10


def test_still_listed_postings_stay_in_the_pool(tmp_path: Path) -> None:
    db = _db(tmp_path)
    source_id = db.upsert_source("b", "job_board", {"name": "b", "source_type": "job_board"})
    now = datetime.now(timezone.utc).isoformat()
    item_id = db.insert_source_item(source_id, {
        "source_type": "job_board", "source_url": "https://example.com/j/1", "title": "Acme Software Engineer Intern",
        "normalized_title": "acme software engineer intern", "published_at": now, "fetched_at": now,
        "text_content": "x", "summary": "x", "extracted_entities": ["Acme"], "extracted_roles": ["internship"],
        "freshness_score": 50, "relevance_score": 50, "duplicate_hash": "h1", "metadata": {"company": "Acme"},
    })
    with db.connect() as conn:  # first seen 45 days ago, still on the board today
        conn.execute("UPDATE source_items SET created_at = datetime('now', '-45 day') WHERE id = ?", (item_id,))
    assert not db.recent_source_items(days=30)
    assert [item["id"] for item in db.listed_job_items(days=3)] == [item_id]
    with db.connect() as conn:  # gone from the board for a week: closed
        conn.execute("UPDATE source_items SET fetched_at = datetime('now', '-7 day') WHERE id = ?", (item_id,))
    assert not db.listed_job_items(days=3)


def test_show_and_classic_formats_share_todays_postings(tmp_path: Path) -> None:
    planner = _FakePlanner()
    show = sp.ShowPlanner(_db(tmp_path), Settings(posts_per_day=5), RUN, planner)
    assert show.ctx.used_urls is planner.used_urls  # a posting is used once a day, whichever arm takes it


def test_library_segments_never_outrun_their_library() -> None:
    from app.writing import content_library

    caps = sp.sustain_caps(None, {"pov": pov.SPEC, "oa": oa.SPEC, "higher_lower": hl.SPEC})
    assert "higher_lower" not in caps  # real postings, no library
    assert caps["pov"] == len(content_library.items("pov_memes")) * 7 // pov.REPEAT_DAYS
    assert caps["oa"] == len(content_library.items("code_puzzles")) * 7 // oa.REPEAT_DAYS
    scaling = sp.ArmStats("pov", status="scale")
    assert sp.caps_for(scaling, RUN, 5, caps["pov"]) == (3, caps["pov"])  # scaling, but within the library
    assert sp.caps_for(sp.ArmStats("oa"), RUN, 5, 99) == (1, 4)  # the plan's cap still applies
    assert sp.caps_for(sp.ArmStats("x", status="retired", last_post=RUN), RUN, 5, 3) == (0, 0)


@pytest.mark.parametrize("kind,module", [("code_puzzles", oa), ("pov_memes", pov)])
def test_every_library_reel_gets_an_add_on_the_publisher_accepts(monkeypatch, kind, module) -> None:
    from app.publishing.addons import MAX_CAPTION_CHARS, caption_for_addon, normalize_addon
    from app.writing import content_library

    built = 0
    for item in content_library.items(kind):
        monkeypatch.setattr(module, "candidates", lambda ctx, item=item: [item])
        script = module.build(_ctx())
        if script is None:
            continue
        built += 1
        addon = script.meta.get("addon")
        normalized, why = normalize_addon(addon)
        assert addon is None or normalized, (item["id"], why)
        assert len(caption_for_addon(script.caption, normalized)) <= MAX_CAPTION_CHARS
    assert built >= 40


def test_workflow_precheck_treats_a_show_day_with_empty_slots_as_planned(tmp_path: Path) -> None:
    import importlib.util

    from app.workflows.plan_day import PLANNED_METRIC

    spec = importlib.util.spec_from_file_location("needs_work", Path(__file__).parents[1] / "scripts" / "needs_work.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    db = _db(tmp_path)
    when = datetime(2026, 12, 23, 15, 13, tzinfo=timezone.utc)
    today = when.astimezone(module.TZ).date().isoformat()
    assert module.plan_needed(tmp_path / "db.sqlite", when) is True
    assert "planning" in module.decide(tmp_path / "db.sqlite", when)[1]
    db.set_metric(today, PLANNED_METRIC, 3)  # the show planned 3 reels and left 2 slots empty
    assert module.plan_needed(tmp_path / "db.sqlite", when) is False
    assert "planning" not in module.decide(tmp_path / "db.sqlite", when)[1]



def test_bottom_third_is_strictly_the_lowest_third() -> None:
    stats = {name: sp.ArmStats(name, trials=30, escapes=0, score=score, scored=True)
             for name, score in (("low", -1.0), ("mid", 0.0), ("high", 1.0))}
    stats.update({name: sp.ArmStats(name, trials=4, score=2.0, scored=True) for name in ("new1", "new2")})  # 3 stay active
    sp._statuses(stats, RUN)
    assert stats["low"].status == "retired" and stats["mid"].status != "retired" and stats["high"].status != "retired"


def test_library_growth_counts_items_the_show_used(tmp_path: Path, monkeypatch) -> None:
    from app.writing import library_growth

    db = _db(tmp_path)
    before = library_growth.unused_counts(db, ["pov_memes", "code_puzzles"])
    script, puzzle = pov.build(_ctx()), oa.build(_ctx())
    used = {script.format: {script.variant}, puzzle.format: {puzzle.variant}}  # fmt:pov:<id>, fmt:oa:<id>
    monkeypatch.setattr(library_growth, "_used_keys", lambda db: used)
    after = library_growth.unused_counts(db, ["pov_memes", "code_puzzles"])
    assert after["pov_memes"] == before["pov_memes"] - 1 and after["code_puzzles"] == before["code_puzzles"] - 1



def test_higher_or_lower_frame0_never_hints_at_the_answer() -> None:
    seen = {(hl.build(SegmentContext(run_date=RUN, rng=random.Random(seed), jobs=list(CHAIN_JOBS), market=None,
                                     day_number=1)).scenes[0]["highlight"]) for seed in range(12)}
    assert seen == {"HIGHER", "LOWER?"}  # a coin flip, whatever the answer


def test_cards_show_when_the_tracker_last_saw_each_posting() -> None:
    jobs = [_job(1, "Robinhood", 45), _job(2, "Coinbase", 60), _job(3, "Anduril", 42, 50)]
    jobs[0].metadata["seen_at"] = "2026-12-21T05:20:00"
    script = hl.build(_ctx(jobs))
    sources = {card["company"]: card["source"] for card in script.scenes[0]["cards"]}
    assert sources["Robinhood"].endswith("Dec 21") and sources["Coinbase"].endswith("Dec 23")
    assert "between Dec 21 and Dec 23" in script.caption


def test_show_templates_are_not_rejected_as_too_similar(tmp_path: Path) -> None:
    from app.media.quality_check import validate_render
    from app.models import RenderArtifact

    files = [tmp_path / name for name in ("v.mp4", "a.wav", "c.srt")]
    for path in files:
        path.write_bytes(b"x")
    artifact = RenderArtifact(7, "studio", *files, duration_seconds=12.0, metadata={"format": "higher_lower"})
    text = "Higher or lower than 45?\n52. Higher.\nCoinbase software. Higher or lower than 52?\nLock it in.\n40. Lower.\nTwo for two?"
    twin = text.replace("45", "46").replace("52", "53")
    row = {"id": 7, "full_script": text, "caption": "c", "scheduled_at": "2026-12-23T11:30:00-05:00",
           "fact_status": "computed", "metadata_json": json.dumps({"format": "higher_lower"})}
    recent = [{"id": 6, "full_script": twin}]
    assert validate_render(Settings(), row, artifact, recent).passed
    classic = {**row, "metadata_json": json.dumps({"format": "chat"})}
    assert "too similar" in " ".join(validate_render(Settings(), classic, artifact, recent).issues)


def test_higher_or_lower_skips_mba_roles() -> None:
    mba = _job(9, "Rubrik", 60, 67)
    mba.title = "Product Management Strategy Intern (MBA)"
    assert not hl._eligible(mba)
    assert hl._eligible(_job(10, "Rubrik", 60, 67))
