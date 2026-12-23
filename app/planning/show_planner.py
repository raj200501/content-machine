"""The show planner: which segment fills each of the day's slots, learned from escapes.

GROWTH_PLAN.md sections 3.3, 4.4, 4.6, 9.2 and 9.3, made automatic:

- **Arms** are the show's launch segments (``app/writing/segments``: Higher or Lower, Intern
  vs the OA, POV, ...) and the classic formats the DayPlanner builds (``job_alert``,
  ``job_list``, ``redline``, ``chat``, ``hack``). A new segment module is a new arm.
- **Outcome: an escape.** A reel escapes when its 72 h reach is at least
  max(300, 3 x the trailing 30-day median reel reach). Reach comes from the first snapshot
  taken 72-96 h after posting, else from the latest fetch once the reel is 72 h old.
- **Thompson sampling** on escape rate, prior Beta(0.25, 4.75) (a 5% mean worth 5 reels).
  S, the account's retention-first score for the arm (``performance.score_groups``), tilts
  a draw by at most 15%, so retention breaks the many ties while no arm has escaped.
- **Floors:** a launch segment gets about 10 posts in its first 21 days; every live arm
  runs at least once a week.
- **Scale:** 3 or more escapes in an arm's first 15 posts lifts its caps to half the day.
- **Rework and retire:** 0 escapes after 15 posts with S in the bottom third is flagged
  "rework" in the weekly report and gets half its weekly cap; still 0 escapes after 25
  posts retires it to one probe every 21 days. At least 3 arms always stay active.
- **Never filler:** a slot no arm can fill stays empty (plan_day keeps a small daily floor
  through the classic planner).

Everything here is computed from the database on each run, so there is no state to drift:
the bandit picks up where it left off after any restart.
"""

from __future__ import annotations

import logging
import math
import random
import statistics
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta, timezone

from app.utils import json_loads

LOG = logging.getLogger(__name__)

PRIOR = (0.25, 4.75)
ESCAPE_FLOOR = 300.0
ESCAPE_MULTIPLE = 3.0
ESCAPE_WINDOW_H = (72.0, 96.0)
BASELINE_DAYS = 30
STATS_DAYS = 200
S_TILT = 0.15
LAUNCH_FLOOR = (10, 21)  # posts, within this many days of an arm's first post
SCALE_RULE = (3, 15)  # escapes, within this many first resolved posts
REWORK_AFTER = 15
RETIRE_AFTER = 25
PROBE_DAYS = 21
MIN_ACTIVE = 3
MIN_DAILY = 2  # plan_day keeps at least this many reels a day through the classic planner
INTERN_CONTROL = 1 / 3  # share of intern-capable reels rendered without the intern

CLASSIC_ARMS = ("job_alert", "job_list", "redline", "chat", "hack")
ARM_OF_FORMAT = {"countdown": "job_list", "spotlight": "job_list", "pay_tiers": "job_list"}
CLASSIC_CATEGORY = {
    "job_alert": "openings_job_alert", "job_list": "openings_job_alert", "redline": "resume_portfolio",
    "chat": "interview_prep", "hack": "application_strategy",
}
# (per day, per week); None means no weekly cap.
CAPS: dict[str, tuple[int, int | None]] = {
    "higher_lower": (1, 4),  # real chains only; 4 a week as supply allows (4.2)
    "oa": (1, 4),  # 4 a week for 3 weeks, then 2 unless it escapes (4.2)
    "pov": (2, None),
    "job_alert": (1, None),
    "job_list": (1, 3),
    "redline": (1, 3),
    "chat": (1, 3),
    "hack": (1, 4),  # verified supply over 13 weeks (4.2)
}
DEFAULT_CAPS = (1, 4)
INTERN_ARMS = {"higher_lower", "oa"}
SKIPPED_STATUSES = {"failed", "cancelled", "skipped", "rejected", "expired"}  # never posted: no cap used


def arm_of(fmt: str | None) -> str | None:
    """The bandit arm a script format belongs to; None for generic reels."""

    fmt = str(fmt or "").strip()
    if not fmt:
        return None
    return ARM_OF_FORMAT.get(fmt, fmt)


# -------------------------------------------------------------- outcomes --


@dataclass
class Outcome:
    media_id: str
    arm: str
    published_at: datetime
    reach72: float | None
    threshold: float

    @property
    def resolved(self) -> bool:
        return self.reach72 is not None

    @property
    def escaped(self) -> bool:
        return self.reach72 is not None and self.reach72 >= self.threshold


