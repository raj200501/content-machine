"""Always-on A/B tests of how reels look and sound, decided by retention.

Every reel gets one value per dimension below. Values are balanced within each
day: the day's reels are taken in blocks of as many slots as a dimension has
values, and each block uses every value once, in a day-seeded random order
(permuted-block randomization). So no value is tied to a weekday, a time slot or
a week when reach happened to fall.

A dimension stays balanced until each of its values has at least
MIN_RETENTION_REELS reels with a measured skip rate and the best value beats
every other one in a permutation test on the 3-second hold (1 - skip rate) at
p < ALPHA. Only then is the winner used EXPLOIT of the time, and the other
values share the rest, so a change in the audience can still show up.

Only reels planned after the day retention-first learning went live (see
app.insight.performance.learning_start) count toward a winner and toward the
MIN_RETENTION_REELS. Older reels got their values from the old bandit, which
tied them to calendar weeks, so a drift in the whole account's skip rate could
crown a value. They are still described in the summary, as observed only.

Engagement (sends, saves, likes, comments per reach) is reported while no
retention data exists, but it never picks a winner: at this account's reach it
would take about 240 reels per value to see a real difference.
"""

from __future__ import annotations

import json
import random
import statistics
import weakref

from app.db import Database

DIMENSIONS: dict[str, list] = {
    "voice_speed": [1.0, 1.08],          # natural vs. a touch faster
    "caption_size": [78, 66],            # big vs. medium word-synced captions
    "music_db": [-24, -30],              # music bed level under the voice
    "job_tip": [True, False],            # job alerts: keep or drop the tip line
    # Voice v2: who reads the reel. The render overwrites this with the voice that
    # actually ran (e.g. "kokoro:af_heart" when Gemini was unavailable).
    "voice": ["gemini:Laomedeia", "gemini:Puck", "kokoro:af_heart"],
}
# Dimensions that only change some formats are judged on those formats' reels.
ONLY_FORMATS: dict[str, set[str]] = {"job_tip": {"job_alert"}}
MIN_RETENTION_REELS = 20
ALPHA = 0.01  # strict, because results are looked at again every day
EXPLOIT = 0.8
EXPLORE = 1 - EXPLOIT
PERMUTATIONS = 4000

# One plan per day-seeded planner rng: the day's seed, the next slot and any winners.
_PLANS: "weakref.WeakKeyDictionary[random.Random, dict]" = weakref.WeakKeyDictionary()


def _key(value) -> str:
    return json.dumps(value)


def _reels_for(reels: list, dim: str) -> list:
    formats = ONLY_FORMATS.get(dim)
    return [reel for reel in reels if dim in reel.variant and (not formats or reel.format in formats)]


def permutation_p(a: list[float], b: list[float], rounds: int = PERMUTATIONS, seed: int = 0) -> float:
    """Two-sided p-value for a difference in means (seeded, so the same data gives the same answer)."""

    if not a or not b:
        return 1.0
    observed = abs(statistics.fmean(a) - statistics.fmean(b))
    pooled, size, rng = list(a) + list(b), len(a), random.Random(seed)
    extreme = 0
    for _ in range(rounds):
        rng.shuffle(pooled)
        if abs(statistics.fmean(pooled[:size]) - statistics.fmean(pooled[size:])) >= observed - 1e-12:
            extreme += 1
    return (extreme + 1) / (rounds + 1)


def _verdict(reels: list, dim: str, values: list) -> dict:
    """Holds per value, and the winner if one value clearly retains better than every other."""

    holds = {_key(value): [] for value in values}
    for reel in _reels_for(reels, dim):
        name = _key(reel.variant[dim])
        if name in holds and reel.hold is not None:
            holds[name].append(reel.hold)
    verdict: dict = {"holds": holds, "winner": None, "p": None}
    if len(holds) < 2 or min(len(found) for found in holds.values()) < MIN_RETENTION_REELS:
        return verdict
    best = max(values, key=lambda value: statistics.fmean(holds[_key(value)]))
    worst_p = max(permutation_p(holds[_key(best)], holds[_key(other)]) for other in values if other != best)
    verdict["p"] = worst_p
    if worst_p < ALPHA:
        verdict["winner"] = best
    return verdict


