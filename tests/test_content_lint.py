"""Tests for the content linter (app/writing/content_lint.py), the loader
(app/writing/content_library.py) and scripts/lint_content.py."""

from __future__ import annotations

import copy
import json
import logging
import subprocess
import sys
from pathlib import Path

import pytest

from app.writing import content_library, content_lint
from app.writing.content_lint import (
    BEAT_SECONDS,
    FIELDS,
    KINDS,
    REASON_CHARS,
    REASON_NO_DEVICE,
    REASON_OPENER,
    REASON_WORDS,
    banned_opener,
    check_hook,
    check_puzzle,
    estimate_seconds,
    lint_file,
    lint_item,
    lint_library,
    run_puzzle,
    tension_devices,
)
from app.writing.libraries import HACKS

ROOT = Path(__file__).resolve().parents[1]
CONTENT_DIR = ROOT / "app" / "writing" / "content"

# One good item per library: the examples in the content schemas (the code puzzle
# adds the send line every item needs).
GOOD = {
    "pov_memes": {
        "id": "oa-link-arrived",
        "topic": "oa",
        "first_frame_text": "POV: the OA link just arrived",
        "phone_ui": {"type": "email", "title": "Online Assessment", "body": "90 minutes \u00b7 2 questions"},
        "lines": [
            {"speaker": "narrator", "text": "Ninety minutes. Two questions.", "expression": "shocked", "screen": ""},
            {"speaker": "narrator", "text": "Question one says easy.", "expression": "sweating", "screen": "'Easy'"},
            {"speaker": "narrator", "text": "Read the constraints first.", "expression": "thinking",
             "screen": "n \u2264 10^5 \u2192 O(n log n)"},
        ],
        "payoff": {"title": "Before you code:", "lines": ["Read constraints", "Pick the complexity", "Then code"]},
        "engagement": {"type": "poll", "question": "How'd your last OA go?",
                       "options": ["Passed", "Pain", "Didn't start"]},
        "send_line": "Send this to whoever has an OA this week.",
        "audio_mood": "tense",
    },
    "code_puzzles": {
        "id": "list-aliasing-grid",
        "language": "python",
        "concept": "aliasing",
        "code": "a = [[0] * 3] * 3\na[0][0] = 1\nprint(a[1][0])",
        "question": "What does this print?",
        "options": ["0", "1", "Error"],
        "answer_index": 1,
        "explain": "* copies the same inner list 3 times.",
        "difficulty": "medium",
        "send_line": "Send this to the friend who swears they know Python.",
    },
    "hot_takes": {
        "id": "leetcode-isnt-the-problem",
        "first_frame_text": "LeetCode isn't your problem.",
        "lines": [
            {"text": "LeetCode isn't your problem.", "role": "hook"},
            {"text": "No OAs at all? That's your resume.", "role": "context"},
            {"text": "Failing the OAs? Then it's LeetCode.", "role": "reveal"},
        ],
        "payoff": {"title": "Find your bottleneck",
                   "lines": ["No OAs \u2192 resume", "No interviews \u2192 OAs", "No offers \u2192 interviews"]},
        "engagement": {"type": "poll", "question": "Agree?", "options": ["Agree", "Cope"]},
        "send_line": "Send this to the friend on problem 500.",
        "opinion": True,
    },
    "resume_spot": {
        "id": "responsible-for-tasks",
        "role_context": "SWE intern resume (example)",
        "bullets": [
            "Built a React dashboard used by 40 TAs",
            "Responsible for various tasks",
            "Cut API latency 35% with Redis caching",
            "Led 4-person team to ship a club app",
        ],
        "weak_index": 1,
        "why_weak": "No action, no result, no number.",
        "rewrite": "Automated grading for 300 students, saving TAs 6 hrs/week",
        "engagement": {"type": "poll", "question": "Which line wastes space?",
                       "options": ["Line 1", "Line 2", "Line 3", "Line 4"]},
        "send_line": "Send this to the friend fixing their resume tonight.",
    },
    "answer_abc": {
        "id": "why-should-we-hire-you",
        "question": "Why should we hire you?",
        "answers": {
            "A": "Honestly, I'm the best candidate you'll see.",
            "B": "I'm hardworking and a fast learner.",
            "C": "I shipped a scheduling app 300 students use. I'd bring that here.",
        },
        "best": "C",
        "why": "Specific proof beats adjectives.",
        "traps": {"A": "arrogant", "B": "generic"},
        "engagement": {"type": "poll", "question": "Which gets the offer?", "options": ["A", "B", "C"]},
        "send_line": "Send this to the friend with an interview this week.",
    },
    "hacks_v2": {
        "id": "google-site-greenhouse",
        "site": "Google",
        "hook": "Find jobs before they hit LinkedIn.",
        "before": "software engineer intern",
        "after": "site:boards.greenhouse.io \"software engineer intern\"",
        "explain": "This searches company job boards directly.",
        "why": "Many roles land here first.",
        "engagement": {"type": "comment_prompt", "prompt": "What search trick should I show next?"},
        "send_line": "Send this to the friend applying to three-week-old postings.",
        "verification": "documented",
        "source": "https://support.google.com/websearch/answer/2466433",
    },
    "playbooks": {
        "id": "ghosted-follow-up",
        "situation": "ghosted",
        "first_frame_text": "Day 23 of 'we'll be in touch'",
        "hook": "Day twenty-three. Still nothing.",
        "steps": ["Send one follow-up on day 7\u201310", "Keep it to two sentences", "Then keep applying"],
        "template": "Hi [name], I'm still very interested in [role]. Any update on timing?",
        "engagement": {"type": "poll", "question": "Longest you've been ghosted?",
                       "options": ["1 week", "1 month", "Still waiting"]},
        "send_line": "Send this to the friend refreshing their inbox.",
    },
}

