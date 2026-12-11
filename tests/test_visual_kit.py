"""Visual kit v2: frame-0 hooks, worlds, starters, sound names, covers, QA helpers."""

import json
import math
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
        # Every cut is audible with today's sound renderer too: its own sound or a whoosh.
        for shot in shots[1:]:
            assert studio.cut_covered(events, shot.line.start, audible), (name, shot.index)
    assert motion.starter_sfx("counter")[-1] == (motion.COUNTER_SECONDS, "cash")
    assert motion.starter_sfx("strike") == [(0.0, "scratch"), (motion.STAMP_AT, "stamp")]


def test_cuts_with_their_own_sound_get_no_whoosh(tmp_path: Path) -> None:
    audible = studio.playable_sounds()
    whooshes = {}
    for name, script in _scripts().items():
        _reel, shots, _voice = studio.build_reel(_settings(tmp_path), _row(script), tmp_path / name)
        events = studio.sound_events(shots)
        cuts = [shot.line.start for shot in shots[1:]]
        on_cuts = [at for at, sound in events if sound == "whoosh" and at in cuts]
        whooshes[name] = len(on_cuts)
        for at in on_cuts:  # a whoosh only where the cut would otherwise be silent
            others = [(t, sound) for t, sound in events if not (t == at and sound == "whoosh")]
            assert not studio.cut_covered(others, at, audible), (name, at)
    assert whooshes["countdown"] == whooshes["spotlight"] == whooshes["pay_tiers"] == 0, whooshes
    assert whooshes["chat"] <= 1 and sum(whooshes.values()) <= 6, whooshes


def test_interrupts_keep_their_spacing(tmp_path: Path) -> None:
    for name, script in _scripts().items():
        reel, shots, voice = studio.build_reel(_settings(tmp_path), _row(script), tmp_path / name)
        cuts = [shot.line.start for shot in shots[1:]]
        marks = [mark.at for mark in reel.interrupts if mark.kind != "flip"]
        beats = sorted(set(cuts + marks))
        for a, b in zip(beats, beats[1:]):
            if a in marks or b in marks:
                assert b - a >= motion.FILL_MIN - 0.01, (name, round(a, 2), round(b, 2))
        every = sorted(set([0.0] + cuts + [mark.at for mark in reel.interrupts] + [voice.duration]))
        assert all(b - a <= motion.MAX_GAP + 0.01 for a, b in zip(every, every[1:])), name
        # A gap-filling punch only sits closer than MIN_GAP to a neighbour when it is alone in
        # a stretch too short for two such gaps (halving a long stretch made 1.3 s chains).
        on_words = {w.start for line in voice.lines for w in line.words if motion.word_kind(w.text)}
        edges = sorted(set([0.0] + cuts + marks + [voice.duration]))
        for index in range(1, len(edges) - 1):
            before, at, after = edges[index - 1], edges[index], edges[index + 1]
            if at in marks and at not in on_words and min(at - before, after - at) < motion.MIN_GAP - 0.01:
                assert after - before < 2 * motion.MIN_GAP + 0.01, (name, round(before, 2), round(at, 2), round(after, 2))


