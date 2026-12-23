"""Instagram music from the Audio API, picked per reel by mood.

Once a day the trending music list is read exactly as scripts/probe_publishing.py
does (``GET ig_audio?audio_type=music&user_id=...``) and cached in the DB, keeping
only id, title, artist and duration. At render time ``music_plan`` decides per reel:

- ``ig_audio_mode`` "off": never; "always": whenever a usable track exists;
  "experiment" (default): half the reels, chosen by a hash of the script id.
- The track fits the script's ``audio_mood`` (or its format's default mood), skips
  explicit and off-brand titles, never repeats a track from the last 10 reels, and
  is the same for the same (date, script id).

A reel that will get a track is rendered without the generated music bed (two
music tracks would clash) and publishing attaches the track with
``audio_configuration``, quiet under the voice. Dry runs, no token, a failed list
or no usable track mean "bed", exactly as before, and so does a reel whose publish
already failed twice (publishing then leaves new features out). If attaching fails
at publish time the reel goes out with voice and sound effects only, and that is
recorded: its experiment arm (``variant.music_source``) becomes "none"
(``set_music_source``), and a track Meta refused leaves today's list
(``forget_track``).
"""

from __future__ import annotations

import hashlib
import logging
import re
from datetime import date, datetime

from app.config import Settings
from app.db import Database
from app.publishing.feature_health import feature_enabled
from app.utils import iso_now, json_dumps, json_loads

LOG = logging.getLogger(__name__)

FEATURE = "ig_audio"
RECENT_REELS = 10
# Script-level key holding the variant's bed level while the reel has no bed: the
# experiments score every variant key, and that level is never heard.
STASHED_MUSIC_DB = "music_db_planned"
MOODS = ("hype", "upbeat", "chill", "tense", "emotional", "neutral")
# Default mood by format: pay and job formats lift, tips stay calm, quizzes and myths build tension.
FORMAT_MOODS = {
    "countdown": "hype", "pay_tiers": "hype", "guess_pay": "hype", "pay_math": "hype",
    "pay_podium": "hype", "two_cities": "hype", "siren_alert": "hype",
    "job_alert": "upbeat", "spotlight": "upbeat",
    "redline": "chill", "chat": "chill", "hack": "chill", "playbook": "chill", "pov_meme": "chill",
    "code_puzzle": "tense", "answer_abc": "tense", "resume_spot": "tense", "myth_data": "tense",
    "hot_take": "tense", "quiz": "tense", "myth": "tense",
}

MOOD_WORDS = {
    "hype": re.compile(
        r"\$|\b(hype|lit|fire|flames?|turn ?up|power|boss|money|rich|win|winners?|winning|champions?|run|rush|"
        r"energy|beast|bounce|jump|bang|boom|wild|loud|party|club|go go|let'?s go)\b", re.I),
    "upbeat": re.compile(
        r"\b(happy|happier|good|great|sun|sunny|sunshine|summer|smile|bright|fun|feel|feels|feeling|vibes?|"
        r"groove|dance|dancing|celebrate|yeah|shine|golden|sweet|lovely)\b", re.I),
    "chill": re.compile(
        r"\b(chill|lo-?fi|calm|slow|soft|easy|relax\w*|dream\w*|sleep\w*|night|moon|rain|ocean|sea|waves?|"
        r"breeze|clouds?|coffee|study|piano|acoustic|peace\w*|quiet|float\w*|mellow|sunset|serene)\b", re.I),
    "tense": re.compile(
        r"\b(dark|darkness|danger\w*|tension|tense|thrill\w*|suspense|storm|war|fight\w*|enem(y|ies)|shadows?|"
        r"villains?|doom\w*|battle|chase|hunt\w*|ticking|clock|mystery|monsters?|demons?|devil|ghosts?|fear|"
        r"panic|psycho|chaos|end of the world)\b", re.I),
    "emotional": re.compile(
        r"\b(heart\w*|tears?|cry\w*|miss|missing|alone|lonely|goodbye|sad|broken|hurt|memor(y|ies)|remember|"
        r"forever|angel|soul|someday)\b", re.I),
}
EXPLICIT = re.compile(
    r"\(explicit\)|\b(explicit|fuck\w*|f\*+\w*|shit\w*|sh\*t\w*|bitch\w*|b\*tch\w*|nigg\w*|n\*gg\w*|dick|pussy|"
    r"cock|sex|sexy|porn\w*|hoes?|thots?|slut\w*|whores?|ass|asses|asshole\w*|motherf\w*|damn|goddamn|hell|"
    r"weed|kush|molly|percs?|xans?|xanax|codeine|cocaine|drugs?|stoned|drunk|kill\w*|murder\w*|glock\w*|guns?|"
    r"shoot\w*|opps|pimp\w*|twerk\w*|booty|naked|nude)\b", re.I)
