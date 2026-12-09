import itertools
import statistics
import time

import pytest
from PIL import Image

from app.media import mascot as M
from app.media.voice import TimedWord


def _opaque_box(image: Image.Image, threshold: int = 8) -> tuple[int, int, int, int] | None:
    return image.getchannel("A").point(lambda a: 255 if a > threshold else 0).getbbox()


def test_every_expression_mouth_and_prop_renders_a_transparent_sticker() -> None:
    mascot = M.Mascot(cache_size=0)
    scale = 0.2
    size = M.Mascot.size(scale)
    for expression, mouth, prop in itertools.product(M.EXPRESSIONS, M.MOUTHS, M.PROPS):
        image = mascot.render(expression, mouth=mouth, prop=prop, scale=scale)
        assert image.mode == "RGBA" and image.size == size, (expression, mouth, prop)
        alpha = image.getchannel("A")
        w, h = size
        assert [alpha.getpixel(p) for p in ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1))] == [0, 0, 0, 0]
        box = alpha.getbbox()
        assert box and box[0] > 0 and box[1] > 0 and box[2] < w and box[3] < h, (expression, mouth, prop, box)


def test_full_scale_pose_size_and_flags() -> None:
    mascot = M.Mascot(cache_size=0)
    plain = mascot.render()
    assert plain.size == (600, 700) and M.Mascot.feet(1.0) == M.FEET_POINT
    box = _opaque_box(plain)
    assert box[3] - box[1] > 560  # the character fills most of the 700 px height
    flagged = mascot.render(sweat=True, tears=True)
    assert flagged.size == plain.size and flagged.tobytes() != plain.tobytes()
    assert mascot.render(blink=1.0).tobytes() != plain.tobytes()
    assert mascot.render(look=(1.0, 0.0)).tobytes() != plain.tobytes()


def test_expressions_and_mouths_look_different() -> None:
    mascot = M.Mascot(cache_size=0)
    faces = {expression: mascot.render(expression, scale=0.3).tobytes() for expression in M.EXPRESSIONS}
    assert len(set(faces.values())) == len(M.EXPRESSIONS)
    mouths = {mouth: mascot.render(mouth=mouth, scale=0.3).tobytes() for mouth in M.MOUTHS}
    assert len(set(mouths.values())) == len(M.MOUTHS)


def test_standard_placement_stays_in_the_lower_left_box() -> None:
    mascot = M.Mascot(cache_size=0)
    x0, y0, x1, y1 = M.STANDARD_BOX
    for expression in M.EXPRESSIONS:
        frame = Image.new("RGBA", (1080, 1920), (0, 0, 0, 0))
        M.draw_mascot(frame, 0.0, expression=expression, mascot=mascot)
        box = _opaque_box(frame, 100)  # the sticker, not its faint drop shadow
        assert box[0] >= x0 - 12 and box[2] <= x1 + 12, (expression, box)
        assert box[1] >= y0 - 20 and box[3] <= y1 + 16, (expression, box)


def test_render_is_deterministic() -> None:
    a = M.Mascot(cache_size=0).render("crying", mouth="wide", prop="resume", blink=0.5, look=(0.3, -0.2), scale=0.5)
    b = M.Mascot(cache_size=0).render("crying", mouth="wide", prop="resume", blink=0.5, look=(0.3, -0.2), scale=0.5)
    assert a.tobytes() == b.tobytes()


def test_render_rejects_unknown_names_but_draw_mascot_is_lenient() -> None:
    mascot = M.Mascot(cache_size=0)
    for kwargs in ({"expression": "furious"}, {"mouth": "grin"}, {"prop": "skateboard"}, {"scale": 0.0}):
        with pytest.raises(ValueError):
            mascot.render(**kwargs)
    rgb = Image.new("RGB", (1080, 1920), (246, 241, 231))
    rgba = Image.new("RGBA", (1080, 1920), (10, 10, 10, 255))
    for frame in (rgb, rgba):
        before = frame.copy()
        M.draw_mascot(frame, 1.0, expression="Surprised", prop="skateboard", mascot=mascot, pop_at=0.95)
        assert frame.mode == before.mode and frame.getpixel((20, 20)) == before.getpixel((20, 20))
        assert frame.crop(M.STANDARD_BOX).tobytes() != before.crop(M.STANDARD_BOX).tobytes()


