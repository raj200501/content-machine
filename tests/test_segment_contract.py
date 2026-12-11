"""The plug-in points the show segments build on: drawers, the segment registry, script meta."""

import random
from datetime import date

import pytest

from app.media import studio
from app.models import PlannedTopic
from app.planning.format_planner import to_package
from app.writing import formats, segments


def test_register_drawer_adds_a_kind_once() -> None:
    def draw(frame, shot, u):
        return None

    studio.register_drawer("test_kind_x", draw, hook=True)
    studio.register_drawer("test_kind_x", draw)  # the same function again is fine
    assert studio.DRAWERS["test_kind_x"] is draw and "test_kind_x" in studio.HOOKS
    with pytest.raises(ValueError):
        studio.register_drawer("chat", draw)  # built-in kinds keep their drawer
    del studio.DRAWERS["test_kind_x"]
    studio.HOOKS.discard("test_kind_x")


def test_segment_registry_checks_specs() -> None:
    spec = segments.SegmentSpec(name="test_seg", build=lambda ctx: None, supply=lambda ctx: 0)
    assert segments.register(spec) is spec and segments.get("test_seg") is spec
    with pytest.raises(ValueError):
        segments.register(segments.SegmentSpec(name="test_seg", build=lambda ctx: None, supply=lambda ctx: 1))
    with pytest.raises(ValueError):
        segments.register(segments.SegmentSpec(name="a:b", build=lambda ctx: None, supply=lambda ctx: 0))
    ctx = segments.SegmentContext(run_date=date(2027, 1, 4), rng=random.Random(1),
                                  recent_hook_ids=["fmt:test_seg:k1", "fmt:other:k2"])
    assert ctx.used_keys("test_seg") == ["k1"]
    assert [item["id"] for item in ctx.fresh_items("test_seg", [{"id": "k1"}, {"id": "k3"}])] == ["k3"]
    segments._REGISTRY.pop("test_seg")


def test_script_meta_reaches_the_package_and_core_keys_win() -> None:
    script = formats.chat(0, random.Random(0))
    script.meta = {"voice_mode": "none", "first_comment": "Source: a posting", "format": "not-this"}
    topic = PlannedTopic(day="2027-01-04", slot_index=0, scheduled_at="2027-01-04T12:00:00-05:00",
                         category="interview_prep", hook_style="", title="t", angle="", company="", source_item_ids=[],
                         freshness_score=1.0)
    meta = to_package(topic, script, []).metadata
    assert meta["voice_mode"] == "none" and meta["first_comment"] == "Source: a posting"
    assert meta["format"] == "chat"
