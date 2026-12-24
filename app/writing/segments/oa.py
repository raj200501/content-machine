"""Intern vs the OA: a few lines of Python, three seconds, then the answer and why
(GROWTH_PLAN.md 4.2, #5).

Material comes from ``code_puzzles.json``. The content linter runs every snippet, so each
answer is the real output. The reel shows the code and the options, a three-second timer
runs, the answer lights up, and one line says why. There's a poll with the real output and
the common wrong answers. No item repeats within the recent window: when every puzzle has
run recently the segment sits out.
"""

from __future__ import annotations

import re

from app.publishing.addons import normalize_addon
from app.writing import content_library
from app.writing.formats import FormatScript
from app.writing.segments import SegmentContext, SegmentSpec, register

NAME = "oa"
LIBRARY = "code_puzzles"
REPEAT_DAYS = 60  # an item can come back after this many days (library growth adds new ones)
SERIES = "INTERN VS THE OA"
LETTERS = "ABCD"
HASHTAGS = ["#python", "#codinginterview", "#leetcode", "#csmajor", "#learntocode"]
CLOSERS = ["Did you get it?", "Be honest. Did you get it?", "Got it in three seconds?"]
DEFAULT_QUESTION = "What does this print?"


def _headline_ok(text: str) -> bool:
    """2-6 words that wrap into at most two lines of 16 characters (the frame-0 rule)."""

    words = text.split()
    if not 2 <= len(words) <= 6:
        return False
    lines, current = [], ""
    for word in words:
        trial = f"{current} {word}".strip()
        if len(trial) <= 16:
            current = trial
        else:
            lines.append(current)
            current = word
    lines.append(current)
    return len(lines) <= 2 and all(0 < len(line) <= 16 for line in lines)


def headline(item: dict) -> str:
    question = " ".join(str(item.get("question") or "").split())
    return question if _headline_ok(question) else DEFAULT_QUESTION


def usable(item: dict) -> bool:
    code = str(item.get("code") or "")
    options = item.get("options") or []
    answer = item.get("answer_index")
    return bool(
        code.strip() and 2 <= len(options) <= 4 and isinstance(answer, int) and 0 <= answer < len(options)
        and len(code.split("\n")) <= 6 and max(len(line) for line in code.split("\n")) <= 36
        and all(0 < len(str(option)) <= 25 for option in options) and str(item.get("explain") or "").strip()
    )


def _source_url(item: dict) -> str:
    match = re.search(r"https?://\S+", str(item.get("source") or ""))
    return match.group(0).rstrip(").,") if match else ""


def candidates(ctx: SegmentContext) -> list[dict]:
    return [item for item in ctx.fresh_items(NAME, content_library.items(LIBRARY, ctx.db), days=REPEAT_DAYS) if usable(item)]


def build(ctx: SegmentContext) -> FormatScript | None:
    items = candidates(ctx)
    if not items:
        return None
    # Easy and medium first: the reel is judged in three seconds.
    order = {"easy": 0, "medium": 1, "hard": 2}
    items.sort(key=lambda item: order.get(str(item.get("difficulty")), 1))
    item = items[0]
    answer = int(item["answer_index"])
    letter = LETTERS[answer]
    options = [str(option) for option in item["options"]]
    question = headline(item)
    closer = ctx.rng.choice(CLOSERS)
    lines = [
        question,
        "Three seconds.",
        f"It's {letter}.",
        " ".join(str(item["explain"]).split()),
        closer,
    ]
    base = {
        "kind": "oa", "world": "paper", "show": True, "captions": False, "speaker": "mascot",
        "code": str(item["code"]), "options": options, "answer": answer, "question": question,
        "day": ctx.day_number, "series": SERIES, "intern": bool(ctx.intern), "closer": closer,
    }
    scenes = [
        {**base, "stage": "ask", "role": "hook", "starter": "slam", "headline": question, "interrupts": [],
         "cover_text": question},
        {**base, "stage": "count", "role": "pre_reveal", "interrupts": [], "pause_after": 1.5,
         "sfx": [{"name": "tick", "at": 0.6}, {"name": "tick", "at": 1.2}, {"name": "tick", "at": 1.8}]},
        {**base, "stage": "reveal", "role": "reveal", "interrupts": [{"kind": "punch", "at": 0.05}],
         "sfx": [{"name": "ding", "at": 0.05}]},
        {**base, "stage": "explain", "role": "context", "interrupts": []},
        {**base, "stage": "close", "role": "close", "interrupts": [], "headline": closer},
    ]
    source = _source_url(item)
    # Puzzles share questions ("What does this print?") and generated ones have no source, so the
    # round keeps each caption distinct: the duplicate check takes a live post with a reel's caption
    # for that reel's own.
    number = ctx.series_number(NAME)
    caption = "\n".join(filter(None, [
        f"Intern vs the OA, round {number}: {question}" if number else f"Intern vs the OA: {question}",
        "",
        "Three seconds. Lock in your answer, then check the poll.",
        "",
        f"Source: {source}" if source else "",
        "The intern is fictional. The code runs exactly as shown (Python 3).",
    ]))
    script = FormatScript(
        format=NAME,
        variant=str(item["id"]),
        lines=lines,
        scenes=scenes,
        caption=caption,
        hashtags=list(HASHTAGS),
        jobs=[],
    )
    poll_question = question if len(question) <= 120 else DEFAULT_QUESTION
    poll = {"type": "poll", "question": poll_question, "options": options}
    if normalize_addon(poll)[0] is None:  # e.g. "[]" or "HELLO" vs "hello": vote by the pills' letters
        poll["options"] = ["ABCD"[index] for index in range(len(options))]
    script.meta = {
        "series": SERIES,
        "loop": True,
        "segment": NAME,
        "intern": bool(ctx.intern),
        "addon": poll,
        "answer": f"{letter}: {options[answer]}",
        "audio_mood": "tense",
        "first_comment": f"Answer: {letter}) {options[answer]}. {item['explain']}" + (f" Source: {source}" if source else ""),
        "show_day": ctx.day_number,
        "library_item": str(item["id"]),
    }
    script.variant_settings = {"intern": bool(ctx.intern)}
    return script


def supply(ctx: SegmentContext) -> int:
    return min(1, len(candidates(ctx)))


SPEC = register(SegmentSpec(
    name=NAME,
    build=build,
    supply=supply,
    category="interview_prep",
    series=SERIES,
    voice_mode="tts",
    fiction=True,
    library="code_puzzles",
    repeat_days=REPEAT_DAYS,
    description="A few lines of Python, three seconds to answer, then the output and why.",
))
