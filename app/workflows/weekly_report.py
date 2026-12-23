"""Weekly report committed to the repo as REPORT.md, so progress is visible without logging in anywhere.

The Monday step in .github/workflows/automation.yml runs ``python -m app.cli weekly-report``
and commits the file. Reel numbers come from post_insights (reels only, scored by
app/insight/performance.py), follower history from account_daily. The repo is public:
no commenter names and no comment text ever appear here.
"""

from __future__ import annotations

import json
import statistics
from datetime import date, datetime, timedelta, timezone

from app.config import Settings
from app.db import Database
from app.insight.performance import FRESH_HOURS, Reel, learning_start, load_reels, score_groups
from app.publishing.insights import category_weights, hook_examples

WEEK = timedelta(days=7)


def _median(values: list[float]) -> float | None:
    return statistics.median(values) if values else None


def _skip(reels: list[Reel]) -> float | None:
    return _median([reel.skip_rate for reel in reels if reel.skip_rate is not None])


def _watch(reels: list[Reel]) -> float | None:
    return _median([reel.watch_s for reel in reels if reel.watch_s is not None])


def _pct(value: float | None) -> str:
    return "-" if value is None else f"{value:.0f}%"


def _secs(value: float | None) -> str:
    return "-" if value is None else f"{value:.1f} s"


def _cell(text: str) -> str:
    return " ".join(str(text).replace("|", "/").split())


def _local_day(reel: Reel, settings: Settings) -> date | None:
    when = reel.published_at or reel.fetched_at
    return when.astimezone(settings.tzinfo).date() if when else None


def _weekly_max_reach(window: list[Reel], opens: date, until: date, settings: Settings) -> list[float]:
    """Best reach in each started week of the window."""

    weeks = []
    start = opens
    while start < until:
        days = {start + timedelta(days=offset) for offset in range(7)}
        weeks.append(max((reel.reach for reel in window if _local_day(reel, settings) in days), default=0.0))
        start += WEEK
    return weeks


def _sends_per_reach(window: list[Reel]) -> float | None:
    reach = sum(reel.reach for reel in window)
    return sum(reel.shares for reel in window) / reach if reach else None


# (gate day, window length in days, [(condition, measure, passed, shown)]). Each gate is
# judged on the reels published in the window that ends on its due date.
GATES = (
    (14, 14, (
        ("median skip ≤ 75%", lambda w, o, u, s: _skip(w), lambda v: v is not None and v <= 75, _pct),
        ("at least 1 reel ≥ 500 reach", lambda w, o, u, s: max((r.reach for r in w), default=None),
         lambda v: v is not None and v >= 500, lambda v: "-" if v is None else f"best {v:,.0f}"),
    )),
    (30, 14, (
        ("median skip ≤ 70%", lambda w, o, u, s: _skip(w), lambda v: v is not None and v <= 70, _pct),
        ("median average watch ≥ 5 s", lambda w, o, u, s: _watch(w), lambda v: v is not None and v >= 5, _secs),
        ("at least 1 reel ≥ 1,000 reach every week", _weekly_max_reach,
         lambda v: bool(v) and min(v) >= 1000, lambda v: " / ".join(f"{x:,.0f}" for x in v) or "-"),
    )),
    (90, 30, (
        ("at least 1 reel ≥ 50k views in the month", lambda w, o, u, s: max((r.views or 0 for r in w), default=None),
         lambda v: v is not None and v >= 50000, lambda v: "-" if v is None else f"best {v:,.0f}"),
        ("sends ≥ 1% of reach", lambda w, o, u, s: _sends_per_reach(w), lambda v: v is not None and v >= 0.01,
         lambda v: "-" if v is None else f"{100 * v:.2f}%"),
    )),
)


