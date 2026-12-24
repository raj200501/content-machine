"""Put every caption word on a one-take voiceover.

Gemini voices a whole script in one take, so line and word times have to be
recovered from the audio. A small local speech recognizer (faster-whisper,
``base.en`` in int8 on the CPU) transcribes the take with word timestamps.
Recognized words are matched to the script's spoken words with difflib after
both sides are normalized the same way ("$185K", "a hundred eighty-five K" and
"185,000" all become "one hundred eighty five thousand"), and each caption word
gets the time of the audio it matched. Words the recognizer missed get times
interpolated from their neighbours.

The result is checked before it is used: every line found, lines in order,
most words heard, plausible line lengths. Anything off raises AlignmentError
and the reel is voiced with Kokoro instead.

The model is only ever loaded from ``WHISPER_MODEL_DIR``; ``fetch_model`` (the
``fetch-whisper`` command) is the one place that downloads it.
"""

from __future__ import annotations

import importlib.util
import logging
import math
import os
import re
import shutil
import time
import unicodedata
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from pathlib import Path

import numpy as np

from app.config import Settings
from app.media.spoken import number_words, spoken_words

LOG = logging.getLogger(__name__)

WHISPER_RATE = 16000
BEAM_SIZE = 5  # greedy decoding sometimes skips a whole line at a 30 s window edge; beam 5 has not
MIN_MATCHED = 0.85  # share of the script's spoken words that must be heard
LINE_MIN_HEARD = 0.4  # share of each line's words that must be heard
SECONDS_PER_TOKEN = 1 / 3.0  # rough speaking time per spoken word, for sanity checks
MODEL_FILES = ("model.bin", "config.json", "tokenizer.json")

_MODELS: dict[tuple[str, int], object] = {}


class AlignmentError(RuntimeError):
    """Why an alignment was rejected; never contains script text."""


@dataclass
class LineTiming:
    start: float
    end: float
    words: list[tuple[float, float]]  # one (start, end) per caption word
    before: float  # where the previous recognized speech ends (cuts must not go earlier)
    after: float  # where the next recognized speech starts (cuts must not go later)
    # (start, end, spoken words) of each run of caption words the recognizer did not hear
    # as written; their times are guesses, so pacing checks there is speech under them.
    missing: list[tuple[float, float, int]] = field(default_factory=list)


@dataclass
class Alignment:
    lines: list[LineTiming]
    matched: float  # share of the script's spoken words that were heard
    tokens: int  # spoken words in the script


# ---------------------------------------------------------- normalization --

_ORDINALS = {"one": "first", "two": "second", "three": "third", "five": "fifth", "eight": "eighth", "nine": "ninth", "twelve": "twelfth"}
# Both sides are canonicalized, so a pair here only ever makes two spellings match. The letter
# answers of a quiz ("It's C.") come back as the words they sound like ("at sea").
_SAME = {"ok": "okay", "k": "thousand", "vs": "versus", "see": "c", "sea": "c", "be": "b", "bee": "b", "dee": "d"}
_PAIRS = {
    ("leet", "code"): "leetcode",
    ("lead", "code"): "leetcode",  # common mishearings of "leet code"
    ("leak", "code"): "leetcode",
    ("lee", "code"): "leetcode",
    ("leap", "code"): "leetcode",
    ("a", "m"): "am",
    ("p", "m"): "pm",
    ("per", "cent"): "percent",
}
_SCALE_WORDS = {"hundred", "thousand", "million", "billion"}
# The voice says "$4,500" as "forty-five hundred"; the recognizer writes 4,500.
_HUNDREDS = {tuple(number_words(n).replace("-", " ").split()): n * 100 for n in range(11, 100) if n % 10}


def _ordinal(n: int) -> str:
    words = number_words(n).replace("-", " ").split()
    last = words[-1]
    if last in _ORDINALS:
        last = _ORDINALS[last]
    elif last.endswith("y"):
        last = last[:-1] + "ieth"
    else:
        last += "th"
    return " ".join(words[:-1] + [last])


def _cents(value: str) -> str:
    cents = int(value)
    if cents == 0:
        return ""
    return f"oh {number_words(cents)}" if cents < 10 else number_words(cents)


def _integer(match: re.Match) -> str:
    digits = match.group(0).replace(",", "")
    return f" {number_words(int(digits))} " if digits else match.group(0)


