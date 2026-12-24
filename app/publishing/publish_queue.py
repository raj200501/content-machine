"""Publish queue worker."""

from __future__ import annotations

import hashlib
import logging
import re

from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.config import Settings
from app.deadline import Deadline
from app.db import Database
from app.publishing.addons import caption_for_addon, normalize_addon
from app.publishing.feature_health import feature_enabled, record_result
from app.publishing.ig_audio import forget_track, set_music_source
from app.publishing.instagram_meta import InstagramMetaPublisher, PinnedFieldRefused
from app.utils import json_dumps, json_loads
from app.publishing.post_history import script_hash, too_similar
from app.publishing.token_health import is_token_error, set_hold

LOG = logging.getLogger(__name__)

# After this many failed publishes a reel goes out without the newest extras (add-on,
# Instagram music); after one, without the cover and the audio name. A requeue because
# the rendered file is not on this runner is not a failed publish (``attempts`` counts it).
FAILURES_WITHOUT_NEW_FEATURES = 2
# A reel is failed for good after this many failed publishes, or this many attempts in all:
# a requeue for a file missing on a fresh runner sends nothing to Meta, so it counts as an
# attempt, not a failure (each retry run takes two attempts).
MAX_PUBLISH_FAILURES = 5
MAX_PUBLISH_ATTEMPTS = 10
# A reel whose container Meta refuses this many times with nothing optional left on it
# but the AI label is not tried again: it is never posted without the label.
AI_LABEL_MAX_REFUSALS = 3
# Before a live post, the account's newest posts are read once per run: a reel whose
# caption already went live within this window (its record lost, e.g. a run whose state
# was never saved) is not posted again.
DUPLICATE_WINDOW = timedelta(hours=48)
RECENT_POSTS_CHECKED = 10
# Set on a failed publish not found live: until this time later runs check the reel against the
# newest posts whatever its status (unless published or blocked), and never post it from that check.
LIVE_CHECK_KEY = "live_check_until"
# How long after a try its post can still go live. A window is stamped from the run's start, and a
# run, its try included, ends within 30 minutes (timeout-minutes in automation.yml): raise this
# along with that limit.
LIVE_AFTER_TRY = timedelta(hours=1)
# How far past a run's limit the queue is read, so that carousels a direct-upload run leaves
# and reels with failed publishes (which go behind the rest) don't hide a reel it can post.
QUEUE_LOOKAHEAD = 20


def ai_label_required(render_meta: dict) -> bool:
    """True when the reel has a synthetic voice, which pins the AI label on its container.

    Voiced unless the render says otherwise: only voice_mode "none" with no TTS engine
    (or engine "none") counts as voice-free; a render that records neither is voiced.
    """

    engine = str(render_meta.get("tts_engine") or "").strip().lower()
    mode = str(render_meta.get("voice_mode") or "").strip().lower()
    return engine not in {"", "none"} or mode != "none"


def _render_meta(job: dict) -> dict:
    render_meta = json_loads(job.get("render_metadata_json"), default={}) or {}
    nested = render_meta.get("metadata") if isinstance(render_meta.get("metadata"), dict) else {}
    return {**render_meta, **nested}


def _job_meta(job: dict) -> dict:
    job_meta = json_loads(job.get("metadata_json"), default={})
    return job_meta if isinstance(job_meta, dict) else {}


def _failures(job_meta: dict) -> int:
    try:
        return max(0, int(job_meta.get("publish_failures") or 0))
    except (TypeError, ValueError):
        return 0


def publish_failures(db: Database, script_id: int) -> int:
    """Failed publishes so far for a script's publish job (0 when it has none)."""

    with db.connect() as conn:
        row = conn.execute(
            "SELECT metadata_json FROM publish_jobs WHERE script_id = ? ORDER BY id DESC LIMIT 1", (script_id,)
        ).fetchone()
    return _failures(_job_meta({"metadata_json": row[0]})) if row else 0


def _failure_fields(job: dict, **extra) -> dict:
    """publish_jobs fields that count one more failed publish (plus ``extra`` metadata). Never raises."""

    try:
        job_meta = _job_meta(job)
        return {"metadata_json": json_dumps({**job_meta, "publish_failures": _failures(job_meta) + 1, **extra})}
    except Exception as exc:
        LOG.warning("Failed publish not counted for job %s (%s)", job.get("id"), type(exc).__name__)
        return {}


