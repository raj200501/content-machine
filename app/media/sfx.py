"""Generated sound effects (no samples, nothing to license).

Small, quiet effects make edited video feel produced rather than a slideshow:
a whoosh on every cut, a soft pop when something is highlighted, and light key
clicks while text is typed.

Voice v2 adds the semantic sounds scenes can ask for by name (see
``SOUND_NAMES``): a cash-register ka-ching on a big number, a buzzer on a wrong
answer, a ding on the right one, a record scratch, a riser before a reveal.
Each is synthesized once with a fixed seed and cached, sits about 6 dB under
the voice after the mix's effects level, and an unknown name is silence.
"""

from __future__ import annotations

import math
import wave
import zlib
from functools import lru_cache
from pathlib import Path

import numpy as np

RATE = 44100


def _noise(seconds: float, rng: np.random.Generator) -> np.ndarray:
    return rng.standard_normal(int(seconds * RATE)).astype(np.float32)


def _bandpass(signal: np.ndarray, low: float, high: float) -> np.ndarray:
    spectrum = np.fft.rfft(signal)
    freqs = np.fft.rfftfreq(signal.size, 1 / RATE)
    mask = ((freqs >= low) & (freqs <= high)).astype(np.float32)
    return np.fft.irfft(spectrum * mask, n=signal.size).astype(np.float32)


def whoosh(rng: np.random.Generator, seconds: float = 0.32) -> np.ndarray:
    n = int(seconds * RATE)
    out = np.zeros(n, dtype=np.float32)
    noise = _noise(seconds, rng)
    # Sweep a band upward through overlapping windows.
    steps = 8
    for i in range(steps):
        a, b = i * n // steps, (i + 2) * n // steps
        seg = noise[a:b]
        if seg.size < 64:
            continue
        low = 300 + 2500 * i / steps
        out[a:b] += _bandpass(seg, low, low * 2.2) * np.hanning(seg.size).astype(np.float32)
    env = np.sin(np.linspace(0, np.pi, n)).astype(np.float32) ** 1.5
    out *= env
    return out / (np.max(np.abs(out)) or 1) * 0.5


def pop(rng: np.random.Generator) -> np.ndarray:
    t = np.arange(int(0.09 * RATE)) / RATE
    freq = 950 - 3500 * t
    tone = np.sin(2 * np.pi * np.cumsum(freq) / RATE).astype(np.float32)
    return tone * np.exp(-t * 45).astype(np.float32) * 0.45


def click(rng: np.random.Generator) -> np.ndarray:
    seconds = 0.018
    burst = _bandpass(_noise(seconds, rng), 1800 + rng.uniform(-300, 300), 7000)
    env = np.exp(-np.arange(burst.size) / RATE * 260).astype(np.float32)
    return burst * env * 0.28


SOUNDS = {"whoosh": whoosh, "pop": pop, "click": click}


# ------------------------------------------------------- semantic sounds --
# Voice v2: every name in the shared SFX list (CONTRACTS section 3).

SOUND_NAMES = (
    "whoosh", "pop", "click", "tick", "cash", "buzzer", "ding", "scratch", "rejection",
    "siren", "stamp", "thud", "swoosh", "notify", "typing", "riser", "boom",
)
TARGET_LEVEL = 0.19  # loudest 50 ms RMS, like the whoosh; the mix's sfx level puts this ~6 dB under the voice
PEAK = 0.95


def _t(seconds: float) -> np.ndarray:
    return np.arange(int(seconds * RATE)) / RATE


def _sweep(start_hz: float, end_hz: float, seconds: float, harmonics: tuple[float, ...] = (1.0,)) -> np.ndarray:
    """A tone gliding exponentially from start_hz to end_hz."""

    t = _t(seconds)
    freq = start_hz * (end_hz / start_hz) ** (t / seconds)
    phase = 2 * np.pi * np.cumsum(freq) / RATE
    return sum(weight * np.sin((k + 1) * phase) for k, weight in enumerate(harmonics) if weight)


def _place(out: np.ndarray, clip: np.ndarray, at: float) -> None:
    begin = int(at * RATE)
    end = min(begin + clip.size, out.size)
    if begin < out.size:
        out[begin:end] += clip[: end - begin]


def _moving_band(noise: np.ndarray, start_hz: float, end_hz: float, width: float = 1.8, steps: int = 12) -> np.ndarray:
    """Noise through a band that glides from start_hz to end_hz (overlapping windows)."""

    n = noise.size
    out = np.zeros(n, dtype=np.float32)
    for i in range(steps):
        a, b = i * n // steps, min((i + 2) * n // steps, n)
        seg = noise[a:b]
        if seg.size < 64:
            continue
        center = start_hz * (end_hz / start_hz) ** (i / max(steps - 1, 1))
        out[a:b] += _bandpass(seg, center / width, center * width) * np.hanning(seg.size).astype(np.float32)
    return out


