"""On-screen copy for frame 0 and covers: headlines, cover text and series badges.

Frame 0 decides the skip rate, so it opens on a short tension line (2-6 words)
instead of a label. Every line here is derived deterministically from the
scene data the format builders already hold (company, listed pay, the library
item), so nothing is invented and the same script always gets the same frame.

The builders store the results as optional scene keys ("headline", "series",
"cover_text", "world", "starter", "role"); the renderer derives the same values
for older scripts that were planned before those keys existed. "role" is the
line's dramatic role; job scenes keep the job title in "job_role".
"""

from __future__ import annotations

import re
import zlib

# Visual world and frame-0 opening move per existing format (see app/media/worlds.py
# and app/media/motion.py). Scripts without a "world" key render as "classic".
FORMAT_WORLDS = {
    "job_alert": "alert",
    "countdown": "alert",
    "spotlight": "alert",
    "pay_tiers": "alert",
    "redline": "paper",
    "chat": "phone",
    "hack": "phone",
}
FORMAT_STARTERS = {
    "job_alert": "counter",
    "countdown": "slam",
    "spotlight": "counter",
    "pay_tiers": "slam",
    "redline": "strike",
    "chat": "react",
    "hack": "slam",
}
# The hook scene kind each format opens on, and which starters each hook can play:
# "slam" moves the headline, so every hook can play it; the others need their prop
# (a pay number to count, a bullet to strike, a message to react to).
FORMAT_HOOK_KINDS = {
    "job_alert": "alert_hook",
    "countdown": "countdown_intro",
    "spotlight": "spotlight_intro",
    "pay_tiers": "tier_board",
    "redline": "redline",
    "chat": "chat",
    "hack": "hack",
}
STARTER_HOOK_KINDS = {
    "counter": ("alert_hook", "spotlight_intro"),
    "strike": ("redline",),
    "react": ("chat",),
}
FORMAT_SERIES = {
    "job_alert": "PAY CHECK",
    "countdown": "PAY CHECK",
    "spotlight": "PAY CHECK",
    "pay_tiers": "PAY CHECK",
    "redline": "RESUME FIX",
    "chat": "INTERVIEW",
    "hack": "SEARCH HACK",
}
DEFAULT_SERIES = "CAREER TIP"
MAX_HEADLINE_WORDS = 6
MAX_COMPANY_CHARS = 14  # longer names do not fit a two-line headline at 120 px+

# Short enough to set at 120 px+ in two lines in every world's display face.
REDLINE_HEADLINES = ["Never write this line.", "This line is weak.", "Fix this line first."]
CHAT_HEADLINES = ["How would you answer?", "What would you say?"]
HACK_HEADLINES = ["Search it like this.", "Use this search."]
MAX_LINE_CHARS = 16
FIT_LINE_CHARS = 13  # what reliably fits a line at 120 px+ in Anton capitals


def starter_plays(starter: str, hook_kind: str) -> bool:
    """True when a hook of this scene kind can play this frame-0 starter."""

    if starter == "slam":
        return True
    return hook_kind in STARTER_HOOK_KINDS.get(starter, ())


def starters_for(fmt: str) -> tuple[str, ...]:
    """The frame-0 starters a format can render, for the frame0_starter experiment.
    The format's default comes first. A value outside this list renders the default."""

    kind = FORMAT_HOOK_KINDS.get(fmt, "")
    default = FORMAT_STARTERS.get(fmt, "slam")
    others = [name for name in ("slam", "counter", "strike", "react") if name != default and starter_plays(name, kind)]
    return tuple([default] + others)


def _pick(options: list[str], key: str) -> str:
    """Stable choice per library item, so reruns render the same frame."""

    return options[zlib.crc32(str(key).encode("utf-8")) % len(options)]


def _audience(role: str, noun: str = "") -> str:
    text = f"{role} {noun}".lower()
    if "intern" in text:
        return "interns"
    if "new grad" in text:
        return "new grads"
    return ""


def _pay(text: str) -> str:
    return str(text or "").strip()