DROP = object()
FIFTEEN_WORDS = "Read every single line of the prompt twice before you write any code at all."


def changed(kind: str, changes: dict) -> dict:
    """A copy of GOOD[kind] with fields set or dropped; paths like "lines.0.text"."""

    item = copy.deepcopy(GOOD[kind])
    for path, value in changes.items():
        *parents, last = path.split(".")
        target = item
        for key in parents:
            target = target[int(key)] if isinstance(target, list) else target[key]
        key = int(last) if isinstance(target, list) else last
        if value is DROP:
            del target[key]
        else:
            target[key] = value
    return item


# ---------------------------------------------------------------- items


@pytest.mark.parametrize("kind", KINDS)
def test_schema_examples_pass(kind):
    assert lint_item(kind, GOOD[kind]) == []


@pytest.mark.parametrize("kind, field", [(kind, field) for kind in KINDS for field in FIELDS[kind]])
def test_every_schema_field_is_required(kind, field):
    errors = lint_item(kind, changed(kind, {field: DROP}))
    assert any(error.startswith(f"{field}:") for error in errors), errors


def test_unknown_library_and_non_objects():
    with pytest.raises(ValueError):
        lint_item("memes", {})
    with pytest.raises(ValueError):
        lint_library("memes", [])
    assert lint_item("pov_memes", ["not", "an", "item"]) == ["item: must be an object"]


ENGAGEMENT_POLL = {"type": "poll", "question": "Guess?", "options": ["0", "1"]}