def _label_refusals(job_meta: dict) -> int:
    try:
        return max(0, int(job_meta.get("ai_label_refusals") or 0))
    except (TypeError, ValueError):
        return 0


def _hold_for_label(db: Database, job: dict, exc: PinnedFieldRefused, attempts: int, stats: dict) -> None:
    """Meta refused the reel even with nothing optional on it but the AI label: nothing went out.

    The job goes back to ``ready`` for the next run, with the refusal counted in its
    metadata; after AI_LABEL_MAX_REFUSALS refusals (or the budget every failed publish has:
    MAX_PUBLISH_FAILURES failures, MAX_PUBLISH_ATTEMPTS attempts) it is failed for good,
    never posted without the label. The run's error list carries the reason, so the
    health check opens its issue.
    """

    refusals = _label_refusals(_job_meta(job)) + 1
    failures = _failures(_job_meta(job)) + 1
    final = refusals >= AI_LABEL_MAX_REFUSALS or failures >= MAX_PUBLISH_FAILURES or attempts >= MAX_PUBLISH_ATTEMPTS
    if final:
        reason = (f"AI label refused {refusals} time(s): not published and not tried again, "
                  f"since a voiced reel never goes out without its AI label. Last refusal: {exc}")
    else:
        reason = f"{exc} (AI label refusal {refusals} of {AI_LABEL_MAX_REFUSALS}; the next run tries again)"
    LOG.warning("Publish held for job %s: %s", job["id"], reason)
    db.update_publish_job(
        job["id"], status="failed" if final else "ready", last_error=reason, attempts=attempts,
        **_failure_fields(job, ai_label_refusals=refusals),
    )
    stats["failed"] += 1
    stats["ai_label_refused"] = stats.get("ai_label_refused", 0) + 1
    stats.setdefault("errors", []).append(reason[:300])


def caption_hash(caption: object) -> str:
    """Hash of a caption with its whitespace normalized ('' for an empty caption)."""

    text = " ".join(str(caption or "").split())
    return hashlib.sha256(text.encode("utf-8")).hexdigest() if text else ""


def _live_time(stamp: object) -> datetime | None:
    """A Graph API timestamp ("2026-12-20T10:00:00+0000") as an aware datetime, or None."""

    text = str(stamp or "").strip()
    if not text:
        return None
    text = re.sub(r"Z$", "+00:00", text)
    text = re.sub(r"([+-]\d{2})(\d{2})$", r"\1:\2", text)
    try:
        when = datetime.fromisoformat(text)
    except ValueError:
        return None
    return when if when.tzinfo else when.replace(tzinfo=timezone.utc)


class LiveTwins:
    """The account's newest posts, read at most once per publish step and only when a reel is checked.

    ``find`` returns the post that already carries one of a reel's captions and went live
    within DUPLICATE_WINDOW (a post whose time cannot be read counts as recent), else None.
    When the posts cannot be read, nothing is found and publishing goes ahead as usual.
    """

    def __init__(self, publisher: InstagramMetaPublisher) -> None:
        self.publisher = publisher
        self.posts: list[dict] | None = None
        self.read = False

    def find(self, captions: list[str], now: datetime) -> dict | None:
        if not self.read:
            self.read = True
            try:
                self.posts = self.publisher.recent_media(limit=RECENT_POSTS_CHECKED)
            except Exception as exc:  # the check is best-effort; publishing goes ahead
                LOG.info("Duplicate check skipped (%s)", type(exc).__name__)
                self.posts = None
        wanted = {digest for digest in (caption_hash(caption) for caption in captions) if digest}
        if not self.posts or not wanted:
            return None
        current = now if now.tzinfo else now.replace(tzinfo=timezone.utc)
        for post in self.posts:
            if caption_hash(post.get("caption")) not in wanted:
                continue
            when = _live_time(post.get("timestamp"))
            if when is None or current - when <= DUPLICATE_WINDOW:
                return post
        return None


