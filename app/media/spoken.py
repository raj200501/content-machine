"""How on-screen text is read aloud, shared by every voice engine.

Captions show the script as written ("$185K", "LeetCode", "2 a.m."); the voice
reads a spoken form of each word, the way a creator would say it ("a hundred
eighty-five K", "leet code", "2 AM"). Gemini and Kokoro use the same rules, so
a reel sounds the same whichever engine voiced it. Only spelled-out acronyms
differ: Kokoro pauses long on dotted letters, so it gets spaced ones.

``spoken_words`` keeps a one-to-one map from caption words to spoken text,
which lets the aligner put every caption word back on the audio.
"""

from __future__ import annotations

import re

_ONES = (
    "zero one two three four five six seven eight nine ten eleven twelve thirteen "
    "fourteen fifteen sixteen seventeen eighteen nineteen"
).split()
_TENS = ("", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety")
_SCALES = ((10**9, "billion"), (10**6, "million"), (1000, "thousand"))


def number_words(n: int) -> str:
    """185 -> 'one hundred eighty-five' (American style, no 'and')."""

    if n < 0:
        return "minus " + number_words(-n)
    if n < 20:
        return _ONES[n]
    if n < 100:
        tens, rest = divmod(n, 10)
        return _TENS[tens] + (f"-{_ONES[rest]}" if rest else "")
    if n < 1000:
        hundreds, rest = divmod(n, 100)
        return f"{_ONES[hundreds]} hundred" + (f" {number_words(rest)}" if rest else "")
    for size, name in _SCALES:
        if n >= size:
            head, rest = divmod(n, size)
            return f"{number_words(head)} {name}" + (f" {number_words(rest)}" if rest else "")
    return str(n)


def _say_amount(value: str, scaled: bool) -> str:
    """'185' -> 'a hundred eighty-five', '61.90' -> 'sixty-one ninety', '1,500' -> 'fifteen hundred'."""

    whole_text, _, decimals = value.replace(",", "").partition(".")
    whole = int(whole_text or 0)
    if 1100 <= whole < 10000 and whole % 100 == 0 and whole % 1000:
        words = f"{number_words(whole // 100)} hundred"
    else:
        words = number_words(whole)
    words = re.sub(r"^one (hundred|thousand)", r"a \1", words)
    if decimals and int(decimals):
        if len(decimals) == 2 and not scaled:  # pay: $61.90 -> sixty-one ninety, $61.05 -> sixty-one oh five
            cents = int(decimals)
            words += f" oh {_ONES[cents]}" if cents < 10 else f" {number_words(cents)}"
        else:  # $62.5K -> sixty-two point five K
            words += " point " + " ".join(_ONES[int(digit)] for digit in decimals)
    return words


_CURRENCY = {"$": "dollars", "£": "pounds", "€": "euros"}
# Dollar prefixes the pay pipeline writes ("CA$120K/yr", "A$95K/yr"); US$ reads like $.
_DOLLAR_COUNTRY = {"US": "", "CA": "Canadian", "C": "Canadian", "AU": "Australian", "A": "Australian"}
_UNITS = {
    "hr": "an hour", "h": "an hour", "hour": "an hour",
    "mo": "a month", "month": "a month",
    "yr": "a year", "year": "a year",
    "wk": "a week", "week": "a week",
}
_PREFIX = r"(?:\b(US|CA|AU|C|A)(?=\$))?"
_AMOUNT = r"(\d[\d,]*(?:\.\d+)?)([kKmM](?![a-zA-Z]))?"
# Groups: dollar prefix, currency, low, low scale, high, high scale, "+", unit.
_MONEY = re.compile(
    rf"{_PREFIX}([$£€]){_AMOUNT}(?:\s*(?:–|—|-|to)\s*(?:(?:US|CA|AU|C|A)(?=\$))?[$£€]?{_AMOUNT})?(\+)?"
    r"(?:/(hr|h|hour|mo|month|yr|year|wk|week)\b)?"
)
_MONEY_START = re.compile(r"(?:US|CA|AU|C|A)?[$£€]\d")


def _speak_money(match: re.Match) -> str:
    """'$185K' -> 'a hundred eighty-five K', 'CA$58/hr' -> 'fifty-eight Canadian an hour', '$45+/hr' -> 'forty-five plus an hour'."""

    prefix, currency, low, low_scale, high, high_scale, plus, unit = match.groups()
    scale = (high_scale or low_scale or "").lower()
    spoken = _say_amount(low, bool(scale))
    if high:
        spoken += f" to {_say_amount(high, bool(scale))}"
    if currency == "$":
        spoken += {"k": " K", "m": " million"}.get(scale, "")
        country = _DOLLAR_COUNTRY.get(prefix or "", "")
        if country:
            spoken += f" {country}"
        if scale != "k" and not unit:
            spoken += " dollars"
    else:
        spoken += {"k": " thousand", "m": " million"}.get(scale, "") + f" {_CURRENCY[currency]}"
    if plus:
        spoken += " plus"
    if unit:
        spoken += f" {_UNITS[unit.lower()]}"
    return spoken


_ACRONYMS = {
    # Gemini reads dotted letters cleanly ("SWE" alone comes out as "swee").
    "gemini": {"SWE": "S.W.E.", "OA": "O.A."},
    # Kokoro adds a long pause per dot, so it gets spaced letters. "OA" stays as
    # written: Kokoro already says the letters, while "O A" turns into "oh uh".
    "kokoro": {"SWE": "S W E", "ML": "M L", "AI": "A I", "PM": "P M", "SRE": "S R E"},
}
_DETERMINERS = {"your", "my", "a", "the", "this", "that", "his", "her", "their"}
_TIME_NUMBER = re.compile(r"^\d{1,2}(?::\d{2})?$")
_MERIDIEM = re.compile(r"^([aApP])\.?[mM]\.?(\W*)$")
_RANGE_DASH = {"–", "—", "-", "to"}


def _bare(word: str) -> str:
    return re.sub(r"[^\w]", "", word).lower()


def _word(word: str, previous: str, engine: str) -> str:
    value = _MONEY.sub(_speak_money, word)
    for acronym, spoken in _ACRONYMS.get(engine, _ACRONYMS["gemini"]).items():
        value = re.sub(rf"\b{acronym}\b", spoken, value)
    value = re.sub(r"\b(\d{1,2}(?::\d{2})?)([aApP])\.?[mM]\b", lambda m: f"{m.group(1)} {m.group(2).upper()}M", value)
    value = re.sub(r"(?i)\bleetcode\b", "leet code", value)
    value = re.sub(r"\bNYC\b", "New York City", value)
    value = value.replace("&", " and ")
    bare = _bare(word)
    if bare in {"resume", "resumes"} and (_bare(previous) in _DETERMINERS or re.match(r"^[\"“']", word)):
        # The noun, not the verb: "your résumé", 'Comment "résumé"'.
        value = re.sub(r"(?i)\b(r)esume", lambda m: f"{m.group(1)}ésumé", value)
    return value


def spoken_words(text: str, engine: str = "gemini") -> list[str]:
    """The spoken form of each whitespace-separated word of ``text``.

    A word read together with the one before it (the dash and second amount in
    "$47 – $58/hr") maps to an empty string, so the list always has one entry
    per caption word.
    """

    words = text.split()
    out: list[str] = []
    index = 0
    while index < len(words):
        word = words[index]
        previous = words[index - 1] if index else ""
        # "$47 – $58/hr" written with spaces is one amount.
        if index + 2 < len(words) and _MONEY_START.match(word) and words[index + 1] in _RANGE_DASH:
            joined = " ".join(words[index : index + 3])
            match = _MONEY.match(joined)
            if match and match.group(5) and match.end() > len(word) + len(words[index + 1]) + 2:
                out += [_speak_money(match) + joined[match.end() :], "", ""]
                index += 3
                continue
        # "2 a.m." -> "2 AM"
        meridiem = _MERIDIEM.match(words[index + 1]) if index + 1 < len(words) else None
        if meridiem and _TIME_NUMBER.match(word):
            following = words[index + 2] if index + 2 < len(words) else ""
            ends_sentence = words[index + 1].endswith(".") and (not following or following[:1].isupper())
            tail = meridiem.group(2) or ("." if ends_sentence else "")
            out += [word, f"{meridiem.group(1).upper()}M{tail}"]
            index += 2
            continue
        out.append(_word(word, previous, engine))
        index += 1
    return out


def spoken_text(text: str, engine: str = "gemini") -> str:
    """The line as the voice should say it."""

    return re.sub(r"\s+", " ", " ".join(part for part in spoken_words(text, engine) if part)).strip()
