"""Gemini text-to-speech over the public REST API (free tier).

One request voices the whole script, so the delivery flows like one take
instead of a dozen separate clips. The request is a short style note followed
by the spoken lines, one per line. Dialogue with two speakers is one
multi-speaker request.

The free tier allows a few requests per model per day and resets at midnight
Pacific time, so a 429 marks that model used up until then (kept in the state
database) and the next model in ``GEMINI_TTS_MODELS`` is tried.

Everything here is bounded in time and raises ``GeminiTTSError`` on any
failure; the caller then voices the reel with Kokoro. After a timeout or
server error, Gemini is skipped for the rest of the run, so a batch of reels
waits on a slow service only once. Nothing secret or
personal is logged: only model ids, status codes, latencies and durations. The
API key travels in a header, never in a URL.
"""

from __future__ import annotations

import base64
import io
import json
import logging
import re
import time
import wave
from dataclasses import dataclass, field
from datetime import datetime, time as clock, timedelta, timezone
from zoneinfo import ZoneInfo

import numpy as np

from app.config import Settings

LOG = logging.getLogger(__name__)

HOST = "https://generativelanguage.googleapis.com/v1beta"
SAMPLE_RATE = 24000
QUOTA_TZ = ZoneInfo("America/Los_Angeles")  # free-tier quotas reset at midnight Pacific
CONNECT_TIMEOUT = 10.0
READ_TIMEOUT = 90.0
MIN_REQUEST_SECONDS = 15.0  # don't start a request that could not finish in time
MAX_REQUESTS = 3
MAX_DIALOGUE_REQUESTS = 2
# After Gemini timed out or kept failing, later reels in the same run skip it so
# a batch never waits on a slow service more than once.
PAUSE_AFTER_TROUBLE_SECONDS = 1800.0

# Models that take the older multi-speaker request (speaker labels in the text).
_LEGACY_DIALOGUE_PREFIXES = ("gemini-2.", "gemini-3.0", "gemini-3.1")

_EXHAUSTED: dict[str, datetime] = {}  # this process's view of used-up models
_PAUSED: dict[str, float] = {}  # "until": time.monotonic() before which Gemini is not tried again


class GeminiTTSError(RuntimeError):
    """A short reason that never contains the key or the script text."""


@dataclass
class GeminiSpeech:
    samples: np.ndarray  # float32 mono at SAMPLE_RATE
    model: str
    voices: list[str]
    prompt_prefix: str = ""  # text sent ahead of the lines, which some models read aloud
    requests: int = 0
    latencies: list[float] = field(default_factory=list)

    @property
    def seconds(self) -> float:
        return self.samples.size / SAMPLE_RATE


def google_key(settings: Settings) -> bool:
    """LLM_API_KEY is meant for Google (the same test the tip writer uses to pick Google's API).

    A key for another LLM provider must never be sent to Google.
    """

    key = settings.llm_api_key
    return bool(key) and (key.startswith(("AQ.", "AIza")) or "googleapis.com" in settings.llm_base_url)


def model_chain(settings: Settings) -> list[str]:
    models: list[str] = []
    for name in settings.gemini_tts_models.split(","):
        name = name.strip()
        if name and name not in models:
            models.append(name)
    return models


def next_quota_reset(now: datetime) -> datetime:
    """The next midnight in Los Angeles, as a UTC datetime."""

    local = now.astimezone(QUOTA_TZ)
    midnight = datetime.combine(local.date() + timedelta(days=1), clock(0), tzinfo=QUOTA_TZ)
    return midnight.astimezone(timezone.utc)


# ------------------------------------------------------------------ quota --


