"""Weekly library growth: new items for the reel libraries, written by a free model,
inspired by what is outperforming in the niche, checked twice before use.

Off unless an API key is configured (LLM_API_KEY secret). The default endpoint is
Google's Gemini API through its OpenAI-compatible URL, which has a free tier.
Search hacks (libraries.HACKS and the hacks_v2 content library) are never
generated: they must be factually exact, so they stay hand-written.

What grows, each at most once every `every_days` (a library is due when nothing
was added to it since):
- The tip libraries in libraries.py: resume redlines and interview chats, every
  run they are due, first, exactly as before.
- The content libraries in app/writing/content/ (CONTENT_KINDS: POV skits, hot
  takes, resume spots, A/B/C answers, playbooks and code puzzles). Growth runs
  inside the posting job's time budget, so one run grows at most
  `content_kinds_per_run` of them, and only while enough of the budget is left:
  the libraries with the fewest unused items go first (a library that was tried
  in this window and kept nothing waits for the others), and one with plenty of
  unused items skips its turn. Generated items get stable ids, "g-" plus a short
  hash of the item, and content_library.items() serves them after the
  hand-written ones.

Checks, in order:
1. Shape and rules. Tips: check(), exact fields, word counts, a metric in every
   rewritten bullet, no real company names, no stats or money claims, no
   promises. Content: check_generated(), which is content_lint.lint_item (code
   puzzles really run and must print the marked answer) plus stricter rules for
   model-written text: no money, percentages or years, no search tricks, no
   real companies, no legal, visa, tax or medical topics, no source the model
   claims to have checked. Code puzzles also run again: the output must not
   change between runs.
2. Not a repeat of any existing id, hook or headline, hand-written or generated.
3. A second model call grades each item; only 8/10 or better is kept. Near misses
   get one rewrite with the editor's note and are checked and graded again.
"""

from __future__ import annotations

import builtins
import hashlib
import io
import json
import keyword
import logging
import random
import re
import time
import tokenize
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

import requests

from app.config import Settings
from app.db import Database
from app.writing import content_library, content_lint
from app.writing.libraries import CHATS, REDLINES

LOG = logging.getLogger(__name__)

BANNED = re.compile(
    r"studies show|research shows|statistic|guarantee|you will get (hired|the job)|#|https?://|"
    r"\b\d+\s*(%|percent) of (recruiters|students|companies|people|applicants|hiring managers|candidates|resumes)\b|"
    r"\b(google|meta|amazon|apple|microsoft|netflix|openai|nvidia|stripe|facebook|tesla)\b",
    re.I,
)
# Money and percentages read as claims everywhere except inside an example resume
# bullet ("cut load time 40%", "saved $2K a month"), where they are the point.
CLAIMS = re.compile(r"%|\$\d|percent", re.I)

SYSTEM = """You write short, specific career tips for @careerstacked, an Instagram account for CS
students hunting internships and new grad jobs. Viewers hate vague advice. Every item must be
something a student can copy today: an exact resume bullet, or exact words to say.
Never name real companies or people. No statistics, no salary numbers, no promises."""

FORMAT_HELP = {
    "redline": (
        'Resume bullet rewrites. Fields: "hook" (4-12 words, a scroll-stopping line), "weak" (the vague bullet '
        'most students write, 3-14 words), "strong" (the rewrite: action verb, what was built, a concrete number, '
        '8-22 words; numbers are example figures on an example resume), "why" (one plain reason, 5-16 words).'
    ),
    "chat": (
        'Interview moments. Fields: "hook" (4-12 words), "question" (what the interviewer or recruiter asks, '
        '3-16 words), "bad" (the answer most students give, 1-18 words), "good" (exact words that work, 8-35 '
        'words, first person), "why" (one plain reason, 5-16 words).'
    ),
}


GRADER = """You are a harsh editor for an Instagram account that gives CS students career tips.
Give each item ONE overall grade from 1 to 10. Most drafts are a 5 to 7. Be stingy:
- A tip students have heard a hundred times ("quantify your impact", "show don't tell") is 5 or below
  unless the example itself is unusually sharp.
- A hook that is a label ("How to handle feedback", "Your approach to X") instead of a line that
  makes a student stop scrolling is 6 or below.
- Anything wrong, outdated, risky to say in a real interview, or that sounds like a robot is 3 or below.
- 8 means as good as the calibration examples. 9 or 10 is rare.
Numbers inside resume bullets are example figures; that is fine."""

WEAK_EXAMPLE = {
    "redline": {
        "hook": "How to improve your resume bullets.",
        "weak": "Worked on a web app.",
        "strong": "Developed a web application using modern technologies, improving efficiency by 30%.",
        "why": "Quantify your impact.",
    },
    "chat": {
        "hook": "How to answer the weakness question.",
        "question": "What is your greatest weakness?",
        "bad": "I'm a perfectionist.",
        "good": "I sometimes take on too much, but I'm learning to prioritize and delegate tasks better.",
        "why": "Show self-awareness.",
    },
}


FIELDS = {
    "redline": ("hook", "weak", "strong", "why"),
    "chat": ("hook", "question", "bad", "good", "why"),
}


def _words(text: str) -> int:
    return len(str(text or "").split())


def _similar(a: str, b: str) -> bool:
    left = set(re.findall(r"[a-z0-9']+", a.lower()))
    right = set(re.findall(r"[a-z0-9']+", b.lower()))
    return bool(left and right) and len(left & right) / len(left | right) >= 0.5


def check(kind: str, item: dict, existing_hooks: list[str]) -> str | None:
    """Why an item is rejected, or None if it passes the rule checks."""

    limits = {
        "redline": {"hook": (4, 13), "weak": (2, 16), "strong": (8, 24), "why": (4, 18)},
        "chat": {"hook": (4, 13), "question": (3, 18), "bad": (1, 20), "good": (8, 38), "why": (4, 18)},
    }[kind]
    for key, (low, high) in limits.items():
        value = str(item.get(key) or "").strip()
        if not value:
            return f"missing {key}"
        if not low <= _words(value) <= high:
            return f"{key} length ({_words(value)} words)"
        if BANNED.search(value):
            return f"banned content in {key}"
        if CLAIMS.search(value) and not (kind == "redline" and key in ("weak", "strong")):
            return f"money or percent claim in {key}"
        if re.search(r"[\[\]{}<>`*_]|\bX\b|\bY\b|\.\.\.", value):
            return f"placeholder or markup in {key}"
    if kind == "redline" and not re.search(r"\d", item["strong"]):
        return "rewrite has no number"
    for hook in existing_hooks:
        if _similar(item["hook"], hook):
            return "repeat of an existing hook"
    return None


LAST_MODEL = [""]
# Wall-clock budget for one growth run (time.monotonic() deadline). Growth runs inside
# the posting job, so it must never run long enough to delay or time out a post.
DEADLINE: list[float | None] = [None]
# Models that timed out, are missing, or ran out of a daily quota during this growth run: skip
# them for the rest of the run instead of waiting on them again.
BENCHED: set[str] = set()
# A 429 is usually a per-minute limit, and Google says when that model frees up. Each model gets
# one patient retry per host and call: a short wait is waited out in place. After a longer one the
# model rests while the others are tried, and when every model left is resting, the soonest is
# waited for if the growth budget allows. (Benching on every 429 left no model for a rewrite's
# regrade, and lost every repaired draft.) A model is benched for the run on a daily quota, a wait
# over a minute, a 429 that names no delay and outlasts its patient retry, or MAX_STRIKES 429s in
# a row: a delay that keeps turning out wrong says nothing about when it frees.
RESTING: dict[tuple[str, str], float] = {}  # (host, model) -> time.monotonic() when it may be asked again
STRIKES: dict[tuple[str, str], int] = {}  # (host, model) -> 429s in a row this run (a visit ending otherwise ends them)
MAX_STRIKES = 3
PATIENT_SECONDS = 8.0  # the patient retry's wait: an overloaded model, or a 429 that names no delay
MAX_REST_SECONDS = 60.0  # a longer delay (or a daily quota) benches the model for the run
REST_PAD_SECONDS = 1.0  # RetryInfo is whole seconds ("17s" for 17.37 s): never ask a moment too soon
MIN_REST_SECONDS = 2.0
MAX_WAITS = 2  # rests waited out per call, across both hosts, and only inside a run's budget (growth, llm-check)
MODEL_ROUNDS = 4  # rounds over the models per host that a wait can lead to; a rest that ends in the last one gets one more
REST_MARGIN_SECONDS = 30.0  # a rest is waited out only with this much budget left after it
MIN_REQUEST_SECONDS = 25.0  # no request starts with less budget left than this
LLM_CHECK_SECONDS = 180.0  # llm-check's budget: room for a hung model's timeout and a rest after it
GROWTH_BUDGET_SECONDS = 420
# The content libraries growth adds to: every one but hacks_v2 (see content_library).
CONTENT_KINDS = content_library.GENERATED_KINDS
# One run grows at most this many content libraries, and starts one only with this much of
# the budget left: drafting, grading and rewriting long items takes a few minutes.
CONTENT_KINDS_PER_RUN = 2
MIN_SECONDS_PER_KIND = 150
# A content library with this many unused items has months of reels left: it skips its turn.
ENOUGH_UNUSED = 150


def _time_left() -> float:
    if DEADLINE[0] is None:
        return 120.0
    left = DEADLINE[0] - time.monotonic()
    if left < MIN_REQUEST_SECONDS:
        raise RuntimeError("time budget used up")
    return min(120.0, left - 5)
# Used only if Google's model list can't be read. Google retires models over time,
# so the list below is a fallback; normally the live list decides.
FALLBACK_MODELS = ["gemini-2.5-flash", "gemini-flash-latest", "gemini-2.0-flash"]
_MODEL_CACHE: dict[str, list[str]] = {}
# Thinking counts against maxOutputTokens (Google's thinking guide). At the default level a Gemini
# 3.x Flash model thought about 7,860 tokens on a draft prompt and was cut off at the old 8,192
# limit with a third of one item written (finish=MAX_TOKENS, Dec 23). So: a high limit, capped at
# what the model allows, and low thinking on the models that take a thinking level (3.x and later).
MIN_OUTPUT_TOKENS = 32768
THINKING_LEVEL = "low"
_MODEL_INFO: dict[str, dict] = {}  # model -> {"output": outputTokenLimit, "thinking": bool}, from the model list
_NO_THINKING_LEVEL: set[str] = set()  # models that refused a thinking level (HTTP 400): asked without one
# Output limits for fallback models, used only when the model list (which has every model's own
# limit) couldn't be read. Gemini 2.0 Flash allows 8,192; a request above a model's limit is refused.
_KNOWN_OUTPUT_LIMITS = {"gemini-2.0-flash": 8192, "gemini-2.0-flash-lite": 8192}
GEMINI_HOST = "https://generativelanguage.googleapis.com/v1beta"
SKIP_MODEL_WORDS = ("image", "tts", "audio", "live", "embedding", "vision", "robotics", "computer-use", "native", "learnlm", "gemma", "aqa")


def _model_rank(name: str) -> tuple:
    version = re.search(r"gemini-(\d+(?:\.\d+)?)", name)
    unstable = any(word in name for word in ("preview", "exp", "experimental"))
    return (
        unstable,  # stable first
        "lite" in name,  # full flash before lite
        "latest" in name,  # pinned versions before moving aliases
        -(float(version.group(1)) if version else 0.0),  # newest version first
        name,
    )


