"""Close the loop: read each Reel's performance and steer the daily mix.

Instagram's top ranking signals are watch time, likes per reach and sends per
reach (Mosseri, Jan 2025). This pulls reach, shares, saves, likes and skip rate
for recent posts and turns them into gentle category weights for planning.

Reading insights needs the ``instagram_manage_insights`` permission on the
token. Without it, collection is skipped and the default mix is used.
"""

from __future__ import annotations

import logging
import re
from datetime import datetime, timezone

from app.config import Settings
from app.db import Database
from app.publishing.instagram_meta import InstagramMetaPublisher, MetaAPIError
from app.utils import json_dumps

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


def collect_insights(db: Database, settings: Settings, days: int = 14) -> dict[str, int]:
    stats = {"posts": 0, "updated": 0, "skipped": 0}
    posts = db.posts_for_insights(days)
    stats["posts"] = len(posts)
    if not posts or settings.dry_run or not settings.instagram_access_token:
        return stats
    publisher = InstagramMetaPublisher(settings)
    try:
        token, _ = publisher.publish_credentials()
    except Exception as exc:
        LOG.warning("Insights skipped: %s", exc)
        return stats
    # Remember the richest set that works per kind of post, so a run costs at most a
    # few extra calls (posts come newest first; older reels may lack newer metrics).
    start = {"carousel": 0, "reel": 0}
    for post in posts:
        media_id = post["instagram_media_id"]
        kind = "carousel" if post.get("format") == "carousel" else "reel"
        try:
            payload, start[kind] = _fetch_insights(publisher, media_id, token, start[kind])
        except MetaAPIError as exc:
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
        db.upsert_post_insights(
            {
                "instagram_media_id": media_id,
                "script_id": post.get("script_id"),
                "category": post.get("category"),
                "fetched_at": datetime.now(timezone.utc).isoformat(),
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
        )
        stats["updated"] += 1
    return stats


def category_weights(db: Database, min_posts: int = 3) -> dict[str, float]:
    """Multipliers (0.6 to 1.6) for categories with enough data.

    Score = sends per reach x3 + saves per reach x2 + likes per reach, relative
    to the account average. Bounded so no format is ever dropped completely:
    the account keeps exploring.
    """

    rows = [row for row in db.category_performance() if (row.get("posts") or 0) >= min_posts and (row.get("reach") or 0) > 0]
    if len(rows) < 2:
        return {}
    scores = {}
    for row in rows:
        reach = float(row["reach"])
        scores[row["category"]] = (3 * float(row["shares"] or 0) + 2 * float(row["saved"] or 0) + float(row["likes"] or 0)) / reach
    average = sum(scores.values()) / len(scores)
    if average <= 0:
        return {}
    return {category: max(0.6, min(1.6, score / average)) for category, score in scores.items()}


def hook_weights(db: Database, min_posts: int = 2) -> dict[str, float]:
    """Multipliers (0.5 to 1.8) per hook template, from how its reels performed."""

    with db.connect() as conn:
        rows = conn.execute(
            """
            SELECT json_extract(s.metadata_json, '$.hook_id') AS hook_id,
                   COUNT(*) AS posts, SUM(i.reach) AS reach, SUM(i.shares) AS shares,
                   SUM(i.saved) AS saved, SUM(i.likes) AS likes, AVG(i.skip_rate) AS skip_rate
            FROM post_insights i JOIN scripts s ON s.id = i.script_id
            GROUP BY hook_id
            """
        ).fetchall()
    scores: dict[str, float] = {}
    for hook_id, posts, reach, shares, saved, likes, skip_rate in rows:
        if not hook_id or (posts or 0) < min_posts or not reach:
            continue
        engagement = (3 * (shares or 0) + 2 * (saved or 0) + (likes or 0)) / reach
        held = 1 - (skip_rate or 90) / 100  # share of viewers who stayed past 3 seconds
        scores[hook_id] = engagement + held
    if len(scores) < 2:
        return {}
    average = sum(scores.values()) / len(scores)
    if average <= 0:
        return {}
    return {hook_id: max(0.5, min(1.8, score / average)) for hook_id, score in scores.items()}


def hook_examples(db: Database, top: int = 6, bottom: int = 4) -> tuple[list[dict], list[dict]]:
    """Best and worst hooks by the same score as hook_weights, for the idea engine to learn from."""

    with db.connect() as conn:
        rows = conn.execute(
            """
            SELECT s.hook AS hook, i.reach AS reach, i.shares AS shares, i.saved AS saved,
                   i.likes AS likes, i.skip_rate AS skip_rate
            FROM post_insights i JOIN scripts s ON s.id = i.script_id
            WHERE i.reach > 0
            ORDER BY i.fetched_at DESC LIMIT 200
            """
        ).fetchall()
    scored = []
    for hook, reach, shares, saved, likes, skip_rate in rows:
        engagement = (3 * (shares or 0) + 2 * (saved or 0) + (likes or 0)) / reach
        held = 1 - (skip_rate if skip_rate is not None else 90) / 100
        scored.append({"hook": hook, "score": engagement + held, "reach": reach})
    if len(scored) < 4:
        return [], []
    scored.sort(key=lambda row: row["score"], reverse=True)
    return scored[:top], scored[-bottom:]


def generated_share(db: Database, min_posts: int = 3) -> float:
    """How often to use idea-engine drafts instead of hand-written packs (0.25 to 0.85).

    Starts at an even split, then follows results: if generated reels earn more
    saves, shares and watch time than the packs, use more of them, and fewer if not.
    """

    with db.connect() as conn:
        rows = conn.execute(
            """
            SELECT substr(json_extract(s.metadata_json, '$.hook_id'), 1, 4) AS source,
                   COUNT(*) AS posts, SUM(i.reach) AS reach, SUM(i.shares) AS shares,
                   SUM(i.saved) AS saved, SUM(i.likes) AS likes, AVG(i.skip_rate) AS skip_rate
            FROM post_insights i JOIN scripts s ON s.id = i.script_id
            WHERE json_extract(s.metadata_json, '$.hook_id') LIKE 'gen:%'
               OR json_extract(s.metadata_json, '$.hook_id') LIKE 'pack%'
            GROUP BY source
            """
        ).fetchall()
    scores = {}
    for source, posts, reach, shares, saved, likes, skip_rate in rows:
        if (posts or 0) >= min_posts and reach:
            engagement = (3 * (shares or 0) + 2 * (saved or 0) + (likes or 0)) / reach
            scores[source] = engagement + 1 - (skip_rate if skip_rate is not None else 90) / 100
    if "gen:" not in scores or "pack" not in scores or scores["pack"] <= 0:
        return 0.5
    return max(0.25, min(0.85, 0.5 * scores["gen:"] / scores["pack"]))


def format_weights(db: Database, min_posts: int = 3) -> dict[str, float]:
    """Format -> weight (0.6-1.6) from this account's own results per reel format."""

    with db.connect() as conn:
        rows = conn.execute(
            """
            SELECT json_extract(s.metadata_json, '$.format') AS format, COUNT(*) AS posts,
                   SUM(i.reach), SUM(i.shares), SUM(i.saved), SUM(i.likes), AVG(i.skip_rate), AVG(i.views)
            FROM post_insights i JOIN scripts s ON s.id = i.script_id
            WHERE json_extract(s.metadata_json, '$.format') IS NOT NULL
            GROUP BY format
            """
        ).fetchall()
    scores = {}
    for fmt, posts, reach, shares, saved, likes, skip_rate, views in rows:
        if (posts or 0) >= min_posts and reach:
            engagement = (3 * (shares or 0) + 2 * (saved or 0) + (likes or 0)) / reach
            scores[fmt] = engagement + 1 - (skip_rate if skip_rate is not None else 90) / 100 + min((views or 0) / 2000, 0.5)
    if len(scores) < 2:
        return {}
    mean = sum(scores.values()) / len(scores)
    return {fmt: max(0.6, min(1.6, score / mean)) for fmt, score in scores.items()}
