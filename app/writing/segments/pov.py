"""POV: a beat from the intern's week, voice-free, with a payoff card worth saving
(GROWTH_PLAN.md 4.2, #3).

Material comes from ``pov_memes.json``: edited skits, each with 3-4 beats (an expression
change on every beat), a phone screen that sets the scene, a payoff card of concrete tips,
a send line, and a poll or a comment prompt. The reel is voice-free: each beat holds for
its reading time, and the payoff card holds long enough to read. Instagram music plays
under it (``audio_mood``). No item repeats within the recent window.
"""

from __future__ import annotations

import re

from app.writing import content_library
from app.writing.formats import FormatScript
from app.writing.segments import SegmentContext, SegmentSpec, register

NAME = "pov"
LIBRARY = "pov_memes"
REPEAT_DAYS = 60  # an item can come back after this many days (library growth adds new ones)
SERIES = "POV"
COVER_WORDS = 4  # the studio's cover limit
MIN_SECONDS = 9.0  # whole reel; the render check's floor is 8 s
PAYOFF_MAX_HOLD = 6.0  # the voice-free engine's longest hold (voice.VOICE_FREE_HOLD)


def cover_text(first: str) -> str:
    """At most four words that read as a whole: the frame-0 line itself, else its first
    sentence ("POV: 12/15 tests passed."), else just "POV:" plus its first three words
    cut at a clause end, never mid-phrase like "POV: 'so impressed!' Still"."""

    words = first.split()
    if len(words) <= COVER_WORDS:
        return first
    sentences = re.findall(r".+?[.!?]['\u2019\"]?(?=\s|$)", first)
    if sentences and len(sentences[0].split()) <= COVER_WORDS:
        return sentences[0].strip()
    clause = re.split(r"[,:;]\s+", " ".join(words[1:]), maxsplit=1)[0] if words[0].endswith(":") else ""
    if clause and len(clause.split()) <= COVER_WORDS - 1:
        return f"{words[0]} {clause}"
    return SERIES
TOPIC_TAGS = {
    "oa": "#codinginterview", "leetcode": "#leetcode", "interview": "#techinterview", "recruiter": "#internship",
    "internship": "#internship", "resume": "#resume", "job_search": "#jobsearch", "offer": "#newgrad",
    "first_job": "#softwareengineer", "codebase": "#softwareengineer",
}
BASE_TAGS = ["#csmajor", "#computerscience", "#techinternship", "#swe"]


def usable(item: dict) -> bool:
    lines = item.get("lines") or []
    payoff = item.get("payoff") or {}
    return bool(
        str(item.get("first_frame_text") or "").strip() and 2 <= len(lines) <= 4
        and all(str(line.get("text") or "").strip() for line in lines)
        and str(payoff.get("title") or "").strip() and 2 <= len(payoff.get("lines") or []) <= 4
    )


def payoff_hold(payoff: dict) -> float:
    """Long enough to skim the card once (people save it to read again), 2.8-3.6 s."""

    words = len(str(payoff.get("title") or "").split()) + sum(len(str(line).split()) for line in payoff.get("lines") or [])
    return round(min(max(0.9 + words / 7.5, 2.8), 3.6), 2)


def beat_hold(text: str) -> float:
    """A beat stays up for a quick read: short lines, read at about 4 words a second."""

    return round(min(max(0.55 + len(text.split()) / 4.2, 1.2), 2.8), 2)


def addon_for(item: dict) -> dict | None:
    engagement = item.get("engagement") or {}
    if engagement.get("type") == "poll":
        options = [str(option) for option in engagement.get("options") or []]
        question = str(engagement.get("question") or "")
        if question and 2 <= len(options) <= 4 and all(len(option) <= 25 for option in options) and len(question) <= 120:
            return {"type": "poll", "question": question, "options": options}
    if engagement.get("type") == "comment_prompt" and str(engagement.get("prompt") or "").strip():
        return {"type": "comment_prompt", "prompt": str(engagement["prompt"]).strip()}
    return None


def candidates(ctx: SegmentContext) -> list[dict]:
    return [item for item in ctx.fresh_items(NAME, content_library.items(LIBRARY, ctx.db), days=REPEAT_DAYS) if usable(item)]


def build(ctx: SegmentContext) -> FormatScript | None:
    items = candidates(ctx)
    if not items:
        return None
    item = items[0]
    beats = item["lines"]
    payoff = item["payoff"]
    phone = item.get("phone_ui") or {}
    first = " ".join(str(item["first_frame_text"]).split())
    base = {
        "kind": "pov", "world": "paper", "show": True, "captions": False, "headline": first, "phone": phone,
        "day": ctx.day_number, "series": SERIES, "intern": True, "interrupts": [],
        "payoff": {"title": str(payoff["title"]), "lines": [str(line) for line in payoff["lines"]]},
        "send_line": str(item.get("send_line") or ""),
    }
    lines: list[str] = []
    scenes: list[dict] = []
    for index, beat in enumerate(beats):
        lines.append(" ".join(str(beat["text"]).split()))
        scenes.append({
            **base, "stage": "beat", "beat": index, "speaker": str(beat.get("speaker") or "narrator"),
            "expression": str(beat.get("expression") or "neutral"), "screen": str(beat.get("screen") or ""),
            "role": "hook" if index == 0 else "context", "hold": beat_hold(str(beat["text"])),
            **({"starter": "react", "cover_text": cover_text(first)} if index == 0 else {}),
        })
    lines.append(" ".join(str(payoff["title"]).split()))
    # The render check rejects reels under 8 s: a short skit gives its payoff card the rest.
    hold = payoff_hold(payoff)
    hold = min(PAYOFF_MAX_HOLD, max(hold, MIN_SECONDS - sum(scene["hold"] for scene in scenes)))
    scenes.append({**base, "stage": "payoff", "role": "reveal", "hold": round(hold, 2), "expression": "happy",
                   "sfx": [{"name": "pop", "at": 0.05}]})
    tag = TOPIC_TAGS.get(str(item.get("topic") or ""), "#codinglife")
    caption_lines = [first, "", str(payoff["title"])] + [f"- {line}" for line in payoff["lines"]]
    if item.get("send_line"):
        caption_lines += ["", str(item["send_line"])]
    caption_lines += ["", "The intern is fictional. The advice is real."]
    script = FormatScript(
        format=NAME,
        variant=str(item["id"]),
        lines=lines,
        scenes=scenes,
        caption="\n".join(caption_lines),
        hashtags=[tag] + [t for t in BASE_TAGS if t != tag][:4],
        jobs=[],
    )
    meta = {
        "series": SERIES,
        "loop": True,
        "segment": NAME,
        "intern": True,
        "voice_mode": "none",
        "audio_mood": str(item.get("audio_mood") or "upbeat"),
        "show_day": ctx.day_number,
        "library_item": str(item["id"]),
    }
    addon = addon_for(item)
    if addon:
        meta["addon"] = addon
    source = re.search(r"https?://\S+", str(item.get("source") or ""))
    if source and item.get("verification") == "documented":
        meta["first_comment"] = "Source for the tip: " + source.group(0).rstrip(").,")
    script.meta = meta
    script.variant_settings = {"voice_mode": "none"}
    return script


def supply(ctx: SegmentContext) -> int:
    return min(2, len(candidates(ctx)))


SPEC = register(SegmentSpec(
    name=NAME,
    build=build,
    supply=supply,
    category="motivational_community",
    series=SERIES,
    voice_mode="none",
    fiction=True,
    library="pov_memes",
    repeat_days=REPEAT_DAYS,
    description="A voice-free beat from the intern's week with a payoff card of real tips.",
))