def _quota_db(settings: Settings):
    from app.db import Database

    db = Database(settings.database_path, settings=settings)
    with db.connect() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS tts_quota (
                model TEXT PRIMARY KEY,
                exhausted_until TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
    return db


def exhausted_until(settings: Settings, model: str, now: datetime | None = None) -> datetime | None:
    """When the model's daily quota comes back, or None if it is usable now."""

    now = now or datetime.now(timezone.utc)
    until = _EXHAUSTED.get(model)
    if until is None:
        try:
            with _quota_db(settings).connect() as conn:
                row = conn.execute("SELECT exhausted_until FROM tts_quota WHERE model = ?", (model,)).fetchone()
            if row:
                until = datetime.fromisoformat(str(row[0]))
                _EXHAUSTED[model] = until
        except Exception as exc:  # the state DB is optional here
            LOG.debug("TTS quota lookup unavailable: %s", type(exc).__name__)
    if until is not None and until > now:
        return until
    return None


def mark_exhausted(settings: Settings, model: str, now: datetime | None = None) -> datetime:
    now = now or datetime.now(timezone.utc)
    until = next_quota_reset(now)
    _EXHAUSTED[model] = until
    try:
        with _quota_db(settings).connect() as conn:
            conn.execute(
                """
                INSERT INTO tts_quota(model, exhausted_until, updated_at) VALUES(?, ?, ?)
                ON CONFLICT(model) DO UPDATE SET exhausted_until=excluded.exhausted_until, updated_at=excluded.updated_at
                """,
                (model, until.isoformat(), now.isoformat()),
            )
    except Exception as exc:
        LOG.debug("TTS quota not saved: %s", type(exc).__name__)
    return until


# ---------------------------------------------------------------- request --


def _legacy_dialogue(model: str) -> bool:
    return model.startswith(_LEGACY_DIALOGUE_PREFIXES)


def voices_used(speakers: list[str] | None, voices: dict[str, str]) -> list[str]:
    """The voice of each distinct speaker (two for dialogue, else the first one).

    They come in the order of ``voices``, where the caller puts the main
    speaker first, so the engine name leads with the main voice.
    """

    names = [name for name in voices if name in (speakers or [])] or list(voices)[:1]
    used = [voices[name] for name in names]
    return used if len(used) == 2 else used[:1]


def build_request(
    model: str,
    lines: list[str],
    speakers: list[str] | None,
    voices: dict[str, str],
    style: str,
) -> tuple[dict, str]:
    """The request body and the text sent ahead of the lines.

    ``speakers`` gives each line's speaker name; with two distinct speakers
    this is a multi-speaker request, otherwise a single voice reads every line
    with the style note first (the measured format that sounds most like a
    creator).
    """

    names = list(dict.fromkeys(speakers or []))
    if len(names) == 2:
        configs = [
            {"speaker": name, "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voices[name]}}} for name in names
        ]
        speech_config = {"multiSpeakerVoiceConfig": {"speakerVoiceConfigs": configs}}
        if _legacy_dialogue(model):
            prefix = f"TTS the following conversation between {names[0]} and {names[1]}:"
            text = prefix + "\n" + "\n".join(f"{speaker}: {line}" for speaker, line in zip(speakers or [], lines))
            parts = [{"text": text}]
        else:  # newer models: one text part per line, tagged with its speaker
            prefix = ""
            parts = [{"text": line, "speech_metadata": {"speaker": speaker}} for speaker, line in zip(speakers or [], lines)]
        body = {
            "contents": [{"role": "user", "parts": parts}],
            "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": speech_config},
        }
        return body, prefix
    voice = voices_used(speakers, voices)[0]
    prefix = style.strip()
    text = (prefix + "\n\n" if prefix else "") + "\n".join(lines)
    body = {
        "contents": [{"parts": [{"text": text}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}},
        },
    }
    return body, prefix


def _resample(samples: np.ndarray, rate: int, target: int) -> np.ndarray:
    if rate == target or samples.size == 0:
        return samples.astype(np.float32)
    count = int(round(samples.size * target / rate))
    positions = np.linspace(0, samples.size - 1, count)
    return np.interp(positions, np.arange(samples.size), samples).astype(np.float32)


def decode_audio(data: bytes, mime_type: str = "") -> np.ndarray:
    """Gemini audio bytes -> float32 mono at 24 kHz.

    Newer models send a complete WAV file (with a trailing provenance chunk the
    wave module skips); older ones send raw 16-bit PCM with the rate in the
    MIME type.
    """

    if data[:4] == b"RIFF":
        with wave.open(io.BytesIO(data), "rb") as handle:
            if handle.getsampwidth() != 2:
                raise GeminiTTSError("unsupported sample width")
            rate = handle.getframerate()
            channels = handle.getnchannels()
            pcm = np.frombuffer(handle.readframes(handle.getnframes()), dtype="<i2")
    else:
        found = re.search(r"rate=(\d+)", mime_type or "")
        rate = int(found.group(1)) if found else SAMPLE_RATE
        channels = 1
        pcm = np.frombuffer(data[: len(data) // 2 * 2], dtype="<i2")
    samples = pcm.astype(np.float32) / 32768.0
    if channels > 1:
        samples = samples[: samples.size // channels * channels].reshape(-1, channels).mean(axis=1)
    return _resample(samples, rate, SAMPLE_RATE)


def _audio_from_response(payload: dict) -> np.ndarray:
    pieces = []
    for candidate in payload.get("candidates") or []:
        for part in (candidate.get("content") or {}).get("parts") or []:
            inline = part.get("inlineData") or part.get("inline_data") or {}
            if inline.get("data"):
                mime = inline.get("mimeType") or inline.get("mime_type") or ""
                pieces.append(decode_audio(base64.b64decode(inline["data"]), mime))
        if pieces:
            break
    if not pieces:
        raise GeminiTTSError("response had no audio")
    samples = np.concatenate(pieces)
    if samples.size < SAMPLE_RATE or float(np.max(np.abs(samples))) < 0.01:
        raise GeminiTTSError("response audio was empty")
    return samples


def _post(model: str, body: dict, api_key: str, read_timeout: float, deadline: float) -> tuple[int, dict | None]:
    """POST one request; returns (status, JSON payload for 200)."""

    import requests

    url = f"{HOST}/models/{model}:generateContent"
    headers = {"x-goog-api-key": api_key, "Content-Type": "application/json"}
    with requests.post(url, data=json.dumps(body), headers=headers, timeout=(CONNECT_TIMEOUT, read_timeout), stream=True) as response:
        if response.status_code != 200:
            return response.status_code, None
        chunks = []
        for chunk in response.iter_content(chunk_size=65536):
            chunks.append(chunk)
            if time.monotonic() > deadline:
                raise TimeoutError("response did not finish in time")
        try:
            return 200, json.loads(b"".join(chunks))
        except ValueError:
            raise GeminiTTSError("response was not JSON") from None


def synthesize(
    lines: list[str],
    settings: Settings,
    voices: dict[str, str],
    speakers: list[str] | None = None,
    deadline: float | None = None,
) -> GeminiSpeech:
    """Voice ``lines`` in one Gemini request, walking the model chain.

    ``voices`` maps speaker name -> Gemini voice. ``deadline`` is a
    ``time.monotonic()`` value no request may run past.
    """

    import requests

    if not google_key(settings):
        raise GeminiTTSError("no Google API key")
    if not lines:
        raise GeminiTTSError("nothing to say")
    if time.monotonic() < _PAUSED.get("until", 0.0):
        raise GeminiTTSError("skipped after an earlier timeout or server error in this run")
    deadline = deadline if deadline is not None else time.monotonic() + READ_TIMEOUT + CONNECT_TIMEOUT
    dialogue = len(set(speakers or [])) == 2
    budget = MAX_DIALOGUE_REQUESTS if dialogue else MAX_REQUESTS
    requests_made = 0
    retried = False
    trouble = False  # a timeout, network error or server error happened
    latencies: list[float] = []
    queue = model_chain(settings)
    index = 0
    while index < len(queue):
        model = queue[index]
        if exhausted_until(settings, model) is not None:
            LOG.info("Gemini TTS %s: daily quota used up, skipping", model)
            index += 1
            continue
        remaining = deadline - time.monotonic()
        if requests_made >= budget or remaining < MIN_REQUEST_SECONDS:
            break
        body, prefix = build_request(model, lines, speakers, voices, settings.gemini_tts_style)
        requests_made += 1
        started = time.monotonic()
        status: int | str
        try:
            status, payload = _post(model, body, settings.llm_api_key, min(READ_TIMEOUT, remaining), deadline)
        except (requests.Timeout, TimeoutError):
            status, payload = "timeout", None
        except requests.RequestException as exc:
            status, payload = type(exc).__name__, None
        latency = time.monotonic() - started
        latencies.append(latency)
        LOG.info("Gemini TTS %s: %s in %.1fs", model, status, latency)
        if status == 200 and payload is not None:
            try:
                samples = _audio_from_response(payload)
            except GeminiTTSError as exc:
                LOG.info("Gemini TTS %s: %s", model, exc)
                index += 1
                continue
            LOG.info("Gemini TTS %s: %.1fs of audio", model, samples.size / SAMPLE_RATE)
            return GeminiSpeech(samples, model, voices_used(speakers, voices), prefix, requests_made, latencies)
        if status == 429:
            mark_exhausted(settings, model)
            index += 1
            continue
        if status in (401, 403):
            raise GeminiTTSError(f"request refused ({status})")
        retryable = status in ("timeout", "ConnectionError", "ChunkedEncodingError") or (isinstance(status, int) and status >= 500)
        trouble = trouble or retryable or not isinstance(status, int)
        if retryable and not retried:
            retried = True
            continue  # one retry on the same model
        index += 1  # 400/404 (model or format not supported) or a second failure: next model
    if trouble:
        _PAUSED["until"] = time.monotonic() + PAUSE_AFTER_TROUBLE_SECONDS
    raise GeminiTTSError(f"no Gemini voice after {requests_made} request(s)")