def _captions_to_match(db: Database, job: dict) -> list[str]:
    """The captions this reel could have gone out with: its own, and with its add-on's question."""

    captions = [str(job.get("caption") or "")]
    try:
        script = db.script_by_id(int(job["script_id"])) or {}
        addon, _reason = normalize_addon((json_loads(script.get("metadata_json"), default={}) or {}).get("addon"))
        if addon:
            captions.append(caption_for_addon(captions[0], addon))
    except Exception as exc:
        LOG.info("Add-on caption not checked for job %s (%s)", job.get("id"), type(exc).__name__)
    return captions


def _media_recorded(db: Database, media_id: str) -> bool:
    with db.connect() as conn:
        return conn.execute(
            "SELECT 1 FROM published_posts WHERE instagram_media_id = ? LIMIT 1", (media_id,)
        ).fetchone() is not None


def _skip_live_twin(db: Database, job: dict, twin: dict, attempts: int, stats: dict) -> bool:
    """The reel's caption is already live: record that post instead of posting a second one.

    A post no other job claims is this reel, published by a run whose record was lost: the
    job is marked published with that media ID and the post is recorded with its real
    time (True). A post another job already claims makes this one a duplicate
    (blocked_duplicate, False).
    """

    media_id = str(twin.get("id") or "")
    when = _live_time(twin.get("timestamp"))
    note = {"media_id": media_id, "live_at": when.isoformat() if when else str(twin.get("timestamp") or "")}
    if not media_id or _media_recorded(db, media_id):
        LOG.warning("Job %s not published: the same caption is already live on another recorded post", job["id"])
        db.update_publish_job(
            job["id"], status="blocked_duplicate", attempts=attempts,
            last_error="duplicate-prevention block: the same caption is already live",
            metadata_json=json_dumps({**_job_meta(job), "duplicate_guard": note}),
        )
        stats["blocked_duplicates"] += 1
        return False
    LOG.warning("Job %s not published again: its caption is already live as media %s", job["id"], media_id)
    db.update_publish_job(
        job["id"], status="published", instagram_media_id=media_id, attempts=attempts,
        last_error="already live (found by the duplicate check); not posted again",
        metadata_json=json_dumps({**_job_meta(job), "duplicate_guard": note}),
    )
    db.insert_published_post(
        publish_job_id=job["id"],
        script_id=job["script_id"],
        instagram_media_id=media_id,
        caption=str(twin.get("caption") or job["caption"]),
        hook=job["hook"],
        script_hash=script_hash(job["full_script"]),
        metadata={"mode": "live", "instagram_media_id": media_id, "duplicate_guard": note},
        published_at=when.astimezone(timezone.utc).isoformat() if when else None,
    )
    stats["already_live"] = stats.get("already_live", 0) + 1
    return True


def _check_until(now: datetime) -> str:
    """When a failed publish stops being checked against the newest posts (UTC, exactly two days on)."""

    current = now if now.tzinfo else now.replace(tzinfo=timezone.utc)
    return (current.astimezone(timezone.utc) + DUPLICATE_WINDOW).isoformat()


def _could_be_its_post(job: dict, twin: dict) -> bool:
    """For a reel that isn't due, whether a live post with its caption can be its own: not if it went
    live well after the reel's last try (the failed try that opened its window, or the try a run left
    'publishing'). Nothing has tried it since, so that post is another reel's with the same caption.
    Its last change doesn't count: a requeue, a skip or an AI-label hold changes a reel without a try.
    A try by a run whose state was lost isn't known here: its post stays unrecorded, as it always has."""

    when = _live_time(twin.get("timestamp"))
    if when is None:
        return True  # can't tell (as everywhere, a post whose time can't be read counts as recent)
    tries = []
    until = _live_time(_job_meta(job).get(LIVE_CHECK_KEY))
    if until is not None:
        tries.append(until - DUPLICATE_WINDOW)
    if job.get("status") == "publishing":
        tries.append(_live_time(job.get("updated_at")))
    tries = [tried for tried in tries if tried is not None]
    return not tries or when <= max(tries) + LIVE_AFTER_TRY


def _caption_hashes(db: Database, jobs: list[dict]) -> set[str]:
    """Hashes of every caption these reels could go out with."""

    return {digest for job in jobs for digest in map(caption_hash, _captions_to_match(db, job)) if digest}


