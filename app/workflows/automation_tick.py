"""GitHub-friendly periodic automation tick."""

from __future__ import annotations

from datetime import datetime, time, timedelta, timezone

from app.config import Settings
from app.db import Database
from app.publishing.insights import collect_insights
from app.workflows.plan_day import run_plan_day
from app.workflows.publish_batch import run_publish_batch
from app.workflows.refresh_sources import run_refresh_sources
from app.workflows.render_batch import run_render_batch


def _metric_map(db: Database, metric_date: str) -> dict[str, float]:
    return {row["metric_name"]: float(row["metric_value"]) for row in db.metrics_for_day(metric_date)}


def _time_reached(now: datetime, target: time) -> bool:
    return now.timetz().replace(tzinfo=None) >= target


def _clock(value: str) -> time:
    hour, minute = value.split(":")
    return time(int(hour), int(minute))


def _hold_reason(db: Database, settings: Settings, current: datetime) -> str | None:
    local = current.timetz().replace(tzinfo=None)
    if not (_clock(settings.posting_start) <= local <= _clock(settings.posting_end)):
        return f"outside posting hours ({settings.posting_start}-{settings.posting_end})"
    last = db.last_live_publish_at()
    if last:
        try:
            last_dt = datetime.fromisoformat(last)
            if last_dt.tzinfo is None:
                last_dt = last_dt.replace(tzinfo=timezone.utc)
            gap = current - last_dt
            if gap < timedelta(minutes=settings.min_publish_gap_minutes):
                return f"last post was {int(gap.total_seconds() // 60)} minutes ago"
        except ValueError:
            pass
    return None


def run_automation_tick(db: Database, settings: Settings, *, now: datetime | None = None) -> dict[str, dict]:
    results = _tick(db, settings, now=now)
    # Learning v2 ---------------------------------------------------------------
    # After this tick's post: the account's daily numbers, the evening insights run
    # (from 19:30) and a small backfill. Each step is bounded and optional.
    try:
        from app.publishing.insights import collect_after_post

        current = now or datetime.now(settings.tzinfo)
        results.update(collect_after_post(db, settings, current, ran_insights="insights" in results))
    except Exception as exc:  # optional; never blocks posting
        results["learning"] = {"error": type(exc).__name__}
    # end Learning v2 -----------------------------------------------------------
    # --- comments package: once per tick, after the publish step; it runs on a ~45 s
    # budget and reports counts only (printed in public logs). It can never block a post.
    if settings.comment_replies and settings.instagram_access_token and not settings.dry_run:
        try:
            from app.publishing.comments import sync_and_reply

            results["comments"] = sync_and_reply(db, settings, now)
        except Exception as exc:  # optional; never blocks posting
            results["comments"] = {"error": type(exc).__name__}
    # --- end comments package ---
    if "trends" in results:
        # Once a day, after this tick's post went out: new tips from the free model.
        # Slow model calls here can never delay a post.
        try:
            from app.writing.library_growth import grow_libraries

            results["library_growth"] = grow_libraries(db, settings)
        except Exception as exc:  # optional; never blocks posting
            results["library_growth"] = {"error": str(exc)[:200]}
    return results