def growth_gates(reels: list[Reel], start: date, today: date, settings: Settings) -> list[tuple[str, str, str, str]]:
    """(gate, condition, value now, status) rows: met / not met once due, so far before."""

    rows = []
    for day, length, checks in GATES:
        due = start + timedelta(days=day)
        opens = due - timedelta(days=length)
        label = f"Day {day} ({due:%b %d})"
        if today < opens:
            rows += [(label, name, "-", f"window opens {opens:%b %d}") for name, *_ in checks]
            continue
        until = min(today + timedelta(days=1), due)
        window = [reel for reel in reels if (when := _local_day(reel, settings)) and opens <= when < until]
        for name, measure, passed, shown in checks:
            value = measure(window, opens, until, settings)
            ok = passed(value)
            status = ("met" if ok else "not met") if today >= due else ("met so far" if ok else "not met yet")
            rows.append((label, name, shown(value), status))
    return rows


def _followers(
    db: Database, followers: int | None, today: date
) -> tuple[int | None, int | None, str | None, int | None, list[dict]]:
    """(now, change over about the last 7 days, since which date, days between the two
    readings, this week's account rows)."""

    try:
        from app.publishing.account_insights import account_history

        history = account_history(db, (today - timedelta(days=30)).isoformat())
    except Exception:
        history = []
    week_ago = (today - WEEK).isoformat()
    this_week = [row for row in history if row["date"] > week_ago]
    counted = [row for row in history if row.get("followers_count") is not None]
    if followers is not None:
        now, now_date = followers, today.isoformat()
    elif counted:
        now, now_date = int(counted[-1]["followers_count"]), counted[-1]["date"]
    else:
        return None, None, None, None, this_week
    # Compare with the last reading from a week ago or earlier, else the oldest one since.
    older = [row for row in counted if row["date"] < now_date]
    base = ([row for row in older if row["date"] <= week_ago] or older[:1] or [None])[-1]
    if base is None:
        return now, None, None, None, this_week
    try:
        days = (date.fromisoformat(now_date) - date.fromisoformat(base["date"])).days
    except ValueError:
        days = None
    return now, now - int(base["followers_count"]), base["date"], days, this_week


def _post_table(title: str, reels: list[Reel], order: str) -> list[str]:
    lines = ["", title, "", "| Hook | Format | Reach | Skip rate | Avg watch | Sends | Saves |", "|---|---|---|---|---|---|---|"]
    for reel in reels:
        lines.append(
            f"| {_cell(reel.hook) or '-'} | {reel.format or 'legacy'} | {reel.reach:,.0f} | {_pct(reel.skip_rate)} | "
            f"{_secs(reel.watch_s)} | {reel.shares:.0f} | {reel.saved:.0f} |"
        )
    if not reels:
        lines.append(f"| ({order}) | | | | | | |")
    return lines