HOLIDAY = re.compile(
    r"\b(christmas|xmas|x-mas|santa|jingle|sleigh|reindeer|mistletoe|snowman|navidad|noel|hanukkah|holidays?|"
    r"december)\b", re.I)
SAD = re.compile(
    r"\b(sad|sadness|cry|crying|cried|tears?|break ?up|broke up|broken|heartbreak\w*|heartbroken|goodbye|lonely|"
    r"alone|miss you|without you|funeral|die|dying|dead|death|grief|hurt|end of the world)\b", re.I)
UPBEAT_MOODS = ("hype", "upbeat")
# "(feat. THE-DREAM)" names an artist, not a mood.
FEATURING = re.compile(r"[(\[]\s*(feat|ft|featuring|with)\b[^)\]]*[)\]]", re.I)


# ------------------------------------------------------------------ picking --


def default_mood(fmt: str) -> str:
    return FORMAT_MOODS.get(fmt, "neutral")


def script_mood(meta: dict) -> str:
    mood = meta.get("audio_mood")
    return mood if mood in MOODS else default_mood(str(meta.get("format") or ""))


def off_brand(track: dict, mood: str, day: date) -> str:
    """Why a track must not go under this reel ("" when it may)."""

    title = str(track.get("title") or "")
    if EXPLICIT.search(f"{title} {track.get('artist') or ''}"):
        return "explicit"
    if HOLIDAY.search(title) and not (day.month == 12 and day.day <= 26):
        return "out of season"
    if mood in UPBEAT_MOODS and SAD.search(title):
        return "sad"
    return ""


def _fit(track: dict, mood: str) -> int:
    """How well a track's words fit the mood: 3 only this mood, 2 this mood among others,
    1 no mood words (beats the wrong mood), 0 other moods only."""

    text = f"{FEATURING.sub(' ', str(track.get('title') or ''))} {track.get('artist') or ''}"
    moods = {name for name, pattern in MOOD_WORDS.items() if pattern.search(text)}
    if mood == "neutral":
        return 2 if not moods else (1 if moods & {"upbeat", "chill"} else 0)
    if moods == {mood}:
        return 3
    if mood in moods:
        return 2
    return 0 if moods else 1


def pick_track(tracks: list[dict], mood: str, recent_ids: set[str], day: date, script_id: int) -> dict | None:
    """The best-fitting usable track; the same (date, script id) always gets the same one."""

    usable = [t for t in tracks if t["audio_id"] not in recent_ids and not off_brand(t, mood, day)]
    if not usable:
        return None
    best = max(_fit(track, mood) for track in usable)
    tier = [track for track in usable if _fit(track, mood) == best]
    digest = int(hashlib.sha256(f"{day.isoformat()}:{script_id}".encode()).hexdigest(), 16)
    return tier[digest % len(tier)]


def in_experiment_arm(script_id: int) -> bool:
    """Deterministic 50/50 split: True for the half of the scripts that get Instagram music."""

    return int(hashlib.sha256(f"ig_audio:{script_id}".encode()).hexdigest(), 16) % 2 == 0


# ------------------------------------------------------------- daily cache --


