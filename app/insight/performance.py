"""One score for everything the account learns from.

Hook weights, hook examples, format weights, category weights, the generated vs
hand-written share, the style experiments and the weekly report all use this
module, so they agree on what "worked" means.

Which posts count: reels only. Carousels and anything Meta files under FEED
never enter (they go to followers' feeds; one carousel with 2 likes on a reach
of 5 used to top every ranking). A reel counts once its latest insights were
fetched at least FRESH_HOURS after it went out.

Nothing is imputed. A reel without a skip rate or watch time has no retention
data; it still counts for engagement and reach, never as a made-up 90% skip.

Each group of reels (a format, a hook, an A/B arm, ...) gets three terms on a
log scale where 0 is the account average:

1. Retention (primary, weight 0.5)
     hold3 = 1 - reels_skip_rate / 100      share of viewers still watching at 3 s
     watch = average watch time / the reel's duration (render_jobs.duration_seconds),
             capped at 2 (one replay)
   For each measure, over only the group's reels that have it (n of them):
     estimate = (sum of their values + K_RETENTION x account mean) / (n + K_RETENTION)
     term     = log(estimate / account mean)
   retention = the mean of the hold3 and watch terms. A group without retention
   data gets 0 (no evidence either way) and the full prior uncertainty.

2. Engagement per reach (secondary, weight 0.3)
     events   = 3 x sends + 2 x saves + 2 x comments + likes
     exposure = max(reach, REACH_FLOOR) per reel, so 2 likes on a reach of 5 count as 2 in 20
   Empirical-Bayes (gamma-Poisson) shrinkage toward the account rate mu:
     rate       = (group events + m x mu) / (group exposure + m)
     engagement = log(rate / mu)
   The prior strength m (in reach) comes from how much the compared groups differ
   beyond chance (method of moments), kept within PRIOR_REACH. Groups that differ
   no more than chance would explain are pulled hard toward the account mean.

3. Reach lift (tertiary, weight 0.2)
     lift       = log(max(reach, REACH_FLOOR) / max(rolling median, REACH_FLOOR))
                  - the mean lift of all the reels scored, so the average reel is 0
     reach_lift = sum of the group's lifts / (n + K_REACH)
   The rolling median is the median reach of the account's other reels published
   within ROLLING_DAYS either side, so a slow drift of the whole account does not
   count for or against one group. Only reels at least MIN_AGE_HOURS old at their
   last fetch count here (younger reach is still growing). Centring matters: a
   few reels far under the median (reach of 1-20) pull the raw mean below 0, which
   would mark an ordinary group down, and a big group more than a small one.

score = 0.5 x retention + 0.3 x engagement + 0.2 x reach_lift

Every group carries n, how many of its reels had retention data, and the
approximate standard error of its score from the same model (wide when data is
thin). Consumers turn scores into bounded multipliers, clamp(exp(score), low,
high): no group ever drops to 0, so the planner keeps exploring. A consumer can
also ask for clear evidence first (min_z): groups closer to 0 than that many
standard errors of what they measured (``noise``, which leaves out the prior
uncertainty of a term without data) then keep 1.0.
"""

from __future__ import annotations

import bisect
import math
import statistics
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Callable

from app.db import Database
from app.utils import json_loads

REACH_FLOOR = 20.0
FRESH_HOURS = 6.0
MIN_AGE_HOURS = 24.0
ROLLING_DAYS = 7
MIN_NEIGHBOURS = 5
K_RETENTION = 3.0
K_REACH = 3.0
PRIOR_REACH = (50.0, 200.0, 2000.0)  # min, default (fewer than 3 groups to compare), max
WEIGHTS = {"retention": 0.5, "engagement": 0.3, "reach": 0.2}
EVENT_WEIGHTS = {"shares": 3.0, "saved": 2.0, "comments": 2.0, "likes": 1.0}
MAX_WATCH_FRACTION = 2.0
# Only used for uncertainty while the account has too little retention data of its own
# (production, Dec 2026: 82% median skip with an 8.4-point spread; 11% of the runtime watched).
PRIOR_HOLD = (0.18, 0.084)
PRIOR_WATCH = (0.11, 0.05)
PRIOR_LIFT_SD = 0.3
START_METRIC = "learning_v2_started"
# Render-time choices saved at the top level of the render metadata (CONTRACTS.md, section 4);
# they join the reel's variant so the A/B summary reports them like planned arms.
RENDER_ARMS = ("music_source", "voice_mode")


