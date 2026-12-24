import shutil

import numpy as np
import pytest

from app.media import pacing
from app.media.align import Alignment, AlignmentError, LineTiming, align_lines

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


def _quiet_tone(seconds: float, level: float) -> np.ndarray:
    return (level / 0.5 * _tone(seconds)).astype(np.float32)


def test_a_line_keeps_its_last_sound_after_a_short_closure() -> None:
    # "internships": the word, an 80 ms closure, then a quieter final "s" the recognizer leaves out.
    audio = np.concatenate([_silence(0.3), _tone(0.5), _silence(0.08), _quiet_tone(0.1, 0.05), _silence(0.6), _tone(0.5), _silence(0.3)])
    first = _line(0.3, 0.8, [(0.3, 0.8)], 0.0, 1.58)
    second = _line(1.58, 2.08, [(1.58, 2.08)], 0.8, 2.38)
    result = pacing.retime(audio, Alignment([first, second], 1.0, 2), [0.16, 0.45], [1, 1], target_wpm=0)
    (s0, _e0, p0, _w0), _second = result.lines
    assert p0 - s0 == pytest.approx(pacing.LEAD_IN + 0.5 + 0.08 + 0.1 + pacing.TAIL, abs=0.02)


def test_a_line_keeps_its_first_sound_before_a_short_closure_but_not_a_breath() -> None:
    def second_line_lead(before_word: np.ndarray) -> float:
        # Line 2 is "S" (or a breath), an 80 ms closure, then the word the recognizer heard.
        audio = np.concatenate([_tone(0.5), _silence(0.6), before_word, _silence(0.08), _tone(0.5), _silence(0.3)])
        word = 0.5 + 0.6 + before_word.size / RATE + 0.08
        first = _line(0.0, 0.5, [(0.0, 0.5)], 0.0, word)
        second = _line(word, word + 0.5, [(word, word + 0.5)], 0.5, word + 0.8)
        result = pacing.retime(audio, Alignment([first, second], 1.0, 2), [0.16, 0.45], [1, 1], target_wpm=0)
        _first, (s1, _e1, _p1, w1) = result.lines
        return w1[0][0] - s1

    assert second_line_lead(_quiet_tone(0.1, 0.25)) == pytest.approx(pacing.LEAD_IN + 0.1 + 0.08, abs=0.02)  # "Stop"
    assert second_line_lead(_quiet_tone(0.1, 0.02)) == pytest.approx(pacing.LEAD_IN, abs=0.02)  # a breath stays out


def test_the_last_line_may_run_to_the_end_of_the_take() -> None:
    # The recognizer ends the last word at 2.0 s; its sound runs to 2.3 s, the take ends at 2.4 s.
    audio = np.concatenate([_silence(0.5), _tone(0.5), _silence(0.6), _tone(0.7), _silence(0.1)])
    first = _line(0.5, 1.0, [(0.5, 1.0)], 0.0, 1.6)
    last = _line(1.6, 2.0, [(1.6, 2.0)], 1.0, 2.4)
    result = pacing.retime(audio, Alignment([first, last], 1.0, 2), [0.16, 0.45], [1, 1], target_wpm=0)
    _first, (s1, _e1, p1, _w1) = result.lines
    assert p1 - s1 == pytest.approx(pacing.LEAD_IN + 0.7 + pacing.TAIL, abs=0.02)


@pytest.mark.parametrize("tail, ends_loud", [(0.1, False), (0.0, True)])
def test_how_loud_the_take_ends_is_measured(tail, ends_loud) -> None:
    # A whole take ends in quiet; one cut off mid-word ends at speech level.
    audio = np.concatenate([_silence(0.5), _tone(0.5), _silence(0.6), _tone(0.7), _silence(tail)])
    first = _line(0.5, 1.0, [(0.5, 1.0)], 0.0, 1.6)
    last = _line(1.6, 2.0, [(1.6, 2.0)], 1.0, 2.3 + tail)
    result = pacing.retime(audio, Alignment([first, last], 1.0, 2), [0.16, 0.45], [1, 1], target_wpm=0)
    assert (result.end_db > 20) if ends_loud else (result.end_db < -20)