def _ensure_table(db: Database) -> None:
    with db.connect() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS ig_audio_tracks (
                fetched_on TEXT NOT NULL,
                position INTEGER NOT NULL,
                audio_id TEXT NOT NULL,
                title TEXT NOT NULL,
                artist TEXT NOT NULL,
                duration_ms INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (fetched_on, audio_id)
            )
            """
        )


def _clean_tracks(listing: list) -> list[dict]:
    tracks = []
    for item in listing:
        if not isinstance(item, dict):
            continue
        audio_id, title = str(item.get("audio_id") or "").strip(), str(item.get("title") or "").strip()
        if not audio_id or not title:
            continue
        try:
            duration = int(item.get("duration_in_ms") or 0)
        except (TypeError, ValueError):
            duration = 0
        tracks.append({"audio_id": audio_id, "title": title[:200],
                       "artist": str(item.get("display_artist") or "").strip()[:200], "duration_ms": duration})
    return tracks


def daily_tracks(settings: Settings, db: Database, day: date) -> list[dict]:
    """Today's trending music. The list is fetched at most once a day: a failed
    attempt is remembered too, and that day's reels keep the generated bed."""

    _ensure_table(db)
    key = day.isoformat()
    if not any(row["metric_name"] == "ig_audio_tracks" for row in db.metrics_for_day(key)):
        from app.publishing.instagram_meta import InstagramMetaPublisher

        listing = InstagramMetaPublisher(settings).trending_music()
        tracks = _clean_tracks(listing or [])
        with db.connect() as conn:
            conn.execute("DELETE FROM ig_audio_tracks WHERE fetched_on <> ?", (key,))
            conn.executemany(
                "INSERT OR IGNORE INTO ig_audio_tracks(fetched_on, position, audio_id, title, artist, duration_ms) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                [(key, index, t["audio_id"], t["title"], t["artist"], t["duration_ms"]) for index, t in enumerate(tracks)],
            )
        db.set_metric(key, "ig_audio_tracks", float(len(tracks)), "ok" if listing is not None else "unavailable")
        LOG.info("Instagram music list: %d tracks", len(tracks))
    with db.connect() as conn:
        rows = conn.execute(
            "SELECT audio_id, title, artist, duration_ms FROM ig_audio_tracks WHERE fetched_on = ? ORDER BY position",
            (key,),
        ).fetchall()
    return [{"audio_id": r[0], "title": r[1], "artist": r[2], "duration_ms": r[3]} for r in rows]


def forget_track(db: Database, audio_id: str) -> None:
    """Take a track Meta refused or could not attach off today's list, so no other reel
    gets it today (the next day's list may bring it back)."""

    _ensure_table(db)
    with db.connect() as conn:
        conn.execute("DELETE FROM ig_audio_tracks WHERE audio_id = ?", (str(audio_id),))


def recent_audio_ids(db: Database, script_id: int, limit: int = RECENT_REELS) -> set[str]:
    """Tracks planned for the last ``limit`` reels (other than this script's own earlier renders)."""

    with db.connect() as conn:
        rows = conn.execute(
            """
            SELECT json_extract(metadata_json, '$.music_plan.audio_id') FROM render_jobs
            WHERE status = 'completed' AND script_id <> ?
              AND COALESCE(json_extract(metadata_json, '$.format'), '') <> 'carousel'
            ORDER BY id DESC LIMIT ?
            """,
            (script_id, limit),
        ).fetchall()
    return {str(row[0]) for row in rows if row[0]}


# -------------------------------------------------------------------- plan --


def _mode(settings: Settings) -> str:
    mode = str(settings.ig_audio_mode or "").strip().lower()
    return mode if mode in ("experiment", "always") else "off"


def _has_switchable_bed(settings: Settings, script_row: dict, meta: dict) -> bool:
    """Only renders whose music comes from the generated bed can swap it for Instagram music."""

    if (script_row.get("category") or "") == "jobs_roundup" or meta.get("format") == "carousel":
        return False  # carousels have no sound
    from app.writing.formats import is_studio_format

    if is_studio_format(meta.get("format")):
        return True
    # The card renderer and the video provider use music files of their own.
    return settings.renderer != "cards" and not (settings.enable_video_provider and settings.hf_token)