# (library, changes to its good item, a problem the linter must report)
BAD = [
    # ids
    ("pov_memes", {"id": DROP}, "id: missing"),
    ("pov_memes", {"id": "OA-Link"}, "id: use kebab-case"),
    ("pov_memes", {"id": "oa_link"}, "id: use kebab-case"),
    ("pov_memes", {"id": "oa--link"}, "id: use kebab-case"),
    ("pov_memes", {"id": "-oa-link"}, "id: use kebab-case"),
    ("pov_memes", {"id": "fmt:oa-link"}, "id: no ':' allowed"),
    ("pov_memes", {"id": "a" * 41}, "id: 41 characters (max 40)"),
    ("pov_memes", {"id": 7}, "id: must be non-empty text"),
    ("pov_memes", {"id": ""}, "id: must be non-empty text"),
    # shape
    ("pov_memes", {"retired": "yes"}, "retired: must be true or false"),
    ("pov_memes", {"retierd": True}, "retierd: unknown key"),
    ("code_puzzles", {"engagement": ENGAGEMENT_POLL},
     "engagement: unknown key (a code puzzle's question and options are its poll)"),
    ("pov_memes", {"first_frame_text": 5}, "first_frame_text: must be text"),
    ("pov_memes", {"first_frame_text": ""}, "first_frame_text: empty"),
    ("pov_memes", {"first_frame_text": "POV: the OA link just arrived "}, "remove leading or trailing spaces"),
    ("pov_memes", {"phone_ui": "email"}, "phone_ui: must be an object"),
    ("pov_memes", {"phone_ui.app": "Mail"}, "phone_ui: unknown key 'app'"),
    ("pov_memes", {"lines": "Ninety minutes."}, "lines: must be a list"),
    ("pov_memes", {"lines.0": "Ninety minutes."}, "lines[0]: must be an object"),
    ("pov_memes", {"lines.0.mood": "tense"}, "lines[0]: unknown key 'mood'"),
    ("resume_spot", {"weak_index": True}, "weak_index: must be a whole number"),
    ("resume_spot", {"weak_index": "1"}, "weak_index: must be a whole number"),
    ("resume_spot", {"weak_index": 4}, "weak_index: 4 is out of range (0-3)"),
    ("code_puzzles", {"answer_index": 3}, "answer_index: 3 is out of range (0-2)"),
    # allowed values
    ("pov_memes", {"topic": "dating"}, "topic: 'dating' is not allowed"),
    ("pov_memes", {"lines.0.speaker": "boss"}, "lines[0].speaker: 'boss' is not allowed"),
    ("pov_memes", {"lines.0.expression": "angry"}, "lines[0].expression: 'angry' is not allowed"),
    ("pov_memes", {"audio_mood": "sad"}, "audio_mood: 'sad' is not allowed"),
    ("hot_takes", {"audio_mood": "sad"}, "audio_mood: 'sad' is not allowed"),
    ("pov_memes", {"phone_ui.type": "slack"}, "phone_ui.type: 'slack' is not allowed"),
    ("code_puzzles", {"language": "javascript"}, "language: 'javascript' is not allowed"),
    ("code_puzzles", {"concept": "recursion"}, "concept: 'recursion' is not allowed"),
    ("code_puzzles", {"difficulty": "expert"}, "difficulty: 'expert' is not allowed"),
    ("hot_takes", {"lines.1.role": "intro"}, "lines[1].role: 'intro' is not allowed"),
    ("answer_abc", {"best": "D"}, "best: 'D' is not allowed"),
    ("answer_abc", {"best": ["C"]}, "best: ['C'] is not allowed"),
    ("hacks_v2", {"verification": "rumor"}, "verification: 'rumor' is not allowed"),
    ("playbooks", {"situation": "Ghosted!"}, "situation: use a short lowercase slug"),
    # the first frame: 40 characters on 2 lines of 20, no banned opener
    ("pov_memes", {"first_frame_text": "POV: " + "a" * 36}, "first_frame_text: 41 characters (max 40)"),
    ("pov_memes", {"first_frame_text": "POV: an extraordinarily long onboarding"},
     "first_frame_text: doesn't fit 2 lines of 20 characters (POV: an | extraordinarily long | onboarding)"),
    ("pov_memes", {"first_frame_text": "POV: supercalifragilisticexpialidocious"}, "doesn't fit 2 lines"),
    ("playbooks", {"first_frame_text": "Here are 3 follow-up rules"}, 'first_frame_text: opens with "Here are"'),
    ("playbooks", {"first_frame_text": "Nov 9: still no reply"}, "first_frame_text: opens with a date"),
    # card and screen lines
    ("pov_memes", {"phone_ui.title": "x" * 41}, "phone_ui.title: 41 characters (max 40)"),
    ("pov_memes", {"phone_ui.body": "x" * 61}, "phone_ui.body: 61 characters (max 60)"),
    ("pov_memes", {"lines.1.screen": "x" * 41}, "lines[1].screen: 41 characters (max 40)"),
    ("pov_memes", {"payoff.title": "x" * 41}, "payoff.title: 41 characters (max 40)"),
    ("pov_memes", {"payoff.lines.0": "x" * 41}, "payoff.lines[0]: 41 characters (max 40)"),
    ("pov_memes", {"payoff.lines": []}, "payoff.lines: 0 entries (1-4 allowed)"),
    ("playbooks", {"steps.0": "x" * 41}, "steps[0]: 41 characters (max 40)"),
    ("playbooks", {"steps": ["Then keep applying"]}, "steps: 1 entries (2-4 allowed)"),
    ("playbooks", {"template": "x" * 151}, "template: 151 characters (max 150)"),
    # spoken lines: the first is the hook, the rest at most 14 words
    ("pov_memes", {"lines": GOOD["pov_memes"]["lines"] * 2}, "lines: 6 entries (1-4 allowed)"),
    ("pov_memes", {"lines.1.text": FIFTEEN_WORDS}, "lines[1].text: 15 words (max 14)"),
    ("pov_memes", {"lines.0.text": "This resume bullet is costing you interviews."},
     "lines[0].text: hook takes about 2.18 s to say (max 1.6 s)"),
    ("hot_takes", {"lines.0.text": "Your resume matters more than you think it does."},
     "lines[0].text: hook is 9 words (max 8)"),
    ("hot_takes", {"lines.2.text": FIFTEEN_WORDS}, "lines[2].text: 15 words (max 14)"),
    ("hot_takes", {"lines": GOOD["hot_takes"]["lines"][:1]}, "lines: 1 entries (2-4 allowed)"),
    ("hot_takes", {"lines.0.role": "context"}, "lines[0].role: the first line is the hook"),
    ("hot_takes", {"lines.1.role": "hook"}, "lines[1].role: only the first line is the hook"),
    ("answer_abc", {"question": "So tell me, why exactly should our team hire you?"},
     "question: hook is 10 words (max 8)"),
    ("hacks_v2", {"hook": "Search smarter."}, f"hook: {REASON_NO_DEVICE}"),
    ("playbooks", {"hook": "Make your follow-up count."}, 'hook: hook opens with "Make your"'),
    # explanations and answers: 90 characters, 14 words
    ("code_puzzles", {"explain": "x" * 91}, "explain: 91 characters (max 90)"),
    ("code_puzzles", {"explain": FIFTEEN_WORDS}, "explain: 15 words (max 14)"),
    ("resume_spot", {"why_weak": "x" * 91}, "why_weak: 91 characters (max 90)"),
    ("answer_abc", {"answers.C": "x" * 91}, "answers.C: 91 characters (max 90)"),
    ("answer_abc", {"why": FIFTEEN_WORDS}, "why: 15 words (max 14)"),
    ("hacks_v2", {"explain": FIFTEEN_WORDS}, "explain: 15 words (max 14)"),
    ("hacks_v2", {"site": "x" * 31}, "site: 31 characters (max 30)"),
    ("hacks_v2", {"before": "x" * 91}, "before: 91 characters (max 90)"),
    # code puzzles
    ("code_puzzles", {"code": "\n".join(["print(1)"] * 7)}, "code: 7 lines (max 6)"),
    ("code_puzzles", {"code": "print('a line that is too long to fit')"}, "code: line 1 is 39 characters (max 34)"),
    ("code_puzzles", {"question": "Guess the output."}, "question: ask a real question (it has no '?')"),
    ("code_puzzles", {"options": ["1"], "answer_index": 0}, "options: 1 entries (2-4 allowed)"),
    ("code_puzzles", {"options": ["0", "1", "2", "3", "4"]}, "options: 5 entries (2-4 allowed)"),
    ("code_puzzles", {"options": ["0", "1", "x" * 26]}, "options[2]: 26 characters (max 25)"),
    ("code_puzzles", {"options": ["1", "1", "Error"]}, "options: two entries are the same"),
    ("code_puzzles", {"options": ["0", "1", " 1"]}, "options: two entries are the same"),
    ("code_puzzles", {"answer_index": 0}, "answer_index: the code prints '1', not '0'"),
    # engagement: exactly one mechanic, asking a real question
    ("pov_memes", {"engagement": DROP}, "engagement: missing"),
    ("pov_memes", {"engagement": ["poll"]}, "engagement: must be an object"),
    ("pov_memes", {"engagement.prompt": "What happened?"}, "engagement: a poll has no prompt (one mechanic per item)"),
    ("hacks_v2", {"engagement.options": ["Yes", "No"]}, "engagement: a comment prompt has no question or options"),
    ("pov_memes", {"engagement.type": "quiz"}, "engagement.type: must be 'poll' or 'comment_prompt'"),
    ("pov_memes", {"engagement.slider": "x"}, "engagement: unknown key 'slider'"),
    ("pov_memes", {"engagement.question": "x" * 60 + "?"}, "engagement.question: 61 characters (max 60)"),
    ("pov_memes", {"engagement.question": "Rate your last OA"}, "engagement.question: ask a real question"),
    ("pov_memes", {"engagement.options": ["Passed"]}, "engagement.options: 1 entries (2-4 allowed)"),
    ("pov_memes", {"engagement.options": ["A", "B", "C", "D", "E"]}, "engagement.options: 5 entries (2-4 allowed)"),
    ("pov_memes", {"engagement.options": ["Passed", "x" * 26]}, "engagement.options[1]: 26 characters (max 25)"),
    ("pov_memes", {"engagement.options": ["Passed", ""]}, "engagement.options[1]: empty"),
    ("pov_memes", {"engagement.options": ["Passed", "passed"]}, "engagement.options: two entries are the same"),
    ("hacks_v2", {"engagement.prompt": "x" * 80 + "?"}, "engagement.prompt: 81 characters (max 80)"),
    ("hacks_v2", {"engagement.prompt": "Drop your best search trick"}, "engagement.prompt: ask a real question"),
    ("answer_abc", {"engagement.options": ["1", "2", "3"]}, "engagement.options: must be A, B, C"),
    ("resume_spot", {"engagement.options": ["Line 1", "Line 2", "Line 3"]},
     "engagement.options: one option per bullet, in order"),
    # the send line
    ("pov_memes", {"send_line": DROP}, "send_line: missing"),
    ("pov_memes", {"send_line": "Share this with whoever has an OA this week."},
     "send_line: must start with 'Send this to'"),
    ("pov_memes", {"send_line": "Send this to a friend."}, "send_line: name a specific recipient"),
    ("pov_memes", {"send_line": "Send this to the friend who's still looking."}, "send_line: too generic"),
    ("pov_memes", {"send_line": "Send this to the friend who needs this."}, "send_line: too generic"),
    ("pov_memes", {"send_line": "Send this to 3 friends with an OA this week."}, "send_line: engagement bait (share bait)"),
    ("pov_memes", {"send_line": "Send this to everyone in your CS class this week."}, "engagement bait (share bait)"),
    ("pov_memes", {"send_line": "Send this to the one friend who has been grinding LeetCode every night since May."},
     "send_line: 15 words (max 14)"),
    ("pov_memes", {"send_line": "Send this to the friend whose OA is " + "x" * 40}, "send_line: 76 characters (max 70)"),
    # characters the renderer can't draw
    ("pov_memes", {"first_frame_text": "POV: the OA link \U0001F62D"},
     "first_frame_text: emoji or other character the renderer can't draw (U+1F62D)"),
    ("pov_memes", {"payoff.lines.0": "Read constraints \u2705"}, "payoff.lines[0]: emoji (U+2705)"),
    ("hot_takes", {"payoff.title": "Find your bottleneck \u2764\ufe0f"}, "payoff.title: emoji (U+FE0F)"),
    ("pov_memes", {"lines.1.text": "Question one\u200b says easy."}, "lines[1].text: invisible or control character (U+200B)"),
    ("pov_memes", {"lines.1.text": "Question one\nsays easy."}, "lines[1].text: invisible or control character (U+000A)"),
    ("code_puzzles", {"code": "a = 1\nif a:\n\tprint(a)"}, "code: invisible or control character (U+0009)"),
    # links only in "source"
    ("hacks_v2", {"explain": "Results come from careerstacked.com directly."}, "explain: no links outside 'source'"),
    ("pov_memes", {"send_line": "Send this to the friend on https://example.com today."},
     "send_line: no links outside 'source'"),
    ("hot_takes", {"payoff.lines.0": "See www.example.org"}, "payoff.lines[0]: no links outside 'source'"),
    # engagement bait and promises
    ("pov_memes", {"lines.2.text": "Comment YES if you agree."}, 'lines[2].text: engagement bait ("comment YES")'),
    ("hacks_v2", {"engagement.prompt": "Comment \"greenhouse\" for more?"},
     'engagement.prompt: engagement bait ("comment YES")'),
    ("hot_takes", {"lines.2.text": "Comment 1 or 2."}, 'engagement bait ("comment YES")'),
    ("hot_takes", {"lines.2.text": "Type YES below."}, 'engagement bait ("type YES")'),
    ("hot_takes", {"lines.2.text": "Comment if this was you."}, 'engagement bait ("comment if")'),
    ("hot_takes", {"payoff.lines.0": "Like if you agree"}, 'payoff.lines[0]: engagement bait ("like if")'),
    ("hot_takes", {"payoff.lines.0": "Smash that like"}, 'engagement bait ("like if")'),
    ("hot_takes", {"lines.2.text": "Tag a friend who needs this."}, 'engagement bait ("tag a friend")'),
    ("hot_takes", {"lines.2.text": "Tag 3 friends."}, 'engagement bait ("tag a friend")'),
    ("hot_takes", {"lines.2.text": "Follow for more takes."}, 'engagement bait ("follow for")'),
    ("hot_takes", {"lines.2.text": "Follow me for part 2."}, 'engagement bait ("follow for")'),
    ("hot_takes", {"lines.2.text": "Double tap if you agree."}, "engagement bait (vote or react bait)"),
    ("hot_takes", {"lines.2.text": "Vote with a heart."}, "engagement bait (vote or react bait)"),
    ("playbooks", {"template": "Hi [name], the rest is in the link in bio."}, "template: promises a link, DM or part 2"),
    ("pov_memes", {"payoff.lines.0": "DM me for the template"}, "payoff.lines[0]: promises a link, DM or part 2"),
    ("hot_takes", {"lines.2.text": "Comment RESUME and I'll send it."}, "lines[2].text: promises a link"),
    ("hot_takes", {"lines.2.text": "Part 2 tomorrow."}, "lines[2].text: promises a link, DM or part 2"),
    # one ask each: the send line shares, the engagement field asks
    ("hot_takes", {"payoff.lines.2": "Share this with your roommate"},
     "payoff.lines[2]: the send line is the only share ask"),
    ("pov_memes", {"lines.2.text": "Comment below what you'd do."}, "lines[2].text: the engagement field is the only ask"),
    # profanity: nothing stronger than "dang"
    ("hot_takes", {"lines.1.text": "No OAs at all? That's a hell of a resume."}, "lines[1].text: profanity ('hell')"),
    ("pov_memes", {"lines.1.text": "Damn, question one says easy."}, "lines[1].text: profanity ('Damn')"),
    ("pov_memes", {"payoff.title": "WTF is this OA"}, "payoff.title: profanity ('WTF')"),
    # no real companies in skits, takes, resume examples, answers or playbooks
    ("hot_takes", {"lines.1.text": "Google won't read your GPA."}, "lines[1].text: names a real company (Google)"),
    ("pov_memes", {"phone_ui.title": "Meta's Online Assessment"}, "phone_ui.title: names a real company (Meta)"),
    ("resume_spot", {"bullets.0": "Interned at Amazon on the payments team"}, "bullets[0]: names a real company (Amazon)"),
    ("answer_abc", {"answers.C": "I shipped an app at Stripe that 300 students use."},
     "answers.C: names a real company (Stripe)"),
    ("playbooks", {"template": "Hi [name], any update from Netflix on timing?"}, "template: names a real company (Netflix)"),
    # no stock statistics
    ("hot_takes", {"lines.1.text": "Studies show recruiters skim resumes."}, "lines[1].text: reads as an unsourced statistic"),
    ("resume_spot", {"why_weak": "Recruiters spend 6 seconds on it."}, "why_weak: reads as an unsourced statistic"),
    ("playbooks", {"steps.0": "Only 2% of applicants follow up"}, "steps[0]: reads as an unsourced statistic"),
    ("answer_abc", {"why": "9 out of 10 recruiters want proof."}, "why: reads as an unsourced statistic"),
    # framing: skits are hypothetical, takes are opinions, resumes are examples
    ("pov_memes", {"first_frame_text": "The OA link just arrived"}, "first_frame_text: start skits with 'POV:'"),
    ("hot_takes", {"opinion": False}, "opinion: must be true"),
    ("hot_takes", {"opinion": "true"}, "opinion: must be true"),
    ("resume_spot", {"role_context": "SWE intern resume"}, "role_context: label it as an example"),
    ("resume_spot", {"role_context": "SWE intern resume (example) for a big tech"}, "role_context: 42 characters (max 40)"),
    # resume spots
    ("resume_spot", {"bullets": GOOD["resume_spot"]["bullets"][:2]}, "bullets: 2 entries (3-4 allowed)"),
    ("resume_spot", {"bullets.0": "x" * 61}, "bullets[0]: 61 characters (max 60)"),
    ("resume_spot", {"bullets.2": "Responsible for various tasks"}, "bullets: two entries are the same"),
    ("resume_spot", {"rewrite": "Automated grading for 300 students, saving TAs " + "x" * 30},
     "rewrite: 77 characters (max 70)"),
    ("resume_spot", {"rewrite": "Automated grading for every student in the course"}, "rewrite: needs a number"),
    # answer A/B/C
    ("answer_abc", {"answers.C": DROP}, "answers.C: missing"),
    ("answer_abc", {"answers.D": "Maybe?"}, "answers: unknown key 'D'"),
    ("answer_abc", {"answers.B": "Honestly, I'm the best candidate you'll see."}, "answers: two entries are the same"),
    ("answer_abc", {"traps": {"A": "arrogant"}}, "traps: label each answer except the best one (A, B)"),
    ("answer_abc", {"traps.C": "best"}, "traps: label each answer except the best one (A, B)"),
    ("answer_abc", {"traps.A": "x" * 26}, "traps.A: 26 characters (max 25)"),
    # hacks: checkable, sourced, new
    ("hacks_v2", {"verification": DROP}, "verification: missing"),
    ("hacks_v2", {"source": DROP}, "source: missing"),
    ("hacks_v2", {"source": "support.google.com/websearch/answer/2466433"},
     "source: a documented claim links the official doc"),
    ("hacks_v2", {"verification": "community", "source": "https://www.reddit.com/r/cscareerquestions"},
     "source: say that the behaviour is community-reported"),
    ("hacks_v2", {"verification": "community", "source": "Community reports, checked by hand"},
     "explain: community-reported behaviour needs cautious wording"),
    ("hacks_v2", {"after": "software engineer intern"}, "after: same as before"),
    ("hacks_v2", {"after": HACKS[2]["after"]}, "after: already in libraries.HACKS"),
    # a source on any other item is checked too
    ("hot_takes", {"verification": "documented", "source": "my friend said so"},
     "source: a documented claim links the official doc"),
    ("hot_takes", {"source": ""}, "source: empty"),
]