def build_weekly_report(db: Database, settings: Settings, followers: int | None) -> str:
    now = datetime.now(settings.tzinfo)
    today = now.date()
    posts = db.recent_published_posts(days=7)
    reels = load_reels(db, min_age_hours=0)
    week = [reel for reel in reels if reel.published_at and reel.published_at >= now.astimezone(timezone.utc) - WEEK]
    reach = sum(reel.reach for reel in week)
    per_1k = {name: 1000 * sum(getattr(reel, name) for reel in week) / reach if reach else None
              for name in ("shares", "saved", "comments", "likes")}
    count, change, since, days, account_rows = _followers(db, followers, today)
    # The follower change can span more or fewer days than the week of reach (the first
    # week of history, a missed reading): scale it to 7 days and say so.
    gained = 1000 * change * 7 / days / reach if change is not None and days and reach else None
    gained_note = f" (follower change over {days} days, scaled to 7)" if gained is not None and days != 7 else ""
    known = [(row["reach_follower"], row["reach_non_follower"]) for row in account_rows
             if row.get("reach_follower") is not None and row.get("reach_non_follower") is not None]
    known_reach = sum(f + n for f, n in known)

    def num(value: float | None, digits: int = 1) -> str:
        return "-" if value is None else f"{value:,.{digits}f}"

    change_text = "" if change is None else f" ({change:+d} since {since})"
    lines = [
        f"# @careerstacked weekly report ({now:%b %d, %Y})",
        "",
        "Written automatically by the posting workflow every Monday.",
        "",
        f"- Followers: **{count if count is not None else 'unknown'}**{change_text}",
        f"- Reels and posts published in the last 7 days: **{len(posts)}** ({len(week)} reels with insights)",
        f"- Summed reach of this week's reels: **{reach:,.0f}**",
        f"- Median skip rate: **{_pct(_skip(week))}** ({sum(r.skip_rate is not None for r in week)} reels with data)",
        f"- Median average watch: **{_secs(_watch(week))}** ({sum(r.watch_s is not None for r in week)} reels with data)",
        f"- Per 1,000 reach: **{num(per_1k['shares'])}** sends, **{num(per_1k['saved'])}** saves, "
        f"**{num(per_1k['comments'])}** comments, {num(per_1k['likes'])} likes",
        f"- Non-follower share of the account's reach: **{_pct(100 * sum(n for _, n in known) / known_reach if known_reach else None)}**",
        f"- Followers gained per 1,000 reach: **{num(gained, 2)}**{gained_note}",
    ]

    start = learning_start(db)
    lines += ["", "## Growth gates", ""]
    if start is None:
        lines.append("The gates start counting on the first live run of the retention-first learning loop.")
    else:
        lines += [f"Counted from {start:%b %d, %Y}, when retention-first learning went live.", "",
                  "| Gate | Condition | Now | Status |", "|---|---|---|---|"]
        lines += [f"| {gate} | {name} | {value} | {status} |" for gate, name, value, status in growth_gates(reels, start, today, settings)]

    by_reach = sorted(week, key=lambda reel: reel.reach, reverse=True)[:5]
    by_retention = sorted((reel for reel in week if reel.skip_rate is not None),
                          key=lambda reel: (reel.skip_rate, -(reel.watch_s or 0)))[:5]
    lines += ["", "## Best reels this week"]
    lines += _post_table("By reach:", by_reach, "no reels with insights yet")
    lines += _post_table("By retention (lowest skip rate):", by_retention, "no skip rates yet")

    lines += _format_section(db, reels)
    lines += _show_section(db, settings, today)
    lines += _learning_section(db)
    lines += ["", "<!-- " + json.dumps({"generated_at": now.isoformat()}) + " -->", ""]
    return "\n".join(lines)


def _show_section(db: Database, settings: Settings, today: date) -> list[str]:
    """The show planner's arms: escapes, the posterior it plans from, and each arm's status."""

    lines = ["", "## The show: segments judged on escapes", ""]
    if str(getattr(settings, "show_mode", "off") or "off").strip().lower() not in {"on", "true", "1", "yes"}:
        lines.append("The show planner is off (SHOW_MODE). The table shows how each format would be judged.")
        lines.append("")
    try:
        from app.planning.show_planner import report_lines

        lines += report_lines(db, today, max(1, int(settings.posts_per_day or 5)))
    except Exception as exc:  # the report must never fail on one section
        lines.append(f"(Show summary unavailable: {type(exc).__name__}.)")
    return lines


