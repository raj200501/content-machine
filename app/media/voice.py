"""Natural voiceover with word timings.

Gemini TTS (free tier) voices the whole script in one take when an API key and
the local speech aligner are available. The aligner finds every caption word
on that take and ``pacing`` re-times it into the reel's rhythm. Any Gemini or
alignment problem falls back to Kokoro within a bounded time, so voicing never
blocks posting.

Kokoro-82M (Apache-2.0, runs locally on CPU through ONNX) is used when its model
files are present; it sounds far more natural than Piper. Each script line is
voiced separately so scene cuts land exactly on line boundaries, and word start
and end times are estimated inside each line from phoneme counts, which is
accurate enough for word-by-word captions.

If Kokoro is missing, the older engine chain in ``audio_tts`` is used and word
timings fall back to character weights.

A reel can also be voice-free (metadata ``voice_mode: "none"``): no speech,
each line stays on screen for its reading time, and music carries the sound.
"""

from __future__ import annotations

import logging
import re
import time
import wave
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import numpy as np

from app.config import Settings
from app.media.spoken import spoken_text
from app.utils import ensure_directory

LOG = logging.getLogger(__name__)
# The phonemizer warns on harmless word-count mismatches for every line.
logging.getLogger("phonemizer").setLevel(logging.ERROR)

SAMPLE_RATE = 24000
SILENCE_THRESHOLD = 0.012
LEAD_IN_SECONDS = 0.04

# Gemini: the whole attempt (requests + alignment) must finish in this time.
GEMINI_BUDGET_SECONDS = 150.0
ALIGN_RESERVE_SECONDS = 30.0  # kept back from the requests for alignment and re-timing
# Per-line speaking speed by a scene's dramatic role (Kokoro).
ROLE_SPEED = {"hook": 1.10, "context": 1.05, "pre_reveal": 1.00, "reveal": 0.98, "close": 1.05}
SPEED_RANGE = (0.85, 1.25)
# Voice-free reels: how long each line stays up (reading time).
VOICE_FREE_MIN_LINE = 1.3
VOICE_FREE_BASE = 0.35
VOICE_FREE_WPS = 3.2
# Dialogue: who speaks with which voice unless the script's metadata says otherwise.
NARRATOR = "narrator"
GEMINI_SPEAKER_VOICES = {"interviewer": "Kore", "recruiter": "Kore", "candidate": "Puck", "friend": "Puck", "mascot": "Leda"}
_KOKORO_ID = re.compile(r"^[a-z]{2}_[a-z]+$")


@dataclass(slots=True)
class TimedWord:
    text: str
    start: float
    end: float


@dataclass(slots=True)
class TimedLine:
    text: str
    start: float  # when this line's slot begins (seconds from reel start)
    end: float  # when the next line's slot begins (includes the pause)
    speech_end: float  # when the voice stops speaking this line
    words: list[TimedWord] = field(default_factory=list)


@dataclass(slots=True)
class TimedVoiceover:
    path: Path
    duration: float
    engine: str  # what actually ran, e.g. "gemini:gemini-3.8-flash-tts:Laomedeia", "kokoro:af_heart", "none"
    lines: list[TimedLine]
    stats: dict = field(default_factory=dict)  # numbers only (alignment and timing), safe to log and store


def kokoro_paths(settings: Settings) -> tuple[Path, Path]:
    voices_dir = settings.assets_dir / "voices"
    model = Path(settings.kokoro_model_path) if settings.kokoro_model_path else voices_dir / "kokoro-v1.0.onnx"
    voices = Path(settings.kokoro_voices_path) if settings.kokoro_voices_path else voices_dir / "voices-v1.0.bin"
    return model.expanduser(), voices.expanduser()


def kokoro_available(settings: Settings) -> bool:
    model, voices = kokoro_paths(settings)
    if not (model.exists() and voices.exists()):
        return False
    try:
        import kokoro_onnx  # noqa: F401
    except Exception:
        return False
    return True


@lru_cache(maxsize=1)
def _load_kokoro(model_path: str, voices_path: str):
    from kokoro_onnx import Kokoro

    return Kokoro(model_path, voices_path)


_CURRENCY_WORDS = {"$": "dollars", "£": "pounds", "€": "euros"}
_UNIT_WORDS = {"/hr": " an hour", "/mo": " a month", "/yr": " a year"}
_MONEY_RANGE = re.compile(
    r"([$£€])(\d[\d,]*(?:\.\d+)?)([kK])?\s*(?:–|-|to)\s*[$£€]?(\d[\d,]*(?:\.\d+)?)([kK])?(/hr|/mo|/yr)?"
)
_MONEY_SINGLE = re.compile(r"([$£€])(\d[\d,]*(?:\.\d+)?)([kK])?(/hr|/mo|/yr)?")


