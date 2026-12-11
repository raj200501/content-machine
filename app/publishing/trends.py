"""Trend radar: what is working for other accounts in this niche right now.

Uses Instagram's own Business Discovery API (free, same token): for each
public business/creator account in the niche it reads the latest posts with
like and comment counts. A post that beats its own account's median
engagement by 2x or more is an "outperformer". Outperformers are sorted
into topics, and those topics tilt which of our formats get made.

It learns the idea, never copies the video: copying another creator's reel
would also be treated by Instagram as unoriginal and cut the account's reach.
"""

from __future__ import annotations

import logging
import re
import statistics
from datetime import datetime, timedelta, timezone

from app.config import Settings
from app.db import Database

LOG = logging.getLogger(__name__)

# Public accounts in the CS career niche (personal accounts are skipped automatically,
# since Business Discovery only sees business and creator accounts).
WATCHLIST = [
    "zero2sudo", "sajjaadkhader", "allenvert", "arjay_the_dev", "conniecodes", "wonsulting",
    "salarytransparentstreet", "neetcode", "simplify.jobs", "joinhandshake", "levels.fyi",
    "thecodingsloth", "codewithvincent", "techwithtim", "jomakaze", "careerswithmeg",
]

TOPICS = {
    "job_list": r"\b(hiring|internships?|new grad|openings?|apply|applications? (are )?open|still open|roles?|deadline)\b",
    "pay": r"(\$\d|\bsalary|\bpay(s|ing)?\b|\bcomp(ensation)?\b|\b\d{2,3}k\b|per hour|/hr|\boffer\b)",
    "resume": r"\b(resume|cv|bullet|portfolio|github profile)\b",
    "interview": r"\b(interview|leetcode|behavioral|system design|coding round|recruiter call|oa\b|online assessment)",
    "search_hack": r"\b(linkedin|trick|hack|filter|search|nobody talks about|secret|website)\b",
    "market": r"\b(market|layoffs?|ai (is|will)|unemploy|hiring freeze|economy|cs degree)\b",
}
TOPIC_FORMATS = {
    "job_list": ["job_alert", "countdown", "spotlight"],
    "pay": ["countdown", "pay_tiers", "job_alert"],
    "resume": ["redline"],
    "interview": ["chat"],
    "search_hack": ["hack"],
    "market": ["pay_tiers", "countdown"],
}


def topics_of(caption: str) -> list[str]:
    text = (caption or "").lower()
    return [name for name, pattern in TOPICS.items() if re.search(pattern, text)]