def available_models(settings: Settings) -> list[str]:
    """Flash models this key can call right now, best first (cached per run)."""

    key = settings.llm_api_key
    if key in _MODEL_CACHE:
        return _MODEL_CACHE[key]
    names: list[str] = []
    try:
        response = requests.get(f"{GEMINI_HOST}/models", params={"pageSize": 200}, headers={"x-goog-api-key": key}, timeout=30)
        if response.status_code < 400:
            payload = response.json()
            listed = payload.get("models") if isinstance(payload, dict) else None
            for model in listed if isinstance(listed, list) else []:  # any other shape: the fallback list
                if not isinstance(model, dict):
                    continue
                name = str(model.get("name", "")).removeprefix("models/")
                methods = model.get("supportedGenerationMethods")
                if not isinstance(methods, list):
                    continue  # an entry that isn't Google's shape: skipped
                if "generateContent" in methods and "flash" in name and not any(word in name for word in SKIP_MODEL_WORDS):
                    names.append(name)
                    info = {"thinking": model.get("thinking")}
                    try:
                        info["output"] = int(model.get("outputTokenLimit") or 0)
                    except (TypeError, ValueError, OverflowError):
                        info["output"] = 0
                    _MODEL_INFO[name] = info
        LOG.info("Model list -> HTTP %s, %d usable flash models", response.status_code, len(names))
    except (requests.RequestException, ValueError) as exc:
        LOG.info("Model list failed: %s", type(exc).__name__)
    names = sorted(set(names), key=_model_rank)[:6] or list(FALLBACK_MODELS)
    _MODEL_CACHE[key] = names
    return names


def _limit(response) -> tuple[bool, float | None]:
    """What a 429 says about its limit: whether a daily quota ran out, and the longest delay it names
    (Google's RetryInfo, or "retry in 17.3s" in the message), None when it names none."""

    try:
        payload = response.json()
    except ValueError:
        payload = None
    error = payload.get("error") if isinstance(payload, dict) else None
    error = error if isinstance(error, dict) else {}
    details = error.get("details") if isinstance(error.get("details"), list) else []
    daily, delays = False, []
    for detail in details:
        if not isinstance(detail, dict):
            continue
        kind = str(detail.get("@type", ""))
        if kind.endswith("QuotaFailure"):
            violations = detail.get("violations") if isinstance(detail.get("violations"), list) else []
            daily = daily or any(isinstance(violation, dict) and "PerDay" in str(violation.get("quotaId", ""))
                                 for violation in violations)
        elif kind.endswith("RetryInfo"):
            match = re.fullmatch(r"\s*(\d+(?:\.\d+)?)s\s*", str(detail.get("retryDelay", "")))
            if match:
                delays.append(float(match.group(1)))
    match = re.search(r"retry in (\d+(?:\.\d+)?)\s*s", str(error.get("message", "")), re.IGNORECASE)
    if match:
        delays.append(float(match.group(1)))
    return daily, (max(delays) if delays else None)


def _rest_seconds(response) -> float | None:
    """How long a model rests after a 429: the delay it names, padded, or PATIENT_SECONDS if it names
    none. None when a daily quota ran out, or the delay is over MAX_REST_SECONDS: that model is
    done for this run."""

    daily, delay = _limit(response)
    if daily or (delay is not None and delay > MAX_REST_SECONDS):
        return None
    if delay is None:
        return PATIENT_SECONDS
    return max(delay + REST_PAD_SECONDS, MIN_REST_SECONDS)


def _quota_note(response) -> str:
    """What a 429 says about its limit, for the log: the quota ids with their limits, and the delay
    asked for. Never the message, which can name the project: the Actions logs are public."""

    try:
        payload = response.json()
    except ValueError:
        return "no details"
    error = payload.get("error") if isinstance(payload, dict) else None
    details = error.get("details") if isinstance(error, dict) and isinstance(error.get("details"), list) else []
    notes: list[str] = []
    for detail in details:
        if not isinstance(detail, dict):
            continue
        kind = str(detail.get("@type", ""))
        if kind.endswith("QuotaFailure") and isinstance(detail.get("violations"), list):
            for violation in detail["violations"]:
                quota = re.sub(r"[^A-Za-z0-9_.-]", "", str(violation.get("quotaId") or ""))[:80] if isinstance(violation, dict) else ""
                limit = re.sub(r"[^0-9]", "", str(violation.get("quotaValue") or ""))[:12] if quota else ""
                if quota:
                    notes.append(f"{quota} limit {limit}" if limit else quota)
        elif kind.endswith("RetryInfo"):
            delay = re.sub(r"[^A-Za-z0-9.]", "", str(detail.get("retryDelay") or ""))[:20]
            if delay:
                notes.append("retry in " + delay)
    return ", ".join(notes[:4]) or "no details"


def _error_note(response) -> str:
    """A refusal's machine-readable reason, for the error message: Google's status and ErrorInfo
    reasons (or an OpenAI-style code and type), plain characters only. Never the message, which
    can name the project or quote the key: errors reach public logs."""

    try:
        payload = response.json()
    except ValueError:
        return ""
    error = payload.get("error") if isinstance(payload, dict) else None
    if not isinstance(error, dict):
        return ""
    values = [error.get("status"), error.get("code"), error.get("type")]
    details = error.get("details") if isinstance(error.get("details"), list) else []
    values += [detail.get("reason") for detail in details
               if isinstance(detail, dict) and str(detail.get("@type", "")).endswith("ErrorInfo")]
    notes: list[str] = []
    for value in values:
        # Only a value shaped like a code word (PERMISSION_DENIED, invalid_api_key) is kept, as it
        # is: anything else could be free text. (A numeric code repeats the HTTP status.)
        if isinstance(value, str) and re.fullmatch(r"[A-Z][A-Z0-9_]{1,39}|[a-z][a-z0-9_]{1,39}", value):
            if value not in notes:
                notes.append(value)
    return " ".join(notes[:3])


def _reply_text(response) -> tuple[str, str, dict]:
    """A 200 reply's answer (thoughts left out), its finish reason and its token use. A body that
    isn't the shape Google sends reads as an empty reply, so the next model is asked, instead of
    raising out of the call."""

    try:
        payload = response.json()
    except ValueError:
        return "", "unreadable", {}
    if not isinstance(payload, dict):
        return "", "unreadable", {}
    candidates = payload.get("candidates")
    candidate = candidates[0] if isinstance(candidates, list) and candidates and isinstance(candidates[0], dict) else {}
    content = candidate.get("content")
    parts = content.get("parts") if isinstance(content, dict) else None
    text = "".join(part["text"] for part in (parts if isinstance(parts, list) else [])
                   if isinstance(part, dict) and isinstance(part.get("text"), str) and not part.get("thought"))
    finish = re.sub(r"[^A-Za-z0-9_]", "", str(candidate.get("finishReason")))[:40]
    usage = payload.get("usageMetadata")
    return text, finish, usage if isinstance(usage, dict) else {}


def _generation_config(model: str, max_tokens: int) -> dict:
    """Room for thinking and the whole reply, within the model's own output limit; low thinking
    where the model takes a thinking level (Gemini 3 and later; earlier models reject one)."""

    info = _MODEL_INFO.get(model, {})
    tokens = max(max_tokens, MIN_OUTPUT_TOKENS)
    limit = info.get("output") or _KNOWN_OUTPUT_LIMITS.get(model)
    if limit:
        tokens = min(tokens, limit)
    config: dict = {"temperature": 0.8, "maxOutputTokens": tokens}
    version = re.search(r"gemini-(\d+)", model)
    if version and int(version.group(1)) >= 3 and info.get("thinking") is not False and model not in _NO_THINKING_LEVEL:
        config["thinkingConfig"] = {"thinkingLevel": THINKING_LEVEL}
    return config


