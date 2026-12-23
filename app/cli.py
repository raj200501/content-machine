"""Typer CLI entrypoints."""

from __future__ import annotations

import json

from datetime import datetime
from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table

from app.config import get_settings
from app.logging_utils import configure_logging
from app.scheduler import build_publication_slots
from app.setup_status import build_setup_report

# Tracebacks never show local variables: CI logs are public, and settings hold the keys.
app = typer.Typer(help="Automation CLI for daily internship/new-grad reel generation.", pretty_exceptions_show_locals=False)
console = Console()


def _ctx() -> tuple[Database, object]:
    from app.db import Database

    settings = get_settings()
    configure_logging(settings.log_level)
    db = Database(settings.database_runtime_path, settings=settings)
    return db, settings


def _seed_smoke_items(db: Database, settings) -> None:
    source_id = db.upsert_source(
        "smoke-seed",
        "job_board",
        {"name": "smoke-seed", "source_type": "job_board", "url": "https://example.com/jobs"},
    )
    base_items = [
        {
            "source_type": "job_board",
            "source_url": "https://example.com/datadog-intern",
            "title": "Datadog Software Engineer Intern",
            "normalized_title": "datadog software engineer intern",
            "published_at": datetime.now(settings.tzinfo).isoformat(),
            "fetched_at": datetime.now(settings.tzinfo).isoformat(),
            "text_content": "Datadog has a public internship role for software engineering students.",
            "summary": "Public internship role for software engineering students.",
            "extracted_entities": ["Datadog"],
            "extracted_roles": ["software_engineering", "internship"],
            "freshness_score": 95,
            "relevance_score": 95,
            "duplicate_hash": "smoke1",
            "metadata": {"seed": True},
        },
        {
            "source_type": "job_board",
            "source_url": "https://example.com/cloudflare-new-grad",
            "title": "Cloudflare New Grad Software Engineer",
            "normalized_title": "cloudflare new grad software engineer",
            "published_at": datetime.now(settings.tzinfo).isoformat(),
            "fetched_at": datetime.now(settings.tzinfo).isoformat(),
            "text_content": "Cloudflare has a public new grad posting for software engineering.",
            "summary": "Public new grad posting for software engineering.",
            "extracted_entities": ["Cloudflare"],
            "extracted_roles": ["software_engineering", "new_grad"],
            "freshness_score": 92,
            "relevance_score": 94,
            "duplicate_hash": "smoke2",
            "metadata": {"seed": True},
        },
        {
            "source_type": "rss",
            "source_url": "https://example.com/recruiting-timeline",
            "title": "Internship recruiting timelines are moving earlier",
            "normalized_title": "internship recruiting timelines are moving earlier",
            "published_at": datetime.now(settings.tzinfo).isoformat(),
            "fetched_at": datetime.now(settings.tzinfo).isoformat(),
            "text_content": "Recruiting timelines keep moving earlier, so students should prep resumes and OA practice sooner.",
            "summary": "Recruiting timelines are moving earlier for students.",
            "extracted_entities": [],
            "extracted_roles": ["internship"],
            "freshness_score": 90,
            "relevance_score": 88,
            "duplicate_hash": "smoke3",
            "metadata": {"seed": True},
        },
    ]
    for item in base_items:
        if not db.source_item_exists(item["source_url"], item["normalized_title"], item["duplicate_hash"]):
            db.insert_source_item(source_id, item)


@app.command("init-db")
def init_db() -> None:
    db, settings = _ctx()
    db.init_db()
    console.print(f"Initialized {settings.database_backend} schema.")


@app.command("checkpoint-db")
def checkpoint_db() -> None:
    """Fold SQLite's write-ahead log into the database file before the file is saved or copied."""
    db, settings = _ctx()
    console.print(f"Database checkpoint ({settings.database_backend}): {db.checkpoint()}")