def _snapshots_72h(db) -> dict[str, float]:
    low, high = ESCAPE_WINDOW_H
    try:
        with db.connect() as conn:
            rows = conn.execute(
                "SELECT instagram_media_id, reach FROM insight_snapshots "
                "WHERE age_hours >= ? AND age_hours <= ? AND reach IS NOT NULL ORDER BY fetched_at",
                (low, high),
            ).fetchall()
    except Exception:  # an old database without snapshots
        return {}
    first: dict[str, float] = {}
    for media_id, reach in rows:
        first.setdefault(str(media_id), float(reach))
    return first


def escape_threshold(prior_reaches: list[float]) -> float:
    if not prior_reaches:
        return ESCAPE_FLOOR
    return max(ESCAPE_FLOOR, ESCAPE_MULTIPLE * float(statistics.median(prior_reaches)))


def reel_outcomes(db, now: datetime | None = None) -> list[Outcome]:
    """Every reel of a known arm, oldest first, with its 72 h reach (None while pending)."""

    from app.insight.performance import load_reels

    now = now or datetime.now(timezone.utc)
    reels = sorted((r for r in load_reels(db, days=STATS_DAYS, min_age_hours=0) if r.published_at), key=lambda r: r.published_at)
    snaps = _snapshots_72h(db)
    settled = [(r.published_at, r.reach) for r in reels if (r.age_hours or 0) >= 24]
    out: list[Outcome] = []
    for reel in reels:
        arm = arm_of(reel.format)
        if not arm:
            continue
        reach72 = snaps.get(reel.media_id)
        if reach72 is None:
            fetched_age = reel.age_hours
            if fetched_age is not None and fetched_age >= ESCAPE_WINDOW_H[0]:
                reach72 = reel.reach
            elif (now - reel.published_at).total_seconds() >= 10 * 86400:
                reach72 = reel.reach  # never fetched after 72 h: use what there is
        since = reel.published_at - timedelta(days=BASELINE_DAYS)
        prior = [reach for when, reach in settled if since <= when < reel.published_at]
        out.append(Outcome(reel.media_id, arm, reel.published_at, reach72, escape_threshold(prior)))
    return out


# ----------------------------------------------------------------- stats --


@dataclass
class ArmStats:
    arm: str
    trials: int = 0
    escapes: int = 0
    pending: int = 0
    early_escapes: int = 0  # escapes within the first SCALE_RULE[1] resolved posts
    score: float = 0.0  # S: 0 is the account average (log scale)
    scored: bool = False
    status: str = "launch"
    first_post: date | None = None
    last_post: date | None = None
    posts_since_launch: int = 0
    posts_7d: int = 0
    posts_today: int = 0

    @property
    def mean(self) -> float:
        a, b = PRIOR
        return (a + self.escapes) / (a + b + self.trials)

    def draw(self, rng: random.Random) -> float:
        a, b = PRIOR
        sample = rng.betavariate(a + self.escapes, b + max(self.trials - self.escapes, 0))
        return sample * (1 + S_TILT * max(-1.0, min(1.0, self.score)))


def arm_stats(db, arms: list[str], run_date: date, recent_scripts: list[dict] | None = None,
              now: datetime | None = None) -> dict[str, ArmStats]:
    stats = {arm: ArmStats(arm) for arm in arms}
    try:
        outcomes = reel_outcomes(db, now)
    except Exception:
        LOG.exception("escape outcomes unavailable; the bandit runs on its prior")
        outcomes = []
    for outcome in outcomes:
        entry = stats.get(outcome.arm)
        if entry is None:  # a format that is no longer an arm (or never was: carousels)
            continue
        if not outcome.resolved:
            entry.pending += 1
            continue
        entry.trials += 1
        if outcome.escaped:
            entry.escapes += 1
            if entry.trials <= SCALE_RULE[1]:
                entry.early_escapes += 1
    try:
        from app.insight.performance import load_reels, score_groups

        groups = score_groups(load_reels(db, days=60), key=lambda reel: arm_of(reel.format), min_posts=3)
        for arm, group in groups.items():
            if arm in stats and group is not None:
                stats[arm].score = float(getattr(group, "score", 0.0) or 0.0)
                stats[arm].scored = True
    except Exception:
        LOG.exception("S scores unavailable; draws are not tilted")
    _post_counts(stats, recent_scripts or [], run_date)
    _statuses(stats, run_date)
    return stats


