"""Caption add-ons: validation of what other packages send, and the caption that goes with it."""

from __future__ import annotations

import json

from app.publishing.addons import addon_params, caption_for_addon, normalize_addon, poll_json


def test_a_valid_poll_is_trimmed_and_kept() -> None:
    addon, reason = normalize_addon(
        {"type": "poll", "question": "  Which line   wastes space? ", "options": [" Line 1", "Line 2 ", "Line 3"]}
    )
    assert reason == ""
    assert addon == {"type": "poll", "question": "Which line wastes space?", "options": ["Line 1", "Line 2", "Line 3"]}
    assert addon_params(addon) == {"poll_attachment": '{"option_a":"Line 1","option_b":"Line 2","option_c":"Line 3"}'}


def test_a_comment_prompt_needs_only_its_prompt() -> None:
    addon, reason = normalize_addon({"type": "comment_prompt", "prompt": "What search trick should I show next?"})
    assert reason == "" and addon == {"type": "comment_prompt", "prompt": "What search trick should I show next?"}
    assert addon_params(addon) == {"is_comment_prompt_used": "true"}


def test_nothing_requested_is_not_an_error() -> None:
    assert normalize_addon(None) == (None, "")
    assert normalize_addon({}) == (None, "")


def test_invalid_addons_become_no_addon_with_a_reason() -> None:
    assert normalize_addon("poll: yes/no") == (None, "addon is not an object")
    bad = [
        ({"type": "sticker", "question": "Q?", "options": ["a", "b"]}, "unknown addon type"),
        ({"type": "poll", "question": "", "options": ["a", "b"]}, "question is empty"),
        ({"type": "poll", "question": "Q" * 121, "options": ["a", "b"]}, "longer than 120"),
        ({"type": "comment_prompt", "prompt": "   "}, "prompt is empty"),
        ({"type": "poll", "question": "Q?", "options": ["only one"]}, "2 to 4 options"),
        ({"type": "poll", "question": "Q?", "options": ["a", "b", "c", "d", "e"]}, "2 to 4 options"),
        ({"type": "poll", "question": "Q?", "options": "a,b"}, "2 to 4 options"),
        ({"type": "poll", "question": "Q?", "options": ["ok", "   "]}, "option 2 is empty"),
        ({"type": "poll", "question": "Q?", "options": ["ok", 7]}, "option 2 is empty"),
        ({"type": "poll", "question": "Q?", "options": ["x" * 26, "b"]}, "option 1 is longer than 25"),
        ({"type": "poll", "question": "Q?", "options": ["Yes", "\U0001F525\U0001F525"]}, "option 2 has no letters"),
        ({"type": "poll", "question": "Q?", "options": ["Agree", "agree "]}, "options repeat"),
    ]
    for raw, expected in bad:
        addon, reason = normalize_addon(raw)
        assert addon is None and expected in reason, (raw, reason)


def test_options_at_the_limits_are_allowed() -> None:
    options = ["a" * 25, "b" * 25, "c" * 25, "d" * 25]
    addon, reason = normalize_addon({"type": "poll", "question": "Pick one", "options": options})
    assert reason == "" and addon["options"] == options
    assert len(poll_json(options)) <= 200
    assert json.loads(poll_json(options)) == {"option_a": "a" * 25, "option_b": "b" * 25, "option_c": "c" * 25, "option_d": "d" * 25}


def test_serialized_poll_over_200_characters_is_refused() -> None:
    # Quotes are escaped when serialized, so four 25-character options of quotes pass the
    # per-option limit but not Meta's 200-character limit on the whole value.
    options = ['"' * 24 + a for a in "abcd"]
    addon, reason = normalize_addon({"type": "poll", "question": "Q?", "options": options})
    assert addon is None and "200 characters serialized" in reason


def test_caption_opens_with_the_question_and_keeps_the_rest() -> None:
    addon = {"type": "poll", "question": "Which offer would you take?", "options": ["A", "B"]}
    caption = "Two offers, one weekend to decide.\n\n#internships #csmajors"
    assert caption_for_addon(caption, addon) == (
        "Which offer would you take?\n\nTwo offers, one weekend to decide.\n\n#internships #csmajors"
    )


def test_caption_does_not_repeat_the_question() -> None:
    addon = {"type": "comment_prompt", "prompt": "Worst interview question you've had?"}
    caption = "worst interview question you've had?\nTell me below.\n\nWorst interview question you've had?\n\n#interview"
    assert caption_for_addon(caption, addon) == "Worst interview question you've had?\n\nTell me below.\n\n#interview"


def test_caption_without_addon_is_unchanged_and_empty_caption_becomes_the_question() -> None:
    assert caption_for_addon("Plain caption", None) == "Plain caption"
    addon = {"type": "comment_prompt", "prompt": "Which company next?"}
    assert caption_for_addon("", addon) == "Which company next?"


def test_caption_stays_within_meta_limit() -> None:
    addon = {"type": "poll", "question": "Agree?", "options": ["Yes", "No"]}
    long_caption = " ".join(["word"] * 600)  # about 3,000 characters
    composed = caption_for_addon(long_caption, addon)
    assert composed.startswith("Agree?\n\n") and len(composed) <= 2200
    assert composed.endswith("word")
