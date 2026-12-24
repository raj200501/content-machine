"""Re-time a one-take voiceover into the reel's rhythm.

Gemini reads the whole script in one take, with its own pauses (and, on some
models, the style note read aloud first). Once the aligner has found every
line, the take is cut into lines at the nearest silence, long silences inside
a line are shortened, the gaps between lines are rebuilt from the scene plan,
and a slow read is sped up a little (pitch-preserving, at most 12%) so the reel
moves at a creator's pace. The result has exactly the structure of the Kokoro
path: one slot per line, each starting where the previous one ends.
"""

from __future__ import annotations

import logging
import subprocess
from dataclasses import dataclass

import numpy as np

from app.media.align import Alignment, AlignmentError

LOG = logging.getLogger(__name__)

SAMPLE_RATE = 24000
FRAME = 0.01  # seconds per energy frame
QUIET_BELOW_LOUD_DB = 32.0  # quieter than the take's loud speech by this much = silence
SPEECH_BELOW_LOUD_DB = 15.0  # within this much of loud speech = a speech sound, not a breath
LEAD_IN = 0.04  # kept before each line's first sound
TAIL = 0.06  # kept after each line's last sound
MAX_REACH = 0.35  # how far past the recognizer's word edges a cut may move
# A word's sounds can be split by a short quiet dip: the closure before the final
# "s" of "internships", the "t" of "eight", or after the "s" of "Stop" and the "O"
# of "Okay". Dips up to this long inside a line's first and last word are kept.
BRIDGE = 0.12
# The voice sometimes skips a phrase. Script words the recognizer did not hear, this
# many in a row, over mostly silence or squeezed into less than this time per word,
# were not spoken: the take is not used.
DROPPED_MIN_WORDS = 2
DROPPED_QUIET_SHARE = 0.5
DROPPED_SECONDS_PER_WORD = 0.08
LONG_SILENCE = 0.25  # silences inside a line longer than this ...
SHORT_SILENCE = 0.18  # ... are shortened to this
FADE = 0.008
END_FRAMES = 3  # the take's last 30 ms: a take cut off mid-word ends loud, a whole one in quiet
MAX_STRETCH = 1.12
# Default gaps between lines (seconds), unless a scene sets pause_after.
GAP_AFTER_HOOK = 0.16
GAP_BETWEEN = 0.10
GAP_BEFORE_REVEAL = 0.30
GAP_AFTER_LAST = 0.45
MAX_GAP = 1.5


@dataclass
class Retimed:
    samples: np.ndarray
    lines: list[tuple[float, float, float, list[tuple[float, float]]]]  # start, end, speech_end, word spans
    speech_seconds: float  # spoken time of the lines, before any speed-up
    wpm_before: float  # words per minute over speech + gaps, before any speed-up
    stretch: float
    # How far the take's last 30 ms sit above (+) or below (-) the quiet level, in dB. A take cut
    # off mid-word ends loud, but a whole Gemini take can end near the quiet level too (the first
    # one logged ended at -4 dB; one-take Kokoro takes end 21-49 dB under), so nothing is turned
    # away on it. It is kept in each render's voice stats (end_db), to set a margin from many
    # real takes.
    end_db: float = 0.0


def line_gaps(scenes: list[dict], count: int) -> list[float]:
    """Silence after each line: a scene's pause_after, else the defaults."""

    gaps = []
    for index in range(count):
        scene = scenes[index] if index < len(scenes) else {}
        following = scenes[index + 1] if index + 1 < len(scenes) else {}
        gap = None
        if scene.get("pause_after") is not None:
            try:
                gap = float(scene["pause_after"])
            except (TypeError, ValueError):
                gap = None
        if gap is None:
            if index == count - 1:
                gap = GAP_AFTER_LAST
            elif following.get("role") == "reveal":
                gap = GAP_BEFORE_REVEAL
            elif index == 0:
                gap = GAP_AFTER_HOOK
            else:
                gap = GAP_BETWEEN
        gaps.append(min(max(gap, 0.0), MAX_GAP))
    return gaps


