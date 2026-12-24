"""Plan a full day of content and generate scripts."""

from __future__ import annotations

import logging
import random
from datetime import date, datetime

from app.config import Settings
from app.db import Database
from app.planning.calendar import day_schedule
from app.planning.topic_mixer import build_daily_topics
from app.utils import json_loads
from app.publishing.insights import category_weights, generated_share, hook_examples, hook_weights
from app.writing.idea_engine import CATEGORY_BRIEFS, draft_tip_packs
from app.writing.fact_guard import guard_script
from app.writing.script_writer import build_script

LOG = logging.getLogger(__name__)
PLANNED_METRIC = "day_planned"


def distinct_caption(db, text: str, hashtags: str, scheduled_at: str) -> str:
    """The caption's text, kept distinct from every reel scheduled within a week of this one: the
    duplicate check (publish_queue) takes a live post that carries a reel's caption for that reel's
    own, so two reels must never share one. Segments make theirs distinct; this backs them up by
    numbering a repeat ("(2)" at the end). The week is counted from the reel's slot, so planning the
    day again from the same state gives the same caption."""

    from app.publishing.publish_queue import caption_hash

    try:
        taken = {caption_hash(other) for other in db.publish_captions_near(scheduled_at, days=7)}
    except Exception:
        LOG.exception("captions of nearby reels not read; the caption is kept as written")
        return text
    numbered, number = text, 2
    while caption_hash(f"{numbered}\n\n{hashtags}") in taken:
        numbered = f"{text}\n\n({number})"
        number += 1
    if numbered != text:
        LOG.warning("Caption already used by a reel scheduled within a week: numbered (%s)", number - 1)
    return numbered


def _show_on(settings: Settings) -> bool:
    return str(getattr(settings, "show_mode", "off") or "off").strip().lower() in {"on", "true", "1", "yes"}


def _already_planned(db: Database, day: str) -> bool:
    try:
        return any(row.get("metric_name") == PLANNED_METRIC for row in db.metrics_for_day(day))
    except Exception:
        return False


