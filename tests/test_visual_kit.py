"""Visual kit v2: frame-0 hooks, worlds, starters, sound names, covers, QA helpers."""

import json
import random
from pathlib import Path

import pytest
from PIL import Image

from app.config import Settings
from app.insight.job_stats import market, records
from app.media import frame_qa, motion, studio
from app.media.asset_gates import capture_problem, gate_capture, is_letter_avatar
from app.writing import formats, frame_copy

from tests.test_formats import ITEMS, _item

NEW_KEYS = {"world", "starter", "headline", "role", "series", "cover_text"}


@pytest.fixture(autouse=True)
def offline_logos(monkeypatch):
    import app.media.logos as logos

    monkeypatch.setattr(logos, "_fetch", lambda domain, cache_dir: None)


def _scripts():
    jobs = records(ITEMS)
    stats = market(jobs)
    rng = random.Random(1)
    extra = records(ITEMS + [_item(40, "Stripe", "Software Engineer Intern", "$50–$56/hr"),
                             _item(41, "Stripe", "Data Science Intern", "$45–$52/hr")])
    built = {
        "job_alert": formats.job_alert(jobs[0], stats, rng),
        "countdown": formats.countdown(jobs, stats, rng),
        "pay_tiers": formats.pay_tiers(jobs, rng),
        "spotlight": formats.spotlight(extra, set(), rng),
        "redline": formats.redline(0, rng),
        "chat": formats.chat(0, rng),
        "hack": formats.hack(0, rng),
    }
    assert all(script is not None for script in built.values())
    return built


def _row(script, scenes=None, lines=None, extra_meta=None):
    meta = {"format": script.format, "scenes": scenes if scenes is not None else script.scenes, "hook_id": script.hook_id}
    meta.update(extra_meta or {})
    return {"id": 1, "full_script": "\n".join(lines or script.lines), "metadata_json": json.dumps(meta)}


def _settings(tmp_path: Path, **extra) -> Settings:
    values = dict(output_dir=tmp_path, assets_dir=tmp_path / "assets", tts_engine="silent", capture_postings=False,
                  render_fps=6, music_bed=False, sound_effects=False, brand_handle="@careerstacked")
    values.update(extra)
    return Settings(**values)


def test_frame0_of_every_format_passes_the_hook_rules(tmp_path: Path) -> None:
    for name, script in _scripts().items():
        reel, shots, _voice = studio.build_reel(_settings(tmp_path), _row(script), tmp_path / name)
        frame, check = studio.check_frame0(shots, reel.seed)
        assert check["passed"], (name, check)
        assert frame.size == (1080, 1920)
        metrics = check["metrics"]
        assert 300 <= metrics["headline_top"] <= 380 and metrics["headline_contrast"] >= 7, (name, metrics)
        assert metrics["text_share"] < 0.45
        assert reel.starter == frame_copy.FORMAT_STARTERS[name]
        assert shots[0].world.name == frame_copy.FORMAT_WORLDS[name]


def test_frame0_check_flags_labels_faded_elements_and_missing_headline() -> None:
    frame = Image.new("RGB", (1080, 1920), (10, 10, 10))
    records = [frame_qa.TextRecord("label", (100, 400, 400, 460), "STILL OPEN"),
               frame_qa.TextRecord("proof", (150, 700, 890, 1220), is_text=False),
               frame_qa.TextRecord("text", (200, 800, 600, 900), "x", alpha=0.5)]
    check = frame_qa.frame0_check(frame, None, records)
    issues = " | ".join(check["issues"])
    assert not check["passed"]
    assert "no headline" in issues and "label shown first" in issues and "opacity" in issues


def test_every_scene_kind_has_a_drawer_and_old_scripts_render(tmp_path: Path) -> None:
    for script in _scripts().values():
        for scene in script.scenes:
            assert scene["kind"] in studio.DRAWERS
        first = script.scenes[0]
        assert first["world"] == frame_copy.FORMAT_WORLDS[script.format]
        assert 2 <= len(first["headline"].split()) <= 6
        assert len(first["cover_text"].split()) <= 4 and len(first["series"]) <= 18
        assert [scene["role"] for scene in script.scenes][0] == "hook" and script.scenes[-1]["role"] == "close"
    # A script planned before the new keys existed renders in the classic world.
    chat = _scripts()["chat"]
    old_scenes = [{k: v for k, v in scene.items() if k not in NEW_KEYS} for scene in chat.scenes]
    settings = _settings(tmp_path)
    artifact = studio.render_studio(settings, _row(chat, old_scenes, chat.lines[:3]), tmp_path / "old")
    assert artifact.video_path.exists()
    assert artifact.metadata["world"] == "classic"
    # Scenes of unknown kind, and no scenes at all, still render.
    row = {"id": 2, "full_script": "First line here.\nSecond line here.", "metadata_json": json.dumps({"format": "chat", "scenes": [{"kind": "mystery"}]})}
    assert studio.render_studio(settings, row, tmp_path / "odd").video_path.exists()
    row = {"id": 3, "full_script": "No scenes at all.\nStill renders fine.", "metadata_json": "{}"}
    assert studio.render_studio(settings, row, tmp_path / "bare").video_path.exists()