def _vertex_express(settings: Settings, messages: list[dict], max_tokens: int) -> str:
    """Google keys: Gemini API (AI Studio) first, then Vertex AI express mode."""

    system = "\n".join(m["content"] for m in messages if m["role"] == "system")
    contents = [
        {"role": "user" if m["role"] == "user" else "model", "parts": [{"text": m["content"]}]}
        for m in messages
        if m["role"] != "system"
    ]
    # Newer Gemini models "think" first and that counts against the output limit: see _generation_config.
    body: dict = {"contents": contents}
    if system:
        body["systemInstruction"] = {"parts": [{"text": system}]}
    live = available_models(settings)
    preferred = [settings.llm_model] if settings.llm_model in live or not live else []
    models = preferred + [m for m in live if m not in preferred]
    hosts = [
        f"{GEMINI_HOST}/models/{{model}}:generateContent",
        "https://aiplatform.googleapis.com/v1/publishers/google/models/{model}:generateContent",
    ]
    errors: list[str] = []  # each host's last error, for the message if no model answers
    waits_left = MAX_WAITS
    for host in hosts:
        host_name = host.split("/")[2]
        last_error = ""
        accepted = False  # this host takes the key: a model answered, or was busy or rate-limited
        failed: set[str] = set()  # models that failed some other way: later rounds are only for rests
        patient: set[str] = set()  # models that had their one patient retry on this host in this call
        rounds = 0
        while True:
            rounds += 1
            resting: list[str] = []
            refused = False
            for model in models:
                if model in BENCHED or model in failed:
                    continue
                free_at = RESTING.get((host_name, model), 0.0)
                if free_at > time.monotonic():
                    resting.append(model)
                    last_error = last_error or f"{model}: rate-limited for {free_at - time.monotonic():.0f} s more"
                    continue
                while True:  # at most 3 requests: one without a refused thinking level, one patient retry
                    body["generationConfig"] = _generation_config(model, max_tokens)
                    try:
                        response = requests.post(host.format(model=model), headers={"x-goog-api-key": settings.llm_api_key}, json=body, timeout=_time_left())
                    except requests.RequestException as exc:
                        STRIKES.pop((host_name, model), None)
                        last_error = f"{model}: {type(exc).__name__}"
                        LOG.info("Model call %s on %s failed: %s", model, host_name, type(exc).__name__)
                        if isinstance(exc, requests.Timeout):
                            BENCHED.add(model)
                        failed.add(model)
                        response = None
                        break
                    LOG.info("Model call %s on %s -> HTTP %s", model, host_name, response.status_code)
                    if response.status_code == 429 or response.status_code >= 500:
                        accepted = True  # the host took the key: a refusal after this is the model's alone
                    if (response.status_code == 400 and "thinkingConfig" in body["generationConfig"]
                            and "thinking" in response.text.lower()):
                        _NO_THINKING_LEVEL.add(model)  # this model takes no thinking level: ask again without one
                        continue
                    rest = None
                    if response.status_code == 429:
                        STRIKES[(host_name, model)] = STRIKES.get((host_name, model), 0) + 1
                        rest = _rest_seconds(response)
                    # The patient retry: an overloaded model, or a 429 whose limit ends within
                    # PATIENT_SECONDS, waited out in place once per host and call, and only with
                    # time for a request after the wait.
                    pause = PATIENT_SECONDS if rest is None else rest
                    if (model not in patient
                            and (response.status_code in (500, 502, 503, 504)
                                 or (rest is not None and rest <= PATIENT_SECONDS + REST_PAD_SECONDS
                                     and STRIKES[(host_name, model)] < MAX_STRIKES))
                            and pause + MIN_REQUEST_SECONDS <= _seconds_left()):
                        patient.add(model)
                        if rest is not None:
                            LOG.info("Model %s is rate-limited (%s): asking again in %.0f s", model, _quota_note(response), rest)
                        time.sleep(pause)  # overloaded, or briefly rate-limited
                        continue
                    break
                if response is None:
                    continue
                if response.status_code != 429:
                    # The visit ended in an overload, a refusal or an answer: its 429s in a row are
                    # over. (An overload before a 429 in the same visit doesn't end them.)
                    STRIKES.pop((host_name, model), None)
                if response.status_code == 429:
                    accepted = True
                    last_error = f"{model}: HTTP 429"
                    rest = _rest_seconds(response)
                    if rest is None:
                        BENCHED.add(model)  # a daily quota ran out, or a long wait: done for this run
                        LOG.info("Model %s is out of quota for now (%s): benched for this run", model, _quota_note(response))
                    elif (model in patient and _limit(response)[1] is None) or STRIKES[(host_name, model)] >= MAX_STRIKES:
                        BENCHED.add(model)  # still limited after its retries, with no word on when it frees
                        LOG.info("Model %s is still rate-limited after %d tries (%s): benched for this run", model,
                                 STRIKES[(host_name, model)], _quota_note(response))
                    else:
                        RESTING[(host_name, model)] = time.monotonic() + rest  # ask again after the rest
                        resting.append(model)
                        LOG.info("Model %s is rate-limited (%s): resting %.0f s", model, _quota_note(response), rest)
                    continue
                if response.status_code == 404 or response.status_code >= 500:
                    accepted = accepted or response.status_code >= 500
                    last_error = f"{model}: HTTP {response.status_code}"
                    failed.add(model)
                    if response.status_code == 404:
                        BENCHED.add(model)  # missing
                    continue
                if response.status_code >= 400:
                    note = _error_note(response)  # never the body: it can name the project or quote the key
                    last_error = f"{host_name} HTTP {response.status_code}" + (f" {note}" if note else "")
                    if accepted:  # the host takes the key: this model refused this request
                        failed.add(model)
                        continue
                    refused = True
                    break  # key not valid for this host: try the next host
                text, finish, usage = _reply_text(response)
                # Thinking counts against maxOutputTokens: a reply cut off at the limit loses its last items.
                LOG.info("Model reply %s: finish=%s, tokens: prompt %s, thinking %s, answer %s, reply %d chars", model,
                         finish, usage.get("promptTokenCount"), usage.get("thoughtsTokenCount"),
                         usage.get("candidatesTokenCount"), len(text))
                if text.strip():
                    LAST_MODEL[0] = f"{model} via {host_name}"
                    return text
                accepted = True
                failed.add(model)
                last_error = f"{model}: empty reply ({finish})"
            if refused or not resting or DEADLINE[0] is None:
                break  # without a deadline, one round per host: a quick yes or no on the key
            # No answer this round, and some models are resting. A rest that ended mid-round costs
            # nothing to retry, even after the last round; a rest still running is waited out only
            # with a round left after it, a wait left for this call, and budget for a request after it.
            soonest = min(RESTING[(host_name, model)] for model in resting)
            wait = max(0.0, soonest - time.monotonic())
            if wait > 0:
                if rounds >= MODEL_ROUNDS or waits_left <= 0 or wait + REST_MARGIN_SECONDS > _seconds_left():
                    LOG.info("Every model left is rate-limited for %.0f s or more: no wait (rounds, waits or budget used up)", wait)
                    break
                waits_left -= 1
                LOG.info("Every model left is rate-limited: waiting %.0f s", wait)
                time.sleep(wait)
            elif rounds > MODEL_ROUNDS:
                break
            for model in resting:  # every model whose rest ends by now is free again
                if RESTING.get((host_name, model), 0.0) <= soonest:
                    RESTING.pop((host_name, model), None)
        errors.append(last_error)
        if host_name == "generativelanguage.googleapis.com" and last_error.startswith("gemini") and "HTTP 4" not in last_error:
            # The key works on the Gemini API but models were busy; Vertex won't help.
            break
    if not any(errors):
        errors.append("no model left to ask in this run")  # every model benched, or none listed
    raise RuntimeError(f"Google model call failed ({'; '.join(error for error in errors if error)})")


def _chat(settings: Settings, messages: list[dict], max_tokens: int = 3000) -> str:
    key = settings.llm_api_key
    if key.startswith(("AQ.", "AIza")) or "googleapis.com" in settings.llm_base_url:
        return _vertex_express(settings, messages, max_tokens)
    response = requests.post(
        f"{settings.llm_base_url.rstrip('/')}/chat/completions",
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        json={"model": settings.llm_model, "messages": messages, "temperature": 0.8, "max_tokens": max_tokens},
        timeout=_time_left(),
    )
    if response.status_code >= 400:
        note = _error_note(response)  # never the body: it can quote part of the key
        raise RuntimeError(f"HTTP {response.status_code}" + (f" {note}" if note else ""))
    try:
        content = response.json()["choices"][0]["message"]["content"]
    except (ValueError, LookupError, TypeError) as exc:
        raise RuntimeError(f"unreadable reply ({type(exc).__name__})") from None
    if not isinstance(content, str):
        raise RuntimeError("unreadable reply (no text)")
    return content


def llm_check(settings: Settings) -> str:
    """One tiny request, to confirm the key works (prints no secrets). Within LLM_CHECK_SECONDS it
    gets growth's patient retries, rests and waits, so a brief rate limit doesn't read as a dead key."""

    DEADLINE[0] = time.monotonic() + LLM_CHECK_SECONDS
    BENCHED.clear()
    RESTING.clear()
    STRIKES.clear()
    try:
        reply = _chat(settings, [{"role": "user", "content": "Reply with exactly: ok"}], max_tokens=64)
    finally:
        DEADLINE[0] = None
        BENCHED.clear()
        RESTING.clear()
        STRIKES.clear()
    return f"{reply.strip()[:40]} (model: {LAST_MODEL[0] or settings.llm_model})"


def _as_number(value) -> float:
    """A grade from whatever shape the grader used: 8, "8/10", {"grade": 8}, {"specific": 8, ...}."""

    if isinstance(value, bool):
        return 0.0
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, dict):
        for key in ("grade", "score", "overall", "total", "rating", "final"):
            for name, inner in value.items():
                if name.lower() == key:
                    return _as_number(inner)
        numbers = [float(v) for v in value.values() if isinstance(v, (int, float)) and not isinstance(v, bool) and 0 <= v <= 10]
        return sum(numbers) / len(numbers) if numbers else 0.0
    if isinstance(value, list):
        numbers = [_as_number(v) for v in value]
        return sum(numbers) / len(numbers) if numbers else 0.0
    match = re.search(r"\d+(\.\d+)?", str(value))
    return float(match.group(0)) if match else 0.0


def _json_block(text: str):
    match = re.search(r"[\[{].*[\]}]", text or "", re.S)
    if not match:
        return None
    try:
        return json.loads(match.group(0))
    except json.JSONDecodeError:
        return None


def _ensure_table(db: Database) -> None:
    with db.connect() as conn:
        conn.execute(
            """CREATE TABLE IF NOT EXISTS generated_items (
                   id INTEGER PRIMARY KEY AUTOINCREMENT,
                   kind TEXT NOT NULL,
                   payload_json TEXT NOT NULL,
                   score REAL,
                   created_at TEXT NOT NULL,
                   active INTEGER NOT NULL DEFAULT 1
               )"""
        )


def generated_items(db: Database, kind: str, *, include_inactive: bool = False) -> list[tuple[str, dict]]:
    """[(key, item)] for active generated items, oldest first. The key is what the item's hook
    id ends with: 'g12' (the row id) for tips, the item's own 'g-...' id for content libraries."""

    _ensure_table(db)
    active = "" if include_inactive else " AND active = 1"
    with db.connect() as conn:
        rows = conn.execute(f"SELECT id, payload_json FROM generated_items WHERE kind = ?{active} ORDER BY id", (kind,)).fetchall()
    if kind not in CONTENT_KINDS:
        return [(f"g{row[0]}", json.loads(row[1])) for row in rows]
    found = []
    for row in rows:
        try:
            item = json.loads(row[1])
        except (TypeError, ValueError):
            continue
        if isinstance(item, dict) and content_library.is_generated(item.get("id")):
            found.append((item["id"], item))
    return found


def grow_libraries(
    db: Database,
    settings: Settings,
    per_kind: int = 6,
    every_days: int = 7,
    content_kinds_per_run: int = CONTENT_KINDS_PER_RUN,
    budget_seconds: float | None = None,
) -> dict:
    # budget_seconds: what the calling run can spare (its own time limit); never more
    # than GROWTH_BUDGET_SECONDS.
    budget = GROWTH_BUDGET_SECONDS if budget_seconds is None else min(GROWTH_BUDGET_SECONDS, max(0.0, budget_seconds))
    DEADLINE[0] = time.monotonic() + budget
    BENCHED.clear()
    RESTING.clear()
    STRIKES.clear()
    try:
        return _grow(db, settings, per_kind, every_days, content_kinds_per_run)
    finally:
        DEADLINE[0] = None
        BENCHED.clear()
        RESTING.clear()
        STRIKES.clear()


def _grow(
    db: Database, settings: Settings, per_kind: int, every_days: int, content_kinds_per_run: int = CONTENT_KINDS_PER_RUN
) -> dict:
    stats = {"generated": 0, "kept": 0, "rejected": []}
    if not (settings.llm_api_key and settings.llm_base_url):
        stats["skipped"] = "no LLM_API_KEY configured"
        return stats
    _ensure_table(db)
    cutoff = (datetime.now(timezone.utc) - timedelta(days=every_days)).isoformat()
    with db.connect() as conn:
        fresh = {row[0] for row in conn.execute("SELECT DISTINCT kind FROM generated_items WHERE created_at > ?", (cutoff,))}
    due = [kind for kind in ("redline", "chat") if kind not in fresh]
    due_content = [kind for kind in CONTENT_KINDS if kind not in fresh]
    if not due and not due_content:
        stats["skipped"] = "grew recently"
        return stats
    try:
        from app.publishing.trends import top_outperformers

        trending = _trend_topics(top_outperformers(db, limit=12, days=30))
    except Exception:
        trending = []
    rng = random.Random(datetime.now(timezone.utc).strftime("%Y-%W"))
    for kind, library in (("redline", REDLINES), ("chat", CHATS)):
        if kind not in due:
            continue
        existing = [item["hook"] for item in library] + [item["hook"] for _key, item in generated_items(db, kind)]
        examples = rng.sample(library, min(6, len(library)))
        try:
            drafts = _draft(settings, kind, examples, trending, existing, per_kind + 6)
        except Exception as exc:
            stats["rejected"].append(f"{kind}: call failed {str(exc)[:120]}")
            continue
        candidates = _passing(kind, drafts, existing, stats)
        if not candidates:
            continue
        try:
            graded = _grade(settings, kind, examples, candidates)
        except Exception as exc:
            stats["rejected"].append(f"{kind}: grading failed {str(exc)[:120]}")
            continue
        stats.setdefault("grades", {})[kind] = [grade for grade, _fix in graded]
        stats.setdefault("notes", []).extend(
            f"{kind} {grade:.0f}: {item['hook']} | {item.get('good') or item.get('strong')} | fix: {fix}"
            for item, (grade, fix) in zip(candidates, graded)
        )
        kept = [(item, grade) for item, (grade, _fix) in zip(candidates, graded) if grade >= 8]
        # One rewrite pass for the near misses, using the editor's own notes.
        near = [(item, fix) for item, (grade, fix) in zip(candidates, graded) if 6 <= grade < 8 and fix]
        if near:
            try:
                revised = _passing(kind, _revise(settings, kind, near), existing + [i["hook"] for i, _g in kept], stats)
                if revised:
                    regraded = _grade(settings, kind, examples, revised)
                    stats["grades"][kind + "_revised"] = [grade for grade, _fix in regraded]
                    kept += [(item, grade) for item, (grade, _fix) in zip(revised, regraded) if grade >= 8]
            except Exception as exc:
                stats["rejected"].append(f"{kind}: revise failed {str(exc)[:120]}")
        kept = sorted(kept, key=lambda pair: -pair[1])[:per_kind]
        now = datetime.now(timezone.utc).isoformat()
        with db.connect() as conn:
            for item, grade in kept:
                conn.execute(
                    "INSERT INTO generated_items(kind, payload_json, score, created_at) VALUES (?, ?, ?, ?)",
                    (kind, json.dumps(item), grade, now),
                )
        stats["kept"] += len(kept)
    if due_content:
        try:
            _grow_content(db, settings, due_content, per_kind, every_days, content_kinds_per_run, trending, rng, stats)
        except Exception as exc:  # the tips above are already saved; report and carry on
            stats["rejected"].append(f"content libraries: {type(exc).__name__}: {str(exc)[:120]}")
    return stats