def _assigned(db: Database, reels: list) -> list:
    """The reels whose values this balanced scheme assigned: planned after the day
    retention-first learning went live (that day's plan may still be the old
    bandit's). None while that day is unknown."""

    from app.insight.performance import learning_start

    start = learning_start(db)
    if start is None:
        return []
    return [reel for reel in reels if reel.planned_on is not None and reel.planned_on > start]


def _winners(db: Database) -> dict[str, object]:
    from app.insight.performance import load_reels

    reels = _assigned(db, load_reels(db))
    winners = {}
    for dim, values in DIMENSIONS.items():
        verdict = _verdict(reels, dim, values)
        if verdict["winner"] is not None:
            winners[dim] = verdict["winner"]
    return winners


def _plan(db: Database | None, rng: random.Random) -> dict:
    plan = _PLANS.get(rng)
    if plan is None:
        winners = {}
        if db is not None:
            try:
                winners = _winners(db)
            except Exception:  # learning is optional; balanced tests always work
                winners = {}
        plan = {"seed": rng.getrandbits(32), "slot": 0, "winners": winners}
        _PLANS[rng] = plan
    return plan


def choose_variant(db: Database | None, rng: random.Random, *, slot: int | None = None) -> dict:
    """One value per dimension for the next reel of the day planned with ``rng``.

    ``rng`` is the planner's day-seeded generator; each call is the day's next slot
    unless ``slot`` says which one it is.
    """

    plan = _plan(db, rng)
    if slot is None:
        slot = plan["slot"]
    plan["slot"] = max(plan["slot"], slot + 1)
    variant = {}
    for dim, values in DIMENSIONS.items():
        if not values:
            continue
        winner = plan["winners"].get(dim)
        if winner is not None and winner in values and len(values) > 1:
            pick = random.Random(f"{plan['seed']}:{dim}:{slot}:exploit")
            others = [value for value in values if value != winner]
            variant[dim] = winner if pick.random() < EXPLOIT else pick.choice(others)
            continue
        block, position = divmod(slot, len(values))
        order = list(values)
        random.Random(f"{plan['seed']}:{dim}:{block}").shuffle(order)
        variant[dim] = order[position]
    return variant


def summary(db: Database) -> list[str]:
    """Lines for the weekly report: every dimension and every variant key found in the
    data (including keys added at render time, such as music_source), honest about winners.

    The numbers per value describe every reel; the test itself (the counts toward
    MIN_RETENTION_REELS, the p-value and any winner) uses only the reels the balanced
    scheme planned."""

    from app.insight.performance import learning_start, load_reels, score_groups

    reels = load_reels(db)
    assigned = _assigned(db, reels)
    start = learning_start(db)
    planned = f"planned after {start:%b %d}" if start else "planned once retention-first learning is live"
    lines = []
    for dim in sorted(set(DIMENSIONS) | {dim for reel in reels for dim in reel.variant}):
        groups = score_groups(_reels_for(reels, dim), lambda reel: _key(reel.variant.get(dim)))
        parts = []
        for value, group in sorted(groups.items()):
            skip = f"median skip {group.median_skip:.0f}%" if group.median_skip is not None else "no skip data"
            parts.append(
                f"{value}: {group.n} reel{'s' if group.n != 1 else ''} ({group.n_retention} with retention), {skip}, "
                f"sends {group.per_1k('shares'):.1f} and saves {group.per_1k('saved'):.1f} per 1k reach, "
                f"score {group.score:+.2f} ± {group.uncertainty:.2f}"
            )
        values = DIMENSIONS.get(dim)
        if values is None:
            status = "observed only (not assigned by the planner)"
        elif len({_key(value) for value in values}) < 2:
            status = "a single value so far, nothing to compare"
        else:
            verdict = _verdict(assigned, dim, values)
            counts = {_key(value): len(verdict["holds"][_key(value)]) for value in values}
            if verdict["winner"] is not None:
                status = f"winner {_key(verdict['winner'])} (p={verdict['p']:.3f}), now used {EXPLOIT:.0%} of the time"
            elif min(counts.values()) < MIN_RETENTION_REELS:
                status = (
                    f"no winner yet; balanced test until each value has {MIN_RETENTION_REELS} reels with retention "
                    f"{planned} (now {', '.join(f'{value}: {count}' for value, count in counts.items()) or 'none'})"
                )
            else:
                status = f"no winner yet; no clear difference (p={verdict['p']:.2f}), still balanced"
        lines.append(f"{dim} → " + ("; ".join(parts) or "no reels with insights yet") + f". Status: {status}")
    return lines
