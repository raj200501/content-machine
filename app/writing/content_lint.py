"""Linter for the hand-written content libraries in app/writing/content/.

Each library is a JSON array of items for one reel format (the README in that
folder lists them). lint_item() returns what is wrong with one item as readable
"field: problem" strings; an empty list means the item can be published.
lint_library() lints a whole file, adds the checks that compare items (unique
ids, repeated headlines) and counts what is live. content_library.load() runs
the same checks, so an item that fails here never reaches a reel.

The rules, from the content schemas and the account's research:
- Shape: the fields each library needs, with the right types and allowed values,
  and no unknown keys (a typo like "retierd" would otherwise keep an item live).
- Ids: kebab-case, at most 40 characters, unique in the file, no ':' (hook ids
  are fmt:<format>:<id>). Retired items keep their ids, so an id is never reused.
  Hand-written ids never start with "g-", the prefix of generated items.
- Fit: first-frame text <= 40 characters on 2 lines of 20; card lines <= 40;
  poll options 1-25 characters, 2-4 of them; poll questions <= 60; comment
  prompts <= 80; explanations and answers <= 90; resume bullets <= 60; the
  rewrite <= 70 with a number; spoken lines <= 14 words. Fields the schemas
  leave open get a generous bound so nothing runs off the frame.
- Hooks: check_hook().
- Engagement: exactly one mechanic, a native poll or a comment prompt that asks
  a real question (a code puzzle's question and options are its poll), and one
  send line that starts "Send this to" and names who it is for. No other asks
  anywhere in the item.
- Safety and truth: no emoji or invisible characters, no links outside
  "source", no engagement bait or promises the system can't keep, no profanity,
  no real company names in skits, takes and examples, no stock statistics; skits
  start with "POV:", takes are marked as opinions, resumes are labeled examples,
  and checkable claims say how they were checked.
- Code puzzles really run (run_puzzle) and must print the marked answer.
"""

from __future__ import annotations

import ast
import json
import os
import re
import subprocess
import sys
import tempfile
import textwrap
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from app.writing.libraries import HACKS

KINDS = ("pov_memes", "code_puzzles", "hot_takes", "resume_spot", "answer_abc", "hacks_v2", "playbooks")

# Fields every item needs, as in the schema examples.
FIELDS = {
    "pov_memes": ("id", "topic", "first_frame_text", "phone_ui", "lines", "payoff", "engagement", "send_line",
                  "audio_mood"),
    "code_puzzles": ("id", "language", "concept", "code", "question", "options", "answer_index", "explain",
                     "difficulty", "send_line"),
    "hot_takes": ("id", "first_frame_text", "lines", "payoff", "engagement", "send_line", "opinion"),
    "resume_spot": ("id", "role_context", "bullets", "weak_index", "why_weak", "rewrite", "engagement", "send_line"),
    "answer_abc": ("id", "question", "answers", "best", "why", "traps", "engagement", "send_line"),
    "hacks_v2": ("id", "site", "hook", "before", "after", "explain", "why", "engagement", "send_line",
                 "verification", "source"),
    "playbooks": ("id", "situation", "first_frame_text", "hook", "steps", "template", "engagement", "send_line"),
}
# Allowed on any item: retire instead of deleting, say how a claim was checked, suggest a music mood.
OPTIONAL = ("retired", "source", "verification", "audio_mood")
UNKNOWN_KEY_HINTS = {
    ("code_puzzles", "engagement"): "a code puzzle's question and options are its poll",
}
# The text that must not repeat inside a library: the same hook twice is a repost.
HEADLINE = {
    "pov_memes": "first_frame_text",
    "code_puzzles": "code",
    "hot_takes": "first_frame_text",
    "resume_spot": "rewrite",
    "answer_abc": "question",
    "hacks_v2": "after",
    "playbooks": "first_frame_text",
}

POV_TOPICS = frozenset(
    "oa ghosting rejection leetcode fomo imposter career_fair recruiter_call group_project first_week "
    "return_offer networking linkedin behavioral cover_letter gpa layoffs_ai offer_decision relocation other".split()
)
CONCEPTS = frozenset(
    "aliasing mutable_default float integer_division scope closures late_binding truthiness identity_vs_equality "
    "string_methods slicing sorting dict_order set_ops generators unpacking short_circuit exceptions bitwise "
    "other".split()
)
DIFFICULTIES = frozenset({"easy", "medium", "hard"})
LANGUAGES = frozenset({"python"})
# Speakers, expressions, roles and moods are the shared vocabulary in CONTRACTS.md, plus the
# "thinking" expression that the pov_memes schema example uses.
SPEAKERS = frozenset({"narrator", "host", "interviewer", "candidate", "recruiter", "mascot", "friend"})
EXPRESSIONS = frozenset({"neutral", "shocked", "smug", "crying", "sweating", "side_eye", "happy", "thinking"})
ROLES = frozenset({"hook", "context", "pre_reveal", "reveal", "close"})
AUDIO_MOODS = frozenset({"hype", "upbeat", "chill", "tense", "emotional", "neutral"})
PHONE_UI = frozenset({"chat", "email", "notes", "notification"})  # generic phone screens, never a real app's UI
VERIFICATION = frozenset({"documented", "community"})
ANSWER_KEYS = ("A", "B", "C")

ID_PATTERN = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
# Ids that start with this are model-written items from weekly growth (library_growth.py),
# so a hand-written file never uses it: a hook id alone then says where an item came from.
GENERATED_PREFIX = "g-"
SLUG = re.compile(r"[a-z][a-z0-9_]{0,29}")
FRAME_CHARS, FRAME_LINE, FRAME_LINES = 40, 20, 2
CARD_LINE = 40
EXPLAIN = 90
SPOKEN_WORDS = 14
SEND_PREFIX = "Send this to "

# ---------------------------------------------------------------- text helpers

_QUOTES = str.maketrans({"\u2019": "'", "\u2018": "'", "\u201c": '"', "\u201d": '"'})


def _plain(text: str) -> str:
    """Straight quotes, so the rules match whatever the writer's keyboard typed."""

    return text.translate(_QUOTES)


def _lead(text: str) -> str:
    return _plain(text).strip().lstrip("\"'([ ")


def words(text: str) -> list[str]:
    """Words as a viewer counts them: symbols like an arrow or a dash don't count."""

    return [token for token in text.split() if any(char.isalnum() for char in token)]


def wrap_lines(text: str, width: int = FRAME_LINE) -> list[str]:
    """How the first frame wraps: at spaces, never inside a word."""

    return textwrap.wrap(text, width=width, break_long_words=False, break_on_hyphens=False) or [""]


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", _plain(text).lower()).strip(" .!?")


# ---------------------------------------------------------------- hooks

