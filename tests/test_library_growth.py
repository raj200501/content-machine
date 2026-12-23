"""Weekly growth of the content libraries (app/writing/library_growth.py) and the merged
accessor content_library.items(). The model is always a fake: these tests never touch the
network. The tip libraries (redlines, chats) keep their own test in test_formats.py."""

from __future__ import annotations

import copy
import json
import time
import re
from datetime import datetime, timezone

import pytest

import app.writing.library_growth as growth
from app.config import Settings
from app.db import Database
from app.writing import content_library, content_lint

SETTINGS = Settings(llm_api_key="k", llm_base_url="https://llm.test/v1")
KINDS = growth.CONTENT_KINDS

# Two hand-written items per library, for a temporary content folder: the examples the model
# imitates, and what a generated item may not repeat.
HANDWRITTEN = {
    "pov_memes": [
        {
            "id": "oa-link-arrived", "topic": "oa", "first_frame_text": "POV: the OA link just arrived",
            "phone_ui": {"type": "email", "title": "Online Assessment", "body": "90 minutes · 2 questions"},
            "lines": [
                {"speaker": "narrator", "text": "Ninety minutes. Two questions.", "expression": "shocked", "screen": ""},
                {"speaker": "narrator", "text": "Read the constraints first.", "expression": "thinking",
                 "screen": "n ≤ 10^5"},
            ],
            "payoff": {"title": "Before you code:", "lines": ["Read constraints", "Pick the complexity", "Then code"]},
            "engagement": {"type": "poll", "question": "How'd your last OA go?",
                           "options": ["Passed", "Pain", "Didn't start"]},
            "send_line": "Send this to whoever has an OA this week.", "audio_mood": "tense",
        },
        {
            "id": "ghosted-after-final", "topic": "ghosting", "first_frame_text": "POV: day 12 after the final round",
            "phone_ui": {"type": "email", "title": "Inbox", "body": "0 new messages"},
            "lines": [
                {"speaker": "mascot", "text": "Twelve days. Zero emails.", "expression": "crying", "screen": "Inbox (0)"},
                {"speaker": "narrator", "text": "Send one short follow-up, then keep applying.", "expression": "neutral",
                 "screen": ""},
            ],
            "payoff": {"title": "After a final round:", "lines": ["Day 7: one follow-up", "Keep applying meanwhile"]},
            "engagement": {"type": "comment_prompt", "prompt": "What's the longest you've waited after a final round?"},
            "send_line": "Send this to the friend refreshing their inbox.", "audio_mood": "emotional",
        },
    ],
    "code_puzzles": [
        {
            "id": "list-aliasing-grid", "language": "python", "concept": "aliasing",
            "code": "a = [[0] * 3] * 3\na[0][0] = 1\nprint(a[1][0])", "question": "What does this print?",
            "options": ["0", "1", "Error"], "answer_index": 1, "explain": "* copies the same inner list 3 times.",
            "difficulty": "medium", "send_line": "Send this to the friend who swears they know Python.",
        },
        {
            "id": "mutable-default-list", "language": "python", "concept": "mutable_default",
            "code": "def add(x, seen=[]):\n    seen.append(x)\n    return seen\nadd(1)\nprint(add(2))",
            "question": "What does this print?", "options": ["[2]", "[1, 2]", "Error"], "answer_index": 1,
            "explain": "The default list is made once and shared by every call.", "difficulty": "medium",
            "send_line": "Send this to the friend who uses lists as default arguments.",
        },
    ],
    "hot_takes": [
        {
            "id": "leetcode-isnt-the-problem", "first_frame_text": "LeetCode isn't your problem.",
            "lines": [
                {"text": "LeetCode isn't your problem.", "role": "hook"},
                {"text": "No OAs at all? That's your resume.", "role": "context"},
                {"text": "Failing the OAs? Then it's LeetCode.", "role": "reveal"},
            ],
            "payoff": {"title": "Find your bottleneck",
                       "lines": ["No OAs → resume", "No interviews → OAs", "No offers → interviews"]},
            "engagement": {"type": "poll", "question": "Agree?", "options": ["Agree", "Cope"]},
            "send_line": "Send this to the friend on problem 500.", "opinion": True,
        },
        {
            "id": "optional-cover-letters", "first_frame_text": "Cover letters? Don't bother.",
            "lines": [
                {"text": "Cover letters? Don't bother.", "role": "hook"},
                {"text": "Spend that hour tailoring your resume instead.", "role": "reveal"},
            ],
            "payoff": {"title": "Where the hour goes", "lines": ["Tailor the top 3 bullets", "Match the posting's words"]},
            "engagement": {"type": "poll", "question": "Do you write optional cover letters?",
                           "options": ["Always", "Never", "Only for dream jobs"]},
            "send_line": "Send this to the friend on cover letter number nine.", "opinion": True,
        },
    ],
    "resume_spot": [
        {
            "id": "responsible-for-tasks", "role_context": "SWE intern resume (example)",
            "bullets": ["Built a React dashboard used by 40 TAs", "Responsible for various tasks",
                        "Cut API latency 35% with Redis caching", "Led 4-person team to ship a club app"],
            "weak_index": 1, "why_weak": "No action, no result, no number.",
            "rewrite": "Automated grading for 300 students, saving TAs 6 hrs/week",
            "engagement": {"type": "poll", "question": "Which line wastes space?",
                           "options": ["Line 1", "Line 2", "Line 3", "Line 4"]},
            "send_line": "Send this to the friend fixing their resume tonight.",
        },
        {
            "id": "tutorial-todo-app", "role_context": "Frontend intern resume (example)",
            "bullets": ["Built a to-do app following a tutorial", "Shipped a study planner 120 classmates use weekly",
                        "Cut bundle size from 2 MB to 600 KB"],
            "weak_index": 0, "why_weak": "Everyone followed that tutorial. Show what you built alone.",
            "rewrite": "Built a habit tracker with offline sync; 45 daily users",
            "engagement": {"type": "poll", "question": "Which line wastes space?",
                           "options": ["Line 1", "Line 2", "Line 3"]},
            "send_line": "Send this to the friend with three tutorial apps on their resume.",
        },
    ],
    "answer_abc": [
        {
            "id": "why-should-we-hire-you", "question": "Why should we hire you?",
            "answers": {"A": "Honestly, I'm the best candidate you'll see.", "B": "I'm hardworking and a fast learner.",
                        "C": "I shipped a scheduling app 300 students use. I'd bring that here."},
            "best": "C", "why": "Specific proof beats adjectives.", "traps": {"A": "arrogant", "B": "generic"},
            "engagement": {"type": "poll", "question": "Which gets the offer?", "options": ["A", "B", "C"]},
            "send_line": "Send this to the friend with an interview this week.",
        },
        {
            "id": "greatest-weakness", "question": "What's your greatest weakness?",
            "answers": {"A": "I'm a perfectionist, honestly.",
                        "B": "I froze presenting once, so I joined a demo club. Much better now.",
                        "C": "I don't really have any weaknesses."},
            "best": "B", "why": "A real weakness plus what you did about it.", "traps": {"A": "cliche", "C": "dodges"},
            "engagement": {"type": "poll", "question": "Which answer gets the offer?", "options": ["A", "B", "C"]},
            "send_line": "Send this to the friend whose weakness is perfectionism.",
        },
    ],
    "playbooks": [
        {
            "id": "ghosted-follow-up", "situation": "ghosted", "first_frame_text": "Day 23 of 'we'll be in touch'",
            "hook": "Day twenty-three. Still nothing.",
            "steps": ["Send one follow-up on day 7–10", "Keep it to two sentences", "Then keep applying"],
            "template": "Hi [name], I'm still very interested in [role]. Any update on timing?",
            "engagement": {"type": "poll", "question": "Longest you've been ghosted?",
                           "options": ["1 week", "1 month", "Still waiting"]},
            "send_line": "Send this to the friend refreshing their inbox.",
        },
        {
            "id": "first-week-broke-the-build", "situation": "first_week", "first_frame_text": "Broke the build on day 2?",
            "hook": "Day two. You broke the build.",
            "steps": ["Say it in the team channel first", "Post the fix or the revert", "Add a test so it can't repeat"],
            "template": "Heads up: my change in [PR] broke the build. Reverting now, fix with a test by [time].",
            "engagement": {"type": "poll", "question": "Ever broken something in your first week?",
                           "options": ["Yes", "Not yet", "Don't ask"]},
            "send_line": "Send this to the intern who just broke the build.",
        },
    ],
}

# One valid model draft per library: no id (growth adds it), and nothing it repeats above.
DRAFTS = {
    "pov_memes": {
        "topic": "career_fair", "first_frame_text": "POV: the booth line is 40 deep",
        "phone_ui": {"type": "notes", "title": "Career fair plan", "body": "Booth 12 · Booth 30 · Booth 7"},
        "lines": [
            {"speaker": "narrator", "text": "Forty people. One recruiter.", "expression": "shocked", "screen": "Line: 40"},
            {"speaker": "mascot", "text": "My pitch is twelve seconds long, max.", "expression": "sweating", "screen": ""},
            {"speaker": "narrator", "text": "Lead with one project, then ask one question.", "expression": "thinking",
             "screen": "project → question"},
        ],
        "payoff": {"title": "Your 20-second pitch:",
                   "lines": ["Name and year", "One project with a result", "One question about the team"]},
        "engagement": {"type": "comment_prompt", "prompt": "What's the first line of your career fair pitch?"},
        "send_line": "Send this to the friend rehearsing their pitch in line.", "audio_mood": "upbeat",
    },
    "code_puzzles": {
        "language": "python", "concept": "slicing", "code": "s = \"stressed\"\nprint(s[::-1])",
        "question": "What does this print?", "options": ["stressed", "desserts", "Error"], "answer_index": 1,
        "explain": "A step of -1 walks the string backwards.", "difficulty": "easy",
        "send_line": "Send this to the friend who reverses strings with a loop.", "audio_mood": "upbeat",
    },
    "hot_takes": {
        "first_frame_text": "Side projects need users, not stars.",
        "lines": [
            {"text": "Side projects need users, not stars.", "role": "hook"},
            {"text": "Ten real users teach you more than a thousand stars.", "role": "context"},
            {"text": "Ship it to your dorm floor first. Then fix what breaks.", "role": "reveal"},
        ],
        "payoff": {"title": "Before you add features:",
                   "lines": ["Get 10 people to use it", "Watch where they get stuck", "Fix that first"]},
        "engagement": {"type": "poll", "question": "How many people use your side project?",
                       "options": ["Just me", "Friends", "Strangers", "It's not live"]},
        "send_line": "Send this to the friend polishing a project nobody has opened.", "opinion": True,
        "audio_mood": "hype",
    },
    "resume_spot": {
        "role_context": "Data intern resume (example)",
        "bullets": ["Built an ETL job loading 2M rows nightly into Postgres", "Worked with data to find insights",
                    "Cut a dashboard query from 40 s to 3 s with an index"],
        "weak_index": 1, "why_weak": "Which data? What insight? Who used it?",
        "rewrite": "Found 3 checkout drop-off points in 90 days of event logs",
        "engagement": {"type": "poll", "question": "Which line would you cut?", "options": ["Line 1", "Line 2", "Line 3"]},
        "send_line": "Send this to the friend whose resume says 'insights' twice.", "audio_mood": "tense",
    },
    "answer_abc": {
        "question": "Walk me through a bug you fixed.",
        "answers": {"A": "Honestly, my code doesn't really have bugs.",
                    "B": "Empty carts crashed checkout. I wrote a failing test, then fixed it.",
                    "C": "There were a lot of bugs, so I just kept debugging until it worked."},
        "best": "B", "why": "Symptom, method, fix. That's the whole story.", "traps": {"A": "arrogant", "C": "no method"},
        "engagement": {"type": "poll", "question": "Which answer gets the offer?", "options": ["A", "B", "C"]},
        "send_line": "Send this to the friend whose debugging method is print statements.",
    },
    "playbooks": {
        "situation": "offer_deadline", "first_frame_text": "Offer due in 48 hours?",
        "hook": "Two offers. Forty-eight hours.",
        "steps": ["Thank them and confirm the deadline", "Tell the other team your timeline",
                  "Ask once for a short extension"],
        "template": "Hi [name], thank you for the offer! I'm finishing one other process. Could I have until [date] "
                    "to decide?",
        "engagement": {"type": "poll", "question": "Ever asked for more time on an offer?",
                       "options": ["Yes, got it", "Yes, they said no", "Too scared to ask"]},
        "send_line": "Send this to the friend with an offer and a final round.", "audio_mood": "tense",
    },
}
OTHER_SEND_LINE = "Send this to the friend with a deadline on Monday."


def changed(kind: str, changes: dict | None = None, base: dict | None = None) -> dict:
    """A copy of a draft with fields set; paths like "lines.0.text" reach inside."""

    item = copy.deepcopy(base if base is not None else DRAFTS[kind])
    for path, value in (changes or {}).items():
        *parents, last = path.split(".")
        target = item
        for key in parents:
            target = target[int(key)] if isinstance(target, list) else target[key]
        target[int(last) if isinstance(target, list) else last] = value
    return item


def generated(kind: str, changes: dict | None = None) -> dict:
    """A draft as growth stores it: under its "g-" id."""

    item = changed(kind, changes)
    return {"id": growth.generated_id(kind, item), **item}


class FakeModel:
    """Stands in for the model. Drafts what a test queues per library; grades every item with
    `grade` the first time and `regrade` after a rewrite; rewrites return `revised`."""

    def __init__(self, drafts=None, grade=9, regrade=9, revised=None, numbered=True):
        self.drafts = drafts if drafts is not None else {kind: [copy.deepcopy(DRAFTS[kind])] for kind in KINDS}
        self.grade, self.regrade, self.revised = grade, regrade, revised or {}
        self.numbered = numbered  # rewrites come back as asked, {"n": <entry>, "item": ...}, in order
        self.calls: list[tuple[str, str | None]] = []

    def __call__(self, settings, messages, max_tokens=3000):
        system, prompt = messages[0]["content"], messages[-1]["content"]
        if "grade these" in prompt:
            kind = next((k for k in KINDS if growth.GRADER_NOTES[k] in system), None)
            again = ("grade", kind) in self.calls
            self.calls.append(("grade", kind))
            count = len(json.loads(prompt[prompt.rindex("\n["):]))
            return json.dumps([{"grade": self.regrade if again else self.grade, "fix": "sharper hook"}] * count)
        kind = next((k for k in KINDS if growth.FORMAT_HELP[k] in prompt), None)
        if prompt.startswith("Rewrite each item"):
            self.calls.append(("revise", kind))
            reply = self.revised.get(kind, [])
            if self.numbered:  # a test that writes its own wrappers gets them as written
                reply = [entry if isinstance(entry, dict) and ("n" in entry or "item" in entry) else {"n": number, "item": entry}
                         for number, entry in enumerate(reply, 1)]
            return json.dumps(reply)
        self.calls.append(("draft", kind))  # kind None: a tip library (redlines, chats)
        reply = self.drafts.get(kind, [])
        return reply if isinstance(reply, str) else json.dumps(reply)


@pytest.fixture
def library(tmp_path, monkeypatch):
    folder = tmp_path / "content"
    folder.mkdir()
    for kind, items in HANDWRITTEN.items():
        (folder / f"{kind}.json").write_text(json.dumps(items), encoding="utf-8")
    monkeypatch.setattr(content_library, "CONTENT_DIR", folder)
    content_library.clear_cache()
    yield folder
    content_library.clear_cache()


@pytest.fixture
def db(tmp_path):
    database = Database(tmp_path / "db.sqlite")
    database.init_db()
    return database


def new_stats() -> dict:
    return {"generated": 0, "kept": 0, "rejected": []}


def grow(db, kind: str, model: FakeModel, monkeypatch) -> tuple[int, dict]:
    monkeypatch.setattr(growth, "_chat", model)
    stats = new_stats()
    return growth.grow_kind(db, SETTINGS, kind, stats=stats), stats


def store(db, kind: str, item: dict, *, active: int = 1, created_at: str | None = None) -> None:
    growth._ensure_table(db)
    with db.connect() as conn:
        conn.execute(
            "INSERT INTO generated_items(kind, payload_json, score, created_at, active) VALUES (?, ?, 9, ?, ?)",
            (kind, json.dumps(item), created_at or datetime.now(timezone.utc).isoformat(), active),
        )


