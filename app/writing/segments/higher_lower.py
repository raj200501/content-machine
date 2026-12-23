"""Higher or Lower: three real postings, two rounds, a bet you can lose (GROWTH_PLAN.md 4.2, #1).

The first card shows its posted pay; the viewer bets whether the second pays more or less,
then the second becomes the anchor for the final round. Predicting raises curiosity,
questions draw comments and surprise drives sends; the reel is 10-15 s and loops.

Data rules (house rules, section 4.1):
- real postings the tracker saw on its board in the last 3 days, intern roles, posted in
  US dollars per hour, whole-dollar pay;
- all three in the same unit; each step's ranges do not overlap and are at least 10% apart,
  so there are no ties and no judgment calls;
- the full posted range and the city on every card, and where the pay was posted;
- no chain within 90 days, no posting more than once a week, no poll answer again within
  30 days; three different companies per chain.
"""

from __future__ import annotations

import re
from datetime import date, timedelta

from app.writing import formats
from app.writing.formats import FormatScript
from app.writing.segments import SegmentContext, SegmentSpec, register

NAME = "higher_lower"
GAP = 1.10  # each step at least 10% apart
POSTING_COOLDOWN_DAYS = 7
ANSWER_COOLDOWN_DAYS = 30
CHAIN_COOLDOWN_DAYS = 90
HASHTAGS = ["#internships", "#csmajor", "#techjobs", "#salary", "#swe"]
CLOSERS = ["How many did you get?", "Two for two? Be honest.", "Did you call both?"]

ROLE_WORDS = (
    ("machine learning", "ML"), (" ml ", "ML"), ("firmware", "firmware"), ("embedded", "embedded"),
    ("security", "security"), ("android", "Android"), ("ios", "iOS"), ("mobile", "mobile"),
    ("frontend", "frontend"), ("front end", "frontend"), ("backend", "backend"), ("back end", "backend"),
    ("infrastructure", "infra"), ("data scien", "data science"), ("analytics", "analytics"), ("data", "data"),
    ("product design", "design"), ("designer", "design"), ("design", "design"), ("product manag", "product"),
    ("robotics", "robotics"), ("hardware", "hardware"), ("quant", "quant"), ("research", "research"),
    ("software", "software"), ("engineer", "engineering"),
)
STATES = {
    "california": "CA", "new york": "NY", "washington": "WA", "texas": "TX", "massachusetts": "MA",
    "illinois": "IL", "colorado": "CO", "georgia": "GA", "pennsylvania": "PA", "ohio": "OH", "michigan": "MI",
    "virginia": "VA", "oregon": "OR", "arizona": "AZ", "florida": "FL", "north carolina": "NC", "utah": "UT",
    "new jersey": "NJ", "maryland": "MD", "minnesota": "MN",
}
BOARDS = {"greenhouse": "Greenhouse", "lever.co": "Lever", "ashbyhq": "Ashby", "workday": "Workday",
          "smartrecruiters": "SmartRecruiters", "myworkdayjobs": "Workday"}


# ------------------------------------------------------------------ data --


def _whole(value: float) -> bool:
    return abs(value - round(value)) < 0.005


OFF_AUDIENCE = re.compile(r"\bMBA\b", re.IGNORECASE)  # business-school roles: not for a CS audience


def _eligible(job) -> bool:
    pay = job.pay
    return bool(
        pay and job.usd and job.level == "intern" and pay.unit == "hour" and job.company and job.url
        and 10 <= pay.low <= pay.high <= 250 and _whole(pay.low) and _whole(pay.high)
        and not OFF_AUDIENCE.search(job.title or "")
    )


def _single(job) -> bool:
    return job.pay.high <= job.pay.low * 1.0001


def _higher(a, b) -> bool:
    return b.pay.low >= a.pay.high * GAP


def _lower(a, b) -> bool:
    return b.pay.high * GAP <= a.pay.low


def _direction(a, b) -> str | None:
    if _higher(a, b):
        return "higher"
    if _lower(a, b):
        return "lower"
    return None


def pay_text(job) -> str:
    low, high = round(job.pay.low), round(job.pay.high)
    return f"${low}/hr" if low == high else f"${low}–${high}/hr"


def spoken_pay(job) -> str:
    """Digits the voice reads as words ("45", "42 to 50"); captions show the same digits."""

    low, high = round(job.pay.low), round(job.pay.high)
    return f"{low}" if low == high else f"{low} to {high}"


def role_word(job) -> str:
    title = f" {job.title.lower()} "
    for needle, word in ROLE_WORDS:
        if needle in title:
            return word
    return "intern"


