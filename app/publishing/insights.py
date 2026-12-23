"""Close the loop: read each Reel's performance and steer the daily mix.

Instagram's top ranking signals are watch time, likes per reach and sends per
reach (Mosseri, Jan 2025). This pulls reach, views, shares, saves, likes, skip
rate and watch time for recent posts, twice a day, keeps every fetch as a
snapshot, and turns the results into gentle planning weights. The scoring
itself lives in app/insight/performance.py, shared by every consumer.

Reading insights needs the ``instagram_manage_insights`` permission on the
token. Without it, collection is skipped and the default mix is used.
"""

from __future__ import annotations

import logging
import math
import re
import statistics
import time as clock
from datetime import datetime, time, timezone

from app.config import Settings
from app.db import Database
from app.deadline import Deadline
from app.insight.performance import library_source, load_reels, mark_learning_start, multipliers, score_groups
from app.publishing.instagram_meta import InstagramMetaPublisher, MetaAPIError
from app.utils import json_dumps, json_loads

LOG = logging.getLogger(__name__)

# Richest set first. Reels report watch time and skip rate; photos and carousels
# do not, and older API versions lack some names. Each post falls back on its own:
# one carousel used to strip views, watch time and skip rate from every older reel
# fetched after it in the same run, which left the learning loop nearly blind.
METRIC_SETS = (
    "reach,views,saved,shares,likes,comments,ig_reels_avg_watch_time,reels_skip_rate",
    "reach,views,saved,shares,likes,comments,ig_reels_avg_watch_time",
    "reach,views,saved,shares,likes,comments",
    "reach,saved,shares,likes,comments",
)
FULL_METRICS = METRIC_SETS[0]
CORE_METRICS = METRIC_SETS[-1]


# Graph API throttling (app, user, page and Instagram rate limits): stop for today
# rather than burn the hour's budget right before this run's post goes out.
THROTTLE_CODES = {4, 17, 32, 613, 80001, 80002}


def _code(exc: Exception) -> int | None:
    code = getattr(exc, "code", None)
    if code is None:
        match = re.search(r"(\d+): ", str(exc))
        code = int(match.group(1)) if match else None
    return code


def _permission_problem(exc: Exception) -> bool:
    return "permission" in str(exc).lower() or _code(exc) == 200


# Graph's answer for a deleted post (code 100, subcode 33): "Object with ID ... does not exist,
# cannot be loaded due to missing permissions, or does not support this operation". It
# mentions permissions, so it is told apart from a real permission problem and skipped on
# its own. When the first few posts of a run all answer this way and none loads, the token
# has more likely lost access to the account: the run stops.
MISSING_LIMIT = 3


def _post_missing(exc: Exception) -> bool:
    return _code(exc) == 100 and "does not exist" in str(exc).lower()


def _metric_unsupported(exc: Exception) -> bool:
    return _code(exc) == 100 and "metric" in str(exc).lower()


def _fetch_insights(publisher: InstagramMetaPublisher, media_id: str, token: str, start: int = 0) -> tuple[dict, int]:
    """Insights for one post with the richest metric set it supports, from ``start`` down.

    Returns (payload, index of the set used). Only "metric not supported" errors move
    on to a smaller set; anything else (missing post, throttling) is raised.
    """

    last_error: Exception | None = None
    for index in range(start, len(METRIC_SETS)):
        try:
            payload = publisher._request("GET", f"{media_id}/insights", params={"metric": METRIC_SETS[index], "access_token": token})
            return payload, index
        except MetaAPIError as exc:
            if not _metric_unsupported(exc):
                raise
            last_error = exc
    raise last_error or MetaAPIError(f"no metric set worked for {media_id}")


def _values(payload: dict) -> dict[str, float]:
    values: dict[str, float] = {}
    for item in payload.get("data", []):
        name = item.get("name")
        points = item.get("values") or []
        value = points[0].get("value") if points else item.get("total_value", {}).get("value")
        if isinstance(value, (int, float)):
            values[name] = float(value)
    return values