def test_lines_run_together_by_the_recognizer_are_cut_in_the_pause_between_them() -> None:
    # Line 1 ends at 1.2 s, then a 0.4 s pause, then "Wait", a longer dramatic pause, and the
    # rest of line 2. The recognizer ends line 1 at 1.0 s and stretches "Wait" over the pause.
    audio = np.concatenate([_silence(0.3), _tone(0.9), _silence(0.4), _tone(0.3), _silence(0.7), _tone(0.4), _silence(0.3)])
    first = _line(0.3, 1.0, [(0.3, 1.0)], 0.0, 1.0)
    second = _line(1.0, 3.0, [(1.0, 1.95), (2.6, 3.0)], 1.0, 3.3)
    result = pacing.retime(audio, Alignment([first, second], 1.0, 2), [0.16, 0.45], [1, 2], target_wpm=0)
    (s0, _e0, p0, _w0), (s1, _e1, p1, _w1) = result.lines
    assert p0 - s0 == pytest.approx(pacing.LEAD_IN + 0.9 + pacing.TAIL, abs=0.02)  # all of line 1, no "Wait"
    # "Wait", the dramatic pause shortened to 0.18 s, and the rest: nothing of line 1.
    assert p1 - s1 == pytest.approx(pacing.LEAD_IN + 0.3 + pacing.SHORT_SILENCE + 0.4 + pacing.TAIL, abs=0.02)


def test_every_sound_of_the_take_is_used_once() -> None:
    # Line 1's last word was not heard and is placed up to line 2; the voice ran the lines together.
    audio = np.concatenate([_silence(0.3), _tone(0.5), _silence(0.2), _tone(1.2), _silence(0.3)])
    first = _line(0.3, 1.5, [(0.3, 0.8), (0.8, 1.5)], 0.0, 1.6)
    second = _line(1.6, 2.2, [(1.6, 2.2)], 0.8, 2.5)
    result = pacing.retime(audio, Alignment([first, second], 1.0, 2), [0.16, 0.45], [2, 1], target_wpm=0)
    assert result.speech_seconds == pytest.approx(pacing.LEAD_IN + 1.9 + pacing.TAIL, abs=0.02)


SCRIPT = [
    "Stop scrolling if you are a computer science major applying to internships.",
    "This new grad offer pays a lot more than you think it does. Guess the company.",
    "Wrong answers only: what does that title actually stand for?",
]


def _take(heard: list[tuple[str, float, float]], seconds: float) -> np.ndarray:
    """Speech (a tone) under every recognized word, silence elsewhere."""

    audio = _silence(seconds)
    for _text, start, end in heard:
        a, b = int(start * RATE), int(end * RATE)
        audio[a:b] = _tone(1.0)[: b - a]
    return audio


def _words(text: str, start: float) -> list[tuple[str, float, float]]:
    return [(f" {word}", start + index * 0.3, start + index * 0.3 + 0.25) for index, word in enumerate(text.split())]


def _retime_take(heard: list[tuple[str, float, float]], seconds: float, audio: np.ndarray | None = None):
    alignment = align_lines(SCRIPT, heard, audio_seconds=seconds)
    audio = _take(heard, seconds) if audio is None else audio
    return pacing.retime(audio, alignment, [0.16, 0.10, 0.45], [12, 16, 10], target_wpm=0)


def test_a_take_that_skipped_a_closing_sentence_is_not_used() -> None:
    heard = _words(SCRIPT[0], 0.0) + _words(SCRIPT[1].replace(" Guess the company.", ""), 4.2) + _words(SCRIPT[2], 9.0)
    with pytest.raises(AlignmentError, match="line 2 of 3 is missing 3 words"):
        _retime_take(heard, 12.4)


def test_a_take_that_skipped_an_opening_phrase_is_not_used() -> None:
    rest = SCRIPT[2].replace("Wrong answers only: ", "")
    heard = _words(SCRIPT[0], 0.0) + _words(SCRIPT[1], 4.2)
    with pytest.raises(AlignmentError, match="line 3 of 3 is missing 3 words"):
        _retime_take(heard + _words(rest, 9.6), 12.4)
    # The recognizer may also write a stray word over the silence where the phrase was.
    audio = _take(heard + _words(rest, 9.6), 12.4)
    with pytest.raises(AlignmentError, match="line 3 of 3 is missing 3 words"):
        _retime_take(heard + [(" Some", 9.1, 9.5)] + _words(rest, 9.6), 12.4, audio)


def test_a_misheard_phrase_with_speech_under_it_is_kept() -> None:
    heard = _words(SCRIPT[0], 0.0) + _words(SCRIPT[1], 4.2)
    heard += _words(SCRIPT[2].replace("Wrong answers", "Ron answer is"), 9.3)
    result = _retime_take(heard, 13.0)
    assert len(result.lines) == 3