def clean_title(title: str) -> str:
    text = re.sub(r"[\[(][^\])]*20\d\d[^\])]*[\])]", " ", title)  # "(Summer 2027)", "[2027]"
    text = re.sub(r"\b(summer|fall|winter|spring)?\s*20\d\d\b", " ", text, flags=re.I)
    text = re.sub(r"\s*[-–,]\s*(?=$)", "", text)
    text = re.sub(r"\s{2,}", " ", text).strip(" -–,")
    return text[:46].rsplit(" ", 1)[0] if len(text) > 46 else text


def clean_location(location: str) -> str:
    loc = formats.screen_location(location or "")
    loc = re.sub(r"^(hybrid|remote|onsite|on-site)\s*[-–:]\s*", "", loc, flags=re.I)
    loc = re.sub(r"\s+and \d+ more.*$", "", loc, flags=re.I)
    loc = loc.split(" or ")[0].split(" • ")[0].split("•")[0].strip()
    match = re.match(r"^US-([A-Z]{2})-(.+)$", loc)
    if match:
        loc = f"{match.group(2)}, {match.group(1)}"
    parts = [part.strip() for part in loc.split(",") if part.strip()]
    if len(parts) >= 2:
        state = STATES.get(parts[1].lower(), parts[1])
        loc = f"{parts[0]}, {state}" if len(state) <= 3 else parts[0]
    elif parts:
        loc = parts[0]
    loc = re.sub(r"\s*\((HQ|Remote)\)", "", loc).strip()
    return loc or "United States"


def board_name(job) -> str:
    for url in (job.url, job.alt_url):
        lowered = (url or "").lower()
        for needle, name in BOARDS.items():
            if needle in lowered:
                return name
    return "company careers page"


def seen_on(job, run_date):
    """The day the tracker last saw the posting on its board (never later than the run date)."""

    raw = str((job.metadata or {}).get("seen_at") or "")[:10]
    try:
        seen = date.fromisoformat(raw)
    except ValueError:
        return run_date
    return min(seen, run_date)


def seen_text(jobs, run_date) -> str:
    days = sorted({seen_on(job, run_date) for job in jobs})
    if len(days) == 1:
        return f"on {days[0]:%b %-d}"
    return f"between {days[0]:%b %-d} and {days[-1]:%b %-d}"


def _card(job, run_date) -> dict:
    seen = seen_on(job, run_date)
    return {
        "company": job.company,
        "role": clean_title(job.title),
        "location": clean_location(job.location),
        "pay": pay_text(job),
        "low": round(job.pay.low),
        "high": round(job.pay.high),
        "value": round(job.pay.high) if _single(job) else round((job.pay.low + job.pay.high) / 2),
        "source": f"Posted pay · {board_name(job)} · {seen:%b %-d}",
        "as_of": f"{job.company} posting, {board_name(job)}, seen {seen:%b %-d}",
        "item_id": job.item_id,
        "url": job.url,
    }


def chain_key(a, b, c) -> str:
    return f"{a.item_id}-{b.item_id}-{c.item_id}"


def _recently_used(ctx: SegmentContext) -> tuple[set[str], set[int], set[int]]:
    """(chain keys in 90 days, posting ids used in 7 days, poll-answer ids used in 30 days)."""

    chains: set[str] = set()
    week: set[int] = set()
    month_answers: set[int] = set()
    dates = getattr(ctx, "hook_dates", {}) or {}
    for key in ctx.used_keys(NAME):
        chains.add(key)
        when = dates.get(f"fmt:{NAME}:{key}")
        age = (ctx.run_date - when).days if when else 0  # undated: treat as today (most cautious)
        ids = [int(part) for part in key.split("-") if part.isdigit()]
        if age < POSTING_COOLDOWN_DAYS:
            week.update(ids)
        if age < ANSWER_COOLDOWN_DAYS and ids:
            month_answers.add(ids[-1])
    return chains, week, month_answers


MAX_POOL = 40


def chains(ctx: SegmentContext) -> list[tuple]:
    """Every valid (a, b, c, d1, d2) for today, best first (fresh postings, mixed directions)."""

    used_chains, used_week, used_answers = _recently_used(ctx)
    pool = [job for job in ctx.available() if _eligible(job) and job.item_id not in used_week]
    # The search below is cubic: keep it to the freshest postings (40 -> at most 64k chains).
    pool = sorted(pool, key=lambda job: (job.days_old if job.days_old is not None else 60, job.item_id))[:MAX_POOL]
    anchors = [job for job in pool if _single(job)]
    found = []
    for a in anchors:
        for b in anchors:
            if b.company == a.company:
                continue
            d1 = _direction(a, b)
            if not d1:
                continue
            for c in pool:
                if c.company in (a.company, b.company) or c.item_id in used_answers:
                    continue
                d2 = _direction(b, c)
                if not d2 or chain_key(a, b, c) in used_chains:
                    continue
                found.append((a, b, c, d1, d2))
    rng = ctx.rng

    def score(chain) -> float:
        a, b, c, d1, d2 = chain
        age = sum((job.days_old if job.days_old is not None else 60) for job in (a, b, c)) / 3
        mixed = 1.0 if d1 != d2 else 0.0  # "higher, then lower" surprises more than two of a kind
        return mixed * 2 - age / 30 + rng.random() * 1.5

    found.sort(key=score, reverse=True)
    return found


