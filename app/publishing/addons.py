"""Caption add-ons (a native poll or comment prompt) and the content-to-publish contract.

Contract: what other packages put on a reel for publishing to use
-----------------------------------------------------------------
``scripts.metadata_json`` (``ScriptPackage.metadata``) MAY contain:

- ``"addon"``: one native caption add-on, either
  ``{"type": "poll", "question": str, "options": [2-4 str]}`` or
  ``{"type": "comment_prompt", "prompt": str}``.
- ``"audio_mood"``: ``"hype" | "upbeat" | "chill" | "tense" | "emotional" | "neutral"``,
  used to pick Instagram music (``app/publishing/ig_audio.py``). Without it the
  format decides.
- ``"first_comment"``: str. Posted by another package; publishing ignores it.

The render metadata (``render_jobs.metadata_json``) MAY contain ``"cover_path"``: a
1080x1920 JPEG used as the reel cover when the run has a public media URL (tunnel).
Without one, the frame at ``thumb_offset_ms`` stays the cover. The render step
also writes ``"music_plan"`` (``{"source": "ig_audio" | "bed" | "none", "audio_id", "title"}``;
"none" when the generated bed is switched off) and ``"music_source"``; publishing
attaches the planned track.

Rules an add-on must meet (Meta's limits plus our own, checked before anything is
sent): each poll option is 1-25 characters after trimming, options are unique and
contain a letter or digit (no emoji-only options), the serialized
``poll_attachment`` is at most 200 characters, and the question or prompt is at
most 120 characters. Anything invalid means no add-on for that post, with the
reason recorded; it never raises.

What gets recorded after publishing
-----------------------------------
``published_posts.metadata_json`` and ``publish_jobs.metadata_json`` get
``"features"``, so learning can compare reels with and without each feature::

    {"addon": "poll" | "comment_prompt" | None,  # attached to the container
     "addon_verified": True | False | None,       # read back after publishing (None: unknown)
     "audio_id": str | None,                      # Instagram track attached
     "audio_verified": True | False | None,       # media_audio_type is MUSIC after publishing
     "cover": bool, "audio_name": bool,
     "dropped": [feature, ...],                   # optional features left out after Meta refused the container
     "refused": [feature, ...],                   # those Meta refused: named in its error, or the only new one left out
     "suspected": [feature, ...],                 # new features left out together; one of them was refused
     "addon_skipped": str,                        # only when a script's add-on was not sent
     "audio_skipped": str,                        # only when a planned track was not sent
     "cover_skipped": str, "audio_name_skipped": str,  # only when paused after repeated misses
     "music_source": "ig_audio" | "bed" | "none"} # the music the reel went out with, when it was planned

The script's ``metadata.variant.music_source`` holds the same value, so the
experiments summary compares Instagram music with the generated bed; a reel
rendered for a track that did not attach went out with neither and counts as
"none". A failed publish adds one to ``publish_jobs.metadata_json["publish_failures"]``
(a requeue because the rendered file is not on the runner does not); after one, the
cover and audio name are left out, after two the add-on and the Instagram track too.

Caption semantics (IG User Media reference and the Caption add-ons guide): an
add-on needs a non-empty caption, and "the caption is the poll question or the
prompt". Neither page says the caption must hold only the question, so the
question opens the caption and the rest of the caption follows below it.
"""

from __future__ import annotations

import json
import re

ADDON_TYPES = ("poll", "comment_prompt")
MAX_LEAD_CHARS = 120  # question or prompt
MAX_OPTION_CHARS = 25
MAX_POLL_JSON_CHARS = 200
MAX_CAPTION_CHARS = 2200
OPTION_KEYS = ("option_a", "option_b", "option_c", "option_d")


def _clean(value: object) -> str:
    return re.sub(r"\s+", " ", value).strip() if isinstance(value, str) else ""


def _has_words(text: str) -> bool:
    return any(char.isalnum() for char in text)


def poll_json(options: list[str]) -> str:
    """The ``poll_attachment`` value exactly as it is sent (and measured)."""

    return json.dumps(dict(zip(OPTION_KEYS, options)), ensure_ascii=False, separators=(",", ":"))


def normalize_addon(raw: object) -> tuple[dict | None, str]:
    """Return ``(addon, "")`` for a usable add-on, else ``(None, reason)``.

    ``(None, "")`` means none was requested. Never raises.
    """

    if raw is None or raw == {}:
        return None, ""
    if not isinstance(raw, dict):
        return None, "addon is not an object"
    kind = raw.get("type")
    if kind not in ADDON_TYPES:
        return None, "unknown addon type"
    label = "question" if kind == "poll" else "prompt"
    lead = _clean(raw.get(label))
    if not _has_words(lead):
        return None, f"{label} is empty"
    if len(lead) > MAX_LEAD_CHARS:
        return None, f"{label} is longer than {MAX_LEAD_CHARS} characters"
    if kind == "comment_prompt":
        return {"type": "comment_prompt", "prompt": lead}, ""

    raw_options = raw.get("options")
    if not isinstance(raw_options, list) or not 2 <= len(raw_options) <= len(OPTION_KEYS):
        return None, "a poll needs 2 to 4 options"
    options = [_clean(option) for option in raw_options]
    for number, option in enumerate(options, start=1):
        if not option:
            return None, f"poll option {number} is empty"
        if len(option) > MAX_OPTION_CHARS:
            return None, f"poll option {number} is longer than {MAX_OPTION_CHARS} characters"
        if not _has_words(option):
            return None, f"poll option {number} has no letters or digits"
    if len({option.casefold() for option in options}) != len(options):
        return None, "poll options repeat"
    if len(poll_json(options)) > MAX_POLL_JSON_CHARS:
        return None, f"poll options exceed {MAX_POLL_JSON_CHARS} characters serialized"
    return {"type": "poll", "question": lead, "options": options}, ""


def addon_lead(addon: dict) -> str:
    return addon["question"] if addon["type"] == "poll" else addon["prompt"]


def addon_params(addon: dict) -> dict[str, str]:
    """The container fields for a normalized add-on."""

    if addon["type"] == "poll":
        return {"poll_attachment": poll_json(addon["options"])}
    return {"is_comment_prompt_used": "true"}


def caption_for_addon(caption: str, addon: dict | None) -> str:
    """The caption to post with an add-on: its question or prompt is the opening line,
    the original caption follows below it (within Meta's 2,200 characters).

    A line of the caption that already says the question is not repeated.
    """

    if not addon:
        return caption
    lead = addon_lead(addon)
    key = lead.casefold()
    kept = [line for line in (caption or "").splitlines() if _clean(line).casefold() != key]
    rest = re.sub(r"\n{3,}", "\n\n", "\n".join(kept)).strip()
    if not rest:
        return lead
    room = MAX_CAPTION_CHARS - len(lead) - 2
    if len(rest) > room:
        cut = rest[:room]
        rest = cut[: cut.rfind(" ")] if " " in cut else cut
    return f"{lead}\n\n{rest.rstrip()}"