# post_insights column -> the metric that fills it.
COLUMNS = {
    "reach": "reach",
    "views": "views",
    "saved": "saved",
    "shares": "shares",
    "likes": "likes",
    "comments": "comments",
    "avg_watch_ms": "ig_reels_avg_watch_time",
    "skip_rate": "reels_skip_rate",
}
# A lifetime count or an average cannot drop to 0 once measured; 0 meant "not returned".
NEVER_ZERO = {"views", "avg_watch_ms"}


def _merge_previous(db: Database, row: dict, values: dict[str, float]) -> dict:
    """The latest values, except that a metric this fetch lacked keeps its stored value.

    A fetch can miss metrics (a smaller fallback set, a hiccup at Meta); it must never
    erase a skip rate, watch time or view count that was measured earlier.
    """

    with db.connect() as conn:
        old = conn.execute(
            f"SELECT {', '.join(COLUMNS)}, raw_json FROM post_insights WHERE instagram_media_id = ?",
            (row["instagram_media_id"],),
        ).fetchone()
    if not old:
        return row
    previous = dict(zip(COLUMNS, old[: len(COLUMNS)]))
    old_raw = json_loads(old[len(COLUMNS)], default={})
    old_raw = old_raw if isinstance(old_raw, dict) else {}
    merged, raw = dict(row), dict(values)
    for column, metric in COLUMNS.items():
        kept = previous[column]
        lacking = metric not in values or (column in NEVER_ZERO and not values.get(metric))
        if not lacking or kept is None or (column in NEVER_ZERO and not kept):
            continue
        merged[column] = kept
        if metric in old_raw:
            raw[metric] = old_raw[metric]
    merged["raw_json"] = json_dumps(raw)
    return merged