@dataclass
class Reel:
    media_id: str
    published_at: datetime | None = None
    fetched_at: datetime | None = None
    hook: str = ""
    hook_id: str = ""
    format: str = ""
    category: str = ""
    variant: dict = field(default_factory=dict)
    duration_s: float | None = None
    reach: float = 0.0
    views: float | None = None
    shares: float = 0.0
    saved: float = 0.0
    likes: float = 0.0
    comments: float = 0.0
    skip_rate: float | None = None
    avg_watch_ms: float | None = None
    planned_on: date | None = None  # the day its script was planned (scripts.script_date)

    @property
    def hold(self) -> float | None:
        """Share of plays still watching at 3 seconds, or None when not measured."""

        return None if self.skip_rate is None else min(max(1 - self.skip_rate / 100, 0.0), 1.0)

    @property
    def watch_s(self) -> float | None:
        return self.avg_watch_ms / 1000 if self.avg_watch_ms else None

    @property
    def watch(self) -> float | None:
        """Average watch time as a fraction of the reel's duration, or None."""

        if not self.watch_s or not self.duration_s:
            return None
        return min(self.watch_s / self.duration_s, MAX_WATCH_FRACTION)

    @property
    def events(self) -> float:
        return sum(weight * getattr(self, name) for name, weight in EVENT_WEIGHTS.items())

    @property
    def exposure(self) -> float:
        return max(self.reach, REACH_FLOOR)

    @property
    def age_hours(self) -> float | None:
        if self.published_at is None or self.fetched_at is None:
            return None
        return (self.fetched_at - self.published_at).total_seconds() / 3600

    @property
    def mature(self) -> bool:
        """Old enough at its last fetch for its reach to count (unknown age counts)."""

        age = self.age_hours
        return age is None or age >= MIN_AGE_HOURS


def _when(value) -> datetime | None:
    try:
        parsed = datetime.fromisoformat(str(value))
    except (TypeError, ValueError):
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _day(value) -> date | None:
    try:
        return date.fromisoformat(str(value)[:10]) if value else None
    except ValueError:
        return None


def _meta(value) -> dict:
    meta = json_loads(value, default={}) if value else {}
    return meta if isinstance(meta, dict) else {}


def _positive(value) -> float | None:
    """Views and watch time of 0 were stored for "not returned"; they are not measurements."""

    try:
        return float(value) if value is not None and float(value) > 0 else None
    except (TypeError, ValueError):
        return None


def is_reel(post_meta: dict, script_meta: dict, render_meta: dict, category: str | None) -> bool:
    """False for carousels (the Sunday roundup) and anything Meta files under FEED."""

    if "carousel" in (post_meta.get("format"), script_meta.get("format"), render_meta.get("format")):
        return False
    if category == "jobs_roundup":
        return False
    return str(post_meta.get("media_product_type") or "REELS").upper() in {"REELS", "REEL"}


_REELS_SQL = """
    SELECT i.instagram_media_id, i.fetched_at, i.reach, i.views, i.saved, i.shares, i.likes, i.comments,
           i.avg_watch_ms, i.skip_rate, COALESCE(i.category, t.category), p.published_at, p.metadata_json,
           COALESCE(s.hook, p.hook), s.metadata_json, r.duration_seconds, r.metadata_json, s.script_date
    FROM post_insights i
    LEFT JOIN published_posts p ON p.instagram_media_id = i.instagram_media_id
    LEFT JOIN scripts s ON s.id = COALESCE(i.script_id, p.script_id)
    LEFT JOIN content_topics t ON t.id = s.topic_id
    LEFT JOIN publish_jobs j ON j.id = p.publish_job_id
    LEFT JOIN render_jobs r ON r.id = j.render_job_id
"""