def use(db, kind: str, item_ids: list[str]) -> None:
    """Scripts that used these items, as the planner records them."""

    topic = db.insert_content_topic({
        "day": "2026-12-01", "slot_index": 0, "scheduled_at": "2026-12-01T09:00:00", "category": "x",
        "hook_style": "x", "title": "x", "angle": "x", "company": "", "source_item_ids": [], "freshness_score": 0,
    })
    for item_id in item_ids:
        db.insert_script({
            "topic_id": topic, "script_date": "2026-12-01", "scheduled_at": "2026-12-01T09:00:00", "hook": "x",
            "beats": [], "cta": "", "full_script": "x", "caption": "x", "hashtags": "", "source_notes": "",
            "compliance_notes": "", "fact_status": "ok", "evidence": [],
            "metadata": {"hook_id": content_library.hook_id(kind, item_id)},
        })


# ---------------------------------------------------------------- the fixtures themselves


def test_fixtures_are_valid():
    for kind in KINDS:
        report = content_lint.lint_library(kind, HANDWRITTEN[kind])
        assert report["errors"] == [], (kind, report["errors"])
        assert growth.check_generated(kind, generated(kind)) == [], kind


# ---------------------------------------------------------------- one library at a time


@pytest.mark.parametrize("kind", KINDS)
def test_a_valid_draft_is_kept_under_a_stable_generated_id(kind, library, db, monkeypatch):
    model = FakeModel()
    kept, stats = grow(db, kind, model, monkeypatch)
    assert kept == 1 and stats["kept"] == 1, stats["rejected"]
    [(key, item)] = growth.generated_items(db, kind)
    assert key == item["id"] and re.fullmatch(r"g-[0-9a-f]{10}", key)
    assert item == generated(kind)  # the id is a hash of the content: same item, same id
    assert content_lint.lint_item(kind, item) == []
    assert content_library.items(kind, db)[-1] == item
    assert model.calls == [("draft", kind), ("grade", kind)]
    assert stats["grades"][kind] == [9.0]


@pytest.mark.parametrize("kind", KINDS)
def test_a_draft_that_fails_lint_never_reaches_the_grader(kind, library, db, monkeypatch):
    broken = {key: value for key, value in DRAFTS[kind].items() if key != "send_line"}
    model = FakeModel(drafts={kind: [broken]})
    kept, stats = grow(db, kind, model, monkeypatch)
    assert kept == 0 and growth.generated_items(db, kind) == []
    assert any(reason.startswith(f"{kind}: send_line: missing") for reason in stats["rejected"]), stats["rejected"]
    assert model.calls == [("draft", kind), ("revise", kind)]  # sent back once to be fixed, never graded


@pytest.mark.parametrize("kind", KINDS)
def test_a_draft_graded_below_8_is_not_kept(kind, library, db, monkeypatch):
    model = FakeModel(grade=5)
    kept, stats = grow(db, kind, model, monkeypatch)
    assert kept == 0 and growth.generated_items(db, kind) == []
    assert stats["grades"][kind] == [5.0]
    assert ("revise", kind) not in model.calls  # 5 is too far off for a rewrite


@pytest.mark.parametrize("kind", KINDS)
def test_a_near_miss_gets_one_rewrite_and_must_score_8_again(kind, library, db, monkeypatch):
    rewrite = changed(kind, {"send_line": OTHER_SEND_LINE})
    kept, stats = grow(db, kind, FakeModel(grade=7, regrade=7, revised={kind: [rewrite]}), monkeypatch)
    assert kept == 0 and stats["grades"][f"{kind}_revised"] == [7.0]
    model = FakeModel(grade=7, regrade=9, revised={kind: [{"item": rewrite, "editor_note": "echoed back"}]})
    kept, stats = grow(db, kind, model, monkeypatch)
    assert kept == 1 and model.calls == [("draft", kind), ("grade", kind), ("revise", kind), ("grade", kind)]
    [(_key, item)] = growth.generated_items(db, kind)
    assert item["send_line"] == OTHER_SEND_LINE and item["id"] == growth.generated_id(kind, rewrite)


def test_drafts_lose_ids_sources_and_unknown_keys(library, db, monkeypatch):
    draft = {**DRAFTS["playbooks"], "id": "my-own-id", "source": "https://example.com/made-up", "verification": "documented",
             "retired": False, "notes": "extra"}
    draft["hook"] = "  Two offers.   Forty-eight hours. "
    kept, _stats = grow(db, "playbooks", FakeModel(drafts={"playbooks": [draft]}), monkeypatch)
    assert kept == 1
    [(key, item)] = growth.generated_items(db, "playbooks")
    assert item == generated("playbooks") and key != "my-own-id"


def test_a_model_reply_cut_off_midway_keeps_its_complete_items(library, db, monkeypatch):
    whole = json.dumps([DRAFTS["hot_takes"], changed("hot_takes", {"first_frame_text": "Users beat stars. Always."})])
    reply = "```json\n" + whole[: whole.rindex("Users beat") + 5]  # the second item never finishes
    kept, stats = grow(db, "hot_takes", FakeModel(drafts={"hot_takes": reply}), monkeypatch)
    assert kept == 1 and stats["generated"] == 1
    assert growth._json_items('{"items": [{"a": 1}]}') == [{"a": 1}]
    assert growth._json_items('[{"a": 1}, {"b": [2]}, {"c": "unfini') == [{"a": 1}, {"b": [2]}]
    assert growth._json_items("no JSON here") == []


# ---------------------------------------------------------------- the extra rules for model-written text

RULE_CASES = [
    ("hot_takes", {"lines.1.text": "Strangers pay $5 a month. Friends just say cool."}, "pay or money figure"),
    ("pov_memes", {"phone_ui.body": "Class of 2027 career fair · Booth 12"}, "names a year"),
    ("playbooks", {"steps.1": 'Search intitle:"new grad" jobs'}, "search tricks are checked by hand"),
    ("code_puzzles", {"code": 's = "Google"\nprint(s.lower())', "options": ["google", "Google", "Error"],
                      "answer_index": 0}, "names a real company"),
    ("answer_abc", {"answers.A": "I'd need visa sponsorship first, honestly."}, "legal, visa, tax and medical"),
    ("resume_spot", {"why_weak": "Which data? Which insight? It's 100% vague."}, "percentage reads as a statistic"),
    ("hot_takes", {"payoff.title": "**Ship it first**"}, "markdown"),
    ("pov_memes", {"lines.1.text": "This trick guarantees an offer, trust me."}, "promises an outcome"),
    ("answer_abc", {"answers.C": "I'd bring what I learned at amazon last summer."}, "names a real company"),
]


@pytest.mark.parametrize("kind, changes, problem", RULE_CASES)
def test_rules_for_model_written_text(kind, changes, problem, library, db, monkeypatch):
    item = generated(kind, changes)
    assert any(problem in error for error in growth.check_generated(kind, item)), growth.check_generated(kind, item)
    kept, stats = grow(db, kind, FakeModel(drafts={kind: [changed(kind, changes)]}), monkeypatch)
    assert kept == 0 and any(problem in reason for reason in stats["rejected"])


def test_figures_stay_allowed_where_they_are_examples_or_code():
    bullet = generated("resume_spot", {"bullets.0": "Saved the club $2K a year on hosting"})
    assert growth.check_generated("resume_spot", bullet) == []
    answer = generated("answer_abc", {"answers.B": "I cut our build time 40% by caching."})
    assert growth.check_generated("answer_abc", answer) == []
    puzzle = generated("code_puzzles", {"code": "print(7 % 3 ** 2)", "options": ["7", "1", "4"], "answer_index": 0})
    assert growth.check_generated("code_puzzles", puzzle) == []


def test_stored_items_need_a_generated_id_and_no_source():
    item = generated("hot_takes")
    assert any("generated ids start with 'g-'" in e for e in growth.check_generated("hot_takes", {**item, "id": "slug"}))
    assert any("no source" in e for e in growth.check_generated("hot_takes", {**item, "source": "https://example.com"}))


# ---------------------------------------------------------------- repeats


def test_repeats_of_hand_written_and_generated_items_are_rejected(library, db, monkeypatch):
    copy_of_handwritten = changed("pov_memes", {"first_frame_text": "POV: your OA link just arrived!"})
    twins = [DRAFTS["pov_memes"], changed("pov_memes", {"first_frame_text": "POV: the booth line is 40 people deep",
                                                        "lines.0.text": "Forty students. One recruiter."})]
    kept, stats = grow(db, "pov_memes", FakeModel(drafts={"pov_memes": [copy_of_handwritten, *twins]}), monkeypatch)
    assert kept == 1  # the first twin; the second repeats it and the first draft repeats the library
    assert sum("repeat of an existing item" in reason for reason in stats["rejected"]) == 2
    kept, stats = grow(db, "pov_memes", FakeModel(drafts={"pov_memes": twins}), monkeypatch)
    assert kept == 0 and len(growth.generated_items(db, "pov_memes")) == 1  # both repeat last week's item


def test_a_code_puzzle_with_new_names_is_still_a_repeat(library, db, monkeypatch):
    renamed = changed("code_puzzles", {
        "concept": "mutable_default",
        "code": "def push(v, acc=[]):\n    acc.append(v)\n    return acc\npush(5)\nprint(push(6))",
        "options": ["[6]", "[5, 6]", "Error"], "answer_index": 1,
    })
    kept, stats = grow(db, "code_puzzles", FakeModel(drafts={"code_puzzles": [renamed]}), monkeypatch)
    assert kept == 0 and any("repeat" in reason for reason in stats["rejected"]), stats["rejected"]


# ---------------------------------------------------------------- code puzzles run


def test_a_code_puzzle_must_print_its_marked_answer(library, db, monkeypatch):
    wrong = changed("code_puzzles", {"answer_index": 0})
    kept, stats = grow(db, "code_puzzles", FakeModel(drafts={"code_puzzles": [wrong]}), monkeypatch)
    assert kept == 0 and any("the code prints 'desserts'" in reason for reason in stats["rejected"]), stats["rejected"]


def test_a_code_puzzle_must_print_the_same_on_every_run(library, db, monkeypatch):
    assert len(content_library.load("code_puzzles")) == 2  # read (and run) the examples before faking runs
    outputs = iter(["desserts\n"] + ["stressed\n"] * 10)
    monkeypatch.setattr(content_lint, "run_puzzle", lambda code: (next(outputs), ""))
    kept, stats = grow(db, "code_puzzles", FakeModel(drafts={"code_puzzles": [DRAFTS["code_puzzles"]]}), monkeypatch)
    assert kept == 0 and any("changes from run to run" in reason for reason in stats["rejected"]), stats["rejected"]


# ---------------------------------------------------------------- rotation


def fake_grow_kind(grown: list[str], keeps: dict[str, int] | None = None):
    """A stand-in for grow_kind that records the order and stores a row when it 'keeps' items."""

    def grow_kind(db, settings, kind, **_kwargs):
        grown.append(kind)
        kept = (keeps or {}).get(kind, 1)
        if kept:
            store(db, kind, {"placeholder": True})
        return kept

    return grow_kind


def test_unused_counts_cover_hand_written_and_generated_items(library, db):
    use(db, "playbooks", ["ghosted-follow-up"])
    use(db, "pov_memes", ["not-in-the-library"])
    item = generated("hot_takes")
    store(db, "hot_takes", item)
    assert growth.unused_counts(db) == {
        "pov_memes": 2, "code_puzzles": 2, "hot_takes": 3, "resume_spot": 2, "answer_abc": 2, "playbooks": 1,
    }
    use(db, "hot_takes", [item["id"]])
    assert growth.unused_counts(db, ["hot_takes"]) == {"hot_takes": 2}


def test_each_run_grows_two_libraries_fewest_unused_first(library, db, monkeypatch):
    use(db, "playbooks", ["ghosted-follow-up", "first-week-broke-the-build"])
    use(db, "answer_abc", ["greatest-weakness"])
    grown: list[str] = []
    monkeypatch.setattr(growth, "grow_kind", fake_grow_kind(grown))
    model = FakeModel(drafts={})
    monkeypatch.setattr(growth, "_chat", model)
    stats = growth.grow_libraries(db, SETTINGS)
    assert grown == ["playbooks", "answer_abc"]
    assert stats["rotation"]["unused"]["playbooks"] == 0 and stats["rotation"]["unused"]["answer_abc"] == 1
    assert stats["rotation"]["waiting"] == ["pov_memes", "code_puzzles", "hot_takes", "resume_spot"]
    assert model.calls == [("draft", None), ("draft", None)]  # the tips were due too, and went first, as before
    growth.grow_libraries(db, SETTINGS)
    growth.grow_libraries(db, SETTINGS)
    assert grown[2:] == ["pov_memes", "code_puzzles", "hot_takes", "resume_spot"]
    stats = growth.grow_libraries(db, SETTINGS)  # every content library grew this week
    assert len(grown) == 6 and "rotation" not in stats


def test_a_library_that_kept_nothing_waits_for_the_others(library, db, monkeypatch):
    use(db, "playbooks", ["ghosted-follow-up", "first-week-broke-the-build"])
    grown: list[str] = []
    monkeypatch.setattr(growth, "grow_kind", fake_grow_kind(grown, keeps={"playbooks": 0}))
    monkeypatch.setattr(growth, "_chat", FakeModel(drafts={}))
    for _ in range(4):
        growth.grow_libraries(db, SETTINGS)
    assert grown == ["playbooks", "pov_memes", "code_puzzles", "hot_takes", "resume_spot", "answer_abc", "playbooks"]
    with db.connect() as conn:
        row = conn.execute("SELECT metric_value FROM daily_metrics WHERE metric_name = 'library_growth:playbooks'").fetchone()
    assert row[0] == 0  # tried, kept nothing


def test_no_library_starts_without_enough_time_left(library, db, monkeypatch):
    grown: list[str] = []
    monkeypatch.setattr(growth, "grow_kind", fake_grow_kind(grown))
    monkeypatch.setattr(growth, "_chat", FakeModel(drafts={}))
    monkeypatch.setattr(growth, "GROWTH_BUDGET_SECONDS", growth.MIN_SECONDS_PER_KIND - 30)
    stats = growth.grow_libraries(db, SETTINGS)
    assert grown == [] and stats["rotation"]["waiting"] == list(KINDS)


def test_a_well_stocked_library_skips_its_turn(library, db, monkeypatch):
    use(db, "hot_takes", ["leetcode-isnt-the-problem"])
    grown: list[str] = []
    monkeypatch.setattr(growth, "grow_kind", fake_grow_kind(grown))
    monkeypatch.setattr(growth, "_chat", FakeModel(drafts={}))
    monkeypatch.setattr(growth, "ENOUGH_UNUSED", 2)
    stats = growth.grow_libraries(db, SETTINGS, content_kinds_per_run=6)
    assert grown == ["hot_takes"] and set(stats["rotation"]["stocked"]) == set(KINDS) - {"hot_takes"}


def test_growth_is_off_without_a_key_and_skips_when_nothing_is_due(library, db, monkeypatch):
    assert growth.grow_libraries(db, Settings(llm_api_key="", llm_base_url=""))["skipped"].startswith("no LLM")
    for kind in ("redline", "chat", *KINDS):
        store(db, kind, {"placeholder": True})
    monkeypatch.setattr(growth, "_chat", FakeModel())
    assert growth.grow_libraries(db, SETTINGS)["skipped"] == "grew recently"


# ---------------------------------------------------------------- hacks are never generated