@pytest.mark.parametrize("kind, changes, expected", BAD, ids=[f"{kind}-{expected[:40]}" for kind, _, expected in BAD])
def test_breaking_a_rule_is_reported(kind, changes, expected):
    errors = lint_item(kind, changed(kind, changes))
    assert any(expected in error for error in errors), errors


# (library, changes that keep the item valid): the near misses of the rules above
ALLOWED = [
    ("pov_memes", {"id": "a" * 40}),
    ("pov_memes", {"id": "oa-2027"}),
    ("pov_memes", {"retired": True}),
    ("pov_memes", {"retired": False}),
    ("pov_memes", {"lines": GOOD["pov_memes"]["lines"][:1]}),
    ("pov_memes", {"lines.1.screen": ""}),
    ("pov_memes", {"engagement": {"type": "comment_prompt", "prompt": "What was on your last OA?"}}),
    ("pov_memes", {"lines.1.text": "Part 2 of the OA says easy."}),
    ("pov_memes", {"payoff.lines.0": "n \u2264 10^5 \u2192 O(n log n) \u00b7 done"}),
    ("pov_memes", {"first_frame_text": "POV: the recruiter finally replied"}),
    ("hot_takes", {"audio_mood": "chill"}),
    ("hot_takes", {"source": "Our own opinion."}),
    ("hot_takes", {"lines.1.text": "Dang. No OAs at all? That's your resume."}),
    ("hot_takes", {"lines.1.text": "I'd like it if you checked your resume first."}),
    ("hot_takes", {"payoff.title": "Built with Node.js"}),
    ("playbooks", {"steps.0": "Follow up on day 7"}),
    ("playbooks", {"steps.1": "Check the price tag first"}),
    ("resume_spot", {"bullets.0": "Tagged 400 support tickets by urgency"}),
    ("resume_spot", {"bullets.0": "Shipped a shell script that saved 5 hrs/week"}),
    ("answer_abc", {"best": "A", "traps": {"B": "generic", "C": "rambling"}}),
    ("hacks_v2", {"why": "Google indexes these boards first."}),
    ("hacks_v2", {"before": "linkedin.com/jobs/search?keywords=intern"}),
    ("hacks_v2", {"verification": "community", "source": "Community reports on r/cscareerquestions, Dec 2026",
                  "explain": "This usually surfaces company job boards."}),
    ("code_puzzles", {"code": "print(\"open\".upper())", "options": ["open", "OPEN", "Error"],
                      "explain": "upper() returns a new string."}),
    ("code_puzzles", {"code": "import math\nprint(math.floor(-2.5))", "options": ["-2", "-3", "Error"],
                      "explain": "floor rounds down, toward minus infinity."}),
]