def _not_due_to_check(db: Database, now: datetime, due_ids: set[int]) -> list[dict]:
    """Reels that aren't due but whose last try may have gone live, still in their window: failed
    for good, gone stale, requeued for a missing file, skipped, not due yet (tried early by a manual
    run), or left 'publishing' by a run that died mid-try (checked for two days from that try)."""

    current = now if now.tzinfo else now.replace(tzinfo=timezone.utc)
    try:
        jobs = db.publish_jobs_to_live_check()
    except Exception as exc:  # the check is best-effort; posting goes ahead
        LOG.info("Reels that aren't due not checked (%s)", type(exc).__name__)
        return []
    found = []
    for job in jobs:
        if job["id"] in due_ids:
            continue  # checked with the due reels
        until = _live_time(_job_meta(job).get(LIVE_CHECK_KEY))
        if job.get("status") == "publishing":
            started = _live_time(job.get("updated_at"))
            if started is not None:
                until = max(until, started + DUPLICATE_WINDOW) if until else started + DUPLICATE_WINDOW
        if until is not None and current < until:
            found.append(job)
    return found


def _went_live_within(twin: dict, now: datetime, gap: timedelta) -> bool:
    """Whether a live post went live less than ``gap`` before ``now`` (a time that can't be read counts)."""

    when = _live_time(twin.get("timestamp"))
    if when is None:
        return True
    current = now if now.tzinfo else now.replace(tzinfo=timezone.utc)
    return current - when < gap


def _hold_for_token(db: Database, job: dict, exc: Exception, now: datetime, stats: dict) -> None:
    """Meta rejected the access token (code 190 or 102): start the token hold.

    The job goes back to ready without counting the attempt or a failed publish: nothing
    was wrong with the reel. Later runs render and publish nothing until the token works
    again (token_health.check_hold); the hold's own daily alert replaces the failure alarm.
    """

    db.update_publish_job(
        job["id"], status="ready", attempts=int(job.get("attempts", 0) or 0),
        last_error=(f"Held: Meta rejected the access token (code {getattr(exc, 'code', None)}, "
                    f"subcode {getattr(exc, 'subcode', None)}); posting resumes once a working token is detected."),
    )
    try:
        set_hold(db, exc, now)
    except Exception as hold_exc:  # the next run meets the same error and tries again
        LOG.warning("Token hold not saved (%s)", type(hold_exc).__name__)
    stats["token_hold"] = {"code": getattr(exc, "code", None), "subcode": getattr(exc, "subcode", None)}


def _reel_extras(db: Database, settings: Settings, job: dict, render_meta: dict, now: datetime) -> tuple[dict, dict]:
    """The optional extras for one reel: native add-on, Instagram track, cover, original-audio name.

    Returns (keyword arguments for publish_reel, notes for the features record).
    A reel whose publish already failed leaves out the extras least proven live:
    the cover and audio name after one failure, everything new after two. A feature
    paused after repeated misses (feature_health.py) is left out too.
    """

    failures = _failures(_job_meta(job))
    script = db.script_by_id(int(job["script_id"])) or {}
    script_meta = json_loads(script.get("metadata_json"), default={}) or {}
    kwargs: dict = {}
    notes: dict = {}

    addon, reason = normalize_addon(script_meta.get("addon"))
    if addon and not settings.caption_addons:
        addon, reason = None, "caption add-ons are switched off"
    elif addon and failures >= FAILURES_WITHOUT_NEW_FEATURES:
        addon, reason = None, "retry without new features"
    elif addon and not feature_enabled(db, addon["type"], now):
        addon, reason = None, f"{addon['type']} paused after repeated misses"
    if addon:
        kwargs["addon"] = addon
    if reason:
        notes["addon_skipped"] = reason

    plan = render_meta.get("music_plan") if isinstance(render_meta.get("music_plan"), dict) else {}
    if plan:
        notes["music_source"] = plan.get("source")
    if plan.get("source") == "ig_audio" and plan.get("audio_id"):
        if failures < FAILURES_WITHOUT_NEW_FEATURES:
            # Music quiet under the voice (the voice stays at full volume); a reel with
            # no voice is carried by the music.
            voice_free = (render_meta.get("voice_mode") or script_meta.get("voice_mode")) == "none"
            volume = 100 if voice_free else max(1, min(100, settings.ig_audio_volume))
            kwargs["audio"] = {"audio_id": str(plan["audio_id"]), "audio_volume": volume, "video_volume": 100}
        else:
            # Voice and sound effects only. A reel rendered again after this many failures
            # gets the generated bed instead (ig_audio.music_plan).
            notes["audio_skipped"] = "retry without new features"
    elif plan.get("source") != "ig_audio" and settings.original_audio_name.strip() and failures == 0:
        if feature_enabled(db, "audio_name", now):
            kwargs["audio_name"] = settings.original_audio_name.strip()
        else:
            notes["audio_name_skipped"] = "audio_name paused after repeated misses"

    if render_meta.get("cover_path") and failures == 0:
        if feature_enabled(db, "cover", now):
            kwargs["cover_path"] = Path(str(render_meta["cover_path"]))  # used only with a public media URL
        else:
            notes["cover_skipped"] = "cover paused after repeated misses"
    return kwargs, notes