@app.command("setup-status")
def setup_status(
    strict_live: bool = typer.Option(False, "--strict-live", help="Exit non-zero unless live publishing is ready."),
    strict_video: bool = typer.Option(
        False,
        "--strict-video",
        help="Exit non-zero unless provider video generation is ready.",
    ),
) -> None:
    settings = get_settings()
    report = build_setup_report(settings)
    table = Table(title="Content Machine setup status")
    table.add_column("Area")
    table.add_column("Item")
    table.add_column("Status")
    table.add_column("Details")
    for check in report.checks:
        table.add_row(check.category, check.name, check.status, check.detail)
    console.print(table)

    if report.ready_for_github_automation:
        console.print("GitHub automation has the required settings for live publishing.")
    elif report.ready_for_live_publish:
        console.print(
            "Live publishing is configured locally. GitHub-hosted automation still needs Turso state secrets."
        )
    else:
        console.print("Live publishing is not ready yet. Run with DRY_RUN=true until the missing keys are set.")

    if strict_live and not report.ready_for_live_publish:
        raise typer.Exit(1)
    if strict_video and not report.ready_for_provider_video:
        raise typer.Exit(1)


@app.command("sync-env")
def sync_env(
    env_file: Path = typer.Option(Path(".env"), "--env-file", help="Local env file to update."),
    example_file: Path = typer.Option(Path(".env.example"), "--example-file", help="Template env file."),
) -> None:
    from app.env_sync import append_missing_env_values

    added = append_missing_env_values(env_file, example_file)
    if added:
        console.print(f"Added {len(added)} missing env keys to {env_file}: {', '.join(added)}")
    else:
        console.print(f"{env_file} already has every key from {example_file}.")


@app.command("instagram-accounts")
def instagram_accounts() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    if not settings.instagram_access_token:
        console.print("Set INSTAGRAM_ACCESS_TOKEN first, then rerun this command.")
        raise typer.Exit(1)

    from app.publishing.instagram_meta import InstagramMetaPublisher

    accounts = InstagramMetaPublisher(settings).connected_instagram_accounts()
    if not accounts:
        console.print("No connected Instagram Professional accounts were returned for this token.")
        raise typer.Exit(1)

    table = Table(title="Connected Instagram accounts")
    table.add_column("Page")
    table.add_column("Page ID")
    table.add_column("Instagram User ID")
    table.add_column("Username")
    table.add_column("Type")
    for account in accounts:
        table.add_row(
            account["page_name"],
            account["page_id"],
            account["instagram_ig_user_id"],
            account["username"],
            account["account_type"],
        )
    console.print(table)
    console.print("Use the Instagram User ID value for INSTAGRAM_IG_USER_ID.")


@app.command("exchange-token")
def exchange_token(
    write_env: bool = typer.Option(True, "--write-env/--no-write-env", help="Save results into .env"),
    env_path: Path = typer.Option(Path(".env"), "--env-path"),
) -> None:
    """Turn a short-lived Graph API Explorer token into a non-expiring Page token."""

    settings = get_settings()
    configure_logging(settings.log_level)
    from app.env_sync import set_env_values
    from app.publishing.instagram_meta import InstagramMetaPublisher

    result = InstagramMetaPublisher(settings).exchange_for_long_lived_token()
    if "page_token" not in result:
        console.print(
            "Got a long-lived user token, but no Facebook Page with a connected Instagram Professional account. "
            "Connect Instagram to a Page, then rerun."
        )
        raise typer.Exit(1)
    console.print(
        f"Connected: @{result.get('username', '')} via Page '{result.get('page_name', '')}'. "
        f"INSTAGRAM_IG_USER_ID={result['instagram_ig_user_id']}"
    )
    if write_env:
        set_env_values(
            env_path,
            {
                "INSTAGRAM_ACCESS_TOKEN": result["page_token"],
                "INSTAGRAM_IG_USER_ID": result["instagram_ig_user_id"],
            },
        )
        console.print(f"Saved the non-expiring Page token and IG user ID to {env_path} (values not printed).")
        console.print("Copy the same two values into your GitHub Actions secrets.")
    else:
        console.print("Re-run with --write-env to save the values; tokens are never printed.")