def test_sound_events_only_use_contract_names(tmp_path: Path) -> None:
    audible = studio.playable_sounds()
    for name, script in _scripts().items():
        _reel, shots, _voice = studio.build_reel(_settings(tmp_path), _row(script), tmp_path / name)
        events = studio.sound_events(shots)
        assert events and all(sound in motion.SFX_NAMES for _at, sound in events), name
        assert [at for at, _ in events] == sorted(at for at, _ in events)
        # Every cut is audible with today's sound renderer too.
        for shot in shots[1:]:
            assert any(abs(at - shot.line.start) < 0.3 and sound in audible for at, sound in events), (name, shot.index)
    assert motion.starter_sfx("counter")[-1] == (motion.COUNTER_SECONDS, "cash")
    assert motion.starter_sfx("strike") == [(0.0, "scratch"), (motion.STAMP_AT, "stamp")]


def test_short_render_writes_cover_and_frame0_metadata(tmp_path: Path) -> None:
    script = _scripts()["job_alert"]
    artifact = studio.render_studio(_settings(tmp_path), _row(script, lines=script.lines[:2]), tmp_path / "out")
    meta = artifact.metadata
    assert artifact.video_path.exists() and meta["frame0_check"]["passed"], meta["frame0_check"]
    cover = Path(meta["cover_path"])
    with Image.open(cover) as image:
        assert image.format == "JPEG" and image.mode == "RGB" and image.size == (1080, 1920)
    assert cover.stat().st_size < 8 * 1024 * 1024
    assert meta["thumb_offset_ms"] >= motion.SETTLED_MS["counter"]
    assert meta["frame0_starter"] == "counter" and meta["world"] == "alert"
    assert any(r["asset"] == "logo" and r["reason"] == "letter avatar" for r in meta["asset_rejections"])


def test_end_card_only_on_job_alerts_and_send_line_banner(tmp_path: Path) -> None:
    redline = _scripts()["redline"]
    _reel, shots, _voice = studio.build_reel(_settings(tmp_path), _row(redline), tmp_path / "r")
    assert studio.is_close(shots[-1]) and not studio.wants_captions(shots[-1])
    assert frame_copy.send_sentence(shots[-1].line.text).startswith("Send this")
    assert frame_copy.send_sentence("Every apply link is in my bio. Save this before they close.") == "Save this before they close."
    alert = _scripts()["job_alert"]
    _reel, shots, _voice = studio.build_reel(_settings(tmp_path), _row(alert), tmp_path / "a")
    assert studio.end_card_seconds(shots[-1]) <= studio.END_CARD_MAX
    # Captions never repeat the headline on the hook shot.
    assert not studio.wants_captions(shots[0])


def test_loop_returns_to_the_frame0_composition(tmp_path: Path) -> None:
    script = _scripts()["hack"]
    reel, shots, voice = studio.build_reel(_settings(tmp_path), _row(script, extra_meta={"loop": True}), tmp_path / "l")
    first = studio.compose(shots, 0, 0.0, reel.seed).convert("L").resize((108, 192))
    last = studio.compose(shots, len(shots) - 1, voice.duration - 1 / 60, reel.seed).convert("L").resize((108, 192))
    diff = sum(abs(a - b) for a, b in zip(first.tobytes(), last.tobytes())) / (108 * 192)
    assert diff < 12


def test_fit_text_shrinks_then_rewraps_then_truncates() -> None:
    from app.media.worlds import face

    make = lambda size: face("inter", size, 800)  # noqa: E731
    fit = frame_qa.fit_text("Short line", make, 900, start=60, minimum=30)
    assert fit.size == 60 and fit.lines == ["Short line"] and not fit.truncated
    fit = frame_qa.fit_text("A somewhat longer line of text", make, 600, start=60, minimum=40, lines=1, max_lines=2)
    assert len(fit.lines) == 1 or fit.size == 40
    assert all(make(fit.size).getlength(line) <= 600 for line in fit.lines)
    fit = frame_qa.fit_text("word " * 40, make, 300, start=40, minimum=30, lines=1, max_lines=2)
    assert fit.truncated and fit.lines[-1].endswith("…") and len(fit.lines) == 2