def _amount(value: str) -> str:
    whole, _, cents = value.partition(".")
    return whole if not cents or int(cents) == 0 else f"{whole} dollars and {int(cents)} cents"


def _say_money(text: str) -> str:
    """'$47–$58/hr' -> '47 to 58 dollars an hour' (TTS reads '$47' as 'dollar 47')."""

    def ranged(match: re.Match) -> str:
        thousand = " thousand" if (match.group(3) or match.group(5)) else ""
        unit = _UNIT_WORDS.get(match.group(6) or "", "")
        return f"{match.group(2)} to {match.group(4)}{thousand} {_CURRENCY_WORDS[match.group(1)]}{unit}"

    def single(match: re.Match) -> str:
        thousand = " thousand" if match.group(3) else ""
        unit = _UNIT_WORDS.get(match.group(4) or "", "")
        amount = match.group(2)
        if "." in amount and not thousand and match.group(1) == "$":
            return f"{_amount(amount)}{unit}"
        return f"{amount}{thousand} {_CURRENCY_WORDS[match.group(1)]}{unit}"

    return _MONEY_SINGLE.sub(single, _MONEY_RANGE.sub(ranged, text))


def _spoken_form(text: str) -> str:
    """Small fixes so the voice reads screen text naturally (shared lexicon, Kokoro spelling)."""

    return spoken_text(text, "kokoro")


def _trim(samples: np.ndarray) -> np.ndarray:
    loud = np.flatnonzero(np.abs(samples) > SILENCE_THRESHOLD)
    if loud.size == 0:
        return samples
    start = max(int(loud[0]) - int(LEAD_IN_SECONDS * SAMPLE_RATE), 0)
    end = min(int(loud[-1]) + int(0.06 * SAMPLE_RATE), samples.size)
    return samples[start:end]


def _word_weights(words: list[str], phonemize) -> list[float]:
    weights: list[float] = []
    for word in words:
        bare = re.sub(r"[^\w'$%-]", "", word)
        count = 0
        if phonemize is not None and bare:
            try:
                count = len(re.sub(r"\s", "", phonemize(bare)))
            except Exception:
                count = 0
        if count == 0:
            count = max(len(bare), 1)
        weight = float(count) + 1.5  # every word has some onset cost
        if re.search(r"[,;:]$", word):
            weight += 3.0  # the voice pauses briefly at clause marks
        elif re.search(r"[.!?]$", word):
            weight += 4.0
        weights.append(weight)
    return weights


def _time_words(text: str, start: float, speech_seconds: float, phonemize) -> list[TimedWord]:
    words = text.split()
    if not words:
        return []
    weights = _word_weights(words, phonemize)
    total = sum(weights) or 1.0
    cursor = start
    timed: list[TimedWord] = []
    for word, weight in zip(words, weights):
        span = speech_seconds * (weight / total)
        timed.append(TimedWord(word, cursor, cursor + span))
        cursor += span
    return timed


def _write_wav(path: Path, samples: np.ndarray) -> None:
    clipped = np.clip(samples, -1.0, 1.0)
    pcm = (clipped * 32767.0).astype("<i2")
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(SAMPLE_RATE)
        handle.writeframes(pcm.tobytes())


def _read_wav(path: Path) -> np.ndarray:
    with wave.open(str(path), "rb") as handle:
        rate = handle.getframerate()
        channels = handle.getnchannels()
        data = np.frombuffer(handle.readframes(handle.getnframes()), dtype="<i2").astype(np.float32) / 32767.0
    if channels > 1:
        data = data.reshape(-1, channels).mean(axis=1)
    if rate != SAMPLE_RATE and data.size:
        positions = np.linspace(0, data.size - 1, int(data.size * SAMPLE_RATE / rate))
        data = np.interp(positions, np.arange(data.size), data).astype(np.float32)
    return data


def _pause_after(index: int, total: int, settings: Settings) -> float:
    if index == 0:
        return settings.voice_pause_after_hook
    if index == total - 1:
        return 0.55  # let the last line land before the loop
    return settings.voice_pause_between_lines