@app.command("refresh-sources")
def refresh_sources() -> None:
    db, settings = _ctx()
    db.init_db()
    from app.workflows.refresh_sources import run_refresh_sources

    stats = run_refresh_sources(db, settings)
    console.print(stats)


@app.command("plan-day")
def plan_day() -> None:
    db, settings = _ctx()
    db.init_db()
    from app.workflows.plan_day import run_plan_day

    stats = run_plan_day(db, settings)
    console.print(stats)


@app.command("render-batch")
def render_batch(count: int = typer.Option(20, "--count", min=1)) -> None:
    db, settings = _ctx()
    db.init_db()
    from app.workflows.render_batch import run_render_batch

    stats = run_render_batch(db, settings, count=count)
    console.print(stats)


@app.command("publish-ready")
def publish_ready() -> None:
    db, settings = _ctx()
    db.init_db()
    from app.workflows.publish_batch import run_publish_batch

    stats = run_publish_batch(db, settings, ignore_schedule=settings.dry_run)
    console.print(stats)


@app.command("daily-run")
def daily_run() -> None:
    db, settings = _ctx()
    db.init_db()
    from app.workflows.daily_run import run_daily

    stats = run_daily(db, settings)
    console.print(stats)


@app.command("automation-tick")
def automation_tick() -> None:
    db, settings = _ctx()
    db.init_db()
    from app.workflows.automation_tick import run_automation_tick

    stats = run_automation_tick(db, settings)
    console.print(stats)
    # Read by scripts/health_issue.py to open or close the "posting is broken" issue.
    status_path = settings.output_dir / "last_tick.json"
    status_path.parent.mkdir(parents=True, exist_ok=True)
    status_path.write_text(json.dumps(stats, default=str), encoding="utf-8")


@app.command("jobs-page")
def jobs_page(out: Path = typer.Option(Path("site/index.html"), help="Where to write the page")) -> None:
    """The link-in-bio page: every open role we track, with pay and apply links."""
    db, settings = _ctx()
    db.init_db()
    from datetime import datetime

    from app.planning.topic_mixer import open_postings
    from app.workflows.jobs_page import build_jobs_page

    now = datetime.now(settings.tzinfo)
    items = open_postings(db.recent_source_items(days=30, limit=1000), [], now.date())
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(build_jobs_page(items, settings.brand_handle, now), encoding="utf-8")
    console.print(f"wrote {out}")


@app.command("llm-check")
def llm_check_command() -> None:
    """Confirm the optional LLM key works (used for weekly new tips)."""
    _db, settings = _ctx()
    from app.writing.library_growth import llm_check

    if not settings.llm_api_key:
        console.print("No LLM_API_KEY set.")
        raise typer.Exit(1)
    import logging

    logging.basicConfig(level=logging.INFO)
    console.print(f"Model replied: {llm_check(settings)!r}")