def _two_lines(text: str, budget: int = FIT_LINE_CHARS) -> bool:
    """True when the words split into at most two lines of at most `budget` characters."""

    words = text.split()
    if len(text) <= budget:
        return True
    return any(
        len(" ".join(words[:cut])) <= budget and len(" ".join(words[cut:])) <= budget
        for cut in range(1, len(words))
    )


QUOTE_LINE_CHARS = 11  # what fits a line at 120 px+ in the paper and phone display faces

# Words that make a resume bullet vague: the redline close-up circles them and a
# grown redline item without its own headline quotes the first one.
VAGUE_PHRASES = (
    "responsible for", "worked on", "helped improve", "helped", "assisted with", "assisted", "participated in",
    "participated", "various engineering tasks", "various tasks", "various", "member of", "contributed to",
    "conducted research", "conducted", "hardworking", "team player", "strong communication skills", "motivated",
    "seeking opportunities", "for fun", "with a team", "a team", "a web app", "using ai", "used", "made", "created",
    "improved", "did",
)
VAGUE = re.compile(r"\b(?:" + "|".join(re.escape(p) for p in VAGUE_PHRASES) + r")\b", re.I)


def _quoted_vague(text: str) -> str:
    """Quote the bullet's first vague phrase: "Never write 'worked on'." (or "" if none fits)."""

    match = VAGUE.search(str(text or ""))
    if not match:
        return ""
    phrase = match.group(0).lower()
    for option in (f"Never write '{phrase}'.", f"'{phrase[:1].upper()}{phrase[1:]}'?"):
        if 2 <= word_count(option) and _two_lines(option, QUOTE_LINE_CHARS):
            return option
    return ""


QUESTION_LEADS = re.compile(r"^(?:so|okay|ok)\W+|^(?:what's|what is|what are) (?:your|the)\s+", re.I)


def _short_question(question: str) -> str:
    """A short interview question, quoted: "'Biggest weakness?'" (or "" when it is long)."""

    text = str(question or "").strip()
    while True:
        shorter = QUESTION_LEADS.sub("", text, count=1)
        if shorter == text:
            break
        text = shorter
    text = text.rstrip(".?!")
    if not text or not 2 <= word_count(text) <= 3:
        return ""
    option = "'" + text[:1].upper() + text[1:] + "?'"
    return option if _two_lines(option, QUOTE_LINE_CHARS + 2) else ""


def _plural(role: str) -> str:
    role = role.strip()
    return role if not role or role.endswith("s") else f"{role}s"


def word_count(text: str) -> int:
    return len([w for w in re.split(r"\s+", text.strip()) if w])


def clean_headline(text: str) -> str:
    """Trim a supplied headline to at most six words, without changing its words."""

    words = [w for w in re.split(r"\s+", str(text or "").strip()) if w]
    return " ".join(words[:MAX_HEADLINE_WORDS])


