import importlib.util

import numpy as np
import pytest

from app.config import Settings
from app.media import align
from app.media.align import AlignmentError, align_lines, canonical_tokens


def _heard(spec: list[tuple[str, float]], word_seconds: float = 0.25) -> list[tuple[str, float, float]]:
    """(" word", start) pairs -> recognized words with an end time."""

    return [(f" {text}", start, start + word_seconds) for text, start in spec]


def _sequence(words: list[str], start: float, step: float = 0.3) -> list[tuple[str, float]]:
    return [(word, start + index * step) for index, word in enumerate(words)]


def test_normalization_agrees_on_money_numbers_and_acronyms() -> None:
    same = [
        ("$185K", "a hundred eighty-five K"),
        ("$185K", "$185,000"),
        ("S.W.E.", "SWE"),
        ("S W E", "swe"),
        ("2 a.m.", "2am"),
        ("2 AM", "two a.m."),
        ("$61.90/hr", "sixty-one ninety an hour"),
        ("92%", "ninety-two percent"),
        ("résumé", "resume"),
        ("the 8th", "the eighth"),
    ]
    for left, right in same:
        assert [t for t in canonical_tokens(left) if t != "dollars"] == [t for t in canonical_tokens(right) if t != "dollars"], (left, right)
    assert canonical_tokens("Leet code at 2 a.m.") == canonical_tokens("LeetCode at 2AM") == ["leetcode", "at", "two", "am"]


def test_money_word_gets_the_span_of_its_spoken_words() -> None:
    lines = ["This offer pays $185K a year.", "Guess the company."]
    heard = _heard(_sequence(["This", "offer", "pays", "a", "hundred", "eighty-five", "K", "a", "year."], 0.5))
    heard += _heard(_sequence(["Guess", "the", "company."], 4.0))
    result = align_lines(lines, heard, audio_seconds=6.0)
    money = result.lines[0].words[3]
    assert money == pytest.approx((1.4, 2.55))  # from "a" (1.4 s) to the end of "K"
    assert result.lines[0].start == pytest.approx(0.5) and result.lines[1].start == pytest.approx(4.0)
    assert result.matched == 1.0


def test_whisper_continuation_pieces_are_joined() -> None:
    heard = [(" It", 0.0, 0.2), (" pays", 0.2, 0.5), (" $185", 0.5, 0.9), ("K.", 0.9, 1.3)]
    result = align_lines(["It pays $185K."], heard)
    assert result.lines[0].words[2] == pytest.approx((0.5, 1.3))
    assert result.matched == 1.0


def test_skipped_word_is_interpolated_between_neighbours() -> None:
    line = "Wait for number one, it's the one recruiters hate."
    spoken = [("Wait", 0.0), ("for", 0.3), ("one,", 1.2), ("it's", 1.5), ("the", 1.8), ("one", 2.1), ("recruiters", 2.4), ("hate.", 2.7)]
    result = align_lines([line], _heard(spoken))  # "number" was not heard
    words = result.lines[0].words
    assert words[1][1] <= words[2][0] <= words[2][1] <= words[3][0]
    assert words[2] == pytest.approx((0.55, 1.2))
    assert result.matched == pytest.approx(8 / 9)


def test_misheard_word_keeps_its_audio() -> None:
    line = "Wrong answers only: what does it actually stand for?"
    heard = _heard(_sequence(line.split(), 0.0))
    heard[0] = (" Ron", 0.0, 0.25)
    result = align_lines([line], heard)
    assert result.lines[0].words[0] == pytest.approx((0.0, 0.25))


def test_spoken_style_note_before_the_script_is_ignored() -> None:
    prefix = "Read this as a fast creator."
    heard = _heard(_sequence(["Read", "this", "as", "a", "fast", "creator."], 0.0))
    heard += _heard(_sequence(["Stop", "scrolling", "now."], 3.0))
    result = align_lines(["Stop scrolling now."], heard, prefix=prefix)
    assert result.lines[0].start == pytest.approx(3.0)
    assert result.lines[0].before == pytest.approx(1.75)  # end of the spoken note: cuts stay after it


def test_missing_line_raises() -> None:
    heard = _heard(_sequence(["First", "line", "here."], 0.0))
    with pytest.raises(AlignmentError, match="line 2"):
        align_lines(["First line here.", "Second line never spoken."], heard)


def test_too_few_words_heard_raises() -> None:
    lines = ["one two three four five six seven eight nine ten"]
    heard = _heard(_sequence(["one", "two", "three", "four", "x", "y", "z", "q", "r", "s"], 0.0))
    with pytest.raises(AlignmentError):
        align_lines(lines, heard)


def test_implausible_line_length_raises() -> None:
    heard = _heard([("Okay", 0.0), ("then.", 9.0)])
    with pytest.raises(AlignmentError, match="implausible"):
        align_lines(["Okay then."], heard)


def test_aligner_never_downloads(tmp_path, monkeypatch) -> None:
    settings = Settings(_env_file=None, whisper_model_dir=tmp_path / "models")
    if importlib.util.find_spec("faster_whisper") is not None:
        import faster_whisper.utils as utils

        real = utils.download_model

        def offline_only(*args, **kwargs):
            assert kwargs.get("local_files_only") is True
            return real(*args, **kwargs)

        monkeypatch.setattr(utils, "download_model", offline_only)
    assert align.aligner_available(settings) is False
    with pytest.raises(AlignmentError):
        align.transcribe([0.0] * 100, 24000, settings)