def load_reels(db: Database, days: int | None = None, min_age_hours: float = FRESH_HOURS) -> list[Reel]:
    """Reels with insights, newest first. Missing retention stays None.

    ``days`` keeps reels published (or, if unknown, fetched) in that many days.
    ``min_age_hours`` leaves out reels whose latest fetch came too soon after posting.
    """

    with db.connect() as conn:
        rows = conn.execute(_REELS_SQL).fetchall()
    since = datetime.now(timezone.utc) - timedelta(days=days) if days else None
    reels: list[Reel] = []
    seen: set[str] = set()
    for (media_id, fetched_at, reach, views, saved, shares, likes, comments, watch_ms, skip_rate,
         category, published_at, post_json, hook, script_json, duration, render_json, script_date) in rows:
        if media_id in seen:
            continue
        seen.add(media_id)
        post_meta, script_meta, render_meta = _meta(post_json), _meta(script_json), _meta(render_json)
        if not is_reel(post_meta, script_meta, render_meta, category):
            continue
        variant: dict = {}
        for source in (script_meta, render_meta):  # a render can add keys (e.g. music_source)
            if isinstance(source.get("variant"), dict):
                variant.update(source["variant"])
        for name in RENDER_ARMS:
            if name not in variant and isinstance(render_meta.get(name), (str, int, float)):
                variant[name] = render_meta[name]
        posted = post_meta.get("features") if isinstance(post_meta.get("features"), dict) else {}
        if isinstance(posted.get("music_source"), str) and posted["music_source"]:
            # What the reel went out with: a track that did not attach leaves "none",
            # whatever the render planned.
            variant["music_source"] = posted["music_source"]
        reel = Reel(
            media_id=str(media_id),
            published_at=_when(published_at),
            planned_on=_day(script_date),
            fetched_at=_when(fetched_at),
            hook=str(hook or ""),
            hook_id=str(script_meta.get("hook_id") or ""),
            format=str(script_meta.get("format") or ""),
            category=str(category or ""),
            variant=variant,
            duration_s=_positive(duration),
            reach=float(reach or 0),
            views=_positive(views),
            shares=float(shares or 0),
            saved=float(saved or 0),
            likes=float(likes or 0),
            comments=float(comments or 0),
            skip_rate=None if skip_rate is None else float(skip_rate),
            avg_watch_ms=_positive(watch_ms),
        )
        if min_age_hours and reel.age_hours is not None and reel.age_hours < min_age_hours:
            continue
        when = reel.published_at or reel.fetched_at
        if since is not None and (when is None or when < since):
            continue
        reels.append(reel)
    oldest = datetime.min.replace(tzinfo=timezone.utc)
    reels.sort(key=lambda reel: reel.published_at or reel.fetched_at or oldest, reverse=True)
    return reels


@dataclass
class GroupScore:
    n: int
    n_retention: int
    score: float          # log scale; 0 = account average
    uncertainty: float    # approximate standard error of score
    retention: float      # the three terms (log scale), for reports
    engagement: float
    reach_lift: float
    reach: float          # summed over the group's reels
    median_reach: float
    median_skip: float | None
    median_watch_s: float | None
    shares: float
    saved: float
    likes: float
    comments: float
    # Standard error from the terms this group has data for. A term without data is
    # exactly 0 and adds no noise; its share of ``uncertainty`` is ignorance, not noise.
    noise: float = 0.0

    def multiplier(self, low: float, high: float) -> float:
        return max(low, min(high, math.exp(self.score)))

    def per_1k(self, action: str) -> float:
        return 1000 * getattr(self, action) / self.reach if self.reach > 0 else 0.0


@dataclass
class _Baseline:
    hold: tuple[float, float] | None
    watch: tuple[float, float] | None
    rate: float
    dispersion: float
    lifts: dict[str, float]
    lift_sd: float


def _mean_sd(values: list[float], prior_sd: float) -> tuple[float, float] | None:
    if not values:
        return None
    sd = statistics.stdev(values) if len(values) >= 3 else prior_sd
    return statistics.fmean(values), max(sd, 1e-3)