@pytest.mark.parametrize("kind, changes", ALLOWED, ids=[f"{kind}-{i}" for i, (kind, _) in enumerate(ALLOWED)])
def test_near_misses_are_allowed(kind, changes):
    assert lint_item(kind, changed(kind, changes)) == []


# ---------------------------------------------------------------- hooks

GOOD_HOOKS = {
    "Ninety minutes. Two questions.": ["number"],
    "Interns make $50/hr?": ["number"],
    "Week 1. 0 offers.": ["number", "negation"],
    "Same job. Different pay.": ["contrast"],
    "Remote or in-office?": ["contrast"],
    "GPA vs projects?": ["contrast"],
    "Guess what this intern makes.": ["challenge"],
    "Can you spot the bug?": ["challenge"],
    "Which line gets cut?": ["challenge"],
    "Find jobs before they hit LinkedIn.": ["challenge"],
    "Stop writing cover letters.": ["negative_command"],
    "Quit applying blind.": ["negative_command"],
    "Don't list your GPA.": ["negative_command", "negation"],
    "POV: your first standup": ["identity"],
    "CS majors, read this.": ["identity"],
    "If you're a junior, read this.": ["identity"],
    "LeetCode isn't your problem.": ["negation"],
    "Nobody reads your objective.": ["negation"],
}