def test_draw_mascot_clips_placements_off_any_edge() -> None:
    mascot = M.Mascot()
    pad = 900
    placements = [(-400, 1400), (-196, 1400), (-60, 1400), (1050, 1400), (1500, 1400), (300, -900), (300, -200), (300, 300),
                  (300, 1950), (300, 2700), (-300, -300), (1300, 2500)]
    for mode, fill in (("RGBA", (10, 10, 10, 255)), ("RGB", (246, 241, 231))):
        for feet in placements:
            frame = Image.new(mode, (1080, 1920), fill)
            M.draw_mascot(frame, 0.4, feet=feet, mascot=mascot, pop_at=0.35)
            # Same pixels as drawing on a canvas big enough to hold the whole sticker, then cropping.
            canvas = Image.new(mode, (1080 + 2 * pad, 1920 + 2 * pad), fill)
            M.draw_mascot(canvas, 0.4, feet=(feet[0] + pad, feet[1] + pad), mascot=mascot, pop_at=0.35)
            assert frame.tobytes() == canvas.crop((pad, pad, pad + 1080, pad + 1920)).tobytes(), (mode, feet)
    # A slide-in from off the left edge renders every frame.
    frame = Image.new("RGBA", (1080, 1920), (10, 10, 10, 255))
    for i in range(12):
        u = 1 - (1 - i / 11) ** 3
        M.draw_mascot(frame, i / 30, feet=(-260 + 560 * u, 1400), mascot=mascot)


def test_resolve_expression_and_palette() -> None:
    assert M.resolve_expression("side-eye") == "side_eye" and M.resolve_expression("Side Eye") == "side_eye"
    assert M.resolve_expression("Surprised") == "shocked"
    assert M.resolve_expression("dead inside") == "dead_inside" and M.resolve_expression("dead-inside") == "dead_inside"
    assert M.resolve_expression(" DEAD_INSIDE ") == "dead_inside"
    assert M.resolve_expression("no such face") == "neutral" and M.resolve_expression(None) == "neutral"
    assert M.resolve_prop("Laptop") == "laptop" and M.resolve_prop(" phone ") == "phone" and M.resolve_prop("CV") == "resume"
    assert M.resolve_prop("skateboard") is None and M.resolve_prop(None) is None and M.resolve_prop("") is None
    mascot = M.Mascot()
    frames = {}
    for prop in ("Laptop", None):
        frame = Image.new("RGB", (1080, 1920), (246, 241, 231))
        M.draw_mascot(frame, 0.0, prop=prop, look=None, seed=None, mascot=mascot)
        frames[prop] = frame.tobytes()
    assert frames["Laptop"] != frames[None]
    custom = M.resolve_palette({"hoodie": [20, 160, 120]})
    assert custom.hoodie == (20, 160, 120) and custom.hoodie_shade != M.Palette().hoodie_shade
    assert M.resolve_palette("mint") is M.PALETTES["mint"] and M.resolve_palette(None) == M.Palette()
    with pytest.raises(ValueError):
        M.resolve_palette("neon")
    with pytest.raises(ValueError):
        M.resolve_palette({"cape": (1, 2, 3)})
    assert M.Mascot("mint").render(scale=0.3).tobytes() != M.Mascot().render(scale=0.3).tobytes()


def _words(*spec: tuple[str, float, float]) -> list[TimedWord]:
    return [TimedWord(text, start, end) for text, start, end in spec]


def _runs(states: list[str]) -> int:
    """Number of mouth openings: runs of frames that are not closed."""

    return sum(1 for i, s in enumerate(states) if s != "closed" and (i == 0 or states[i - 1] == "closed"))


def test_mouth_is_closed_outside_words_and_in_pauses() -> None:
    words = _words(("Wait,", 0.1, 0.6), ("they", 0.6, 0.8), ("paid", 0.8, 1.1), ("how", 1.5, 1.7), ("much?", 1.7, 2.3))
    for t in (0.0, 0.05, 1.2, 1.4, 2.35, 3.0):  # before, in the gap, after
        assert M.mouth_at(t, words) == "closed"
    assert M.mouth_at(0.58, words) == "closed"  # the pause after "Wait,"
    assert M.mouth_at(2.25, words) == "closed"  # the pause after "much?"
    states = [M.mouth_at(i / 1000, words) for i in range(2400)]
    assert set(states) <= set(M.MOUTHS) and len(set(states)) >= 4
    for word in words:
        inside = states[int(word.start * 1000) + 1:int(word.end * 1000) - 1]
        assert any(state != "closed" for state in inside), word.text
    assert "o" in states[1500:1700]  # "how" rounds the lips