def _energy(samples: np.ndarray) -> np.ndarray:
    hop = int(FRAME * SAMPLE_RATE)
    count = samples.size // hop
    frames = samples[: count * hop].reshape(count, hop)
    return np.sqrt((frames**2).mean(axis=1) + 1e-12)


def _dropped(energy: np.ndarray, quiet: float, alignment: Alignment) -> str | None:
    """Why the take skipped script words, or None when every unheard run has speech under it."""

    for number, timing in enumerate(alignment.lines, 1):
        for start, end, count in timing.missing:
            if count < DROPPED_MIN_WORDS:
                continue
            a = min(int(start / FRAME), energy.size)
            b = min(max(int(end / FRAME), a + 1), energy.size)
            quiet_share = float(np.mean(energy[a:b] <= quiet)) if b > a else 1.0
            if quiet_share >= DROPPED_QUIET_SHARE or end - start < count * DROPPED_SECONDS_PER_WORD:
                return f"line {number} of {len(alignment.lines)} is missing {count} words"
    return None


def _sound_end(energy: np.ndarray, quiet: float, b: int, hi: int) -> int:
    """The frame after the last sound from ``b`` on, across quiet dips up to BRIDGE long."""

    bridge = int(round(BRIDGE / FRAME))
    while b < hi:
        if energy[b] > quiet:
            b += 1
            continue
        resume = b
        while resume < hi and energy[resume] <= quiet and resume - b < bridge:
            resume += 1
        if resume < hi and energy[resume] > quiet:
            b = resume  # more of the word after a short dip
        else:
            break
    return b


def _silences(energy: np.ndarray, quiet: float) -> list[tuple[int, int]]:
    """[first, last) frames of every quiet run longer than BRIDGE (a pause, not a closure)."""

    bridge = int(round(BRIDGE / FRAME))
    runs = []
    index = 0
    while index < energy.size:
        if energy[index] > quiet:
            index += 1
            continue
        end = index
        while end < energy.size and energy[end] <= quiet:
            end += 1
        if end - index > bridge:
            runs.append((index, end))
        index = end
    return runs


def _handover(silences: list[tuple[int, int]], point: float, first: float, last: float) -> float:
    """Where one line hands over to the next.

    ``point`` is halfway between the two lines' recognized speech. The recognizer
    sometimes runs two lines together (the pause between them counted into the
    next word), and then that lands inside a word. The middle of the nearest
    pause reaching into the adjoining words is used instead, kept within them
    (``first`` is where the earlier line's last word starts, but at most
    MAX_REACH before that line's recognized end; ``last`` is where the next
    line's first word ends).
    """

    frame = int(point / FRAME)
    if any(a <= frame < b for a, b in silences):
        return point
    near = [
        (max(a * FRAME - point, point - b * FRAME), a - b, a, b)  # nearest, then longest
        for a, b in silences
        if a * FRAME < last and b * FRAME > first
    ]
    if not near:
        return point
    _distance, _length, a, b = min(near)
    return min(max((a + b) / 2 * FRAME, first), last)


def _sound_start(energy: np.ndarray, quiet: float, speech: float, a: int, lo: int) -> int:
    """The line's first sound from ``a`` back, across quiet dips up to BRIDGE long.

    Only speech-level sound counts before a dip: a breath before the line stays out.
    """

    bridge = int(round(BRIDGE / FRAME))
    while a > lo:
        if energy[a - 1] > quiet:
            a -= 1
            continue
        sound = a - 1
        while sound > lo and energy[sound] <= quiet and a - sound <= bridge:
            sound -= 1
        if energy[sound] <= quiet:
            break
        first = sound
        while first > lo and energy[first - 1] > quiet:
            first -= 1
        if float(energy[first : sound + 1].max()) <= speech:
            break
        a = first  # more of the word before a short dip
    return a