HOOK_MAX_WORDS = 8
HOOK_MAX_CHARS = 45
HOOK_MAX_SECONDS = 1.6
# Speaking rate for the estimate: production hooks measured about 5.0 syllables a
# second (Kokoro at speed 1.08), and hooks are read a little faster than the rest,
# so only hooks that are clearly too long fail. Each sentence break adds a short beat.
SYLLABLES_PER_SECOND = 5.5
BEAT_SECONDS = 0.1

# The reasons check_hook() returns, formatted with the measured value.
REASON_WORDS = "hook is {} words (max 8)"
REASON_CHARS = "hook is {} characters (max 45)"
REASON_SLOW = "hook takes about {:.2f} s to say (max 1.6 s)"
REASON_OPENER = "hook opens with {}"
REASON_NO_DEVICE = (
    "hook has no tension device (a number with a unit, a contrast, a challenge, "
    "a negative command, an identity call or a surprising negation)"
)

_NUMBER_WORD = (
    "zero|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|"
    "seventeen|eighteen|nineteen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|thousand|million"
)
_NUMBER = rf"(?:\d[\d,.]*[kKmM]?|(?:{_NUMBER_WORD})(?:-(?:{_NUMBER_WORD}))?)"
_MONEY_OR_PERCENT = re.compile(r"[$£€]\s?\d|\d\s?%|\bpercent\b", re.I)
_NUMBER_THEN_WORD = re.compile(rf"(?<![\w.]){_NUMBER}\s+([A-Za-z][\w'-]*)", re.I)
_COUNTER_THEN_NUMBER = re.compile(
    rf"\b(?:day|week|month|year|hour|minute|round|problem|question|level|part|step|attempt|offer|interview|"
    rf"application|rejection)s?\s+#?{_NUMBER}\b",
    re.I,
)
_FUNCTION_WORDS = frozenset(
    "a an the of to in on at for and or but is are was were be been it its this that these those you your i me my "
    "we our they them their he she his her if so as by with from than then who what which when where why how do "
    "does did not no yes".split()
)
_CONTRAST_WORD = re.compile(r"\b(?:vs|versus|but|instead|than|except|unless)\b", re.I)
_CONTRAST_PAIRS = (
    ("same", "different"), ("before", "after"), ("right", "wrong"), ("best", "worst"), ("more", "less"),
    ("old", "new"), ("easy", "hard"), ("first", "last"), ("high", "low"), ("win", "lose"), ("good", "bad"),
    ("cheap", "expensive"), ("fast", "slow"),
)
_FORCED_CHOICE = re.compile(r"\bor\b[^?]*\?", re.I)
_CLAUSE_START = r"(?:^|[.!?:;]\s+|\bcan you\s+|\bcould you\s+)"
_CHALLENGE = re.compile(rf"{_CLAUSE_START}(?:guess|spot|find|rate|name|which|pick)\b", re.I)
_NEGATIVE_COMMAND = re.compile(r"(?:^|[.!?:;]\s+)(?:stop|never|don't|do not|quit)\b", re.I)
_IDENTITY = re.compile(
    r"^pov\b|\bif you(?:'re| are| were|'ve| have| got| had)\b|"
    r"\b(?:cs|comp sci|computer science|swe|engineering|bootcamp|self-taught|international|first-gen|transfer)"
    r"\s+(?:majors?|students?|grads?|interns?)\b|\bnew grads?\b|\bclass of\b|\b(?:freshm[ae]n|sophomores?|juniors?|"
    r"seniors?)\b",
    re.I,
)
_NEGATION = re.compile(r"\b(?:not|no|none|nobody|nothing|never|zero|0)\b|n't\b", re.I)


def _number_with_unit(text: str) -> bool:
    if _MONEY_OR_PERCENT.search(text) or _COUNTER_THEN_NUMBER.search(text):
        return True
    return any(match.group(1).lower() not in _FUNCTION_WORDS for match in _NUMBER_THEN_WORD.finditer(text))


def _contrast(text: str) -> bool:
    found = set(re.findall(r"[a-z]+", text.lower()))
    return bool(
        _CONTRAST_WORD.search(text) or _FORCED_CHOICE.search(text)
        or any(a in found and b in found for a, b in _CONTRAST_PAIRS)
    )


# Tension devices, in the order tension_devices() reports them. Each is a heuristic:
# - number: money or a percent ("$61.90/hr", "35%"), a number next to the thing it
#   counts ("400 problems", "Ninety minutes"), or a counter before it ("Day 23").
# - contrast: vs, but, than, instead, except, unless; an opposite pair in the same
#   hook ("Same job. Different pay."); or a forced choice ("Remote or in-office?").
# - challenge: Guess, Spot, Find, Rate, Name, Which or Pick opening a clause, or
#   after "can you".
# - negative_command: Stop, Never, Don't, Do not or Quit opening a clause.
# - identity: "POV", "If you're ...", "CS majors", "new grads", "sophomores", "class of".
# - negation: not, no, none, nothing, never, zero, 0 or any n't contraction.
DEVICES = (
    ("number", _number_with_unit),
    ("contrast", _contrast),
    ("challenge", lambda text: bool(_CHALLENGE.search(text))),
    ("negative_command", lambda text: bool(_NEGATIVE_COMMAND.search(text))),
    ("identity", lambda text: bool(_IDENTITY.search(text))),
    ("negation", lambda text: bool(_NEGATION.search(text))),
)


def tension_devices(text: str) -> list[str]:
    """The tension devices a hook uses, by name (see DEVICES)."""

    lead = _lead(text)
    return [name for name, found in DEVICES if found(lead)]


COMPANIES = (
    "Google", "Alphabet", "Meta", "Facebook", "Amazon", "Apple", "Microsoft", "Netflix", "Nvidia", "NVIDIA", "Tesla",
    "SpaceX", "Uber", "Lyft", "Airbnb", "DoorDash", "Salesforce", "Oracle", "IBM", "Intel", "AMD", "Adobe", "TikTok",
    "ByteDance", "Snapchat", "Pinterest", "Spotify", "Shopify", "Coinbase", "Robinhood", "Palantir", "Databricks",
    "Datadog", "Cloudflare", "Roblox", "Stripe", "Figma", "Duolingo", "Samsara", "Verkada", "Zoox", "Brex", "Gusto",
    "Atlassian", "Dropbox", "Twitter", "Jane Street", "Citadel", "Two Sigma", "Hudson River Trading",
    "Goldman Sachs", "JPMorgan", "J.P. Morgan", "Morgan Stanley", "Deloitte", "Accenture", "McKinsey",
    "Capital One", "Bloomberg", "Qualcomm", "Cisco", "Samsung",
)
COMPANY = re.compile(r"\b(?:" + "|".join(re.escape(name) for name in COMPANIES) + r")(?!\w)")

