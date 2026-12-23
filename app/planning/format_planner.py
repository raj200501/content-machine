"""Turn the day's category slots into concrete reel formats with real material.

- Job slots: the first is a single-role alert (best-paying open role not shown in
  two weeks), the second a countdown of the top-paying open roles; on Saturdays
  the second is the intern pay tier list.
- Tip slots: resume -> redline, interview -> chat, application strategy ->
  search hack (falls back to chat/redline when every hack ran recently).
- Library items rotate least-recently-used, never within 3 weeks if avoidable.
- Format weights from insights tilt which tip formats appear.
"""

from __future__ import annotations

import random
from datetime import date

from app.insight.job_stats import JobRecord, Market, market, records
from app.models import CaptionPackage, PlannedTopic, ScriptPackage
from app.writing import formats
from app.writing.formats import FormatScript
from app.writing.libraries import CHATS, HACKS, REDLINES

TIP_FORMAT = {
    "resume_portfolio": "redline",
    "interview_prep": "chat",
    "application_strategy": "hack",
    "motivational_community": "chat",
}
LIBRARY_SIZE = {"redline": len(REDLINES), "chat": len(CHATS), "hack": len(HACKS)}


def _recent_uses(recent_hook_ids: list[str], fmt: str) -> dict[str, int]:
    """item key -> how many scripts ago it was last used (0 = most recent)."""

    uses: dict[str, int] = {}
    for age, hook_id in enumerate(recent_hook_ids):
        parts = (hook_id or "").split(":")
        if len(parts) == 3 and parts[0] == "fmt" and parts[1] == fmt:
            uses.setdefault(parts[2], age)
    return uses


def pick_item(
    fmt: str,
    recent_hook_ids: list[str],
    rng: random.Random,
    performance: dict[str, float] | None = None,
    keys: list[str] | None = None,
) -> tuple[str, bool]:
    """(key, fresh) for a library format. fresh=False means everything ran recently.

    Keys are "0".."n-1" for hand-written items and "g<id>" for generated ones.
    Among items not used recently, ones that earned more saves/shares/watch time
    on earlier runs are more likely to come back."""

    keys = keys if keys is not None else [str(i) for i in range(LIBRARY_SIZE[fmt])]
    uses = _recent_uses(recent_hook_ids, fmt)
    unused = [key for key in keys if key not in uses]
    if unused:
        weights = [(performance or {}).get(f"fmt:{fmt}:{key}", 1.0) for key in unused]
        return rng.choices(unused, weights=weights, k=1)[0], True
    oldest = max((key for key in keys if key in uses), key=lambda key: uses[key])
    return oldest, uses[oldest] > 60  # 60 scripts ago is about 12 days at 5/day