def _script_day(row: dict) -> date | None:
    text = str(row.get("script_date") or row.get("scheduled_at") or "")[:10]
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


def _post_counts(stats: dict[str, ArmStats], recent_scripts: list[dict], run_date: date) -> None:
    for row in recent_scripts:
        if str(row.get("status") or "") in SKIPPED_STATUSES:
            continue
        meta = json_loads(row.get("metadata_json"), default={}) or {}
        arm = arm_of(meta.get("format"))
        day = _script_day(row)
        if arm not in stats or day is None or day > run_date:
            continue
        entry = stats[arm]
        entry.first_post = day if entry.first_post is None else min(entry.first_post, day)
        entry.last_post = day if entry.last_post is None else max(entry.last_post, day)
        if (run_date - day).days < 7:
            entry.posts_7d += 1
        if day == run_date:
            entry.posts_today += 1
    for entry in stats.values():
        if entry.first_post is None:
            continue
        for row in recent_scripts:
            meta = json_loads(row.get("metadata_json"), default={}) or {}
            day = _script_day(row)
            if (arm_of(meta.get("format")) == entry.arm and day is not None and str(row.get("status") or "") not in SKIPPED_STATUSES
                    and (day - entry.first_post).days < LAUNCH_FLOOR[1]):
                entry.posts_since_launch += 1