def _tick(db: Database, settings: Settings, *, now: datetime | None = None) -> dict[str, dict]:
    current = now or datetime.now(settings.tzinfo)
    metric_date = current.date().isoformat()
    metrics = _metric_map(db, metric_date)
    results: dict[str, dict] = {}

    if "sources_ingested" not in metrics and _time_reached(current, time(0, 15)):
        results["refresh"] = run_refresh_sources(db, settings)
        metrics = _metric_map(db, metric_date)

    if db.count_scripts_for_day(metric_date) < settings.posts_per_day and _time_reached(current, time(0, 45)):
        results["plan"] = run_plan_day(db, settings, run_date=current.date())
        metrics = _metric_map(db, metric_date)

    if settings.publish_ready and not settings.dry_run and "insights_collected" not in metrics and _time_reached(current, time(7, 30)):
        try:
            results["insights"] = collect_insights(db, settings)
        except Exception as exc:  # insights must never block posting
            results["insights"] = {"error": str(exc)[:200]}
        db.set_metric(metric_date, "insights_collected", float(results["insights"].get("updated", 0)))

    if settings.publish_ready and not settings.dry_run and "trends_collected" not in metrics and _time_reached(current, time(7, 30)):
        try:
            from app.publishing.trends import collect_trends

            results["trends"] = collect_trends(db, settings)
        except Exception as exc:  # the radar must never block posting
            results["trends"] = {"error": str(exc)[:200]}
        db.set_metric(metric_date, "trends_collected", float(results["trends"].get("posts", 0) if isinstance(results["trends"], dict) else 0))

    if settings.publish_ready and not settings.dry_run and "token_checked" not in metrics and _time_reached(current, time(7, 30)):
        try:
            from app.publishing.token_health import token_health

            results["token"] = token_health(settings, current)
            if results["token"].get("days_left") is not None:
                db.set_metric(metric_date, "token_days_left", float(results["token"]["days_left"]))
        except Exception as exc:  # the check must never block posting
            results["token"] = {"error": type(exc).__name__}
        db.set_metric(metric_date, "token_checked", 1.0)

    render_due_only = settings.publish_ready and not settings.dry_run
    publish_now = settings.publish_now_count if render_due_only else 0
    if publish_now > 0:
        # Manual "post now": render the next reels regardless of slot, then publish
        # them immediately. Later slots keep their schedule.
        results["expired"] = db.expire_stale(current - timedelta(hours=settings.stale_after_hours))
        results["render_now"] = run_render_batch(db, settings, count=publish_now, run_date=current.date())
        results["publish_now"] = run_publish_batch(
            db,
            settings,
            now=current,
            ignore_schedule=True,
            limit=publish_now,
        )
        if results["publish_now"].get("missing_media", 0) > 0:
            # A reel left "ready" by an earlier runner has no file here; it was
            # re-queued, so render it on this runner and try once more.
            results["render_now_retry"] = run_render_batch(db, settings, count=publish_now, run_date=current.date())
            results["publish_now_retry"] = run_publish_batch(
                db,
                settings,
                now=current,
                ignore_schedule=True,
                limit=publish_now,
            )
        return results

    if render_due_only:
        # Live scheduled run: post at most one due reel, spaced out, in daytime.
        results["expired"] = db.expire_stale(current - timedelta(hours=settings.stale_after_hours))
        reason = _hold_reason(db, settings, current)
        if reason:
            results["publish"] = {"published": 0, "held": reason}
            return results
        results["render_due"] = run_render_batch(
            db,
            settings,
            count=1,
            run_date=current.date(),
            scheduled_before=current.isoformat(),
        )
        publish = run_publish_batch(db, settings, now=current, limit=1)
        results["publish"] = publish
        if publish.get("missing_media", 0) > 0 and not publish.get("published"):
            results["render_missing"] = run_render_batch(
                db, settings, count=1, run_date=current.date(), scheduled_before=current.isoformat()
            )
            results["publish_retry"] = run_publish_batch(db, settings, now=current, limit=1)
        return results
    elif metrics.get("renders_succeeded", 0) < settings.posts_per_day and _time_reached(current, time(1, 0)):
        results["render"] = run_render_batch(db, settings, count=settings.batch_render_size, run_date=current.date())

    if settings.dry_run or settings.publish_ready:
        publish = run_publish_batch(
            db,
            settings,
            now=current,
            ignore_schedule=settings.dry_run,
            limit=settings.posts_per_day,
        )
        results["publish"] = publish
        if publish.get("missing_media", 0) > 0:
            results["render_missing"] = run_render_batch(
                db,
                settings,
                count=settings.batch_render_size,
                run_date=current.date(),
                scheduled_before=current.isoformat(),
            )
            results["publish_retry"] = run_publish_batch(
                db,
                settings,
                now=current,
                ignore_schedule=settings.dry_run,
                limit=settings.posts_per_day,
            )
    else:
        results["publish"] = {"published": 0, "blocked_duplicates": 0, "failed": 0, "missing_media": 0, "skipped": 1}

    return results