def _fade_edges(signal: np.ndarray, attack: float = 0.004, release: float = 0.02) -> np.ndarray:
    signal = signal.astype(np.float32).copy()
    a, r = min(int(attack * RATE), signal.size), min(int(release * RATE), signal.size)
    if a:
        signal[:a] *= np.linspace(0, 1, a, dtype=np.float32)
    if r:
        signal[-r:] *= np.linspace(1, 0, r, dtype=np.float32)
    return signal


def _tick(rng: np.random.Generator) -> np.ndarray:
    t = _t(0.06)
    body = np.sin(2 * np.pi * 2600 * t) * np.exp(-t * 90) + 0.5 * np.sin(2 * np.pi * 5200 * t) * np.exp(-t * 140)
    noise = _bandpass(_noise(0.06, rng), 2000, 9000) * np.exp(-t * 300)
    return body + 0.6 * noise


def _cash(rng: np.random.Generator) -> np.ndarray:
    out = np.zeros(int(0.75 * RATE), dtype=np.float32)
    t = _t(0.1)
    shaker = _bandpass(_noise(0.1, rng), 4000, 11000) * np.sin(np.pi * t / 0.1) ** 2
    _place(out, 0.5 * shaker, 0.0)
    for at, freq in ((0.07, 2000.0), (0.13, 2600.0)):  # "ka-ching": two bright pings
        t = _t(0.6)
        ping = (np.sin(2 * np.pi * freq * t) + 0.35 * np.sin(2 * np.pi * freq * 2.76 * t)) * np.exp(-t * 7)
        _place(out, _fade_edges(ping, 0.002, 0.05), at)
    return out


def _buzzer(rng: np.random.Generator) -> np.ndarray:
    t = _t(0.3)
    square = sum(np.sin(2 * np.pi * k * f * t) / k for f in (110.0, 113.0) for k in range(1, 36, 2))
    return _fade_edges(square, 0.008, 0.03)


def _ding(rng: np.random.Generator) -> np.ndarray:
    t = _t(0.8)
    tone = np.sin(2 * np.pi * 1600 * t) + 0.35 * np.sin(2 * np.pi * 3200 * t) * np.exp(-t * 4) + 0.1 * np.sin(2 * np.pi * 4100 * t)
    return _fade_edges(tone * np.exp(-t * 7), 0.002, 0.08)


def _scratch(rng: np.random.Generator) -> np.ndarray:
    noise = _noise(0.2, rng)
    out = _moving_band(noise, 3000, 300, width=1.6, steps=14)
    t = _t(0.2)
    grit = 0.6 + 0.4 * np.sign(np.sin(2 * np.pi * 55 * t))  # the needle chatter
    return _fade_edges(out * grit, 0.003, 0.03)


def _rejection(rng: np.random.Generator) -> np.ndarray:
    out = np.zeros(int(1.0 * RATE), dtype=np.float32)
    notes = ((0.0, 440.0, 0.17), (0.19, 392.0, 0.17), (0.38, 330.0, 0.5))  # three steps down: "wah wah wah"
    for at, freq, seconds in notes:
        note = _sweep(freq, freq * 0.97, seconds, (1.0, 0.5, 0.3, 0.18, 0.1))
        if seconds > 0.3:
            note = note * (1 + 0.15 * np.sin(2 * np.pi * 6 * _t(seconds)))  # sad wobble on the last note
        _place(out, _fade_edges(note, 0.01, 0.06), at)
    return out


