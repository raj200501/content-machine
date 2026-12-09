import shutil

import numpy as np
import pytest

from app.media import pacing
from app.media.align import Alignment, LineTiming

RATE = pacing.SAMPLE_RATE


def _tone(seconds: float) -> np.ndarray:
    t = np.arange(int(seconds * RATE)) / RATE
    return (0.5 * np.sin(2 * np.pi * 200 * t)).astype(np.float32)


def _silence(seconds: float) -> np.ndarray:
    return np.zeros(int(seconds * RATE), dtype=np.float32)


def _line(start: float, end: float, words: list[tuple[float, float]], before: float, after: float) -> LineTiming:
    return LineTiming(start, end, words, before, after)


def test_default_gaps_and_scene_pauses() -> None:
    assert pacing.line_gaps([], 4) == [0.16, 0.10, 0.10, 0.45]
    scenes = [{}, {}, {"role": "reveal"}, {"pause_after": 0.6}]
    assert pacing.line_gaps(scenes, 4) == [0.16, 0.30, 0.10, 0.6]
    assert pacing.line_gaps([{"role": "hook"}, {"role": "reveal"}], 2) == [0.30, 0.45]
    assert pacing.line_gaps([{"pause_after": 9}, {"pause_after": "x"}], 2) == [pacing.MAX_GAP, 0.45]


def test_long_silence_inside_a_line_is_shortened_and_words_shift() -> None:
    # One line: word (0.5 s), 0.6 s silence, word (0.5 s); then the take ends.
    audio = np.concatenate([_silence(0.3), _tone(0.5), _silence(0.6), _tone(0.5), _silence(0.5)])
    timing = _line(0.3, 1.9, [(0.3, 0.8), (1.4, 1.9)], 0.0, 2.4)
    result = pacing.retime(audio, Alignment([timing], 1.0, 2), [0.45], [2], target_wpm=0)
    start, end, speech_end, words = result.lines[0]
    assert start == 0.0 and result.stretch == 1.0
    # The 0.6 s pause became 0.18 s: the second word moved 0.42 s earlier relative to the first.
    assert (words[1][0] - words[0][0]) == pytest.approx(1.1 - 0.42, abs=0.02)
    assert words[0][0] == pytest.approx(pacing.LEAD_IN, abs=0.02)  # short lead-in before the first word
    assert speech_end == pytest.approx(pacing.LEAD_IN + 0.5 + 0.18 + 0.5 + pacing.TAIL, abs=0.03)
    assert end - speech_end == pytest.approx(0.45, abs=0.01)
    assert result.samples.size / RATE == pytest.approx(end, abs=0.01)


def test_gaps_between_lines_are_rebuilt_and_text_outside_lines_is_dropped() -> None:
    # A spoken style note (0-2 s), then two lines with a long natural beat between them.
    audio = np.concatenate([_tone(2.0), _silence(1.0), _tone(1.0), _silence(1.2), _tone(1.0), _silence(0.3)])
    first = _line(3.0, 4.0, [(3.0, 4.0)], 2.0, 5.2)
    second = _line(5.2, 6.2, [(5.2, 6.2)], 4.0, 6.5)
    result = pacing.retime(audio, Alignment([first, second], 1.0, 2), [0.16, 0.45], [3, 3], target_wpm=0)
    (s0, e0, p0, w0), (s1, e1, p1, w1) = result.lines
    assert s0 == 0.0 and s1 == pytest.approx(e0)
    assert e0 - p0 == pytest.approx(0.16, abs=0.01)  # rebuilt hook gap
    assert p0 == pytest.approx(pacing.LEAD_IN + 1.0 + pacing.TAIL, abs=0.03)  # the style note is gone
    assert w1[0][0] - s1 == pytest.approx(pacing.LEAD_IN, abs=0.02)
    assert result.samples.size / RATE == pytest.approx(e1, abs=0.01)