QUALITY_NOTES = {
    "redline": (
        "What makes the examples good: the weak bullet is one real students actually write; the strong "
        "bullet names a specific project, the tool, and a believable number; the hook calls out one "
        "specific mistake in plain words. Pick sharper, less obvious angles than 'quantify your impact'."
    ),
    "chat": (
        "What makes the examples good: the question is a real moment (recruiter call, technical round, "
        "offer call, career fair); the good answer is something a student can say word for word, with "
        "one concrete detail; the hook names the exact moment ('When they ask X, say this'). Skip "
        "generic advice like 'be confident' or 'research the company'."
    ),
}


def _trend_topics(rows: list[dict]) -> list[str]:
    """Topic tags of the niche's outperforming posts, most common first. Only our own tags
    go into a prompt: another account's caption never does."""

    counts: dict[str, int] = {}
    for row in rows:
        for topic in str(row.get("topics") or "").split(","):
            if topic.strip():
                counts[topic.strip()] = counts.get(topic.strip(), 0) + 1
    return [f"{topic} ({n} posts)" for topic, n in sorted(counts.items(), key=lambda item: (-item[1], item[0]))]


def _draft(settings: Settings, kind: str, examples: list[dict], trending: list[str], existing: list[str], count: int) -> list:
    prompt = "\n".join(
        [
            f"Write {count} NEW items. {FORMAT_HELP[kind]}",
            "",
            "Examples of the quality bar (do not reuse):",
            json.dumps(examples, indent=1),
            "",
            QUALITY_NOTES[kind],
            "",
            "Topics getting unusual engagement in this niche right now (for topic ideas only):",
            *[f"- {caption}" for caption in trending],
            "",
            "Hooks already used (do not repeat or reword):",
            *[f"- {hook}" for hook in existing[:60]],
            "",
            "Plain text only: no markdown, no brackets, no placeholders. Reply with a JSON array of objects only.",
        ]
    )
    drafts = _json_block(_chat(settings, [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}]))
    return drafts if isinstance(drafts, list) else []


def _passing(kind: str, drafts: list, existing: list[str], stats: dict) -> list[dict]:
    candidates: list[dict] = []
    for draft in drafts:
        if not isinstance(draft, dict):
            continue
        fields = FIELDS[kind]
        item = {key: re.sub(r"\s+", " ", str(draft.get(key, ""))).strip() for key in fields}
        reason = check(kind, item, existing + [c["hook"] for c in candidates])
        stats["generated"] += 1
        if reason:
            stats["rejected"].append(f"{kind}: {reason} | {json.dumps(item)[:220]}")
            continue
        candidates.append(item)
    return candidates


def _grade(settings: Settings, kind: str, examples: list[dict], candidates: list[dict]) -> list[tuple[float, str]]:
    raw = _chat(
        settings,
        [
            {"role": "system", "content": GRADER + GRADER_NOTES.get(kind, "")},
            {
                "role": "user",
                "content": "Calibration, already graded:\n"
                + json.dumps([{**examples[0], "grade": 8}, {**examples[1], "grade": 8}, {**WEAK_EXAMPLE[kind], "grade": 4}], indent=1)
                + "\n\nNow grade these. Reply with a JSON array only, one object per item, same order: "
                '{"grade": <1-10>, "fix": "<the single change that would make it an 8 or better>"}\n'
                + json.dumps(candidates, indent=1),
            },
        ],
        max_tokens=1500,
    )
    parsed = _json_block(raw)
    if isinstance(parsed, dict):
        parsed = next((v for v in parsed.values() if isinstance(v, list)), None)
    if not isinstance(parsed, list) or len(parsed) != len(candidates):
        raise RuntimeError(f"unexpected grader reply: {re.sub(chr(10), ' ', str(raw))[:160]}")
    out = []
    for entry in parsed:
        fix = str(entry.get("fix", "")).strip() if isinstance(entry, dict) else ""
        out.append((_as_number(entry), fix))
    return out


def _revise(settings: Settings, kind: str, near: list[tuple[dict, str]]) -> list:
    prompt = "\n".join(
        [
            f"Rewrite each item, applying its editor note. Keep the same fields. {FORMAT_HELP[kind]}",
            QUALITY_NOTES[kind],
            "",
            json.dumps([{"item": item, "editor_note": fix} for item, fix in near], indent=1),
            "",
            "Plain text only. Reply with a JSON array of the rewritten items only, same order.",
        ]
    )
    revised = _json_block(_chat(settings, [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}]))
    return revised if isinstance(revised, list) else []


# ---------------------------------------------------------------- content libraries

def _hard_rules(kind: str) -> str:
    """The rules a program enforces, said once and plainly (the figure rule follows the same
    per-field exemptions as _rule_errors: resume bullets may carry a metric, code may print 50%)."""

    def where(ok: frozenset) -> str:
        return "in any field" if not ok else "outside " + ", ".join(f'"{name}"' for name in sorted(ok))

    code = _CODE_FIELDS.get(kind, frozenset())
    pay_ok, percent_ok = code | _FIGURES_OK.get(kind, frozenset()), code | _PERCENT_OK.get(kind, frozenset())
    if code == pay_ok == percent_ok:
        figures = f'Never write %, "percent", "percentage", $, a pay rate or a year {where(code)}, even in a question.'
    else:
        figures = (
            f'Never write a year {where(code)}, $ or a pay rate {where(pay_ok)}, or %, "percent" or "percentage" '
            f"{where(percent_ok)}."
        )
    return (
        "Hard limits, checked by a program: an item that breaks one is thrown away, so count characters, words "
        "and syllables before you reply. Use exactly the fields above, no other keys (inside objects too), and "
        f'give every listed field, "audio_mood" included. {figures} No company, brand, product or app names '
        "anywhere, phone screens included. Not even mild swears: no hell, damn, crap, af, badass or pissed. "
        '"Send this" only in send_line, and never "comment below" or "in the comments".'
    )


CONTENT_DRAFTS_EXTRA = 2  # drafts asked per run: per_kind + this (long items: fewer, better drafts)
MAX_REPAIRS = 8  # drafts a check threw out that go back once, in the rewrite pass, with the check's words
# They join the rewrite pass only with this much of the budget left after the first grades: the
# rewrite and its regrade both have to fit.
REPAIR_MIN_SECONDS = 90
CONTENT_TOKENS = 6000
AVOID_LINES = 120  # how many used hooks and headlines the draft prompt lists
ATTEMPT_METRIC = "library_growth:"  # daily_metrics name prefix: items kept per content library per try
# How close counts as a repeat: shared content words for text, shared token pairs for code
# (names, numbers and strings blanked, so a copy with new names or values still counts).
TEXT_REPEAT = 0.6
CODE_REPEAT = 0.85

CONTENT_SYSTEM = """You write short scripts for @careerstacked, a faceless Instagram Reels account for CS
students and new grads: internships, new-grad jobs, resumes, interviews, OAs, LeetCode and rejections.
The viewer is 19 to 23, scrolling fast, and swipes away from anything vague, preachy or cringe. Every
item is one specific, true-to-life moment or move, written for the ear: short sentences, contractions.
Rules:
- Never name real companies, schools, products, apps or people. Phone screens are generic.
- No statistics, pay figures, percentages, dates or years, and no facts that would need a source.
- No search tricks or links. No legal, visa, tax or medical advice.
- Punch at situations, never at people or groups. Nothing sexual, no slurs, nothing stronger than "dang".
- Skits are clearly hypothetical. Opinions are framed as opinions.
- No emoji, no hashtags, no markdown.
- One engagement mechanic per item: a poll or a comment prompt that asks a real question.
- One send line that names a specific person. Never ask for likes, follows, tags, a part 2, a DM,
  a link, or "comment YES"."""

def _max_hook_syllables(breaks: int) -> int:
    """The most syllables check_hook() lets a hook with this many sentence breaks have: it allows
    HOOK_MAX_SECONDS at SYLLABLES_PER_SECOND, plus BEAT_SECONDS per break."""

    rate, beat, limit = content_lint.SYLLABLES_PER_SECOND, content_lint.BEAT_SECONDS, content_lint.HOOK_MAX_SECONDS
    return max((count for count in range(64) if count / rate + beat * breaks <= limit), default=0)


_HOOK_SYLLABLES = _max_hook_syllables(0)
# Said the way content_lint counts (spoken_syllables, sentence_breaks), with its own numbers.
_SYLLABLES = (
    f"{_HOOK_SYLLABLES} syllables ({_max_hook_syllables(2)} with two or three sentence breaks: a period, colon, "
    "semicolon, question mark, exclamation mark or ellipsis before more words is a break, and so is a spaced dash, "
    f'so "POV: X. Y." has two; numbers are said as words, "42" is {content_lint.spoken_syllables("42")} syllables '
    f'and "47" is {content_lint.spoken_syllables("47")}; acronyms letter by letter, "OA" is '
    f'{content_lint.spoken_syllables("OA")})'
)
_HOOK = (
    f"at most {content_lint.HOOK_MAX_WORDS} words, {content_lint.HOOK_MAX_CHARS} characters and {_SYLLABLES}, "
    'with at least one tension device: a number with a unit ("Ninety '
    'minutes", "Day 12"), a contrast word (vs, but, than, instead, except, unless) or an opposite pair '
    '(before/after, right/wrong), a sentence opening with Guess, Spot, Find, Rate, Name, Which or Pick, a sentence '
    'opening with Stop, Never, Don\'t or Quit, an identity call ("POV", "If you\'re", "CS majors", "new grads", '
    '"juniors") or a negation (not, no, nobody, nothing, never, zero, or any n\'t word)'
)
_SPOKEN = f"at most {content_lint.HOOK_MAX_WORDS} words, {content_lint.HOOK_MAX_CHARS} characters and {_SYLLABLES}"
_OPENERS = 'Never start a hook or first frame with "Apply to", "Make your", "Tip:", "Here are", "When they ask" or a date.'
_FRAME = (
    '"first_frame_text": the words on frame 0, at most 40 characters, that split at a space into two lines of '
    'at most 20 characters each, spaces counted ("POV: the OA timer" + "just started")'
)
_PAYOFF = '"payoff": {"title": at most 40 characters, "lines": 1-4 lines of at most 40 characters}, the takeaway card'
_ENGAGEMENT = (
    '"engagement": exactly one of {"type": "poll", "question": a real question of at most 60 characters ending in '
    '"?", "options": 2-4 different answers of 1-25 characters} or {"type": "comment_prompt", "prompt": a question '
    "of at most 80 characters that people can answer from their own experience}"
)
_SEND = (
    '"send_line": starts "Send this to" and names one specific person by what they are going through, at most 14 '
    'words and 70 characters, with at least 4 words after "Send this to" and never "who\'s still looking" or "who '
    'needs this" ("Send this to the friend refreshing their inbox.")'
)
_MOOD = '"audio_mood": one of hype, upbeat, chill, tense, emotional, neutral'

