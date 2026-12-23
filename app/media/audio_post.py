"""Polish the voice track before the final mix.

A light chain that makes a synthetic voice sit forward on phone speakers:
rumble cut, gentle compression, a little presence, and a de-esser so the
presence boost doesn't make "s" sounds sharp. The final mix (reel_renderer
``mix_audio``) still sets the loudness: about -14 LUFS with true peak at or
under -1.5 dB (``final_loudnorm`` aims 0.5 dB lower because the AAC encode
after it overshoots a little).

Every filter is checked against the local ffmpeg first. If one is missing or
the run fails (or VOICE_POLISH=false), the original voice file is used and the
mix is exactly what it was before. The chain has no look-ahead, so word
timings are unchanged.
"""

from __future__ import annotations

import logging
import re
import subprocess
from functools import lru_cache
from pathlib import Path

from app.config import Settings

LOG = logging.getLogger(__name__)

HIGHPASS = "highpass=f=80"
COMPRESSOR = "acompressor=threshold=-18dB:ratio=3:attack=5:release=80:makeup=1.6"
PRESENCE = "equalizer=f=3500:t=q:w=1:g=2.5"
DEESSER = "deesser=i=0.4:m=0.5:f=0.5"
DEESS_FALLBACK = "highshelf=f=6500:g=-2"  # gentle top cut where ffmpeg has no deesser
LOUDNORM = "loudnorm=I=-14:TP=-2.0:LRA=11"
LEGACY_LOUDNORM = "loudnorm=I=-14:TP=-1.5:LRA=11"  # VOICE_POLISH=false: the mix exactly as before
# loudnorm only runs at 192 kHz and the AAC encoder keeps at most 96 kHz, twice the 48 kHz
# Instagram's Reels spec allows. loudnorm also stamps its last frame wrong (a jump about 2.9 s
# before the end), so the samples are renumbered before they are resampled.
AFTER_LOUDNORM = "asetpts=N/SR/TB,aresample=48000"
# The mix encode: AAC-LC, 48 kHz stereo, 128 kbps (the spec's figures).
MIX_AUDIO_CODEC = ("-c:a", "aac", "-b:a", "128k", "-ar", "48000", "-ac", "2")


def final_loudnorm(settings: Settings) -> str:
    """Loudness filter for the final mix: -14 LUFS, true peak <= -1.5 dB after the AAC encode."""

    return LOUDNORM if settings.voice_polish else LEGACY_LOUDNORM


@lru_cache(maxsize=4)
def ffmpeg_filters(binary: str) -> frozenset[str]:
    """Names of the audio/video filters this ffmpeg build has."""

    try:
        result = subprocess.run([binary, "-hide_banner", "-filters"], capture_output=True, text=True, timeout=20)
    except Exception:
        return frozenset()
    names = set()
    for line in result.stdout.splitlines():
        parts = line.split()
        if len(parts) >= 3 and re.fullmatch(r"[TSC.|]{2,3}", parts[0]):
            names.add(parts[1])
    return frozenset(names)


def voice_chain(filters: frozenset[str]) -> str | None:
    """The filter chain for this ffmpeg, or None if a core filter is missing."""

    if not {"highpass", "acompressor", "equalizer"} <= filters:
        return None
    if "deesser" in filters:
        tail = DEESSER
    elif "highshelf" in filters:
        tail = DEESS_FALLBACK
    else:
        return None
    return ",".join([HIGHPASS, COMPRESSOR, PRESENCE, tail])


def polish_voice(settings: Settings, voice, work_dir: Path) -> Path:
    """Return the polished voice WAV, or the original path if polishing isn't possible."""

    original = Path(voice.path)
    if not settings.voice_polish or getattr(voice, "engine", "") in {"none", "silent"}:
        return original
    chain = voice_chain(ffmpeg_filters(settings.ffmpeg_binary))
    if chain is None:
        LOG.info("Voice polish skipped: ffmpeg lacks a filter")
        return original
    polished = Path(work_dir) / "voice_polished.wav"
    command = [
        settings.ffmpeg_binary, "-y", "-hide_banner", "-loglevel", "error",
        "-i", str(original), "-af", chain, "-c:a", "pcm_f32le", str(polished),
    ]
    try:
        subprocess.run(command, capture_output=True, timeout=120, check=True)
    except Exception as exc:
        LOG.warning("Voice polish skipped (%s)", type(exc).__name__)
        return original
    return polished