@pytest.mark.parametrize("hook, devices", GOOD_HOOKS.items())
def test_good_hooks_pass_and_name_their_devices(hook, devices):
    assert check_hook(hook) == []
    assert tension_devices(hook) == devices


def test_hook_without_a_device():
    assert tension_devices("They spot talent fast.") == []  # a challenge verb mid-sentence isn't a challenge
    assert check_hook("Why should we hire you?") == [REASON_NO_DEVICE]
    assert check_hook("Why should we hire you?", need_device=False) == []


def test_hook_length_limits():
    assert REASON_WORDS.format(11) in check_hook("You really need to read this one before applying anywhere today.")
    long_words = "Internationalization responsibilities overwhelm undergraduates"
    assert REASON_CHARS.format(len(long_words)) in check_hook(long_words)
    assert check_hook("This resume bullet is costing you interviews.")[0] == "hook takes about 2.18 s to say (max 1.6 s)"


@pytest.mark.parametrize("hook, opener", [
    ("Apply to these 3 roles today", '"Apply to"'),
    ("Make your resume 2x better", '"Make your"'),
    ("Tip: never lie on a resume", '"Tip:"'),
    ("Pro tip - stop applying blind", '"Tip:"'),
    ("Here are 3 OA mistakes", '"Here are"'),
    ("When they ask your weakness", '"When they ask"'),
    ("Nov 9: 3 new roles", "a date"),
    ("11/9: 3 new roles", "a date"),
    ("2026-11-09: 3 new roles", "a date"),
    ("Stripe, Figma and Lyft are hiring", "a list of company names"),
    ("Google and Meta pay interns", "a list of company names"),
])
def test_banned_openers(hook, opener):
    assert banned_opener(hook) == opener
    assert REASON_OPENER.format(opener) in check_hook(hook)


@pytest.mark.parametrize("hook", [
    "LeetCode and GPA don't matter.", "Make it make sense.", "Here's the fix.", "Applying to 400 jobs?",
    "Tipping point: 400 jobs", "May I see your resume?",
])
def test_openers_that_are_fine(hook):
    assert banned_opener(hook) == ""


def test_speech_estimate_reads_numbers_money_and_acronyms_aloud():
    assert estimate_seconds("$61.90/hr") == pytest.approx(estimate_seconds("sixty one ninety an hour"))
    assert estimate_seconds("23 days") == pytest.approx(estimate_seconds("twenty three days"))
    assert estimate_seconds("GPA") == pytest.approx(estimate_seconds("gee pee ay"))
    assert estimate_seconds("Two. Two.") - estimate_seconds("Two two") == pytest.approx(BEAT_SECONDS)


# ---------------------------------------------------------------- code puzzles