def _assemble(
    clips: list[np.ndarray],
    texts: list[str],
    output_path: Path,
    engine: str,
    settings: Settings,
    phonemize,
    pauses: list[float] | None = None,
) -> TimedVoiceover:
    pieces: list[np.ndarray] = []
    lines: list[TimedLine] = []
    cursor = 0.0
    for index, (clip, text) in enumerate(zip(clips, texts)):
        speech = clip.size / SAMPLE_RATE
        pause = pauses[index] if pauses is not None else _pause_after(index, len(clips), settings)
        words = _time_words(text, cursor + LEAD_IN_SECONDS, max(speech - LEAD_IN_SECONDS - 0.04, 0.2), phonemize)
        lines.append(TimedLine(text=text, start=cursor, end=cursor + speech + pause, speech_end=cursor + speech, words=words))
        pieces.append(clip)
        pieces.append(np.zeros(int(pause * SAMPLE_RATE), dtype=np.float32))
        cursor += speech + pause
    audio = np.concatenate(pieces) if pieces else np.zeros(SAMPLE_RATE, dtype=np.float32)
    peak = float(np.max(np.abs(audio))) if audio.size else 0.0
    if peak > 0:
        audio = audio * (0.89 / peak)
    _write_wav(output_path, audio)
    return TimedVoiceover(path=output_path, duration=audio.size / SAMPLE_RATE, engine=engine, lines=lines)


# --------------------------------------------------------- voice choices --


def parse_voice_arm(voice: str | None) -> tuple[str, str]:
    """'gemini:Puck' -> ('gemini', 'Puck'); a bare Kokoro id like 'af_heart' -> ('kokoro', 'af_heart').

    A bare Gemini voice is capitalized ('Puck'). Anything else, such as an engine
    recorded after a fallback ('piper', 'none'), is no voice choice: ('', '').
    """

    value = str(voice or "").strip()
    if not value:
        return "", ""
    engine, _, name = value.partition(":")
    if name:
        return engine.strip().lower(), name.strip()
    if _KOKORO_ID.match(value):
        return "kokoro", value
    return ("gemini", value) if value[0].isupper() else ("", "")


def voice_arm(engine: str) -> str:
    """The experiment arm a voiceover belongs to: 'gemini:Puck', 'kokoro:af_heart', or the engine itself.

    Engine strings list the main speaker's voice first, so a dialogue reel is
    credited to the voice that read the narrator's lines.
    """

    parts = str(engine or "").split(":")
    if parts[0] == "gemini" and len(parts) >= 3:
        return f"gemini:{parts[2].split('+')[0]}"
    if parts[0] == "kokoro" and len(parts) >= 2:
        return f"kokoro:{parts[1].split('+')[0]}"
    return str(engine or "")


def record_voice_arm(db, script_id: int, variant: dict | None) -> None:
    """Store the voice that actually ran (the render's variant) in the script's variant.

    The experiments score the script's stored variant, so a reel that fell back
    to Kokoro must not stay filed under the Gemini arm it was planned with. The
    script is re-read first so other keys written since planning are kept.
    Never raises: this bookkeeping must not fail a finished render.
    """

    arm = variant.get("voice") if isinstance(variant, dict) else None
    if not arm:
        return
    try:
        from app.utils import iso_now, json_dumps, json_loads

        meta = json_loads((db.script_by_id(script_id) or {}).get("metadata_json"), default={}) or {}
        planned = meta.get("variant")
        if not isinstance(planned, dict) or "voice" not in planned or planned["voice"] == arm:
            return
        with db.connect() as conn:
            conn.execute(
                "UPDATE scripts SET metadata_json = ?, updated_at = ? WHERE id = ?",
                (json_dumps({**meta, "variant": {**planned, "voice": arm}}), iso_now(), script_id),
            )
    except Exception as exc:
        LOG.warning("Voice arm not recorded for script %s (%s)", script_id, type(exc).__name__)


def _scene(scenes: list[dict], index: int) -> dict:
    return scenes[index] if index < len(scenes) else {}


def _speakers(count: int, scenes: list[dict]) -> list[str]:
    """Each line's speaker id, folded to at most two distinct speakers."""

    ids = [str(_scene(scenes, index).get("speaker") or NARRATOR).strip().lower() or NARRATOR for index in range(count)]
    distinct = list(dict.fromkeys(ids))
    if len(distinct) > 2:
        main = _main_speaker(distinct)
        other = next(speaker for speaker in distinct if speaker != main)
        ids = [speaker if speaker in (main, other) else main for speaker in ids]
    return ids