def normalize_tokens(text: str) -> list[str]:
    """Lowercase words with numbers, money, times and acronyms in one canonical form."""

    s = "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))
    s = s.replace("’", "'").replace("‘", "'")
    s = re.sub(r"\$?(\d[\d,]*(?:\.\d+)?)\s?[kK]\b", r"\1 thousand", s)
    s = re.sub(r"\$?(\d[\d,]*(?:\.\d+)?)[mM]\b", r"\1 million", s)
    s = re.sub(r"\$(\d[\d,]*(?:\.\d+)?)", r"\1 dollars", s)
    s = re.sub(r"(\d)\s?%", r"\1 percent", s)
    s = s.replace("+", " plus ")  # "$45+/hr" is said "forty-five plus an hour"
    s = re.sub(r"/(hr|h|hour)\b", " an hour", s)
    s = re.sub(r"/(mo|month)\b", " a month", s)
    s = re.sub(r"/(yr|year)\b", " a year", s)
    s = re.sub(r"\b([aApP])\.?\s?[mM]\b\.?", lambda m: f" {m.group(1).lower()}m ", s)
    s = re.sub(r"(\d+)(st|nd|rd|th)\b", lambda m: f" {_ordinal(int(m.group(1)))} ", s)
    s = re.sub(r"(\d)([a-zA-Z])", r"\1 \2", s)
    s = re.sub(r"([a-zA-Z])(\d)", r"\1 \2", s)
    # Spelled acronyms: "S.W.E.", "S-W-E" and "S W E" all become "SWE".
    s = re.sub(r"\b(?:[A-Z][.\- ]\s?)+[A-Z]\b\.?", lambda m: re.sub(r"[^A-Z]", "", m.group(0)), s)
    s = re.sub(r"\b(\d{1,2}):(\d{2})\b", lambda m: f" {number_words(int(m.group(1)))} {_cents(m.group(2))} ", s)
    s = re.sub(r"(\d[\d,]*)\.(\d\d)\b", lambda m: f" {m.group(1)} {_cents(m.group(2))} ", s)  # 61.90 -> 61 ninety
    s = re.sub(r"(\d[\d,]*)\.(\d+)", lambda m: f" {m.group(1)} point " + " ".join(number_words(int(d)) for d in m.group(2)) + " ", s)
    s = re.sub(r"\d[\d,]*", _integer, s)
    s = s.lower().replace("-", " ").replace("—", " ").replace("–", " ")
    s = re.sub(r"[^a-z0-9' ]", " ", s)
    return [token for token in (word.strip("'") for word in s.split()) if token]


def _hundreds(tokens: list[str], index: int) -> tuple[int, int] | None:
    """'forty five hundred' at ``index`` -> (4500, tokens used)."""

    for size in (2, 1):
        words = tuple(tokens[index : index + size])
        if len(words) == size and words in _HUNDREDS and tokens[index + size : index + size + 1] == ["hundred"]:
            return _HUNDREDS[words], size + 1
    return None


def _canonical(tokens: list[str]) -> list[tuple[str, int, int]]:
    """Merge known spellings across tokens; each result keeps the [first, last] source index."""

    out: list[tuple[str, int, int]] = []
    index = 0
    while index < len(tokens):
        found = _hundreds(tokens, index)
        if found:  # "forty five hundred" -> "four thousand five hundred"
            value, used = found
            out += [(word, index, index + used - 1) for word in number_words(value).split()]
            index += used
            continue
        token = tokens[index]
        following = tokens[index + 1] if index + 1 < len(tokens) else ""
        merged = _PAIRS.get((token, following))
        if merged:
            out.append((merged, index, index + 1))
            index += 2
            continue
        if token == "a" and following in _SCALE_WORDS:
            token = "one"  # "a hundred" == "one hundred"
        out.append((_SAME.get(token, token), index, index))
        index += 1
    return out


def canonical_tokens(text: str) -> list[str]:
    """The tokens of ``text`` exactly as the matcher compares them."""

    return [token for token, _first, _last in _canonical(normalize_tokens(text))]


def reference_tokens(texts: list[str], prefix: str = "") -> list[tuple[str, int, int]]:
    """(token, line, word) for the text sent to the voice; the prefix is line -1."""

    raw: list[tuple[str, int, int]] = [(token, -1, -1) for token in normalize_tokens(prefix)]
    for line_index, text in enumerate(texts):
        for word_index, part in enumerate(spoken_words(text, "gemini")):
            raw += [(token, line_index, word_index) for token in normalize_tokens(part)]
    return [(token, raw[first][1], raw[first][2]) for token, first, _last in _canonical([item[0] for item in raw])]