def test_puzzle_with_the_right_answer_passes():
    assert check_puzzle("print(sorted({3, 1, 2}))", "[1, 2, 3]") == []
    assert check_puzzle("from collections import Counter\nprint(Counter('aab')['a'])", "2") == []


def test_puzzle_with_the_wrong_answer_fails():
    assert check_puzzle("print(1 + 1)", "3") == ["answer_index: the code prints '2', not '3'"]


def test_puzzle_that_raises_fails():
    assert check_puzzle("print(1 / 0)", "0") == ["code: raised ZeroDivisionError: division by zero"]


def test_puzzle_with_a_warning_fails():
    problems = check_puzzle("print(1 is 1)", "True")  # implementation-defined: Python warns about it
    assert len(problems) == 1 and problems[0].startswith("code: wrote to stderr") and "SyntaxWarning" in problems[0]


def test_puzzle_that_hangs_times_out(monkeypatch):
    monkeypatch.setattr(content_lint, "TIMEOUT_SECONDS", 0.5)
    assert check_puzzle("while True:\n    pass", "1") == ["code: timed out after 0.5 s"]


def test_puzzle_with_a_syntax_error_fails():
    assert check_puzzle("print(", "1")[0].startswith("code: syntax error on line 1")


@pytest.mark.parametrize("code", [
    "import os\nprint(os.getcwd())",
    "from os import path",
    "import socket",
    "import subprocess",
    "import urllib.request",
    "import requests",
    "import random\nprint(random.random())",
    "from . import helpers",
    "open('notes.txt', 'w').write('hi')",
    "print(open('/etc/hostname').read())",
    "print(eval('1 + 1'))",
    "exec('print(1)')",
    "name = input()",
    "__import__('os')",
    "print(().__class__.__base__.__subclasses__())",
    "print(getattr(print, '__self__'))",
])
def test_dangerous_puzzles_fail_without_running(code, monkeypatch):
    monkeypatch.setattr(content_lint, "run_puzzle", lambda code: pytest.fail("unsafe code was run"))
    problems = check_puzzle(code, "x")
    assert problems and all(problem.startswith("code: ") for problem in problems), problems


def test_import_messages():
    assert check_puzzle("import requests", "x") == ["code: imports requests (standard library only)"]
    assert check_puzzle("import os", "x") == ["code: imports os (no files, network, processes or interpreter internals)"]


def test_puzzles_run_isolated():
    code = (
        "import os, sys\n"
        "print(sorted(set(os.environ) - {'LC_CTYPE'}))\n"  # Python may set LC_CTYPE itself (PEP 538)
        "print(os.getcwd())\n"
        "print(repr(sys.stdin.read()))\n"
        "print(sys.flags.isolated, sys.flags.no_site)"
    )
    output, problem = run_puzzle(code)
    assert problem == ""
    environment, folder, stdin, flags = output.splitlines()
    assert environment == "[]"
    assert Path(folder).name.startswith("puzzle-") and not Path(folder).exists()
    assert stdin == "''"
    assert flags == "1 1"


def test_puzzles_run_in_parallel_and_keep_their_ids():
    puzzles = [
        changed("code_puzzles", {"id": f"plus-one-{n}", "code": f"print({n} + 1)", "options": [str(n), str(n + 1), "Error"]})
        for n in range(6)
    ]
    puzzles[3]["answer_index"] = 0
    report = lint_library("code_puzzles", puzzles)
    assert report["errors"] == [("plus-one-3", "answer_index: the code prints '4', not '3'")]
    assert (report["live"], report["retired"], report["invalid"]) == (5, 0, 1)


# ---------------------------------------------------------------- libraries and files


def test_library_counts_and_retired_items():
    live = GOOD["hot_takes"]
    retired = changed("hot_takes", {"id": "old-take", "first_frame_text": "GPA isn't your problem.", "retired": True})
    broken = changed("hot_takes", {"id": "broken-take", "first_frame_text": "Projects beat grades.", "opinion": False})
    report = lint_library("hot_takes", [live, retired, broken])
    assert (report["live"], report["retired"], report["invalid"]) == (1, 1, 1)
    assert report["errors"] == [("broken-take", "opinion: must be true (a hot take is framed as an opinion)")]


def test_retired_items_are_still_checked():
    report = lint_library("hot_takes", [changed("hot_takes", {"retired": True, "opinion": False})])
    assert (report["live"], report["retired"], report["invalid"]) == (0, 1, 0)
    assert report["errors"] == [("leetcode-isnt-the-problem", "opinion: must be true (a hot take is framed as an opinion)")]


def test_ids_and_headlines_are_unique():
    same_id = changed("playbooks", {"first_frame_text": "Day 30 of silence"})
    same_frame = changed("playbooks", {"id": "ghosted-again", "first_frame_text": "day 23 of 'we\u2019ll be in touch'"})
    report = lint_library("playbooks", [GOOD["playbooks"], same_id, same_frame])
    assert report["errors"] == [
        ("ghosted-follow-up", "id: duplicate (item #1 has it)"),
        ("ghosted-again", "first_frame_text: same as ghosted-follow-up"),
    ]
    assert report["live"] == 1


def test_library_labels_and_shape():
    report = lint_library("playbooks", [GOOD["playbooks"], "not an item", {"situation": "ghosted"}])
    assert ("#2", "item: must be an object") in report["errors"]
    assert ("#3", "id: missing") in report["errors"]
    assert (report["live"], report["invalid"]) == (1, 2)
    assert lint_library("playbooks", {"id": "x"})["errors"] == [("(file)", "must be a JSON array of items")]
    assert lint_library("playbooks", []) == {"kind": "playbooks", "live": 0, "retired": 0, "invalid": 0, "errors": []}