@app.command("grow-preview")
def grow_preview(
    kinds: str = typer.Option(
        "", "--kinds", help="Comma-separated content libraries to grow instead of the usual run (e.g. pov_memes), "
        "each with the full time budget a run has."
    ),
) -> None:
    """Generate one batch of new tips (or of the libraries named) into a throwaway database and print them."""
    _db, settings = _ctx()
    import json
    import logging
    import tempfile
    import time

    from app.db import Database
    from app.writing import library_growth
    from app.writing.library_growth import CONTENT_KINDS, generated_items, grow_libraries

    chosen = [kind.strip() for kind in kinds.split(",") if kind.strip()]
    unknown = [kind for kind in chosen if kind not in CONTENT_KINDS]
    if unknown:
        raise typer.BadParameter(f"not a generated library: {', '.join(unknown)} (one of {', '.join(CONTENT_KINDS)})")
    logging.basicConfig(level=logging.INFO)
    with tempfile.TemporaryDirectory() as tmp:
        scratch = Database(Path(tmp) / "preview.db", settings)
        scratch.init_db()
        if chosen and not (settings.llm_api_key and settings.llm_base_url):
            stats = {"generated": 0, "kept": 0, "rejected": [], "skipped": "no LLM_API_KEY configured"}
        elif chosen:
            stats = {"generated": 0, "kept": 0, "rejected": []}
            for kind in chosen:  # each with the budget a production run gives growth
                library_growth.DEADLINE[0] = time.monotonic() + library_growth.GROWTH_BUDGET_SECONDS
                library_growth.BENCHED.clear()
                library_growth.RESTING.clear()
                library_growth.STRIKES.clear()
                try:
                    library_growth.grow_kind(scratch, settings, kind, stats=stats)
                except Exception as exc:  # one library failing doesn't stop the others
                    stats["rejected"].append(f"{kind}: failed {type(exc).__name__}: {str(exc)[:160]}")
                finally:
                    library_growth.DEADLINE[0] = None
                    library_growth.BENCHED.clear()
                    library_growth.RESTING.clear()
                    library_growth.STRIKES.clear()
        else:
            stats = grow_libraries(scratch, settings)
        console.print(f"generated={stats.get('generated')} kept={stats.get('kept')} skipped={stats.get('skipped', '')}")
        for reason in stats.get("rejected", [])[:40]:
            print(f"  rejected: {reason}")
        print(f"grades: {stats.get('grades')}")
        print(f"repaired: {stats.get('repaired')}")
        print(f"content rotation: {stats.get('rotation')}")
        for note in stats.get("notes", []):
            print(f"  note: {note[:400]}")
        for kind in ("redline", "chat", *CONTENT_KINDS):
            for key, item in generated_items(scratch, kind):
                print(f"({kind} {key}) " + json.dumps(item)[:600])


@app.command("trends")
def trends() -> None:
    """Run the trend radar now and print what's outperforming in the niche."""
    db, settings = _ctx()
    db.init_db()
    from app.publishing.trends import collect_trends, top_outperformers, trend_format_weights

    console.print(collect_trends(db, settings))
    console.print(trend_format_weights(db))
    for row in top_outperformers(db, limit=10):
        console.print(f"@{row['username']} {row['ratio']:.1f}x [{row['topics']}]")


# Learning v2 -------------------------------------------------------------------
@app.command("learning")
def learning() -> None:
    """Show what the learning loop concludes from the state DB (read-only, no network)."""
    db, _settings = _ctx()
    db.init_db()
    from app.insight.performance import load_reels, score_groups
    from app.planning.experiments import summary
    from app.publishing.insights import category_weights, format_weights, generated_share
    from app.publishing.trends import trend_format_weights

    reels = load_reels(db)
    console.print(f"{len(reels)} reels with insights, {sum(reel.hold is not None for reel in reels)} with a skip rate")
    own, trend = format_weights(db), trend_format_weights(db)
    table = Table(title="Formats: shared score (0 = account average)")
    for column in ("Format", "Reels", "With retention", "Median reach", "Score", "±", "Own", "Niche", "Planner"):
        table.add_column(column)
    groups = score_groups(reels, lambda reel: reel.format or None)
    for fmt, group in sorted(groups.items(), key=lambda item: item[1].score, reverse=True):
        mine, niche = own.get(fmt, 1.0), trend.get(fmt, 1.0)
        table.add_row(fmt, str(group.n), str(group.n_retention), f"{group.median_reach:.0f}", f"{group.score:+.3f}",
                      f"{group.uncertainty:.3f}", f"{mine:.2f}", f"{niche:.2f}", f"{mine * niche:.2f}")
    console.print(table)
    console.print({"category_weights": category_weights(db), "generated_share": generated_share(db)})
    for line in summary(db):
        console.print(f"- {line}")
# end Learning v2 ---------------------------------------------------------------


@app.command("weekly-report")
def weekly_report(out: Path = typer.Option(Path("REPORT.md"), help="Where to write the report")) -> None:
    db, settings = _ctx()
    db.init_db()
    from app.workflows.weekly_report import build_weekly_report

    followers = None
    if settings.instagram_access_token:
        try:
            from app.publishing.instagram_meta import InstagramMetaPublisher

            followers = InstagramMetaPublisher(settings).followers_count()
        except Exception as exc:  # the report must never fail the run
            console.print(f"followers unavailable: {str(exc)[:120]}")
    out.write_text(build_weekly_report(db, settings, followers), encoding="utf-8")
    console.print(f"wrote {out}")