def music_plan(settings: Settings, db: Database, script_row: dict, now: datetime | None = None) -> dict:
    """``{"source": "ig_audio" | "bed", "audio_id": str | None, "title": str | None}`` for one reel.

    The source is "none" instead of "bed" when the generated bed is switched off.
    """

    plan = {"source": "bed" if settings.music_bed else "none", "audio_id": None, "title": None}
    meta = json_loads(script_row.get("metadata_json"), default={}) or {}
    mode = _mode(settings)
    if mode == "off" or settings.dry_run or not settings.instagram_access_token:
        return plan
    if not _has_switchable_bed(settings, script_row, meta):
        return plan
    script_id = int(script_row["id"])
    if mode == "experiment" and not in_experiment_arm(script_id):
        return plan
    from app.publishing.publish_queue import FAILURES_WITHOUT_NEW_FEATURES, publish_failures

    if publish_failures(db, script_id) >= FAILURES_WITHOUT_NEW_FEATURES:
        return plan  # publishing now leaves the track out, so the reel keeps its bed
    current = now or datetime.now(settings.tzinfo)
    if not feature_enabled(db, FEATURE, current):
        return plan
    day = current.date()
    track = pick_track(daily_tracks(settings, db, day), script_mood(meta), recent_audio_ids(db, script_id), day, script_id)
    if track:
        plan = {"source": "ig_audio", "audio_id": track["audio_id"], "title": track["title"]}
    return plan


def _save_meta(db: Database, script_id: int, meta: dict) -> str:
    metadata_json = json_dumps(meta)
    with db.connect() as conn:
        conn.execute(
            "UPDATE scripts SET metadata_json = ?, updated_at = ? WHERE id = ?",
            (metadata_json, iso_now(), script_id),
        )
    return metadata_json


def apply_music_plan(
    settings: Settings, db: Database, script_row: dict, now: datetime | None = None
) -> tuple[dict, Settings, dict | None]:
    """Plan a reel's music right before it is rendered.

    Returns ``(script_row, settings, plan)`` for the render. With Instagram music
    planned, the settings leave out the generated bed. The script's variant records
    ``music_source`` so the experiments summary compares the two. The experiments
    score every variant key, so a reel without the bed keeps its ``music_db`` outside
    the variant (``music_db_planned``) and gets it back when it is rendered with the
    bed again. With the mode "off" (or for a carousel) nothing changes and the plan is
    None; only the label of an earlier plan is set to what this render gets.
    """

    meta = json_loads(script_row.get("metadata_json"), default={}) or {}
    variant = dict(meta.get("variant") or {})
    if _mode(settings) == "off" or not _has_switchable_bed(settings, script_row, meta):
        if "music_source" not in variant:
            return script_row, settings, None
        plan, source = None, "bed" if settings.music_bed else "none"
    else:
        plan = music_plan(settings, db, script_row, now)
        source = plan["source"]
    variant["music_source"] = source
    updated = {key: value for key, value in meta.items() if key != STASHED_MUSIC_DB}
    stashed = meta.get(STASHED_MUSIC_DB)
    if source == "bed":
        if stashed is not None and "music_db" not in variant:
            variant["music_db"] = stashed  # the bandit's level, back with the bed
    else:
        level = variant.pop("music_db", stashed)
        if level is not None:
            updated[STASHED_MUSIC_DB] = level
    updated["variant"] = variant
    metadata_json = script_row.get("metadata_json")
    if updated != meta:
        metadata_json = _save_meta(db, script_row["id"], updated)
    if source == "ig_audio":
        settings = settings.model_copy(update={"music_bed": False})
    return {**script_row, "metadata_json": metadata_json}, settings, plan


def set_music_source(db: Database, script_id: int, source: str | None) -> None:
    """Make a planned script's experiment arm (``variant.music_source``) what its reel
    really carried: "none" when the track did not attach to a reel rendered without
    the bed (voice and sound effects only)."""

    if not source:
        return
    meta = json_loads((db.script_by_id(int(script_id)) or {}).get("metadata_json"), default={}) or {}
    variant = meta.get("variant")
    if isinstance(variant, dict) and "music_source" in variant and variant["music_source"] != source:
        _save_meta(db, int(script_id), {**meta, "variant": {**variant, "music_source": source}})