def _save_snapshot(db: Database, post: dict, values: dict[str, float], fetched_at: datetime) -> None:
    """Append-only history: one row per fetch, NULL for each metric this fetch did not return."""

    age = None
    try:
        published = datetime.fromisoformat(str(post.get("published_at")))
        published = published if published.tzinfo else published.replace(tzinfo=timezone.utc)
        age = round((fetched_at - published).total_seconds() / 3600, 2)
    except (TypeError, ValueError):
        pass
    media_id = post["instagram_media_id"]
    with db.connect() as conn:
        found = conn.execute("SELECT MAX(id) FROM published_posts WHERE instagram_media_id = ?", (media_id,)).fetchone()
        conn.execute(
            """
            INSERT INTO insight_snapshots(post_id, instagram_media_id, fetched_at, age_hours, reach, views, saved,
                                          shares, likes, comments, avg_watch_ms, skip_rate, raw_json)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                found[0] if found else None, media_id, fetched_at.isoformat(), age,
                *(values.get(metric) for metric in COLUMNS.values()), json_dumps(values),
            ),
        )


def collect_insights(
    db: Database,
    settings: Settings,
    days: int = 14,
    budget_seconds: float | None = None,
    posts: list[dict] | None = None,
) -> dict[str, int]:
    """One insights call per post, newest first: ``posts``, or everything published in ``days``.

    Every fetch is kept as a snapshot. ``budget_seconds`` stops the run early.
    """

    stats = {"posts": 0, "updated": 0, "skipped": 0}
    posts = db.posts_for_insights(days) if posts is None else posts
    stats["posts"] = len(posts)
    if not posts or settings.dry_run or not settings.instagram_access_token:
        return stats
    publisher = InstagramMetaPublisher(settings)
    try:
        token, _ = publisher.publish_credentials()
    except Exception as exc:
        LOG.warning("Insights skipped: %s", exc)
        return stats
    deadline = clock.monotonic() + budget_seconds if budget_seconds else None
    # Remember the richest set that works per kind of post, so a run costs at most a
    # few extra calls (posts come newest first; older reels may lack newer metrics).
    start = {"carousel": 0, "reel": 0}
    for post in posts:
        if deadline is not None and clock.monotonic() > deadline:
            stats["timed_out"] = 1
            stats["skipped"] += len(posts) - stats["updated"] - stats["skipped"]
            LOG.warning("Insights stopped at the time budget; %s posts left for the next run", stats["skipped"])
            return stats
        media_id = post["instagram_media_id"]
        kind = "carousel" if post.get("format") == "carousel" else "reel"
        try:
            payload, start[kind] = _fetch_insights(publisher, media_id, token, start[kind])
        except MetaAPIError as exc:
            if _post_missing(exc):
                stats["missing"] = stats.get("missing", 0) + 1
                stats["skipped"] += 1
                LOG.warning("Insights: post %s no longer exists on Instagram; skipped", media_id)
                try:  # an empty snapshot: the backfill moves on to the next reel
                    _save_snapshot(db, post, {}, datetime.now(timezone.utc))
                except Exception as save_exc:
                    LOG.warning("Insights snapshot not saved (%s)", type(save_exc).__name__)
                if not stats["updated"] and stats["missing"] >= MISSING_LIMIT:
                    LOG.warning("Insights: the first %s posts could not be loaded; stopping this run", MISSING_LIMIT)
                    stats["no_access"] = 1
                    stats["skipped"] += len(posts) - stats["updated"] - stats["skipped"]
                    return stats
                continue
            if _permission_problem(exc):
                LOG.warning("Insights need the instagram_manage_insights permission; skipping (%s)", exc)
                stats["skipped"] = len(posts)
                return stats
            if _code(exc) in THROTTLE_CODES:
                LOG.warning("Insights rate-limited by Meta; stopping until tomorrow (%s)", exc)
                stats["rate_limited"] = 1
                stats["skipped"] += len(posts) - stats["updated"] - stats["skipped"]
                return stats
            LOG.warning("Insights failed for %s: %s", media_id, exc)
            stats["skipped"] += 1
            continue
        except Exception as exc:
            LOG.warning("Insights failed for %s: %s", media_id, exc)
            stats["skipped"] += 1
            continue
        values = _values(payload)
        fetched_at = datetime.now(timezone.utc)
        row = {
            "instagram_media_id": media_id,
            "script_id": post.get("script_id"),
            "category": post.get("category"),
            "fetched_at": fetched_at.isoformat(),
            "reach": values.get("reach", 0),
            "views": values.get("views", 0),
            "saved": values.get("saved", 0),
            "shares": values.get("shares", 0),
            "likes": values.get("likes", 0),
            "comments": values.get("comments", 0),
            "avg_watch_ms": values.get("ig_reels_avg_watch_time", 0),
            "skip_rate": values.get("reels_skip_rate"),
            "raw_json": json_dumps(values),
        }
        db.upsert_post_insights(_merge_previous(db, row, values))
        try:
            _save_snapshot(db, post, values, fetched_at)
        except Exception as exc:  # history is extra; the latest values above are already saved
            LOG.warning("Insights snapshot not saved (%s)", type(exc).__name__)
        stats["updated"] += 1
    return stats


# Reels posted before the per-post fallback lost their skip rate and watch time to the
# old collector. Media insights are lifetime numbers, so each older reel is read once
# more, a few per evening, until none is left. A reel deleted on Instagram leaves an
# empty snapshot after its one try, so it never holds up the reels behind it.
BACKFILL_DAYS = 90
BACKFILL_PER_RUN = 30


def _backfill_candidates(db: Database, days: int, limit: int) -> list[dict]:
    with db.connect() as conn:
        cursor = conn.execute(
            """
            SELECT p.instagram_media_id, p.script_id, p.published_at,
                   json_extract(p.metadata_json, '$.format') AS format,
                   (SELECT t.category FROM scripts s JOIN content_topics t ON t.id = s.topic_id WHERE s.id = p.script_id) AS category
            FROM published_posts p JOIN post_insights i ON i.instagram_media_id = p.instagram_media_id
            WHERE datetime(p.published_at) < datetime('now', ?) AND datetime(p.published_at) >= datetime('now', ?)
              AND p.instagram_media_id NOT LIKE 'dryrun%'
              AND COALESCE(json_extract(p.metadata_json, '$.format'), '') != 'carousel'
              AND i.skip_rate IS NULL
              AND NOT EXISTS (SELECT 1 FROM insight_snapshots x WHERE x.instagram_media_id = p.instagram_media_id)
            ORDER BY p.published_at DESC LIMIT ?
            """,
            (f"-{days} day", f"-{BACKFILL_DAYS} day", limit),
        )
        return db._fetchall_dicts(cursor)


def backfill_insights(
    db: Database, settings: Settings, days: int = 14, limit: int = BACKFILL_PER_RUN, budget_seconds: float | None = 120
) -> dict[str, int]:
    """Re-read reels older than the regular ``days`` window that have no retention data yet."""

    return collect_insights(db, settings, budget_seconds=budget_seconds, posts=_backfill_candidates(db, days, limit))


# Learning v2 steps run after the tick's post (see automation_tick), so they can never
# delay one: a second insights run in the evening catches retention for the day's
# reels, and the account's own numbers are read once a day.
MORNING, EVENING = time(7, 30), time(19, 30)
EVENING_BUDGET_SECONDS = 240


# With a run deadline (app/deadline.py), an after-post step starts only while this much
# of the run's time is left, and the evening budget is cut to what is left less this.
AFTER_POST_MARGIN_SECONDS = 60
MIN_STEP_SECONDS = 30


def collect_after_post(
    db: Database, settings: Settings, current: datetime, ran_insights: bool = False, deadline: Deadline | None = None
) -> dict[str, dict]:
    """The account's daily numbers, the evening insights run and a small backfill.

    A step the run's ``deadline`` leaves no time for is skipped (its daily marker is not
    set, so a later run does it) and named under "deadline_skipped".
    """

    out: dict = {}
    local = current.timetz().replace(tzinfo=None)
    if not settings.publish_ready or settings.dry_run or local < MORNING:
        return out
    day = current.date().isoformat()
    done = {row["metric_name"] for row in db.metrics_for_day(day)}
    mark_learning_start(db, current.date())
    skipped: list[str] = []
    if "account_collected" not in done:
        if deadline is not None and deadline.passed(AFTER_POST_MARGIN_SECONDS):
            skipped.append("account")
        else:
            try:
                from app.publishing.account_insights import collect_account_daily

                out["account"] = collect_account_daily(db, settings, current)
            except Exception as exc:  # optional; never blocks posting
                out["account"] = {"error": type(exc).__name__}
            db.set_metric(day, "account_collected", float(out["account"].get("saved", 0)))
    if local >= EVENING and "insights_collected_pm" not in done:
        began = clock.monotonic()
        budget = EVENING_BUDGET_SECONDS
        if deadline is not None:
            budget = deadline.budget(EVENING_BUDGET_SECONDS, AFTER_POST_MARGIN_SECONDS)
        if not ran_insights and budget < MIN_STEP_SECONDS:
            skipped.append("insights_pm")
        else:
            if ran_insights:  # this run's morning collection only just happened
                out["insights_pm"] = {"same_run": 1}
            else:
                try:
                    out["insights_pm"] = collect_insights(db, settings, budget_seconds=budget)
                except Exception as exc:  # insights must never block posting
                    out["insights_pm"] = {"error": type(exc).__name__}
            db.set_metric(day, "insights_collected_pm", float(out["insights_pm"].get("updated", 0)))
            left = budget - (clock.monotonic() - began)
            healthy = not set(out["insights_pm"]) & {"error", "rate_limited", "timed_out", "no_access"}
            if left > MIN_STEP_SECONDS and healthy:
                try:
                    out["insights_backfill"] = backfill_insights(db, settings, budget_seconds=left)
                except Exception as exc:  # optional
                    out["insights_backfill"] = {"error": type(exc).__name__}
            elif healthy and budget < EVENING_BUDGET_SECONDS:
                skipped.append("insights_backfill")  # the run's time limit left it no room
    if skipped:
        out["deadline_skipped"] = skipped
    return out


def category_weights(db: Database, min_posts: int = 3) -> dict[str, float]:
    """Multipliers (0.6 to 1.6) per daily category, from the last 30 days of reels.

    Scored by app/insight/performance.py: retention first, then sends, saves, likes
    and comments per reach, then reach lift. Bounded so no category is ever dropped
    completely: the account keeps exploring.

    The daily mix is rounded to whole posts, so a tilt of 1% can move a slot (at 5
    posts a day the second job alert and the market slot tie exactly), and categories
    mix formats, so their differences are mostly noise. A category therefore moves the
    mix only when its score is clearly away from the account average: further than the
    z that keeps the chance of any false tilt among the compared categories at 5%
    (Bonferroni). Until one is, this is {} and the default mix stays.
    """

    groups = score_groups(load_reels(db, days=30), lambda reel: reel.category or None, min_posts)
    clear = statistics.NormalDist().inv_cdf(1 - 0.05 / (2 * max(len(groups), 1)))
    weights = multipliers(groups, 0.6, 1.6, min_z=clear)
    return {name: value for name, value in weights.items() if value != 1.0}


def hook_weights(db: Database, min_posts: int = 2) -> dict[str, float]:
    """Multipliers (0.5 to 1.8) per hook template, from how its reels performed."""

    groups = score_groups(load_reels(db), lambda reel: reel.hook_id or None, min_posts)
    return multipliers(groups, 0.5, 1.8)


def hook_examples(db: Database, top: int = 6, bottom: int = 4) -> tuple[list[dict], list[dict]]:
    """Best and worst hooks by the shared score, for the idea engine and the weekly report.

    Same hook text posted twice counts as one hook. A reel with a tiny reach cannot win:
    ratios use a reach floor and every score is shrunk toward the account average.
    """

    groups = score_groups(load_reels(db), lambda reel: " ".join(reel.hook.split()) or None)
    if len(groups) < 4:
        return [], []
    ranked = [
        {"hook": hook, "score": round(group.score, 3), "reach": group.median_reach, "posts": group.n,
         "uncertainty": round(group.uncertainty, 3)}
        for hook, group in sorted(groups.items(), key=lambda item: item[1].score, reverse=True)
    ]
    cut = min(top, len(ranked) - min(bottom, len(ranked) // 2))
    return ranked[:cut], ranked[cut:][-bottom:]


def generated_share(db: Database, min_posts: int = 3) -> float:
    """How often to pick generated library items over hand-written ones (0.25 to 0.85).

    Generated items have hook ids fmt:<format>:g<id>, hand-written ones fmt:<format>:<n>.
    Both are scored the same way, on the formats that have generated items, and the
    share follows the difference from an even start: generated items earn their place.
    """

    reels = load_reels(db)
    formats = {reel.format for reel in reels if library_source(reel.hook_id) == "generated"}
    groups = score_groups([reel for reel in reels if reel.format in formats], lambda reel: library_source(reel.hook_id), min_posts)
    if "generated" not in groups or "handwritten" not in groups:
        return 0.5
    difference = groups["generated"].score - groups["handwritten"].score
    return round(max(0.25, min(0.85, 0.5 * math.exp(difference))), 3)


def tilt_generated(performance: dict[str, float], generated: dict[str, dict], share: float) -> None:
    """Scale the pick weight of each generated library item by the odds share / (1 - share).

    ``performance`` is the planner's hook id -> weight map and ``generated`` its
    {format: {key: item}}. At an even share (0.5) nothing changes.
    """

    odds = share / (1 - share)
    for kind, items in generated.items():
        for key in items:
            hook_id = f"fmt:{kind}:{key}"
            performance[hook_id] = performance.get(hook_id, 1.0) * odds


def format_weights(db: Database, min_posts: int = 3) -> dict[str, float]:
    """Format -> weight (0.6-1.6) from this account's own reels per format."""

    groups = score_groups(load_reels(db), lambda reel: reel.format or None, min_posts)
    return multipliers(groups, 0.6, 1.6)