def _reach_lifts(reels: list[Reel]) -> dict[str, float]:
    """media id -> log(reach / rolling median reach), for reels old enough to judge."""

    mature = [reel for reel in reels if reel.mature]
    if not mature:
        return {}
    overall = statistics.median(reel.reach for reel in mature)
    dated = sorted((reel for reel in mature if reel.published_at), key=lambda reel: reel.published_at)
    stamps = [reel.published_at.timestamp() for reel in dated]
    window = ROLLING_DAYS * 86400
    lifts = {}
    for reel in mature:
        median = overall
        if reel.published_at is not None:
            at = reel.published_at.timestamp()
            lo, hi = bisect.bisect_left(stamps, at - window), bisect.bisect_right(stamps, at + window)
            near = [other.reach for other in dated[lo:hi] if other is not reel]
            if len(near) >= MIN_NEIGHBOURS:
                median = statistics.median(near)
        lifts[reel.media_id] = math.log(max(reel.reach, REACH_FLOOR) / max(median, REACH_FLOOR))
    return lifts


def _baseline(reels: list[Reel]) -> _Baseline:
    totals = {name: sum(getattr(reel, name) for reel in reels) for name in EVENT_WEIGHTS}
    weighted = sum(EVENT_WEIGHTS[name] * total for name, total in totals.items())
    squared = sum(EVENT_WEIGHTS[name] ** 2 * total for name, total in totals.items())
    exposure = sum(reel.exposure for reel in reels)
    raw = _reach_lifts(reels)
    centre = statistics.fmean(raw.values()) if raw else 0.0
    lifts = {media_id: lift - centre for media_id, lift in raw.items()}  # 0 = the account's average reel
    return _Baseline(
        hold=_mean_sd([reel.hold for reel in reels if reel.hold is not None], PRIOR_HOLD[1]),
        watch=_mean_sd([reel.watch for reel in reels if reel.watch is not None], PRIOR_WATCH[1]),
        rate=weighted / exposure if exposure else 0.0,
        dispersion=squared / weighted if weighted else 1.0,
        lifts=lifts,
        lift_sd=statistics.stdev(lifts.values()) if len(lifts) >= 3 else PRIOR_LIFT_SD,
    )


def _prior_reach(groups: list[list[Reel]], base: _Baseline) -> float:
    """Empirical-Bayes prior strength, in reach: small when groups really differ."""

    low, default, high = PRIOR_REACH
    sizes = [(sum(reel.events for reel in group), sum(reel.exposure for reel in group)) for group in groups]
    total = sum(exposure for _, exposure in sizes)
    if len(sizes) < 3 or base.rate <= 0 or total <= 0:
        return default
    observed = sum(exposure * (events / exposure - base.rate) ** 2 for events, exposure in sizes) / total
    chance = base.dispersion * base.rate * len(sizes) / total
    if observed <= chance:
        return high  # the groups differ no more than chance would: shrink hard
    return max(low, min(high, base.dispersion * base.rate / (observed - chance)))


def _retention(members: list[Reel], base: _Baseline) -> tuple[float, float, int]:
    """(term, standard error, reels with retention data). Missing data is never filled in."""

    terms, errors = [], []
    for name, account in (("hold", base.hold), ("watch", base.watch)):
        if account is None:
            continue
        mean, sd = account
        values = [value for value in (getattr(reel, name) for reel in members) if value is not None]
        estimate = (sum(values) + K_RETENTION * mean) / (len(values) + K_RETENTION)
        terms.append(math.log(max(estimate, 1e-3) / max(mean, 1e-3)) if values else 0.0)
        errors.append(sd / max(mean, 1e-3) / math.sqrt(len(values) + K_RETENTION))
    measured = sum(1 for reel in members if reel.hold is not None or reel.watch is not None)
    if not terms:  # nothing measured on the account yet
        return 0.0, PRIOR_HOLD[1] / PRIOR_HOLD[0] / math.sqrt(K_RETENTION), measured
    return statistics.fmean(terms), math.sqrt(sum(error * error for error in errors)) / len(errors), measured


def _median(values: list[float]) -> float | None:
    return statistics.median(values) if values else None