def test_contrast_counter_and_interrupt_helpers() -> None:
    assert round(frame_qa.contrast_ratio((255, 255, 255), (0, 0, 0))) == 21
    assert frame_qa.contrast_ratio((255, 214, 10), (10, 10, 10)) > 7
    assert motion.rolled_number("61.90", 0) == "00.00"
    assert motion.rolled_number("6,500", 0.5) == "3,250"
    assert motion.rolled_number("140", 1) == "140"
    assert studio.rolled("$61.90/hr", 0) == "$00.00/hr"
    assert motion.punch_in_zoom(0) == pytest.approx(1.10) and motion.punch_in_zoom(0.2) == 1.0
    assert motion.slam(0).scale == pytest.approx(1.18) and motion.slam(0.5).scale == 1.0

    class Word:
        def __init__(self, text, start):
            self.text, self.start, self.end = text, start, start + 0.3

    class Line:
        def __init__(self, start, end, words):
            self.start, self.end, self.words = start, end, words

    lines = [Line(0, 3, [Word("Stripe", 0.2), Word("pays", 0.6), Word("$58", 1.0)]),
             Line(3, 9, [Word(w, 3 + i * 0.4) for i, w in enumerate("but most people get rejected for this one thing here today ok".split())])]
    marks = motion.plan_interrupts(lines, [{}, {}], reveals={1}, quiet=[(0, 0.8)], duration=9)
    beats = sorted([m.at for m in marks] + [3.0])
    assert all(b - a <= motion.MAX_GAP + 0.01 for a, b in zip([0.8] + beats, beats + [9]))
    assert any(m.kind == "shake" for m in marks) and any(m.kind == "flip" for m in marks)
    explicit = motion.plan_interrupts(lines, [{"interrupts": [{"at": 0.5, "kind": "shake"}]}, {}], set())
    assert any(m.kind == "shake" and m.at == 0.5 for m in explicit)


def test_asset_gates(tmp_path: Path) -> None:
    from types import SimpleNamespace

    from app.media.logos import _badge

    assert is_letter_avatar(_badge("Stripe", 210))
    real = Image.new("RGBA", (120, 120), (0, 0, 0, 0))
    real.paste((255, 255, 255, 255), (0, 0, 120, 120))
    assert not is_letter_avatar(real)
    blank = tmp_path / "blank.png"
    Image.new("RGB", (1080, 3000), (255, 255, 255)).save(blank)
    capture = SimpleNamespace(image_path=blank, title=(0, 10, 500, 40), pay=(0, 900, 300, 40), text="")
    assert capture_problem(capture).startswith("mostly blank")
    rejections: list = []
    assert not gate_capture(SimpleNamespace(image_path=blank, title=(0, 1, 2, 3), pay=None), "https://jobs.example.com/x?id=1", rejections)
    assert rejections == [{"asset": "page_capture", "host": "jobs.example.com", "reason": "pay not found"}]
    walled = SimpleNamespace(image_path=blank, title=(0, 1, 2, 3), pay=(0, 1, 2, 3), text="Please verify you are human")
    assert capture_problem(walled) == "page text: verify you are human"


def test_spotlight_dedupes_repeated_postings() -> None:
    dupes = ITEMS + [_item(40, "Stripe", "Software Engineer Intern", "$50–$56/hr"),
                     _item(41, "Stripe", "Software Engineer Intern", "$50–$56/hr"),
                     _item(42, "Stripe", "Data Science Intern", "$45–$52/hr")]
    script = formats.spotlight(records(dupes), set(), random.Random(0))
    items = [s for s in script.scenes if s["kind"] == "countdown_item"]
    keys = [(s["title"], s["pay"], s["location"]) for s in items]
    assert len(keys) == len(set(keys))


def test_job_title_and_line_role_keys_stay_apart(tmp_path: Path) -> None:
    old = {"kind": "alert_hook", "company": "Stripe", "role": "ML intern", "pay": "$58/hr"}
    new = {"kind": "alert_hook", "company": "Stripe", "role": "hook", "job_role": "ML intern", "pay": "$58/hr"}
    assert frame_copy.job_role(old) == frame_copy.job_role(new) == "ML intern"
    assert frame_copy.line_role(old) == "" and frame_copy.line_role(new) == "hook"
    assert frame_copy.headline_for("job_alert", [old]) == frame_copy.headline_for("job_alert", [new])
    alert = _scripts()["job_alert"]
    assert alert.scenes[0]["role"] == "hook" and alert.scenes[0]["job_role"]
    countdown = _scripts()["countdown"]
    _reel, shots, _voice = studio.build_reel(_settings(tmp_path), _row(countdown), tmp_path / "c")
    top = [shot.index for shot in shots if shot.kind == "countdown_item" and shot.spec.get("rank") == 1]
    assert top and set(top) <= studio.reveal_lines(shots)


def test_stand_in_sounds_until_the_renderer_plays_a_name(monkeypatch) -> None:
    import app.media.sfx as sfx

    assert studio.stand_ins([(1.0, "ding"), (2.0, "pop")]) == [(1.0, "pop")]
    assert [name for _at, name in studio.stand_ins([(0.0, "typing")])] == ["click"] * 10
    monkeypatch.setattr(sfx, "SOUNDS", {**sfx.SOUNDS, "ding": sfx.pop})
    assert studio.stand_ins([(1.0, "ding")]) == []