def _heard(words: list[tuple[str, float, float]]) -> list[tuple[str, float, float, int]]:
    """(token, start, end, recognized word number) from recognized words."""

    joined: list[tuple[str, float, float]] = []
    for text, start, end in words:
        if joined and text and not text[0].isspace():  # a continuation piece, e.g. " $185" + ",000"
            previous = joined[-1]
            joined[-1] = (previous[0] + text, previous[1], float(end))
        else:
            joined.append((text, float(start), float(end)))
    raw: list[tuple[str, float, float, int]] = []
    for number, (text, start, end) in enumerate(joined):
        tokens = normalize_tokens(text)
        if not tokens:
            continue
        weights = [len(token) + 1 for token in tokens]
        total = float(sum(weights))
        cursor = float(start)
        for token, weight in zip(tokens, weights):
            span = (float(end) - float(start)) * weight / total
            raw.append((token, cursor, cursor + span, number))
            cursor += span
    return [(token, raw[first][1], raw[last][2], raw[last][3]) for token, first, last in _canonical([item[0] for item in raw])]


def heard_tokens(words: list[tuple[str, float, float]]) -> list[tuple[str, float, float]]:
    """(token, start, end) from recognized words; multi-token words share their span."""

    return [(token, start, end) for token, start, end, _number in _heard(words)]


# -------------------------------------------------------------- alignment --


def _fill_gaps(spans: list[list[float] | None], words: list[str], before: float, after: float) -> list[tuple[float, float]]:
    """Give words the recognizer missed a time between their heard neighbours."""

    weights = [max(len(re.sub(r"\W", "", word)), 1) for word in words]
    estimate = [0.05 + 0.065 * weight for weight in weights]
    known = [index for index, span in enumerate(spans) if span is not None]
    first, last = known[0], known[-1]
    # Words before the first heard word, placed backwards from it.
    room = max(spans[first][0] - before, 0.0)
    need = sum(estimate[:first])
    scale = min(1.0, room / need) if need else 1.0
    cursor = spans[first][0]
    for index in range(first - 1, -1, -1):
        spans[index] = [cursor - estimate[index] * scale, cursor]
        cursor -= estimate[index] * scale
    # Words after the last heard word, placed forwards.
    room = max(after - spans[last][1], 0.0)
    need = sum(estimate[last + 1 :])
    scale = min(1.0, room / need) if need else 1.0
    cursor = spans[last][1]
    for index in range(last + 1, len(spans)):
        spans[index] = [cursor, cursor + estimate[index] * scale]
        cursor += estimate[index] * scale
    # Runs in the middle share the gap between their neighbours.
    for left, right in zip(known, known[1:]):
        if right - left < 2:
            continue
        start, end = spans[left][1], max(spans[right][0], spans[left][1])
        run = range(left + 1, right)
        total = float(sum(weights[index] for index in run))
        cursor = start
        for index in run:
            span = (end - start) * weights[index] / total
            spans[index] = [cursor, cursor + span]
            cursor += span
    timed: list[tuple[float, float]] = []
    previous = 0.0
    for span in spans:
        start = max(span[0], previous)
        end = max(span[1], start)
        timed.append((start, end))
        previous = start
    return timed


def _unheard_runs(unheard: list[bool], spoken: list[int], timed: list[tuple[float, float]]) -> list[tuple[float, float, int]]:
    """(start, end, spoken words) of each run of caption words not heard as written."""

    runs: list[tuple[float, float, int]] = []
    index = 0
    while index < len(unheard):
        if not unheard[index]:
            index += 1
            continue
        end = index
        while end < len(unheard) and unheard[end]:
            end += 1
        runs.append((timed[index][0], timed[end - 1][1], sum(spoken[index:end])))
        index = end
    return runs