def _two_slow_lines():
    audio = np.concatenate([_tone(2.0), _silence(0.6), _tone(2.0), _silence(0.3)])
    lines = [_line(0.0, 2.0, [(0.0, 1.0), (1.0, 2.0)], 0.0, 2.6), _line(2.6, 4.6, [(2.6, 3.6), (3.6, 4.6)], 2.0, 4.9)]
    return audio, Alignment(lines, 1.0, 8)


def test_slow_read_is_sped_up_at_most_twelve_percent(monkeypatch) -> None:
    audio, alignment = _two_slow_lines()
    factors = []

    def fake_atempo(samples, factor, ffmpeg="ffmpeg"):
        factors.append(factor)
        positions = np.linspace(0, samples.size - 1, int(samples.size / factor))
        return np.interp(positions, np.arange(samples.size), samples).astype(np.float32)

    monkeypatch.setattr(pacing, "atempo", fake_atempo)
    unstretched = pacing.retime(audio, alignment, [0.16, 0.45], [4, 4], target_wpm=0)
    result = pacing.retime(audio, alignment, [0.16, 0.45], [4, 4], target_wpm=185)
    assert result.wpm_before < 185 and result.stretch == pacing.MAX_STRETCH and factors == [pacing.MAX_STRETCH]
    # Speech is 12% shorter, word times move with it, and the gaps keep their planned length.
    for (s, e, p, words), (us, ue, up, uwords) in zip(result.lines, unstretched.lines):
        assert p - s == pytest.approx((up - us) / pacing.MAX_STRETCH, abs=0.01)
        assert words[1][0] - s == pytest.approx((uwords[1][0] - us) / pacing.MAX_STRETCH, abs=0.01)
    (s0, e0, p0, w0), (s1, e1, p1, w1) = result.lines
    assert e0 - p0 == pytest.approx(0.16, abs=0.01) and e1 - p1 == pytest.approx(0.45, abs=0.01)
    assert result.samples.size / RATE == pytest.approx(e1, abs=0.01)


def test_mild_slowness_gets_a_mild_speed_up(monkeypatch) -> None:
    audio, alignment = _two_slow_lines()
    monkeypatch.setattr(pacing, "atempo", lambda samples, factor, ffmpeg="ffmpeg": samples[: int(samples.size / factor)])
    result = pacing.retime(audio, alignment, [0.16, 0.45], [6, 6], target_wpm=185)
    assert 1.0 < result.stretch < pacing.MAX_STRETCH
    words, speech_and_gaps = 12, result.samples.size / RATE - 0.45
    assert words / speech_and_gaps * 60 == pytest.approx(185, rel=0.03)


def test_fast_read_is_left_alone(monkeypatch) -> None:
    audio, alignment = _two_slow_lines()
    monkeypatch.setattr(pacing, "atempo", lambda *args, **kwargs: pytest.fail("no stretch expected"))
    result = pacing.retime(audio, alignment, [0.16, 0.45], [20, 20], target_wpm=185)
    assert result.stretch == 1.0 and result.wpm_before > 185


def test_failed_stretch_keeps_the_unstretched_timing(monkeypatch) -> None:
    audio, alignment = _two_slow_lines()
    monkeypatch.setattr(pacing, "atempo", lambda *args, **kwargs: None)
    result = pacing.retime(audio, alignment, [0.16, 0.45], [4, 4], target_wpm=185)
    (s0, e0, p0, _), _second = result.lines
    assert result.stretch == 1.0 and e0 - p0 == pytest.approx(0.16, abs=0.01)


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")
def test_real_atempo_keeps_pitch_and_shortens() -> None:
    tone = _tone(2.0)
    faster = pacing.atempo(tone, 1.1)
    assert faster is not None and faster.size == pytest.approx(tone.size / 1.1, rel=0.02)
    spectrum = np.abs(np.fft.rfft(faster))
    peak_hz = np.argmax(spectrum) * RATE / faster.size
    assert peak_hz == pytest.approx(200, abs=5)