def test_real_model_transcribes_speech_when_available(tmp_path) -> None:
    """Runs only where the aligner model and Kokoro are installed (never downloads)."""

    pytest.importorskip("faster_whisper")
    settings = Settings()
    if not align.aligner_available(settings):
        pytest.skip("speech aligner model not downloaded")
    from app.media.voice import _load_kokoro, kokoro_available, kokoro_paths

    if not kokoro_available(settings):
        pytest.skip("Kokoro not installed")
    model, voices = kokoro_paths(settings)
    samples, rate = _load_kokoro(str(model), str(voices)).create("Stop scrolling if you are a CS major.", voice="af_heart", speed=1.0, lang="en-us")
    words = align.transcribe(samples, rate, settings)
    result = align_lines(["Stop scrolling if you are a CS major."], words, audio_seconds=len(samples) / rate)
    assert result.matched >= 0.85


def test_hundreds_amounts_match_the_digits_the_recognizer_writes() -> None:
    # The voice says "$4,500" as "forty-five hundred"; the recognizer writes "$4,500".
    assert canonical_tokens("forty-five hundred") == canonical_tokens("4,500") == ["four", "thousand", "five", "hundred"]
    assert canonical_tokens("fifteen hundred") == canonical_tokens("1500")
    assert canonical_tokens("five hundred") == ["five", "hundred"]
    lines = ["The stipend is $4,500/mo.", "Plus a $1,500 bonus."]
    heard = _heard(_sequence(["The", "stipend", "is", "$4,500", "a", "month."], 0.0))
    heard += _heard(_sequence(["Plus", "a", "$1,500", "bonus."], 2.5))
    result = align_lines(lines, heard, audio_seconds=4.0)
    assert result.matched == 1.0
    assert result.lines[0].words[3] == pytest.approx((0.9, 1.75))  # "$4,500/mo" spans "$4,500 a month."


def test_plus_amounts_match() -> None:
    lines = ["Four roles pay $45+/hr."]
    result = align_lines(lines, _heard(_sequence(["Four", "roles", "pay", "45", "plus", "an", "hour."], 0.0)))
    assert result.matched == 1.0


def test_a_word_heard_with_an_extra_token_keeps_its_whole_span() -> None:
    # "the eight." heard as "the 8%.": the line's last word lasts until the recognized word ends.
    lines = ["Here's how to be the eight.", "Wait for number one."]
    heard = _heard(_sequence(["Here's", "how", "to", "be", "the"], 0.0)) + [(" 8%.", 1.5, 2.1)]
    heard += _heard(_sequence(["Wait", "for", "number", "one."], 2.6))
    first, second = align_lines(lines, heard, audio_seconds=4.0).lines
    assert first.words[-1] == pytest.approx((1.5, 2.1)) and first.end == pytest.approx(2.1)
    assert first.after == pytest.approx(2.6) and second.before == pytest.approx(2.1)


def test_words_the_recognizer_invented_over_silence_do_not_bound_a_line() -> None:
    lines = ["Send this to a friend.", "Then follow for more."]
    heard = _heard(_sequence(["Send", "this", "to", "a", "friend."], 0.0)) + [(" Um,", 1.8, 1.9)]
    heard += _heard(_sequence(["Then", "follow", "for", "more."], 2.5))
    heard += _heard(_sequence(["See", "you", "next", "time."], 4.0))  # an invented sign-off
    first, second = align_lines(lines, heard, audio_seconds=6.0).lines
    assert first.after == pytest.approx(2.5) and second.before == pytest.approx(1.45)
    assert second.after == pytest.approx(6.0)  # the end of the take


def test_runs_of_words_not_heard_as_written_are_reported() -> None:
    lines = [
        "Stop scrolling if you are a computer science major applying to internships.",
        "Wrong answers only: what does that title actually stand for?",
        "Send this to the friend who is still grinding at two in the morning.",
    ]
    heard = _heard(_sequence(lines[0].split(), 0.0))
    # The opening phrase came back as one stray word, and "for" was not heard at all.
    heard += [(" Some", 4.0, 4.4)] + _heard(_sequence(["what", "does", "that", "title", "actually", "stand"], 4.6))
    heard += _heard(_sequence(lines[2].split(), 7.0))
    result = align_lines(lines, heard, audio_seconds=12.0)
    assert result.lines[0].missing == [] and result.lines[2].missing == []
    stray, unheard = result.lines[1].missing
    assert stray == pytest.approx((4.0, 4.4, 3))
    assert unheard[2] == 1 and unheard[0] == pytest.approx(6.35)


def test_recognizer_searches_several_readings(monkeypatch) -> None:
    # Greedy decoding sometimes skips a whole line at a 30 s window edge.
    calls = []

    class Word:
        word, start, end = " Okay", 0.1, 0.4

    class Segment:
        words = [Word()]

    class Model:
        def transcribe(self, audio, **options):
            calls.append(options)
            return iter([Segment()]), None

    monkeypatch.setattr(align, "_load", lambda settings: Model())
    words = align.transcribe(np.zeros(24000, dtype=np.float32), 24000, Settings(_env_file=None))
    assert words == [(" Okay", 0.1, 0.4)]
    assert calls[0]["beam_size"] == 5 and calls[0]["word_timestamps"] is True