def align_lines(
    texts: list[str],
    recognized: list[tuple[str, float, float]],
    prefix: str = "",
    audio_seconds: float | None = None,
) -> Alignment:
    """Times for every line and caption word of ``texts`` in the recognized audio."""

    reference = reference_tokens(texts, prefix)
    tokens_heard = _heard(recognized)
    heard = [(token, start, end) for token, start, end, _number in tokens_heard]
    if not heard:
        raise AlignmentError("nothing was recognized")
    end_of_audio = float(audio_seconds) if audio_seconds is not None else heard[-1][2]
    matcher = SequenceMatcher(None, [item[0] for item in reference], [item[0] for item in heard], autojunk=False)
    spans: dict[int, tuple[float, float]] = {}
    exact: set[int] = set()
    owner: dict[int, int] = {}  # heard token -> script line it belongs to
    matched_to: dict[int, int] = {}  # heard token -> reference token
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            for offset in range(i2 - i1):
                spans[i1 + offset] = heard[j1 + offset][1:]
                exact.add(i1 + offset)
                owner[j1 + offset] = reference[i1 + offset][1]
                matched_to[j1 + offset] = i1 + offset
        elif tag == "replace" and j2 - j1 <= 2 * (i2 - i1) + 2 and i2 - i1 <= 2 * (j2 - j1) + 2:
            # Misheard words: share the heard span among the expected words.
            start, end = heard[j1][1], heard[j2 - 1][2]
            weights = [len(reference[index][0]) + 1 for index in range(i1, i2)]
            total = float(sum(weights))
            cursor = start
            for index, weight in zip(range(i1, i2), weights):
                span = (end - start) * weight / total
                spans[index] = (cursor, cursor + span)
                cursor += span
            for j in range(j1, j2):
                middle = (heard[j][1] + heard[j][2]) / 2
                index = next((i for i in range(i1, i2) if spans[i][1] >= middle), i2 - 1)
                owner[j] = reference[index][1]
                matched_to[j] = index

    def word_end(j: int) -> int:
        """The last token of heard token j's recognized word, through tokens nothing matched.

        "the eight." heard as "the 8%.": "percent" matches nothing, and "eight" lasts
        until the recognized word ends.
        """

        while j + 1 < len(heard) and j + 1 not in owner and tokens_heard[j + 1][3] == tokens_heard[j][3]:
            j += 1
        return j

    script = [index for index, item in enumerate(reference) if item[1] >= 0]
    matched = sum(1 for index in script if index in exact) / max(len(script), 1)
    lines: list[LineTiming] = []
    for line_index, text in enumerate(texts):
        words = text.split()
        tokens = [index for index in script if reference[index][1] == line_index]
        heard_here = sum(1 for index in tokens if index in exact)
        if not words or heard_here < max(1, math.ceil(LINE_MIN_HEARD * len(tokens))):
            raise AlignmentError(f"line {line_index + 1} of {len(texts)} not found in the audio")
        word_spans: list[list[float] | None] = [None] * len(words)
        for index in tokens:
            if index in spans:
                word = reference[index][2]
                start, end = spans[index]
                current = word_spans[word]
                word_spans[word] = [start, end] if current is None else [min(current[0], start), max(current[1], end)]
        owned = [j for j, line in owner.items() if line == line_index]
        first, last = min(owned), max(owned)
        tail = word_end(last)
        if tail > last:
            last_word = word_spans[reference[matched_to[last]][2]]
            last_word[1] = max(last_word[1], heard[tail][2])
        # The neighbouring speech is the nearest word that matched the script: the recognizer
        # sometimes invents words over silence ("see you in the next video"), and a stray
        # word must not cut into this line.
        earlier = [j for j in owner if j < first]
        before = max([heard[j][2] for j in earlier] + [heard[word_end(max(earlier))][2]]) if earlier else 0.0
        after = min((heard[j][1] for j in owner if j > last), default=end_of_audio)
        # Words not heard as written: a dropped phrase can come back as one stray word
        # ("LeetCode, OA, system" -> "Some") that shares its span with the expected words.
        unheard = [not any(index in exact for index in tokens if reference[index][2] == word) for word in range(len(words))]
        timed = _fill_gaps(word_spans, words, before, after)
        spoken_per_word = [sum(1 for index in tokens if reference[index][2] == word) for word in range(len(words))]
        missing = _unheard_runs(unheard, spoken_per_word, timed)
        timing = LineTiming(timed[0][0], timed[-1][1], timed, before, after, missing)
        expected = max(len(tokens), 1) * SECONDS_PER_TOKEN
        length = timing.end - timing.start
        # Too short only counts where a word was not heard as written (missed, or heard as another
        # word): its time is a guess, or the time of a sound that may not be it, squeezed in where
        # speech may be missing. A line heard word for word is in the take; the recognizer's word
        # edges run tight on short, quick lines and on the last words of a take ("It's B." in
        # 0.18 s, "Did you call both?" in 0.4 s), and pacing moves each cut out to the real edges
        # of the sound (the last line may run to the end of the take).
        guessed = any(miss and count for miss, count in zip(unheard, spoken_per_word))
        too_short = length < max(0.2, 0.3 * expected) and guessed
        if too_short or length > 2.5 * expected + 1.0:
            raise AlignmentError(f"line {line_index + 1} has an implausible length ({length:.1f}s)")
        if lines and timing.start < lines[-1].end - 0.05:
            raise AlignmentError(f"line {line_index + 1} overlaps the line before")
        lines.append(timing)
    if matched < MIN_MATCHED:
        raise AlignmentError(f"only {matched:.0%} of the words were heard")
    return Alignment(lines, matched, len(script))