def _cut(
    energy: np.ndarray, quiet: float, speech: float, start: float, end: float, low: float, high: float
) -> tuple[float, float]:
    """Move a line's edges out to the nearest silence, never past low/high."""

    lo = max(int(max(low, start - MAX_REACH) / FRAME), 0)
    hi = min(int(min(high, end + MAX_REACH) / FRAME), energy.size)
    a = min(max(int(start / FRAME), lo), hi)
    b = max(min(int(end / FRAME), hi), a)
    while a > lo and energy[a - 1] > quiet:
        a -= 1
    while b < hi and energy[b] > quiet:
        b += 1
    # Trim silence the recognizer included at the edges.
    while a < b and energy[a] <= quiet:
        a += 1
    while b > a and energy[b - 1] <= quiet:
        b -= 1
    if b <= a:  # nothing loud found: keep the recognizer's span
        return max(start, low), min(end, high)
    # Keep every sound of the first and last word, also past a short closure.
    a = _sound_start(energy, quiet, speech, a, lo)
    b = _sound_end(energy, quiet, b, hi)
    return max(a * FRAME - LEAD_IN, low), min(b * FRAME + TAIL, high)


def _compress(segment: np.ndarray, quiet: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Shorten long silences inside a line; returns audio and a time map (source -> output)."""

    energy = _energy(segment)
    keep = np.ones(segment.size, dtype=bool)
    frames = energy <= quiet
    index = 0
    while index < frames.size:
        if not frames[index]:
            index += 1
            continue
        run_end = index
        while run_end < frames.size and frames[run_end]:
            run_end += 1
        length = (run_end - index) * FRAME
        if length > LONG_SILENCE and index > 0 and run_end < frames.size:
            cut = length - SHORT_SILENCE
            middle = (index + run_end) * FRAME / 2
            a = int((middle - cut / 2) * SAMPLE_RATE)
            b = int((middle + cut / 2) * SAMPLE_RATE)
            keep[a:b] = False
        index = run_end
    kept = np.flatnonzero(keep)
    source = np.arange(segment.size + 1) / SAMPLE_RATE
    output = np.concatenate([[0.0], np.cumsum(keep)]) / SAMPLE_RATE
    return segment[kept], source, output


def _fade(segment: np.ndarray) -> np.ndarray:
    count = min(int(FADE * SAMPLE_RATE), segment.size // 2)
    if count:
        ramp = np.linspace(0.0, 1.0, count, dtype=np.float32)
        segment = segment.copy()
        segment[:count] *= ramp
        segment[-count:] *= ramp[::-1]
    return segment


def atempo(samples: np.ndarray, factor: float, ffmpeg: str = "ffmpeg") -> np.ndarray | None:
    """Speed speech up by ``factor`` without changing pitch (ffmpeg atempo)."""

    command = [
        ffmpeg, "-hide_banner", "-loglevel", "error",
        "-f", "f32le", "-ar", str(SAMPLE_RATE), "-ac", "1", "-i", "pipe:0",
        "-filter:a", f"atempo={factor:.4f}",
        "-f", "f32le", "-ar", str(SAMPLE_RATE), "-ac", "1", "pipe:1",
    ]
    try:
        result = subprocess.run(command, input=samples.astype("<f4").tobytes(), capture_output=True, timeout=60, check=True)
    except Exception as exc:
        LOG.warning("Voice time-stretch skipped (%s)", type(exc).__name__)
        return None
    out = np.frombuffer(result.stdout, dtype="<f4").astype(np.float32)
    if abs(out.size - samples.size / factor) > 0.05 * samples.size:
        LOG.warning("Voice time-stretch skipped (unexpected length)")
        return None
    return out


def retime(
    samples: np.ndarray,
    alignment: Alignment,
    gaps: list[float],
    spoken_word_counts: list[int],
    target_wpm: float,
    ffmpeg: str = "ffmpeg",
) -> Retimed:
    """Cut the take into lines, tighten it, and rebuild the gaps.

    Raises AlignmentError when the take skipped script words.
    """

    energy = _energy(samples)
    loud = float(np.percentile(energy, 90)) if energy.size else 0.0
    quiet = max(loud * 10 ** (-QUIET_BELOW_LOUD_DB / 20), 1e-4)
    speech = max(loud * 10 ** (-SPEECH_BELOW_LOUD_DB / 20), quiet)
    end_db = 20 * float(np.log10(max(float(np.mean(energy[-END_FRAMES:])), 1e-12) / quiet)) if energy.size else 0.0
    problem = _dropped(energy, quiet, alignment)
    if problem:
        raise AlignmentError(problem)
    silences = _silences(energy, quiet)
    lines = alignment.lines
    # Each line's cut stays between the hand-overs to its neighbours: halfway to their
    # speech, or in the pause between them when halfway lands inside a word.
    lows = [(timing.before + timing.start) / 2 if timing.before > 0 else 0.0 for timing in lines]
    highs = [(timing.end + timing.after) / 2 for timing in lines]
    highs[-1] = lines[-1].after  # the last line may run to the end of the take
    for index in range(len(lines) - 1):
        first = max(lines[index].words[-1][0], lines[index].end - MAX_REACH)
        moved = _handover(silences, highs[index], first, lines[index + 1].words[0][1])
        if moved != highs[index]:
            highs[index] = lows[index + 1] = moved
    pieces = []
    previous_end = 0.0
    for timing, low, high in zip(lines, lows, highs):
        # Never back into the line before.
        a, b = _cut(energy, quiet, speech, timing.start, timing.end, max(low, previous_end), high)
        previous_end = b
        start, end = int(a * SAMPLE_RATE), max(int(b * SAMPLE_RATE), int(a * SAMPLE_RATE) + 1)
        audio, source, output = _compress(samples[start:end], quiet)
        words = [
            (float(np.interp(max(w0 - a, 0.0), source, output)), float(np.interp(max(w1 - a, 0.0), source, output)))
            for w0, w1 in timing.words
        ]
        pieces.append((_fade(audio), words))

    # Speaking rate as the viewer hears it: words over speech plus the gaps between lines.
    speech = sum(piece.size for piece, _ in pieces) / SAMPLE_RATE
    between = sum(gaps[: len(pieces) - 1])
    words = sum(spoken_word_counts)
    wpm = words / max(speech + between, 0.1) * 60
    stretch = 1.0
    if target_wpm > 0 and wpm < target_wpm:
        # Speed up the speech (not the gaps) so the whole read lands on the target.
        room = words / target_wpm * 60 - between
        stretch = MAX_STRETCH if room <= 0 else min(max(speech / room, 1.0), MAX_STRETCH)
        if stretch < 1.005:
            stretch = 1.0

    def assemble(factor: float):
        chunks, lines, cursor = [], [], 0.0
        for (audio, words), gap in zip(pieces, gaps):
            length = audio.size / SAMPLE_RATE
            silence = np.zeros(int(round(gap * factor * SAMPLE_RATE)), dtype=np.float32)
            lines.append((cursor, cursor + length + silence.size / SAMPLE_RATE, cursor + length, [(cursor + w0, cursor + w1) for w0, w1 in words]))
            chunks += [audio, silence]
            cursor += length + silence.size / SAMPLE_RATE
        return (np.concatenate(chunks) if chunks else np.zeros(SAMPLE_RATE, dtype=np.float32)), lines

    joined, lines = assemble(stretch)
    if stretch > 1.0:
        faster = atempo(joined, stretch, ffmpeg)
        if faster is None:
            stretch = 1.0
            joined, lines = assemble(1.0)
        else:
            scale = faster.size / joined.size
            joined = faster
            lines = [(s * scale, e * scale, p * scale, [(w0 * scale, w1 * scale) for w0, w1 in words]) for s, e, p, words in lines]
    return Retimed(joined, lines, speech, wpm, stretch, end_db)