def run_plan_day(db: Database, settings: Settings, run_date: date | None = None) -> dict[str, int]:
    target_date = run_date or datetime.now(settings.tzinfo).date()
    if db.count_scripts_for_day(target_date.isoformat()) >= settings.posts_per_day:
        return {"scripts_generated": 0, "already_planned": settings.posts_per_day}
    if _already_planned(db, target_date.isoformat()):
        # The show leaves a slot empty rather than fill it; the day is still planned.
        return {"scripts_generated": 0, "already_planned": db.count_scripts_for_day(target_date.isoformat())}
    # A run that stopped part-way planned some slots already: never plan them twice.
    taken_slots = {str(row.get("scheduled_at") or "") for row in db.scripts_for_day(target_date.isoformat())}

    source_items = db.recent_source_items(days=30, limit=1500)  # 77 job boards x 10 roles, plus news
    seen = {item.get("id") for item in source_items}
    source_items += [item for item in db.listed_job_items(days=3) if item.get("id") not in seen]
    recent_scripts = db.recent_scripts(days=30)
    slots = day_schedule(target_date, settings)
    multipliers = category_weights(db)
    topics = build_daily_topics(target_date, slots, source_items, recent_scripts, multipliers)

    recent_hooks = {script["hook"] for script in recent_scripts}
    # Research and feedback before drafting: which hook templates have earned
    # reach and shares on this account, and which were used most recently.
    hook_performance = hook_weights(db)
    recent_hook_ids = [
        (json_loads(script.get("metadata_json"), default={}) or {}).get("hook_id", "")
        for script in sorted(recent_scripts, key=lambda row: str(row.get("scheduled_at", "")), reverse=True)
    ]
    # Fresh ideas for today's tip slots, steered by what has worked on this account
    # and by today's hiring headlines. Falls back to the hand-written packs.
    winners, losers = hook_examples(db)
    headlines = [
        str(item.get("title", ""))
        for item in source_items
        if item.get("source_type") != "job_board" and item.get("title")
    ][:8]
    drafts = {}
    if settings.idea_engine:
        drafts = draft_tip_packs(
            [topic.category for topic in topics if topic.category in CATEGORY_BRIEFS],
            settings,
            winners=winners,
            losers=losers,
            used_hooks=sorted(recent_hooks),
            headlines=headlines,
        )
    # Research-backed formats built from real data and the checked libraries.
    planner = None
    if settings.studio_formats:
        from app.planning.format_planner import DayPlanner
        from app.planning.topic_mixer import open_postings

        planner = DayPlanner(
            open_postings(source_items, recent_scripts, target_date), recent_hook_ids, target_date, source_items, hook_performance
        )
        planner.db = db
        try:
            from app.publishing.insights import format_weights
            from app.publishing.trends import trend_format_weights

            planner.set_format_weights(format_weights(db), trend_format_weights(db))
        except Exception:  # learning signals are optional
            pass
        try:
            from app.writing.library_growth import generated_items

            for kind in ("redline", "chat"):
                planner.add_generated(kind, generated_items(db, kind))
        except Exception:
            pass
    # Generated vs hand-written: start even, then follow which earns more.
    share = generated_share(db)
    if planner is not None:  # Learning v2: generated library items earn their share too
        from app.publishing.insights import tilt_generated

        tilt_generated(planner.performance, planner.extra, share)
    show = None
    if planner is not None and _show_on(settings):
        try:
            from app.planning.show_planner import ShowPlanner

            show = ShowPlanner(db, settings, target_date, planner, source_items=source_items)
        except Exception:  # the classic plan still runs
            LOG.exception("show planner failed to start; planning the classic formats")
            show = None
    chooser = random.Random(target_date.toordinal())
    created = 0
    unsupported = 0
    left_empty = 0
    for topic in topics:
        if topic.scheduled_at in taken_slots:
            continue
        studio = None
        if show is not None:
            try:
                studio, topic = show.next(topic)
            except Exception:
                LOG.exception("show planner failed on slot %s", topic.slot_index)
                studio = None
            if studio is None:
                from app.planning.show_planner import MIN_DAILY

                if created + len(taken_slots) < MIN_DAILY:  # the day's floor: past the caps, never generic
                    try:
                        studio, topic = show.next(topic, relax=True)
                    except Exception:
                        LOG.exception("show planner failed on slot %s", topic.slot_index)
                        studio = None
                if studio is None:
                    left_empty += 1  # never filler: no arm had fresh material for this slot
                    continue
        evidence_items = db.source_items_by_ids(topic.source_item_ids)
        topic_id = db.insert_content_topic(
            {
                "day": topic.day,
                "slot_index": topic.slot_index,
                "scheduled_at": topic.scheduled_at,
                "category": topic.category,
                "hook_style": topic.hook_style,
                "title": topic.title,
                "angle": topic.angle,
                "company": topic.company,
                "source_item_ids": topic.source_item_ids,
                "freshness_score": topic.freshness_score,
                "metadata": topic.metadata,
            }
        )
        draft = drafts.pop(topic.category, None) if chooser.random() < share else None
        if studio is None:
            studio = planner.build(topic) if planner is not None else None
        if studio is not None:
            from app.planning.format_planner import to_package

            package = to_package(topic, studio, evidence_items)
        else:
            package = build_script(topic, evidence_items, recent_hooks, hook_performance, recent_hook_ids, draft)
        recent_hooks.add(package.hook)
        recent_hook_ids.insert(0, package.metadata.get("hook_id", ""))
        if studio is not None:
            # Numbers come straight from postings or are computed from them; keep them as written.
            from types import SimpleNamespace

            guarded = SimpleNamespace(passed=True, script_text=package.full_script, claims=[])
            fact_status = "computed"
        else:
            guarded = guard_script(package.full_script, evidence_items)
            fact_status = "passed" if guarded.passed else "softened"
            if not guarded.passed:
                unsupported += 1

        hashtags = " ".join(package.caption.hashtags)
        caption = distinct_caption(db, package.caption.caption, hashtags, topic.scheduled_at)
        script_id = db.insert_script(
            {
                "topic_id": topic_id,
                "script_date": topic.day,
                "scheduled_at": topic.scheduled_at,
                "hook": package.hook,
                "beats": package.beats,
                "cta": package.cta,
                "full_script": guarded.script_text,
                "caption": caption,
                "hashtags": hashtags,
                "source_notes": package.caption.source_notes,
                "compliance_notes": package.caption.compliance_notes,
                "fact_status": fact_status,
                "evidence": package.evidence,
                "metadata": package.metadata,
                "status": "planned",
            }
        )
        for claim in guarded.claims:
            db.insert_claim(script_id, claim.claim_text, claim.evidence, claim.supported)
        db.create_publish_job(script_id, topic.scheduled_at, f"{caption}\n\n{hashtags}")
        created += 1

    db.set_metric(target_date.isoformat(), "scripts_generated", created)
    db.set_metric(target_date.isoformat(), "fact_guard_softened", unsupported)
    result = {"scripts_generated": created, "fact_guard_softened": unsupported}
    if show is not None:
        db.set_metric(target_date.isoformat(), "show_slots_left_empty", left_empty)
        db.set_metric(target_date.isoformat(), PLANNED_METRIC, created + len(taken_slots),
                      " ".join(arm for arm in show.today))
        result["show_arms"] = list(show.today)
        result["slots_left_empty"] = left_empty
    return result
