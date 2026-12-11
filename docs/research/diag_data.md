# @careerstacked: what the production data says

Analyst role: senior social-media data analyst. Data cut: `prod.db`, copied read-only on 2026-12-09 (latest insights fetch 2026-12-08 17:34 UTC). Nothing under `/home/user/content-machine` was modified.

---

## 0. Data, method, caveats

| Table | Rows | Notes |
|---|---|---|
| published_posts | 137 | 2026-11-07 → 2026-12-08. 131 reels with insights, 5 Sunday carousels, 1 reel posted after the last insights run (post 144). |
| post_insights | 136 | 130 rows hold only the 5 CORE metrics. 6 rows hold all 8 FULL metrics (see §1). |
| scripts / content_topics | 160 / 160 | `metadata_json` has format, hook_id, variant and word_count. |
| render_jobs | 169 | `duration_seconds`, tts_engine, variant, style. |
| trend_posts | 394 | Competitor radar: 10 accounts, 304 reels and 90 feed posts. |
| generated_items | 29 | Gemini-written chat/redline library items. Every one has grade 8.0. |
| daily_metrics | 344 | Pipeline counters. Follower history is **not** stored; I took it from the git history of `REPORT.md`. |

**Method.** pandas/numpy on a copy of the DB. Group differences use permutation tests (5k–20k shuffles) and bootstrap 95% CIs. Trends use OLS with plain standard errors. The learning functions were re-run from the repo's own code (`app/publishing/insights.py`, `app/planning/experiments.py`, `app/publishing/trends.py`) against a second DB copy, with bytecode writing disabled. Scripts are in `scratch/analysis/` (`a1.py`–`a9.py`, `t1.py`–`t3.py`, `run_weights.py`, `run_cf.py`).

**Reproducibility.**
- DB copies: `scratch/analysis/prod_copy.db` (pandas, read-only URI) and `scratch/analysis/repo_run/prod_run.db` (repo code).
- Master frame: `scratch/analysis/master.pkl`.
- Follower history: `git log -- REPORT.md` in `/home/user/content-machine`, commits b322491, 4b3a8d4, e57238d, 3694eb9, 1021b1f.
- Skip-rate snapshots recovered from the same commits: `scratch/analysis/report_skips.txt`.
- I re-checked the key figures directly against the DB copy before finishing: the 130/6 metric split, the chat (83.75, n=2) and redline (84.67, n=3) skip averages, the reach distribution and histogram, the carousel reach, the engagement totals and the format table.