def test_search_hacks_are_never_generated(library, db, monkeypatch):
    assert "hacks_v2" not in KINDS and "hacks_v2" in content_library.HAND_ONLY
    assert "hacks_v2" not in growth.FORMAT_HELP and "hack" not in growth.FORMAT_HELP
    with pytest.raises(ValueError):
        growth.grow_kind(db, SETTINGS, "hacks_v2")
    with pytest.raises(ValueError):
        growth.check_generated("hacks_v2", {})
    model = FakeModel()
    monkeypatch.setattr(growth, "_chat", model)
    for _ in range(4):
        growth.grow_libraries(db, SETTINGS)
    drafted = [kind for what, kind in model.calls if what == "draft" and kind]
    assert sorted(drafted) == sorted(KINDS)  # two a run, each once, then nothing was due
    with db.connect() as conn:
        stored = sorted(row[0] for row in conn.execute("SELECT kind FROM generated_items"))
    assert stored == sorted(KINDS)
    hack = {"id": "g-0123456789", "site": "Google", "hook": "Find jobs before they hit job boards."}
    store(db, "hacks_v2", hack)  # even a row put there by hand is never served
    assert content_library.items("hacks_v2", db) == content_library.load("hacks_v2") == []
    assert content_library.by_id("hacks_v2", hack["id"], db=db) is None


# ---------------------------------------------------------------- the merged accessor


def test_items_serves_hand_written_items_then_active_generated_ones(library, db):
    first = generated("hot_takes")
    later = generated("hot_takes", {"first_frame_text": "Ship first. Polish never.",
                                    "lines.0.text": "Ship first. Polish never."})
    inactive = generated("hot_takes", {"first_frame_text": "Stars are not users."})
    failing = generated("hot_takes", {"first_frame_text": "Users over stars?", "send_line": "Send this to everyone."})
    clash = generated("hot_takes", {"first_frame_text": "LeetCode isn't your problem!"})  # a hand-written headline
    slug = {**generated("hot_takes", {"first_frame_text": "Polish is procrastination."}), "id": "polish-is-procrastination"}
    for item, active in [(first, 1), (inactive, 0), (failing, 1), (clash, 1), (slug, 1), (later, 1)]:
        store(db, "hot_takes", item, active=active)
    handwritten = content_library.load("hot_takes")
    assert [item["id"] for item in handwritten] == ["leetcode-isnt-the-problem", "optional-cover-letters"]
    assert content_library.items("hot_takes") == handwritten
    assert content_library.items("hot_takes", db) == handwritten + [first, later]
    assert content_library.by_id("hot_takes", first["id"]) is None
    assert content_library.by_id("hot_takes", first["id"], db=db) == first
    assert content_library.by_id("hot_takes", inactive["id"], db=db) is None
    assert content_library.by_id("hot_takes", "leetcode-isnt-the-problem", db=db) == handwritten[0]
    assert content_library.hook_id("hot_takes", first["id"]) == f"fmt:hot_take:{first['id']}"
    assert content_library.is_generated(first["id"]) and not content_library.is_generated(handwritten[0]["id"])
    items = content_library.items("hot_takes", db)
    items[-1]["lines"].append("changed by a caller")
    assert content_library.items("hot_takes", db)[-1] == later


def test_items_falls_back_to_hand_written_when_the_database_fails(library, caplog):
    class Broken:
        def connect(self):
            raise RuntimeError("database is down")

    assert content_library.items("playbooks", Broken()) == content_library.load("playbooks")
    assert "Generated playbooks items are unreadable" in caplog.text


def test_hand_written_ids_cannot_take_the_generated_prefix():
    item = {**HANDWRITTEN["playbooks"][0], "id": "g-ghosted"}
    report = content_lint.lint_library("playbooks", [item])
    assert ("g-ghosted", "id: 'g-' starts generated ids; pick another") in report["errors"]
    assert content_lint.lint_item("playbooks", item) == []  # one generated item, on its own, may use it


# ---------------------------------------------------------------- drafts that miss a check