def _features_record(job: dict, result: dict, extras: dict, notes: dict) -> tuple[str, dict]:
    """(the caption as posted, extra publish_jobs fields) after a publish. Never raises:
    the post is already out, and an error here would send the job back to the queue."""

    try:
        features = result.get("features")
        if not isinstance(features, dict):
            return job["caption"], {}
        features.update(notes)
        if features.get("music_source") == "ig_audio" and (
            not features.get("audio_id") or features.get("audio_verified") is False
        ):
            features["music_source"] = "none"  # rendered without the bed, and the track did not attach
        caption = job["caption"]
        if features.get("addon") and extras.get("addon"):
            caption = caption_for_addon(job["caption"], extras["addon"])
        return caption, {"metadata_json": json_dumps({**_job_meta(job), "features": features})}
    except Exception as exc:
        LOG.warning("Feature record skipped for job %s (%s)", job.get("id"), type(exc).__name__)
        return job["caption"], {}


def _record_health(db: Database, extras: dict, features: dict, now: datetime) -> None:
    """Count verified hits and misses per feature (3 misses in a row pause one).

    A feature Meta refused is a miss, and so is each of several new features left out
    together after a refusal that named none of them ("suspected"): the one at fault
    keeps missing while the others score hits on other reels. One left out with
    everything else is unknown. Covers and audio names cannot be read back, so Meta
    taking them counts as a hit. A track Meta refused or did not attach leaves today's list.
    """

    blamed = set(features.get("refused") or []) | set(features.get("suspected") or [])
    checks = []
    if extras.get("addon"):
        checks.append((extras["addon"]["type"], "addon", features.get("addon_verified")))
    if extras.get("audio"):
        checks.append(("ig_audio", "audio", features.get("audio_verified")))
    if extras.get("audio_name"):
        checks.append(("audio_name", "audio_name", True if features.get("audio_name") else None))
    if features.get("cover") or "cover" in (features.get("dropped") or []):
        checks.append(("cover", "cover", True if features.get("cover") else None))
    for health_name, name, verified in checks:
        record_result(db, health_name, False if name in blamed else verified, now)
    if extras.get("audio") and ("audio" in blamed or features.get("audio_verified") is False):
        forget_track(db, extras["audio"]["audio_id"])