def test_mouth_flaps_about_once_per_syllable() -> None:
    for text, syllables in (("intern", 2), ("interview", 3), ("opportunity", 5), ("cool", 1)):
        words = _words((text, 0.0, 0.2 * syllables + 0.1))
        states = [M.mouth_at(i / 1000, words) for i in range(int(words[0].end * 1000))]
        assert _runs(states) == syllables, (text, _runs(states))
    # Very fast speech is capped near 11 flaps a second.
    fast = _words(("incomprehensibility", 0.0, 0.36))
    assert _runs([M.mouth_at(i / 1000, fast) for i in range(360)]) <= 4
    # Numbers and money still move the mouth more than once.
    money = _words(("$185k", 0.0, 0.9))
    assert _runs([M.mouth_at(i / 1000, money) for i in range(900)]) >= 3


def test_blinks_every_few_seconds_and_briefly() -> None:
    for seed in range(5):
        assert M.blink_at(0.0, seed) == 0.0
        samples = [M.blink_at(i / 1000, seed) for i in range(60_000)]
        assert max(samples) == 1.0
        starts = [i / 1000 for i in range(1, len(samples)) if samples[i] > 0 and samples[i - 1] == 0]
        assert 0.9 <= starts[0] <= 2.2
        gaps = [b - a for a, b in zip(starts, starts[1:])]
        assert all(0.25 <= g <= 0.28 or 2.49 <= g <= 4.01 for g in gaps), gaps
        assert sum(1 for g in gaps if g > 1) >= 12  # roughly every 2.5-4 s over a minute
        closed_ms = [sum(1 for v in samples[int(s * 1000):int(s * 1000) + 200] if v > 0) for s in starts]
        assert all(100 <= ms <= 125 for ms in closed_ms), closed_ms
    assert [M.blink_at(t, 7) for t in (1.0, 2.0, 3.3)] == [M.blink_at(t, 7) for t in (1.0, 2.0, 3.3)]
    # A format can pin the first blink, e.g. 250 ms in for a reaction opener.
    assert M.blink_at(0.2, 3, first=0.25) == 0.0 and M.blink_at(0.31, 3, first=0.25) == 1.0


def test_idle_bob_and_reaction_pop() -> None:
    bob = [M.idle_offset(i / 30) for i in range(300)]
    assert max(bob) <= 4.0 and min(bob) >= -4.0 and max(bob) > 3.9 and min(bob) < -3.9
    assert M.pop_scale(-0.1) == M.pop_scale(0.0) == M.pop_scale(0.2) == M.pop_scale(1.0) == 1.0
    curve = [M.pop_scale(i / 1000) for i in range(201)]
    peak = max(curve)
    assert abs(peak - 1.06) < 0.002
    top = curve.index(peak)
    assert 40 <= top <= 110
    assert all(a <= b + 1e-9 for a, b in zip(curve[:top], curve[1:top + 1]))
    assert all(a >= b - 1e-9 for a, b in zip(curve[top:], curve[top + 1:]))


def test_pose_cache_is_fast_bounded_and_returns_copies() -> None:
    mascot = M.Mascot(cache_size=3)
    first = mascot.render("happy", mouth="open", scale=0.65)
    first.putpixel((0, 0), (255, 0, 0, 255))  # callers may modify what they get back
    timings = []
    for _ in range(20):
        start = time.perf_counter()
        again = mascot.render("happy", mouth="open", scale=0.65)
        timings.append(time.perf_counter() - start)
    assert again.getpixel((0, 0))[3] == 0
    info = mascot.cache_info()
    assert info["hits"] == 20 and info["misses"] == 1 and info["poses"] == 1
    assert statistics.median(timings) < 0.02  # well under 5 ms on a laptop; lenient for CI
    for mouth in ("closed", "small", "wide", "o"):
        mascot.render("happy", mouth=mouth, scale=0.65)
    assert mascot.cache_info()["poses"] == 3
    fresh = M.Mascot(cache_size=0)
    fresh.render(scale=1.0)  # warm up imports and lookup tables
    start = time.perf_counter()
    fresh.render("shocked", mouth="wide", prop="phone", scale=1.0)
    assert time.perf_counter() - start < 0.3  # about 30-45 ms on a laptop; lenient for CI


def test_draw_mascot_lip_syncs_and_blinks_through_the_cache() -> None:
    mascot = M.Mascot()
    words = _words(("Wait,", 0.0, 0.5), ("what?", 0.5, 1.0))
    frames = []
    for i in range(60):
        frame = Image.new("RGBA", (1080, 1920), (246, 241, 231, 255))
        M.draw_mascot(frame, i / 30, words=words, expression="shocked", seed=3, mascot=mascot, pop_at=0.0)
        frames.append(frame.crop(M.STANDARD_BOX).tobytes())
    assert len(set(frames)) > 5  # the mouth and the bob move
    info = mascot.cache_info()
    assert info["misses"] < 25 and info["hits"] > 35  # repeated poses come from the cache