def _main_speaker(ids: list[str]) -> str:
    """Who reads with the main voice (the experiment arm): the narrator or host, else the first speaker."""

    for speaker in (NARRATOR, "host"):
        if speaker in ids:
            return speaker
    return ids[0] if ids else NARRATOR


def _main_first(ids: list[str]) -> list[str]:
    """The distinct speakers, main speaker first, so no one else can take the main voice."""

    main = _main_speaker(ids)
    return sorted(dict.fromkeys(ids), key=lambda speaker: speaker != main)


def _gemini_voices(ids: list[str], main_voice: str, voices: dict) -> dict[str, str]:
    main = _main_speaker(ids)
    chosen: dict[str, str] = {}
    for speaker in _main_first(ids):
        wanted = str(voices.get(speaker) or "").strip()
        if not wanted or _KOKORO_ID.match(wanted):
            if speaker in (NARRATOR, "host"):
                wanted = main_voice
            else:
                wanted = GEMINI_SPEAKER_VOICES.get(speaker, main_voice if speaker == main else "Puck")
        if wanted in chosen.values():  # two speakers must sound different
            wanted = "Kore" if "Kore" not in chosen.values() else "Puck"
        chosen[speaker] = wanted
    return chosen


def _kokoro_voices(ids: list[str], main_voice: str, voices: dict, available: set[str]) -> dict[str, str]:
    main = _main_speaker(ids)
    chosen: dict[str, str] = {}
    for speaker in _main_first(ids):
        wanted = str(voices.get(speaker) or "").strip()
        if wanted not in available:
            if speaker == main:
                wanted = main_voice
            else:  # a clearly different voice for the second speaker
                wanted = "am_puck" if main_voice[:1] in {"a", "b"} and main_voice[1:2] == "f" else "af_heart"
        if wanted in chosen.values():
            wanted = "am_puck" if wanted != "am_puck" else "af_heart"
        chosen[speaker] = wanted if wanted in available else main_voice
    return chosen


def _line_speed(scene: dict, base: float) -> float:
    """A scene's explicit speed, else its role's speed, times the configured speed."""

    factor = None
    if scene.get("speed") is not None:
        try:
            factor = float(scene["speed"])
        except (TypeError, ValueError):
            factor = None
    if factor is None and scene.get("role") in ROLE_SPEED:
        factor = ROLE_SPEED[scene["role"]]
    if factor is None or factor <= 0:
        return base
    return min(max(factor * base, SPEED_RANGE[0]), SPEED_RANGE[1])


def _kokoro_pauses(scenes: list[dict], count: int, settings: Settings) -> list[float]:
    pauses = []
    for index in range(count):
        value = _scene(scenes, index).get("pause_after")
        try:
            pauses.append(min(max(float(value), 0.0), 1.5) if value is not None else _pause_after(index, count, settings))
        except (TypeError, ValueError):
            pauses.append(_pause_after(index, count, settings))
    return pauses


def _reason(exc: Exception) -> str:
    """A failure reason that is safe for public logs (our own messages carry no script text)."""

    from app.media.align import AlignmentError
    from app.media.tts_gemini import GeminiTTSError

    if isinstance(exc, (AlignmentError, GeminiTTSError)):
        return str(exc)[:160]
    return type(exc).__name__


# ----------------------------------------------------------------- engines --


def gemini_ready(settings: Settings) -> bool:
    """Gemini can run: enabled, a Google key is set and the speech aligner is installed."""

    from app.media.tts_gemini import google_key

    if not (settings.gemini_tts_enabled and google_key(settings)):
        return False
    from app.media.align import aligner_available

    return aligner_available(settings)