FORMAT_HELP.update(
    {
        "pov_memes": (
            "POV skits voiced by a narrator and a cartoon mascot, 7-14 seconds. Fields: "
            '"topic": one of oa, ghosting, rejection, leetcode, fomo, imposter, career_fair, recruiter_call, '
            "group_project, first_week, return_offer, networking, linkedin, behavioral, cover_letter, gpa, "
            f'layoffs_ai, offer_decision, relocation, other; {_FRAME}, starting with "POV:"; '
            '"phone_ui": the generic phone screen that sets off the moment, {"type": "chat", "email", "notes" or '
            '"notification", "title": at most 40 characters, "body": at most 60 characters}; "lines": 1-4 lines, '
            'each {"speaker": "narrator", "mascot", "friend" or "recruiter", "text": the spoken line, "expression": '
            'neutral, shocked, smug, crying, sweating, side_eye, happy or thinking, "screen": on-screen text of at '
            f'most 40 characters, or ""}}; the first line is the spoken hook, {_HOOK}; the other lines have at most '
            f"14 words; {_PAYOFF}; {_ENGAGEMENT}; {_SEND}; {_MOOD}. {_OPENERS}"
        ),
        "code_puzzles": (
            '"What does this print?" Python puzzles, 10-16 seconds. The question and options are the poll, so there '
            'is no "engagement" field. Fields: "language": "python"; "concept": one of aliasing, mutable_default, '
            "float, integer_division, scope, closures, late_binding, truthiness, identity_vs_equality, "
            "string_methods, slicing, sorting, dict_order, set_ops, generators, unpacking, short_circuit, "
            'exceptions, bitwise, other; "code": at most 6 lines of at most 34 characters (\\n between lines), '
            "Python 3.11 standard library only, no input, files, network, randomness or time, printing exactly one "
            "short, non-empty line and never raising an error (an error may only be a wrong option); "
            f'"question": the spoken question, {_SPOKEN}, ending in "?" ("What does this print?"); "options": '
            "2-4 different candidate outputs of 1-25 characters, written exactly as they appear on screen, with no "
            'quotes around strings (print("hi") shows hi); '
            '"answer_index": the index of the real output (it is checked by running the code); "explain": why, at '
            f'most 90 characters and 14 words; "difficulty": easy, medium or hard; {_SEND}; {_MOOD}.'
        ),
        "hot_takes": (
            f"Hot takes: one opinion in 2-4 spoken lines, 12-20 seconds. Fields: {_FRAME}; "
            f'"lines": 2-4 lines, each {{"text", "role"}}; the first has role "hook" and is {_HOOK}; later lines '
            'have role "context", "pre_reveal", "reveal" or "close" and at most 14 words each; '
            f"{_PAYOFF}; {_ENGAGEMENT} (a poll works best, with positions people really hold); {_SEND}; "
            f'"opinion": true; {_MOOD}. {_OPENERS}'
        ),
        "resume_spot": (
            "\"Spot the line that's wasting space\": an example resume, 12-18 seconds. Fields: "
            '"role_context": which resume, at most 40 characters, with the word "example" ("SWE intern resume '
            '(example)"); "bullets": 3-4 different resume bullets of at most 60 characters: exactly one is weak, '
            'the others strong and specific (numbers in bullets are example figures); "weak_index": the index of '
            'the weak bullet; "why_weak": why it wastes space, at most 90 characters and 14 words; "rewrite": the '
            "weak bullet rewritten with a concrete result and a number, at most 70 characters; "
            '"engagement": {"type": "poll", "question": at most 60 characters ending in "?", "options": one per '
            f'bullet, in order: "Line 1", "Line 2", ...}}; {_SEND}; {_MOOD}.'
        ),
        "answer_abc": (
            '"Which answer gets the offer?": an interviewer asks, a candidate answers A, B and C, 14-22 seconds. '
            f"Fields: \"question\": the interviewer's question, {_SPOKEN}; \"answers\": "
            '{"A": ..., "B": ..., "C": ...}, three different first-person answers of at most 90 characters and 14 '
            'words each, exactly one clearly best; "best": "A", "B" or "C"; "why": why the best one wins, at most '
            '90 characters and 14 words; "traps": a 1-3 word label for each of the two other answers, e.g. '
            '{"A": "arrogant", "B": "generic"}; "engagement": {"type": "poll", "question": at most 60 characters '
            f'ending in "?", "options": ["A", "B", "C"]}}; {_SEND}; {_MOOD}.'
        ),
        "playbooks": (
            "Playbooks: exactly what to do in one specific moment, 15-25 seconds. Fields: "
            f'"situation": a short lowercase slug for the moment ("ghosted", "offer_deadline"); {_FRAME}; '
            f'"hook": the spoken hook, {_HOOK}; "steps": 2-4 concrete steps of at most 40 characters; '
            '"template": the exact message to send, at most 150 characters, with blanks like [name] and [role]; '
            f"{_ENGAGEMENT}; {_SEND}; {_MOOD}. {_OPENERS}"
        ),
    }
)

QUALITY_NOTES.update(
    {
        "pov_memes": (
            "What makes the examples good: one exact, painfully familiar moment (the OA timer starting, an unknown "
            "number calling mid-lecture, a rejection email at 2 am, the first standup) instead of a general mood. "
            "The phone screen shows the trigger, the mascot reacts the way a real student would, and the first "
            "line lands the situation in under two seconds. The payoff card turns the joke into one move the viewer "
            "can use today. Funny or painfully true beats wise: no lecturing, no 'stay positive'. Use different "
            "moments and screens from the examples."
        ),
        "code_puzzles": (
            "What makes the examples good: one Python behaviour students use every week (lists, dicts, strings, "
            "slicing, sorting, scope, default arguments, generators, integer and float math, unpacking, "
            "short-circuiting) that most people get wrong at first glance, and wrong options that are the mistakes "
            "people really make. The code is tiny and readable on a phone. Never rely on CPython details (small-int "
            "or string caching, id(), object addresses), randomness, time, input or files, and never print a set "
            "of strings: its order changes from run to run. Vary the concepts."
        ),
        "hot_takes": (
            "What makes the examples good: a clear position a CS student would argue about (LeetCode, GPA, side "
            "projects, how many applications, networking, cover letters, return offers, prestige) backed by one "
            "concrete reason from experience, and a payoff card that turns the take into a decision. It sounds "
            "like an opinion ('My take'), never like a statistic or a fact about the job market. Contrarian but "
            "fair: never rage bait, never mocking a group of people."
        ),
        "resume_spot": (
            "What makes the examples good: the bullets read like one real resume for one specific role (SWE, ML, "
            "data, frontend, backend, mobile, infra, research). The weak line is one students really write (vague, "
            "a duty instead of a result, a buzzword, a tutorial project, a metric that means nothing) and the "
            "strong lines show what good looks like. The rewrite keeps the same project and adds a concrete, "
            "believable result with a number. Vary which line is weak."
        ),
        "answer_abc": (
            "What makes the examples good: a question students really get (recruiter screen, behavioral, technical "
            "round, offer call, career fair) and three answers that all sound like real students. The best one is "
            "specific and short; the two traps are common mistakes (rambling, generic, arrogant, negative, "
            "over-sharing, dodging), each labeled in 1-3 words. The why line gives a rule the viewer can reuse. "
            "Vary which letter is best."
        ),
        "playbooks": (
            "What makes the examples good: one specific moment with stakes (ghosted after a final round, an "
            "exploding offer, an OA link about to expire, a recruiter asking for a number, a first-week mistake, a "
            "manager who goes quiet), steps that are concrete actions with timing, and a message template the "
            "viewer can copy as is, with [name]-style blanks. Everyday career etiquette only: nothing legal, visa, "
            "tax or financial."
        ),
    }
)

# Calibration for the grader: a typical weak draft of each library, graded 4.
WEAK_EXAMPLE.update(
    {
        "pov_memes": {
            "topic": "other",
            "first_frame_text": "POV: you're job hunting",
            "phone_ui": {"type": "notes", "title": "To do", "body": "Apply to jobs"},
            "lines": [
                {"speaker": "narrator", "text": "Job hunting is so hard.", "expression": "sweating", "screen": ""},
                {"speaker": "mascot", "text": "Stay positive and keep going!", "expression": "happy", "screen": ""},
            ],
            "payoff": {"title": "Remember:", "lines": ["Stay positive", "Keep applying"]},
            "engagement": {"type": "comment_prompt", "prompt": "How is your job hunt going?"},
            "send_line": "Send this to a friend who is job hunting.",
            "audio_mood": "upbeat",
        },
        "code_puzzles": {
            "language": "python",
            "concept": "other",
            "code": "x = 2 + 3\nprint(x)",
            "question": "What does this print?",
            "options": ["5", "6"],
            "answer_index": 0,
            "explain": "2 plus 3 is 5.",
            "difficulty": "easy",
            "send_line": "Send this to a friend who codes.",
        },
        "hot_takes": {
            "first_frame_text": "Networking matters.",
            "lines": [
                {"text": "Networking really matters.", "role": "hook"},
                {"text": "So you should network more.", "role": "reveal"},
            ],
            "payoff": {"title": "Network", "lines": ["Talk to people"]},
            "engagement": {"type": "poll", "question": "Agree?", "options": ["Yes", "No"]},
            "send_line": "Send this to a friend who needs a job.",
            "opinion": True,
        },
        "resume_spot": {
            "role_context": "Resume (example)",
            "bullets": ["Worked on several projects", "Did coding tasks", "Helped the team with things"],
            "weak_index": 0,
            "why_weak": "It is vague.",
            "rewrite": "Worked on 3 projects",
            "engagement": {"type": "poll", "question": "Which line is weak?", "options": ["Line 1", "Line 2", "Line 3"]},
            "send_line": "Send this to a friend with a resume.",
        },
        "answer_abc": {
            "question": "What's your biggest weakness?",
            "answers": {
                "A": "I'm a perfectionist.",
                "B": "I work too hard.",
                "C": "I sometimes take on too much, but I'm learning to prioritize.",
            },
            "best": "C",
            "why": "It shows self-awareness.",
            "traps": {"A": "cliche", "B": "cliche"},
            "engagement": {"type": "poll", "question": "Which is best?", "options": ["A", "B", "C"]},
            "send_line": "Send this to a friend with an interview.",
        },
        "playbooks": {
            "situation": "job_search",
            "first_frame_text": "Job search tips",
            "hook": "Job searching is tough.",
            "steps": ["Stay positive", "Keep applying", "Network more"],
            "template": "Hi, I am interested in the job. Please consider me.",
            "engagement": {"type": "poll", "question": "Are you job searching?", "options": ["Yes", "No"]},
            "send_line": "Send this to a friend who is job searching.",
        },
    }
)