def test_gap_fills_use_the_fewest_evenly_spaced_punches() -> None:
    assert motion.fill_gap(3.0, 5.4, []) == []
    assert motion.fill_gap(0.0, 2.7, []) == [pytest.approx(1.35)]  # too short for two 1.5 s gaps: the middle
    # 5.3 s needs two punches, not the four 1.3 s gaps that repeated halving made.
    assert [round(t, 2) for t in motion.fill_gap(5.98, 11.28, [])] == [7.75, 9.51]
    words = [6.5 + 0.37 * i for i in range(14)]
    snapped = motion.fill_gap(5.98, 11.28, words)
    assert all(t in words for t in snapped)  # lands on spoken words when they are close enough
    rng = random.Random(4)
    for _ in range(300):
        a = rng.uniform(0, 20)
        b = a + rng.uniform(2.51, 14)
        words = sorted(rng.uniform(a, b) for _ in range(rng.randint(0, 40)))
        times = motion.fill_gap(a, b, words, quiet=[(0.0, 1.0)])
        edges = [a] + times + [b]
        gaps = [y - x for x, y in zip(edges, edges[1:])]
        assert len(times) == int(-(-(b - a) // motion.MAX_GAP)) - 1 or (b - a) % motion.MAX_GAP < 1e-6
        assert max(gaps) <= motion.MAX_GAP + 1e-6, (a, b, gaps)
        assert min(gaps) >= min(motion.MIN_GAP, (b - a) / 2) - 1e-6, (a, b, gaps)


def test_frame0_starter_experiment_renders_every_value(tmp_path: Path) -> None:
    for name, script in _scripts().items():
        options = frame_copy.starters_for(name)
        assert options[0] == frame_copy.FORMAT_STARTERS[name] and "slam" in options
        for starter in options:
            row = _row(script, extra_meta={"variant": {"frame0_starter": starter}})
            reel, shots, _voice = studio.build_reel(_settings(tmp_path), row, tmp_path / f"{name}-{starter}")
            assert reel.starter == starter, (name, starter)
            _frame, check = studio.check_frame0(shots, reel.seed)
            assert check["passed"], (name, starter, check)
            heads = [r for r in shots[0].assets["qa_records"] if r.role == "headline"]
            assert "…" not in " ".join(heads[0].lines), (name, starter, heads[0].lines)
        # A value the hook cannot play (or an unknown one) renders the format's own starter.
        for wanted in ({"counter", "strike", "react"} - set(options)) | {"explode"}:
            row = _row(script, extra_meta={"variant": {"frame0_starter": wanted}})
            reel, _shots, _voice = studio.build_reel(_settings(tmp_path), row, tmp_path / f"{name}-x")
            assert reel.starter == options[0], (name, wanted)
    chat = _scripts()["chat"]
    row = _row(chat, lines=chat.lines[:2], extra_meta={"variant": {"frame0_starter": "slam"}})
    meta = studio.render_studio(_settings(tmp_path), row, tmp_path / "chat-slam").metadata
    assert meta["frame0_starter"] == "slam" and meta["frame0_check"]["passed"]


def test_slammed_headline_keeps_clear_of_the_proof(tmp_path: Path) -> None:
    scripts = _scripts()
    for name in ("countdown", "pay_tiers", "hack", "redline", "chat", "job_alert"):
        row = _row(scripts[name], extra_meta={"variant": {"frame0_starter": "slam"}})
        reel, shots, _voice = studio.build_reel(_settings(tmp_path), row, tmp_path / name)
        for step in range(12):
            with frame_qa.recording() as recorder:
                studio.compose(shots, 0, step * 0.025, reel.seed)
            head = max(r.box[3] for r in recorder.records if r.role == "headline")
            proof = min(r.box[1] for r in recorder.records if r.role == "proof")
            assert proof - head >= studio.SLAM_GAP - 1, (name, step, proof - head)


def test_long_hook_text_is_fitted_not_clipped(tmp_path: Path) -> None:
    scripts = _scripts()
    hack, chat = scripts["hack"], scripts["chat"]
    long_link = [dict(scene, after=scene["before"] + "&" + "x" * 400) for scene in hack.scenes]
    long_question = [dict(scene, question="Tell me about a time you had to deal with a really difficult teammate "
                                          "who would not cooperate on anything at all and how you handled it?")
                     for scene in chat.scenes]
    for name, script, scenes in (("hack", hack, long_link), ("chat", chat, long_question)):
        reel, shots, _voice = studio.build_reel(_settings(tmp_path), _row(script, scenes), tmp_path / name)
        _frame, check = studio.check_frame0(shots, reel.seed)
        assert check["passed"], (name, check)
    chip, _size = studio._trick_chip("&" + "x" * 400)
    assert chip.width <= studio.TRICK_WIDTH + 60 and chip.height < 160
    link, _cursor = studio._url_block("x" * 900, [(0, 900)], 690, size=34)
    assert link.height <= studio.URL_LINES * 60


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


def test_send_banner_stays_in_the_safe_zone_and_clear_of_the_pill(tmp_path: Path) -> None:
    for world in ("classic", "alert", "paper", "phone"):
        tile = studio._banner_tile(world, "Send this to the one friend who is still looking for a summer internship.")
        assert tile.width <= 2 * (940 - studio.CX), world
        assert studio.BANNER_Y + tile.height / 2 <= 1500, world
    alert = _scripts()["job_alert"]
    _reel, shots, voice = studio.build_reel(_settings(tmp_path), _row(alert), tmp_path / "a")
    with frame_qa.recording() as recorder:
        studio.compose(shots, len(shots) - 1, voice.duration - 0.05, 0)
    banner = [r.box for r in recorder.records if r.role == "banner"]
    pills = [r.box for r in recorder.records if r.role == "label"]
    assert banner and pills
    assert 60 <= banner[0][0] and banner[0][2] <= 940
    assert banner[0][1] - max(box[3] for box in pills) >= 24


def test_spotlight_ends_on_its_strongest_number(tmp_path: Path) -> None:
    scripts = _scripts()
    _reel, shots, _voice = studio.build_reel(_settings(tmp_path), _row(scripts["spotlight"]), tmp_path / "s")
    assert studio.payoff_source(shots[-1]) is shots[0]
    _reel, shots, _voice = studio.build_reel(_settings(tmp_path), _row(scripts["redline"]), tmp_path / "r")
    assert studio.payoff_source(shots[-1]) is shots[-2]


def test_tip_formats_take_frame0_copy_from_the_library_item() -> None:
    from app.writing.libraries import CHATS, HACKS, REDLINES

    rng = random.Random(3)
    for name, library, build in (("redline", REDLINES, formats.redline), ("chat", CHATS, formats.chat),
                                 ("hack", HACKS, formats.hack)):
        heads, covers = [], []
        for index, item in enumerate(library):
            first = build(index, rng).scenes[0]
            assert first["headline"] == item["headline"] and first["cover_text"] == item["cover_text"]
            assert 2 <= len(item["headline"].split()) <= 6 and len(item["cover_text"].split()) <= 4
            starters = frame_copy.starters_for(name)
            for starter in starters:  # renders whole, at 120 px or more, in two lines at most
                _tile, _ink, size, lines, _c, _p = studio.headline_art(frame_copy.FORMAT_WORLDS[name], item["headline"], starter)
                assert size >= 120 and len(lines) <= 2 and "…" not in " ".join(lines), (name, index, starter, lines)
            _tile, _ink, size, lines, _c, _p = studio.headline_art(frame_copy.FORMAT_WORLDS[name], item["cover_text"], "", True)
            assert size >= 120 and "…" not in " ".join(lines), (name, index, lines)
            if name == "chat":  # the cover keeps the question bubble, so its words never repeat it
                assert item["cover_text"].lower().rstrip("?") not in item["question"].lower()
            heads.append(item["headline"])
            covers.append(item["cover_text"])
        assert len(set(heads)) == len(heads) and len(set(covers)) == len(covers), name
    # Grown items without their own copy fall back to their data, never to the question.
    grown = {"hook": "Fix this one.", "weak": "Worked on the backend.", "strong": "Cut API latency 40%.", "why": "Numbers."}
    assert formats.redline(0, rng, item=grown, key="g1").scenes[0]["headline"] == "'Worked on'?"
    asked = {"hook": "Answer this.", "question": "What's your biggest weakness?", "bad": "None.", "good": "x", "why": "y"}
    first = formats.chat(0, rng, item=asked, key="g2").scenes[0]
    assert first["headline"] == "'Biggest weakness?'" and "weakness" not in first["cover_text"].lower()


def test_redline_pen_loops_clear_the_words() -> None:
    from app.writing.libraries import REDLINES

    def inside(point, box, margin=2.0):
        return box[0] - margin < point[0] < box[2] + margin and box[1] - margin < point[1] < box[3] + margin

    looped = 0
    for item in REDLINES:
        tile, words = studio._closeup_tile(item["weak"])
        for span in studio.vague_spans(item["weak"]):
            for box, pads, others in studio._mark_boxes(words, span):
                points = studio.pen_loop(box, 1.0, pads, others)
                looped += 1
                # On the card, around the phrase (an ellipse cut through its first and last
                # letters), and clear of every other word (a 26 px pad ran into the next one).
                assert all(8 <= x <= tile.width - 8 and 0 <= y <= tile.height for x, y in points), item["weak"]
                assert not any(inside(p, box) for p in points), (item["weak"], span)
                for start, end, other in words:
                    if not (start < span[1] and end > span[0]):
                        assert not any(inside(p, other) for p in points), (item["weak"], span, item["weak"][start:end])
                xs, ys = [x for x, _ in points], [y for _, y in points]
                assert min(xs) < box[0] and max(xs) > box[2] and min(ys) < box[1] and max(ys) > box[3]
    assert looped >= len(REDLINES)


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


def _posting_image(path: Path) -> tuple[Path, int]:
    """A legible posting shaped like a real capture that the old tile metric dropped
    (Coinbase, 48% "blank"): a narrow text column, short lines, paragraph gaps and
    the pay on a line of its own. Returns the image path and the pay line's y."""

    from PIL import ImageDraw

    from app.media.worlds import face

    image = Image.new("RGB", (1080, 3200), (255, 255, 255))
    draw = ImageDraw.Draw(image)
    body, bold = face("inter", 40, 400), face("inter", 40, 700)
    paragraphs = [["Utilizes generative AI responsibly,", "maintaining human oversight to deliver", "measurable improvements."],
                  ["Position ID: P78056"], ["#LI-Hybrid"],
                  ["Pay Transparency Notice: Depending on", "your work location, the target hourly", "rate can range as detailed below."],
                  ["Hourly Rate:", "$40-$45 USD"], ["Disclosures"],
                  ["Application Limit: Candidates may", "submit up to 3 applications."],
                  ["Equal Opportunity Employer: all", "qualified applicants will receive", "consideration for employment."]]
    y, pay_y = 300, 0
    for _round in range(3):
        for lines in paragraphs:
            for line in lines:
                if line.startswith("$40"):
                    pay_y = pay_y or y
                draw.text((80, y), line, font=bold if line.endswith(":") else body, fill=(30, 30, 30))
                y += 64
            y += 48
    image.save(path)
    return path, pay_y


def _capture(path: Path, pay_y: int = 1068, **extra):
    from app.media.page_capture import PageCapture

    values = dict(image_path=path, height=3200, title=(80, 300, 860, 60), pay=(80, pay_y, 300, 50))
    values.update(extra)
    return PageCapture(**values)


def test_asset_gates(tmp_path: Path) -> None:
    from app.media.asset_gates import BLANK_SHARE, blank_share
    from app.media.logos import _badge

    assert is_letter_avatar(_badge("Stripe", 210))
    real = Image.new("RGBA", (120, 120), (0, 0, 0, 0))
    real.paste((255, 255, 255, 255), (0, 0, 120, 120))
    assert not is_letter_avatar(real)
    # A sparse but real posting passes; an empty page does not.
    posting, pay_y = _posting_image(tmp_path / "posting.png")
    with Image.open(posting) as image:
        assert blank_share(image, pay_y - 960, 1920) < BLANK_SHARE / 2
    assert capture_problem(_capture(posting, pay_y, text="software engineer intern | example co careers")) == ""
    blank = tmp_path / "blank.png"
    Image.new("RGB", (1080, 3000), (255, 255, 255)).save(blank)
    assert capture_problem(_capture(blank, 900, height=3000)).startswith("mostly blank")
    rejections: list = []
    assert not gate_capture(_capture(posting, pay_y, pay=None), "https://jobs.example.com/x?id=1", rejections)
    assert rejections == [{"asset": "page_capture", "host": "jobs.example.com", "reason": "pay not found"}]
    # Error pages and walls are named by the title, heading or what is pinned over the page;
    # the posting body (cookie policy links, sign-in links, req ids) never drops a capture.
    def problem(**text):
        return capture_problem(_capture(posting, pay_y, **text))

    assert problem(text="attention required! | cloudflare | sorry, you have been blocked") == "page title: attention required"
    assert problem(text="502 bad gateway").startswith("page title:")
    assert problem(text="software engineer intern (req 502) | example co careers") == ""
    # Whole words only: "design intern" is not "sign in", "blog intern" is not "log in".
    assert problem(text="product design intern | example co") == ""
    assert problem(text="blog internship, catalog team | example co") == ""
    assert problem(overlay_text="we use cookies. accept all | reject").startswith("overlay: ")
    assert problem(overlay_text="accept all cookies to continue").startswith("overlay: accept all")
    assert problem(overlay_text="sign in to see the full posting") == "overlay: sign in"


def test_logo_rejections_are_logged_once_per_company(tmp_path: Path) -> None:
    script = _scripts()["pay_tiers"]
    reel, shots, _voice = studio.build_reel(_settings(tmp_path), _row(script), tmp_path / "t")
    companies = {member["company"] for row in script.scenes[0]["rows"] for member in row["members"]}
    logged = [entry["company"] for entry in reel.rejections if entry["asset"] == "logo"]
    assert sorted(logged) == sorted(companies)  # offline: every logo is a letter avatar, each logged once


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

    # Voice v2's renderer plays every contract name, so nothing gets a stand-in (no doubled sounds).
    assert studio.stand_ins([(1.0, "ding"), (2.0, "typing"), (3.0, "cash")]) == []
    # A renderer that only plays the three basic sounds gets stand-ins.
    monkeypatch.setattr(sfx, "SOUND_NAMES", (), raising=False)
    monkeypatch.setattr(sfx, "SOUNDS", {name: sfx.SOUNDS[name] for name in ("whoosh", "pop", "click")})
    assert studio.stand_ins([(1.0, "ding"), (2.0, "pop")]) == [(1.0, "pop")]
    assert [name for _at, name in studio.stand_ins([(0.0, "typing")])] == ["click"] * 10
    monkeypatch.setattr(sfx, "SOUNDS", {**sfx.SOUNDS, "ding": sfx.pop})
    assert studio.stand_ins([(1.0, "ding")]) == []


def test_studio_fonts_stay_out_of_the_card_renderers_folder() -> None:
    from app.media import image_scene_builder, worlds

    repo = Path(__file__).resolve().parents[1]
    settings = Settings(assets_dir=repo / "assets")
    assert Path(image_scene_builder._font(settings, 60).path).name == "Montserrat-Variable.ttf"
    assert Path(worlds.face("anton", 100).path).name == "Anton-Regular.ttf"
    for family in ("inter", "newsreader"):
        assert Path(worlds.face(family, 100, 700).path).parent == worlds.FONT_DIR


def test_legacy_paths_draw_the_settings_handle_only(tmp_path: Path, monkeypatch) -> None:
    from PIL import ImageDraw

    from app.media import reel_renderer

    assert reel_renderer._brand_handle(Settings(brand_handle="")) == ""
    assert reel_renderer._brand_handle(Settings(brand_handle="careerstacked")) == "@careerstacked"
    drawn: list[str] = []
    original = ImageDraw.ImageDraw.text

    def spy(self, xy, text, *args, **kwargs):
        drawn.append(str(text))
        return original(self, xy, text, *args, **kwargs)

    monkeypatch.setattr(ImageDraw.ImageDraw, "text", spy)
    jobs = [{"kind": "job", "company": name, "role": "Software Engineer Intern", "location": "New York, NY",
             "pay": "$45-$55/hr", "url": "https://example.com/j"} for name in ("Stripe", "Figma")]
    row = {"id": 5, "category": "jobs_roundup", "full_script": "2 tech internships open right now.\nSave this.",
           "metadata_json": json.dumps({"scenes": [{"kind": "roundup_cover", "roles": "internships",
                                                    "companies": ["Stripe", "Figma"]}] + jobs})}
    reel_renderer.render_carousel(_settings(tmp_path, brand_handle=""), row, tmp_path / "carousel")
    assert drawn and not any("@" in text for text in drawn)


def test_non_finite_interrupt_and_sound_times_are_skipped_not_fatal() -> None:
    # json.loads accepts NaN and Infinity, and float() accepts "inf": none may fail a render.
    class Word:
        def __init__(self, text, start):
            self.text, self.start, self.end = text, start, start + 0.3

    class Line:
        def __init__(self, start, end, words):
            self.start, self.end, self.words = start, end, words

    lines = [Line(0, 3, [Word("Stripe", 0.2), Word("pays", 0.6)]), Line(3, 6, [Word("more", 3.2)])]
    specs = [{"interrupts": [{"at": float("nan"), "kind": "shake"}, {"at": "inf", "kind": "punch"},
                             {"at": 1e9, "kind": "flip"}]}, {}]
    marks = motion.plan_interrupts(lines, specs, set(), duration=6)
    assert all(math.isfinite(m.at) and 0 <= m.at <= 6 for m in marks)
    assert any(m.kind == "flip" and m.at == 3.0 for m in marks)  # 1e9 is clamped to its line
    assert not any(m.kind == "shake" for m in marks)  # the NaN mark is dropped, not placed


def test_page_captures_are_off_by_default() -> None:
    from app.config import Settings

    assert Settings().capture_postings is False