**Caveats.**
- The samples are small: 131 reels, mostly 0–5 engagement events each.
- Reach is "estimated" by Meta, and insight data "may be delayed up to 48 hours" ([IG Media Insights docs](https://developers.facebook.com/docs/instagram-platform/reference/instagram-media/insights)). The six reels fetched at under 48 h old could still grow a little. Excluding them does not change any conclusion.
- Each `post_insights` row is overwritten on every run while the post is inside the 14-day window. For posts older than 14 days the stored value is the day-13/14 snapshot, which is final for practical purposes.

---

## 1. CONFIRMED: the insights downgrade bug, and what it broke

### 1.1 Mechanism

In `app/publishing/insights.py`, `collect_insights()` sets `metrics = FULL_METRICS` once per run (line 50). On the **first** `MetaAPIError` that is not a permission error, it switches to `CORE_METRICS` (lines 61–62) and never switches back for the rest of the run. Posts are processed newest-first (`ORDER BY p.published_at DESC`, `app/db.py` line 756).

The Sunday roundup is a carousel, which is a FEED product. Meta documents `ig_reels_avg_watch_time` and `reels_skip_rate` as **REELS-only**, and carousel children have no insights at all ([IG Media Insights](https://developers.facebook.com/docs/instagram-platform/reference/instagram-media/insights)). The FULL request for the carousel therefore fails, and every reel older than the most recent carousel gets only `reach, saved, shares, likes, comments`.

### 1.2 Proof from the data

- `raw_json` keys: **130/136 rows** have exactly `{comments, likes, reach, saved, shares}`. **6/136** also have `views, ig_reels_avg_watch_time, reels_skip_rate`.
  - `views > 0`: 6 rows. `skip_rate IS NOT NULL`: 6 rows. `avg_watch_ms > 0`: 6 rows. That is 95.6% missing.
- The 6 FULL rows are posts 142, 141, 140, 139, 137 and 136. They are exactly the reels published *after* the 2026-12-06 11:34 ET carousel (post 135), in the newest-first order of the 2026-12-08 17:33 UTC run. Post 135 is the 7th item. Everything after it is CORE.
- The same cut-off appears in **every** weekly `REPORT.md` in git history (commits 4b3a8d4, e57238d, 3694eb9, 1021b1f). Posts listed above the "8 tech … Save this." carousel row show views and skip rates. The carousel row and every post below it show `Views 0 | Skip -`.
- Steady state: a reel keeps FULL values only until the run after the next Sunday carousel. Its archived row (day 13–14) is always CORE. **The database never retains retention history.** At plan time the learning code sees real skip rates only for the 0–30 reels posted since the last carousel, a subset that rotates daily.

### 1.3 Which learning signals were wrong (re-run on the production data)

Every scoring function treats a missing skip rate as **90%**, giving `held = 0.10` (`insights.py` lines 138, 164, 195, 218; `experiments.py` line 40). The engagement term `(3·shares + 2·saves + likes)/reach` has a median of only 0.018 per hook. The imputed constant is 3–10× larger, so it dominates every score. Retention, the signal Instagram weights most, was absent.

| Signal (where used) | What it computed on prod | What is wrong |
|---|---|---|
| **format_weights** (`insights.py` 201–222). Used by `DayPlanner.set_format_weights` as `own**2 × trend` (`format_planner.py` 110) to order fallback tip formats and the 2nd job slot. Also in the weekly report. | carousel **1.60**, redline 0.92, chat 0.89, hack **0.73**, job_alert 0.60, spotlight 0.60 | **(a)** chat (2 real skip rows, avg 83.75) and redline (3 rows, avg 84.67) got a real held term of about 0.16. hack, job_alert and spotlight got the imputed 0.10. **(b)** The views term `min(AVG(views)/2000, 0.5)` is about 0 because views are 0 on 130 rows. **(c)** carousel: 2 likes over a total reach of 5 gives 0.4, so it takes the max weight. **Engagement-only, carousel excluded:** hack **1.60**, redline 1.31, job_alert 0.83, chat 0.83, spotlight 0.60. The order is inverted: the best format (hack) was ranked below the worst (chat). After squaring and the trend multiplier: chat 1.19 > redline 0.74 > hack 0.53. |
| **hook_weights** (`insights.py` 120–145). Weights `pick_item()` within a library. | 22 hooks scored, range 0.79–1.65 | `held` is the imputed 0.10 for **21 of 22 hooks**. Only `names_hiring` has a real value: one reel at 92% skip, so it is *penalised* (0.08 < 0.10), because SQL `AVG` ignores NULLs. The weights are a compressed version of 1–5 engagement events per hook. Retention never enters. |
| **hook_examples** (`insights.py` 148–169). Feeds the weekly report and the idea-engine prompt (the engine is currently off). | #1 "winner" = the **carousel** "8 tech early-career roles open right now. Save this." at **reach 3**. "Losers": "Stuck on a coding question? Say this sentence." (reach 138), "Your class project bullet probably looks like this." (reach 143), "Duolingo pays design interns up to $45/hr." (reach 117) | There is no reach floor. Every zero-engagement reel scores exactly 0.0999 (the imputed skip), whatever its reach. The owner and the generator get a misleading signal. |
| **category_weights** (`insights.py` 99–117). Sets the daily category mix. | jobs_roundup **1.60**. application_strategy, interview_prep, market_context, openings_job_alert and resume_portfolio all **0.60** (the floor). | It does not use skip, but it suffers the same tiny-denominator flaw: the carousel category has 2 likes over a total reach of 5 = 0.4, against about 0.03 for reels. Normalising to the mean pushes all five real categories to the floor. jobs_roundup is not a daily bucket, so the only effect is that `motivational_community` keeps weight 1.0 and the rounding changes. **The mix went from {2 job alerts, 1 app, 1 interview, 1 resume} to {1 job alert, 1 app, 1 interview, 1 resume, 1 market_context}**, constant every day from 2026-11-24 (confirmed in `content_topics`). That is an artifact, not learning. |
| **experiments** (`experiments.py`). Chooses voice_speed, caption_size, music_db and job_tip. | Arm scores 0.12–0.14 | Skip is imputed for 85 of 90 variant reels, so the score is engagement noise plus 0.10. None of the arm differences is significant (permutation p = 0.08–0.66; §4.8). Because the bandit exploits most of the time, arms are confounded with calendar time. For example, voice_speed 1.0 got 22 of 28 reels in the week the reach collapsed. |
| **generated_share** (`insights.py` 172–198) | Returns the default 0.5 | A prefix mismatch: it compares `gen:` with `pack`, but the studio pipeline tags Gemini items `fmt:<fmt>:g<id>`. So the system **never measured** that generated items underperform (§4.9). |
| **trend_format_weights** (`trends.py` 136–158). Not from insights, but multiplied into the same planner weight. | chat **1.50**, countdown 1.375, pay_tiers 1.375, job_alert 1.375, spotlight 1.125, redline 0.875 | Weighted by each topic's *share of outperformer tags*, not by lift. In the 30-day window the base outperformer rate is 28.4%, and **no topic beats it**: interview 28.6%, pay 18.5%, job_list 15.0%, search_hack 0%. 19 of 33 outperformers (58%) carry no topic tag at all. The ×1.5 for chat is noise. |
| **Weekly report** (`weekly_report.py` lines 23 and 33) | "Views on last week's posts so far: **122**" on 2026-12-07 | Summed reach of that week's posts was about **2,033**, and views run about 1.1–1.2× reach. "Top posts" is sorted by `views`, so it lists the 2–3 reels posted after the Sunday carousel, not the best posts. |

**Net effect.** For the last ~2 weeks the planner has been optimising toward the carousel (reach ≈ 1) and toward chat, the worst reel format, while starving hack, the best. It ran A/B tests with no power and no retention signal, and reported misleading numbers to the owner.

---

## 2. Baseline performance

### 2.1 Reach distribution (131 reels)

| stat | value |
|---|---|
| mean / median | **89.0 / 94** |
| SD / coefficient of variation | 28.6 / 0.32 |
| p5 / p10 / p25 / p75 / p90 / p95 | 28.5 / 49 / 77 / 104.5 / 117 / 126.5 |
| min / max | 12 / **173** |
| in [75, 125) | **92 of 131 (70%)** |
| > 150 | 3 (posts 14, 18 and 19, all on 2026-11-10/11, the first two days of the studio formats) |

Histogram: [0,25): 6 · [25,50): 8 · [50,75): 17 · [75,100): 55 · [100,125): 37 · [125,150): 5 · [150,200): 3.

**Interpretation (inference).** The distribution is tight and has no tail. No reel ever exceeded about 2× the median. This is what you would expect if every reel gets a small initial test audience of roughly 100 non-followers and is never expanded. Engagement *rate* is uncorrelated with reach (Spearman ρ = 0.045): even the best reel, at a 9.8% engagement rate, did not get a second wave.

### 2.2 Distribution is finished within about a day

Weekly-report snapshots taken 9–18 h after posting already show **views ≥ the final 14-day reach**. Examples: post 35 had 123 views at 10 h and a final reach of 84; post 104 had 119 at 11 h and 106; post 102 had 123 at 18 h and 109. There is no second wave. A reel's fate is decided in its first hours.

### 2.3 Engagement (131 reels, 11,664 summed reach)

| | total | per 1,000 reach | reels with ≥1 |
|---|---|---|---|
| likes | 68 | 5.83 | 52 |
| saves | 66 | 5.66 | 46 |
| shares (sends) | 48 | 4.12 | 29 |
| comments | **0** | **0.00** | **0** |

87 of 131 reels (66%) got at least one action. Mosseri's three ranking signals are watch time, likes per reach and sends per reach ([Social Media Today, 2025-01-22](https://www.socialmediatoday.com/news/instagram-shares-algorithm-insights-2025/738034/)). This account sits at **likes/reach 0.58%, sends/reach 0.41%, saves/reach 0.57%**.

### 2.4 Retention: the binding constraint

I recovered 16 skip-rate observations: 6 from the DB and 10 from weekly-report snapshots in git history.

- **Skip rate: mean 82.2%, median 82.5%, range 62–93%, SD ≈ 8.4 pp.**
  - By format: chat 77.5% (n=7; includes the two best, 62% and 66%), redline 85.8% (n=6), hack 86, legacy motion 92, notes 80.
- **Average watch time** (6 reels): 1.3–3.9 s, **mean 2.47 s**, on reels of 17–28 s (mean 22.9 s). That is 5–15% of the runtime (mean 11%). Views/reach is 1.10–1.23, so there are almost no rewatches.
- Inference: with about 82% leaving inside 3 s, only a small minority reaches the end card. Every CTA sits in that end card: "Send this to …" closes the voice-over on 128/131 reels, and the caption question sits below the fold.

### 2.5 Follow-through (follows per reach)

Follower counts from `REPORT.md` history: 1 (11-09), 1 (11-16), 4 (11-23), 7 (11-30), 7 (12-07).

| window (Monday reports) | new followers | posts | summed post reach | follows / 1,000 reach |
|---|---|---|---|---|
| → 11-09 | 1 | 6 | 376 | 2.66 (probably the owner) |
| 11-09 → 11-16 | 0 | 30 | 3,086 | 0.00 |
| 11-16 → 11-23 | 3 | 34 | 2,938 | 1.02 |
| 11-23 → 11-30 | 3 | 33 | 2,969 | 1.01 |
| 11-30 → 12-07 | 0 | 29 | 2,033 | 0.00 |
| **all** | **7** | 137 | **11,669** | **0.60** (0.53 excluding the first follower) |

Follows per engagement action: 7 / 184 = 0.038. Meta's account-level `follows_and_unfollows` metric is not returned below 100 followers, and media-level `follows`/`profile_visits` exist only for FEED and STORY, not REELS ([IG User Insights](https://developers.facebook.com/docs/instagram-platform/api-reference/instagram-user/insights); [IG Media Insights](https://developers.facebook.com/docs/instagram-platform/reference/instagram-media/insights)). Per-reel follow attribution is therefore impossible on this API. Account-level `reach` with the `follow_type` breakdown *is* available and should be logged.

---

## 3. Trend over time: is the account being throttled?

### 3.1 Fits

| model | slope | t | R² |
|---|---|---|---|
| reach ~ days (all 131 reels) | **−1.16 reach/day** (SE 0.28) | −4.18 | 0.12 |
| log(reach) ~ days | −1.8%/day | −4.06 | 0.11 |
| studio era only (from 11-10) | **−1.73 reach/day** (119 → ~72) | −5.71 | 0.22 |
| + format dummies + log(age at fetch) | −1.34/day | −2.94 | 0.30 |
| Spearman ρ(reach, time) | −0.277 | permutation p = 0.0014 | |

Best single change-point in the studio era: **2026-12-03 12:35 ET**. Mean reach falls from 96.9 (n=101) to 55.1 (n=20), permutation p = 0.0005.

| week | n | mean | median | p25 | min | <50 | eng/1k |
|---|---|---|---|---|---|---|---|
| 11-02–11-08 | 5 | 74.6 | 70 | 63 | 59 | 0 | 16.1 |
| 11-09–11-15 | 28 | 106.5 | 102.5 | 92 | 36 | 1 | 10.7 |
| 11-16–11-22 | 34 | 89.4 | 93.5 | 75 | 29 | 3 | 17.1 |
| 11-23–11-29 | 32 | 92.8 | 98 | 85 | 22 | 2 | 19.2 |
| 11-30–12-06 | 28 | **72.6** | 85 | **52** | **12** | **7** | 15.2 |
| 12-07 (partial) | 4 | 66.8 | 78.5 | 49 | 13 | 1 | 15.0 |

### 3.2 Decomposing December (this is the key result)

| group | n | mean reach | median |
|---|---|---|---|
| Nov studio era, fresh hand-written (not generated, not a repeat) | 67 | 97.7 | 99 |
| **Dec, fresh hand-written, ≥ 48 h old at fetch** | 10 | **88.7** | 90.5 |
| **Dec, Gemini-generated library items** | 12 | **49.3** | 48.5 |
| **Dec, exact repeats of earlier hooks** | 4 | **44.8** | — |

Interaction model (studio era): reach = 97.7 − 9.9·dec (t = −1.3) − 2.7·gen − 4.6·repeat **− 33.0·dec×gen (t = −2.65) − 29.6·dec×repeat (t = −1.87)**.

By generated batch:

| batch (kind) | n | mean reach |
|---|---|---|
| 11-16 chat | 3 | 65 |
| 11-16 redline | 6 | 92 |
| 11-24 redline | 4 | 82 |
| 11-26 chat | 3 | 104 |
| 12-02 redline | 3 | **58** |
| 12-03 chat | 6 | **45** |

The 12-03 chat batch (g24–g29) is six "When they ask about X, say/reply/use this…" scripts of 28–31 s. They reached 13, 24, 28, 43, 73 and 91.

**Verdict.** There is no evidence of a hard account-level penalty: fresh hand-written reels still reached about 89 in December, against about 98 in November. There are two real effects:

1. **Slow erosion of the test pool**: −1.1 reach/day even among fresh hand-written reels (t = −3.2). This fits the system learning from roughly 82% skip rates (inference).
2. **A December collapse driven by content**: LLM-generated "When they ask…" chat scripts and repeated items. The "When they ask…" template averaged 99.3 reach in November (n=6) and 45.3 in December (n=6, median 35.5).

The first two studio days (11-10 and 11-11, mean 127) were a novelty high that never recurred.

---

## 4. What drives reach and engagement

Studio-era permutation tests compare each format against all other reels.

### 4.1 Format (all 131 reels)

| format | n | mean reach (95% CI) | median | eng / 1k reach | shares / 1k | saves / 1k | % with ≥1 action |
|---|---|---|---|---|---|---|---|
| **hack** (search hacks) | 16 | **109.0** (98.6–120.1) | 105 | **25.2** | **7.5** | **12.6** | **88%** |
| spotlight | 5 | 107.0 | 105 | 1.9 | 0 | 1.9 | 20% |
| job_alert | 24 | 92.5 | 93 | 10.8 | 4.5 | 3.2 | 58% |
| redline | 31 | 87.6 | 97 | 19.5 | 5.5 | 5.9 | 74% |
| legacy motion (names_*) | 10 | 87.0 | 92.5 | 14.9 | 3.4 | 5.7 | 80% |
| legacy notes | 4 | 84.5 | 84.5 | 8.9 | 0 | 0 | 75% |
| **chat** | 37 | **80.2** (68.9–90.4) | 92 | 13.1 | **2.4** | 5.1 | 54% |
| legacy (no meta) | 4 | 68.8 | 66.5 | 18.2 | 0 | 0 | 100% |

- Format affects reach (permutation p = 0.025) and engagement rate (p = 0.044).
- **hack vs. the rest:** +21.9 reach (95% CI +10.0 to +34.6, p = 0.005) and +1.2 pp engagement rate (CI +0.2 to +2.5 pp, p = 0.009). On November data only it is +15.5 (p = 0.027).
- **chat vs. the rest:** −14.1 reach (CI −26.4 to −2.5, p = 0.013) and the lowest share rate.
- In OLS with time controls, hack is +22 to +24 (t ≈ 2.8–3.2).
- Library sizes: hack 9 items, chat 18, redline 20. The hack library was exhausted by 12-01; after that, application_strategy slots fell back to chat, which the corrupted weights ranked first.

### 4.2 Category (content_topics.category)

| category | n | mean | median | eng/1k |
|---|---|---|---|---|
| resume_portfolio | 20 | 94.6 | 98.5 | 18.5 |
| openings_job_alert | 38 | 90.1 | 92 | 12.0 |
| application_strategy | 32 | 89.3 | 98 | 19.6 |
| market_context | 13 | 87.5 | 98 | 14.1 |
| interview_prep | 28 | 84.2 | 91.5 | 14.4 |

Permutation p = 0.81, so category does not matter. Categories mix formats, which makes them the wrong unit for learning.

### 4.3 Hook style and hook family

- `content_topics.hook_style` (7 styles): means 84–103, all CIs overlapping. These are near-duplicates of category.
- Hook families: fmt:hack 109.0 · fmt:spotlight 107.0 · fmt:job_alert 92.5 · names_hiring 88.8 · fmt:redline 87.6 · fmt:chat 80.2 · gen: 80.0 · names_just_posted 80.0.

Hook text features (reach mean with vs. without; engagement per 1k with vs. without):

| feature | n | reach with / without | eng/1k with / without | shares/1k with / without |
|---|---|---|---|---|
| platform/search hack (LinkedIn, Google, Indeed, Lever, search, filter) | 17 | **108.3** / 86.2 | **25.0** / 13.9 | **7.1** / 3.6 |
| negative frame (stop, never, costing, skip, hides…) | 19 | 89.9 / 88.9 | 19.9 / 14.9 | 5.3 / 3.9 |
| "like this / say this" | 26 | 81.5 / 90.9 | 18.9 / 14.9 | 4.3 / 4.1 |
| names a company | 52 | 96.8 / 84.0 | 13.9 / 16.9 | 3.6 / 4.5 |
| $ amount | 24 | 92.5 / 88.3 | **10.8** / 16.7 | 4.5 / 4.0 |
| contains a number | 31 | 94.4 / 87.4 | 9.9 / 17.5 | 3.8 / 4.2 |
| question mark | 6 | 92.0 / 88.9 | 9.1 / 15.9 | 0 / 4.3 |
| "When they/the … ask" | 12 | **72.3** / 90.7 | 19.6 / 15.3 | 3.5 / 4.2 |

Pay and company hooks earn reach (curiosity) but not engagement. Utility hooks (copyable search tricks) earn both.

### 4.4 Hook length and caption length

- Hook words (5–12, median 8): Spearman vs. reach −0.14 (p = 0.12). OLS with time: −1.5 reach/word (t = −1.1). No effect.
- Hook characters (27–71): ρ = −0.09 (p = 0.31).
- Caption characters (286–678, median 380): ρ = −0.11 (p = 0.21). The top quartile (>414 chars) averaged 80.2 reach against 89–96 for the rest, but this is not significant. Hashtags were 3–4 on 129 of 131 reels, so there is no variation to test.

### 4.5 Video duration and script length

| duration quartile | n | mean reach | eng/1k |
|---|---|---|---|
| 13.5–18.4 s | 33 | 94.4 | 17.7 |
| 18.4–20.8 s | 33 | 89.5 | 19.3 |
| 20.8–23.7 s | 32 | 91.0 | 11.0 |
| 23.7–31.0 s | 33 | 81.3 | 14.2 |

- OLS with time: **−1.2 reach per extra second (t = −1.86)** and **−0.49 reach per extra script word (t = −2.4)**. Within chat and redline the correlation is about −0.25 (not significant on its own).
- Mean duration by format: chat 24.2 s (generated chats 28–31 s), redline 22.1, job_alert 19.3, hack 17.3.
- Speech rate: median 2.72 words/s (about 163 wpm).

### 4.6 Time of day and day of week (ET)

- Slots are 08–09, 11–12, 15, 18–19 and 20–23. Mean reach 85.1 / 89.2 / 89.9 / 92.5 / 88.5, permutation p = **0.92** (0.94 studio-only). Slots are confounded with format: every job alert runs at 08:00, and chat and redline run in the evening.
- Day of week: raw permutation p = 0.0001, but each weekday covers only 4–5 dates. Thursday (−24.6, t = −2.95 after the time trend) holds the 12-03 crash and the 11-19 and 11-26 dips. Not actionable on four weeks of data.

### 4.7 TTS voice

- Kokoro-82M on **130 of 131** reels (one Piper reel), with the default voice `af_heart` (no env override). There is **no voice variation to evaluate**; the only voice variable was speed.
- Audio: −14.7 LUFS integrated, true peak −1.8 dBTP, **LRA 1.3–1.9 LU** (very flat dynamics), no leading silence.

### 4.8 A/B variants (90 studio reels, render and script variants match on all of them)

| dimension | arm A (n, mean reach, eng/1k) | arm B (n, mean reach, eng/1k) | reach p | eng-rate p |
|---|---|---|---|---|
| voice_speed | 1.0 (38, 78.5, 14.4) | 1.08 (52, 88.8, 19.5) | 0.088 | 0.13 |
| caption_size | 66 (13, 90.8, 8.5) | 78 (77, 83.3, 19.2) | 0.38 | 0.083 |
| music_db | −24 (18, 94.7, 11.7) | −30 (72, 81.9, 19.2) | 0.084 | 0.38 |
| job_tip (job alerts only) | True (3, 75.7, 4.4) | False (14, 83.2, 14.6) | 0.66 | 0.30 |

- Nothing is significant.
- Arms are confounded with time. voice_speed 1.0 got 22 of 28 reels in the 11-30 week (the collapse week) and 4 of 30 in the week before.
- **Power:** the engagement-rate SD is 0.0184 per reel. The minimum detectable difference at these sample sizes is 0.011–0.015, which is 70–100% of the mean (0.0158). Detecting a 30% lift in engagement rate needs about 240 reels per arm. **Detecting a 5-pp skip-rate difference (SD ≈ 8.4 pp) needs about 44 reels per arm**, roughly 18 days at 5 reels/day. Only retention-based tests are feasible at this reach.

### 4.9 Generated (Gemini) vs. hand-written library items (chat + redline)

| | n | mean | median | eng/1k |
|---|---|---|---|---|
| hand-written | 43 | 89.7 | 97 | 16.9 |
| generated (`fmt:*:g*`) | 25 | 73.1 | 82 | 14.8 |
| chat hand-written vs. generated | 25 vs. 12 | 87.6 vs. 64.9 | | |
| redline hand-written vs. generated | 18 vs. 13 | 92.6 vs. 80.7 | | |

- Permutation p = 0.031. The gap is confounded with time (generated items started 11-18). Within the overlap window, generated is −5.9 (t = −0.7), and the effect concentrates in December (§3.2).
- The LLM grader gave **every** kept item 8.0, so it carries no ranking information.

### 4.10 Repeats

- **15 library items** were reposted 12–15 days later. **13 of 15 got lower reach** the second time: mean −27.5, median −23, sign-flip p = 0.003.
- About −16 of that is expected from the time trend. The repeat effect itself is −13 to −16 (t ≈ −1.7 to −2.3).
- **18 exact hook-text repeats** in total.
- Job alert "Anduril pays software interns up to $45/hr." reached 173 → 49 → 47. Chat:12 "The recruiter asked your graduation date…" reached 100 → 17. chat:g7 reached 70 → 17.

---

## 5. Which posts earned likes, saves and shares, and what they share

Top reels by 3·shares + 2·saves + likes:

| post | format | reach | L / S / Sh | hook |
|---|---|---|---|---|
| 60 | redline:1 | 123 | **5 / 4 / 3** | Recruiters skip bullets that start like this. |
| 104 | hack:6 | 106 | 1 / 3 / **5** | Find internships that mention visa sponsorship with one search. |
| 19 | hack:3 | 159 | 0 / 1 / 4 | Search every Lever job board with one line. |
| 68 | redline:17 | 98 | 1 / 0 / 4 | Rewrite your open source bullet like this. |
| 102 | chat:3 | 109 | 1 / 1 / 2 | When you don't know the answer in an interview. (lowest skip: 62%) |
| 24 | hack:5 | 104 | 2 / 2 / 1 | Use Google's date filter for job hunting. |
| 50 | redline:g4 | 103 | 0 / 0 / 3 | Wrote SQL is the most generic phrase on CS resumes. |
| 57 | chat:17 | 99 | 1 / 1 / 2 | When the recruiter says the role is filled, reply this. |
| 72 | hack:1 | 85 | 2 / 2 / 1 | This LinkedIn filter hides senior roles for you. |
| 111 | hack:8 | 98 | 1 / 2 / 1 | Get LinkedIn jobs from the last 24 hours only. |

- Reels with ≥2 shares: 10. Of these, 4 are redline, 2 hack, 2 chat and 2 job alert; one is generated. Job alerts that got shares named a high or odd number ("Snowflake … $230K/yr", "Ramp … $12,500/mo").
- Reels with ≥2 saves: 16. Of these, 6 are hack and 4 are generated items.

**What they share.**
1. A **copy-paste artifact**: a search string or URL edit, or a before/after bullet. This is "utility you send to a friend".
2. A **specific sub-audience or pain**: visa sponsorship, Lever boards, "recruiters skip".
3. A **loss/negative frame plus a concrete fix**.
4. **Hand-written** items (9 of the top 10).

Pay-number hooks pull reach but rarely engagement. Generic "When they ask X, say this" scripts are the weakest.

---

## 6. Carousels: reach about 1

| post | date | reach | likes |
|---|---|---|---|
| 5 | 11-08 | 3 | 1 |
| 32 | 11-15 | 1 | 0 |
| 67 | 11-22 | 0 | 1 |
| 101 | 11-29 | 1 | 0 |
| 135 | 12-06 | 0 | 0 |

Each is 10 text slides listing 8 roles, many outside the US (Doha, Dublin, Paris, Belgrade, Warsaw, Zurich, Bangalore). The caption reads "Save this so you can apply later".

**Why reach is about 1:**
1. Feed posts go mainly to followers' Feed, while "the majority of what you see [in Reels] is from accounts you don't follow" and the same holds for Explore ([Instagram Ranking Explained, Mosseri, 2023-05-31](https://about.instagram.com/blog/announcements/instagram-ranking-explained)). With 1–7 followers there is nobody to show a feed post to.
2. Secondary coverage of a Nov-2026 Mosseri interview says carousels *with added music* can surface in the Reels viewer ([Uppbeat, 2026-11-03](https://uppbeat.io/blog/creator-news/whats-working-on-instagram-right-now-carousels-and-sends-says-adam-mosseri)). The Graph API's `audio_name` is Reels-only, and there is no music parameter for carousels ([IG User Media reference](https://developers.facebook.com/docs/instagram-platform/instagram-graph-api/reference/ig-user/media)). API carousels therefore get no non-follower entry point. This last step is inference.
3. Text-wall slides and international roles make them low-interest even for followers.

**Collateral damage:** the carousel triggers the metrics downgrade (§1.1), and its 2-likes-over-5-reach ratio made it the top format and category (×1.6) in both learning loops.

---

## 7. CTA audit (own posts)

- Caption ending: **108 of 131** reels end with a generic question. The top four:
  - "Which interview question should I do next?" ×37
  - "What bullet should I fix next?" ×31
  - "Which company should I check next?" ×24
  - "Got a search trick? Drop it below." ×16
- Result: **0 comments.**
- Voice-over ending: **128 of 131** end "Send this to …" (71 also say "Save this"). **1 of 131** asks to follow. **0** ask to comment.
- With mean watch time about 2.5 s, the spoken CTA (at about 20 s) is heard by very few people (§2.4).

---

## 8. Competitor radar (trend_posts)

### 8.1 Data quality

- **10 of 16** watchlist accounts returned data. Business Discovery skipped sajjaadkhader, neetcode, thecodingsloth, codewithvincent, techwithtim and careerswithmeg.
- 394 posts: 304 REELS, 90 FEED. 35 are older than 2025 (jomakaze 2022; simplify.jobs 2024–25). The all-time top "outperformer" (simplify.jobs, 601×, "when the clock hits 5 i'm out of there") is from July 2024.
- Radar ratio = (likes + 3·comments) / account median. The ×3 comment weight **inflates comment-gated posts**, so I also report like-only multipliers.
- Analysis base: 2025+, ≥3 days old at fetch, not sponsored, likes visible. That gives **311 posts**; I removed 29 sponsored, 18 with hidden likes, 12 too fresh and 35 pre-2025.
- The app's topic regex leaves 184 of 394 posts untagged.

### 8.2 Accounts

| account | followers | posts | median likes | median comments | median eng/follower | ≥2× posts | max ratio | % comment-gated |
|---|---|---|---|---|---|---|---|---|
| allenvert | 204,651 | 52 | 1,725 | 46.5 | **1.11%** | 11 | 10.8 | 33% |
| zero2sudo | 107,378 | 33 | 620 | 63 | 0.67% | 4 | 6.4 | 21% |
| arjay_the_dev | 273,479 | 59 | 1,505 | 34 | 0.56% | **23** | 14.9 | 9% |
| levels.fyi | 1,434 | 30 | 8 | 0 | 0.56% | 4 | 3.1 | 0% |
| joinhandshake | 88,282 | 42 | 344 | 20.5 | 0.48% | 12 | 45.1 | **55%** |
| conniecodes | 91,274 | 34 | 145 | 11 | 0.17% | 15 | **289.4** | 12% |
| simplify.jobs | 45,594 | 30 | 46 | 2 | 0.10% | 6 | 601.6 (2024) | 0% |
| salarytransparentstreet | 1,012,058 | 45 | 800 | 21 | 0.08% | 10 | 16.2 | 0% |
| wonsulting | 224,306 | 38 | 42.5 | 2 | **0.02%** | 7 | 8.1 | 0% |
| jomakaze | 210,558 | 31 | 40,690 | 276 | 19.5% (2022 data) | 8 | 6.1 | 0% |

Brand and faceless-style accounts (wonsulting, simplify, salarytransparentstreet by followers) engage 10–50× less per follower than creator-led ones (allenvert, zero2sudo, arjay).

### 8.3 CTA and hook archetypes (311-post base)

"Within-account" is the weighted median-ratio multiplier for flagged vs. unflagged posts **inside the same account**.

| archetype | posts | accounts | median ratio (rest) | % ≥2× (rest) | median like-mult | median comment-mult | **within-account multiplier** |
|---|---|---|---|---|---|---|---|
| **"Comment 'X' and I'll send you …" lead magnet** | **44** | 5 | **2.38** (0.95) | **55%** (21%) | **1.73** | **7.96** | **4.3×** (5 accts) |
| series / episode ("Ep 2 …", "part 1 of my series") | 4 | 3 | 6.01 (1.00) | 75% (25%) | 6.15 | 2.10 | (n too small) |
| job list / roles posts | 42 | 3 | 1.09 (0.97) | 29% (25%) | 1.08 | 1.72 | 2.5× (driven by comment-gated lists) |
| contrarian / curiosity question ("X vs Y?", "Should you…?", "Is it possible to … in a week?", "If AI…, why…?") | 49 | 6 | 1.28 (0.96) | 37% (23%) | 1.25 | 1.41 | **1.8×** (4 accts) |
| salary "how much does X make?" | 57 | 6 | 1.00 (1.00) | 23% (26%) | 1.00 | 0.82 | 1.4× (3 accts) |
| personal story (first person) | 17 | 6 | 1.23 (1.00) | 29% (25%) | 1.03 | 1.01 | 1.3× |
| tutorial / how-to / "N resources" | 20 | 6 | 1.22 (1.00) | 40% (24%) | 1.10 | 1.85 | 1.2× |
| numbered list in hook | 15 | 5 | 0.89 (1.00) | 13% (26%) | 0.81 | — | geo like-mult 0.48 vs. 0.87 (p = 0.11) |
| news / hot take | 6 | 3 | 0.63 (1.00) | 0% (26%) | 0.60 | 1.00 | 0.6× |

**Within-account detail for the comment-keyword lead magnet.** Like multipliers rise as well as comments in three of five accounts, so the lift is not only ratio inflation. Correlational only.

| account | gated n | median ratio gated / rest | like-mult gated / rest | comment-mult gated / rest | % ≥2× gated / rest |
|---|---|---|---|---|---|
| allenvert | 11 | 5.03 / 0.76 | 2.38 / 0.75 | 50.4 / 0.51 | 73% / 30% |
| **joinhandshake** ("Comment 'Cool Jobs' …" job-list carousels, the closest analog to @careerstacked) | 23 | **1.84 / 0.38** | 1.28 / 0.56 | 7.6 / 0.15 | **48% / 11%** |
| conniecodes | 2 | 17.7 / 0.37 | 17.0 / 0.38 | 31.9 / 0.46 | 100% / 40% |
| zero2sudo | 4 | 2.17 / 0.96 | 0.97 / 1.00 | 6.2 / 0.87 | 50% / 4% |
| arjay_the_dev | 4 | 0.94 / 1.00 | 0.64 / 1.00 | 1.2 / 1.0 | 25% / 26% |

**Examples (ratio, likes, comments):**
- conniecodes "Comment 'TFT' and I will send you all the project file information!": 289×, 47,887 likes, 483 comments.
- conniecodes "Episode 2 of learning beginner electronics projects. Comment 'ESP' …": 115×, 15,671 likes, 1,305 comments.
- joinhandshake "🚨REMOTE ROLES HIRING NOW🚨 … Comment 'Cool Jobs' below and we'll send you the link!": 45×, 6,872 likes, **6,288 comments**.
- joinhandshake "Comment 'Cool Jobs' and we'll send you a link to roles that are remote!": 13×, 3,131 likes, 1,305 comments.
- joinhandshake visa-sponsorship roles, same CTA: 8.6×, 1,285 likes, 1,127 comments.
- allenvert "Comment 'mac' and I'll send you the guide…": 4.7×, 16,060 likes, 3,494 comments.
- allenvert "How to MASTER Python. Comment 'Python' …": 3.7×, 9,387 likes, 3,802 comments.
- arjay_the_dev "Lean 4 vs $12 server?": 14.9×, 26,439 likes. "If AI has solved coding, why was Microsoft down yesterday?": 8.9×, 7,603 likes, 721 comments. "Should you scale your DB up or out?": 7.4×. "Why does AI never pick Java?": 6.7×. Within arjay, curiosity questions run 4.6× likes vs. 0.74×; 75% are ≥2× vs. 17%.
- conniecodes "Is it possible to study for a system design interview … in a week?": 168×, 28,261 likes.
- salarytransparentstreet "how much does a circus school owner make?": 16×. "how much do tech workers make?": 5.2×.
- allenvert "Why I chose computer science": 10.8×, 27,655 likes. "Ep 2 | Reading Designing Data Intensive Applications so you don't have to": 7.9×.

**Sponsored posts** (#ad, partner, commissioned): 29 posts, median ratio 0.1–0.3. They underperform heavily, which matters for monetisation pacing.

### 8.4 Topic tags (the app's regex) and the trend weights

| topic | n | geo-mean ratio | % ≥2× |
|---|---|---|---|
| job_list | 77 | 1.54 | 26% |
| market | 19 | 1.07 | 16% |
| interview | 57 | 0.95 | 19% |
| pay | 92 | 0.91 | 23% |
| none | 184 | 0.73 | 27% |
| resume | 13 | 0.69 | 15% |
| search_hack | 24 | 0.63 | 17% |

In the 30-day window used by `trend_format_weights`, **no topic beats the 28.4% base outperformer rate**: interview 28.6%, pay 18.5%, job_list 15.0%, resume 16.7%, market 16.7%, search_hack 0%. 58% of outperformers are untagged. The weights it produces are noise (§1.3).

---

## 9. Growth math: is 100k in 12 months possible on the current trajectory?

- Current summed reach: about **372 per day** overall and **about 253 per day in December**. At **0.6 follows per 1,000 reach** that is about 0.22 followers/day, or **about 80 followers per year**.
- 100k in 365 days needs about **274 net followers per day**:

| follows per 1k reach | reach/day needed | per reel at 5/day | multiple of today's per-reel reach (~89) |
|---|---|---|---|
| 0.5 (today) | 548k | 110k | ~1,230× |
| 1 | 274k | 55k | ~615× |
| 2.5 | 110k | 22k | ~246× |
| 5 | 55k | 11k | ~123× |
| 10 | 27k | 5.5k | ~62× |

- Since reach never exceeds about 2× the test pool (§2.1), **the plan has to produce breakouts**: reels that pass the first test and get expanded. Expansion hinges on retention (Mosseri: watch time, likes per reach, sends per reach; sends especially for unconnected reach and new creators — [SMT 2025](https://www.socialmediatoday.com/news/instagram-shares-algorithm-insights-2025/738034/), [Uppbeat 2026](https://uppbeat.io/blog/creator-news/whats-working-on-instagram-right-now-carousels-and-sends-says-adam-mosseri)). The skip rate has to fall from about 82% to well under about 60–65% before any of the other levers can matter (inference). The 62% and 66% chat reels are the account's only data points in that range.

---

## 10. Platform facts relevant to the fixes (primary docs)

- **REELS-only metrics:** `ig_reels_avg_watch_time` and `reels_skip_rate` (marked "estimated / in development"). `views`, `reach` and `shares` cover FEED, REELS and STORY. `follows` and `profile_visits` are FEED/STORY only. Missing data returns an empty set, not 0. Data can be delayed up to 48 h. ([IG Media Insights](https://developers.facebook.com/docs/instagram-platform/reference/instagram-media/insights))
- **Account-level metrics:** `reach` has breakdowns `media_product_type` and `follow_type` (FOLLOWER / NON_FOLLOWER). `follows_and_unfollows` is not returned below 100 followers. The latest API version is v27.0; the app pins v24.0. ([IG User Insights](https://developers.facebook.com/docs/instagram-platform/api-reference/instagram-user/insights))
- **Publishing parameters** ([IG User Media reference](https://developers.facebook.com/docs/instagram-platform/instagram-graph-api/reference/ig-user/media); [markdown version](https://developers.facebook.com/documentation/instagram-platform/instagram-graph-api/reference/ig-user/media.md)):
  - **`poll_attachment`**: a "caption add-on poll" with `option_a`/`option_b` required and `option_c`/`option_d` optional, each 1–25 chars. The caption becomes the poll question. Facebook Login only.
  - **`is_comment_prompt_used`**: a "caption add-on comment prompt" where the caption becomes the prompt users answer in the comments. Facebook Login only.
  - The two cannot be combined. Neither works on stories or carousel children; for carousels they go on the container.
  - These contradict the brief's "no polls via API" assumption. They need a live test, because the app pins v24.0 and its `create_media_container` silently retries without **all** optional fields when any one is rejected, which would also drop `thumb_offset` and `is_ai_generated`.
  - Also available: `trial_params` (`MANUAL` / `SS_PERFORMANCE`), `collaborators` (up to 3, Reels/feed/carousel), `audio_name` (Reels only, renamable once), `cover_url` (takes precedence over `thumb_offset`), `is_ai_generated`.
- **Comments:** reading and posting comments needs `instagram_manage_comments` plus `instagram_basic` and `pages_read_engagement` ([IG Media Comments](https://developers.facebook.com/docs/instagram-platform/instagram-graph-api/reference/ig-media/comments)). A "comment X and I'll send it" lead magnet cannot be honestly fulfilled without comment-reply or DM permissions, so it must stay switched off until those exist.
- **AI labeling:** per TechCrunch's report of Instagram's statement, AI labels are "informational and don't affect distribution", while unlabeled realistic AI content becomes "ineligible for recommendations to new audiences", and repeat offenders lose recommendations entirely ([TechCrunch, 2026-12-02](https://techcrunch.com/2026/12/02/instagram-cracks-down-on-undisclosed-realistic-ai-generated-content/)). Keep `is_ai_generated=true` for any realistic synthetic voice.
- **Originality** (context): secondary reports say the 2026 originality update removes accounts that mainly repost others' content from non-follower recommendations, judged over about a month of output ([PetaPixel, 2026-04-30](https://petapixel.com/2026/04/30/new-instagram-policies-target-reposted-content/) — search-result summary only; the page returned 403 to my fetch). Not directly applicable, since content here is original, but it argues against near-duplicate self-reposts.

---

## 11. The 10 most important data-backed conclusions

1. **Fix the insights collector before anything else.** Request metrics per `media_product_type`: REELS gets FULL, FEED/carousel gets FEED-valid metrics. On error, downgrade per post, never for the whole run. Persist raw time-series snapshots instead of overwriting. Also log account-level `reach` by `follow_type`. Today 95.6% of rows have no retention data, and the DB keeps none long-term.
2. **Rebuild every learning function around retention, with minimum-reach guards and no imputation.** Drop rows with missing skip from retention terms instead of imputing 90. Exclude any format or category with under about 20 reach per post. With the fix applied to today's data, format order becomes hack 1.6 > redline 1.3 > job_alert ≈ chat 0.8 > spotlight 0.6, the opposite of what the planner used.
3. **Retention is the bottleneck, not posting volume.** Skip is about 82% (62–93%), average watch is about 2.5 s (11% of the runtime), and reach clusters around 94 with no tail. Engagement rate is uncorrelated with reach (ρ = 0.045). The first 1–2 seconds (visual pattern interrupt plus spoken hook) are the highest-leverage change. The two reels at 62% and 66% skip are the template to study.
4. **Make more hacks and before/after rewrites; cut generic chat scripts.** Hack reels: +22 reach (p = 0.005), 25 vs. 15 engagement per 1k, 7.5 shares per 1k, and 88% earned at least one action. Chat reels: −14 reach (p = 0.013), 2.4 shares per 1k. The 9-item hack library ran dry on 12-01, and that is when December's fallback to chat began. Grow the hack and redline libraries first.
5. **Stop repeating content, and gate generated items on measured performance, not an LLM grade.** Second uses lost reach in 13 of 15 pairs (−27.5 mean, p = 0.003). December generated items averaged 49 reach against 89 for fresh hand-written ones (dec×gen −33, t = −2.65). Every generated item got the same grade (8.0). The "When they ask…" template fell from 99 to 45. Track generated vs. hand-written under the `fmt:*:g*` prefix.
6. **Carousels: stop them or redesign them.** Reach was 3, 1, 0, 1 and 0 (5 total). Feed posts go mainly to followers ([Instagram Ranking Explained](https://about.instagram.com/blog/announcements/instagram-ranking-explained)), and there are 7. They also poisoned both learning loops (×1.6). Turn the Sunday roundup into a reel, or keep carousels only after the account has an audience and exclude them from format and category learning.
7. **Comments are 0 across 136 posts because the CTA is unseen and low-stakes.** 108 of 131 captions end with a generic "Which … next?" and 128 of 131 voice-overs end "Send this to …" at about 20 s, after roughly 89% of viewers have gone. Move the participation ask on-screen in the first seconds and into the caption's first line. Use the documented `poll_attachment` and `is_comment_prompt_used` caption add-ons, which need no new permission (Facebook Login), test them on the pinned API version, and fall back without dropping other optional fields.
8. **The niche's strongest engagement bait is the comment-keyword lead magnet**, and it can only be used once it can be fulfilled. It appears on 44 competitor posts: 55% vs. 21% outperform, about 4.3× within-account, 1.7× likes and 8× comments. joinhandshake's job-list "Comment 'Cool Jobs'" posts run 1.84 vs. 0.38. Build the comment-reply or DM fulfilment to switch on automatically when `instagram_manage_comments` or messaging permissions appear. Never promise a DM the system cannot send. Meanwhile use fulfillable variants: polls, comment prompts, and "pick the next company" content driven by poll results.
9. **Adopt the second-best proven hook family now: contrarian or curiosity questions with concrete stakes** ("X vs Y?", "Is it possible to … in a week?", "If AI …, why …?"). These earn 1.8× within-account and 37% vs. 23% outperformers, and they fit a faceless format. Keep pay numbers as reach-bait but pair them with a utility payoff: $ hooks get reach (92.5) but the lowest engagement (10.8 per 1k). Skip numbered-list hooks (0.48× likes) and news takes (0.6×). Series and episode framing (6× median, n=4) is worth a test.
10. **Run only experiments that can detect something, and judge growth on follow-through.**
    - Engagement-rate A/B tests need about 240 reels per arm. Skip-rate tests need about 44 per arm for a 5-pp effect. Use retention (skip, average watch) as the primary outcome. Randomise arms *within each day* to remove time confounding.
    - The voice was never tested: Kokoro `af_heart` on 130 of 131 reels. A voice and pacing test is the first experiment to run once retention data flows.
    - Follow-through is 0.60 per 1,000 reach (0–1.0 by week). 100k in 12 months needs about 274 followers per day: roughly 550k reach per day at today's conversion, or about 55k per day at 5 per 1k. That means breakouts of 10k+ reach per reel, which no current reel approaches.
    - Hold the weekly report to these metrics: summed reach, skip, average watch, sends per reach, followers gained per 1k reach. It currently shows "views: 122" for a ~2,000-reach week.