def _format_section(db: Database, reels: list[Reel]) -> list[str]:
    try:
        from app.publishing.insights import format_weights
        from app.publishing.trends import trend_format_weights

        mature = [reel for reel in reels if reel.age_hours is None or reel.age_hours >= FRESH_HOURS]
        groups = score_groups(mature, lambda reel: reel.format or None)
        own, trend = format_weights(db), trend_format_weights(db)
    except Exception as exc:  # the report must never fail the run
        return ["", f"(Format table unavailable: {type(exc).__name__}.)"]
    lines = [
        "", "## Formats (all reels with insights)", "",
        "Score: retention first, then sends, saves, likes and comments per reach, then reach against the account's "
        "rolling median; 0 is the account average, ± is the uncertainty. Planner weight = own x niche.", "",
        "| Format | Reels | With retention | Median reach | Median skip | Median avg watch | Sends/1k | Saves/1k | Score | Planner weight |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for fmt, group in sorted(groups.items(), key=lambda item: item[1].score, reverse=True):
        weight = own.get(fmt, 1.0) * trend.get(fmt, 1.0)
        lines.append(
            f"| {fmt} | {group.n} | {group.n_retention} | {group.median_reach:,.0f} | {_pct(group.median_skip)} | "
            f"{_secs(group.median_watch_s)} | {group.per_1k('shares'):.1f} | {group.per_1k('saved'):.1f} | "
            f"{group.score:+.2f} ± {group.uncertainty:.2f} | {weight:.2f} |"
        )
    if not groups:
        lines.append("| (no reels with insights yet) | | | | | | | | | |")
    return lines


def _learning_section(db: Database) -> list[str]:
    lines = ["", "## What the system is learning", ""]
    try:
        weights = category_weights(db)
        if weights:
            ranked = sorted(weights.items(), key=lambda item: item[1], reverse=True)
            lines.append("Posting mix for next week (more of what works): " + ", ".join(f"{k} x{v:.2f}" for k, v in ranked))
        else:
            lines.append("No category differs clearly from the others yet, so the default posting mix stays.")
        winners, losers = hook_examples(db)
        if winners:
            lines += ["", "Hooks that worked best (shared score):"] + [f"- {_cell(row['hook'])}" for row in winners[:5]]
        if losers:
            lines += ["", "Hooks that worked worst:"] + [f"- {_cell(row['hook'])}" for row in losers[-3:]]
    except Exception as exc:  # the report must never fail the run
        lines.append(f"(Learning summary unavailable: {type(exc).__name__}.)")
    # Each part below on its own, so one that fails says so and costs no other.
    try:
        from app.publishing.trends import trend_format_weights

        trend = trend_format_weights(db)
        if trend:
            lines += ["", "Format weights from what's working for other accounts (lift over the niche's usual "
                      "outperformer rate): " + ", ".join(f"{k} x{v:.2f}" for k, v in sorted(trend.items(), key=lambda kv: -kv[1]))]
    except Exception as exc:  # the report must never fail the run
        lines.append(f"(Niche format weights unavailable: {type(exc).__name__}.)")
    try:
        from app.planning.experiments import ALPHA, EXPLOIT, MIN_RETENTION_REELS, summary

        tests = summary(db)
        if tests:
            start = learning_start(db)
            lines += [
                "", "## Style A/B tests", "",
                "Primary outcome: the share of viewers still watching at 3 seconds (1 - skip rate); engagement per reach "
                f"is shown beside it. A value wins only once each value has {MIN_RETENTION_REELS} reels with a skip rate "
                f"and the difference is clear (permutation test, p < {ALPHA}); it is then used {EXPLOIT:.0%} of the time. "
                "Only reels planned after the day retention-first learning went live"
                + (f" ({start:%b %d})" if start else "") + " count toward a winner: earlier reels got their values from "
                "the old bandit, which tied them to calendar weeks, so they are shown for reference only.",
                "",
            ]
            lines += [f"- {line}" for line in tests]
    except Exception as exc:
        lines += ["", "## Style A/B tests", "", f"(A/B test summary unavailable: {type(exc).__name__}.)"]
    try:
        from app.publishing.trends import top_outperformers

        outperformers = top_outperformers(db, limit=6)
        if outperformers:
            lines += ["", "## Working for other accounts in the niche (2x+ their usual engagement)", ""]
            for row in outperformers:
                lines.append(f"- @{row['username']}: {row['ratio']:.1f}x, topics: {row['topics'] or 'other'}")
    except Exception as exc:
        lines.append(f"(Niche outperformers unavailable: {type(exc).__name__}.)")
    return lines