def _ensure_table(db: Database) -> None:
    with db.connect() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS trend_posts (
                permalink TEXT PRIMARY KEY,
                username TEXT NOT NULL,
                caption TEXT NOT NULL,
                likes INTEGER NOT NULL,
                comments INTEGER NOT NULL,
                followers INTEGER NOT NULL,
                ratio REAL NOT NULL,
                topics TEXT NOT NULL,
                media_type TEXT,
                posted_at TEXT,
                fetched_at TEXT NOT NULL
            )
            """
        )
        # The state DB is public: another account's caption is only read to tag its topics,
        # never kept. This also clears captions stored before that rule (idempotent).
        conn.execute("UPDATE trend_posts SET caption = '' WHERE caption <> ''")


def collect_trends(db: Database, settings: Settings) -> dict:
    """Read the watchlist's recent posts and store each one's performance vs its account."""

    from app.publishing.instagram_meta import InstagramMetaPublisher

    _ensure_table(db)
    stats = {"accounts": 0, "posts": 0, "outperformers": 0, "skipped": []}
    if settings.dry_run or not settings.instagram_access_token:
        return stats
    publisher = InstagramMetaPublisher(settings)
    try:
        token, user_id = publisher.publish_credentials()
    except Exception as exc:
        stats["skipped"].append(f"credentials: {str(exc)[:120]}")
        return stats
    now = datetime.now(timezone.utc).isoformat()
    for username in WATCHLIST:
        fields = (
            f"business_discovery.username({username})"
            "{followers_count,media.limit(30){caption,like_count,comments_count,media_type,media_product_type,timestamp,permalink}}"
        )
        try:
            payload = publisher._request("GET", user_id, params={"fields": fields, "access_token": token})
        except Exception as exc:  # personal account, renamed, or not allowed
            stats["skipped"].append(f"{username}: {str(exc)[:80]}")
            continue
        found = payload.get("business_discovery") or {}
        followers = int(found.get("followers_count") or 0)
        media = (found.get("media") or {}).get("data") or []
        if not followers or not media:
            stats["skipped"].append(f"{username}: no public posts")
            continue
        stats["accounts"] += 1
        scores = [((m.get("like_count") or 0) + 3 * (m.get("comments_count") or 0)) for m in media]
        median = statistics.median(scores) or 1
        with db.connect() as conn:
            for post, score in zip(media, scores):
                ratio = score / median
                topics = topics_of((post.get("caption") or "")[:600])
                caption = ""  # tagged above; third-party text is not stored (the DB is public)
                conn.execute(
                    """
                    INSERT INTO trend_posts(permalink, username, caption, likes, comments, followers, ratio, topics, media_type, posted_at, fetched_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(permalink) DO UPDATE SET likes = excluded.likes, comments = excluded.comments,
                        followers = excluded.followers, ratio = excluded.ratio, topics = excluded.topics, fetched_at = excluded.fetched_at
                    """,
                    (
                        post.get("permalink") or f"{username}:{post.get('timestamp')}",
                        username, caption, int(post.get("like_count") or 0), int(post.get("comments_count") or 0),
                        followers, ratio, ",".join(topics), post.get("media_product_type") or post.get("media_type"),
                        post.get("timestamp"), now,
                    ),
                )
                stats["posts"] += 1
                stats["outperformers"] += int(ratio >= 2)
    return stats


# Learning v2: weights come from lift, not from a topic's share of the outperformers.
TREND_BOUNDS = (0.85, 1.2)
PRIOR_RATE, PRIOR_POSTS = 0.25, 10.0  # about a quarter of niche posts beat their account's median 2x
SHRINK_POSTS = (10.0, 30.0, 100.0)    # min, (unused), max
MIN_OUTPERFORMERS = 5


# 95th percentile of the chi-square distribution, by degrees of freedom.
CHI2_95 = (3.841, 5.991, 7.815, 9.488, 11.070, 12.592, 14.067, 15.507, 16.919, 18.307,
           19.675, 21.026, 22.362, 23.685, 24.996, 26.296, 27.587, 28.869, 30.144, 31.410)


def _chi2_critical(df: int) -> float:
    """The chi-square value a 5% test must exceed (Wilson-Hilferty past the table)."""

    if df <= len(CHI2_95):
        return CHI2_95[max(df, 1) - 1]
    k = 2 / (9 * df)
    return df * (1 - k + 1.6449 * k ** 0.5) ** 3


def _prior_posts(topics: list[tuple[int, int]]) -> float | None:
    """Empirical-Bayes prior strength in posts (beta-binomial, method of moments), or None
    when there is no evidence that the topics' outperformer rates differ.

    Evidence is Pearson's chi-square test of the topics' rates at the 5% level (a point
    comparison against the chance spread lets pure noise through about one time in six).
    The spread is measured around the topics' own pooled rate, not the niche base:
    untagged posts move the niche rate, and a gap between tagged and untagged posts is
    no difference between topics."""

    low, _default, high = SHRINK_POSTS
    topics = [(hits, posts) for hits, posts in topics if posts > 0]
    total = sum(posts for _, posts in topics)
    if len(topics) < 2 or total <= 0:
        return None
    pooled = sum(hits for hits, _ in topics) / total
    if not 0 < pooled < 1:
        return None
    observed = sum(posts * (hits / posts - pooled) ** 2 for hits, posts in topics) / total
    if total * observed / (pooled * (1 - pooled)) <= _chi2_critical(len(topics) - 1):
        return None
    chance = pooled * (1 - pooled) * len(topics) / total
    return max(low, min(high, pooled * (1 - pooled) / (observed - chance) - 1))


def trend_format_weights(db: Database, days: int = 30) -> dict[str, float]:
    """Format -> weight (0.85-1.2): do niche posts on the format's topics outperform more often?

    Over the niche posts of the last ``days`` that carry one of our topics:
      base = (tagged outperformers + PRIOR_POSTS x PRIOR_RATE) / (tagged posts + PRIOR_POSTS)
      rate = (outperformers on the format's topics + m x base) / (posts on them + m)
      weight = rate / base, bounded to TREND_BOUNDS
    An outperformer beat its own account's median by 2x or more. The shrinkage m (in
    posts) comes from how much the topics differ from each other (_prior_posts); without
    significant evidence that they differ, this is {} (every format 1.0). Posts with no
    topic say nothing about which of our topics works, so they move no weight: a base
    that counted them would pull every format with data below the formats without data
    (which stay at 1.0). A format with no tagged posts gets no entry (1.0).
    """

    _ensure_table(db)
    since = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
    with db.connect() as conn:
        rows = conn.execute(
            "SELECT ratio, topics FROM trend_posts WHERE posted_at IS NULL OR posted_at >= ?", (since,)
        ).fetchall()
    posts = [(float(ratio or 0) >= 2, set(filter(None, (topics or "").split(",")))) for ratio, topics in rows]
    if sum(1 for outperformed, topics in posts if outperformed and topics) < MIN_OUTPERFORMERS:
        return {}
    tagged_posts = [outperformed for outperformed, post_topics in posts if post_topics & TOPIC_FORMATS.keys()]
    base = (sum(tagged_posts) + PRIOR_POSTS * PRIOR_RATE) / (len(tagged_posts) + PRIOR_POSTS)
    by_topic = [[outperformed for outperformed, post_topics in posts if topic in post_topics] for topic in TOPIC_FORMATS]
    strength = _prior_posts([(sum(tagged), len(tagged)) for tagged in by_topic if tagged])
    if strength is None:
        return {}
    low, high = TREND_BOUNDS
    weights: dict[str, float] = {}
    for fmt in sorted({fmt for formats in TOPIC_FORMATS.values() for fmt in formats}):
        topics = {topic for topic, formats in TOPIC_FORMATS.items() if fmt in formats}
        tagged = [outperformed for outperformed, post_topics in posts if post_topics & topics]
        if not tagged:
            continue
        rate = (sum(tagged) + strength * base) / (len(tagged) + strength)
        weights[fmt] = round(max(low, min(high, rate / base)), 3)
    return weights


def top_outperformers(db: Database, limit: int = 8, days: int = 14) -> list[dict]:
    _ensure_table(db)
    since = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
    with db.connect() as conn:
        rows = conn.execute(
            """SELECT username, caption, likes, comments, ratio, topics, permalink FROM trend_posts
               WHERE ratio >= 2 AND (posted_at IS NULL OR posted_at >= ?) ORDER BY ratio DESC LIMIT ?""",
            (since, limit),
        ).fetchall()
    keys = ["username", "caption", "likes", "comments", "ratio", "topics", "permalink"]
    return [dict(zip(keys, row)) for row in rows]
