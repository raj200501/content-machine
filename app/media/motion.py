"""Motion for studio reels: easing, the four frame-0 starters, the global
punch-in and pattern interrupts, plus the sound events they imply.

Timings follow the creative spec (change 1 and change 10):

- slam     tension line at scale 1.18, tilted 2 degrees; back_out to 1.0 over
           180 ms with a +-8 px screen shake (2 cycles in 150 ms). Sound: thud.
- counter  "$00/hr" rolls to the real value with ease_out over 600 ms.
           Sound: a tick every 50 ms, then the cash register on landing.
- strike   the wrong line is fully visible; a red marker strike draws across in
           250 ms and a stamp lands at 350 ms. Sound: scratch, then stamp.
- react    a notification or chat bubble already 70% in pops to full size in
           160 ms (back_out). Sound: notify (phone buzz).

Every reel also opens with a 1.10 -> 1.00 punch-in over 200 ms, and keeps a
pattern interrupt (zoom punch, colour flip or shake) every 1.5-2.5 s.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass

# Sound names the audio package synthesizes (CONTRACTS.md section 3). Unknown names
# render as silence there, but the studio only ever emits names from this list.
SFX_NAMES = (
    "whoosh", "pop", "click", "tick", "cash", "buzzer", "ding", "scratch", "rejection",
    "siren", "stamp", "thud", "swoosh", "notify", "typing", "riser", "boom",
)
STARTERS = ("slam", "counter", "strike", "react")
INTERRUPT_KINDS = ("punch", "flip", "shake")

# ------------------------------------------------------------------ easing --


def clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, value))


def ease_out(value: float) -> float:
    value = clamp(value)
    return 1 - (1 - value) ** 3


def ease_in_out(value: float) -> float:
    value = clamp(value)
    return 3 * value**2 - 2 * value**3


def back_out(value: float) -> float:
    """Overshoot then settle: the 'pop'."""

    value = clamp(value)
    c = 1.70158
    return 1 + (c + 1) * (value - 1) ** 3 + c * (value - 1) ** 2


def progress(u: float, start: float, duration: float) -> float:
    return clamp((u - start) / duration) if duration > 0 else (1.0 if u >= start else 0.0)


# ---------------------------------------------------------------- punch-in --

PUNCH_IN = 1.10
PUNCH_IN_SECONDS = 0.20
ZOOM_CENTER = (520.0, 960.0)  # visual centre, left of Instagram's buttons


def punch_in_zoom(t: float) -> float:
    """Global zoom for the opening frames: 1.10 at t=0, 1.00 by 0.20 s."""

    if t >= PUNCH_IN_SECONDS:
        return 1.0
    return 1.0 + (PUNCH_IN - 1.0) * (1.0 - ease_out(t / PUNCH_IN_SECONDS))


def to_frame(point: tuple[float, float], zoom: float, center: tuple[float, float] = ZOOM_CENTER) -> tuple[float, float]:
    """Where a point drawn on the base canvas lands after a zoom about the centre."""

    return center[0] + (point[0] - center[0]) * zoom, center[1] + (point[1] - center[1]) * zoom


# ---------------------------------------------------------------- starters --

SLAM_SCALE = 1.18
SLAM_TILT = 2.0  # degrees, counter-clockwise (CSS rotate(-2deg))
SLAM_SECONDS = 0.18
SLAM_SHAKE_PX = 8.0
SLAM_SHAKE_SECONDS = 0.15
COUNTER_SECONDS = 0.60
TICK_SECONDS = 0.05
STRIKE_SECONDS = 0.25
STAMP_AT = 0.35
STAMP_SECONDS = 0.12
REACT_FROM = 0.70
REACT_SECONDS = 0.16
REACT_BLINK_AT = 0.25

# When each starter's composition has settled: the thumbnail and cover use this
# moment, never a half-rolled number.
SETTLED_MS = {"slam": 260, "counter": 700, "strike": 560, "react": 320}


@dataclass(frozen=True)
class SlamState:
    scale: float
    tilt: float  # degrees, counter-clockwise
    shake: float  # px, horizontal screen offset


def slam(u: float) -> SlamState:
    if u >= SLAM_SECONDS:
        scale, tilt = 1.0, 0.0
    else:
        k = back_out(u / SLAM_SECONDS)
        scale = SLAM_SCALE - (SLAM_SCALE - 1.0) * k
        tilt = SLAM_TILT * (1.0 - ease_out(u / SLAM_SECONDS))
    shake = 0.0
    if 0 < u < SLAM_SHAKE_SECONDS:
        decay = 1.0 - u / SLAM_SHAKE_SECONDS
        shake = SLAM_SHAKE_PX * decay * math.sin(2 * math.pi * 2 * u / SLAM_SHAKE_SECONDS)
    return SlamState(scale, tilt, shake)


MONEY = re.compile(r"^(?P<pre>[^\d]*?)(?P<num>\d[\d,]*(?:\.\d+)?)(?P<post>.*)$")


def split_money(text: str) -> tuple[str, str, str]:
    """'$61.90/hr' -> ('$', '61.90', '/hr'); text without digits -> (text, '', '')."""

    match = MONEY.match(str(text or "").strip())
    if not match:
        return str(text or ""), "", ""
    return match.group("pre"), match.group("num"), match.group("post")


def rolled_number(number: str, k: float) -> str:
    """The number at fraction k of its roll, keeping its exact digit layout.

    '61.90' at k=0 is '00.00'; '6,500' at 0.5 is '3,250'. Same width every
    frame, so the digits never jump around.
    """

    if not number:
        return number
    digits = number.replace(",", "")
    decimals = len(digits.split(".")[1]) if "." in digits else 0
    try:
        target = float(digits)
    except ValueError:
        return number
    value = target * clamp(k)
    if k >= 1:
        value = target
    text = f"{value:.{decimals}f}"
    whole, _, frac = text.partition(".")
    whole_target = digits.split(".")[0]
    whole = whole.zfill(len(whole_target))[-len(whole_target):]
    # Re-insert the thousands separators where the target has them.
    out, count = [], 0
    pattern = number.split(".")[0]
    source = list(whole)
    for char in reversed(pattern):
        if char == ",":
            out.append(",")
        else:
            out.append(source[len(source) - 1 - count] if count < len(source) else "0")
            count += 1
    rolled = "".join(reversed(out))
    return f"{rolled}.{frac}" if decimals else rolled


def counter_fraction(u: float) -> float:
    return 1.0 if u >= COUNTER_SECONDS else ease_out(max(u, 0.0) / COUNTER_SECONDS)


def strike_fraction(u: float) -> float:
    return ease_out(max(u, 0.0) / STRIKE_SECONDS) if u < STRIKE_SECONDS else 1.0


def stamp_scale(u: float) -> float:
    """0 before the stamp lands; then 1.7 -> 1.0 with a little overshoot."""

    if u < STAMP_AT:
        return 0.0
    k = back_out((u - STAMP_AT) / STAMP_SECONDS)
    return 1.7 - 0.7 * k


def react_scale(u: float) -> float:
    if u >= REACT_SECONDS:
        return 1.0
    return REACT_FROM + (1.0 - REACT_FROM) * back_out(max(u, 0.0) / REACT_SECONDS)


def starter_sfx(starter: str, start: float = 0.0) -> list[tuple[float, str]]:
    """Sound events for a starter that begins at `start` seconds."""

    if starter == "slam":
        return [(start, "thud")]
    if starter == "counter":
        ticks = [(start + i * TICK_SECONDS, "tick") for i in range(int(COUNTER_SECONDS / TICK_SECONDS))]
        return ticks + [(start + COUNTER_SECONDS, "cash")]
    if starter == "strike":
        return [(start, "scratch"), (start + STAMP_AT, "stamp")]
    if starter == "react":
        return [(start, "notify")]
    return []


# ------------------------------------------------------------- interrupts --

PUNCH_ZOOM = 1.08
PUNCH_RISE = 0.08
PUNCH_FALL = 0.26
SHAKE_PX = 6.0
SHAKE_SECONDS = 0.15
FLIP_SECONDS = 0.12
MIN_GAP = 1.5
MAX_GAP = 2.5
FILL_MIN = MAX_GAP / 2  # the closest a gap-filling punch ever lands to another beat

PUNCH_WORDS = {"but", "never", "actually", "only", "every", "instead", "stop", "don't", "dont", "not"}
SHAKE_WORDS = {"rejected", "rejection", "wrong", "fail", "failed", "ghosted"}
SFX_FOR_WORD = {"but": "scratch", "actually": "scratch", "instead": "scratch"}


@dataclass(frozen=True)
class Interrupt:
    at: float
    kind: str  # punch | flip | shake
    sfx: str = ""


def _clean(word: str) -> str:
    return re.sub(r"[^a-z0-9'$]", "", word.lower())


def word_kind(word: str) -> str:
    text = _clean(word)
    if not text:
        return ""
    if text in SHAKE_WORDS:
        return "shake"
    if re.search(r"\d", text) or text in PUNCH_WORDS:
        return "punch"
    return ""


def plan_interrupts(
    lines: list,
    specs: list[dict],
    reveals: set[int],
    quiet: list[tuple[float, float]] | None = None,
    duration: float | None = None,
) -> list[Interrupt]:
    """A pattern interrupt every 1.5-2.5 s, placed on the words that earn one.

    lines    TimedLine-like objects (start, end, words with start/text)
    specs    the scene specs; an "interrupts" key there always wins for that line
    reveals  indexes of lines that reveal something (colour flip at their start)
    quiet    (start, end) windows that already carry motion (the starter)
    Scene cuts count as interrupts, so they reset the clock.
    """

    quiet = list(quiet or [])
    explicit: list[Interrupt] = []
    explicit_lines: set[int] = set()
    for index, (line, spec) in enumerate(zip(lines, specs)):
        marks = spec.get("interrupts") if isinstance(spec, dict) else None
        if not isinstance(marks, list):
            continue
        explicit_lines.add(index)
        for mark in marks:
            if not isinstance(mark, dict) or mark.get("kind") not in INTERRUPT_KINDS:
                continue
            try:
                offset = float(mark.get("at", 0.0))
            except (TypeError, ValueError):
                continue
            if not math.isfinite(offset):  # json allows NaN/Infinity; never let one fail a render
                continue
            at = line.start + max(0.0, min(offset, max(line.end - line.start, 0.0)))
            explicit.append(Interrupt(at, str(mark["kind"])))

    beats: list[float] = [line.start for line in lines[1:]]  # cuts
    beats += [i.at for i in explicit]
    chosen: list[Interrupt] = list(explicit)

    def busy(at: float, gap: float = MIN_GAP) -> bool:
        if any(start - 0.05 <= at <= end for start, end in quiet):
            return True
        return any(abs(at - beat) < gap for beat in beats)

    # Colour flips on reveal lines (they coincide with the cut, so they are free).
    for index in sorted(reveals):
        if index < len(lines) and index not in explicit_lines and index > 0:
            chosen.append(Interrupt(lines[index].start + 0.02, "flip"))

    # Key words, strongest first, wherever there is room.
    candidates: list[tuple[int, float, str, str]] = []
    for index, line in enumerate(lines):
        if index in explicit_lines:
            continue
        for word in getattr(line, "words", []) or []:
            kind = word_kind(word.text)
            if kind:
                priority = 0 if kind == "shake" else (1 if re.search(r"\d", word.text) else 2)
                candidates.append((priority, word.start, kind, SFX_FOR_WORD.get(_clean(word.text), "")))
    for _priority, at, kind, sfx in sorted(candidates):
        if busy(at):
            continue
        beats.append(at)
        chosen.append(Interrupt(at, kind, sfx))

    # Fill every stretch longer than MAX_GAP with the fewest punches that bring each gap
    # under it, spaced evenly and snapped to a spoken word when one is close enough.
    end = duration if duration is not None else (lines[-1].end if lines else 0.0)
    spoken = sorted(w.start for line in lines for w in (getattr(line, "words", []) or []))
    marks = sorted(set([0.0] + beats + [end]))
    for a, b in zip(marks, marks[1:]):
        for at in fill_gap(a, b, spoken, quiet):
            chosen.append(Interrupt(at, "punch"))
    return sorted(chosen, key=lambda i: i.at)


WORD_SNAP = 0.4  # s a gap-filling punch may move to land on a spoken word


def fill_gap(a: float, b: float, words: list[float], quiet: list[tuple[float, float]] | None = None) -> list[float]:
    """Punch times that split the stretch (a, b) into gaps of MIN_GAP to MAX_GAP.

    Uses the fewest punches that keep every gap at or under MAX_GAP and spaces them
    evenly. Halving the longest gap again and again instead turned a 5.3 s stretch
    into four 1.3 s gaps. Each punch then moves up to WORD_SNAP onto the nearest word
    start (`words`), but only within the window that keeps the punches still to come
    feasible. A stretch shorter than 2 x MIN_GAP (2.5-3.0 s) cannot keep both rules,
    so its punch sits in the middle and no gap is ever shorter than FILL_MIN.
    """

    size = b - a
    if size <= MAX_GAP:
        return []
    count = math.ceil(size / MAX_GAP - 1e-6) - 1
    low = min(MIN_GAP, size / (count + 1))
    times: list[float] = []
    previous = a
    for placed in range(count):
        after = count - placed  # gaps still to come once this punch is placed
        lo = max(previous + low, b - after * MAX_GAP)
        hi = min(previous + MAX_GAP, b - after * low)
        target = previous + (b - previous) / (after + 1)
        near = [w for w in words if lo <= w <= hi and abs(w - target) <= WORD_SNAP]
        at = min(near, key=lambda w: abs(w - target)) if near else target
        for start, stop in quiet or []:
            if start - 0.05 <= at <= stop:  # the starter is still moving: wait for it
                at = max(at, min(stop + 0.05, hi))
        times.append(at)
        previous = at
    return times


@dataclass(frozen=True)
class Camera:
    zoom: float = 1.0
    dx: float = 0.0
    dy: float = 0.0
    flash: float = 0.0  # 0..1 accent flash strength

    @property
    def still(self) -> bool:
        return abs(self.zoom - 1.0) < 1e-3 and abs(self.dx) < 0.5 and abs(self.dy) < 0.5 and self.flash < 0.01


def camera(t: float, interrupts: list[Interrupt], starter: str = "", hook_start: float = 0.0) -> Camera:
    """The global camera at time t: punch-in, starter shake and pattern interrupts."""

    zoom = punch_in_zoom(t)
    dx = dy = flash = 0.0
    if starter == "slam":
        dx += slam(t - hook_start).shake
    for mark in interrupts:
        since = t - mark.at
        if since < 0 or since > 0.4:
            continue
        if mark.kind == "punch":
            if since <= PUNCH_RISE:
                k = ease_out(since / PUNCH_RISE)
            else:
                k = 1.0 - ease_in_out((since - PUNCH_RISE) / PUNCH_FALL)
            zoom *= 1.0 + (PUNCH_ZOOM - 1.0) * clamp(k)
        elif mark.kind == "shake" and since < SHAKE_SECONDS:
            decay = 1.0 - since / SHAKE_SECONDS
            dx += SHAKE_PX * decay * math.sin(2 * math.pi * 3 * since / SHAKE_SECONDS)
            dy += SHAKE_PX * 0.5 * decay * math.cos(2 * math.pi * 3 * since / SHAKE_SECONDS)
        elif mark.kind == "flip" and since < FLIP_SECONDS:
            flash = max(flash, 1.0 - since / FLIP_SECONDS)
    return Camera(zoom, dx, dy, flash)