def _siren(rng: np.random.Generator) -> np.ndarray:
    seconds = 0.6
    t = _t(seconds)
    freq = np.where((t // 0.15) % 2 == 0, 700.0, 950.0)
    phase = 2 * np.pi * np.cumsum(freq) / RATE
    tone = np.sin(phase) + np.sin(3 * phase) / 9 + np.sin(5 * phase) / 25  # soft triangle-ish
    return _fade_edges(tone, 0.01, 0.05)


def _stamp(rng: np.random.Generator) -> np.ndarray:
    t = _t(0.35)
    thud = _sweep(120, 55, 0.35, (1.0, 0.4)) * np.exp(-t * 25)
    slap = _bandpass(_noise(0.35, rng), 800, 5000) * np.exp(-t * 60)
    return _fade_edges(thud + 0.7 * slap, 0.001, 0.03)


def _thud(rng: np.random.Generator) -> np.ndarray:
    t = _t(0.45)
    body = _sweep(90, 45, 0.45, (1.0, 0.5, 0.25)) * np.exp(-t * 12)
    knock = _bandpass(_noise(0.45, rng), 60, 1500) * np.exp(-t * 120)  # so phones hear it too
    return _fade_edges(body + 0.5 * knock, 0.001, 0.05)


def _swoosh(rng: np.random.Generator) -> np.ndarray:
    noise = _noise(0.24, rng)
    out = _moving_band(noise, 6000, 600, width=1.9, steps=10)
    return out * np.sin(np.linspace(0, np.pi, out.size)) ** 1.2


def _notify(rng: np.random.Generator) -> np.ndarray:
    out = np.zeros(int(0.45 * RATE), dtype=np.float32)
    for at, freq in ((0.0, 1318.5), (0.09, 1760.0)):
        t = _t(0.35)
        note = (np.sin(2 * np.pi * freq * t) + 0.2 * np.sin(4 * np.pi * freq * t)) * np.exp(-t * 18)
        _place(out, _fade_edges(note, 0.005, 0.03), at)
    return out


def _typing(rng: np.random.Generator) -> np.ndarray:
    out = np.zeros(int(0.7 * RATE), dtype=np.float32)
    for index, at in enumerate((0.0, 0.09, 0.2, 0.27, 0.38, 0.5, 0.58)):
        t = _t(0.03)
        key = _bandpass(_noise(0.03, rng), 1500 + 200 * (index % 3), 7000) * np.exp(-t * 220)
        thock = np.sin(2 * np.pi * 210 * t) * np.exp(-t * 160)
        _place(out, key + 0.6 * thock, at)
    return out


def _riser(rng: np.random.Generator) -> np.ndarray:
    seconds = 1.4
    t = _t(seconds)
    rise = (t / seconds) ** 2
    air = _moving_band(_noise(seconds, rng), 500, 8000, width=1.7, steps=16)
    tone = _sweep(200, 1200, seconds, (1.0, 0.3))
    air = air / (np.max(np.abs(air)) or 1)
    return _fade_edges((air + 0.4 * tone) * rise, 0.05, 0.02)


def _boom(rng: np.random.Generator) -> np.ndarray:
    t = _t(1.1)
    body = _sweep(70, 35, 1.1, (1.0, 0.6, 0.35)) * np.exp(-t * 4)
    hit = _bandpass(_noise(1.1, rng), 30, 800) * np.exp(-t * 30)
    return _fade_edges(body + 0.8 * hit, 0.002, 0.1)


_SEMANTIC = {
    "tick": _tick, "cash": _cash, "buzzer": _buzzer, "ding": _ding, "scratch": _scratch,
    "rejection": _rejection, "siren": _siren, "stamp": _stamp, "thud": _thud, "swoosh": _swoosh,
    "notify": _notify, "typing": _typing, "riser": _riser, "boom": _boom,
}


def _level(clip: np.ndarray) -> float:
    window = int(0.05 * RATE)
    if clip.size <= window:
        return float(np.sqrt(np.mean(clip**2))) if clip.size else 0.0
    power = np.convolve(clip.astype(np.float64) ** 2, np.ones(window) / window, mode="valid")
    return float(np.sqrt(power.max()))


@lru_cache(maxsize=None)
def semantic_sound(name: str) -> np.ndarray | None:
    """The cached clip for a semantic name, or None for names we don't know."""

    build = _SEMANTIC.get(name)
    if build is None:
        return None
    rng = np.random.default_rng(zlib.crc32(name.encode()))
    clip = np.asarray(build(rng), dtype=np.float32)
    level, peak = _level(clip), float(np.max(np.abs(clip))) if clip.size else 0.0
    if level > 0 and peak > 0:
        clip = clip * min(TARGET_LEVEL / level, PEAK / peak)
    clip = clip.astype(np.float32)
    clip.flags.writeable = False
    return clip


def render_events(events: list[tuple[float, str]], duration: float, seed: int = 0) -> np.ndarray:
    """Mix (time, sound) events into a mono float track of the given duration.

    The original whoosh/pop/click sounds draw from one seeded generator in
    event order, exactly as before; semantic sounds are cached clips; unknown
    names and malformed events are skipped.
    """

    rng = np.random.default_rng(seed)
    track = np.zeros(int((duration + 0.5) * RATE), dtype=np.float32)
    for event in events:
        try:
            start, name = float(event[0]), str(event[1])
        except (TypeError, ValueError, IndexError):
            continue
        legacy = SOUNDS.get(name)
        if (legacy is None and name not in _SEMANTIC) or not math.isfinite(start) or start < 0:
            continue
        clip = legacy(rng) if legacy is not None else semantic_sound(name)
        begin = int(start * RATE)
        end = min(begin + clip.size, track.size)
        if begin < track.size:
            track[begin:end] += clip[: end - begin]
    return track[: int(duration * RATE)]


def render_sfx_track(events: list[tuple[float, str]], duration: float, output_path: Path, seed: int = 0) -> Path:
    """Mix (time, sound) events into a mono WAV of the given duration."""

    track = render_events(events, duration, seed=seed)
    pcm = (np.clip(track, -1, 1) * 32767).astype("<i2")
    with wave.open(str(output_path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(RATE)
        handle.writeframes(pcm.tobytes())
    return output_path