_MONTH = (
    r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sep(?:t(?:ember)?)?|"
    r"oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\.?"
)
BANNED_OPENERS = (
    ('"Apply to"', re.compile(r"apply to\b", re.I)),
    ('"Make your"', re.compile(r"make your\b", re.I)),
    ('"Tip:"', re.compile(r"(?:pro\s+)?tip\s*[:\-\u2013\u2014]", re.I)),
    ('"Here are"', re.compile(r"here are\b", re.I)),
    ('"When they ask"', re.compile(r"when they ask\b", re.I)),
    ("a date", re.compile(
        rf"{_MONTH}\s+\d{{1,4}}(?:st|nd|rd|th)?\b|\d{{1,2}}/\d{{1,2}}(?:/\d{{2,4}})?\b|\d{{4}}-\d{{2}}-\d{{2}}\b",
        re.I,
    )),
)
_NAME = r"[A-Z][\w.&'+-]*(?:\s+[A-Z][\w.&'+-]*)*"
_NAME_LIST = re.compile(rf"({_NAME}(?:\s*,\s*{_NAME})*)\s*,?\s+(?:and|&)\s+({_NAME})")


def banned_opener(text: str) -> str:
    """The banned opener a hook or first frame starts with ('' if none)."""

    lead = _lead(text)
    for name, pattern in BANNED_OPENERS:
        if pattern.match(lead):
            return name
    match = _NAME_LIST.match(lead)
    if match:
        names = [name.strip() for name in match.group(1).split(",")] + [match.group(2).strip()]
        # "Stripe, Figma and Lyft ..." or "Google and Meta ...", but not "LeetCode and GPA ...".
        if len(names) >= 3 or any(COMPANY.fullmatch(name) for name in names):
            return "a list of company names"
    return ""


_ONES = (
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
    "seventeen eighteen nineteen".split()
)
_TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()
_RATES = {"/hr": "an hour", "/h": "an hour", "/yr": "a year", "/mo": "a month", "/wk": "a week"}
_MONEY = re.compile(r"[$£€]\s?(\d[\d,]*)(?:\.(\d\d))?\s?([kKmM])?(/hr|/h|/yr|/mo|/wk)?")
_SYLLABLE_EXCEPTIONS = {"ninety": 2, "hundred": 2}