def _score(members: list[Reel], base: _Baseline, prior: float) -> GroupScore:
    retention, retention_se, measured = _retention(members, base)
    events = sum(reel.events for reel in members)
    exposure = sum(reel.exposure for reel in members)
    if base.rate > 0:
        rate = (events + prior * base.rate) / (exposure + prior)
        engagement = math.log(rate / base.rate)
        engagement_se = math.sqrt(base.dispersion / (events + prior * base.rate))
    else:  # no sends, saves, likes or comments anywhere yet
        engagement, engagement_se = 0.0, 1.0
    lifts = [base.lifts[reel.media_id] for reel in members if reel.media_id in base.lifts]
    reach_lift = sum(lifts) / (len(lifts) + K_REACH)
    reach_se = base.lift_sd / math.sqrt(len(lifts) + K_REACH)
    w = WEIGHTS
    terms = (  # (weight, standard error, does this group have data for the term?)
        (w["retention"], retention_se, measured > 0),
        (w["engagement"], engagement_se, base.rate > 0),
        (w["reach"], reach_se, bool(lifts)),
    )
    return GroupScore(
        n=len(members),
        n_retention=measured,
        score=w["retention"] * retention + w["engagement"] * engagement + w["reach"] * reach_lift,
        uncertainty=math.sqrt(sum((weight * se) ** 2 for weight, se, _ in terms)),
        retention=retention,
        engagement=engagement,
        reach_lift=reach_lift,
        reach=sum(reel.reach for reel in members),
        median_reach=statistics.median(reel.reach for reel in members),
        median_skip=_median([reel.skip_rate for reel in members if reel.skip_rate is not None]),
        median_watch_s=_median([reel.watch_s for reel in members if reel.watch_s is not None]),
        shares=sum(reel.shares for reel in members),
        saved=sum(reel.saved for reel in members),
        likes=sum(reel.likes for reel in members),
        comments=sum(reel.comments for reel in members),
        noise=math.sqrt(sum((weight * se) ** 2 for weight, se, has_data in terms if has_data)),
    )


def score_groups(reels: list[Reel], key: Callable[[Reel], str | None], min_posts: int = 1) -> dict[str, GroupScore]:
    """Score each group of ``reels`` (by ``key``; None or "" = left out) against all of ``reels``."""

    if not reels:
        return {}
    base = _baseline(reels)
    groups: dict[str, list[Reel]] = {}
    for reel in reels:
        name = key(reel)
        if name:
            groups.setdefault(name, []).append(reel)
    groups = {name: members for name, members in groups.items() if len(members) >= min_posts}
    prior = _prior_reach(list(groups.values()), base)
    return {name: _score(members, base, prior) for name, members in groups.items()}


def multipliers(groups: dict[str, GroupScore], low: float, high: float, min_z: float = 0.0) -> dict[str, float]:
    """Bounded planner multipliers; {} until at least two groups can be compared.

    With ``min_z``, a group whose score is within min_z standard errors (``noise``: what
    it measured, not what it has no data for) of the account average keeps 1.0.
    """

    if len(groups) < 2:
        return {}
    return {
        name: 1.0 if abs(group.score) <= min_z * group.noise else round(group.multiplier(low, high), 3)
        for name, group in groups.items()
    }


def library_source(hook_id: str) -> str | None:
    """'generated' for fmt:<format>:g<id>, 'handwritten' for fmt:<format>:<digits>, else None."""

    parts = (hook_id or "").split(":")
    if len(parts) != 3 or parts[0] != "fmt":
        return None
    key = parts[2]
    if key.isdigit():
        return "handwritten"
    if key[:1] == "g" and key[1:].isdigit():
        return "generated"
    return None


def learning_start(db: Database) -> date | None:
    """The day this learning loop first ran live (the growth gates count from it)."""

    with db.connect() as conn:
        row = conn.execute("SELECT MIN(metric_date) FROM daily_metrics WHERE metric_name = ?", (START_METRIC,)).fetchone()
    try:
        return date.fromisoformat(row[0]) if row and row[0] else None
    except ValueError:
        return None


def mark_learning_start(db: Database, day: date) -> date:
    start = learning_start(db)
    if start is None:
        db.set_metric(day.isoformat(), START_METRIC, 1.0, "first live run of the retention-first learning loop")
        start = day
    return start