class DayPlanner:
    def __init__(
        self,
        open_items: list[dict],
        recent_hook_ids: list[str],
        run_date: date,
        all_items: list[dict] | None = None,
        performance: dict[str, float] | None = None,
    ):
        self.performance = performance or {}
        self.format_weight: dict[str, float] = {}
        self.extra: dict[str, dict[str, dict]] = {"redline": {}, "chat": {}}
        self.db = None  # set by plan_day so experiments can read results
        self.variant: dict = {}

        self.jobs: list[JobRecord] = [job for job in records(open_items) if job.level in {"intern", "new_grad"}]
        # Market numbers come from every posting we have seen in 30 days, not just unused ones.
        self.market: Market = market([job for job in records(all_items or open_items) if job.level in {"intern", "new_grad"}])
        self.used_urls: set[str] = set()
        self.recent_hook_ids = list(recent_hook_ids)
        self.run_date = run_date
        self.rng = random.Random(run_date.toordinal())
        self.job_slot = 0
        self.formats_today: list[str] = []
        self.companies_today: set[str] = set()

    def add_generated(self, kind: str, items: list[tuple[str, dict]]) -> None:
        self.extra.setdefault(kind, {}).update(dict(items))

    def _keys(self, fmt: str) -> list[str]:
        return [str(i) for i in range(LIBRARY_SIZE[fmt])] + list(self.extra.get(fmt, {}))

    def _build_library(self, fmt: str, key: str) -> FormatScript:
        if fmt == "hack":
            return formats.hack(int(key), self.rng)
        builder = formats.redline if fmt == "redline" else formats.chat
        if key.startswith("g"):
            return builder(0, self.rng, item=self.extra[fmt][key], key=key)
        return builder(int(key), self.rng)

    def set_format_weights(self, own: dict[str, float], trends: dict[str, float]) -> None:
        """This account's own results (bounded 0.6-1.6) times what's working for other
        accounts in the niche (bounded 0.85-1.2). Neither is squared, so noise in one
        format's numbers cannot push it out of rotation."""

        for fmt in set(own) | set(trends):
            self.format_weight[fmt] = own.get(fmt, 1.0) * trends.get(fmt, 1.0)

    def _ranked(self, candidates: list[str]) -> list[str]:
        return sorted(candidates, key=lambda fmt: -self.format_weight.get(fmt, 1.0) * (1 + self.rng.random() * 0.2))

    def _available(self) -> list[JobRecord]:
        return [job for job in self.jobs if job.url not in self.used_urls]

    def _claim(self, script: FormatScript) -> FormatScript:
        self.used_urls.update(job.url for job in script.jobs)
        self.companies_today.update(job.company for job in script.jobs[:1])
        self.recent_hook_ids.insert(0, script.hook_id)
        self.formats_today.append(script.format)
        return script

    def _job_list(self) -> FormatScript | None:
        """A list reel: the pay tier list on Saturdays, else a countdown or a spotlight."""

        available = self._available()
        if self.run_date.weekday() == 5:
            tiers = formats.pay_tiers(available, self.rng)
            if tiers:
                return self._claim(tiers)
        for candidate in self._ranked(["countdown", "spotlight"]):
            built = (
                formats.countdown(available, self.market, self.rng)
                if candidate == "countdown"
                else formats.spotlight(available, self.companies_today, self.rng)
            )
            if built:
                return self._claim(built)
        return None

    def _job_alert(self) -> FormatScript | None:
        paid = [job for job in self._available() if formats.rankable(job)]
        if not paid:
            return None

        # Freshest high-paying role first: score pay rank and freshness together.
        def score(job: JobRecord) -> float:
            age = job.days_old if job.days_old is not None else 30
            return job.top_pay / (max(self.market.intern_median or 40, 1) if job.level == "intern" else max(self.market.new_grad_median or 120000, 1)) - age / 30

        best = max(paid, key=score)
        return self._claim(formats.job_alert(best, self.market, self.rng))

    def job_format(self) -> FormatScript | None:
        slot, self.job_slot = self.job_slot, self.job_slot + 1
        if slot % 2 == 1:
            built = self._job_list()
            if built:
                return built
        return self._job_alert()

    def build_format(self, fmt: str) -> FormatScript | None:
        """One reel of one classic format ("job_alert", "job_list", "redline", "chat" or
        "hack") for the show planner, or None when it has nothing fresh today. Library
        formats run at most once a day and never repeat a recent item."""

        from app.planning.experiments import choose_variant

        self.variant = choose_variant(self.db, self.rng)
        script = None
        if fmt == "job_alert":
            script = self._job_alert()
        elif fmt == "job_list":
            script = self._job_list()
        elif fmt in LIBRARY_SIZE and fmt not in self.formats_today:
            key, fresh = pick_item(fmt, self.recent_hook_ids, self.rng, self.performance, self._keys(fmt))
            if fresh:
                script = self._claim(self._build_library(fmt, key))
        if script is not None:
            self._apply_variant(script)
        return script

    def _apply_variant(self, script: FormatScript) -> None:
        if script.format == "job_alert" and not self.variant.get("job_tip", True):
            # Variant without the tip line (shorter reel).
            keep = [i for i, scene in enumerate(script.scenes) if scene.get("kind") != "tip"]
            script.lines = [script.lines[i] for i in keep]
            script.scenes = [script.scenes[i] for i in keep]
        script.variant_settings = dict(self.variant)

    def tip_format(self, category: str) -> FormatScript | None:
        fmt = TIP_FORMAT.get(category)
        if category == "market_context":
            tiers = formats.pay_tiers(self._available(), self.rng)
            if tiers:
                return self._claim(tiers)
            fmt = "chat"
        if not fmt:
            return None
        # One of each tip format per day at most, and never a library item that ran recently.
        options = [fmt] + self._ranked([alt for alt in ("redline", "chat", "hack") if alt != fmt])
        for candidate in options:
            if candidate in self.formats_today:
                continue
            key, fresh = pick_item(candidate, self.recent_hook_ids, self.rng, self.performance, self._keys(candidate))
            if fresh:
                return self._claim(self._build_library(candidate, key))
        # Libraries used up for now: make a data reel instead (these never run out).
        spot = formats.spotlight(self._available(), self.companies_today, self.rng)
        if spot:
            return self._claim(spot)
        tiers = formats.pay_tiers(self._available(), self.rng) if "pay_tiers" not in self.formats_today else None
        if tiers:
            return self._claim(tiers)
        key, _fresh = pick_item(fmt, self.recent_hook_ids, self.rng, self.performance, self._keys(fmt))
        return self._claim(self._build_library(fmt, key))

    def build(self, topic: PlannedTopic) -> FormatScript | None:
        from app.planning.experiments import choose_variant

        self.variant = choose_variant(self.db, self.rng)
        script = self.job_format() if topic.category == "openings_job_alert" else self.tip_format(topic.category)
        if script is not None:
            self._apply_variant(script)
        return script


def to_package(topic: PlannedTopic, script: FormatScript, evidence_items: list[dict]) -> ScriptPackage:
    caption = CaptionPackage(
        caption=script.caption,
        hashtags=script.hashtags[:5],
        cta=script.lines[-1],
        source_notes="\n".join(f"- {job.company} {job.title} :: {job.url}" for job in script.jobs),
        compliance_notes="Pay figures are the ranges listed on each posting; market comparisons are computed from postings the bot tracks.",
    )
    evidence = [
        {"title": job.title, "source_url": job.url, "summary": job.metadata.get("pay", ""), "company": job.company}
        for job in script.jobs
    ] or [
        {"title": item.get("title", ""), "source_url": item.get("source_url", ""), "summary": item.get("summary", ""), "company": ""}
        for item in evidence_items
    ]
    return ScriptPackage(
        topic=topic,
        hook=script.hook,
        beats=script.lines[1:-1],
        cta=script.lines[-1],
        full_script="\n".join(script.lines),
        caption=caption,
        evidence=evidence,
        metadata={
            **(getattr(script, "meta", None) or {}),  # segment keys first: the core keys below win
            "format": script.format,
            "scenes": script.scenes,
            "hook_id": script.hook_id,
            "word_count": len(" ".join(script.lines).split()),
            "source_item_ids": [job.item_id for job in script.jobs],
            "variant": getattr(script, "variant_settings", {}),
        },
    )