_GRADE_CONTENT = (
    "\nThese are short reel scripts. Grade each the way a 19-year-old CS student scrolling at 11 pm would: does "
    "the first line stop you, does it ring true, would you send it to a friend? A made-up fact or statistic, a "
    "legal, visa, tax or medical claim, a real company, or a joke at a group of people's expense is 3 or below."
)
# Added to GRADER for the content libraries (the tips keep the grader exactly as it was).
GRADER_NOTES = {
    "pov_memes": _GRADE_CONTENT + "\nA skit about a vague mood ('job hunting is hard') or a payoff card of "
    "platitudes ('stay positive') is 5 or below: it must be one specific moment, funny or painfully true.",
    "code_puzzles": _GRADE_CONTENT + "\nThe marked answer was checked by running the code. Grade the trick: would "
    "many students get it wrong and argue about it? Trivial arithmetic, or trivia about a rarely used function, "
    "is 5 or below. Wrong options must be the mistakes people really make.",
    "hot_takes": _GRADE_CONTENT + "\nA take nobody would disagree with is 5 or below. Rage bait, or an opinion "
    "dressed up as a fact about the market, is 3 or below.",
    "resume_spot": _GRADE_CONTENT + "\nThe weak line must be one students really write and the others clearly "
    "stronger; a rewrite with an unbelievable number is 5 or below.",
    "answer_abc": _GRADE_CONTENT + "\nAll three answers must sound like real students; a best answer that only "
    "wins because the other two are cartoons is 6 or below.",
    "playbooks": _GRADE_CONTENT + "\nSteps must be concrete actions a student can take today and the template "
    "sendable as is; generic advice ('stay professional', 'be patient') is 5 or below.",
}

# Rules for model-written content on top of content_lint. A model can't vouch for a source,
# so nothing that would need one, and nothing that dates in a year of posting.
_PAY = re.compile(r"[$£€]\s?\d|\b\d[\d,.]*\s*(?:/\s?(?:hr|hour|yr|year)\b|(?:an|a|per)\s+(?:hour|year)\b)", re.I)
_PERCENT = re.compile(r"%|\bpercent(?:age)?s?\b", re.I)
_YEAR = re.compile(r"\b(?:19|20)\d\d\b")
_SEARCH_TRICK = re.compile(r"\b(?:site|intitle|allintitle|inurl|allinurl|intext|filetype|before|after|related):\S", re.I)
_MARKDOWN = re.compile(r"\*\*|`|\]\(|^#{1,6}\s", re.M)
_PROMISED = re.compile(
    r"\bguarantee\w*|\byou(?:'ll| will) (?:get|land) (?:hired|the job|the offer|an? (?:job|offer|interview))\b|"
    r"\b(?:studies|research) (?:show|shows|prove|proves)\b",
    re.I,
)
_SENSITIVE = re.compile(
    r"(?i:\b(?:visas?|h-?1bs?|green cards?|immigration|sponsorship|lawyers?|attorneys?|lawsuits?|sue|legal advice|"
    r"tax(?:es)?|irs|therap(?:y|ist|ists)|medications?|diagnos\w*|depression)\b)|\b(?:OPT|CPT)\b"
)
_ANY_COMPANY = re.compile(r"\b(?:google|meta|amazon|apple|microsoft|netflix|openai|nvidia|stripe|facebook|tesla)\b", re.I)
# Where a rule doesn't apply: a puzzle's code, outputs and explanation are about code ("%" is
# modulo, "**" is a power), resume bullets hold example figures, and so may a candidate's answer.
_CODE_FIELDS = {"code_puzzles": frozenset({"code", "options", "explain"})}
_FIGURES_OK = {"resume_spot": frozenset({"bullets", "rewrite"})}
_PERCENT_OK = {"resume_spot": frozenset({"bullets", "rewrite"}), "answer_abc": frozenset({"answers"})}


def _texts(value: object, path: str = ""):
    """Every text value in an item, with its path ("lines[1].text")."""

    if isinstance(value, str):
        yield path, value
    elif isinstance(value, dict):
        for key, child in value.items():
            yield from _texts(child, f"{path}.{key}" if path else str(key))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from _texts(child, f"{path}[{index}]")


def _rule_errors(kind: str, item: dict) -> list[str]:
    errors = []
    if not content_library.is_generated(item.get("id")):
        errors.append(f"id: generated ids start with {content_lint.GENERATED_PREFIX!r}")
    for key in ("source", "verification", "retired"):
        if key in item:
            errors.append(f"{key}: generated items have no {key} (a model can't vouch for one)")
    for path, text in _texts(item):
        name = re.match(r"[^.\[]*", path).group()
        if name == "id":
            continue
        rules = [(_SEARCH_TRICK, "search tricks are checked by hand (hacks_v2 only)")]
        if kind not in content_lint.NO_COMPANY_KINDS:  # content_lint already checks the others
            rules.append((content_lint.COMPANY, "names a real company"))
        if name not in _CODE_FIELDS.get(kind, ()):
            rules += [
                (_ANY_COMPANY, "names a real company"),
                (_SENSITIVE, "legal, visa, tax and medical topics stay hand-written"),
                (_PROMISED, "promises an outcome or cites studies"),
                (_YEAR, "names a year; keep it evergreen"),
                (_MARKDOWN, "markdown"),
            ]
            if name not in _FIGURES_OK.get(kind, ()):
                rules.append((_PAY, "a pay or money figure (only example resume bullets have one)"))
            if name not in _PERCENT_OK.get(kind, ()):
                rules.append((_PERCENT, "a percentage reads as a statistic"))
        for pattern, problem in rules:
            found = pattern.search(text)
            if found:
                errors.append(f"{path}: {problem} ({found.group()!r})")
    return list(dict.fromkeys(errors))


def check_generated(kind: str, item: object) -> list[str]:
    """Why a generated content item can't be used ([] when it can): content_lint's checks (a code
    puzzle runs and must print the marked answer), then the extra rules for model-written text."""

    if kind not in CONTENT_KINDS:
        raise ValueError(f"{kind!r} is never generated" if kind in content_lint.KINDS else f"unknown library {kind!r}")
    errors = content_lint.lint_item(kind, item)
    if isinstance(item, dict):
        errors += _rule_errors(kind, item)
    return errors


def generated_id(kind: str, item: dict) -> str:
    """A stable id for a generated item: "g-" and the start of a hash of its library and content."""

    body = json.dumps({key: value for key, value in item.items() if key != "id"}, sort_keys=True, ensure_ascii=False)
    return content_lint.GENERATED_PREFIX + hashlib.sha256(f"{kind}\n{body}".encode("utf-8")).hexdigest()[:10]


def _tidy(value, *, code: bool = False):
    """Trim what a model adds by accident: runs of spaces, stray newlines (code keeps its lines)."""

    if isinstance(value, str):
        if code:
            return "\n".join(line.rstrip() for line in value.replace("\r\n", "\n").split("\n")).strip("\n")
        return re.sub(r"\s+", " ", value).strip()
    if isinstance(value, list):
        return [_tidy(child) for child in value]
    if isinstance(value, dict):
        return {str(key): _tidy(child) for key, child in value.items()}
    return value


DEFAULT_MOOD = "upbeat"


def _clean_draft(kind: str, draft: dict) -> dict:
    """The library's fields from a draft, tidied, under a fresh id. Anything else the model added
    (an id, a source, "retired") is dropped."""

    item = {
        key: _tidy(draft[key], code=kind == "code_puzzles" and key == "code")
        for key in content_lint.FIELDS[kind]
        if key not in ("id", "audio_mood") and key in draft
    }
    mood = draft.get("audio_mood")
    mood = _tidy(mood).lower() if isinstance(mood, str) else ""
    if mood in content_lint.AUDIO_MOODS:
        item["audio_mood"] = mood
    elif kind == "pov_memes":  # required there: the mood segments/pov.py plays when an item has none
        item["audio_mood"] = DEFAULT_MOOD
    return {"id": generated_id(kind, item), **item}


def _shown(item: dict) -> dict:
    """An item as the model sees it: no id, and no source or verification to imitate."""

    return {key: value for key, value in item.items() if key not in ("id", "source", "verification", "retired")}


def _headline(kind: str, item: dict) -> str:
    text = item.get(content_lint.HEADLINE[kind])
    return re.sub(r"\s*\n\s*", " | ", text)[:100] if isinstance(text, str) else ""


_STOPWORDS = frozenset(
    "a an the of to in on at for and or but is are was were be been it its it's this that these those your you "
    "you're my i i'm me we our they their with from as by so just pov".split()
)
_BUILTINS = frozenset(dir(builtins))


def _code_tokens(code: str) -> list[str]:
    """Code as tokens, with names, numbers and strings blanked (keywords, builtins and attribute
    names stay), so the same trick with other names or values reads the same."""

    tokens: list[str] = []
    previous = ""
    try:
        for token in tokenize.generate_tokens(io.StringIO(code).readline):
            if not token.string.strip() or token.type == tokenize.COMMENT:
                continue
            text = token.string
            if token.type == tokenize.NAME and not keyword.iskeyword(text) and text not in _BUILTINS and previous != ".":
                text = "v"
            elif token.type == tokenize.NUMBER:
                text = "n"
            elif token.type == tokenize.STRING:
                text = "s"
            tokens.append(text)
            previous = token.string
    except (tokenize.TokenError, SyntaxError):
        tokens = re.findall(r"\w+|[^\w\s]", code)
    return tokens


def _shape(kind: str, text: str) -> frozenset:
    if kind == "code_puzzles":
        tokens = _code_tokens(text)
        return frozenset(zip(tokens, tokens[1:])) or frozenset(tokens)
    words = re.findall(r"[a-z0-9']+", content_lint._plain(text).lower())
    return frozenset(word for word in words if word not in _STOPWORDS)


def _signatures(kind: str, item: dict) -> list[str]:
    """The texts that make an item what it is: hook and first frame, the question, the weak bullet
    and its rewrite, or the code. A new item may not come close to any existing one."""

    lines = item.get("lines")
    first = lines[0].get("text") if isinstance(lines, list) and lines and isinstance(lines[0], dict) else None
    if kind in ("pov_memes", "hot_takes"):
        found = [item.get("first_frame_text"), first]
    elif kind == "playbooks":
        found = [item.get("first_frame_text"), item.get("hook")]
    elif kind == "answer_abc":
        found = [item.get("question")]
    elif kind == "resume_spot":
        bullets, weak = item.get("bullets"), item.get("weak_index")
        valid = isinstance(bullets, list) and type(weak) is int and 0 <= weak < len(bullets)
        found = [bullets[weak] if valid else None, item.get("rewrite")]
    else:
        found = [item.get("code")]
    return [text for text in found if isinstance(text, str) and text.strip()]