# ------------------------------------------------------------ recognizer --


def _model_dir(settings: Settings) -> Path:
    return Path(settings.whisper_model_dir).expanduser()


def _complete(path: Path) -> bool:
    return all((path / name).exists() for name in MODEL_FILES)


def local_model(settings: Settings) -> Path | None:
    """The downloaded model folder, found without touching the network."""

    direct = Path(settings.whisper_model).expanduser()
    if direct.is_dir():
        return direct if _complete(direct) else None
    if importlib.util.find_spec("faster_whisper") is None:
        return None
    try:
        from faster_whisper.utils import download_model

        path = Path(download_model(settings.whisper_model, local_files_only=True, cache_dir=str(_model_dir(settings))))
    except Exception:
        return None
    return path if _complete(path) else None


def aligner_available(settings: Settings) -> bool:
    return local_model(settings) is not None


def _load(settings: Settings):
    path = local_model(settings)
    if path is None:
        raise AlignmentError("speech model is not downloaded")
    threads = os.cpu_count() or 4
    key = (str(path), threads)
    if key not in _MODELS:
        from faster_whisper import WhisperModel

        logging.getLogger("faster_whisper").setLevel(logging.WARNING)
        _MODELS[key] = WhisperModel(str(path), device="cpu", compute_type="int8", cpu_threads=threads)
    return _MODELS[key]


def _resample(samples: np.ndarray, rate: int, target: int) -> np.ndarray:
    if rate == target or samples.size == 0:
        return samples.astype(np.float32)
    count = int(round(samples.size * target / rate))
    positions = np.linspace(0, samples.size - 1, count)
    return np.interp(positions, np.arange(samples.size), samples).astype(np.float32)


def transcribe(samples: np.ndarray, rate: int, settings: Settings, deadline: float | None = None) -> list[tuple[str, float, float]]:
    """Recognized words with start and end times (seconds)."""

    model = _load(settings)
    audio = _resample(np.asarray(samples, dtype=np.float32), rate, WHISPER_RATE)
    segments, _info = model.transcribe(
        audio,
        language="en",
        beam_size=BEAM_SIZE,
        word_timestamps=True,
        condition_on_previous_text=False,
        vad_filter=False,
    )
    words: list[tuple[str, float, float]] = []
    for segment in segments:  # decoding happens while iterating
        for word in segment.words or []:
            words.append((word.word, float(word.start), float(word.end)))
        if deadline is not None and time.monotonic() > deadline:
            raise AlignmentError("speech recognition ran out of time")
    return words


def fetch_model(settings: Settings) -> Path:
    """Download the model into WHISPER_MODEL_DIR (CI caches that folder).

    It downloads into a staging folder first and only moves complete files
    into place, so an interrupted download never leaves a broken cache behind.
    """

    found = local_model(settings)
    if found is not None:
        return found
    from faster_whisper.utils import download_model

    target = _model_dir(settings)
    staging = target.parent / f".{target.name}-download-{os.getpid()}"
    shutil.rmtree(staging, ignore_errors=True)
    staging.mkdir(parents=True, exist_ok=True)
    try:
        path = Path(download_model(settings.whisper_model, cache_dir=str(staging)))
        if not _complete(path):
            raise AlignmentError("downloaded model is incomplete")
        target.mkdir(parents=True, exist_ok=True)
        for entry in staging.iterdir():
            destination = target / entry.name
            if destination.exists():
                shutil.rmtree(destination, ignore_errors=True)
            shutil.move(str(entry), str(destination))
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    found = local_model(settings)
    if found is None:
        raise AlignmentError("model download did not complete")
    return found