class PromptLog(FakeModel):
    """FakeModel that also keeps every prompt, and can fail its rewrites."""

    def __init__(self, *args, revise_error=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.prompts: list[str] = []
        self.revise_error = revise_error

    def __call__(self, settings, messages, max_tokens=3000):
        self.prompts.append(messages[-1]["content"])
        if self.revise_error and messages[-1]["content"].startswith("Rewrite each item"):
            raise self.revise_error
        return super().__call__(settings, messages, max_tokens)


@pytest.mark.parametrize("kind", KINDS)
def test_a_draft_that_fails_a_check_goes_back_once_with_the_checks_words(kind, library, db, monkeypatch):
    broken = {key: value for key, value in DRAFTS[kind].items() if key != "send_line"}
    model = PromptLog(drafts={kind: [broken]}, revised={kind: [copy.deepcopy(DRAFTS[kind])]})
    kept, stats = grow(db, kind, model, monkeypatch)
    assert kept == 1, stats["rejected"]
    assert model.calls == [("draft", kind), ("revise", kind), ("grade", kind)]
    assert "send_line: missing" in model.prompts[1] and "Fix exactly this" in model.prompts[1]
    assert stats["repaired"] == {kind: 1}
    assert growth.generated_items(db, kind)[0][1] == generated(kind)


def test_a_repeat_is_never_sent_back_to_be_fixed(library, db, monkeypatch):
    store(db, "hot_takes", generated("hot_takes"))
    model = FakeModel(drafts={"hot_takes": [copy.deepcopy(DRAFTS["hot_takes"])]})
    kept, stats = grow(db, "hot_takes", model, monkeypatch)
    assert kept == 0 and model.calls == [("draft", "hot_takes")]
    assert any(growth.REPEAT in reason for reason in stats["rejected"])


def test_a_failed_repair_still_keeps_the_drafts_that_passed(library, db, monkeypatch):
    good = copy.deepcopy(DRAFTS["playbooks"])
    broken = {key: value for key, value in DRAFTS["playbooks"].items() if key != "send_line"}
    broken["headline"] = "A different headline entirely"
    model = PromptLog(drafts={"playbooks": [good, broken]}, revise_error=RuntimeError("quota"))
    kept, stats = grow(db, "playbooks", model, monkeypatch)
    assert kept == 1
    assert model.calls == [("draft", "playbooks"), ("grade", "playbooks")]  # graded before the rewrite was tried
    assert len(model.prompts) == 3 and model.prompts[2].startswith("Rewrite each item")
    assert any(reason.startswith("playbooks: revise failed quota") for reason in stats["rejected"])


OTHER_PLAYBOOK = {
    "situation": "ghosted", "first_frame_text": "Ghosted after the final round?", "hook": "Ten days. Zero replies.",
    "steps": ["Wait one full week after the final", "Send one short check-in to the recruiter",
              "Keep applying while you wait"],
    "template": "Hi [name], I enjoyed meeting the team last week. Is there any update on next steps? Thanks!",
    "engagement": {"type": "comment_prompt", "prompt": "How long do you wait before following up?"},
    "send_line": "Send this to the friend refreshing their inbox after a final round.", "audio_mood": "tense",
}


class SlowRewrite(FakeModel):
    """Every call takes its timeout from the budget, as _chat does; the rewrite uses up the budget
    (a model that hangs to its timeout)."""

    def __call__(self, settings, messages, max_tokens=3000):
        growth._time_left()
        if messages[-1]["content"].startswith("Rewrite each item"):
            growth.DEADLINE[0] = time.monotonic() + 1
        return super().__call__(settings, messages, max_tokens)


def test_drafts_that_passed_are_graded_before_the_rewrite_so_a_slow_rewrite_cannot_lose_them(library, db, monkeypatch):
    monkeypatch.setattr(growth, "DEADLINE", [time.monotonic() + 400])
    good = copy.deepcopy(DRAFTS["playbooks"])
    broken = {key: value for key, value in OTHER_PLAYBOOK.items() if key != "send_line"}
    model = SlowRewrite(drafts={"playbooks": [good, broken]}, revised={"playbooks": [copy.deepcopy(OTHER_PLAYBOOK)]})
    kept, stats = grow(db, "playbooks", model, monkeypatch)
    assert kept == 1 and stats["grades"] == {"playbooks": [9]}
    assert model.calls == [("draft", "playbooks"), ("grade", "playbooks"), ("revise", "playbooks")]
    assert any(reason.startswith("playbooks: revise failed time budget used up") for reason in stats["rejected"])
    assert not any("grading failed" in reason for reason in stats["rejected"])


def test_near_misses_and_repairs_share_one_rewrite_and_one_regrade(library, db, monkeypatch):
    near = copy.deepcopy(DRAFTS["playbooks"])
    broken = {key: value for key, value in OTHER_PLAYBOOK.items() if key != "send_line"}
    fixed = copy.deepcopy(OTHER_PLAYBOOK)
    model = PromptLog(drafts={"playbooks": [near, broken]}, grade=7, regrade=9,
                      revised={"playbooks": [copy.deepcopy(DRAFTS["playbooks"]), fixed]})
    kept, stats = grow(db, "playbooks", model, monkeypatch)
    assert model.calls == [("draft", "playbooks"), ("grade", "playbooks"), ("revise", "playbooks"), ("grade", "playbooks")]
    rewrite = model.prompts[2]
    assert '"editor_note": "sharper hook"' in rewrite and "send_line: missing" in rewrite
    assert kept == 2 and stats["repaired"] == {"playbooks": 1} and stats["grades"]["playbooks_revised"] == [9, 9]


@pytest.mark.parametrize("change, error", [
    ({"answer_index": 0}, "answer_index: the code prints 'desserts', not 'stressed'"),
    ({"code": "s = \"stressed\"\nprint(s[::-1]"}, "code: syntax error"),
    ({"code": "s = \"stressed\"\nprint(s[::-1])\nprint(s[99])"}, "code: raised"),
    ({"code": "s = \"stressed\"\nprint(s[::-1])\n" + "\n".join(["x = 1"] * 5)}, "code: 7 lines"),
])
def test_a_code_puzzle_the_model_misread_is_never_sent_back(change, error, library, db, monkeypatch):
    # A fix that only moves the marked answer would keep an explanation written for the wrong output.
    draft = {**copy.deepcopy(DRAFTS["code_puzzles"]), **change}
    model = PromptLog(drafts={"code_puzzles": [draft]}, revised={"code_puzzles": [copy.deepcopy(DRAFTS["code_puzzles"])]})
    kept, stats = grow(db, "code_puzzles", model, monkeypatch)
    assert kept == 0 and model.calls == [("draft", "code_puzzles")]
    assert any(error in reason for reason in stats["rejected"]), stats["rejected"]


def test_a_code_puzzle_unstable_output_is_never_sent_back(library, db, monkeypatch):
    draft = {**copy.deepcopy(DRAFTS["code_puzzles"])}
    model = PromptLog(drafts={"code_puzzles": [draft]}, revised={"code_puzzles": [copy.deepcopy(DRAFTS["code_puzzles"])]})
    monkeypatch.setattr(growth, "_unstable", lambda item: "code: the output changes from run to run")
    kept, _stats = grow(db, "code_puzzles", model, monkeypatch)
    assert kept == 0 and model.calls == [("draft", "code_puzzles")]


def test_a_repair_that_copies_a_passing_draft_is_a_repeat_even_when_that_draft_was_not_kept(library, db, monkeypatch):
    # The broken near-copy got past the first repeat check (its checks failed first): its repair is
    # checked against every first-pass draft that passed, kept or not.
    near = copy.deepcopy(DRAFTS["playbooks"])
    twin = {key: value for key, value in near.items() if key != "send_line"}
    rewrite = {**copy.deepcopy(near), "first_frame_text": "Two offers, one deadline?", "hook": "Two offers. One weekend."}
    model = PromptLog(drafts={"playbooks": [near, twin]}, grade=7, regrade=9,
                      revised={"playbooks": [rewrite, copy.deepcopy(near)]})
    kept, stats = grow(db, "playbooks", model, monkeypatch)
    assert stats["repaired"] == {"playbooks": 0}
    assert any(growth.REPEAT in reason for reason in stats["rejected"]), stats["rejected"]
    assert kept == 1 and [item["first_frame_text"] for _key, item in growth.generated_items(db, "playbooks")] == [
        rewrite["first_frame_text"]]


def test_rewritten_drafts_are_in_the_notes_and_the_log(library, db, monkeypatch, caplog):
    broken = {key: value for key, value in OTHER_PLAYBOOK.items() if key != "send_line"}
    model = PromptLog(drafts={"playbooks": [broken]}, revised={"playbooks": [copy.deepcopy(OTHER_PLAYBOOK)]})
    with caplog.at_level("INFO", logger=growth.LOG.name):
        kept, stats = grow(db, "playbooks", model, monkeypatch)
    assert kept == 1
    assert stats["notes"] == [f"playbooks 9 (rewritten): {OTHER_PLAYBOOK['first_frame_text']} | fix: sharper hook"]
    assert "drafts that passed the checks: 0; rewrites that passed: 1 (repairs: 1); kept: 1." in caplog.text


def test_a_code_puzzle_whose_code_never_ran_is_not_sent_back(library, db, monkeypatch):
    # Options written as numbers: the checks never ran the code, so a wrong marked answer hides
    # behind "must be text", and a fix that re-marks the answer would keep the wrong explanation.
    draft = {**copy.deepcopy(DRAFTS["code_puzzles"]), "code": "x = [1, 2]\ny = x\ny += [4]\nprint(len(x))",
             "options": [2, 3, "Error"], "answer_index": 0, "explain": "y += [4] builds a new list, so x keeps 2 items."}
    fixed = {**draft, "options": ["2", "3", "Error"], "answer_index": 1}
    model = PromptLog(drafts={"code_puzzles": [draft]}, revised={"code_puzzles": [fixed]})
    kept, stats = grow(db, "code_puzzles", model, monkeypatch)
    assert kept == 0 and model.calls == [("draft", "code_puzzles")]
    assert any("must be text" in reason for reason in stats["rejected"]), stats["rejected"]


@pytest.mark.parametrize("change", [
    {"answer_index": 0, "options": ["desserts", "stressed", "Error"]},  # same answer, moved: still "desserts"
    {"code": "s = \"stressed\"\nprint(s[::-1])  # flip"},
])
def test_a_repaired_code_puzzle_must_keep_its_code_and_marked_answer(change, library, db, monkeypatch):
    broken = {key: value for key, value in DRAFTS["code_puzzles"].items() if key != "send_line"}
    repair = {**copy.deepcopy(DRAFTS["code_puzzles"]), **change}
    model = PromptLog(drafts={"code_puzzles": [broken]}, revised={"code_puzzles": [repair]})
    kept, stats = grow(db, "code_puzzles", model, monkeypatch)
    moved_only = change.get("options") == ["desserts", "stressed", "Error"]
    assert kept == (1 if moved_only else 0), stats["rejected"]  # the marked text is what must not change


ALIAS_PUZZLE = {**copy.deepcopy(DRAFTS["code_puzzles"]), "concept": "aliasing",
                "code": "x = [1, 2]\ny = x\ny += [4]\nprint(len(x))", "options": ["2", "3", "Error"], "answer_index": 1,
                "explain": "y += [4] grows the list x points to, so x has 3 items.",
                "send_line": "Send this to the friend who thinks y = x makes a copy."}


def _twin_playbooks():
    near = copy.deepcopy(DRAFTS["playbooks"])  # graded 7: a near miss
    return near, {key: value for key, value in near.items() if key != "send_line"}  # its broken copy: a repair


def test_a_dropped_rewrite_does_not_shift_a_repair_into_the_near_miss_slot(library, db, monkeypatch):
    # Only the repair's rewrite comes back (a copy of the near miss). By position it would pass as
    # the near miss's rewrite; by its number it is a repair, and a repeat of a passing draft.
    near, twin = _twin_playbooks()
    model = PromptLog(drafts={"playbooks": [near, twin]}, grade=7, regrade=9,
                      revised={"playbooks": [{"n": 2, "item": copy.deepcopy(near)}]})
    kept, stats = grow(db, "playbooks", model, monkeypatch)
    assert kept == 0 and growth.generated_items(db, "playbooks") == []
    assert any(growth.REPEAT in reason for reason in stats["rejected"]), stats["rejected"]
    rewrite_prompt = next(prompt for prompt in model.prompts if prompt.startswith("Rewrite each item"))
    assert '{"n": 1, "item": ' in rewrite_prompt and '{"n": 2, "item": ' in rewrite_prompt


def test_a_reordered_rewrite_reply_is_matched_by_number(library, db, monkeypatch):
    near, twin = _twin_playbooks()
    rewrite = {**copy.deepcopy(near), "first_frame_text": "Two offers, one deadline?", "hook": "Two offers. One weekend."}
    model = PromptLog(drafts={"playbooks": [near, twin]}, grade=7, regrade=9,
                      revised={"playbooks": [{"n": 2, "item": copy.deepcopy(near)}, {"n": "1", "item": rewrite}]})
    kept, stats = grow(db, "playbooks", model, monkeypatch)
    # By position both would be kept: the same reel body twice, under two hooks.
    assert kept == 1 and stats["repaired"] == {"playbooks": 0}
    assert [item["first_frame_text"] for _key, item in growth.generated_items(db, "playbooks")] == [rewrite["first_frame_text"]]


def test_a_recoded_repair_is_caught_when_the_near_miss_rewrite_is_dropped(library, db, monkeypatch):
    # The repair comes back with new code (it now prints 2) and the old explanation. By position
    # it would be the near miss's rewrite, which may change code; by number it is a repair.
    broken = {key: value for key, value in ALIAS_PUZZLE.items() if key != "send_line"}
    recoded = {**copy.deepcopy(ALIAS_PUZZLE), "code": "x = [1, 2]\ny = x + [4]\nprint(len(x))", "answer_index": 0}
    model = PromptLog(drafts={"code_puzzles": [copy.deepcopy(DRAFTS["code_puzzles"]), broken]}, grade=7, regrade=9,
                      revised={"code_puzzles": [{"n": 2, "item": recoded}]})
    kept, stats = grow(db, "code_puzzles", model, monkeypatch)
    assert kept == 0 and growth.generated_items(db, "code_puzzles") == []
    assert any("the repair changed the puzzle's code or marked answer" in reason for reason in stats["rejected"])
    assert model.calls == [("draft", "code_puzzles"), ("grade", "code_puzzles"), ("revise", "code_puzzles")]


def test_an_unnumbered_rewrite_reply_of_the_wrong_length_is_not_guessed_at(library, db, monkeypatch):
    broken = {key: value for key, value in OTHER_PLAYBOOK.items() if key != "send_line"}
    model = PromptLog(drafts={"playbooks": [copy.deepcopy(DRAFTS["playbooks"]), broken]}, grade=7, regrade=9,
                      numbered=False, revised={"playbooks": [copy.deepcopy(OTHER_PLAYBOOK)]})
    kept, stats = grow(db, "playbooks", model, monkeypatch)
    assert kept == 0 and ("grade", "playbooks") not in model.calls[2:]
    assert "playbooks: rewrite reply dropped, 1 rewrites without numbers for 2 entries" in stats["rejected"]


def test_an_unnumbered_reply_with_one_rewrite_per_entry_is_taken_in_order(library, db, monkeypatch):
    broken = {key: value for key, value in OTHER_PLAYBOOK.items() if key != "send_line"}
    model = PromptLog(drafts={"playbooks": [broken]}, numbered=False, revised={"playbooks": [copy.deepcopy(OTHER_PLAYBOOK)]})
    kept, stats = grow(db, "playbooks", model, monkeypatch)
    assert kept == 1 and stats["repaired"] == {"playbooks": 1}


@pytest.mark.parametrize("numbers", [
    [1, 1],  # a second rewrite for entry 1
    [1, 4],  # no entry 4 was sent
    [1, True],  # not a number
    [1, None],  # one rewrite without a number
])
def test_a_reply_whose_numbering_cant_be_trusted_is_dropped_whole(numbers, library, db, monkeypatch):
    broken = {key: value for key, value in OTHER_PLAYBOOK.items() if key != "send_line"}
    reply = [{"n": number, "item": copy.deepcopy(item)} if number is not None else copy.deepcopy(item)
             for number, item in zip(numbers, [OTHER_PLAYBOOK, DRAFTS["playbooks"]])]
    model = PromptLog(drafts={"playbooks": [broken]}, revised={"playbooks": reply})
    kept, stats = grow(db, "playbooks", model, monkeypatch)
    assert kept == 0 and growth.generated_items(db, "playbooks") == []
    assert any(reason.startswith("playbooks: rewrite reply dropped, numbered ") for reason in stats["rejected"]), stats["rejected"]
    assert stats["generated"] == 3  # the draft and both rewrites


def test_a_reply_counted_from_zero_never_stores_a_repair_as_a_near_miss_rewrite(library, db, monkeypatch):
    # Counted from 0, entry 2's recoded repair would be taken for entry 1's rewrite, which may
    # change code, and stored with an explanation for the old code.
    broken = {key: value for key, value in ALIAS_PUZZLE.items() if key != "send_line"}
    recoded = {**copy.deepcopy(ALIAS_PUZZLE), "code": "x = [1, 2]\ny = x + [4]\nprint(len(x))", "answer_index": 0}
    near_rewrite = {**copy.deepcopy(DRAFTS["code_puzzles"]), "send_line": "Send this to the friend who still slices by hand."}
    for reply in ([{"n": 0, "item": near_rewrite}, {"n": 1, "item": recoded}],
                  [{"n": 3, "item": near_rewrite}, copy.deepcopy(recoded), copy.deepcopy(near_rewrite)]):
        model = PromptLog(drafts={"code_puzzles": [copy.deepcopy(DRAFTS["code_puzzles"]), copy.deepcopy(broken)]},
                          grade=7, regrade=9, revised={"code_puzzles": reply})
        kept, stats = grow(db, "code_puzzles", model, monkeypatch)
        assert kept == 0 and growth.generated_items(db, "code_puzzles") == [], reply
        assert model.calls == [("draft", "code_puzzles"), ("grade", "code_puzzles"), ("revise", "code_puzzles")]


def test_a_rewrite_sent_as_a_json_string_is_unwrapped_and_junk_entries_are_skipped(library, db, monkeypatch):
    broken = {key: value for key, value in OTHER_PLAYBOOK.items() if key != "send_line"}
    model = PromptLog(drafts={"playbooks": [broken]}, numbered=False,  # the reply exactly as written
                      revised={"playbooks": ["not an item", 7, {"n": 1, "item": json.dumps(OTHER_PLAYBOOK)}]})
    kept, stats = grow(db, "playbooks", model, monkeypatch)
    assert kept == 1 and stats["repaired"] == {"playbooks": 1}
    assert stats["generated"] == 2  # the draft and its rewrite; the junk isn't counted


@pytest.mark.parametrize("number, expected", [
    (2, 2), ("2", 2), (" 2 ", 2), ("01", 1), (2.0, 2), (0, 0), (-1, -1),
    ("²", None), ("③", None), ("two", None), (2.5, None), (True, None), (None, None), ([2], None),
    ("2" * 4301, None), ("1234567", None), (float("inf"), None), (float("nan"), None),
])
def test_an_entry_number_is_read_without_ever_raising(number, expected):
    assert growth._entry_number({"n": number, "item": {}}) == expected
    assert growth._entry_number(["n", number]) is None


def test_a_slow_hook_goes_back_with_its_syllables_and_breaks():
    item = {"lines": [{"text": "47 apps. Zero callbacks.", "role": "hook"}]}
    errors = [e for e in content_lint.lint_item("hot_takes", {"id": "g-0000000000", **item}) if "to say" in e]
    assert errors == ["lines[0].text: hook takes about 1.74 s to say (max 1.6 s)"]
    note = growth._repair_note(item, errors)
    assert note == ("Fix exactly this and keep the rest: lines[0].text: hook takes about 1.74 s to say (max 1.6 s): "
                    "9 syllables with 1 sentence break, at most 8")


def test_the_repair_pass_needs_time_left(library, db, monkeypatch):
    monkeypatch.setattr(growth, "_seconds_left", lambda: growth.REPAIR_MIN_SECONDS - 1)
    broken = {key: value for key, value in DRAFTS["hot_takes"].items() if key != "send_line"}
    model = FakeModel(drafts={"hot_takes": [broken]}, revised={"hot_takes": [copy.deepcopy(DRAFTS["hot_takes"])]})
    kept, _stats = grow(db, "hot_takes", model, monkeypatch)
    assert kept == 0 and model.calls == [("draft", "hot_takes")]


def test_the_log_counts_errors_past_the_third(library, db, monkeypatch):
    broken = {key: value for key, value in DRAFTS["pov_memes"].items()
              if key not in ("send_line", "payoff", "engagement", "first_frame_text")}
    _kept, stats = grow(db, "pov_memes", FakeModel(drafts={"pov_memes": [broken]}), monkeypatch)
    assert any(re.search(r"\(\+\d+ more\)", reason) for reason in stats["rejected"]), stats["rejected"]


# A pov draft without a mood used to fail every time (all 16 drafts on Dec 22 and 23).
def test_a_pov_draft_without_audio_mood_is_kept_with_the_default(library, db, monkeypatch):
    draft = {key: value for key, value in DRAFTS["pov_memes"].items() if key != "audio_mood"}
    kept, stats = grow(db, "pov_memes", FakeModel(drafts={"pov_memes": [draft]}), monkeypatch)
    assert kept == 1, stats["rejected"]
    [(_key, item)] = growth.generated_items(db, "pov_memes")
    assert item["audio_mood"] == growth.DEFAULT_MOOD and content_lint.lint_item("pov_memes", item) == []


@pytest.mark.parametrize("given, stored", [(" Tense ", "tense"), ("HYPE", "hype"), ("sad", "upbeat"), (None, "upbeat"), (3, "upbeat")])
def test_a_pov_mood_is_tidied_or_defaulted(given, stored):
    draft = {**DRAFTS["pov_memes"], "audio_mood": given}
    assert growth._clean_draft("pov_memes", draft)["audio_mood"] == stored


def test_an_off_list_optional_mood_is_dropped_not_fatal(library, db, monkeypatch):
    draft = {**DRAFTS["code_puzzles"], "audio_mood": "focused"}
    kept, stats = grow(db, "code_puzzles", FakeModel(drafts={"code_puzzles": [draft]}), monkeypatch)
    assert kept == 1, stats["rejected"]
    assert "audio_mood" not in growth.generated_items(db, "code_puzzles")[0][1]


def test_the_lint_still_requires_a_pov_mood():
    item = {"id": "g-0000000000", **{key: value for key, value in DRAFTS["pov_memes"].items() if key != "audio_mood"}}
    assert content_lint.lint_item("pov_memes", item)[0].startswith("audio_mood: missing")


def test_the_draft_prompt_states_every_limit_the_way_the_checks_measure_it(library, db, monkeypatch):
    model = PromptLog(drafts={"pov_memes": []})
    grow(db, "pov_memes", model, monkeypatch)
    prompt = model.prompts[0]
    syllables = int(content_lint.HOOK_MAX_SECONDS * content_lint.SYLLABLES_PER_SECOND)
    for needle in (f"{syllables} syllables (7 with two or three sentence breaks", '"47" is 4', '"42" is 3 syllables',
                   '"OA" is 2', "colon", '"POV: X. Y." has two', "two lines of at most 20 characters", "at least 4 words after",
                   '"audio_mood" included', '"percentage"', "phone screens included", "no hell"):
        assert needle in prompt, needle
    for hook in ("Stop comparing timelines. Run yours.", "Need a referral? Don't send a novel."):
        assert content_lint.check_hook(hook), hook  # what the old "8 words, 45 characters" let through


def test_the_stated_syllable_limits_are_the_ones_check_hook_enforces():
    # "8 syllables (7 with two or three sentence breaks)": true for 0-3 breaks, at the edge.
    limits = [growth._max_hook_syllables(breaks) for breaks in range(4)]
    assert limits == [8, 8, 7, 7] and growth._HOOK_SYLLABLES == 8
    for breaks, limit in enumerate(limits):
        for count, fits in ((limit, True), (limit + 1, False)):
            seconds = count / content_lint.SYLLABLES_PER_SECOND + content_lint.BEAT_SECONDS * breaks
            assert (seconds <= content_lint.HOOK_MAX_SECONDS) is fits, (breaks, count)
    assert content_lint.sentence_breaks("POV: X. Y.") == 2 and content_lint.spoken_syllables("47") == 4
    for hook in ("47 apps. Zero callbacks.", "Day one: zero commits. Panic."):  # 8 by the old wording
        assert any("to say" in reason for reason in content_lint.check_hook(hook)), hook


def test_examples_keep_the_rules_the_drafts_are_held_to(library, db, monkeypatch):
    # A hand-written item may say "Zero percent"; the model sees only examples that keep the rules.
    pool = content_library.load("pov_memes")
    breaker = {**copy.deepcopy(DRAFTS["pov_memes"]), "id": "zero-percent", "first_frame_text": "POV: zero percent done"}
    (library / "pov_memes.json").write_text(json.dumps(pool + [breaker]), encoding="utf-8")
    content_library.clear_cache()
    model = PromptLog(drafts={"pov_memes": []})
    grow(db, "pov_memes", model, monkeypatch)
    shown = _examples_block(model.prompts[0])
    assert "zero percent done" not in shown and all(item["first_frame_text"] in shown for item in pool)


def test_examples_fall_back_to_every_hand_written_item_when_too_few_keep_the_rules(library, db, monkeypatch):
    pool = copy.deepcopy(content_library.load("pov_memes"))
    for item, screen in zip(pool, ("0% done", "0% left")):
        item["lines"][1]["screen"] = screen
    (library / "pov_memes.json").write_text(json.dumps(pool), encoding="utf-8")
    content_library.clear_cache()
    model = PromptLog(drafts={"pov_memes": []})
    grow(db, "pov_memes", model, monkeypatch)
    shown = _examples_block(model.prompts[0])
    assert "0% done" in shown and "0% left" in shown


def _examples_block(prompt: str) -> str:
    return prompt.split("Examples of the quality bar")[1].split("\n\n")[0]


def test_spoken_questions_state_the_syllable_limit():
    syllables = int(content_lint.HOOK_MAX_SECONDS * content_lint.SYLLABLES_PER_SECOND)
    for kind in ("answer_abc", "code_puzzles"):
        assert f"{syllables} syllables" in growth.FORMAT_HELP[kind], kind
    assert "no quotes around strings" in growth.FORMAT_HELP["code_puzzles"]
    assert "never raising an error" in growth.FORMAT_HELP["code_puzzles"]


def test_the_figure_rule_keeps_the_fields_where_a_figure_belongs():
    assert 'in any field, even in a question' in growth._hard_rules("pov_memes")
    assert '%, "percent" or "percentage" outside "bullets", "rewrite"' in growth._hard_rules("resume_spot")
    assert '%, "percent" or "percentage" outside "answers"' in growth._hard_rules("answer_abc")
    assert 'a year outside "code", "explain", "options"' in growth._hard_rules("code_puzzles")


# ---------------------------------------------------------------- the preview command


def test_the_preview_grows_the_libraries_named_each_with_a_full_budget(library, monkeypatch, tmp_path):
    from typer.testing import CliRunner

    import app.cli as cli

    budgets = []

    strikes = []

    class Timed(FakeModel):
        def __call__(self, settings, messages, max_tokens=3000):
            budgets.append(growth._seconds_left())
            before = dict(growth.STRIKES)
            reply = super().__call__(settings, messages, max_tokens)
            if self.calls[-1][0] == "draft":
                strikes.append(before)  # each library starts with no 429s counted
            growth.STRIKES[(GEMINI, "gemini-3.8-flash")] = 2  # this library's 429s
            return reply

    model = Timed()
    monkeypatch.setattr(growth, "_chat", model)
    monkeypatch.setattr(cli, "_ctx", lambda: (None, SETTINGS))
    monkeypatch.setattr(growth, "RESTING", {("generativelanguage.googleapis.com", "gemini-3.8-flash"): 1e12})
    monkeypatch.setattr(growth, "STRIKES", {("generativelanguage.googleapis.com", "gemini-3.8-flash"): 3})
    result = CliRunner().invoke(cli.app, ["grow-preview", "--kinds", "pov_memes, code_puzzles"])
    assert result.exit_code == 0, result.output
    assert [call for call in model.calls if call[0] == "draft"] == [("draft", "pov_memes"), ("draft", "code_puzzles")]
    assert "kept=2" in result.output and all(left > growth.GROWTH_BUDGET_SECONDS - 60 for left in budgets)
    assert growth.DEADLINE[0] is None and not growth.BENCHED and not growth.RESTING and not growth.STRIKES
    assert strikes == [{}, {}]
    assert CliRunner().invoke(cli.app, ["grow-preview", "--kinds", "hacks_v2"]).exit_code != 0


def test_the_preview_reports_zeros_without_a_key_and_survives_a_failing_library(library, monkeypatch):
    from typer.testing import CliRunner

    import app.cli as cli

    monkeypatch.setattr(cli, "_ctx", lambda: (None, Settings(llm_api_key="", llm_base_url="")))
    result = CliRunner().invoke(cli.app, ["grow-preview", "--kinds", "pov_memes"])
    assert result.exit_code == 0 and "generated=0 kept=0 skipped=no LLM_API_KEY" in result.output

    real = growth.grow_kind

    def flaky(db, settings, kind, **kwargs):
        if kind == "pov_memes":
            raise OSError("disk full")
        return real(db, settings, kind, **kwargs)

    monkeypatch.setattr(cli, "_ctx", lambda: (None, SETTINGS))
    monkeypatch.setattr(growth, "_chat", FakeModel())
    monkeypatch.setattr(growth, "grow_kind", flaky)
    result = CliRunner().invoke(cli.app, ["grow-preview", "--kinds", "pov_memes,code_puzzles"])
    assert result.exit_code == 0, result.output
    assert "pov_memes: failed OSError: disk full" in result.output and "kept=1" in result.output
    assert growth.DEADLINE[0] is None and not growth.BENCHED


# ---------------------------------------------------------------- thinking and the output limit


class FakeGoogle:
    """The Gemini API: a model list, and generateContent replies queued per model. Vertex AI refuses
    the key (as it does an AI Studio key) unless a test queues replies for it. With a clock, each
    reply takes `latency` seconds (or its own third element), and "timeout" takes the whole timeout;
    "reset" is a dropped connection."""

    def __init__(self, models, replies, vertex=None, clock=None, latency=0.5):
        self.models, self.replies, self.vertex = models, replies, vertex if vertex is not None else {}
        self.clock, self.latency = clock, latency
        self.bodies, self.vertex_bodies, self.times = [], [], []

    def get(self, url, **kwargs):
        return FakeResponse(200, {"models": self.models})

    def post(self, url, json=None, timeout=None, **kwargs):
        model = url.split("/models/")[1].split(":")[0]
        gemini = url.split("/")[2] == "generativelanguage.googleapis.com"
        (self.bodies if gemini else self.vertex_bodies).append((model, copy.deepcopy(json)))
        self.times.append((url.split("/")[2], model, self.clock.now if self.clock else None))
        queue = self.replies if gemini else self.vertex
        if not gemini and model not in queue:
            reply = (401, {"error": {"code": 401, "message": "API keys are not supported by this API."}})
        else:
            reply = queue[model].pop(0)
        if reply == "timeout":
            if self.clock:
                self.clock.now += timeout
            raise growth.requests.Timeout("read timed out")
        if reply == "reset":
            if self.clock:
                self.clock.now += self.latency
            raise growth.requests.ConnectionError("connection reset by peer")
        if self.clock:
            self.clock.now += reply[2] if len(reply) > 2 else self.latency
        return FakeResponse(reply[0], reply[1])


class FakeClock:
    """library_growth's time: monotonic() and sleep(), where sleeping moves the clock."""

    def __init__(self):
        self.now, self.sleeps = 1000.0, []

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        self.sleeps.append(round(seconds, 3))
        self.now += seconds


class FakeResponse:
    def __init__(self, status, payload):
        self.status_code, self._payload = status, payload
        self.text = payload if isinstance(payload, str) else json.dumps(payload)

    def json(self):
        return self._payload


def _reply(text, finish="STOP"):
    return 200, {"candidates": [{"content": {"parts": [{"text": "thinking...", "thought": True}, {"text": text}]},
                                 "finishReason": finish}],
                 "usageMetadata": {"promptTokenCount": 10, "thoughtsTokenCount": 5, "candidatesTokenCount": 3}}


def _google(monkeypatch, models, replies, vertex=None, clock=None, deadline=None):
    fake = FakeGoogle(models, replies, vertex=vertex, clock=clock)
    if clock is not None:
        monkeypatch.setattr(growth, "time", clock)
        monkeypatch.setattr(growth, "DEADLINE", [None if deadline is None else clock.now + deadline])
    monkeypatch.setattr(growth.requests, "get", fake.get)
    monkeypatch.setattr(growth.requests, "post", fake.post)
    monkeypatch.setattr(growth, "_MODEL_CACHE", {})
    monkeypatch.setattr(growth, "_MODEL_INFO", {})
    monkeypatch.setattr(growth, "_NO_THINKING_LEVEL", set())
    monkeypatch.setattr(growth, "BENCHED", set())
    monkeypatch.setattr(growth, "RESTING", {})
    monkeypatch.setattr(growth, "STRIKES", {})
    return fake


def _model(name, output=65536, thinking=True):
    return {"name": f"models/{name}", "supportedGenerationMethods": ["generateContent"],
            "outputTokenLimit": output, "thinking": thinking}


GOOGLE = Settings(llm_api_key="AIza-test", llm_base_url="https://generativelanguage.googleapis.com/v1beta/openai",
                  llm_model="gemini-3.8-flash")


def test_a_thinking_model_gets_room_to_finish_and_low_thinking(monkeypatch):
    fake = _google(monkeypatch, [_model("gemini-3.8-flash"), _model("gemini-2.5-flash", thinking=None)],
                   {"gemini-3.8-flash": [_reply("[]")]})
    assert growth._chat(GOOGLE, [{"role": "user", "content": "hi"}], max_tokens=6000) == "[]"
    model, body = fake.bodies[0]
    assert model == "gemini-3.8-flash"
    assert body["generationConfig"] == {"temperature": 0.8, "maxOutputTokens": growth.MIN_OUTPUT_TOKENS,
                                        "thinkingConfig": {"thinkingLevel": "low"}}


def test_an_older_model_gets_no_thinking_level_and_the_limit_stays_within_the_model(monkeypatch):
    fake = _google(monkeypatch, [_model("gemini-2.5-flash", output=8192, thinking=None)],
                   {"gemini-2.5-flash": [_reply("[]")]})
    growth._chat(Settings(llm_api_key="AIza-test", llm_base_url="x", llm_model="gemini-2.5-flash"),
                 [{"role": "user", "content": "hi"}], max_tokens=6000)
    assert fake.bodies[0][1]["generationConfig"] == {"temperature": 0.8, "maxOutputTokens": 8192}


REFUSAL = (400, {"error": {"code": 400, "message": "Thinking level is not supported for this model.",
                           "status": "INVALID_ARGUMENT"}})


def test_a_model_that_refuses_the_thinking_level_is_asked_again_without_it(monkeypatch):
    fake = _google(monkeypatch, [_model("gemini-3.7-flash")], {"gemini-3.7-flash": [REFUSAL, _reply("[1]"), _reply("[2]")]})
    settings = Settings(llm_api_key="AIza-test", llm_base_url="x", llm_model="gemini-3.7-flash")
    assert growth._chat(settings, [{"role": "user", "content": "hi"}]) == "[1]"
    assert [("thinkingConfig" in body["generationConfig"]) for _model_name, body in fake.bodies] == [True, False]
    assert growth._chat(settings, [{"role": "user", "content": "again"}]) == "[2]"  # remembered for the run
    assert "thinkingConfig" not in fake.bodies[-1][1]["generationConfig"]


def test_a_reply_cut_off_at_the_limit_is_logged(monkeypatch, caplog):
    _google(monkeypatch, [_model("gemini-3.6-flash")], {"gemini-3.6-flash": [_reply('[{"a": 1}, {"b"', "MAX_TOKENS")]})
    with caplog.at_level("INFO", logger=growth.LOG.name):
        growth._chat(Settings(llm_api_key="AIza-test", llm_base_url="x", llm_model="gemini-3.6-flash"),
                     [{"role": "user", "content": "hi"}])
    assert "Model reply gemini-3.6-flash: finish=MAX_TOKENS, tokens: prompt 10, thinking 5, answer 3" in caplog.text


def test_a_refused_thinking_level_after_a_busy_retry_is_still_caught(monkeypatch):
    fake = _google(monkeypatch, [_model("gemini-3.7-flash"), _model("gemini-3.6-flash")],
                   {"gemini-3.7-flash": [(503, {"error": {"code": 503}}), REFUSAL, _reply("[1]")]})
    sleeps = []
    monkeypatch.setattr(growth.time, "sleep", sleeps.append)
    settings = Settings(llm_api_key="AIza-test", llm_base_url="x", llm_model="gemini-3.7-flash")
    assert growth._chat(settings, [{"role": "user", "content": "hi"}]) == "[1]"
    assert [(model, "thinkingConfig" in body["generationConfig"]) for model, body in fake.bodies] == [
        ("gemini-3.7-flash", True), ("gemini-3.7-flash", True), ("gemini-3.7-flash", False)]
    assert sleeps == [8] and growth._NO_THINKING_LEVEL == {"gemini-3.7-flash"}


def test_the_level_free_retry_leaves_the_patient_retry_for_a_busy_model(monkeypatch):
    fake = _google(monkeypatch, [_model("gemini-3.7-flash")],
                   {"gemini-3.7-flash": [REFUSAL, (503, {"error": {"code": 503}}), _reply("[2]")]})
    sleeps = []
    monkeypatch.setattr(growth.time, "sleep", sleeps.append)
    settings = Settings(llm_api_key="AIza-test", llm_base_url="x", llm_model="gemini-3.7-flash")
    assert growth._chat(settings, [{"role": "user", "content": "hi"}]) == "[2]"
    assert [("thinkingConfig" in body["generationConfig"]) for _model_name, body in fake.bodies] == [True, False, False]
    assert sleeps == [8]


def test_without_the_model_list_fallback_models_stay_within_their_known_limits(monkeypatch):
    fake = _google(monkeypatch, [], {"gemini-2.5-flash": [(429, {}), (429, {})], "gemini-flash-latest": [(404, {})],
                                     "gemini-2.0-flash": [_reply("[3]")]})

    def offline(url, **kwargs):
        raise growth.requests.ConnectionError("offline")

    monkeypatch.setattr(growth.requests, "get", offline)
    monkeypatch.setattr(growth.time, "sleep", lambda seconds: None)
    settings = Settings(llm_api_key="AIza-test", llm_base_url="x", llm_model="gemini-2.5-flash")
    assert growth._chat(settings, [{"role": "user", "content": "hi"}]) == "[3]"
    assert [(model, body["generationConfig"]) for model, body in fake.bodies] == [
        ("gemini-2.5-flash", {"temperature": 0.8, "maxOutputTokens": growth.MIN_OUTPUT_TOKENS})] * 2 + [
        ("gemini-flash-latest", {"temperature": 0.8, "maxOutputTokens": growth.MIN_OUTPUT_TOKENS}),
        ("gemini-2.0-flash", {"temperature": 0.8, "maxOutputTokens": 8192})]


# ---------------------------------------------------------------- rate limits (HTTP 429)


def _limited(delay=None, daily=False, message=None, quotas=None, limit=None):
    """A Gemini API 429 as Google sends it: QuotaFailure (per minute or per day) and RetryInfo."""
    quotas = quotas or ["GenerateRequestsPerDayPerProjectPerModel-FreeTier" if daily
                        else "GenerateRequestsPerMinutePerProjectPerModel-FreeTier"]
    violations = [{"quotaMetric": "generativelanguage.googleapis.com/generate_content_free_tier_requests", "quotaId": quota,
                   "quotaDimensions": {"location": "global", "model": "gemini-3.8-flash"}} for quota in quotas]
    if limit is not None:
        for violation in violations:
            violation["quotaValue"] = limit
    details = [{"@type": "type.googleapis.com/google.rpc.QuotaFailure", "violations": violations}]
    if delay is not None:
        details.append({"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": delay})
    return 429, {"error": {"code": 429, "status": "RESOURCE_EXHAUSTED", "details": details,
                           "message": message or "You exceeded your current quota."}}


GEMINI = "generativelanguage.googleapis.com"
VERTEX = "aiplatform.googleapis.com"
BUSY = (429, {"error": {"code": 429, "message": "Resource exhausted. Please try again later.", "status": "RESOURCE_EXHAUSTED"}})
LIMITED = Settings(llm_api_key="AIza-test", llm_base_url="x", llm_model="gemini-3.8-flash")
TWO_FIVE = Settings(llm_api_key="AIza-test", llm_base_url="x", llm_model="gemini-2.5-flash")
HI = [{"role": "user", "content": "hi"}]


def test_a_brief_429_on_the_preferred_model_is_waited_out_in_place(monkeypatch):
    # Dec 23: 2.5 Flash said 429, then answered 8 s later; 3.8 was overloaded and 3.7 hung for
    # 120 s. Moving down the list instead of waiting 8 s would have spent the budget on those.
    clock = FakeClock()
    fake = _google(monkeypatch, [_model("gemini-2.5-flash", thinking=None), _model("gemini-3.8-flash"), _model("gemini-3.7-flash")],
                   {"gemini-2.5-flash": [(429, {"error": {"code": 429}}), _reply("[ok]")]}, clock=clock, deadline=420)
    assert growth._chat(TWO_FIVE, HI) == "[ok]"
    assert [model for model, _body in fake.bodies] == ["gemini-2.5-flash"] * 2 and clock.sleeps == [growth.PATIENT_SECONDS]


def test_a_rest_lasts_the_exact_delay_in_the_message_plus_a_pad(monkeypatch):
    # RetryInfo says "5s" for a limit that frees after 5.5 s: asked at 5 s it would still be early.
    clock = FakeClock()
    fake = _google(monkeypatch, [_model("gemini-3.8-flash")],
                   {"gemini-3.8-flash": [_limited("5s", message="Please retry in 5.5s."), _reply("[ok]")]}, clock=clock, deadline=420)
    assert growth._chat(LIMITED, HI) == "[ok]"
    assert clock.sleeps == [6.5] and len(fake.bodies) == 2


def test_a_rate_limited_model_rests_while_the_others_are_tried_then_answers(monkeypatch):
    # The regrade after a rewrite: every model just used is at its per-minute limit. Benched on a
    # 429, none was left and the repaired drafts were lost; resting, the soonest is waited for.
    clock = FakeClock()
    fake = _google(monkeypatch, [_model("gemini-3.8-flash"), _model("gemini-3.6-flash")],
                   {"gemini-3.8-flash": [_limited("20s"), _reply("[ok]")], "gemini-3.6-flash": [_limited("35s")]},
                   clock=clock, deadline=420)
    assert growth._chat(LIMITED, HI) == "[ok]"
    assert [model for model, _body in fake.bodies] == ["gemini-3.8-flash", "gemini-3.6-flash", "gemini-3.8-flash"]
    assert clock.sleeps == [20.5]  # 3.8 rests 21 s from its 429 at +0.5 s; 3.6's 429 came at +1 s
    assert not growth.BENCHED and (GEMINI, "gemini-3.6-flash") in growth.RESTING  # asked again only after its rest


def test_a_daily_quota_benches_the_model_for_the_run(monkeypatch):
    clock = FakeClock()
    fake = _google(monkeypatch, [_model("gemini-3.8-flash"), _model("gemini-3.6-flash")],
                   {"gemini-3.8-flash": [_limited("40s", daily=True)], "gemini-3.6-flash": [_limited("5s"), _reply("[ok]")]},
                   clock=clock, deadline=420)
    assert growth._chat(LIMITED, HI) == "[ok]"
    assert [model for model, _body in fake.bodies] == ["gemini-3.8-flash", "gemini-3.6-flash", "gemini-3.6-flash"]
    assert growth.BENCHED == {"gemini-3.8-flash"} and clock.sleeps == [6.0]


@pytest.mark.parametrize("deadline, answers", [(82, True), (81.5, True), (80, False)])
def test_a_rest_is_waited_out_only_with_time_for_a_request_after_it(deadline, answers, monkeypatch):
    clock = FakeClock()
    fake = _google(monkeypatch, [_model("gemini-3.8-flash")], {"gemini-3.8-flash": [_limited("50s"), _reply("[ok]")]},
                   clock=clock, deadline=deadline)
    if answers:  # the 51 s rest ends at +51.5 s: with 81.5, exactly the 30 s margin is left after it
        assert growth._chat(LIMITED, HI) == "[ok]" and clock.sleeps == [51.0]
    else:
        with pytest.raises(RuntimeError, match=r"gemini-3.8-flash: HTTP 429; aiplatform.googleapis.com HTTP 401"):
            growth._chat(LIMITED, HI)
        assert clock.sleeps == [] and len(fake.bodies) == 1 and len(fake.vertex_bodies) == 1


def _staggered():
    """Two models whose rests end one after the other, each asked at most twice: no model gets
    benched for 429s in a row, so only the cap on waits ends the call."""
    return {"gemini-3.8-flash": [_limited("20s"), _limited("30s")], "gemini-3.6-flash": [_limited("40s"), _limited("50s")]}


def test_rests_are_waited_out_at_most_twice_per_call(monkeypatch):
    clock = FakeClock()
    fake = _google(monkeypatch, [_model("gemini-3.8-flash"), _model("gemini-3.6-flash")], _staggered(),
                   clock=clock, deadline=1000)
    with pytest.raises(RuntimeError, match="HTTP 429"):
        growth._chat(LIMITED, HI)
    assert clock.sleeps == [20.5, 20.0] and len(fake.bodies) == 4  # a third wait, 10.5 s, would fit the budget


def test_waits_are_counted_per_call_across_both_hosts(monkeypatch):
    # A key both hosts take: the Gemini API used both waits, so Vertex's rests are not waited out.
    clock = FakeClock()
    fake = _google(monkeypatch, [_model("gemini-3.8-flash"), _model("gemini-3.6-flash")], _staggered(),
                   vertex={"gemini-3.8-flash": [_limited("20s")], "gemini-3.6-flash": [_limited("20s")]},
                   clock=clock, deadline=1000)
    with pytest.raises(RuntimeError, match=r"gemini-3.6-flash: HTTP 429; gemini-3.6-flash: HTTP 429"):
        growth._chat(LIMITED, HI)
    assert clock.sleeps == [20.5, 20.0] and [model for model, _body in fake.vertex_bodies] == ["gemini-3.8-flash", "gemini-3.6-flash"]


def test_without_a_deadline_rests_are_not_waited_out(monkeypatch):
    clock = FakeClock()  # the llm-check command: a quick answer on whether the key works
    _google(monkeypatch, [_model("gemini-3.8-flash")], {"gemini-3.8-flash": [_limited("20s")]}, clock=clock)
    with pytest.raises(RuntimeError, match="gemini-3.8-flash: HTTP 429"):
        growth._chat(LIMITED, HI)
    assert clock.sleeps == []


def test_later_rounds_skip_models_that_failed_some_other_way(monkeypatch):
    # An overloaded model had its patient retry; the next round is only for the rested one.
    clock = FakeClock()
    fake = _google(monkeypatch, [_model("gemini-3.8-flash"), _model("gemini-3.6-flash")],
                   {"gemini-3.8-flash": [(503, {}), (503, {})], "gemini-3.6-flash": [_limited("12s"), _reply("[ok]")]},
                   clock=clock, deadline=420)
    assert growth._chat(LIMITED, HI) == "[ok]"
    assert [model for model, _body in fake.bodies] == ["gemini-3.8-flash"] * 2 + ["gemini-3.6-flash"] * 2
    assert clock.sleeps == [growth.PATIENT_SECONDS, 13.0]  # the 13 s rest began with the round's last reply


def test_a_model_whose_rest_ended_mid_round_is_asked_without_another_wait(monkeypatch):
    # Both waits go to 3.9's short rests; 3.8's longer rest ends while 3.9 is overloaded. It is
    # asked in a free round instead of the call failing with time to spare.
    clock = FakeClock()
    fake = _google(monkeypatch, [_model("gemini-3.8-flash"), _model("gemini-3.9-flash")],
                   {"gemini-3.8-flash": [_limited("29s"), _reply("[ok]")],
                    "gemini-3.9-flash": [_limited("9s"), _limited("9s"), (503, {}, 10.0), (503, {}, 10.0)]},
                   clock=clock, deadline=420)
    assert growth._chat(LIMITED, HI) == "[ok]"
    assert [model for model, _body in fake.bodies][-1] == "gemini-3.8-flash"
    assert clock.sleeps == [10.0, 10.0, growth.PATIENT_SECONDS]


def test_a_vertex_rest_is_not_waited_out_on_the_gemini_host(monkeypatch):
    clock = FakeClock()  # a Vertex express key: the Gemini API refuses it
    refusal = (400, {"error": {"code": 400, "message": "API key not valid. Please pass a valid API key."}})
    fake = _google(monkeypatch, [_model("gemini-3.8-flash"), _model("gemini-3.6-flash")],
                   {"gemini-3.8-flash": [refusal, refusal]},
                   vertex={"gemini-3.8-flash": [_limited("59s")], "gemini-3.6-flash": [_limited("59s")]},
                   clock=clock, deadline=80)
    with pytest.raises(RuntimeError, match="gemini-3.6-flash: HTTP 429"):
        growth._chat(LIMITED, HI)  # 60 s rests and 30 s for a request after them don't fit in 78.5 s
    with pytest.raises(RuntimeError, match=r"gemini-3.8-flash: rate-limited for 59 s more"):
        growth._chat(LIMITED, HI)  # the Gemini API is asked at once, and refuses again
    assert clock.sleeps == [] and [entry[:2] for entry in fake.times] == [
        (GEMINI, "gemini-3.8-flash"), (VERTEX, "gemini-3.8-flash"), (VERTEX, "gemini-3.6-flash"), (GEMINI, "gemini-3.8-flash")]


def test_a_400_from_one_model_doesnt_end_the_call_once_the_host_takes_the_key(monkeypatch):
    clock = FakeClock()
    fake = _google(monkeypatch, [_model("gemini-2.5-flash", thinking=None), _model("gemini-3.8-flash"), _model("gemini-3.7-flash")],
                   {"gemini-2.5-flash": [_limited("20s")],
                    "gemini-3.8-flash": [(400, {"error": {"code": 400, "message": "Request contains an invalid argument."}})],
                    "gemini-3.7-flash": [_reply("[ok]")]}, clock=clock, deadline=420)
    assert growth._chat(TWO_FIVE, HI) == "[ok]"
    assert [model for model, _body in fake.bodies] == ["gemini-2.5-flash", "gemini-3.8-flash", "gemini-3.7-flash"]


def test_a_key_that_works_on_both_hosts_still_gets_an_answer_from_vertex(monkeypatch):
    clock = FakeClock()
    _google(monkeypatch, [_model("gemini-2.5-flash", thinking=None), _model("gemini-3.8-flash")],
            {"gemini-2.5-flash": [(503, {}), (503, {})], "gemini-3.8-flash": [_limited("40s", daily=True)]},
            vertex={"gemini-2.5-flash": [_reply("[from vertex]")]}, clock=clock, deadline=420)
    assert growth._chat(TWO_FIVE, HI) == "[from vertex]"


def test_with_every_model_resting_and_no_time_to_wait_the_error_says_so(monkeypatch):
    clock = FakeClock()
    _google(monkeypatch, [_model("gemini-3.8-flash")], {"gemini-3.8-flash": []}, clock=clock, deadline=60)
    growth.RESTING[(GEMINI, "gemini-3.8-flash")] = clock.now + 50
    with pytest.raises(RuntimeError, match=r"gemini-3.8-flash: rate-limited for 50 s more"):
        growth._chat(LIMITED, HI)


class Unparsable(FakeResponse):
    def json(self):
        if isinstance(self._payload, str):
            raise ValueError("not JSON")
        return self._payload


@pytest.mark.parametrize("response, expected", [
    (_limited("17s"), 18.0),
    (_limited("17.5s"), 18.5),
    (_limited("17s", message="Quota exceeded. Please retry in 17.369797702s."), 18.369797702),
    (_limited(message="Please retry in 21.4s."), 22.4),
    (_limited("0s"), growth.MIN_REST_SECONDS),
    (_limited(), growth.PATIENT_SECONDS),  # no delay named: the patient retry's wait
    (_limited("60s"), 61.0),
    (_limited("61s"), None),  # longer than a per-minute limit: done for this run
    (_limited("20s", daily=True), None),
    (_limited("20s", quotas=["GenerateRequestsPerMinutePerProjectPerModel-FreeTier",
                             "GenerateRequestsPerDayPerProjectPerModel-FreeTier"]), None),
    (_limited("41s", quotas=["GenerateContentInputTokensPerModelPerMinute-FreeTier"]), 42.0),
    ((429, {"error": {"code": 429, "message": "Resource exhausted. Please try again later.", "status": "RESOURCE_EXHAUSTED"}}),
     growth.PATIENT_SECONDS),  # Vertex's shape
    ((429, "<html>Too Many Requests</html>"), growth.PATIENT_SECONDS),
    ((429, {"error": "busy"}), growth.PATIENT_SECONDS),
    ((429, {"error": {"details": [None, {"@type": "x.RetryInfo", "retryDelay": 5}]}}), growth.PATIENT_SECONDS),
    ((429, ["not", "a", "dict"]), growth.PATIENT_SECONDS),
])
def test_a_429_rest_is_read_without_ever_raising(response, expected):
    rest = growth._rest_seconds(Unparsable(*response))
    assert rest == (pytest.approx(expected) if expected is not None else None)


def test_growth_runs_start_and_end_with_no_model_resting_or_rate_limited(library, db, monkeypatch):
    monkeypatch.setattr(growth, "RESTING", {(GEMINI, "gemini-3.8-flash"): time.monotonic() + 600})
    monkeypatch.setattr(growth, "STRIKES", {(GEMINI, "gemini-3.8-flash"): growth.MAX_STRIKES})
    seen = []

    def run(*args, **kwargs):
        seen.append((dict(growth.RESTING), dict(growth.STRIKES)))
        growth.STRIKES[(GEMINI, "gemini-3.6-flash")] = 2  # this run's 429s
        return {}

    monkeypatch.setattr(growth, "_grow", run)
    growth.grow_libraries(db, SETTINGS)
    assert seen == [({}, {})] and growth.RESTING == {} and growth.STRIKES == {}


def test_a_429_logs_which_limit_it_hit_without_its_message(monkeypatch, caplog):
    # The Actions logs are public: the quota ids, limits and delay say what ran out, the message
    # (which can name the project) is never logged.
    clock = FakeClock()
    secret = "Quota exceeded for project 123456789."
    _google(monkeypatch, [_model("gemini-3.8-flash"), _model("gemini-3.6-flash"), _model("gemini-3.5-flash")],
            {"gemini-3.8-flash": [_limited("40s", daily=True, message=secret, limit="20")],
             "gemini-3.6-flash": [_limited("20s", message=secret)],
             "gemini-3.5-flash": [_limited("3s", message=secret), _reply("[ok]")]}, clock=clock, deadline=420)
    with caplog.at_level("INFO", logger=growth.LOG.name):
        assert growth._chat(LIMITED, HI) == "[ok]"
    assert ("Model gemini-3.8-flash is out of quota for now (GenerateRequestsPerDayPerProjectPerModel-FreeTier limit 20, "
            "retry in 40s): benched for this run") in caplog.text
    assert "Model gemini-3.6-flash is rate-limited (GenerateRequestsPerMinutePerProjectPerModel-FreeTier, retry in 20s): resting 21 s" in caplog.text
    assert "Model gemini-3.5-flash is rate-limited (GenerateRequestsPerMinutePerProjectPerModel-FreeTier, retry in 3s): asking again in 4 s" in caplog.text
    assert "123456789" not in caplog.text


@pytest.mark.parametrize("payload", ["<html>busy</html>", {"error": "busy"}, ["x"], {"error": {"details": [None, 3]}},
                                     {"error": {"details": [{"@type": "x.QuotaFailure", "violations": [None, {"quotaId": ""}]}]}}])
def test_a_429_note_is_read_without_ever_raising(payload):
    assert growth._quota_note(Unparsable(429, payload)) == "no details"


def test_a_429_note_keeps_only_plain_characters():
    odd = {"error": {"details": [{"@type": "x.QuotaFailure", "violations": [{"quotaId": "Per<b>Day</b> x", "quotaValue": "2e1; rm"}]},
                                 {"@type": "x.RetryInfo", "retryDelay": "17s\nERROR fake line"}]}}
    assert growth._quota_note(Unparsable(429, odd)) == "PerbDaybx limit 21, retry in 17sERRORfakeline"


def test_a_429_note_keeps_ascii_only_and_leaves_out_empty_pieces():
    odd = {"error": {"details": [{"@type": "x.QuotaFailure", "violations": [
        {"quotaId": "::", "quotaValue": "20"}, {"quotaId": None}, {"quotaId": "Per\u06f3Day\u01c5", "quotaValue": "1\u06631"}]},
        {"@type": "x.RetryInfo", "retryDelay": "\n"}, {"@type": "x.RetryInfo", "retryDelay": None}]}}
    assert growth._quota_note(Unparsable(429, odd)) == "PerDay limit 11"


class ScriptedGoogle:
    """The Gemini API answering with a FakeModel's replies. A limit can be set to start at a chosen
    call: (answered calls so far, model) -> the seconds that model is then rate-limited for, or
    "daily" for a daily quota. Until a limit ends, every request to that model gets a 429 with the
    time left, as Google sends it ("17s" in RetryInfo, "retry in 17.37s" in the message). Each
    request takes 0.5 s, and an answer the extra seconds `latency` gives for its call."""

    def __init__(self, model, limits, clock, latency=None):
        self.model, self.limits, self.clock, self.latency = model, dict(limits), clock, latency or {}
        self.answered, self.asked, self.until = 0, [], {}

    def post(self, url, json=None, timeout=None, **kwargs):
        name = url.split("/models/")[1].split(":")[0]
        self.clock.now += 0.5
        if url.split("/")[2] != GEMINI:
            return FakeResponse(401, {"error": {"code": 401, "message": "API keys are not supported by this API."}})
        self.asked.append((self.answered, name))
        limit = self.limits.pop((self.answered, name), None)
        if limit is not None:
            self.until[name] = float("inf") if limit == "daily" else self.clock.now + limit
        left = self.until.get(name, 0.0) - self.clock.now
        if left == float("inf"):
            return FakeResponse(*_limited("40s", daily=True))
        if left > 0:
            return FakeResponse(*_limited(f"{int(left)}s", message=f"Please retry in {left:.3f}s."))
        system = "\n".join(part["text"] for part in (json.get("systemInstruction") or {}).get("parts", []))
        prompt = json["contents"][-1]["parts"][0]["text"]
        text = self.model(None, ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": prompt}])
        self.clock.now += self.latency.get(self.answered, 0.0)
        self.answered += 1
        return FakeResponse(*_reply(text))


@pytest.mark.parametrize("first, second, sleeps", [
    (20, 25, [20.5]),  # per-minute limits on both: the soonest rest is waited out
    ("daily", 12, [13.0]),  # the preferred model is out for the day
])
def test_repaired_drafts_survive_a_grade_call_rate_limited_on_every_model(first, second, sleeps, library, db, monkeypatch):
    # Dec 23: 6 of 8 repaired drafts passed the checks, then the grade call met a 429 on every
    # model and the run lost all six. Through the HTTP layer, the grade call now waits for a model.
    clock = FakeClock()
    _google(monkeypatch, [_model("gemini-3.8-flash"), _model("gemini-3.6-flash")], {}, clock=clock, deadline=420)
    broken = {key: value for key, value in DRAFTS["pov_memes"].items() if key != "send_line"}
    model = FakeModel(drafts={"pov_memes": [broken]}, revised={"pov_memes": [copy.deepcopy(DRAFTS["pov_memes"])]})
    api = ScriptedGoogle(model, {(2, "gemini-3.8-flash"): first, (2, "gemini-3.6-flash"): second}, clock)
    monkeypatch.setattr(growth.requests, "post", api.post)
    stats = new_stats()
    assert growth.grow_kind(db, LIMITED, "pov_memes", stats=stats) == 1, stats["rejected"]
    assert model.calls == [("draft", "pov_memes"), ("revise", "pov_memes"), ("grade", "pov_memes")]
    assert clock.sleeps == sleeps and stats["repaired"] == {"pov_memes": 1}
    assert growth.generated_items(db, "pov_memes")[0][1] == generated("pov_memes")


def test_repaired_drafts_are_lost_only_when_no_rest_fits_the_budget(library, db, monkeypatch):
    # A 30 s draft and a 40 s rewrite leave 79 s of 150: a 56 s rest and a request after it don't fit.
    clock = FakeClock()
    _google(monkeypatch, [_model("gemini-3.8-flash")], {}, clock=clock, deadline=150)
    broken = {key: value for key, value in DRAFTS["pov_memes"].items() if key != "send_line"}
    model = FakeModel(drafts={"pov_memes": [broken]}, revised={"pov_memes": [copy.deepcopy(DRAFTS["pov_memes"])]})
    api = ScriptedGoogle(model, {(2, "gemini-3.8-flash"): 55}, clock, latency={0: 30.0, 1: 40.0})
    monkeypatch.setattr(growth.requests, "post", api.post)
    stats = new_stats()
    assert growth.grow_kind(db, LIMITED, "pov_memes", stats=stats) == 0
    assert model.calls == [("draft", "pov_memes"), ("revise", "pov_memes")] and clock.sleeps == []
    assert clock.now < growth.DEADLINE[0] - 70 and stats["repaired"] == {"pov_memes": 1}
    assert any(reason.startswith("pov_memes: revise failed Google model call failed (gemini-3.8-flash: HTTP 429")
               for reason in stats["rejected"]), stats["rejected"]



# ---------------------------------------------------------------- patient retries, strikes and rounds


@pytest.mark.parametrize("delay, message, waited", [
    (None, None, 8.0),  # names no delay: the patient retry's 8 s
    ("7s", "Please retry in 7.5s.", 8.5),  # RetryInfo is whole seconds: the message has the exact delay
    ("8s", None, 9.0),
    (None, "Please retry in 8.0s.", 9.0),
    ("8s", "Please retry in 8.2s.", None),  # longer than 8 s: it rests while the next model answers
])
def test_a_429_naming_up_to_8_s_is_waited_out_in_place(delay, message, waited, monkeypatch):
    # Dec 23 shape: moving down the list for a 7-8 s limit meant an overloaded model's retry and
    # another's 120 s hang before an answer, where main waited 8 s for the first model.
    clock = FakeClock()
    fake = _google(monkeypatch, [_model("gemini-3.8-flash"), _model("gemini-3.6-flash")],
                   {"gemini-3.8-flash": [_limited(delay, message=message), _reply("[3.8]")], "gemini-3.6-flash": [_reply("[3.6]")]},
                   clock=clock, deadline=420)
    answer = growth._chat(LIMITED, HI)
    if waited is None:
        assert answer == "[3.6]" and clock.sleeps == []
    else:
        assert answer == "[3.8]" and clock.sleeps == [waited]
        assert [model for model, _body in fake.bodies] == ["gemini-3.8-flash"] * 2


def test_a_429_naming_no_delay_that_outlasts_its_patient_retry_benches_the_model(monkeypatch):
    clock = FakeClock()
    fake = _google(monkeypatch, [_model("gemini-3.8-flash"), _model("gemini-3.6-flash")],
                   {"gemini-3.8-flash": [BUSY, BUSY], "gemini-3.6-flash": [_reply("[one]"), _reply("[two]")]},
                   clock=clock, deadline=420)
    assert growth._chat(LIMITED, HI) == "[one]" and growth._chat(LIMITED, HI) == "[two]"
    assert [model for model, _body in fake.bodies] == ["gemini-3.8-flash"] * 2 + ["gemini-3.6-flash"] * 2
    assert growth.BENCHED == {"gemini-3.8-flash"} and clock.sleeps == [8.0]


def test_an_outage_of_429s_naming_no_delay_costs_each_model_one_patient_retry(monkeypatch):
    # As on main: each model asked twice, with one 8 s wait, then benched. Resting such a model
    # instead paid the 8 s again every round and every call: 395 s for one call with a key both
    # hosts take, where main took 50 s.
    clock = FakeClock()
    names = ["gemini-3.9-flash", "gemini-3.8-flash", "gemini-3.7-flash", "gemini-3.6-flash", "gemini-3.5-flash", "gemini-omni-1.1-flash"]
    fake = _google(monkeypatch, [_model(name) for name in names], {name: [BUSY, BUSY] for name in names},
                   vertex={name: [BUSY, BUSY] for name in names}, clock=clock, deadline=420)
    start = clock.now
    with pytest.raises(RuntimeError, match="HTTP 429"):
        growth._chat(LIMITED, HI)
    with pytest.raises(RuntimeError, match="no model left to ask in this run"):
        growth._chat(LIMITED, HI)
    assert len(fake.bodies) == 12 and fake.vertex_bodies == [] and clock.sleeps == [8.0] * 6
    assert clock.now - start == pytest.approx(54.0) and growth.BENCHED == set(names)


def test_a_delay_that_keeps_turning_out_wrong_benches_the_model_after_3_tries(monkeypatch):
    clock = FakeClock()
    fake = _google(monkeypatch, [_model("gemini-3.8-flash")], {"gemini-3.8-flash": [_limited("5s")] * 3},
                   clock=clock, deadline=420)
    with pytest.raises(RuntimeError, match=r"failed \(gemini-3.8-flash: HTTP 429\)"):
        growth._chat(LIMITED, HI)  # asked, waited out in place, rested, asked again: benched
    with pytest.raises(RuntimeError, match="no model left to ask in this run"):
        growth._chat(LIMITED, HI)  # a later call doesn't pay for it again
    assert len(fake.bodies) == 3 and clock.sleeps == [6.0, 6.0] and growth.BENCHED == {"gemini-3.8-flash"}


def test_a_model_that_answers_after_its_patient_retry_starts_each_call_afresh(monkeypatch):
    clock = FakeClock()  # a real per-minute limit: the named delay is right every time
    _google(monkeypatch, [_model("gemini-3.8-flash")], {"gemini-3.8-flash": [_limited("5s"), _reply("[ok]")] * 4},
            clock=clock, deadline=1000)
    assert [growth._chat(LIMITED, HI) for _call in range(4)] == ["[ok]"] * 4
    assert clock.sleeps == [6.0] * 4 and not growth.BENCHED and not growth.STRIKES


def test_one_patient_retry_per_model_and_call_whatever_it_was_for(monkeypatch):
    # The retry went to a 503. After a wait, the same model's brief 429 rests it (a wait), not a
    # second retry in place: with one wait per call there is none left, and the call fails.
    clock = FakeClock()
    monkeypatch.setattr(growth, "MAX_WAITS", 1)
    _google(monkeypatch, [_model("gemini-3.8-flash")],
            {"gemini-3.8-flash": [(503, {}), _limited("30s"), _limited("5s"), _reply("[ok]")]}, clock=clock, deadline=420)
    with pytest.raises(RuntimeError, match="HTTP 429"):
        growth._chat(LIMITED, HI)
    assert clock.sleeps == [growth.PATIENT_SECONDS, 31.0]


def test_a_model_with_3_429s_in_a_row_gets_no_patient_retry_in_a_later_call(monkeypatch):
    # Call 1: a 5 s delay that turned out wrong, twice (one patient retry). Call 2: its third 429
    # benches it at once, without another wait in place.
    clock = FakeClock()
    fake = _google(monkeypatch, [_model("gemini-3.8-flash"), _model("gemini-3.6-flash")],
                   {"gemini-3.8-flash": [_limited("5s")] * 4, "gemini-3.6-flash": [(*_reply("[one]"), 10.0), _reply("[two]")]},
                   clock=clock, deadline=420)
    assert growth._chat(LIMITED, HI) == "[one]" and growth._chat(LIMITED, HI) == "[two]"
    assert clock.sleeps == [6.0] and [model for model, _body in fake.bodies].count("gemini-3.8-flash") == 3
    assert growth.BENCHED == {"gemini-3.8-flash"}


def test_after_an_overloaded_model_a_400_from_another_fails_only_that_model(monkeypatch):
    # A 503 says the host takes the key: a 400 from the next model is that model's, not the host's.
    clock = FakeClock()
    _google(monkeypatch, [_model("gemini-3.8-flash"), _model("gemini-3.7-flash"), _model("gemini-3.6-flash")],
            {"gemini-3.8-flash": [(503, {}), (503, {})],
             "gemini-3.7-flash": [(400, {"error": {"code": 400, "message": "Request contains an invalid argument."}})],
             "gemini-3.6-flash": [_reply("[ok]")]}, clock=clock, deadline=420)
    assert growth._chat(LIMITED, HI) == "[ok]"


@pytest.mark.parametrize("first", [(503, {}), BUSY])
def test_a_patient_retry_waits_only_with_time_for_a_request_after_it(first, monkeypatch):
    # 31.5 s left: an 8 s wait would leave 23.5 s, too little for any request after it.
    clock = FakeClock()
    _google(monkeypatch, [_model("gemini-3.8-flash"), _model("gemini-3.6-flash")],
            {"gemini-3.8-flash": [first], "gemini-3.6-flash": [_reply("[ok]")]}, clock=clock, deadline=32)
    assert growth._chat(LIMITED, HI) == "[ok]" and clock.sleeps == []


def test_a_rest_that_ends_in_the_last_round_gets_one_more_round(monkeypatch):
    clock = FakeClock()
    monkeypatch.setattr(growth, "MODEL_ROUNDS", 1)
    _google(monkeypatch, [_model("gemini-3.8-flash"), _model("gemini-3.9-flash")],
            {"gemini-3.8-flash": [_limited("10s"), _reply("[ok]")], "gemini-3.9-flash": [(503, {}, 12.0), (503, {}, 12.0)]},
            clock=clock, deadline=420)
    assert growth._chat(LIMITED, HI) == "[ok]"  # 3.8's 11 s rest ended while 3.9 was overloaded
    assert clock.sleeps == [growth.PATIENT_SECONDS]


def test_the_last_round_never_ends_with_a_wait(monkeypatch):
    clock = FakeClock()
    monkeypatch.setattr(growth, "MODEL_ROUNDS", 1)
    _google(monkeypatch, [_model("gemini-3.8-flash")], {"gemini-3.8-flash": [_limited("20s")]}, clock=clock, deadline=420)
    with pytest.raises(RuntimeError, match="HTTP 429"):
        growth._chat(LIMITED, HI)
    assert clock.sleeps == []  # no round after it, so a wait would only spend the budget


@pytest.mark.parametrize("other", [(503, {}), _reply(""), "reset"])
def test_any_reply_but_a_429_ends_a_models_429s_in_a_row(other, monkeypatch):
    # An overloaded model answering 429 and 503 by turns. Each 503, empty reply or dropped
    # connection ends its 429s in a row, so its third 429 in three calls still gets the patient
    # retry, and it answers: counting every 429 since its last answer would have benched it.
    clock = FakeClock()
    _google(monkeypatch, [_model("gemini-3.8-flash"), _model("gemini-3.6-flash")],
            {"gemini-3.8-flash": [BUSY, other, BUSY, other, BUSY, _reply("[three]")],
             "gemini-3.6-flash": [_reply("[one]"), _reply("[two]"), _reply("[spare]")]}, clock=clock, deadline=1000)
    assert [growth._chat(LIMITED, HI) for _call in range(3)] == ["[one]", "[two]", "[three]"]
    assert clock.sleeps == [growth.PATIENT_SECONDS] * 3 and not growth.BENCHED and not growth.STRIKES


def test_each_host_gives_a_model_its_own_patient_retry_and_count_of_429s(monkeypatch):
    # A key both hosts take. On the Gemini API, 3.8's 5 s limit outlasted its patient retry, and its
    # 41 s rest can't be waited out in the budget left. Vertex AI's limits are its own: a brief 429
    # there gets a patient retry of its own (a 6 s wait would not fit: 30 s more than 32.5 s left).
    clock = FakeClock()
    fake = _google(monkeypatch, [_model("gemini-3.8-flash")], {"gemini-3.8-flash": [_limited("5s"), _limited("40s")]},
                   vertex={"gemini-3.8-flash": [_limited("5s"), _reply("[ok]")]}, clock=clock, deadline=40)
    assert growth._chat(LIMITED, HI) == "[ok]"
    assert clock.sleeps == [6.0, 6.0]
    assert [entry[:2] for entry in fake.times] == [(GEMINI, "gemini-3.8-flash")] * 2 + [(VERTEX, "gemini-3.8-flash")] * 2


def test_without_a_deadline_each_host_gets_one_round(monkeypatch):
    # A call with no deadline (llm-check has its own now): a quick yes or no on the key. 3.8's rest
    # ends while 3.6 is overloaded, but there is no second round to ask it in.
    clock = FakeClock()
    fake = _google(monkeypatch, [_model("gemini-3.8-flash"), _model("gemini-3.6-flash")],
                   {"gemini-3.8-flash": [_limited("20s"), _reply("[ok]")], "gemini-3.6-flash": [(503, {}, 25.0), (503, {}, 25.0)]},
                   clock=clock)
    with pytest.raises(RuntimeError, match=r"failed \(gemini-3.6-flash: HTTP 503\)"):
        growth._chat(LIMITED, HI)
    assert [model for model, _body in fake.bodies] == ["gemini-3.8-flash", "gemini-3.6-flash", "gemini-3.6-flash"]


def test_a_wait_after_the_third_round_leads_to_a_fourth(monkeypatch):
    # Round 1 ends with 3.8's rest over (3.9 was overloaded), so round 2 is free. The two waits
    # follow rounds 2 and 3, and 3.8 answers in round 4.
    clock = FakeClock()
    _google(monkeypatch, [_model("gemini-3.8-flash"), _model("gemini-3.9-flash"), _model("gemini-3.6-flash")],
            {"gemini-3.8-flash": [_limited("10s"), _limited("40s"), _reply("[ok]")],
             "gemini-3.9-flash": [(503, {}, 12.0), (503, {})],
             "gemini-3.6-flash": [_limited("20s"), _limited("40s")]}, clock=clock, deadline=420)
    assert growth._chat(LIMITED, HI) == "[ok]"
    assert clock.sleeps == [growth.PATIENT_SECONDS, 20.5, 20.0]


def test_free_rounds_end_one_round_after_the_last(monkeypatch):
    # Round 1 is the last. 3.9's rest ends during it (3.6 is overloaded), so round 2 is free. 3.8's
    # rest ends during round 2, while 3.9 is slow to answer: there is no round 3 to ask it in.
    clock = FakeClock()
    monkeypatch.setattr(growth, "MODEL_ROUNDS", 1)
    fake = _google(monkeypatch, [_model("gemini-3.8-flash"), _model("gemini-3.9-flash"), _model("gemini-3.6-flash")],
                   {"gemini-3.8-flash": [_limited("40s"), _reply("[ok]")],
                    "gemini-3.9-flash": [_limited("10s"), (*_limited("10s"), 10.0)],
                    "gemini-3.6-flash": [(503, {}, 12.0), (503, {}, 12.0)]}, clock=clock, deadline=420)
    with pytest.raises(RuntimeError, match="HTTP 429"):
        growth._chat(LIMITED, HI)
    assert [model for model, _body in fake.bodies] == [
        "gemini-3.8-flash", "gemini-3.9-flash", "gemini-3.6-flash", "gemini-3.6-flash", "gemini-3.9-flash"]


def test_a_request_starts_only_with_25_s_left(monkeypatch):
    clock = FakeClock()
    monkeypatch.setattr(growth, "time", clock)
    monkeypatch.setattr(growth, "DEADLINE", [clock.now + 25.0])
    assert growth._time_left() == 20.0  # its timeout ends 5 s before the deadline
    clock.now += 0.01
    with pytest.raises(RuntimeError, match="time budget used up"):
        growth._time_left()


def test_a_call_with_every_model_benched_says_so(monkeypatch):
    _google(monkeypatch, [_model("gemini-3.8-flash")], {})
    growth.BENCHED.add("gemini-3.8-flash")
    with pytest.raises(RuntimeError, match=r"^Google model call failed \(no model left to ask in this run\)$"):
        growth._chat(LIMITED, HI)


# ---------------------------------------------------------------- rewrite replies: what can't be trusted


@pytest.mark.parametrize("extra", [{"note": "Sharpened the hook."}, {"summary": "1 rewrite", "count": 1},
                                   {"item": None, "note": "done"}, {"id": "summary", "note": "All set."},
                                   {"source": "editor notes"}])
def test_an_object_in_a_rewrite_reply_that_cant_be_a_rewrite_is_ignored(extra, library, db, monkeypatch):
    rewrite = changed("playbooks", {"send_line": OTHER_SEND_LINE})
    model = FakeModel(grade=7, regrade=9, numbered=False, revised={"playbooks": [{"n": 1, "item": rewrite}, extra]})
    kept, stats = grow(db, "playbooks", model, monkeypatch)
    assert kept == 1 and growth.generated_items(db, "playbooks")[0][1]["send_line"] == OTHER_SEND_LINE, stats["rejected"]


def test_an_unnumbered_reply_for_code_puzzles_sent_with_repairs_is_dropped(library, db, monkeypatch):
    # In reverse order, the recoded repair would take the near miss's place, which skips the
    # puzzle check, and be stored with an explanation written for its old code.
    broken = {key: value for key, value in ALIAS_PUZZLE.items() if key != "send_line"}
    recoded = {**copy.deepcopy(ALIAS_PUZZLE), "code": "x = [1, 2]\ny = x + [4]\nprint(len(x))", "answer_index": 0}
    near_rewrite = {**copy.deepcopy(DRAFTS["code_puzzles"]), "send_line": "Send this to the friend who still slices by hand."}
    model = PromptLog(drafts={"code_puzzles": [copy.deepcopy(DRAFTS["code_puzzles"]), broken]}, grade=7, regrade=9,
                      numbered=False, revised={"code_puzzles": [recoded, near_rewrite]})
    kept, stats = grow(db, "code_puzzles", model, monkeypatch)
    assert kept == 0 and growth.generated_items(db, "code_puzzles") == []
    assert ("code_puzzles: rewrite reply dropped, 2 rewrites without numbers for 2 entries, near misses and "
            "repairs of code puzzles together") in stats["rejected"]


@pytest.mark.parametrize("order", ["as sent", "swapped"])
def test_an_unnumbered_reply_of_code_puzzle_repairs_alone_counts_by_position(order, library, db, monkeypatch):
    # No near miss for a repair to take the place of, and each repair must keep its own entry's code
    # and marked answer: a swapped pair fails that check instead of storing anything wrong.
    puzzles = [copy.deepcopy(DRAFTS["code_puzzles"]), copy.deepcopy(ALIAS_PUZZLE)]
    broken = [{key: value for key, value in puzzle.items() if key != "send_line"} for puzzle in puzzles]
    model = PromptLog(drafts={"code_puzzles": broken}, numbered=False,
                      revised={"code_puzzles": puzzles if order == "as sent" else puzzles[::-1]})
    kept, stats = grow(db, "code_puzzles", model, monkeypatch)
    if order == "as sent":
        assert kept == 2 and stats["repaired"] == {"code_puzzles": 2}, stats["rejected"]
    else:
        assert kept == 0 and growth.generated_items(db, "code_puzzles") == [], stats["rejected"]


def test_a_rewrite_reply_with_nothing_that_can_be_a_rewrite_says_so(library, db, monkeypatch):
    wrapped = {"entry": 1, "rewritten": changed("playbooks", {"send_line": OTHER_SEND_LINE})}
    model = FakeModel(grade=7, regrade=9, numbered=False, revised={"playbooks": [wrapped]})
    kept, stats = grow(db, "playbooks", model, monkeypatch)
    assert kept == 0 and "playbooks: rewrite reply had no rewrites in it (1 object(s) ignored)" in stats["rejected"]


def test_an_unnumbered_reply_still_counts_by_position_outside_code_puzzles(library, db, monkeypatch):
    broken = {key: value for key, value in OTHER_PLAYBOOK.items() if key != "send_line"}
    near_rewrite = changed("playbooks", {"send_line": OTHER_SEND_LINE})
    model = PromptLog(drafts={"playbooks": [copy.deepcopy(DRAFTS["playbooks"]), broken]}, grade=7, regrade=9,
                      numbered=False, revised={"playbooks": [near_rewrite, copy.deepcopy(OTHER_PLAYBOOK)]})
    kept, stats = grow(db, "playbooks", model, monkeypatch)
    assert kept == 2 and stats["repaired"] == {"playbooks": 1}


@pytest.mark.parametrize("placeholder", [{"item": None}, {"item": "No changes needed."}, {"id": 2, "note": "Kept as is."}])
@pytest.mark.parametrize("first", [True, False])
def test_an_unnumbered_reply_to_near_misses_alone_keeps_its_rewrites_past_a_placeholder(placeholder, first, library, db,
                                                                                        monkeypatch):
    # Near misses only: a rewrite's place among them doesn't matter (each is checked and regraded on
    # its own), so a placeholder in one entry's place no longer drops the other entry's rewrite.
    rewrite = changed("playbooks", {"send_line": OTHER_SEND_LINE})
    model = PromptLog(drafts={"playbooks": [copy.deepcopy(DRAFTS["playbooks"]), copy.deepcopy(OTHER_PLAYBOOK)]}, grade=7,
                      regrade=9, numbered=False,
                      revised={"playbooks": [placeholder, rewrite] if first else [rewrite, placeholder]})
    kept, stats = grow(db, "playbooks", model, monkeypatch)
    assert kept == 1 and growth.generated_items(db, "playbooks")[0][1]["send_line"] == OTHER_SEND_LINE, stats["rejected"]


def test_an_unnumbered_reply_to_near_misses_counts_no_more_rewrites_than_entries(library, db, monkeypatch):
    versions = [changed("playbooks", {"send_line": line}) for line in (
        OTHER_SEND_LINE, "Send this to the friend prepping for Friday.", "Send this to the friend who just got the call.")]
    model = PromptLog(grade=7, regrade=9, numbered=False, revised={"playbooks": versions})
    kept, stats = grow(db, "playbooks", model, monkeypatch)
    assert kept == 1 and growth.generated_items(db, "playbooks")[0][1]["send_line"] == OTHER_SEND_LINE, stats["rejected"]


# ---------------------------------------------------------------- model calls: what the final review found


def test_an_overload_before_a_429_in_the_same_visit_does_not_end_its_429s_in_a_row(monkeypatch):
    # Each visit to 3.8: a 503, the patient retry, then a short 429. The visit ends in a 429, so its
    # 429s in a row add up and it is benched after the third, instead of costing 8 s every call.
    clock = FakeClock()
    slow = lambda text: (*_reply(text), 10.0)  # 3.8's rest is over by the next call
    fake = _google(monkeypatch, [_model("gemini-3.8-flash"), _model("gemini-3.6-flash")],
                   {"gemini-3.8-flash": [(503, {}), _limited("5s")] * 4,
                    "gemini-3.6-flash": [slow(f"[{n}]") for n in range(4)]}, clock=clock, deadline=1000)
    assert [growth._chat(LIMITED, HI) for _call in range(4)] == ["[0]", "[1]", "[2]", "[3]"]
    assert "gemini-3.8-flash" in growth.BENCHED and clock.sleeps == [growth.PATIENT_SECONDS] * 3
    assert [model for model, _body in fake.bodies].count("gemini-3.8-flash") == 6


@pytest.mark.parametrize("first", [(503, {}), BUSY])
def test_a_refusal_after_an_overload_or_429_is_the_models_not_the_hosts(first, monkeypatch):
    # The host took the key (a 503 or a 429 says so), so a 400 after the patient retry is this model
    # refusing this request: the next model is asked, instead of the host being given up on.
    clock = FakeClock()
    refusal = (400, {"error": {"code": 400, "message": "Request contains an invalid argument.", "status": "INVALID_ARGUMENT"}})
    fake = _google(monkeypatch, [_model("gemini-3.8-flash"), _model("gemini-3.6-flash")],
                   {"gemini-3.8-flash": [first, refusal], "gemini-3.6-flash": [_reply("[ok]")]}, clock=clock, deadline=420)
    assert growth._chat(LIMITED, HI) == "[ok]"
    assert fake.vertex_bodies == []


SECRET_BODY = {"error": {
    "code": 403, "status": "PERMISSION_DENIED",
    "message": "Generative Language API has not been used in project 123456789012 before or it is disabled. Key AIza-test.",
    "details": [{"@type": "type.googleapis.com/google.rpc.ErrorInfo", "reason": "SERVICE_DISABLED", "domain": "googleapis.com",
                 "metadata": {"consumer": "projects/123456789012", "service": "generativelanguage.googleapis.com"}},
                {"@type": "type.googleapis.com/google.rpc.Help", "links": [{"url": "https://console.example/123456789012"}]}]}}


def test_a_refusal_names_its_reason_but_never_carries_the_body(monkeypatch):
    # llm-check prints this message in a public log: Google's message names the project, and other
    # services quote part of the key.
    _google(monkeypatch, [_model("gemini-3.8-flash")], {"gemini-3.8-flash": [(403, SECRET_BODY)]})
    with pytest.raises(RuntimeError) as caught:
        growth._chat(LIMITED, HI)
    message = str(caught.value)
    assert message == ("Google model call failed (generativelanguage.googleapis.com HTTP 403 PERMISSION_DENIED "
                       "SERVICE_DISABLED; aiplatform.googleapis.com HTTP 401)")
    for secret in ("123456789012", "AIza", "consumer", "not been used", "console"):
        assert secret not in message


@pytest.mark.parametrize("status, payload, expected", [
    (401, {"error": {"message": "Incorrect API key provided: sk-abc***xyz.", "type": "invalid_request_error",
                     "code": "invalid_api_key"}}, "HTTP 401 invalid_api_key invalid_request_error"),
    (502, "<html><body>Bad gateway for key sk-abc</body></html>", "HTTP 502"),
    (400, {"error": {"code": 400, "message": "key sk-abc", "status": "sk-abc"}}, "HTTP 400"),
    (403, {"error": {"code": 403, "status": "AIzaSyD-key", "type": "Key AIzaSyD", "details": [{"@type": "x.ErrorInfo",
                                                                                     "reason": "AIzaSyD"}]}}, "HTTP 403"),
    (429, ["sk-abc"], "HTTP 429"),
])
def test_an_openai_style_refusal_never_carries_the_body(status, payload, expected, monkeypatch):
    settings = Settings(llm_api_key="sk-abc", llm_base_url="https://llm.example/v1", llm_model="m")
    monkeypatch.setattr(growth.requests, "post", lambda *args, **kwargs: Unparsable(status, payload))
    with pytest.raises(RuntimeError) as caught:
        growth._chat(settings, HI)
    assert str(caught.value) == expected


@pytest.mark.parametrize("body", [
    "<html>Service Unavailable</html>",
    ["not", "an", "object"],
    {"candidates": "oops"},
    {"candidates": [None]},
    {"candidates": [{"content": "text"}]},
    {"candidates": [{"content": {"parts": "text"}}]},
    {"candidates": [{"content": {"parts": [None, "text", {"text": 5}]}}]},
])
def test_a_reply_that_isnt_googles_shape_reads_as_empty_and_the_next_model_is_asked(body, monkeypatch):
    fake = _google(monkeypatch, [_model("gemini-3.8-flash"), _model("gemini-3.6-flash")],
                   {"gemini-3.8-flash": [(200, body)], "gemini-3.6-flash": [_reply("[ok]")]})
    monkeypatch.setattr(growth.requests, "post", lambda url, **kwargs: Unparsable(*_as_pair(fake.post(url, **kwargs))))
    assert growth._chat(LIMITED, HI) == "[ok]"


def _as_pair(response):
    return response.status_code, response._payload


def test_token_counts_that_arent_an_object_dont_lose_the_answer(monkeypatch):
    status, body = _reply("[ok]")
    _google(monkeypatch, [_model("gemini-3.8-flash")], {"gemini-3.8-flash": [(status, {**body, "usageMetadata": "n/a"})]})
    assert growth._chat(LIMITED, HI) == "[ok]"


def test_llm_check_waits_out_a_brief_rate_limit(monkeypatch):
    # The only model with quota left is limited for 20 s: llm-check waits it out within its budget
    # (one round, as before, called that a failed key), and leaves no deadline or rest behind.
    clock = FakeClock()
    _google(monkeypatch, [_model("gemini-3.8-flash"), _model("gemini-3.6-flash")],
            {"gemini-3.8-flash": [_limited("20s"), _reply("ok")], "gemini-3.6-flash": [_limited(daily=True)]}, clock=clock)
    assert growth.llm_check(LIMITED) == "ok (model: gemini-3.8-flash via generativelanguage.googleapis.com)"
    assert clock.sleeps == [20.5]  # its 21 s rest, from the 429 half a second before
    assert growth.DEADLINE == [None] and not growth.BENCHED and not growth.RESTING and not growth.STRIKES


def test_llm_check_ends_within_its_budget(monkeypatch):
    clock = FakeClock()
    start = clock.now
    _google(monkeypatch, [_model(name) for name in ("gemini-3.8-flash", "gemini-3.7-flash", "gemini-3.6-flash")],
            {"gemini-3.8-flash": ["timeout"], "gemini-3.7-flash": ["timeout"], "gemini-3.6-flash": [_reply("ok")]}, clock=clock)
    with pytest.raises(RuntimeError, match="time budget used up"):
        growth.llm_check(LIMITED)
    assert clock.now - start <= growth.LLM_CHECK_SECONDS
    assert growth.DEADLINE == [None] and not growth.BENCHED


def test_cli_tracebacks_never_show_local_variables():
    # llm-check's traceback lands in a public log, and frames there hold the settings and the key.
    from app.cli import app

    assert app.pretty_exceptions_show_locals is False


@pytest.mark.parametrize("listing", [[], {"models": None}, {"models": [None, "x"]}, {"models": "x"}, {"models": 5}, "<html>"])
def test_a_model_list_that_isnt_googles_shape_falls_back_to_the_known_models(listing, monkeypatch):
    fake = _google(monkeypatch, [], {model: [_reply("[ok]")] for model in growth.FALLBACK_MODELS})
    monkeypatch.setattr(growth.requests, "get", lambda *args, **kwargs: Unparsable(200, listing))
    assert growth._chat(LIMITED, HI) == "[ok]"
    assert [model for model, _body in fake.bodies] == [growth.FALLBACK_MODELS[0]]


def test_a_model_list_keeps_the_good_entries_among_bad_ones(monkeypatch):
    _google(monkeypatch, [], {"gemini-3.6-flash": [_reply("[ok]")]})
    listing = {"models": [None, "gemini-3.8-flash", _model("gemini-3.6-flash"), {"name": 5},
                          {**_model("gemini-3.9-flash"), "supportedGenerationMethods": 1},
                          {**_model("gemini-3.7-flash"), "supportedGenerationMethods": "generateContent"},
                          {**_model("gemini-3.5-flash"), "outputTokenLimit": float("inf")}]}
    monkeypatch.setattr(growth.requests, "get", lambda *args, **kwargs: Unparsable(200, listing))
    assert growth.available_models(LIMITED) == ["gemini-3.6-flash", "gemini-3.5-flash"]
    assert growth._MODEL_INFO["gemini-3.5-flash"]["output"] == 0


@pytest.mark.parametrize("payload", ["<html>oops</html>", {}, {"choices": []}, {"choices": [{"message": None}]},
                                     {"choices": [{"message": {"content": None}}]}, ["x"]])
def test_an_openai_style_reply_that_isnt_its_shape_fails_as_a_runtime_error(payload, monkeypatch):
    settings = Settings(llm_api_key="sk-abc", llm_base_url="https://llm.example/v1", llm_model="m")
    monkeypatch.setattr(growth.requests, "post", lambda *args, **kwargs: Unparsable(200, payload))
    with pytest.raises(RuntimeError, match="unreadable reply"):
        growth._chat(settings, HI)



@pytest.mark.parametrize("content", ["[ok]", ""])
def test_an_openai_style_reply_in_its_shape_is_returned(content, monkeypatch):
    settings = Settings(llm_api_key="sk-abc", llm_base_url="https://llm.example/v1", llm_model="m")
    reply = {"choices": [{"message": {"role": "assistant", "content": content, "refusal": None}, "finish_reason": "stop"}]}
    monkeypatch.setattr(growth.requests, "post", lambda *args, **kwargs: Unparsable(200, reply))
    assert growth._chat(settings, HI) == content