def headline_for(fmt: str, scenes: list[dict], key: str = "") -> str:
    """The frame-0 tension line for a script, in sentence case.

    A "headline" key on the first scene always wins. Otherwise the line comes from
    real scene data: the company and listed pay for job formats, the library item
    for tip formats. Worlds that set type in capitals upper-case it when drawing.
    """

    first = dict(scenes[0]) if scenes else {}
    if str(first.get("headline") or "").strip():
        return clean_headline(first["headline"])
    kind = str(first.get("kind", ""))
    company = str(first.get("company") or "").strip()
    if kind == "alert_hook" or (fmt == "job_alert" and company):
        role = job_role(first)
        who = _audience(role)
        if company and len(company) <= MAX_COMPANY_CHARS:
            specific = f"{company} pays {_plural(role)}"
            if role and word_count(specific) <= MAX_HEADLINE_WORDS and _two_lines(specific):
                return specific
            general = f"{company} pays {who}" if who else f"What {company} pays"
            if _two_lines(general):
                return general
        return {"interns": "This internship pays", "new grads": "This new grad role pays"}.get(who, "This role pays")
    if kind == "countdown_intro":
        top = _pay(first.get("top"))
        return f"#1 pays {top}" if top else "Wait for number one"
    if kind == "spotlight_intro":
        who = _audience("", str(first.get("noun", "")))
        if company and len(company) <= MAX_COMPANY_CHARS:
            general = f"{company} pays {who}" if who else f"What {company} pays"
            if _two_lines(general):
                return general
        return "What each role pays"
    if kind == "tier_board":
        tiers = [str(row.get("tier", "")) for row in first.get("rows", []) if isinstance(row, dict)]
        return "Who's S tier?" if "S" in tiers else "Who tops the list?"
    if kind == "redline" or fmt == "redline":
        return _quoted_vague(first.get("weak", "")) or _pick(REDLINE_HEADLINES, key or first.get("weak", ""))
    if kind == "chat" or fmt == "chat":
        return _short_question(first.get("question", "")) or _pick(CHAT_HEADLINES, key or first.get("question", ""))
    if kind == "hack" or fmt == "hack":
        before, after = str(first.get("before", "")), str(first.get("after", ""))
        if before and after.startswith(before) and len(after) > len(before):
            return "Add this to the link."
        return _pick(HACK_HEADLINES, key or after)
    return ""


def cover_text_for(fmt: str, scenes: list[dict], key: str = "") -> str:
    """Big words for the cover image: at most four words, from the same data."""

    first = dict(scenes[0]) if scenes else {}
    if str(first.get("cover_text") or "").strip():
        return " ".join(str(first["cover_text"]).split()[:4])
    kind = str(first.get("kind", ""))
    company = str(first.get("company") or "").strip()
    pay = _pay(first.get("pay"))
    if kind == "alert_hook" and company:
        role = job_role(first)
        who = _audience(role)
        for option in (f"{company} pays {_plural(role)}" if role else "", f"{company} pays {who}" if who else "",
                       f"{company} pays {pay}" if pay else ""):
            if option and word_count(option) <= 4 and _two_lines(option):
                return option
    if kind == "countdown_intro" and _pay(first.get("top")):
        return f"#1 pays {_pay(first.get('top'))}"
    if kind == "spotlight_intro" and company and word_count(company) <= 2:
        return f"{company} intern pay" if "intern" in str(first.get("noun", "")) else f"{company} pay"
    if kind == "tier_board":
        return "Intern pay tier list"
    if kind == "redline" or fmt == "redline":
        return "Fix this bullet"
    if kind == "chat" or fmt == "chat":
        # Never the question itself: the cover keeps the frame-0 bubble that already shows it.
        return "Say this instead"
    if kind == "hack" or fmt == "hack":
        return "Try this search"
    headline = headline_for(fmt, scenes, key)
    return " ".join(headline.split()[:4])


def series_for(fmt: str, series: str = "") -> str:
    text = " ".join(str(series or "").split())
    if text:
        return text[:18]
    return FORMAT_SERIES.get(fmt, DEFAULT_SERIES)


LINE_ROLES = ("hook", "context", "pre_reveal", "reveal", "close")


def line_role(scene: dict | None) -> str:
    """The line's dramatic role (the contract's scene "role"), or "" when unset."""

    value = str((scene or {}).get("role") or "")
    return value if value in LINE_ROLES else ""


def job_role(scene: dict | None) -> str:
    """The short job title on job scenes. Scripts planned before the dramatic
    "role" key kept the title under "role"; newer ones keep it in "job_role"."""

    scene = scene or {}
    value = str(scene.get("job_role") or "")
    if value:
        return value
    old = str(scene.get("role") or "")
    return "" if old in LINE_ROLES else old


def send_sentence(line: str) -> str:
    """The send trigger inside a closing line ("Send this to ..."), else its last sentence."""

    sentences = [s for s in re.split(r"(?<=[.!?])\s+", str(line or "").strip()) if s]
    for sentence in sentences:
        if re.match(r"(send|share|tag)\b", sentence, re.I):
            return sentence
    return sentences[-1] if sentences else ""