def publish_due_jobs(
    db: Database,
    settings: Settings,
    *,
    now: datetime | None = None,
    ignore_schedule: bool = False,
    limit: int = 20,
    deadline: Deadline | None = None,
) -> dict[str, int]:
    """Publish the due reels. ``deadline`` (the run's time limit) only stops container
    polling before it; a due reel is never skipped for it."""

    publisher = InstagramMetaPublisher(settings, deadline=deadline)
    run_now = now or datetime.now(settings.tzinfo)
    # Without a public media URL (direct upload) carousels cannot go out: Meta fetches
    # images from a URL. Leave them untouched for the next run and look further down
    # the queue for a reel instead.
    direct = settings.direct_upload and not settings.dry_run
    due_jobs = db.due_publish_jobs(run_now.isoformat(), limit=limit + QUEUE_LOOKAHEAD, ignore_schedule=ignore_schedule)
    # Fewest failed publishes first, in slot order within each count: a reel Meta keeps refusing
    # waits behind the due reels it would otherwise hold back (a live run posts one reel), and is
    # tried again when none is due, until it is failed for good or goes stale.
    due_jobs.sort(key=lambda job: _failures(_job_meta(job)))
    recent_posts = db.recent_published_posts(30)
    stats = {"published": 0, "blocked_duplicates": 0, "failed": 0, "missing_media": 0}
    handled = 0
    live_twins = None if settings.dry_run else LiveTwins(publisher)
    # A reel whose publish failed may be live all the same (Meta published it and its reply was
    # lost). Before a reel with fewer failures takes the run, each such due reel, and each reel that
    # isn't due but is within its check window (LIVE_CHECK_KEY, or left 'publishing'), is checked
    # against the account's newest posts (the loop's own check, read once per run): one that is live
    # is recorded with the time it went live. It takes the run's turn only if it went live within the
    # gap between posts (the run's spacing check couldn't know of it); after that, the next run's
    # spacing counts from it. A reel that isn't due is never posted from here.
    gap = timedelta(minutes=settings.min_publish_gap_minutes)
    reconciled: set[int] = set()
    due_captions: set[str] | None = None  # read only when a reel that isn't due finds its caption live
    if live_twins is not None:
        not_due = _not_due_to_check(db, run_now, {job["id"] for job in due_jobs})
        not_due_ids = {job["id"] for job in not_due}
        to_check = [job for job in due_jobs if _failures(_job_meta(job))] + not_due
        for job in to_check:
            if handled >= limit:
                break
            try:
                twin = live_twins.find(_captions_to_match(db, job), run_now)
            except Exception as exc:  # a failed check never stops a post
                LOG.info("Duplicate check skipped for job %s (%s)", job["id"], type(exc).__name__)
                twin = None
            if twin is None:
                continue
            media_id = str(twin.get("id") or "")
            if job["id"] in not_due_ids:
                if not media_id or _media_recorded(db, media_id):
                    continue  # its caption is on a post already recorded: left as it is
                if not _could_be_its_post(job, twin):
                    continue  # live after anything could have tried it: another reel's post
                if due_captions is None:
                    due_captions = _caption_hashes(db, due_jobs)
                if caption_hash(twin.get("caption")) in due_captions:
                    continue  # a due reel has this caption too: its own check claims the post
            recorded = _skip_live_twin(db, job, twin, int(job.get("attempts", 0) or 0) + 1, stats)
            reconciled.add(job["id"])
            if recorded and not ignore_schedule and _went_live_within(twin, run_now, gap):
                handled += 1  # too soon after it for another post in this run (a manual run ignores the gap)

    for job in due_jobs:
        if handled >= limit:
            break
        if job["id"] in reconciled:
            continue
        if direct and _render_meta(job).get("format") == "carousel":
            stats["deferred"] = stats.get("deferred", 0) + 1
            continue
        handled += 1
        current_attempts = int(job.get("attempts", 0)) + 1
        if too_similar(job["full_script"], recent_posts):
            db.update_publish_job(
                job["id"],
                status="blocked_duplicate",
                attempts=current_attempts,
                last_error="duplicate-prevention block",
            )
            stats["blocked_duplicates"] += 1
            continue
        if live_twins is not None:
            try:
                twin = live_twins.find(_captions_to_match(db, job), run_now)
            except Exception as exc:  # a failed check never stops a post
                LOG.info("Duplicate check skipped for job %s (%s)", job["id"], type(exc).__name__)
                twin = None
            if twin is not None:
                _skip_live_twin(db, job, twin, current_attempts, stats)
                continue

        db.update_publish_job(job["id"], status="publishing", attempts=current_attempts)
        try:
            render_path = Path(job["output_path"])
            if not render_path.exists():
                db.fail_render_job(
                    job["render_job_id"],
                    "Rendered media is not present on this runner.",
                    {"reason": "ephemeral_runner"},
                )
                db.update_publish_job(
                    job["id"],
                    status="planned",
                    render_job_id=None,
                    attempts=current_attempts,
                    last_error="Rendered media is not present on this runner; queued for rerender.",
                )
                db.update_script_status(job["script_id"], "planned")
                stats["failed"] += 1
                stats["missing_media"] += 1
                continue
            render_meta = _render_meta(job)
            thumb_offset = render_meta.get("thumb_offset_ms")
            extras: dict = {}
            notes: dict = {}
            if render_meta.get("format") == "carousel":
                result = publisher.publish_carousel(
                    [Path(path) for path in render_meta.get("slides", [])],
                    job["caption"],
                    f"{job['script_id']}-{job['hook']}",
                )
            else:
                # Optional extras (add-on, music, cover, audio name): any problem means none.
                try:
                    extras, notes = _reel_extras(db, settings, job, render_meta, run_now)
                except Exception as exc:
                    LOG.warning("Publishing extras skipped for job %s (%s)", job["id"], type(exc).__name__)
                    extras, notes = {}, {"extras_error": type(exc).__name__}
                result = publisher.publish_reel(
                    render_path,
                    job["caption"],
                    f"{job['script_id']}-{job['hook']}",
                    thumb_offset_ms=int(thumb_offset) if thumb_offset else None,
                    category=job.get("category"),
                    ai_label_required=ai_label_required(render_meta),
                    **extras,
                )
            posted_caption, published_fields = _features_record(job, result, extras, notes)
            db.update_publish_job(
                job["id"],
                status="published",
                media_url=result.get("media_url"),
                instagram_creation_id=result.get("creation_id"),
                instagram_media_id=result.get("instagram_media_id"),
                last_error="",
                **published_fields,
            )
            digest = script_hash(job["full_script"])
            db.insert_published_post(
                publish_job_id=job["id"],
                script_id=job["script_id"],
                instagram_media_id=result["instagram_media_id"],
                caption=posted_caption,
                hook=job["hook"],
                script_hash=digest,
                metadata=result,
            )
            recent_posts.insert(0, {"caption": posted_caption, "hook": job["hook"]})
            stats["published"] += 1
            if isinstance(result.get("features"), dict):
                try:  # bookkeeping only; the post is out
                    if result.get("mode") == "live":
                        _record_health(db, extras, result["features"], run_now)
                    set_music_source(db, job["script_id"], result["features"].get("music_source"))
                except Exception as exc:
                    LOG.warning("Feature health not recorded for job %s (%s)", job["id"], type(exc).__name__)
        except PinnedFieldRefused as exc:
            _hold_for_label(db, job, exc, current_attempts, stats)
        except Exception as exc:
            if is_token_error(exc):
                _hold_for_token(db, job, exc, run_now, stats)
                break  # the same token would fail every other reel too
            # Meta error messages never include the access token (see MetaAPIError).
            logging.getLogger(__name__).warning(
                "Publish failed for job %s (attempt %s): %s", job["id"], current_attempts, exc
            )
            if live_twins is not None:
                # The try may have gone live with its reply lost: the newest posts are read again
                # (the run's read predates it), so a live post is recorded now.
                try:
                    twin = LiveTwins(publisher).find(_captions_to_match(db, job), run_now)
                except Exception as check_error:  # its own name: `exc` is still needed below
                    LOG.info("Duplicate check skipped for job %s (%s)", job["id"], type(check_error).__name__)
                    twin = None
                if twin is not None:
                    _skip_live_twin(db, job, twin, current_attempts, stats)
                    continue
            final = _failures(_job_meta(job)) + 1 >= MAX_PUBLISH_FAILURES or current_attempts >= MAX_PUBLISH_ATTEMPTS
            status = "failed" if final else "ready"
            # Not found live, but the posts may not have been readable, or Meta may not list the post
            # yet: later runs check it again until the window ends, also once it has ended.
            check = {} if live_twins is None else {LIVE_CHECK_KEY: _check_until(run_now)}
            db.update_publish_job(
                job["id"], status=status, last_error=str(exc), attempts=current_attempts,
                **_failure_fields(job, **check),
            )
            stats["failed"] += 1
            stats.setdefault("errors", []).append(str(exc)[:300])

    return stats