@dataclass
class _Taken:
    """What a new item may not repeat: ids, headlines (normalized as the linter compares them) and
    the shapes of hook-like texts; plus the texts the draft prompt lists, newest first."""

    ids: set[str] = field(default_factory=set)
    headlines: set[str] = field(default_factory=set)
    shapes: list[frozenset] = field(default_factory=list)
    avoid: list[str] = field(default_factory=list)

    def add(self, kind: str, item: dict) -> None:
        self.ids.add(str(item.get("id")))
        headline = item.get(content_lint.HEADLINE[kind])
        if isinstance(headline, str):
            self.headlines.add(content_lint._normalize(headline))
        texts = _signatures(kind, item)
        self.shapes.extend(shape for shape in (_shape(kind, text) for text in texts) if shape)
        if texts:
            self.avoid.append(re.sub(r"\s*\n\s*", " | ", texts[0]))

    def including(self, kind: str, items: list[dict]) -> "_Taken":
        taken = _Taken(set(self.ids), set(self.headlines), list(self.shapes), list(self.avoid))
        for item in items:
            taken.add(kind, item)
        return taken

    def repeats(self, kind: str, item: dict) -> bool:
        if str(item.get("id")) in self.ids:
            return True
        headline = item.get(content_lint.HEADLINE[kind])
        if isinstance(headline, str) and content_lint._normalize(headline) in self.headlines:
            return True
        threshold = CODE_REPEAT if kind == "code_puzzles" else TEXT_REPEAT
        for text in _signatures(kind, item):
            new = _shape(kind, text)
            if new and any(len(new & old) / len(new | old) >= threshold for old in self.shapes):
                return True
        return False


def _taken(db: Database, kind: str) -> _Taken:
    """Every id and hook of a library: generated (active or not, newest first) and hand-written
    (live, retired or failing lint)."""

    taken = _Taken()
    for _key, item in reversed(generated_items(db, kind, include_inactive=True)):
        taken.add(kind, item)
    for item in content_library.all_handwritten(kind):
        taken.add(kind, item)
    return taken


def _unstable(item: dict, runs: int = 4) -> str | None:
    """Run a puzzle a few more times: the output must never change (a set of strings prints in a
    different order from run to run, so one lucky match proves nothing)."""

    expected = item["options"][item["answer_index"]].strip()
    for _ in range(runs):
        output, problem = content_lint.run_puzzle(item["code"])
        if problem or output.strip() != expected:
            return "code: the output changes from run to run"
    return None


REPEAT = "repeat of an existing item"


def _problems(kind: str, item: dict, taken: _Taken) -> list[str]:
    errors = check_generated(kind, item)
    if errors:
        return errors
    if taken.repeats(kind, item):
        return [REPEAT]
    unstable = _unstable(item) if kind == "code_puzzles" else None
    return [unstable] if unstable else []


# Errors a draft is not sent back for, per library. A code puzzle whose code raised, printed
# something other than the marked answer, or printed something different on each run means the
# model misread its own code: a fix that only moves the marked answer would keep an explanation
# written for the wrong output (no check compares "explain" with the real output). Changing the
# code at all, even to shorten a line, has the same risk.
_NOT_REPAIRED = {"code_puzzles": ("code:", "answer_index:")}
_SLOW_HOOK = re.compile(r"(?P<path>[^:]+): " + re.escape(content_lint.REASON_SLOW.split("{")[0]))


def _marked(item: object) -> object:
    """A code puzzle's marked option, or None when answer_index doesn't point at one."""

    if not isinstance(item, dict):
        return None
    options, index = item.get("options"), item.get("answer_index")
    if isinstance(options, list) and isinstance(index, int) and not isinstance(index, bool) and 0 <= index < len(options):
        return options[index]
    return None


def _answer_ran(item: dict) -> bool:
    """The puzzle's marked answer is text and is what its code prints: checked by running it. When
    the options aren't text, or the index doesn't fit them, the checks never ran the code, so a
    misread can hide behind a format error."""

    code, marked = item.get("code"), _marked(item)
    return isinstance(code, str) and bool(code.strip()) and isinstance(marked, str) and not content_lint.check_puzzle(code, marked)


def _repairable(kind: str, item: dict, errors: list[str]) -> bool:
    if errors == [REPEAT] or any(error.startswith(_NOT_REPAIRED.get(kind, ())) for error in errors):
        return False
    return kind != "code_puzzles" or _answer_ran(item)


def _kept_puzzle(kind: str, fix: object, item: dict) -> bool:
    """A repaired code puzzle keeps its code and its marked answer: its explanation was written for them."""

    if kind != "code_puzzles":
        return True
    if not isinstance(fix, dict):
        return False
    tidy = _clean_draft(kind, fix)
    return tidy.get("code") == item.get("code") and _marked(tidy) is not None and _marked(tidy) == _marked(item)


def _repair_note(item: dict, errors: list[str]) -> str:
    """The note a draft goes back with: the checks' own words, and for a line too slow to say, its
    syllables and sentence breaks against the limit (the check itself only reports seconds)."""

    texts = dict(_texts(item))
    said = []
    for error in errors:
        slow = _SLOW_HOOK.match(error)
        text = texts.get(slow.group("path")) if slow else None
        if text:
            breaks = content_lint.sentence_breaks(text)
            error += (f": {content_lint.spoken_syllables(text)} syllables with {breaks} sentence "
                      f"break{'' if breaks == 1 else 's'}, at most {_max_hook_syllables(breaks)}")
        said.append(error)
    return "Fix exactly this and keep the rest: " + "; ".join(said)


def _vet(kind: str, drafts: list, taken: _Taken, stats: dict, rejects: list | None = None) -> list[dict]:
    """Drafts that pass every check and repeat nothing, each other included. Drafts that fail a
    check go into `rejects` with every error, to go back once in the rewrite pass, unless a fix
    can't be trusted (a repeat; see _NOT_REPAIRED)."""

    seen = taken.including(kind, [])
    candidates: list[dict] = []
    for draft in drafts:
        if not isinstance(draft, dict):
            continue
        item = _clean_draft(kind, draft)
        stats["generated"] += 1
        errors = _problems(kind, item, seen)
        if errors:
            more = f" (+{len(errors) - 3} more)" if len(errors) > 3 else ""
            stats["rejected"].append(f"{kind}: {'; '.join(errors[:3])}{more} | {json.dumps(item)[:220]}")
            if rejects is not None and _repairable(kind, item, errors):
                rejects.append((item, errors))
            continue
        seen.add(kind, item)
        candidates.append(item)
    return candidates


def _json_items(text: str) -> list:
    """The objects in a JSON array reply, unwrapping {"items": [...]}. If the reply was cut off,
    every complete object before the cut is kept."""

    parsed = _json_block(text)
    if isinstance(parsed, dict):
        parsed = next((value for value in parsed.values() if isinstance(value, list)), [parsed])
    if isinstance(parsed, list):
        return parsed
    start = re.search(r"\[\s*\{", text or "")
    if not start:
        return []
    decoder, index, found = json.JSONDecoder(), start.start() + 1, []
    while True:
        while index < len(text) and text[index] in " \t\r\n,":
            index += 1
        try:
            value, index = decoder.raw_decode(text, index)
        except json.JSONDecodeError:
            return found
        found.append(value)


def _one_per_line(values: list) -> str:
    """A JSON array with one compact object per line: shorter than indented JSON, same shape as the reply."""

    return "[\n" + ",\n".join(json.dumps(value, ensure_ascii=False) for value in values) + "\n]"


def _draft_content(
    settings: Settings, kind: str, examples: list[dict], trending: list[str], avoid: list[str], count: int
) -> list:
    prompt = "\n".join(
        [
            f"Write {count} NEW items. {FORMAT_HELP[kind]}",
            _hard_rules(kind),
            "",
            "Examples of the quality bar (do not reuse their moments or wording):",
            _one_per_line(examples),
            "",
            QUALITY_NOTES[kind],
            "",
            "Topics getting unusual engagement in this niche right now (for topic ideas only):",
            *[f"- {caption}" for caption in trending],
            "",
            "Already used (do not repeat or reword):",
            *[f"- {text}" for text in avoid[:AVOID_LINES]],
            "",
            'Reply with a JSON array of objects only: no markdown, no "id" field.',
        ]
    )
    messages = [{"role": "system", "content": CONTENT_SYSTEM}, {"role": "user", "content": prompt}]
    return _json_items(_chat(settings, messages, max_tokens=CONTENT_TOKENS))


def _entry_number(entry: object) -> int | None:
    """A rewrite's entry number: an int, a whole float (2.0) or a short decimal string (" 2 "); else None."""

    number = entry.get("n") if isinstance(entry, dict) else None
    if isinstance(number, str):
        text = number.strip()
        # isdecimal, not isdigit: int() refuses "²". Short: int() refuses over 4,300 digits.
        number = int(text) if text.isdecimal() and len(text) <= 6 else None
    elif isinstance(number, float):
        number = int(number) if number.is_integer() else None
    return number if isinstance(number, int) and not isinstance(number, bool) else None


def _unwrap(entry: dict) -> object:
    """The rewritten item in a reply entry: the {"n": ..., "item": ...} wrapper asked for (its item
    even when sent as a JSON string), or a bare item (its "n", if any, is dropped with the rest)."""

    item = entry.get("item")
    if isinstance(item, str):
        try:
            item = json.loads(item)
        except ValueError:
            pass
    return item if isinstance(item, dict) else entry


def _has_item_fields(kind: str, entry: dict) -> bool:
    """Whether an object carries one of the library's own fields ("id" doesn't count)."""

    return bool((set(content_lint.FIELDS[kind]) - {"id"}) & set(entry))


def _could_be_rewrite(kind: str, entry: dict) -> bool:
    """A reply object that may be a rewrite: it has an entry number, an item, or one of the
    library's own fields ("id" and the optional fields any item may carry don't count)."""

    item = entry.get("item")
    if "n" in entry or isinstance(item, dict) or (isinstance(item, str) and item.lstrip().startswith("{")):
        return True
    return _has_item_fields(kind, entry)


def _revise_content(settings: Settings, kind: str, entries: list[tuple[dict, str]], stats: dict,
                    repairs: int = 0) -> dict[int, object]:
    """Rewrites by entry: position in `entries` -> the rewritten draft. Entries go out numbered and
    each rewrite must come back with its number, so a rewrite is only ever matched to the entry it
    names. A reply whose numbering can't be trusted (a number missing, repeated, or naming no entry
    sent, as when a reply counts from 0) is dropped whole: one misnumbered rewrite means any may
    be, and a repair taken for a near miss's rewrite skips the stricter repair checks. A reply with
    no numbers at all takes every item in it when only near misses went out (their order doesn't
    matter); with repairs (the last `repairs` entries) it counts by position only if it has exactly
    one rewrite per entry, and not for code puzzles sent as near misses and repairs together: a
    recoded repair in a near miss's place would keep an explanation written for other code.
    (Repairs alone are safe by position: each must keep its own entry's code and marked answer.)
    Objects in the reply that can't be rewrites (like a closing note) are ignored."""

    prompt = "\n".join(
        [
            f"Rewrite each item, applying its editor note. Keep the same fields and limits. {FORMAT_HELP[kind]}",
            _hard_rules(kind),
            QUALITY_NOTES[kind],
            "",
            _one_per_line([{"n": number, "item": _shown(item), "editor_note": fix}
                           for number, (item, fix) in enumerate(entries, 1)]),
            "",
            'Reply with a JSON array with one {"n": <the entry\'s n>, "item": <the rewritten item>} per entry: '
            'no markdown, no "id" field.',
        ]
    )
    messages = [{"role": "system", "content": CONTENT_SYSTEM}, {"role": "user", "content": prompt}]
    sent = [entry for entry in _json_items(_chat(settings, messages, max_tokens=CONTENT_TOKENS)) if isinstance(entry, dict)]
    reply = [entry for entry in sent if _could_be_rewrite(kind, entry)]
    if len(reply) < len(sent):
        LOG.info("Library growth %s: ignored %d object(s) in the rewrite reply that aren't rewrites", kind, len(sent) - len(reply))
        if not reply:
            stats["rejected"].append(f"{kind}: rewrite reply had no rewrites in it ({len(sent)} object(s) ignored)")
            return {}
    numbers = [_entry_number(entry) for entry in reply]
    mixed = kind == "code_puzzles" and 0 < repairs < len(entries)
    if not any("n" in entry for entry in reply):
        if not repairs:
            # Near misses only: a rewrite's place among them doesn't matter (each is checked and
            # regraded on its own), so every item in the reply counts, and a placeholder in an
            # entry's place (an empty item, "no changes needed") is no reason to drop the rest.
            items = [item for item in map(_unwrap, reply) if isinstance(item, dict) and _has_item_fields(kind, item)]
            return dict(enumerate(items[:len(entries)]))
        if len(reply) == len(entries) and not mixed:
            return {index: _unwrap(entry) for index, entry in enumerate(reply)}  # in the order sent
        problem = f"{len(reply)} rewrites without numbers for {len(entries)} entries"
        if len(reply) == len(entries):
            problem += ", near misses and repairs of code puzzles together"
    elif all(number is not None and 1 <= number <= len(entries) for number in numbers) and len(set(numbers)) == len(numbers):
        return {number - 1: _unwrap(entry) for number, entry in zip(numbers, reply)}
    else:
        shown = ", ".join(repr(entry.get("n"))[:12] for entry in reply[:12])
        problem = f"numbered {shown} for entries 1 to {len(entries)}"
    if reply:
        stats["generated"] += len(reply)
        stats["rejected"].append(f"{kind}: rewrite reply dropped, {problem}")
    return {}