@app.command("idea-check")
def idea_check() -> None:
    """Ask the idea engine for one reel per tip category and print what passes the rules."""
    _db, settings = _ctx()
    from app.writing.idea_engine import CATEGORY_BRIEFS, draft_tip_packs

    drafts = draft_tip_packs(list(CATEGORY_BRIEFS), settings)
    for category, draft in drafts.items():
        console.print(f"[bold]{category}[/bold] ({draft.model}): {draft.hook}")
        for beat in draft.beats:
            console.print(f"  - {beat}")
    console.print(f"{len(drafts)} drafts passed")


@app.command("metrics")
def metrics() -> None:
    db, settings = _ctx()
    db.init_db()
    today = datetime.now(settings.tzinfo).date().isoformat()
    rows = db.metrics_for_day(today)
    table = Table(title=f"Metrics for {today}")
    table.add_column("Metric")
    table.add_column("Value")
    table.add_column("Notes")
    for row in rows:
        table.add_row(row["metric_name"], str(row["metric_value"]), row.get("notes") or "")
    console.print(table)


@app.command("smoke-test")
def smoke_test() -> None:
    db, settings = _ctx()
    db.init_db()
    from app.workflows.plan_day import run_plan_day
    from app.workflows.publish_batch import run_publish_batch
    from app.workflows.render_batch import run_render_batch

    _seed_smoke_items(db, settings)
    planned = run_plan_day(db, settings)
    rendered = run_render_batch(db, settings, count=1)
    published = run_publish_batch(db, settings, ignore_schedule=True, limit=1)
    slots = build_publication_slots(datetime.now(settings.tzinfo).date(), settings)
    console.print(
        {
            "planned": planned,
            "rendered": rendered,
            "published": published,
            "sample_publish_slot": slots[0].isoformat(),
        }
    )


# Voice v2 -------------------------------------------------------------------


@app.command("fetch-whisper")
def fetch_whisper() -> None:
    """Download the speech aligner model (faster-whisper) into WHISPER_MODEL_DIR."""

    settings = get_settings()
    configure_logging(settings.log_level)
    from app.media.align import fetch_model

    try:
        fetch_model(settings)
    except Exception as exc:
        console.print(f"Speech aligner model unavailable ({type(exc).__name__}); reels will be voiced with Kokoro.")
        raise typer.Exit(code=1)
    console.print(f"Speech aligner model ready: {settings.whisper_model}")


@app.command("voice-check")
def voice_check(
    out: Path = typer.Option(Path("voice-check"), help="Folder for the MP4"),
    voice: str = typer.Option("", help="Gemini voice (default GEMINI_TTS_VOICE)"),
) -> None:
    """Render ONE dry-run studio reel with Gemini TTS and print what ran. Never publishes."""

    import random
    import shutil
    import time

    from app.media.studio import render_studio
    from app.writing.formats import chat

    settings = get_settings().model_copy(update={"tts_engine": "gemini", "dry_run": True, "capture_postings": False})
    configure_logging(settings.log_level)
    script = chat(0, random.Random(7))
    row = {
        "id": 0,
        "full_script": "\n".join(script.lines),
        "metadata_json": json.dumps(
            {"format": script.format, "scenes": script.scenes, "variant": {"voice": f"gemini:{voice or settings.gemini_tts_voice}"}}
        ),
    }
    out.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    artifact = render_studio(settings, row, out / "work")
    elapsed = time.monotonic() - started
    shutil.copy(artifact.video_path, out / "voice-check.mp4")
    meta = artifact.metadata
    console.print(
        {
            "engine": meta.get("tts_engine"),
            "voice_mode": meta.get("voice_mode"),
            "duration_seconds": round(artifact.duration_seconds, 2),
            "render_seconds": round(elapsed, 1),
            "lines": len(script.lines),
            **(meta.get("voice_stats") or {}),
        }
    )


if __name__ == "__main__":
    app()
