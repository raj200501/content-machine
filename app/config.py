"""Runtime configuration."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Environment-driven application settings."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    instagram_access_token: str = ""
    instagram_ig_user_id: str = ""
    instagram_app_id: str = ""
    instagram_app_secret: str = ""
    hf_token: str = ""
    timezone: str = "America/New_York"

    hf_video_model: str = "Wan-AI/Wan2.1-T2V-1.3B-Diffusers"
    hf_image_model: str = "stabilityai/stable-diffusion-xl-base-1.0"
    enable_youtube_transcripts: bool = True
    enable_video_provider: bool = False
    enable_local_fallback: bool = True
    posts_per_day: int = 20
    # Manual runs: render and publish this many of today's next reels immediately,
    # ignoring their scheduled slots (0 = only publish what is due).
    publish_now_count: int = 0
    # Free idea engine: a small open model run by llama.cpp inside the runner
    # (scripts/install_idea_model.sh), or any OpenAI-compatible endpoint.
    idea_engine: bool = False  # the free 4B model wrote off-topic tips; formats + libraries replace it
    studio_formats: bool = True
    # The show (GROWTH_PLAN.md section 4): "on" lets the show planner give each slot to a show
    # segment or a classic format by Thompson sampling on escapes; "off" keeps the classic plan.
    show_mode: str = "off"
    llm_dir: Path = Path("assets/llm")
    llm_base_url: str = ""
    llm_api_key: str = ""
    llm_model: str = "gemini-2.5-flash"
    batch_render_size: int = 20
    dry_run: bool = True
    log_level: str = "INFO"
    publication_start_hour: int = 8
    publication_end_hour: int = 22

    database_path: Path = Path("output/content_machine.db")
    source_config_path: Path = Path("app/source_ingest/source_definitions.json")
    output_dir: Path = Path("output")
    assets_dir: Path = Path("assets")
    media_staging_dir: Path = Path("output/published/staged")
    turso_database_url: str = ""
    turso_auth_token: str = ""
    turso_sync_interval_seconds: int = 300

    ffmpeg_binary: str = "ffmpeg"
    ffprobe_binary: str = "ffprobe"
    request_timeout_seconds: int = 25
    provider_timeout_seconds: int = 90
    max_source_items_per_ingest: int = 20
    meta_graph_api_version: str = "v24.0"
    public_media_base_url: str = ""
    # "url": Instagram fetches each reel from PUBLIC_MEDIA_BASE_URL (the tunnel).
    # "resumable": reels are uploaded straight to Instagram (no public URL needed);
    # the tunnel script switches to it when no tunnel could be opened.
    instagram_upload_mode: str = "url"
    user_agent: str = "content-machine/0.1 (+https://example.com/content-machine)"
    r2_account_id: str = ""
    r2_access_key_id: str = ""
    r2_secret_access_key: str = ""
    r2_bucket: str = ""
    r2_endpoint_url: str = ""
    r2_region: str = "auto"
    delete_staged_media_after_publish: bool = True

    # Voice: "auto" uses Kokoro when its model files exist, else the older chain.
    tts_engine: str = "auto"
    kokoro_model_path: str = ""
    kokoro_voices_path: str = ""
    kokoro_voice: str = "af_heart"
    kokoro_speed: float = 1.0
    voice_pause_after_hook: float = 0.32
    voice_pause_between_lines: float = 0.2
    # Voice v2: with TTS_ENGINE=auto, Gemini TTS (free tier, uses LLM_API_KEY) voices
    # the whole script in one take and a local speech aligner (faster-whisper, model
    # fetched by `python -m app.cli fetch-whisper`) times every caption word. Any
    # failure falls back to Kokoro. TTS_ENGINE=kokoro keeps the old voice only.
    gemini_tts_enabled: bool = True
    gemini_tts_models: str = "gemini-3.8-flash-tts,gemini-3.8-flash-lite-tts,gemini-2.5-flash-preview-tts"
    gemini_tts_voice: str = "Laomedeia"
    gemini_tts_style: str = (
        "Read this as a fast, upbeat tech creator talking straight to one friend on Instagram: "
        "punchy, confident, a little playful, natural rhythm, never an announcer. "
        "Leave a short beat between lines."
    )
    whisper_model: str = "base.en"
    whisper_model_dir: Path = Path("models/whisper")
    voice_target_wpm: float = 185.0
    voice_polish: bool = True  # highpass/compressor/presence/de-esser on the voice before the mix
    # End Voice v2
    # Soft generated music bed under the voice (no licensed audio needed).
    music_bed: bool = True
    music_bed_volume_db: float = -24.0
    render_fps: int = 30
    tip_style: str = "notes"  # notes (typing on a phone) | motion (big kinetic text)
    sound_effects: bool = True
    # Screen-capture real job postings (needs Playwright + Chromium). Off: the house rules allow no
    # screenshots of real company pages, so posting cards are drawn from structured data.
    capture_postings: bool = False
    sfx_volume_db: float = -10.0
    # Scheduled runs: GitHub cron fires late or not at all, so the app decides
    # what to post. At most one post per run, spaced out, never overnight, and
    # anything more than stale_after_hours overdue is dropped.
    posting_start: str = "07:30"
    posting_end: str = "23:30"
    min_publish_gap_minutes: int = 100
    stale_after_hours: int = 12
    # The automation tick's time limit, from its start: optional steps (insights, trend
    # scans, backfills, library growth, comment replies) are skipped once it is near, and
    # container polling stops before it. Publishing a due reel is never skipped for it.
    # 0 turns the limit off. The Actions job itself is killed at 30 minutes.
    tick_deadline_min: float = 22
    # Disclose the synthetic voice (Meta's AI-content labeling policy). A reel with a
    # synthetic voice always carries the label, pinned, whatever this says; this only
    # decides whether voice-free reels carry it too (as an optional, droppable field).
    # Off: a voice-free reel (POV) is hand-written text and a drawn mascot, with nothing
    # AI-generated to disclose, and an "AI info" label on it would misdescribe it.
    label_ai_generated: bool = False
    # Trial Reels (non-followers first) unlock around 200 followers on professional accounts.
    trial_reels: str = "auto"  # auto | off
    trial_reels_min_followers: int = 200
    trial_reel_categories: str = "interview_prep,application_strategy"
    renderer: str = "motion"  # motion (frame-by-frame) | cards (old still cards)

    piper_model_path: str = ""
    piper_voice: str = "en_US-lessac-medium"
    piper_length_scale: float = 0.92
    macos_say_voice: str = "Samantha"
    linux_tts_voice: str = "en-us"
    enable_gtts_fallback: bool = False
    default_cta: str = "Follow for daily internship and new-grad reels."
    brand_handle: str = ""
    burn_subtitles: bool = False

    # --- Publishing v2 (app/publishing/addons.py, ig_audio.py) ---
    # Native poll or comment prompt when a script carries an "addon"; the caption opens with its question.
    caption_addons: bool = True
    # Instagram music from the Audio API: off | experiment (half the reels, by script id) | always.
    ig_audio_mode: str = "experiment"
    # Music level under the voice (Meta's audio_volume, 1-100); the voice keeps video_volume 100.
    ig_audio_volume: int = 15
    # Name of the reel's own sound when no Instagram track is attached (Meta's audio_name).
    original_audio_name: str = "careerstacked • CS career tips"
    # --- end Publishing v2 ---
    # --- comments package: comment engine (app/publishing/comments.py) ---
    # Master switch: reply to comments on the last week's posts and seed first comments.
    # Off until the safe defaults in GROWTH_PLAN.md item #3 are built (template pools of at
    # least 40 lines per intent, a 7-day no-repeat check); set COMMENT_REPLIES=true after that.
    comment_replies: bool = False
    # Questions and disagreement get a model-written reply (needs LLM_API_KEY); else templates.
    # Off: a stranger's comment text should never reach a model (GROWTH_PLAN.md item #3).
    comment_llm_replies: bool = False
    comment_reply_max_per_run: int = 8
    comment_reply_max_per_day: int = 40
    # Post a script's "first_comment" once on its new reel.
    seed_first_comment: bool = True
    # Hide sure spam (links, follow-for-follow, scams); other promotion is only skipped.
    comment_hide_spam: bool = False
    # Private-reply DMs: also need instagram_manage_messages on the token and message access
    # allowed on the account. Nothing sends a DM for a keyword comment yet, so no reel, caption
    # or first comment may promise one; seeded first comments that do are blocked.
    dm_funnel_enabled: bool = False
    # --- end comments package ---

    @field_validator("instagram_access_token", "instagram_ig_user_id", "instagram_app_id", "instagram_app_secret")
    @classmethod
    def _strip_credential_whitespace(cls, value: str) -> str:
        # Tokens and IDs never contain whitespace; copied values often pick up
        # line breaks or spaces where the token wrapped on screen.
        return "".join(str(value).split())

    @field_validator("posts_per_day", "batch_render_size")
    @classmethod
    def _validate_positive(cls, value: int) -> int:
        if value <= 0:
            raise ValueError("must be positive")
        return value

    @field_validator("publication_end_hour")
    @classmethod
    def _validate_end_hour(cls, value: int, info) -> int:
        start = info.data.get("publication_start_hour", 8)
        if value <= start:
            raise ValueError("publication_end_hour must be greater than publication_start_hour")
        return value

    @property
    def tzinfo(self) -> ZoneInfo:
        return ZoneInfo(self.timezone)

    @property
    def use_turso(self) -> bool:
        return bool(self.turso_database_url and self.turso_auth_token)

    @property
    def database_backend(self) -> str:
        return "turso" if self.use_turso else "sqlite"

    @property
    def use_r2_storage(self) -> bool:
        return bool(
            self.r2_account_id
            and self.r2_access_key_id
            and self.r2_secret_access_key
            and self.r2_bucket
        )

    @property
    def r2_s3_endpoint(self) -> str:
        if self.r2_endpoint_url:
            return self.r2_endpoint_url
        return f"https://{self.r2_account_id}.r2.cloudflarestorage.com"

    @property
    def publish_ready(self) -> bool:
        return bool(
            self.instagram_access_token
            and (self.public_media_base_url or self.direct_upload)
        )

    @property
    def direct_upload(self) -> bool:
        """Reels go straight to Instagram because there is no public media URL."""

        return not self.public_media_base_url and self.instagram_upload_mode.strip().lower() == "resumable"

    @property
    def turso_replica_path(self) -> Path:
        suffix = self.database_path.suffix or ".db"
        return self.database_path.with_name(f"{self.database_path.stem}_turso_replica{suffix}")

    @property
    def database_runtime_path(self) -> Path:
        return self.turso_replica_path if self.use_turso else self.database_path

    @property
    def draft_dir(self) -> Path:
        return self.output_dir / "drafts"

    @property
    def rendered_dir(self) -> Path:
        return self.output_dir / "rendered"

    @property
    def published_dir(self) -> Path:
        return self.output_dir / "published"

    @property
    def log_dir(self) -> Path:
        return self.output_dir / "logs"

    def ensure_directories(self) -> None:
        for path in (
            self.output_dir,
            self.draft_dir,
            self.rendered_dir,
            self.published_dir,
            self.media_staging_dir,
            self.log_dir,
            self.assets_dir,
            self.assets_dir / "backgrounds",
            self.assets_dir / "music",
            self.assets_dir / "logos",
            self.assets_dir / "fonts",
        ):
            path.mkdir(parents=True, exist_ok=True)
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self.database_runtime_path.parent.mkdir(parents=True, exist_ok=True)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings."""

    settings = Settings()
    settings.ensure_directories()
    return settings