def grow_kind(
    db: Database,
    settings: Settings,
    kind: str,
    *,
    per_kind: int = 6,
    trending: list[str] | None = None,
    rng: random.Random | None = None,
    stats: dict | None = None,
) -> int:
    """Grow one content library: draft, check, grade, keep the best (8/10 or better). Returns how
    many items were kept. hacks_v2 raises ValueError: search tricks are never generated."""

    if kind not in CONTENT_KINDS:
        raise ValueError(f"{kind!r} is never generated" if kind in content_lint.KINDS else f"unknown library {kind!r}")
    stats = stats if stats is not None else {"generated": 0, "kept": 0, "rejected": []}
    rng = rng or random.Random(datetime.now(timezone.utc).strftime("%Y-%W") + kind)
    pool = content_library.load(kind)
    if len(pool) < 2:
        stats["rejected"].append(f"{kind}: needs at least 2 hand-written items to learn from")
        return 0
    _ensure_table(db)
    # Examples come from the hand-written items that also keep the rules for model-written text: a
    # hand-written meme may say "Zero percent", and an example that breaks a rule stated right
    # above it gets copied and thrown out.
    fair = [item for item in pool if not _rule_errors(kind, {**_shown(item), "id": generated_id(kind, _shown(item))})]
    shown = fair if len(fair) >= 2 else pool
    examples = [_shown(item) for item in rng.sample(shown, min(6, len(shown)))]
    taken = _taken(db, kind)
    try:
        drafts = _draft_content(settings, kind, examples, list(trending or []), taken.avoid, per_kind + CONTENT_DRAFTS_EXTRA)
    except Exception as exc:
        stats["rejected"].append(f"{kind}: call failed {str(exc)[:120]}")
        return 0
    rejects: list[tuple[dict, list[str]]] = []
    candidates = _vet(kind, drafts, taken, stats, rejects)
    kept: list[tuple[dict, float]] = []
    near: list[tuple[dict, str]] = []
    if candidates:
        try:
            graded = _grade(settings, kind, examples, [_shown(item) for item in candidates])
        except Exception as exc:
            stats["rejected"].append(f"{kind}: grading failed {str(exc)[:120]}")
            return 0
        stats.setdefault("grades", {})[kind] = [grade for grade, _fix in graded]
        stats.setdefault("notes", []).extend(
            f"{kind} {grade:.0f}: {_headline(kind, item)} | fix: {fix}" for item, (grade, fix) in zip(candidates, graded)
        )
        kept = [(item, grade) for item, (grade, _fix) in zip(candidates, graded) if grade >= 8]
        near = [(item, fix) for item, (grade, fix) in zip(candidates, graded) if 6 <= grade < 8 and fix]
    # One rewrite pass, once the first grades are in (a slow rewrite costs only the rewrites): the
    # near misses with the editor's own notes, and the drafts a check threw out with the checks'
    # own words, since most miss by a few characters or a syllable.
    repairs: list[tuple[dict, str]] = []
    if rejects and _seconds_left() > REPAIR_MIN_SECONDS:
        repairs = [(item, _repair_note(item, errors)) for item, errors in rejects[:MAX_REPAIRS]]
    revised: list[dict] = []
    repaired: list[dict] = []
    if near or repairs:
        try:
            rewritten = _revise_content(settings, kind, near + repairs, stats, repairs=len(repairs))  # by entry number
            # A near miss's rewrite is checked against the items kept, not against its own original.
            revised = _vet(kind, [rewritten[index] for index in range(len(near)) if index in rewritten],
                           taken.including(kind, [item for item, _grade in kept]), stats)
            # A repair is checked against every first-pass draft that passed, kept or not: a broken
            # near-copy of a passing draft gets past the first repeat check (the checks failed first).
            fixes = []
            for index, (item, _note) in enumerate(repairs, len(near)):
                if index not in rewritten:
                    continue
                fix = rewritten[index]
                if _kept_puzzle(kind, fix, item):
                    fixes.append(fix)
                else:
                    coded = isinstance(fix, dict) and isinstance(fix.get("code"), str)
                    reason = "changed the puzzle's code or marked answer" if coded else "came back without the puzzle"
                    stats["generated"] += 1
                    stats["rejected"].append(f"{kind}: the repair {reason} | {json.dumps(fix)[:220]}")
            repaired = _vet(kind, fixes, taken.including(kind, candidates + revised), stats)
            if repairs:
                stats.setdefault("repaired", {})[kind] = len(repaired)
            if revised + repaired:
                regraded = _grade(settings, kind, examples, [_shown(item) for item in revised + repaired])
                stats.setdefault("grades", {})[kind + "_revised"] = [grade for grade, _fix in regraded]
                stats.setdefault("notes", []).extend(
                    f"{kind} {grade:.0f} (rewritten): {_headline(kind, item)} | fix: {fix}"
                    for item, (grade, fix) in zip(revised + repaired, regraded)
                )
                kept += [(item, grade) for item, (grade, _fix) in zip(revised + repaired, regraded) if grade >= 8]
        except Exception as exc:
            stats["rejected"].append(f"{kind}: revise failed {str(exc)[:120]}")
    kept = sorted(kept, key=lambda pair: -pair[1])[:per_kind]
    now = datetime.now(timezone.utc).isoformat()
    with db.connect() as conn:
        for item, grade in kept:
            conn.execute(
                "INSERT INTO generated_items(kind, payload_json, score, created_at) VALUES (?, ?, ?, ?)",
                (kind, json.dumps(item), grade, now),
            )
    stats["kept"] += len(kept)
    LOG.info("Library growth %s: drafts that passed the checks: %d; rewrites that passed: %d (repairs: %d); kept: %d.",
             kind, len(candidates), len(revised) + len(repaired), len(repaired), len(kept))
    return len(kept)


def _seconds_left() -> float:
    return float("inf") if DEADLINE[0] is None else DEADLINE[0] - time.monotonic()


def _used_keys(db: Database) -> dict[str, set[str]]:
    """format -> item keys that any script has used (hook ids fmt:<format>:<key>)."""

    used: dict[str, set[str]] = {}
    try:
        with db.connect() as conn:
            rows = conn.execute("SELECT metadata_json FROM scripts WHERE metadata_json LIKE ?", ("%fmt:%",)).fetchall()
    except Exception as exc:
        LOG.info("Could not read used hooks (%s); counting every item as unused.", type(exc).__name__)
        return used
    for row in rows:
        try:
            hook = json.loads(row[0]).get("hook_id")
        except (TypeError, ValueError, AttributeError):
            continue
        parts = hook.split(":") if isinstance(hook, str) else []
        if len(parts) == 3 and parts[0] == "fmt":
            used.setdefault(parts[1], set()).add(parts[2])
    return used


def unused_counts(db: Database, kinds: tuple[str, ...] | list[str] = CONTENT_KINDS) -> dict[str, int]:
    """Content library -> live items (hand-written and generated) that no script has used yet."""

    used = _used_keys(db)
    counts = {}
    for kind in kinds:
        posted = set().union(*(used.get(name, set()) for name in _formats_of(kind)))
        counts[kind] = sum(1 for item in content_library.items(kind, db) if item["id"] not in posted)
    return counts


def _formats_of(kind: str) -> set[str]:
    """Hook-id formats that use a library's items: its classic format, and every show segment
    drawing on it (POV writes fmt:pov:<item id>, the OA fmt:oa:<item id>)."""

    names = {content_library.FORMATS[kind]}
    try:
        from app.writing import segments

        names |= {spec.name for spec in segments.segments(include_bench=True) if getattr(spec, "library", "") == kind}
    except Exception as exc:  # bookkeeping only
        LOG.info("Segments not loaded for growth counts (%s)", type(exc).__name__)
    return names


def _recent_attempts(db: Database, every_days: int) -> set[str]:
    """Content libraries growth tried within every_days (a due one among them kept nothing)."""

    since = (datetime.now(timezone.utc) - timedelta(days=every_days)).date().isoformat()
    try:
        with db.connect() as conn:
            rows = conn.execute(
                "SELECT metric_name FROM daily_metrics WHERE metric_name LIKE ? AND metric_date >= ?",
                (ATTEMPT_METRIC + "%", since),
            ).fetchall()
    except Exception:
        return set()
    return {str(row[0])[len(ATTEMPT_METRIC):] for row in rows}


def _record_attempt(db: Database, kind: str, kept: int) -> None:
    try:
        today = datetime.now(timezone.utc).date().isoformat()
        db.set_metric(today, ATTEMPT_METRIC + kind, float(kept), "generated items kept")
    except Exception as exc:  # bookkeeping only
        LOG.info("Could not record the %s growth attempt (%s).", kind, type(exc).__name__)


def _grow_content(
    db: Database,
    settings: Settings,
    due: list[str],
    per_kind: int,
    every_days: int,
    limit: int,
    trending: list[str],
    rng: random.Random,
    stats: dict,
) -> None:
    """Grow up to `limit` due content libraries, fewest unused items first, while the budget lasts."""

    unused = unused_counts(db, due)
    tried = _recent_attempts(db, every_days)
    order = sorted(due, key=lambda kind: (kind in tried, unused[kind], CONTENT_KINDS.index(kind)))
    stocked = [kind for kind in order if unused[kind] >= ENOUGH_UNUSED]
    rotation = {"unused": unused, "grew": [], "waiting": [], "stocked": stocked}
    stats["rotation"] = rotation
    for kind in order:
        if kind in stocked:
            continue
        if len(rotation["grew"]) >= limit or _seconds_left() < MIN_SECONDS_PER_KIND:
            rotation["waiting"].append(kind)  # still due: a later run picks it up
            continue
        rotation["grew"].append(kind)
        try:
            kept = grow_kind(db, settings, kind, per_kind=per_kind, trending=trending, rng=rng, stats=stats)
        except Exception as exc:  # one library's failure never stops the next
            stats["rejected"].append(f"{kind}: failed {type(exc).__name__}: {str(exc)[:120]}")
            kept = 0
        _record_attempt(db, kind, kept)