def _gemini_voiceover(
    texts: list[str],
    output_path: Path,
    settings: Settings,
    scenes: list[dict],
    main_voice: str,
    voices: dict,
) -> TimedVoiceover:
    from app.media import align, pacing, tts_gemini

    if not align.aligner_available(settings):  # a take that can't be timed would waste a daily request
        raise align.AlignmentError("speech model is not downloaded")
    started = time.monotonic()
    deadline = started + GEMINI_BUDGET_SECONDS
    ids = _speakers(len(texts), scenes)
    chosen = _gemini_voices(ids, main_voice, voices)
    names = {speaker: speaker.title() for speaker in chosen}
    speaker_names = [names[speaker] for speaker in ids] if len(chosen) == 2 else None
    voice_by_name = {names[speaker]: voice for speaker, voice in chosen.items()}
    spoken = [spoken_text(text, "gemini") for text in texts]
    speech = tts_gemini.synthesize(spoken, settings, voice_by_name, speaker_names, deadline=deadline - ALIGN_RESERVE_SECONDS)
    tts_seconds = time.monotonic() - started

    aligned_at = time.monotonic()
    recognized = align.transcribe(speech.samples, tts_gemini.SAMPLE_RATE, settings, deadline=deadline)
    alignment = align.align_lines(texts, recognized, prefix=speech.prompt_prefix, audio_seconds=speech.seconds)
    align_seconds = time.monotonic() - aligned_at

    counts = [len(line.split()) for line in spoken]
    retimed = pacing.retime(
        speech.samples, alignment, pacing.line_gaps(scenes, len(texts)), counts, settings.voice_target_wpm, settings.ffmpeg_binary
    )
    if time.monotonic() > deadline:
        raise align.AlignmentError("voicing ran out of time")
    audio = retimed.samples
    peak = float(np.max(np.abs(audio))) if audio.size else 0.0
    if peak > 0:
        audio = audio * (0.89 / peak)
    _write_wav(output_path, audio)
    lines = [
        TimedLine(text, start, end, speech_end, [TimedWord(word, w0, w1) for word, (w0, w1) in zip(text.split(), words)])
        for text, (start, end, speech_end, words) in zip(texts, retimed.lines)
    ]
    duration = audio.size / SAMPLE_RATE
    stats = {
        "model": speech.model,
        "requests": speech.requests,
        "tts_seconds": round(tts_seconds, 1),
        "align_seconds": round(align_seconds, 1),
        "take_seconds": round(speech.seconds, 1),
        "matched": round(alignment.matched, 3),
        "lines": len(lines),
        "speech_seconds": round(retimed.speech_seconds, 2),
        "wpm_before": round(retimed.wpm_before, 1),
        "stretch": round(retimed.stretch, 3),
        "duration": round(duration, 2),
        "end_db": round(retimed.end_db, 1),
    }
    LOG.info(
        "Gemini voice: %s, %d lines, %.0f%% of words heard, %.1fs take -> %.1fs voiceover (x%.2f), tts %.1fs, align %.1fs,"
        " take ends %+.0f dB from quiet",
        speech.model, len(lines), alignment.matched * 100, speech.seconds, duration, retimed.stretch, tts_seconds, align_seconds,
        retimed.end_db,
    )
    engine = f"gemini:{speech.model}:{'+'.join(speech.voices)}"
    return TimedVoiceover(path=output_path, duration=duration, engine=engine, lines=lines, stats=stats)


VOICE_FREE_HOLD = (0.8, 6.0)  # bounds for a scene's own "hold" (seconds)


def _voice_free(texts: list[str], output_path: Path, scenes: list[dict] | None = None) -> TimedVoiceover:
    """No speech: each line stays on screen for its reading time; the audio is silence.
    A scene's ``hold`` (seconds) replaces the reading time, for a card that shows more
    than its line's text."""

    lines: list[TimedLine] = []
    cursor = 0.0
    for index, text in enumerate(texts):
        length = max(VOICE_FREE_MIN_LINE, VOICE_FREE_BASE + len(text.split()) / VOICE_FREE_WPS)
        hold = _scene(scenes or [], index).get("hold")
        if isinstance(hold, (int, float)) and not isinstance(hold, bool):
            length = min(max(float(hold), VOICE_FREE_HOLD[0]), VOICE_FREE_HOLD[1])
        words = _time_words(text, cursor + 0.1, max(length - 0.35, 0.2), None)
        lines.append(TimedLine(text=text, start=cursor, end=cursor + length, speech_end=cursor + length, words=words))
        cursor += length
    duration = max(cursor, 1.0)
    _write_wav(output_path, np.zeros(int(round(duration * SAMPLE_RATE)), dtype=np.float32))
    return TimedVoiceover(path=output_path, duration=duration, engine="none", lines=lines)