def _statuses(stats: dict[str, ArmStats], run_date: date) -> None:
    scored = sorted((entry.score for entry in stats.values() if entry.scored))
    bottom_third = scored[len(scored) // 3] if len(scored) >= 3 else None

    def weak(entry: ArmStats) -> bool:
        return bottom_third is None or not entry.scored or entry.score < bottom_third  # strictly the lowest third

    for entry in stats.values():
        if entry.early_escapes >= SCALE_RULE[0]:
            entry.status = "scale"
        elif entry.trials >= RETIRE_AFTER and entry.escapes == 0 and weak(entry):
            entry.status = "retired"
        elif entry.trials >= REWORK_AFTER and entry.escapes == 0 and weak(entry):
            entry.status = "rework"
        elif entry.trials < REWORK_AFTER:
            entry.status = "launch"
        else:
            entry.status = "live"
    # Never fewer than MIN_ACTIVE arms: bring back the best-scoring retired ones.
    active = [entry for entry in stats.values() if entry.status != "retired"]
    if len(active) < MIN_ACTIVE:
        retired = sorted((entry for entry in stats.values() if entry.status == "retired"), key=lambda e: (-e.score, e.arm))
        for entry in retired[: MIN_ACTIVE - len(active)]:
            entry.status = "rework"


def caps_for(entry: ArmStats, run_date: date, slots: int, sustain: int | None = None) -> tuple[int, int | None]:
    """(per day, per week) for an arm; ``sustain`` is its library's sustainable weekly rate."""

    day, week = _caps(entry, run_date, slots)
    if sustain is not None and day > 0:
        week = sustain if week is None else min(week, sustain)
    return day, week


def _caps(entry: ArmStats, run_date: date, slots: int) -> tuple[int, int | None]:
    day, week = CAPS.get(entry.arm, DEFAULT_CAPS)
    if entry.status == "scale":
        return max(day, math.ceil(slots / 2)), None
    if entry.status == "retired":
        probe = entry.last_post is None or (run_date - entry.last_post).days >= PROBE_DAYS
        return (1, 1) if probe else (0, 0)
    if entry.status == "rework":
        week = max(1, (week if week is not None else 7) // 2)
    if entry.arm == "oa" and entry.first_post is not None and (run_date - entry.first_post).days >= 21 and entry.escapes == 0:
        week = min(week or 2, 2)
    return day, week


def sustain_caps(db, specs: dict) -> dict[str, int]:
    """Weekly ceilings for segments that draw on a content library. An item comes back only
    after the segment's repeat window, so size x 7 / window a week never runs the library
    dry, even for an arm that is scaling; library growth raises the ceiling on its own."""

    from app.writing import content_library

    caps: dict[str, int] = {}
    for name, spec in specs.items():
        kind, days = getattr(spec, "library", ""), getattr(spec, "repeat_days", 0)
        if not kind or not days:
            continue
        try:
            size = len(content_library.items(kind, db))
        except Exception:
            continue
        caps[name] = max(1, size * 7 // days)
    return caps


# --------------------------------------------------------------- planner --


class ShowPlanner:
    """Fills slots one at a time: ``next(topic)`` returns (script, topic) or (None, topic)."""

    def __init__(self, db, settings, run_date: date, planner, now: datetime | None = None,
                 source_items: list[dict] | None = None):
        from app.writing import segments

        self.db = db
        self.settings = settings
        self.run_date = run_date
        self.planner = planner
        self.rng = random.Random(f"show:{run_date.isoformat()}")
        self.specs = {spec.name: spec for spec in segments.segments(include_bench=False)}
        self.sustain = sustain_caps(db, self.specs)
        recent = db.recent_scripts(days=150)
        ordered = sorted(recent, key=lambda row: str(row.get("scheduled_at", "")), reverse=True)
        self.hook_ids: list[str] = []
        self.hook_dates: dict[str, date] = {}
        for row in ordered:
            meta = json_loads(row.get("metadata_json"), default={}) or {}
            hook_id = str(meta.get("hook_id") or "")
            self.hook_ids.append(hook_id)
            day = _script_day(row)
            if hook_id and day and hook_id not in self.hook_dates:
                self.hook_dates[hook_id] = day
        self.slots = max(1, int(getattr(settings, "posts_per_day", 5) or 5))
        self.arms = sorted(self.specs) + [arm for arm in CLASSIC_ARMS if arm not in self.specs]
        self.stats = arm_stats(db, self.arms, run_date, recent, now)
        self.day_number = show_day(db, run_date)
        jobs = list(getattr(planner, "jobs", []) or [])
        if source_items is not None:
            # The show's rule is a posting at most once a week (GROWTH_PLAN.md 4.2), not two.
            from app.insight.job_stats import records
            from app.planning.topic_mixer import open_postings

            weekly = open_postings(source_items, db.recent_scripts(days=30), run_date, days=7)
            jobs = [job for job in records(weekly) if job.level in {"intern", "new_grad"}]
        self.ctx = segments.SegmentContext(
            run_date=run_date,
            rng=random.Random(run_date.toordinal() * 7 + 3),
            jobs=jobs,
            market=getattr(planner, "market", None),
            recent_hook_ids=self.hook_ids,
            used_urls=getattr(planner, "used_urls", set()),
            db=db,
            settings=settings,
            day_number=self.day_number,
            hook_dates=self.hook_dates,
        )
        self.today: list[str] = []
        self.log: list[dict] = []

    # The order arms are tried for the next slot.
    def order(self, relax: bool = False) -> list[str]:
        """Arms to try for the next slot, best first. ``relax`` (the day's floor of MIN_DAILY
        reels) lifts weekly caps and allows one more per day; retired arms stay out."""

        boosted: list[tuple[float, str]] = []
        rest: list[tuple[float, str]] = []
        for arm in self.arms:
            entry = self.stats[arm]
            day_cap, week_cap = caps_for(entry, self.run_date, self.slots, self.sustain.get(arm))
            if relax:
                if entry.status == "retired":
                    continue
                day_cap, week_cap = day_cap + 1, None
            done_today = entry.posts_today + self.today.count(arm)
            done_week = entry.posts_7d + self.today.count(arm)
            if done_today >= day_cap or (week_cap is not None and done_week >= week_cap):
                continue
            if self.today and self.today[-1] == arm:
                continue  # never the same arm twice in a row
            draw = entry.draw(self.rng)
            deficit = self._floor_deficit(entry, done_week)
            if deficit > 0:
                boosted.append((deficit + draw, arm))
            else:
                rest.append((draw, arm))
        boosted.sort(reverse=True)
        rest.sort(reverse=True)
        order = [arm for _, arm in boosted] + [arm for _, arm in rest]
        if not order and self.today:  # only the previous arm is left: allow a repeat
            last = self.today[-1]
            entry = self.stats[last]
            day_cap, week_cap = caps_for(entry, self.run_date, self.slots, self.sustain.get(last))
            if entry.posts_today + self.today.count(last) < day_cap and (
                    week_cap is None or entry.posts_7d + self.today.count(last) < week_cap):
                order = [last]
        return order

    def _floor_deficit(self, entry: ArmStats, done_week: int) -> float:
        if entry.status == "retired":
            return 0.0
        if entry.arm in self.specs:  # launch floor: about 10 posts in the first 21 days
            if entry.first_post is None:
                return 2.0
            elapsed = (self.run_date - entry.first_post).days + 1
            if elapsed <= LAUNCH_FLOOR[1]:
                expected = LAUNCH_FLOOR[0] * elapsed / LAUNCH_FLOOR[1]
                have = entry.posts_since_launch + self.today.count(entry.arm)
                if have < expected:
                    return 1.0 + (expected - have) / LAUNCH_FLOOR[0]
        if done_week == 0 and entry.last_post is not None:  # every live arm runs once a week
            return 0.5
        return 0.0

    def _build(self, arm: str):
        try:
            if arm in self.specs:
                self.ctx.intern = arm not in INTERN_ARMS or self.rng.random() >= INTERN_CONTROL
                script = self.specs[arm].build(self.ctx)
                if script is not None:
                    self.ctx.used_urls.update(job.url for job in script.jobs)
                    self.ctx.recent_hook_ids.insert(0, script.hook_id)
                    if hasattr(self.planner, "recent_hook_ids"):
                        self.planner.recent_hook_ids.insert(0, script.hook_id)
            else:
                script = self.planner.build_format(arm)
        except Exception:
            LOG.exception("arm %s failed to build; trying the next one", arm)
            return None
        if script is None or not script.lines or len(script.scenes) != len(script.lines):
            return None
        return script

    def next(self, topic, relax: bool = False):
        for arm in self.order(relax):
            script = self._build(arm)
            if script is None:
                self.log.append({"slot": topic.slot_index, "arm": arm, "built": False})
                continue
            self.today.append(arm)
            meta = dict(getattr(script, "meta", None) or {})
            meta["show_arm"] = arm
            meta.setdefault("show_day", self.day_number)
            script.meta = meta
            self.log.append({"slot": topic.slot_index, "arm": arm, "built": True})
            spec = self.specs.get(arm)
            category = spec.category if spec else CLASSIC_CATEGORY.get(arm, topic.category)
            new_topic = replace(
                topic,
                category=category,
                title=str(script.lines[0])[:120],
                angle=f"show:{arm}",
                company=script.jobs[0].company if script.jobs else "",
                source_item_ids=[job.item_id for job in script.jobs],
                metadata={**(topic.metadata or {}), "show_arm": arm},
            )
            return script, new_topic
        return None, topic


# ------------------------------------------------------------- show day --

START_METRIC = "show_started"


def show_day(db, run_date: date) -> int:
    """DAY n on the badge: days since the show's first planned day, counting from 1."""

    try:
        with db.connect() as conn:
            row = conn.execute("SELECT MIN(metric_date) FROM daily_metrics WHERE metric_name = ?", (START_METRIC,)).fetchone()
        start = date.fromisoformat(str(row[0])[:10]) if row and row[0] else None
    except Exception:
        start = None
    if start is None or start > run_date:
        start = run_date
        try:
            db.set_metric(run_date.isoformat(), START_METRIC, 1, "first day the show planner ran")
        except Exception:
            LOG.exception("could not record the show's start")
    return (run_date - start).days + 1


# --------------------------------------------------------------- report --


def report_lines(db, run_date: date, slots: int = 5) -> list[str]:
    """Weekly report section: every arm's posts, escapes and what the planner will do."""

    from app.writing import segments

    specs = {spec.name: spec for spec in segments.segments(include_bench=False)}
    names = list(specs)
    arms = names + [arm for arm in CLASSIC_ARMS if arm not in names]
    stats = arm_stats(db, arms, run_date, db.recent_scripts(days=150))
    sustain = sustain_caps(db, specs)
    lines = [
        "| Arm | Posts scored | Escapes | Pending | Escape rate (posterior) | S | Status | Caps (day/week) |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for arm in sorted(stats, key=lambda name: (-stats[name].mean, name)):
        entry = stats[arm]
        day_cap, week_cap = caps_for(entry, run_date, slots, sustain.get(arm))
        lines.append(
            f"| {arm} | {entry.trials} | {entry.escapes} | {entry.pending} | {entry.mean:.1%} | "
            f"{entry.score:+.2f} | {entry.status} | {day_cap}/{week_cap if week_cap is not None else '-'} |"
        )
    lines.append("")
    lines.append(
        f"An escape is 72 h reach of at least max({ESCAPE_FLOOR:.0f}, {ESCAPE_MULTIPLE:.0f}x the trailing "
        f"{BASELINE_DAYS}-day median). Slots go to the highest Thompson draw from Beta({PRIOR[0]} + escapes, "
        f"{PRIOR[1]} + misses), tilted by S. Scale: {SCALE_RULE[0]}+ escapes in the first {SCALE_RULE[1]} posts. "
        f"Retire: 0 escapes after {RETIRE_AFTER} posts with S in the bottom third."
    )
    return lines