def write(folder: Path, kind: str, items: object) -> Path:
    path = folder / f"{kind}.json"
    path.write_text(json.dumps(items, indent=2), encoding="utf-8")
    return path


def test_lint_file(tmp_path):
    assert lint_file(write(tmp_path, "pov_memes", [GOOD["pov_memes"]]))["live"] == 1
    label, error = lint_file(write(tmp_path, "povmemes", []))["errors"][0]
    assert label == "(file)" and error.startswith("unknown library; name it one of: pov_memes, code_puzzles")
    (tmp_path / "hot_takes.json").write_text("[{", encoding="utf-8")
    label, error = lint_file(tmp_path / "hot_takes.json")["errors"][0]
    assert label == "(file)" and error.startswith("not readable")
    (tmp_path / "playbooks.json").write_text('[{"id": "a", "id": "b"}]', encoding="utf-8")
    assert lint_file(tmp_path / "playbooks.json")["errors"] == [("(file)", "not readable: duplicate key 'id'")]


# ---------------------------------------------------------------- the loader


@pytest.fixture
def content_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(content_library, "CONTENT_DIR", tmp_path)
    content_library.clear_cache()
    yield tmp_path
    content_library.clear_cache()


def test_load_without_a_file(content_dir):
    assert content_library.load("pov_memes") == []
    assert content_library.by_id("pov_memes", "oa-link-arrived") is None


def test_load_skips_retired_and_failing_items(content_dir, caplog):
    live = GOOD["pov_memes"]
    retired = changed("pov_memes", {"id": "old-oa", "first_frame_text": "POV: the old OA link", "retired": True})
    broken = changed("pov_memes", {"id": "broken-oa", "first_frame_text": "POV: a broken OA link", "topic": "x"})
    write(content_dir, "pov_memes", [live, retired, broken])
    with caplog.at_level(logging.INFO, logger="app.writing.content_library"):
        assert content_library.load("pov_memes") == [live]
    assert "pov_memes: 1 live, 1 retired, 1 skipped (failed lint)" in caplog.text
    assert "oa" not in caplog.text.replace("pov_memes", "").lower()  # counts only: no ids or text
    assert content_library.by_id("pov_memes", "oa-link-arrived") == live
    assert content_library.by_id("pov_memes", "old-oa") is None
    assert content_library.by_id("pov_memes", "old-oa", include_retired=True)["retired"] is True
    assert content_library.by_id("pov_memes", "broken-oa", include_retired=True) is None
    assert content_library.by_id("pov_memes", "missing") is None


def test_load_keeps_the_first_of_two_items_with_one_id(content_dir):
    second = changed("pov_memes", {"first_frame_text": "POV: another OA link"})
    write(content_dir, "pov_memes", [GOOD["pov_memes"], second])
    assert content_library.load("pov_memes") == [GOOD["pov_memes"]]
    assert content_library.by_id("pov_memes", "oa-link-arrived") == GOOD["pov_memes"]


def test_load_reads_once_and_hands_out_copies(content_dir):
    write(content_dir, "playbooks", [GOOD["playbooks"]])
    first = content_library.load("playbooks")
    first[0]["steps"].append("changed by a caller")
    content_library.by_id("playbooks", "ghosted-follow-up")["hook"] = "changed by a caller"
    write(content_dir, "playbooks", [])
    assert content_library.load("playbooks") == [GOOD["playbooks"]]  # cached, and unchanged
    content_library.clear_cache()
    assert content_library.load("playbooks") == []


def test_load_survives_a_broken_file(content_dir, caplog):
    (content_dir / "hot_takes.json").write_text("[{", encoding="utf-8")
    write(content_dir, "answer_abc", {"id": "not-a-list"})
    with caplog.at_level(logging.WARNING, logger="app.writing.content_library"):
        assert content_library.load("hot_takes") == []
        assert content_library.load("answer_abc") == []
    assert "hot_takes is unreadable" in caplog.text
    assert "answer_abc is not a JSON array" in caplog.text


def test_load_rejects_unknown_libraries(content_dir):
    with pytest.raises(ValueError):
        content_library.load("memes")
    with pytest.raises(ValueError):
        content_library.by_id("memes", "x")


# ---------------------------------------------------------------- the script and the repo's content


def run_script(folder: Path) -> subprocess.CompletedProcess:
    script = ROOT / "scripts" / "lint_content.py"
    return subprocess.run([sys.executable, str(script), str(folder)], capture_output=True, text=True, timeout=60)


def test_script_reports_each_problem_with_its_id(tmp_path):
    write(tmp_path, "pov_memes", [changed("pov_memes", {"topic": "dating"})])
    write(tmp_path, "hot_takes", [GOOD["hot_takes"]])
    write(tmp_path, "povmemes", [])
    done = run_script(tmp_path)
    assert done.returncode == 1
    assert "pov_memes.json: 0 live, 0 retired, 1 invalid" in done.stdout
    assert "  oa-link-arrived: topic: 'dating' is not allowed" in done.stdout
    assert "hot_takes.json: 1 live, 0 retired, 0 invalid" in done.stdout
    assert "code_puzzles.json: no file yet" in done.stdout
    assert "  (file): unknown library" in done.stdout
    assert done.stdout.strip().endswith("2 problems; see above.")


def test_script_passes_clean_libraries(tmp_path):
    for kind in KINDS:
        write(tmp_path, kind, [GOOD[kind]])
    done = run_script(tmp_path)
    assert done.returncode == 0, done.stdout
    assert done.stdout.strip().endswith("OK: no problems.")


def test_repo_content_lints_clean():
    assert (CONTENT_DIR / "README.md").exists()
    problems = [
        f"{path.name} {label}: {error}"
        for path in sorted(CONTENT_DIR.glob("*.json"))
        for label, error in lint_file(path)["errors"]
    ]
    assert problems == []