def synthesize_timed_lines(
    lines: list[str],
    output_dir: Path,
    stem: str,
    settings: Settings,
    *,
    scenes: list[dict] | None = None,
    voice: str | None = None,
    voices: dict | None = None,
    voice_mode: str | None = None,
) -> TimedVoiceover:
    """Voice each line and return the joined voiceover with line and word timings.

    ``scenes`` (one per line) may set ``role``, ``speed``, ``pause_after`` and
    ``speaker``; ``voice`` is an experiment arm such as "gemini:Puck" or
    "kokoro:af_heart"; ``voices`` maps dialogue speakers to voices;
    ``voice_mode="none"`` makes a voice-free reel. Without them the result is
    exactly what it was before these options existed (apart from Gemini, which
    ``tts_engine="auto"`` uses when it is ready).
    """

    ensure_directory(output_dir)
    output_path = output_dir / f"{stem}.wav"
    texts = [line.strip() for line in lines if line.strip()]
    scenes = [scene if isinstance(scene, dict) else {} for scene in (scenes or [])]
    voices = voices if isinstance(voices, dict) else {}

    if str(voice_mode or "").strip().lower() == "none":
        return _voice_free(texts, output_path, scenes)

    if settings.tts_engine == "silent":
        from app.media.audio_tts import _silent_fallback

        clips = []
        for index, text in enumerate(texts):
            raw = output_dir / f"{stem}_silent_{index:02d}.wav"
            _silent_fallback(text, raw, settings, min_seconds=1.6)
            clips.append(_read_wav(raw))
            raw.unlink(missing_ok=True)
        return _assemble(clips, texts, output_path, "silent", settings, None)

    arm_engine, arm_voice = parse_voice_arm(voice)
    # GEMINI_TTS_ENABLED=false turns Gemini off everywhere; "gemini" tries it even
    # before the aligner is known to be ready (and still falls back).
    use_gemini = bool(texts) and settings.gemini_tts_enabled and (
        settings.tts_engine == "gemini"
        or (settings.tts_engine == "auto" and arm_engine != "kokoro" and gemini_ready(settings))
    )
    if use_gemini:
        main_voice = arm_voice if arm_engine == "gemini" and arm_voice else settings.gemini_tts_voice
        try:
            return _gemini_voiceover(texts, output_path, settings, scenes, main_voice, voices)
        except Exception as exc:
            LOG.warning("Gemini voice unavailable (%s); using Kokoro", _reason(exc))

    if settings.tts_engine in {"auto", "kokoro", "gemini"} and kokoro_available(settings):
        model, voices_path = kokoro_paths(settings)
        try:
            kokoro = _load_kokoro(str(model), str(voices_path))
            try:
                available = set(kokoro.get_voices())
            except Exception:
                available = {settings.kokoro_voice}
            main_voice = arm_voice if arm_engine == "kokoro" and arm_voice in available else settings.kokoro_voice
            ids = _speakers(len(texts), scenes)
            chosen = _kokoro_voices(ids, main_voice, voices, available)
            clips = []
            for index, text in enumerate(texts):
                samples, rate = kokoro.create(
                    _spoken_form(text),
                    voice=chosen[ids[index]],
                    speed=_line_speed(_scene(scenes, index), settings.kokoro_speed),
                    lang="en-us",
                )
                if rate != SAMPLE_RATE:
                    raise RuntimeError(f"unexpected Kokoro sample rate {rate}")
                clips.append(_trim(np.asarray(samples, dtype=np.float32)))
            tokenizer = getattr(kokoro, "tokenizer", None)
            phonemize = (lambda word: tokenizer.phonemize(word, "en-us")) if tokenizer is not None else None
            engine = "kokoro:" + "+".join(dict.fromkeys(chosen.values()))  # main speaker's voice first
            pauses = _kokoro_pauses(scenes, len(texts), settings) if scenes else None
            return _assemble(clips, texts, output_path, engine, settings, phonemize, pauses)
        except Exception as exc:  # pragma: no cover - depends on model files.
            LOG.warning("Kokoro synthesis failed, falling back: %s", type(exc).__name__)
            if settings.tts_engine == "kokoro":
                raise

    # Fallback: the older local engine chain, one line at a time.
    from app.media.audio_tts import ENGINES

    clips = []
    engine_used = ""
    for index, text in enumerate(texts):
        raw = output_dir / f"{stem}_fallback_{index:02d}.wav"
        for name, engine in ENGINES:
            if engine_used == "silent" and name != "silent":
                continue
            try:
                ok = engine(text, raw, settings, min_seconds=1.6) if name == "silent" else engine(text, raw, settings)
            except Exception as exc:
                LOG.warning("TTS engine %s failed: %s", name, type(exc).__name__)
                ok = False
            if ok:
                engine_used = engine_used or name
                break
        else:
            raise RuntimeError("no TTS engine available")
        data = _read_wav(raw)
        raw.unlink(missing_ok=True)
        clips.append(_trim(data) if engine_used != "silent" else data)
    return _assemble(clips, texts, output_path, engine_used, settings, None)