# --------------------------------------------------------------- script --


def build(ctx: SegmentContext) -> FormatScript | None:
    options = chains(ctx)
    if not options:
        return None
    a, b, c, d1, d2 = options[0]
    rng = ctx.rng
    day = ctx.day_number
    cards = [_card(job, ctx.run_date) for job in (a, b, c)]
    round_two = f"{c.company} {role_word(c)}."
    closer = rng.choice(CLOSERS)
    lines = [
        f"Higher or lower than {spoken_pay(a)}?",
        f"{spoken_pay(b)}. {d1.capitalize()}.",
        f"{round_two} Higher or lower than {spoken_pay(b)}?",
        "Lock it in.",
        f"{spoken_pay(c)}. {d2.capitalize()}.",
        closer,
    ]
    base = {
        "kind": "hl", "world": "paper", "show": True, "captions": False, "speaker": "mascot", "cards": cards, "d1": d1, "d2": d2,
        "day": day, "series": "HIGHER OR LOWER", "headline2": "FINAL ROUND", "intern": bool(ctx.intern),
    }
    scenes = [
        {**base, "stage": "ask", "role": "hook", "starter": "slam", "headline": "Higher or lower?",
         # The highlighted word is a coin flip, never the answer (frame 0 must not give it away).
         "highlight": ctx.rng.choice(["HIGHER", "LOWER?"]), "interrupts": [],
         "cover_text": "Higher or lower?"},
        {**base, "stage": "reveal1", "role": "reveal", "interrupts": [{"kind": "punch", "at": 0.5}],
         "sfx": [{"name": "stamp", "at": 0.5}]},
        {**base, "stage": "ask2", "role": "context", "interrupts": [], "sfx": [{"name": "swoosh", "at": 0.05}]},
        {**base, "stage": "lock", "role": "pre_reveal", "interrupts": [], "pause_after": 0.5,
         "sfx": [{"name": "tick", "at": 0.15}, {"name": "tick", "at": 0.55}]},
        {**base, "stage": "reveal2", "role": "reveal", "interrupts": [{"kind": "punch", "at": 0.52}],
         "sfx": [{"name": "stamp", "at": 0.52}]},
        {**base, "stage": "close", "role": "close", "interrupts": []},
    ]
    question = f"{c.company} {role_word(c)} intern: higher or lower than ${round(b.pay.high)}/hr?"
    sources = [f"{i}. {card['company']} · {card['role']} · {card['location']} · {card['pay']}"
               for i, card in enumerate(cards, start=1)]
    caption = "\n".join([
        "Higher or lower? Three real internship postings, two rounds.",
        "",
        *sources,
        "",
        f"Pay is the range listed on each posting, seen by our tracker {seen_text((a, b, c), ctx.run_date)}. "
        "The intern is fictional. The jobs and pay are real.",
    ])
    script = FormatScript(
        format=NAME,
        variant=chain_key(a, b, c),
        lines=lines,
        scenes=scenes,
        caption=caption,
        hashtags=list(HASHTAGS),
        jobs=[a, b, c],
    )
    script.meta = {
        "series": "HIGHER OR LOWER",
        "loop": True,
        "segment": NAME,
        "intern": bool(ctx.intern),
        "addon": {"type": "poll", "question": question[:120], "options": ["Higher", "Lower"]},
        "audio_mood": "upbeat",
        "first_comment": "Sources: " + " | ".join(f"{card['company']}: {card['url']}" for card in cards),
        "show_day": day,
    }
    script.variant_settings = {"intern": bool(ctx.intern)}
    return script


def supply(ctx: SegmentContext) -> int:
    """At most one a day, and only while a fresh chain exists (target: 4 a week)."""

    return 1 if chains(ctx) else 0


SPEC = register(SegmentSpec(
    name=NAME,
    build=build,
    supply=supply,
    category="openings_job_alert",
    series="HIGHER OR LOWER",
    voice_mode="tts",
    description="Guess whether the next real internship posting pays more or less. Two rounds, a poll on the last.",
))