def _say_int(number: int) -> str:
    if number < 20:
        return _ONES[number]
    if number < 100:
        return _TENS[number // 10] + ("" if number % 10 == 0 else " " + _ONES[number % 10])
    if number < 1000:
        rest = number % 100
        return _ONES[number // 100] + " hundred" + (" " + _say_int(rest) if rest else "")
    if number < 1_000_000:
        rest = number % 1000
        return _say_int(number // 1000) + " thousand" + (" " + _say_int(rest) if rest else "")
    return " ".join(_ONES[int(digit)] for digit in str(number))


def _say_number(token: str) -> str:
    whole, _, fraction = token.replace(",", "").partition(".")
    number = int(whole or 0)
    if len(whole) == 4 and "," not in token and 1900 <= number <= 2099 and not 2000 <= number <= 2009:
        spoken = _say_int(number // 100) + " " + (_say_int(number % 100) if number % 100 else "hundred")
    else:
        spoken = _say_int(number)
    if fraction:
        spoken += " point " + " ".join(_ONES[int(digit)] for digit in fraction)
    return f" {spoken} "


def _say_money(match: re.Match) -> str:
    dollars, cents, scale, rate = match.groups()
    said = [_say_int(int(dollars.replace(",", "")))]
    if cents and cents != "00":
        said.append(_say_int(int(cents)))
    if scale:
        said.append(scale.upper())
    said.append(_RATES.get(rate or "", "" if scale or cents else "dollars"))
    return " " + " ".join(part for part in said if part) + " "


def _spoken(text: str) -> str:
    """Roughly what the voice says: money, numbers and symbols as words ("$61.90/hr" ->
    "sixty one ninety an hour", the short money form the voice layer uses)."""

    text = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", _plain(text))  # LeetCode -> Leet Code
    text = _MONEY.sub(_say_money, text)
    text = re.sub(r"(\d)(?:st|nd|rd|th)\b", r"\1", text)
    text = re.sub(r"(\d)\s?%", r"\1 percent", text)
    for symbol, said in (("#", " number "), ("^", " to the "), ("&", " and "), ("+", " plus "), ("=", " equals ")):
        text = text.replace(symbol, said)
    text = re.sub(r"\bvs\b\.?", " versus ", text, flags=re.I)
    return re.sub(r"\d[\d,]*(?:\.\d+)?", lambda match: _say_number(match.group()), text)


def _syllables(word: str) -> int:
    if re.fullmatch(r"[A-Z]{2,4}s?", word):  # an acronym said letter by letter: OA, GPA, OAs
        return sum(3 if letter == "W" else 1 for letter in word.rstrip("s"))
    lowered = word.lower()
    plain = lowered.replace("'", "")
    if plain in _SYLLABLE_EXCEPTIONS:
        return _SYLLABLE_EXCEPTIONS[plain]
    count = len(re.findall(r"[aeiouy]+", plain))
    if count > 1 and plain.endswith("e") and not plain.endswith(("le", "ee", "ye")):
        count -= 1  # silent e: code, write
    elif count > 1 and re.search(r"[^aeiouytd]ed$", plain):
        count -= 1  # silent -ed: linked, asked
    elif count > 1 and re.search(r"[^aeiouyscxzgh]es$", plain):
        count -= 1  # silent -es: minutes, takes
    if re.search(r"[^aeiou]n't$", lowered):
        count += 1  # isn't, doesn't
    return max(1, count)


def spoken_syllables(text: str) -> int:
    """Syllables the voice says for a line, numbers and symbols said as words ("47" is 4)."""

    return sum(_syllables(word) for word in re.findall(r"[A-Za-z']+", _spoken(text)))


def sentence_breaks(text: str) -> int:
    """Pauses inside a line: a . ! ? : ; or \u2026 before more words, or a spaced dash."""

    return len(re.findall(r"[.!?:;\u2026]+(?=\s+\S)|\s[\u2013\u2014]\s", text.strip()))


def estimate_seconds(text: str) -> float:
    """About how long the voice takes to say a line (a heuristic, see SYLLABLES_PER_SECOND)."""

    return spoken_syllables(text) / SYLLABLES_PER_SECOND + BEAT_SECONDS * sentence_breaks(text)


def check_hook(text: str, *, need_device: bool = True) -> list[str]:
    """Why a spoken hook breaks the hook rules: [] when it passes.

    At most 8 words and 45 characters, about 1.6 s to say, no banned opener, and
    at least one tension device. Quiz questions that the format frames as the
    challenge ("What does this print?") pass need_device=False.
    """

    text = text.strip()
    reasons = []
    count = len(words(text))
    if count > HOOK_MAX_WORDS:
        reasons.append(REASON_WORDS.format(count))
    if len(text) > HOOK_MAX_CHARS:
        reasons.append(REASON_CHARS.format(len(text)))
    seconds = estimate_seconds(text)
    if seconds > HOOK_MAX_SECONDS:
        reasons.append(REASON_SLOW.format(seconds))
    opener = banned_opener(text)
    if opener:
        reasons.append(REASON_OPENER.format(opener))
    if need_device and not tension_devices(text):
        reasons.append(REASON_NO_DEVICE)
    return reasons


# ---------------------------------------------------------------- rules for any text in an item

# Emoji in the basic plane (everything above it counts too): misc symbols and dingbats,
# arrows-and-stars symbols, watch/hourglass/media keys, variation selectors and joiners.
# Plain arrows (->), math signs and the middle dot stay allowed.
_EMOJI_RANGES = ((0x2600, 0x27BF), (0x2B00, 0x2BFF), (0x231A, 0x231B), (0x23E9, 0x23FA), (0xFE00, 0xFE0F),
                 (0x200D, 0x200D), (0x20E3, 0x20E3))
URL = re.compile(
    r"(?i:\bhttps?://|\bwww\.)\S*|"
    r"\b(?i:[a-z0-9-]+(?:\.[a-z0-9-]+)*)\.(?:com|io|co|org|net|dev|ai|app|edu|gov|jobs|ly|me|gg|so|fyi)\b"
)
URL_FIELDS = {"hacks_v2": ("site", "before", "after")}  # the trick itself is shown in a URL or search bar
BAIT = (
    ('"comment YES"', re.compile(
        r"(?i:\bcomment\s+)(?:\"[^\"]{1,20}\"|'[^']{1,20}'|(?i:yes|me|done)\b|\d+\b|[A-Z]{2,}\b)"
    )),
    ('"type YES"', re.compile(r"\b(?:type|reply)\s+[\"']?(?:yes|me|done)\b", re.I)),
    ('"comment if"', re.compile(r"\bcomment\s+(?:below\s+)?if\b", re.I)),
    ('"like if"', re.compile(
        r"(?:^|[.!?:]\s*)like\s+(?:this\s+|it\s+)?if\b|\b(?:hit|smash|leave)\s+(?:a|the|that)\s+like\b", re.I
    )),
    ('"tag a friend"', re.compile(
        r"\btag\s+(?:a|an|your|the|\d+|one|two|three|some(?:one|body)|every(?:one|body)|them)\b", re.I
    )),
    ('"follow for"', re.compile(r"(?:^|[.!?:]\s*|\band\s+)follow(?:\s+(?:me|us))?\s+(?:for|to|so)\b", re.I)),
    ("vote or react bait", re.compile(r"\b(?:vote|react)\s+(?:with|using|by)\b|\bdouble[- ]tap\b", re.I)),
    ("share bait", re.compile(
        r"\b(?:send|share)\s+(?:this|it)\s+(?:to|with)\s+(?:\d+|two|three|four|five|ten|all|every|everyone|"
        r"everybody)\b",
        re.I,
    )),
)
PROMISE = re.compile(
    r"\blink\s+in\s+(?:my\s+|the\s+)?bio\b|\blinks?\s+(?:below|in\s+(?:the\s+)?(?:caption|comments))\b|"
    r"\bdm\s+me\b|\b(?:i|we)(?:'ll|\s+will)\s+(?:dm|message)\s+you\b|"
    r"\bcomment\b[^.!?]{0,40}\b(?:i|we)(?:'ll|\s+will)\s+(?:send|dm|message)\b|\bpart\s+(?:2|two|ii)\b(?!\s+of\b)",
    re.I,
)
SECOND_SEND = re.compile(r"\b(?:send|share|forward)\s+this\b", re.I)
SECOND_ASK = re.compile(
    r"\bcomment\s+below\b|\bin\s+the\s+comments\b|\bdrop\s+(?:it|yours|them|your\s+\w+)\s+(?:below|in)\b|"
    r"\b(?:vote|answer)\s+(?:below|now|in\s+the\s+poll)\b|\btell\s+me\s+(?:below|in\s+the\s+comments)\b",
    re.I,
)
# Minimal list: nothing stronger than "dang" (or "heck") goes on screen.
PROFANITY = re.compile(
    r"\b(?:damn\w*|dammit|goddam\w*|hell|crap|crappy|shit\w*|sh\*t\w*|bullshit|fuck\w*|f\*ck\w*|wtf|stfu|lmfao|af|"
    r"bitch\w*|bastard\w*|ass|asses|asshole\w*|badass|dumbass|jackass|smartass|piss\w*|dick|dicks|retard\w*)\b",
    re.I,
)
NO_COMPANY_KINDS = frozenset({"pov_memes", "hot_takes", "resume_spot", "answer_abc", "playbooks"})
CLAIM = re.compile(
    r"\b(?:studies|research|surveys?|data|stats|statistics)\s+(?:show|shows|showed|says?|found|prove|proves)\b|"
    r"\bstatistically\b|\brecruiters\s+(?:only\s+)?spend\b|"
    r"\b\d+(?:\.\d+)?\s*(?:%|percent)\s+of\s+(?:all\s+)?(?:students|recruiters|companies|people|applicants|"
    r"candidates|hiring managers|interns|grads|new grads|engineers|resumes|employers|jobs|postings)\b|"
    r"\b\d+\s+(?:out\s+)?of\s+(?:every\s+)?10\s+[a-z]+",
    re.I,
)
GENERIC_SEND = re.compile(
    r"\bwho(?:'s| is) still (?:looking|searching|applying)\b|\bwho (?:needs|could use) (?:this|it)\b", re.I
)
HEDGE = re.compile(
    r"\b(?:usually|often|typically|generally|tends? to|seems?|may|might|can|could|reportedly|should)\b", re.I
)


def _char_problem(char: str, newline_ok: bool) -> str:
    code = ord(char)
    if code > 0xFFFF:
        return "emoji or other character the renderer can't draw"
    if any(low <= code <= high for low, high in _EMOJI_RANGES):
        return "emoji"
    if char == "\n" and newline_ok:
        return ""
    if unicodedata.category(char) in ("Cc", "Cf"):
        return "invisible or control character"
    return ""


def _strings(value: object, path: str = ""):
    """Every text value in an item, with its path ("lines[1].text")."""

    if isinstance(value, str):
        yield path, value
    elif isinstance(value, dict):
        for key, child in value.items():
            yield from _strings(child, f"{path}.{key}" if path else str(key))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from _strings(child, f"{path}[{index}]")


def _text_rules(kind: str, item: dict, errors: list[str]) -> None:
    for path, text in _strings(item):
        field = re.match(r"[^.\[]*", path).group()
        if field in ("id", "source"):
            continue
        for char in dict.fromkeys(text):
            problem = _char_problem(char, newline_ok=field == "code")
            if problem:
                errors.append(f"{path}: {problem} (U+{ord(char):04X})")
        plain = _plain(text)
        if field not in URL_FIELDS.get(kind, ()) and URL.search(plain):
            errors.append(f"{path}: no links outside 'source'")
        for name, pattern in BAIT:
            if pattern.search(plain):
                errors.append(f"{path}: engagement bait ({name})")
        if PROMISE.search(plain):
            errors.append(f"{path}: promises a link, DM or part 2 the system can't deliver")
        found = PROFANITY.search(plain)
        if found:
            errors.append(f"{path}: profanity ({found.group()!r}); nothing stronger than 'dang'")
        found = COMPANY.search(plain) if kind in NO_COMPANY_KINDS else None
        if found:
            errors.append(f"{path}: names a real company ({found.group()}); keep skits, takes and examples generic")
        found = CLAIM.search(plain) if field != "code" else None
        if found:
            errors.append(f"{path}: reads as an unsourced statistic ({found.group()!r})")
        if field != "send_line" and SECOND_SEND.search(plain):
            errors.append(f"{path}: the send line is the only share ask")
        if field != "engagement" and SECOND_ASK.search(plain):
            errors.append(f"{path}: the engagement field is the only ask")


# ---------------------------------------------------------------- field checks


def _text(errors: list[str], path: str, value: object, *, max_chars: int | None = None,
          max_words: int | None = None, allow_empty: bool = False) -> str:
    """Check a text field; returns the text, or '' when it is missing or unusable."""

    if not isinstance(value, str):
        errors.append(f"{path}: missing" if value is None else f"{path}: must be text")
        return ""
    if not value.strip():
        if not allow_empty:
            errors.append(f"{path}: empty")
        return ""
    if value != value.strip():
        errors.append(f"{path}: remove leading or trailing spaces")
    if max_chars is not None and len(value) > max_chars:
        errors.append(f"{path}: {len(value)} characters (max {max_chars})")
    if max_words is not None and len(words(value)) > max_words:
        errors.append(f"{path}: {len(words(value))} words (max {max_words})")
    return value


def _choice(errors: list[str], path: str, value: object, allowed: frozenset[str] | set[str]) -> None:
    if not isinstance(value, str) or value not in allowed:
        shown = "missing" if value is None else f"{value!r} is not allowed"
        errors.append(f"{path}: {shown} (one of {', '.join(sorted(allowed))})")


def _object(errors: list[str], path: str, value: object, keys: tuple[str, ...]) -> dict | None:
    if not isinstance(value, dict):
        errors.append(f"{path}: missing" if value is None else f"{path}: must be an object")
        return None
    for key in sorted(set(value) - set(keys)):
        errors.append(f"{path}: unknown key {key!r}")
    return value


def _array(errors: list[str], path: str, value: object, low: int, high: int) -> list:
    if not isinstance(value, list):
        errors.append(f"{path}: missing" if value is None else f"{path}: must be a list")
        return []
    if not low <= len(value) <= high:
        errors.append(f"{path}: {len(value)} entries ({low}-{high} allowed)")
    return value


def _index(errors: list[str], path: str, value: object, size: int) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int):
        errors.append(f"{path}: missing" if value is None else f"{path}: must be a whole number")
        return None
    if size and not 0 <= value < size:
        errors.append(f"{path}: {value} is out of range (0-{size - 1})")
        return None
    return value if size else None


def _distinct(errors: list[str], path: str, values: list, *, exact: bool = False) -> None:
    seen = [value.strip() if exact else _normalize(value) for value in values if isinstance(value, str)]
    if len(set(seen)) < len(seen):
        errors.append(f"{path}: two entries are the same")


def _first_frame(errors: list[str], value: object) -> str:
    text = _text(errors, "first_frame_text", value, max_chars=FRAME_CHARS)
    if text:
        lines = wrap_lines(text)
        if len(lines) > FRAME_LINES or any(len(line) > FRAME_LINE for line in lines):
            errors.append(f"first_frame_text: doesn't fit 2 lines of 20 characters ({' | '.join(lines)})")
        opener = banned_opener(text)
        if opener:
            errors.append(f"first_frame_text: opens with {opener}")
    return text


def _hook(errors: list[str], path: str, value: object, *, need_device: bool = True) -> None:
    text = _text(errors, path, value)
    if text:
        errors.extend(f"{path}: {reason}" for reason in check_hook(text, need_device=need_device))


def _poll(errors: list[str], prefix: str, question: object, options: object, *, exact: bool = False) -> list:
    asked = _text(errors, f"{prefix}question", question, max_chars=60)
    if asked and "?" not in asked:
        errors.append(f"{prefix}question: ask a real question (it has no '?')")
    choices = _array(errors, f"{prefix}options", options, 2, 4)
    for index, option in enumerate(choices):
        _text(errors, f"{prefix}options[{index}]", option, max_chars=25)
    _distinct(errors, f"{prefix}options", choices, exact=exact)
    return choices


def _engagement(errors: list[str], value: object) -> list | None:
    """Exactly one mechanic: a native poll or a comment prompt. Returns the poll options, if a poll."""

    engagement = _object(errors, "engagement", value, ("type", "question", "options", "prompt"))
    if engagement is None:
        return None
    mechanic = engagement.get("type")
    if mechanic == "poll":
        if "prompt" in engagement:
            errors.append("engagement: a poll has no prompt (one mechanic per item)")
        return _poll(errors, "engagement.", engagement.get("question"), engagement.get("options"))
    if mechanic == "comment_prompt":
        if {"question", "options"} & set(engagement):
            errors.append("engagement: a comment prompt has no question or options (one mechanic per item)")
        prompt = _text(errors, "engagement.prompt", engagement.get("prompt"), max_chars=80)
        if prompt and "?" not in prompt:
            errors.append("engagement.prompt: ask a real question (it has no '?')")
    else:
        errors.append("engagement.type: must be 'poll' or 'comment_prompt'")
    return None


def _send_line(errors: list[str], value: object) -> None:
    line = _text(errors, "send_line", value, max_chars=70, max_words=SPOKEN_WORDS)
    if not line:
        return
    if not line.startswith(SEND_PREFIX):
        errors.append("send_line: must start with 'Send this to'")
    elif len(words(line[len(SEND_PREFIX):])) < 4:
        errors.append("send_line: name a specific recipient (at least 4 words after 'Send this to')")
    if GENERIC_SEND.search(_plain(line)):
        errors.append("send_line: too generic; say exactly who it's for")


def _payoff(errors: list[str], value: object) -> None:
    payoff = _object(errors, "payoff", value, ("title", "lines"))
    if payoff is None:
        return
    _text(errors, "payoff.title", payoff.get("title"), max_chars=CARD_LINE)
    for index, line in enumerate(_array(errors, "payoff.lines", payoff.get("lines"), 1, 4)):
        _text(errors, f"payoff.lines[{index}]", line, max_chars=CARD_LINE)


def _sources(errors: list[str], item: dict, *, required: bool) -> None:
    """A checkable claim says how it was verified: an official doc link, or "community" and says so."""

    verification, source = item.get("verification"), item.get("source")
    needed = required or verification is not None
    if needed:
        _choice(errors, "verification", verification, VERIFICATION)
    if source is None and not needed:
        return
    text = _text(errors, "source", source, max_chars=300)
    if verification == "documented" and text and not text.startswith("https://"):
        errors.append("source: a documented claim links the official doc (https://...)")
    if verification == "community" and text and not re.search(r"communit|report", text, re.I):
        errors.append("source: say that the behaviour is community-reported")


# ---------------------------------------------------------------- one check per library


def _check_pov_memes(item: dict, errors: list[str]) -> None:
    frame = _first_frame(errors, item.get("first_frame_text"))
    if frame and not frame.startswith("POV:"):
        errors.append("first_frame_text: start skits with 'POV:' so they read as hypothetical")
    _choice(errors, "topic", item.get("topic"), POV_TOPICS)
    phone = _object(errors, "phone_ui", item.get("phone_ui"), ("type", "title", "body"))
    if phone is not None:
        _choice(errors, "phone_ui.type", phone.get("type"), PHONE_UI)
        _text(errors, "phone_ui.title", phone.get("title"), max_chars=CARD_LINE)
        _text(errors, "phone_ui.body", phone.get("body"), max_chars=60)
    for index, value in enumerate(_array(errors, "lines", item.get("lines"), 1, 4)):
        path = f"lines[{index}]"
        line = _object(errors, path, value, ("speaker", "text", "expression", "screen"))
        if line is None:
            continue
        _choice(errors, f"{path}.speaker", line.get("speaker"), SPEAKERS)
        _choice(errors, f"{path}.expression", line.get("expression"), EXPRESSIONS)
        _text(errors, f"{path}.screen", line.get("screen"), max_chars=CARD_LINE, allow_empty=True)
        if index == 0:
            _hook(errors, f"{path}.text", line.get("text"))
        else:
            _text(errors, f"{path}.text", line.get("text"), max_words=SPOKEN_WORDS)
    _payoff(errors, item.get("payoff"))
    _engagement(errors, item.get("engagement"))
    _send_line(errors, item.get("send_line"))


def _check_code_puzzles(item: dict, errors: list[str]) -> None:
    _choice(errors, "language", item.get("language"), LANGUAGES)
    _choice(errors, "concept", item.get("concept"), CONCEPTS)
    _choice(errors, "difficulty", item.get("difficulty"), DIFFICULTIES)
    code = _text(errors, "code", item.get("code"))
    lines = code.split("\n") if code else []
    if len(lines) > 6:
        errors.append(f"code: {len(lines)} lines (max 6)")
    for number, line in enumerate(lines, 1):
        if len(line) > 34:
            errors.append(f"code: line {number} is {len(line)} characters (max 34)")
    _hook(errors, "question", item.get("question"), need_device=False)  # spoken first; the timer is the challenge
    options = _poll(errors, "", item.get("question"), item.get("options"), exact=True)  # outputs: "True" isn't "true"
    answer = _index(errors, "answer_index", item.get("answer_index"), len(options))
    _text(errors, "explain", item.get("explain"), max_chars=EXPLAIN, max_words=SPOKEN_WORDS)
    _send_line(errors, item.get("send_line"))
    if code and answer is not None and isinstance(options[answer], str):
        errors.extend(check_puzzle(code, options[answer]))


def _check_hot_takes(item: dict, errors: list[str]) -> None:
    _first_frame(errors, item.get("first_frame_text"))
    for index, value in enumerate(_array(errors, "lines", item.get("lines"), 2, 4)):
        path = f"lines[{index}]"
        line = _object(errors, path, value, ("text", "role"))
        if line is None:
            continue
        _choice(errors, f"{path}.role", line.get("role"), ROLES)
        if index == 0:
            _hook(errors, f"{path}.text", line.get("text"))
            if line.get("role") != "hook":
                errors.append(f"{path}.role: the first line is the hook")
        else:
            _text(errors, f"{path}.text", line.get("text"), max_words=SPOKEN_WORDS)
            if line.get("role") == "hook":
                errors.append(f"{path}.role: only the first line is the hook")
    _payoff(errors, item.get("payoff"))
    _engagement(errors, item.get("engagement"))
    _send_line(errors, item.get("send_line"))
    if item.get("opinion") is not True:
        errors.append("opinion: must be true (a hot take is framed as an opinion)")


def _check_resume_spot(item: dict, errors: list[str]) -> None:
    label = _text(errors, "role_context", item.get("role_context"), max_chars=CARD_LINE)
    if label and "example" not in label.lower():
        errors.append("role_context: label it as an example, e.g. 'SWE intern resume (example)'")
    bullets = _array(errors, "bullets", item.get("bullets"), 3, 4)
    for index, bullet in enumerate(bullets):
        _text(errors, f"bullets[{index}]", bullet, max_chars=60)
    _distinct(errors, "bullets", bullets)
    _index(errors, "weak_index", item.get("weak_index"), len(bullets))
    _text(errors, "why_weak", item.get("why_weak"), max_chars=EXPLAIN, max_words=SPOKEN_WORDS)
    rewrite = _text(errors, "rewrite", item.get("rewrite"), max_chars=70)
    if rewrite and not re.search(r"\d", rewrite):
        errors.append("rewrite: needs a number")
    options = _engagement(errors, item.get("engagement"))
    if options is not None and bullets and len(options) != len(bullets):
        errors.append("engagement.options: one option per bullet, in order")
    _send_line(errors, item.get("send_line"))


def _check_answer_abc(item: dict, errors: list[str]) -> None:
    _hook(errors, "question", item.get("question"), need_device=False)  # the interviewer's line; A/B/C is the challenge
    answers = _object(errors, "answers", item.get("answers"), ANSWER_KEYS)
    if answers is not None:
        for key in ANSWER_KEYS:
            _text(errors, f"answers.{key}", answers.get(key), max_chars=EXPLAIN, max_words=SPOKEN_WORDS)
        _distinct(errors, "answers", list(answers.values()))
    best = item.get("best")
    _choice(errors, "best", best, set(ANSWER_KEYS))
    _text(errors, "why", item.get("why"), max_chars=EXPLAIN, max_words=SPOKEN_WORDS)
    traps = _object(errors, "traps", item.get("traps"), ANSWER_KEYS)
    if traps is not None:
        for key, label in traps.items():
            _text(errors, f"traps.{key}", label, max_chars=25)
        others = [key for key in ANSWER_KEYS if key != best]
        if best in ANSWER_KEYS and set(traps) != set(others):
            errors.append(f"traps: label each answer except the best one ({', '.join(others)})")
    options = _engagement(errors, item.get("engagement"))
    if options is not None and options != list(ANSWER_KEYS):
        errors.append("engagement.options: must be A, B, C")
    _send_line(errors, item.get("send_line"))


_OLD_HACKS = {_normalize(hack["after"]) for hack in HACKS}


def _check_hacks_v2(item: dict, errors: list[str]) -> None:
    _text(errors, "site", item.get("site"), max_chars=30)
    _hook(errors, "hook", item.get("hook"))
    before = _text(errors, "before", item.get("before"), max_chars=90)
    after = _text(errors, "after", item.get("after"), max_chars=90)
    if before and after and _normalize(before) == _normalize(after):
        errors.append("after: same as before")
    if after and _normalize(after) in _OLD_HACKS:
        errors.append("after: already in libraries.HACKS; pick a trick that isn't there")
    explain = _text(errors, "explain", item.get("explain"), max_chars=EXPLAIN, max_words=SPOKEN_WORDS)
    _text(errors, "why", item.get("why"), max_chars=EXPLAIN, max_words=SPOKEN_WORDS)
    _engagement(errors, item.get("engagement"))
    _send_line(errors, item.get("send_line"))
    if item.get("verification") == "community" and explain and not HEDGE.search(explain):
        errors.append("explain: community-reported behaviour needs cautious wording (usually, often, may...)")


def _check_playbooks(item: dict, errors: list[str]) -> None:
    situation = item.get("situation")
    if not isinstance(situation, str) or not SLUG.fullmatch(situation):
        shown = "missing" if situation is None else "use a short lowercase slug, e.g. 'ghosted'"
        errors.append(f"situation: {shown}")
    _first_frame(errors, item.get("first_frame_text"))
    _hook(errors, "hook", item.get("hook"))
    for index, step in enumerate(_array(errors, "steps", item.get("steps"), 2, 4)):
        _text(errors, f"steps[{index}]", step, max_chars=CARD_LINE)
    _text(errors, "template", item.get("template"), max_chars=150)
    _engagement(errors, item.get("engagement"))
    _send_line(errors, item.get("send_line"))


CHECKS = {
    "pov_memes": _check_pov_memes,
    "code_puzzles": _check_code_puzzles,
    "hot_takes": _check_hot_takes,
    "resume_spot": _check_resume_spot,
    "answer_abc": _check_answer_abc,
    "hacks_v2": _check_hacks_v2,
    "playbooks": _check_playbooks,
}


def lint_item(kind: str, item: object) -> list[str]:
    """What is wrong with one item, as "field: problem" strings ([] means usable).

    Retired items are checked like any other: their ids stay reserved forever.
    """

    if kind not in CHECKS:
        raise ValueError(f"unknown content library {kind!r}")
    if not isinstance(item, dict):
        return ["item: must be an object"]
    errors: list[str] = []
    item_id = item.get("id")
    if item_id is None:
        errors.append("id: missing")
    elif not isinstance(item_id, str) or not item_id:
        errors.append("id: must be non-empty text")
    else:
        if ":" in item_id:
            errors.append("id: no ':' allowed (hook ids are fmt:<format>:<id>)")
        elif not ID_PATTERN.fullmatch(item_id):
            errors.append("id: use kebab-case (a-z, 0-9 and single hyphens)")
        if len(item_id) > 40:
            errors.append(f"id: {len(item_id)} characters (max 40)")
    if "retired" in item and not isinstance(item["retired"], bool):
        errors.append("retired: must be true or false")
    for key in sorted(set(item) - set(FIELDS[kind]) - set(OPTIONAL)):
        hint = UNKNOWN_KEY_HINTS.get((kind, key))
        errors.append(f"{key}: unknown key" + (f" ({hint})" if hint else ""))
    if kind == "pov_memes" or "audio_mood" in item:
        _choice(errors, "audio_mood", item.get("audio_mood"), AUDIO_MOODS)
    CHECKS[kind](item, errors)
    _sources(errors, item, required=kind == "hacks_v2")
    _text_rules(kind, item, errors)
    return list(dict.fromkeys(errors))


def _label(item: object, index: int) -> str:
    item_id = item.get("id") if isinstance(item, dict) else None
    return item_id if isinstance(item_id, str) and item_id else f"#{index + 1}"


def item_errors(kind: str, items: list) -> list[list[str]]:
    """lint_item() for every item (code puzzles run in parallel), plus the checks for a
    hand-written file: ids are unique, none uses the generated prefix, and no headline
    repeats. Retired items count."""

    if kind == "code_puzzles" and len(items) > 1:
        with ThreadPoolExecutor(max_workers=min(8, os.cpu_count() or 2)) as pool:
            results = list(pool.map(lambda item: lint_item(kind, item), items))
    else:
        results = [lint_item(kind, item) for item in items]
    first_id: dict[str, int] = {}
    first_text: dict[str, int] = {}
    field = HEADLINE[kind]
    for index, item in enumerate(items):
        if not isinstance(item, dict):
            continue
        item_id = item.get("id")
        if isinstance(item_id, str) and item_id:
            if item_id.startswith(GENERATED_PREFIX):
                results[index].append(f"id: '{GENERATED_PREFIX}' starts generated ids; pick another")
            if item_id in first_id:
                results[index].append(f"id: duplicate (item #{first_id[item_id] + 1} has it)")
            else:
                first_id[item_id] = index
        text = item.get(field)
        if isinstance(text, str) and text.strip():
            key = _normalize(text)
            if key in first_text:
                results[index].append(f"{field}: same as {_label(items[first_text[key]], first_text[key])}")
            else:
                first_text[key] = index
    return results


def lint_library(kind: str, items: object) -> dict:
    """Lint a whole library.

    Returns {"kind", "live", "retired", "invalid", "errors"}: live items pass and are
    not retired; invalid items fail and are not retired; retired items are left out
    of both counts but still checked. errors holds (item id or #position, problem).
    """

    if kind not in CHECKS:
        raise ValueError(f"unknown content library {kind!r}")
    report: dict = {"kind": kind, "live": 0, "retired": 0, "invalid": 0, "errors": []}
    if not isinstance(items, list):
        report["errors"].append(("(file)", "must be a JSON array of items"))
        return report
    for index, (item, errors) in enumerate(zip(items, item_errors(kind, items))):
        report["errors"] += [(_label(item, index), error) for error in errors]
        if isinstance(item, dict) and item.get("retired") is True:
            report["retired"] += 1
        elif errors:
            report["invalid"] += 1
        else:
            report["live"] += 1
    return report


def _unique_keys(pairs: list[tuple[str, object]]) -> dict:
    keys = [key for key, _ in pairs]
    repeated = sorted({key for key in keys if keys.count(key) > 1})
    if repeated:
        raise ValueError(f"duplicate key {repeated[0]!r}")
    return dict(pairs)


def read_items(path: Path) -> object:
    """Parse a library file. A key written twice in one item is an error, not a silent overwrite."""

    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_keys)


def lint_file(path: Path) -> dict:
    """lint_library() for a file in app/writing/content/, named <kind>.json."""

    kind = path.stem
    if kind not in CHECKS:
        report = {"kind": kind, "live": 0, "retired": 0, "invalid": 0, "errors": []}
        report["errors"].append(("(file)", f"unknown library; name it one of: {', '.join(KINDS)}"))
        return report
    try:
        items = read_items(path)
    except (OSError, ValueError) as exc:
        return {"kind": kind, "live": 0, "retired": 0, "invalid": 0, "errors": [("(file)", f"not readable: {exc}")]}
    return lint_library(kind, items)


# ---------------------------------------------------------------- code puzzles

TIMEOUT_SECONDS = 2.0
# Puzzle code may import the standard library, minus anything that reaches files,
# the network, other processes or the interpreter's internals, or whose output
# changes between runs. Not a security boundary: it catches accidents, and the
# subprocess below (isolated, empty environment, temp folder, no stdin, 2 s) limits
# what a mistake can touch.
BLOCKED_MODULES = frozenset({
    # files and the operating system
    "os", "sys", "io", "pathlib", "shutil", "glob", "tempfile", "fileinput", "filecmp", "linecache", "mmap",
    "fcntl", "pty", "tty", "termios", "pwd", "grp", "resource", "platform", "sysconfig", "site", "getpass",
    "zipfile", "tarfile", "gzip", "bz2", "lzma", "shelve", "dbm", "sqlite3", "pickle", "marshal", "logging",
    "tkinter", "turtle", "curses", "readline",
    # the network and other processes
    "socket", "ssl", "select", "selectors", "asyncio", "http", "urllib", "ftplib", "smtplib", "poplib", "imaplib",
    "nntplib", "telnetlib", "socketserver", "xmlrpc", "webbrowser", "subprocess", "multiprocessing", "concurrent",
    "threading", "signal", "pipes",
    # the interpreter's internals: ways around these rules
    "ctypes", "importlib", "pkgutil", "runpy", "zipimport", "code", "codeop", "builtins", "gc", "inspect",
    "pdb", "trace", "faulthandler", "tracemalloc", "cProfile", "profile", "cmd",
    # output that changes from run to run
    "random", "secrets", "uuid", "time", "timeit",
})
BLOCKED_NAMES = frozenset({
    "open", "eval", "exec", "input", "compile", "__import__", "breakpoint", "exit", "quit", "help",
    "globals", "locals", "vars",
})
BLOCKED_ATTRIBUTES = frozenset({
    "__builtins__", "__import__", "__subclasses__", "__globals__", "__code__", "__self__", "__loader__", "__spec__",
    "__traceback__", "tb_frame", "f_globals", "f_locals", "f_builtins", "f_back", "gi_frame", "cr_frame", "ag_frame",
})


def puzzle_code_problems(code: str) -> list[str]:
    """Static checks that run before any puzzle code does."""

    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        return [f"code: syntax error on line {exc.lineno}: {exc.msg}"]
    problems: list[str] = []
    for node in ast.walk(tree):
        modules: list[str] = []
        if isinstance(node, ast.Import):
            modules = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            modules = [node.module or "."] if node.level == 0 else ["(a relative import)"]
        for module in modules:
            root = module.split(".")[0]
            if root not in sys.stdlib_module_names or root.startswith("_") and root != "__future__":
                problems.append(f"code: imports {module} (standard library only)")
            elif root in BLOCKED_MODULES:
                problems.append(f"code: imports {module} (no files, network, processes or interpreter internals)")
        if isinstance(node, ast.Name) and node.id in BLOCKED_NAMES | BLOCKED_ATTRIBUTES:
            problems.append(f"code: uses {node.id}")
        elif isinstance(node, ast.Attribute) and node.attr in BLOCKED_ATTRIBUTES:
            problems.append(f"code: uses .{node.attr}")
        elif isinstance(node, ast.Constant) and node.value in BLOCKED_ATTRIBUTES:  # getattr(x, "__globals__")
            problems.append(f"code: mentions {node.value!r}")
    return list(dict.fromkeys(problems))


def run_puzzle(code: str) -> tuple[str, str]:
    """Run puzzle code in an isolated interpreter: (stdout, problem or '').

    python -I -S -c with an empty environment, a fresh temp folder as the working
    directory, stdin closed and a 2 s timeout. Anything written to stderr (an
    exception, a SyntaxWarning about implementation-defined behaviour) is a problem.
    """

    with tempfile.TemporaryDirectory(prefix="puzzle-") as scratch:
        try:
            done = subprocess.run(
                [sys.executable, "-I", "-S", "-c", code],
                cwd=scratch,
                env={},
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=TIMEOUT_SECONDS,
            )
        except subprocess.TimeoutExpired:
            return "", f"timed out after {TIMEOUT_SECONDS:g} s"
    stderr = done.stderr.strip().splitlines()
    if done.returncode != 0:
        return done.stdout, f"raised {stderr[-1] if stderr else f'exit code {done.returncode}'}"
    if stderr:
        return done.stdout, f"wrote to stderr: {stderr[0]}"
    return done.stdout, ""


def check_puzzle(code: str, expected: str) -> list[str]:
    """Problems with a puzzle: unsafe code, an error, or output that isn't the marked answer."""

    problems = puzzle_code_problems(code)
    if problems:
        return problems
    output, problem = run_puzzle(code)
    if problem:
        return [f"code: {problem}"]
    if output.strip() != expected.strip():
        return [f"answer_index: the code prints {output.strip()[:60]!r}, not {expected.strip()!r}"]
    return []
