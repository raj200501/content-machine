# content-machine: pipeline map for a regression-safe upgrade

**Prepared:** 2026-12-09. This is a read-only staff-engineer onboarding audit.

**Scope:** `/home/user/content-machine`, mapped end to end. Nothing under the repo was modified.

**Evidence base:**
- **Code:** `main` at `1021b1f` ("Weekly report 2026-12-07"). The in-flight workflow branch `wip/reliability` is at `4314a4d`.
- **Production DB:** taken from `origin/state` at `7ae30a7` (2026-12-08 17:35 UTC) and copied read-only to `a snapshot of the state DB (not kept) state.db`.
- **GitHub Actions:** the last 60 `automation.yml` runs, plus logs for the failed runs.
- **Tests:** the full suite, run in a scratch copy at `scratch/testcopy`.
- **Meta docs:** developer docs and changelogs fetched on 2026-12-09.

**Privacy:** no account or owner identifiers were sent to any web search or outside service. Only official doc URLs were fetched.

---

## 0. Executive summary

- **How the pipeline runs.** It is one process.
  - `clock.yml`, or the cron in `automation.yml`, starts the run.
  - `scripts/needs_work.py` runs as a stdlib-only pre-check.
  - `./scripts/run_with_public_media_tunnel.sh python -m app.cli automation-tick` then calls `app.workflows.automation_tick.run_automation_tick`, which calls `_tick`.
  - `_tick` refreshes sources once a day, plans the day once a day, and renders and publishes at most one post per tick. From 07:30 it collects insights and trends once a day. `grow_libraries` runs weekly.
  - All state lives in one SQLite file. It is restored from the Actions cache, with a daily force-pushed `state` branch as backup.
- **The learning loop is effectively blind.**
  - 130 of 136 `post_insights` rows have no views, watch time or skip rate. Their `raw_json` holds only `reach,saved,shares,likes,comments`.
  - Cause on `main`: `collect_insights` drops to `CORE_METRICS` for every post after the first carousel it meets, and `INSERT OR REPLACE` then overwrites any good rows.
  - The per-post fallback that fixes this is on `wip/reliability` (`c23ab9d`), which is not merged.
  - Still missing: a backfill of posts older than 14 days, and an upsert that cannot erase good values.
- **The scoring is wrong even with data.**
  - Scores divide by tiny reach. Carousels with reach 0–3 get the maximum weight of 1.60. Every other category sits on the 0.60 floor, so category learning changes nothing at 5 posts a day. I checked this with `scaled_daily_buckets`.
  - Learning is keyed on the slot category, not on the format that was actually rendered.
  - The A/B bandit settled on noise. For example, `caption_size` 78 was used in 91 of 104 reels, and `music_db` −30 in 85 of 104.
- **The data that does exist is very bad.**
  - The 6 reels with retention data show 79.7–92.2% skip rate and 1.3–3.9 s average watch time.
  - Median weekly reach fell from 102 (ISO week 46) to 88 (week 49), and to 61 in the 5 posts of week 50.
  - All 136 posts have 0 comments. Across all posts there are 70 likes, 66 saves and 48 shares in total.
  - Follower count is not recorded anywhere in the DB.
- **Reliability.**
  - On Dec 8, 5 scheduled ticks failed with `quick tunnel provisioning failed with status 429`. Only 1 of 5 slots posted that day.
  - The whole tick, including planning and insights, runs inside the tunnel wrapper, so a tunnel failure kills all of it.
  - `wip/reliability` adds retries and a resumable direct-upload fallback.
- **Three new levers need no new permission.** Meta's own changelogs show three 2026 Graph API features the code does not use. All are listed as "Applies to all versions", so they work on the repo's `v24.0`, which stays available until Feb 18, 2028.
  1. **Caption add-ons** (Sep 28, 2026): a poll or a comment prompt. Instagram API with Facebook Login only, which is what the repo uses.
  2. **Audio API** (Jun 1, 2026): search trending music or original sounds that are authorized for third-party use, then attach one with `audio_configuration`. It needs only `instagram_basic` and `instagram_content_publish`.
  3. **Richer metrics:** `reposts`, `reels_skip_rate`, IG Media `reposts_count`/`shares_count`, and Business Discovery `view_count`.
- **Comment features need permissions the token may lack.**
  - Comment replies and a seeded first comment need `instagram_manage_comments`. Private-reply DMs also need `instagram_manage_messages`.
  - The engine must probe scopes and degrade gracefully.
  - It must not store commenter usernames or comment text: the repo is public, and so is the DB on the `state` branch.
- **Publishing is fragile for new optional parameters.**
  - `create_media_container` drops all optional fields on any non-190 error, and only logs it.
  - `publish_container` keeps only `id`. It discards the response's `config_issue` (for example `CAPTION_NOT_ATTACHED`) and `caption_add_on_attachment_status`.
- **Schema changes are the top regression trap.**
  - `init_db` only runs `CREATE TABLE IF NOT EXISTS`, and `PRAGMA user_version` is 0.
  - Tests build fresh DBs, so a new column would pass every test and then fail with "no such column" on the restored production DB.
- **Tests and CI.**
  - All 63 tests pass in 42 s.
  - No workflow runs tests. On `claude/**` pushes, the only check is a dry-run render preview.
  - CI has plenty of headroom: median tick 1.1 min, p90 4.1 min, maximum 13.0 min, against a 30-minute timeout.

### 0.1 Production facts (state DB snapshot and Actions history)

| Metric | Value | Source |
|---|---|---|
| Published posts | 137 (2026-11-07 → 2026-12-08) | `published_posts` |
| Insight rows | 136 (the Dec 8 post has not been fetched yet) | `post_insights` |
| Rows with views, avg watch and skip rate | **6 / 136**. All published after the latest carousel (Dec 6 16:34 UTC) | `post_insights.raw_json` key sets: 130 core-only, 6 full |
| Skip rate (6 rows) | 79.7, 80.8, 82.1, 86.7, 92.0, 92.2 % | `post_insights.skip_rate` |
| Avg watch time (6 rows) | 1.3–3.9 s | `post_insights.avg_watch_ms` |
| Reach | mean 85.8, max 173. Carousels 0, 0, 1, 1, 3 | `post_insights.reach` |
| Median reach by ISO week | wk46 102 · wk47 92.5 · wk48 98 · wk49 88 · wk50 61 (5 posts) | joined query |
| Engagement totals | likes 70 · saves 66 · shares 48 · **comments 0** | `post_insights` |
| Verbatim hook repeats | 21 of 137 posts. Median reach 92 on repeats vs 103 on first airing | `scripts.hook` |
| Formats planned | chat 45 · redline 33 · job_alert 28 · legacy (no format) 22 · hack 22 · carousel 5 · spotlight 5 | `scripts.metadata_json.format` |
| A/B allocations | caption_size 78:91 vs 66:13 · music_db −30:85 vs −24:19 · job_tip False:80 vs True:24 · voice_speed 1.08:59 vs 1.0:45 | `scripts.metadata_json.variant` |
| Trial reels | False in 131 posts, missing in 6 (followers < 200) | `published_posts.metadata_json.trial_reel` |
| Followers history | **not recorded** (no `daily_metrics` name contains "follower") | `daily_metrics` |
| `PRAGMA user_version` / journal | 0 / WAL | DB pragma |
| Automation run time (last 60) | median 1.1 min · p90 4.1 · max 13.0 (Dec 7 20:02) | Actions API |
| Automation failures (last 60) | 9, all in step "Run automation tick". Latest 3 checked: TryCloudflare 429 | job logs |
| Repo visibility | public (so `clock.yml` relays work). The `state` branch, which holds the DB, is public | Actions API / repo metadata |

---

## 1. End-to-end data flow (exact function names)

### 1.1 Triggering

1. **`clock.yml`**
   - Triggers: dispatch, plus cron `41 */6 * * *` as a safety net. `timeout-minutes: 355`.
   - Runs `scripts/clock.py`. It waits for `CLOCK_SLOTS="08:02,09:02,11:32,12:32,15:02,16:02,18:32,19:32,22:02,23:02"` (New York time). At each slot it runs `gh workflow run automation.yml --ref main -f publish_now=0 -f force=false`, then hands over to a fresh clock run.
   - It exits when the repo is private. The repo is currently public, so it runs.
2. **`automation.yml`**
   - Cron `7,22,37,52 0-4,11-23 * * *` plus `workflow_dispatch`.
   - Concurrency group with `cancel-in-progress: false`. Job `timeout-minutes: 30`.
3. **State restore.** `actions/cache/restore@v4` restores `output/content_machine.db` using `restore-keys: content-machine-state-`, which picks the newest entry. If there is no hit, it runs `git fetch origin state` and `git show FETCH_HEAD:content_machine.db`.
4. **`python3 scripts/needs_work.py output/content_machine.db`** (stdlib only). It emits `run` and `plan`. It must mirror the rules in `automation_tick`: posting window 07:30–23:30, 100-minute gap, 12-hour stale window, and "plan needed / insights needed".
5. **`python -m app.cli init-db`.** Runs `Database.init_db()`, which is `executescript(SCHEMA)`.
6. **`./scripts/run_with_public_media_tunnel.sh python -m app.cli automation-tick`.**
   - The wrapper starts `python -m http.server` on 127.0.0.1:8787 and a `cloudflared` quick tunnel, then exports `PUBLIC_MEDIA_BASE_URL`.
   - **The whole tick runs inside the wrapper.**
7. **`app.cli automation-tick`** calls `app.workflows.automation_tick.run_automation_tick(db, settings)` and writes `output/last_tick.json`. `run_automation_tick` calls `_tick(...)`, then `app.writing.library_growth.grow_libraries(db, settings)` if trends ran in this tick.

### 1.2 Stage-by-stage

Gates in `_tick` use local time (`TIMEZONE=America/New_York`).

| Stage | Entry function | Key callees, in order | DB reads | DB writes | Gate |
|---|---|---|---|---|---|
| **Ingest** | `app.workflows.refresh_sources.run_refresh_sources(db, settings)` | `app.source_ingest.load_source_definitions` → per source: `rss_ingest.ingest_feed` / `jobs_ingest.ingest_job_board` (`_greenhouse` + `_greenhouse_pay` with `pay_transparency=true`, `_lever`, `_ashby` + `_ashby_pay` with `includeCompensation`, `_generic_html`) / `youtube_ingest.ingest_youtube` (disabled) → `dedupe.normalize_title` → `Database.source_item_exists` → `touch_source_item` or `insert_source_item` (INSERT OR IGNORE) | `sources` | `source_items`, `daily_metrics(sources_ingested, relevant_items_found)` | ≥ 00:15, no `sources_ingested` metric today |
| **Plan + script** | `app.workflows.plan_day.run_plan_day(db, settings, run_date)` | `day_schedule` → `insights.category_weights` → `planning.topic_mixer.build_daily_topics` (`open_postings` drops roles featured in the last 14 days and postings not seen for 3 days; `_job_groups`; `_build_topics` via `taxonomy.scaled_daily_buckets`; `_with_weekly_roundup` on Sunday) → `insights.hook_weights` → recent `hook_id`s → `insights.hook_examples` → optional `idea_engine` (off) → `format_planner.DayPlanner(...)`, `.set_format_weights(insights.format_weights, trends.trend_format_weights)`, `.add_generated(...)` from `generated_items` → `insights.generated_share` → per topic `Database.insert_content_topic` → `DayPlanner.build(topic)` (which calls `experiments.choose_variant` and a `formats.<builder>`) → `format_planner.to_package` (studio path) **or** `script_writer.build_script` + `fact_guard.guard_script` + `caption_writer.build_caption` (legacy path) → `insert_script` → `insert_claim` → `create_publish_job` | `source_items`, `scripts`, `post_insights`, `trend_posts`, `generated_items` | `content_topics`, `scripts` (status `planned`, `metadata_json={format, scenes, hook_id, word_count, source_item_ids, variant}`), `extracted_claims`, `publish_jobs` (status `planned`; caption is frozen here as `caption + "\n\n" + hashtags`) | ≥ 00:45 and fewer than `POSTS_PER_DAY` (5) scripts today |
| **Render** | `app.workflows.render_batch.run_render_batch(db, settings, count=1, scheduled_before=now)` | `Database.list_renderable_scripts(day, limit=wanted+4, scheduled_before)` → `media.video_provider.render_with_fallback(settings, script_row, output_root)` → `media.quality_check.validate_render` → media and render-job records → `mark_publish_job_ready` | `scripts`, `publish_jobs` | `media_assets`, `render_jobs`, `publish_jobs` (`ready`), `scripts` (`rendered`, `render_failed` or `rejected`) | Live: only when `_hold_reason` is empty (posting window and gap). `expire_stale(cutoff)` runs first |
| **Publish** | `app.workflows.publish_batch.run_publish_batch(db, settings, limit=1)` | `publishing.publish_queue.publish_due_jobs` → `post_history.too_similar` (0.87 → `blocked_duplicate`) → status `publishing` → `InstagramMetaPublisher.publish_reel(render_path, caption, slug, thumb_offset_ms, category)` or `.publish_carousel(...)` → `Database.insert_published_post(metadata=result)` | `publish_jobs`, `render_jobs`, `media_assets` | `publish_jobs`, `published_posts`, `daily_metrics(posts_published, duplicate_prevention_blocks)` | Same tick as render. On `missing_media` the job returns to `planned` and the tick retries |
| **Insights** | `publishing.insights.collect_insights(db, settings, days=14)` | `Database.posts_for_insights(14)` (newest first) → `GET {media_id}/insights?metric=…` → `_values` → `Database.upsert_post_insights` (INSERT OR REPLACE) | `published_posts` | `post_insights`, `daily_metrics(insights_collected)` | ≥ 07:30, once a day, inside try/except |
| **Trends** | `publishing.trends.collect_trends(db, settings)` | Business Discovery for each of 16 `WATCHLIST` accounts. Ratio = (likes + 3×comments) / account median | — | `trend_posts` (created lazily), `daily_metrics(trends_collected)` | ≥ 07:30, once a day, inside try/except |
| **Library growth** | `writing.library_growth.grow_libraries(db, settings)` | Gemini through the OpenAI-compatible `LLM_BASE_URL`; rule checks; grader keeps items scoring ≥ 8 and revises 6–8 once; `GROWTH_BUDGET_SECONDS=420` | `post_insights`, `generated_items` | `generated_items(kind, payload_json, score, active)` (created lazily) | Weekly, after trends |
| **Learning** (read at plan time) | `insights.category_weights`, `hook_weights`, `hook_examples`, `generated_share`, `format_weights`; `trends.trend_format_weights`; `planning.experiments.choose_variant` (via `_scores`) | — | `post_insights`, `scripts`, `trend_posts` | nothing persisted; computed on each run | at plan / build |
| **Reporting** | `workflows.weekly_report.build_weekly_report` (Mondays, `REPORT.md` pushed to `main`); `workflows.jobs_page.build_jobs_page` (force-push to `gh-pages`); `scripts/health_issue.py output/last_tick.json` (opens or closes an issue) | — | DB | repo branches, issues | workflow steps |

**Dry-run and local mode.** `_tick` takes a separate path when `DRY_RUN=true`. `run_daily` (refresh, plan, render, publish) is what `render-preview` uses.

### 1.3 Flow diagram

```
clock.yml / cron
  └─► needs_work.py ──(run=false)──► exit (~1 min)
        └─(run=true)► init-db ► tunnel wrapper ► automation-tick
            _tick:
              00:15 run_refresh_sources ──► source_items
              00:45 run_plan_day ──► content_topics, scripts(planned), publish_jobs(planned, caption frozen)
                      ▲ learning reads: category_weights, hook_weights, format_weights×trend_format_weights,
                      │                 generated_share, choose_variant(_scores)
              07:30 collect_insights ──► post_insights ─────┘
              07:30 collect_trends   ──► trend_posts ────────┘
              slot  expire_stale → _hold_reason → run_render_batch(1) → render_with_fallback → validate_render
                    → run_publish_batch(1) → publish_due_jobs → publish_reel/publish_carousel → published_posts
            grow_libraries (weekly) ──► generated_items ──► DayPlanner.add_generated
  post-steps: health_issue.py · gh-pages jobs page · Monday REPORT.md push to main
              · cache save (always) · daily state-branch force-push (plan==true) · reels artifact (3 days)
```

---

## 2. Reel formats: definition, selection, rendering, and a checklist for a new one

### 2.1 How a format is defined (`app/writing/formats.py`)

- `STUDIO_FORMATS = {"job_alert","countdown","pay_tiers","redline","chat","hack","spotlight"}`. Only these names are routed to the studio renderer.
- `@dataclass FormatScript(format, variant, lines, scenes, caption, hashtags, jobs=[], variant_settings={})`:
  - `hook` is `lines[0]`.
  - `hook_id` is `f"fmt:{format}:{variant}"`. Here `variant` is the library key, for example `fmt:redline:12`, or `fmt:chat:g34` for a generated item.
  - **Invariant:** `lines` and `scenes` match 1:1 by index. The first line is the hook and the last line is the CTA.
- Builders and the scene `kind`s they emit:

| Builder | Signature | Scenes (kind / stage) |
|---|---|---|
| `job_alert` | `(job: JobRecord, market: Market, rng)` | `alert_hook`, `proof`, `market_bar` (optional), `facts` (optional), `tip` (dropped when variant `job_tip=False`), `cta` |
| `countdown` | `(jobs, market, rng)` | `countdown_intro`, `countdown_item` ×N, `cta` |
| `pay_tiers` | `(jobs, rng)` | `tier_board` stages |
| `redline` | `(index, rng, item=None, key=None)` | 5 lines, kind `redline`, stages hook / weak / strong / why / cta |
| `chat` | `(index, rng, item=None, key=None)` | 6 lines, kind `chat`, stages hook / question / bad / good / why / cta |
| `hack` | `(index, rng)` | 6 lines, kind `hack`, stages hook / before / edit / explain / why / cta |
| `spotlight` | `(jobs, used_companies, rng)` | `spotlight_intro`, `countdown_item` ×N, `cta` |

- **Tip content** comes from `app/writing/libraries.py`: `REDLINES` (20), `CHATS` (18), `HACKS` (9), `ROLE_TIPS` and `role_family`. **The keys are list indices, so these lists are append-only.** Generated items come from `generated_items` with keys `g<id>`; only `redline` and `chat` are wired in, through `DayPlanner.add_generated`.
- **Job data** comes from `app/insight/job_stats.py`: `records`, `JobRecord(top_pay, usd, days_old, pay_headline)` and `market` (`Market` needs at least 8 roles to give a median). Numbers are always computed, never invented.

### 2.2 How a format is chosen (`app/planning/format_planner.py`)

- `TIP_FORMAT` maps categories to formats: resume_portfolio → redline, interview_prep → chat, application_strategy → hack, motivational_community → chat. For `market_context`, `tip_format` picks pay_tiers or chat.
- `DayPlanner.build(topic)` calls `experiments.choose_variant(db, rng)`, then:
  - **Job slots** call `job_format()`. Odd slots get Saturday `pay_tiers` or a ranked `countdown`/`spotlight`. Other job slots get the best-paid `job_alert`.
  - **Tip slots** call `tip_format(category)`. Each format is used at most once a day. Fallbacks run spotlight → pay_tiers → a stale item.
  - **`jobs_roundup`** returns `None`, which sends Sunday's slot to the legacy carousel (`script_writer` plus `render_carousel`).
- `pick_item(fmt, recent_hook_ids, rng, performance, keys)` skips items used in the last 60 scripts and weights the rest by `hook_weights`.
  - It parses `hook_id` as exactly three colon-separated parts.
  - At 5 posts a day, 60 scripts is about 12 days. With 9 hacks and 18 chats, items come back about every two weeks. The DB shows 21 verbatim hook repeats.
- `set_format_weights(own, trends)` sets each weight to `own² × trend`. `_ranked` sorts candidates by that weight.
- `to_package(topic, script, evidence_items)` builds a `ScriptPackage` with:
  - `hashtags[:5]`, `cta = lines[-1]`, `beats = lines[1:-1]`, `fact_status="computed"` (the fact guard is skipped);
  - metadata `{format, scenes, hook_id, word_count, source_item_ids, variant}`.

### 2.3 How it is rendered

**`app/media/video_provider.render_with_fallback(settings, script_row, output_root)`** routes in this order:
1. category `jobs_roundup` → `reel_renderer.render_carousel` (1080×1350 JPEGs plus `carousel.json`);
2. `metadata.format ∈ STUDIO_FORMATS` → `studio.render_studio`;
3. HF video provider (disabled);
4. `renderer=="cards"` → `LocalFallbackReelBuilder`;
5. otherwise `reel_renderer.render_reel` (legacy notes style).

**`app/media/studio.render_studio`** runs these steps:
1. Applies the variant with `settings.model_copy(update={"kokoro_speed": voice_speed, "music_bed_volume_db": music_db})` and sets **module-global** `CAPTION_SIZE[0] = caption_size`.
2. `prepare_assets`:
   - Playwright page captures (`page_capture.capture_pages(jobs, out_dir, timeout_ms=30000)`) for the proof, alert_hook and cta scenes;
   - logos from `logos.logo` (the Google s2 favicon service);
   - mystery tiles.
3. `voice.synthesize_timed_lines(lines, …)` (see §3).
4. One `Shot(spec, line, index, assets)` per line, with `spec = meta["scenes"][index]`. **If a spec is missing it silently reuses the last one.**
5. Frames are drawn through `DRAWERS[kind]`.
   - Registered kinds: alert_hook, proof, market_bar, facts, tip, cta, countdown_intro, spotlight_intro, countdown_item, tier_board, redline, chat, hack.
   - **An unknown kind silently falls back to `scene_tip`.**
   - `draw_shot` draws the handle as a **hard-coded "@careerstacked" at (72,112)**, and `scene_cta` hard-codes it too. `BRAND_HANDLE` is ignored here. The legacy `reel_renderer.prepare_scene` does honor it.
   - Word captions come from `caption_chunks` (3 words / 18 chars), except in `NO_CAPTION_STAGES={"weak","strong","question","bad","good","edit"}`.
6. `compose`: 0.16 s push transitions, plus a 0.3 s punch-in on the first shot.
7. Audio: `sound_events` → `sfx.render_sfx_track`, then `music_bed.generate_music_bed`, then `reel_renderer.mix_audio` (sidechain-ducked bed, SFX, loudnorm I=−14 TP=−1.5, AAC 192k).
8. `reel_renderer.write_word_srt`. Pillow frames are piped as rawvideo to ffmpeg (libx264 veryfast crf 19, 1080×1920, 30 fps).
9. Returns a `RenderArtifact` with metadata `{tts_engine, work_dir, thumb_offset_ms: 300 (fixed), scenes, style: "studio:<format>", variant}`.

**Validation.** `quality_check.validate_render` checks:
- duration 8–60 s and that the files exist;
- caption ≤ 2200 characters;
- the hour is inside the publishing window;
- similarity to the **last 25 scripts** is below 0.86;
- carousels have 3–10 slides.

`render_batch.QUALITY_FLAGS = ("too similar", "outside the", "caption is too long", "unsupported", "carousel needs")` is matched as substrings of the error text. A match, or 2 failed renders, sets the script to `rejected` and the publish job to `skipped`. **Changing an error message's wording changes retry behaviour.**

**Publishing metadata.** `publish_queue` merges the nested render metadata and passes `thumb_offset_ms` to `publish_reel`.

### 2.4 Minimal checklist for a new format

1. **Builder** in `formats.py` that returns a `FormatScript`.
   - `len(lines) == len(scenes)`. Hook first, CTA last.
   - Caption ≤ 2200 characters and ≤ 5 hashtags.
   - Every number must come from `JobRecord`/`Market` or curated library text. No fabricated statistics.
2. **Register the name** in `STUDIO_FORMATS`. Otherwise it renders through the legacy `render_reel`.
3. **Content**, if any: append to `libraries.py` (append-only, because keys are indices), or add a new `generated_items` kind with rule checks in `library_growth.py`.
4. **Drawer(s)** in `studio.py`, registered in `DRAWERS` (otherwise they render silently as `scene_tip`). Also decide:
   - membership in `NO_CAPTION_STAGES`;
   - page captures in `prepare_assets`;
   - SFX cues in `sound_events`.
5. **Planner wiring:** `DayPlanner._keys` / `_build_library` for library formats, plus `job_format` / `tip_format` / `TIP_FORMAT` and `_ranked`. Keys must not contain `:` because `hook_id` must split into exactly 3 parts.
6. **Learning:** `format_weights` picks the format up automatically from `scripts.metadata_json.format`. If a trend mapping makes sense, add it to `trends.TOPIC_FORMATS`.
7. **Duration:** 8–60 s at both voice speeds (1.0 and 1.08). Render time must fit inside one tick (one reel per tick).
8. **Tests:**
   - `tests/test_formats.py`: structure, lines/scenes parity, caption limits;
   - a short render smoke test in the style of `tests/test_reel_renderer.py`;
   - planner routing in `tests/test_planner.py`.
9. **Preview:** push to `claude/**`. `render-preview` renders a dry-run day. Inspect the contact sheets on the `previews` branch.
10. Check that `preview_report.py`, `weekly_report` and the jobs page handle the new `format` string.

---

## 3. Voice: production, selection, and safely adding a TTS engine

### 3.1 How the voice is produced (`app/media/voice.py`)

`synthesize_timed_lines(lines, output_dir, stem, settings) -> TimedVoiceover` works like this:

- **Engine choice.** `settings.tts_engine` (env `TTS_ENGINE`, default `"auto"`) selects:
  - `"silent"` → silence;
  - `"auto"`/`"kokoro"` with `kokoro_available(settings)` → `_load_kokoro(model_path, voices_path)`, using `kokoro_onnx.Kokoro`;
  - anything else → the `app/media/audio_tts.ENGINES` chain: piper → macOS say → espeak → gTTS → silent, via `synthesize_lines`.
- **Synthesis is per line.**
  - Each line goes through `kokoro.create(_spoken_form(text), voice=settings.kokoro_voice, speed=settings.kokoro_speed, lang="en-us")`, with a check that the sample rate is 24000.
  - `_spoken_form` expands money with `_say_money`/`_amount` and acronyms (SWE → "S W E", ML, AI, PM, SRE, NYC, &).
- **Clean-up and timing.**
  - `_trim` removes silence at the edges.
  - `_time_words` and `_word_weights` **estimate** each word's timing from phoneme counts. There is no forced alignment.
- **Assembly.** `_assemble` concatenates the lines.
  - Pauses come from `_pause_after`: 0.32 s after the hook, 0.2 s between lines, 0.55 s at the end.
  - The result is peak-normalized to 0.89 and written as a 24 kHz WAV.
- **Mixing** happens later in `reel_renderer.mix_audio`: music-bed ducking, SFX, loudnorm to −14 LUFS.
- **Model.** Kokoro-82M (Apache-2.0, https://huggingface.co/hexgrad/Kokoro-82M) through `kokoro-onnx<0.7` (https://github.com/thewh1teagle/kokoro-onnx). The files `assets/voices/kokoro-v1.0.onnx` and `voices-v1.0.bin` (about 350 MB) are installed by `scripts/install_kokoro.sh` from the release `model-files-v1.0`. Piper voices are installed by `scripts/install_piper_voice.sh` from https://huggingface.co/rhasspy/piper-voices.

### 3.2 Where voice and speed are chosen

| Knob | Where | Default | Per-reel override |
|---|---|---|---|
| Engine | `Settings.tts_engine` (`TTS_ENGINE`) | `auto` → Kokoro | none |
| Voice | `Settings.kokoro_voice` (`KOKORO_VOICE`) | `af_heart` | none (no voice A/B today) |
| Speed | `Settings.kokoro_speed` (`KOKORO_SPEED`) | 1.0 | `experiments.DIMENSIONS["voice_speed"] = [1.0, 1.08]`, applied in `studio.render_studio` via `settings.model_copy` |
| Pauses | `VOICE_PAUSE_AFTER_HOOK` 0.32 s, `VOICE_PAUSE_BETWEEN_LINES` 0.2 s | — | none |
| Music under the voice | `MUSIC_BED_VOLUME_DB` −24 | — | `music_db` ∈ {−24, −30} |
| Model paths | `KOKORO_MODEL_PATH`, `KOKORO_VOICES_PATH` | `assets/voices/...` | — |

`automation.yml` sets none of the voice variables, so production uses the defaults. The voice cache key is `voices-kokoro-v1.0-${PIPER_VOICE}` on `assets/voices`.

### 3.3 Weaknesses that hurt perceived quality (from reading the code)

- **Per-line synthesis.** Prosody resets at every line, so the read sounds list-like and robotic, and there is no intonation across sentences.
- **Fixed pauses and one speed** for every line. Nothing emphasises the hook.
- **Estimated word timings.** Burned-in word captions can drift from the speech, especially around numbers and acronyms.
- **One stock voice** (`af_heart`) with no testing. Voices and their blends in `voices-v1.0.bin` are unused.
- **Small `_spoken_form` lexicon.** Company names and abbreviations such as "LeetCode", "GPA" and "STAR" rely on Kokoro's G2P.

### 3.4 How to add another TTS engine safely

1. **Contract.** Add a branch inside `synthesize_timed_lines`, before Kokoro, chosen by `settings.tts_engine == "<name>"` (or by an ordered preference list for `"auto"`).
   - It must return float32 mono at **24 kHz** per line. Resample if the engine uses 22.05 or 44.1 kHz.
   - Then reuse `_trim`, `_time_words` and `_assemble`, so the `TimedVoiceover` that `studio` uses is unchanged.
   - Better: synthesize the whole script in one pass, take line boundaries from the engine's alignment or durations, and keep the `TimedLine`/`TimedWord` shape.
2. **Fallback.** Wrap the whole branch in try/except. On a missing model, an exception, a bad sample rate or empty audio, fall back to Kokoro and then to the `audio_tts` chain. Record the engine actually used in `RenderArtifact.metadata["tts_engine"]` (already returned) so learning can segment by engine.
3. **Install and cache.** Write a new install script and give it a **new cache key**. Do not reuse `voices-kokoro-v1.0-*`: a key hit restores the old directory contents, and install steps that only check whether the directory exists would skip the download.
   - Keep downloads under about 1 GB.
   - Budget roughly 3–4 minutes of CPU per reel. The worst tick today is 13 minutes against a 30-minute timeout.
4. **Licence.** The weights must allow commercial use, because monetization is a goal. Kokoro-82M is Apache-2.0. Check every candidate's model licence before adopting it; for example, F5-TTS's published weights and Coqui XTTS-v2 have been released under non-commercial terms. Verify on each model card before use.
5. **A/B test.** Add `experiments.DIMENSIONS["voice"] = ["af_heart", "<new>"]` and apply it in `studio.render_studio` through `settings.model_copy`.
   - Old scripts without the key are ignored by `_scores`.
   - `choose_variant` explores randomly until each value has at least 3 scored reels.
   - **Fix the learning first (§5)**, or the bandit will lock onto noise again.
6. **Tests.** Tests stay offline because `conftest.py` strips the GitHub tokens. Assert that:
   - with the model files missing, the engine path falls back and still returns a valid `TimedVoiceover` (monotonic timings, duration > 0);
   - `tts_engine` is recorded.

---

## 4. Publishing: every Graph API call, tokens, and where engagement features fit

### 4.1 Tokens and credentials

- **Secrets → env:**
  - `INSTAGRAM_ACCESS_TOKEN` is required; it drives the `AUTOMATION_READY` gate.
  - Also `INSTAGRAM_IG_USER_ID`, `INSTAGRAM_APP_ID`, `INSTAGRAM_APP_SECRET`.
  - The `Settings` validator strips whitespace.
- **`InstagramMetaPublisher.publish_credentials()`:**
  - If `INSTAGRAM_IG_USER_ID` is set, it uses the token as-is.
  - Otherwise it calls `GET me/accounts?fields=id,name,access_token,instagram_business_account{id,username}` to get the Page token and IG id.
- **`exchange-token` CLI** → `exchange_for_long_lived_token`:
  - calls `GET oauth/access_token` with `grant_type=fb_exchange_token`, `client_id`, `client_secret` and `fb_exchange_token`;
  - then gets a non-expiring Page token through `me/accounts` (https://developers.facebook.com/docs/facebook-login/guides/access-tokens/get-long-lived).
  - **Data access still expires.** `GROWTH_PLAYBOOK.md` says Jan 6, 2027, while this workflow's task list says 2027-02-05. `wip/reliability` adds `token_status()` via `debug_token`, `token_health.WARN_DAYS=21`, `scripts/check_token.py` and an issue labelled `instagram-access-expiring`.
- **Error handling.** `_request` uses `https://graph.facebook.com/{META_GRAPH_API_VERSION=v24.0}/…`.
  - 4xx raises `MetaAPIError("Meta API {status} on {path}: {type} {code}: {message}")`. The token is never printed and the path has its query string removed.
  - 5xx calls `raise_for_status`.
  - Tenacity makes 3 attempts on `RequestException`.
- **Effective scopes:**
  - `FINISH_REPO.md` lists `instagram_basic`, `instagram_content_publish`, `pages_show_list`, `pages_read_engagement` and `business_management`.
  - Insights work (136 rows), so `instagram_manage_insights` must be present. Business Discovery also works (394 trend rows).
  - `instagram_manage_comments` and `instagram_manage_messages` are **unknown**.

### 4.2 Every Graph API call and the parameters sent

| Purpose | Call | Parameters sent | Code |
|---|---|---|---|
| Resolve Page/IG | `GET me/accounts` | `fields=id,name,access_token,instagram_business_account{id,username}` | `publish_credentials`, `connected_instagram_accounts` (adds `account_type`) |
| Exchange token | `GET oauth/access_token` | `grant_type=fb_exchange_token, client_id, client_secret, fb_exchange_token` | `exchange_for_long_lived_token` |
| Followers | `GET {ig_id}` | `fields=followers_count` | `followers_count` (used only for trial-reel gating) |
| Reel container | `POST {ig_id}/media` | `media_type=REELS, video_url, caption, share_to_feed="true"`. Optional: `thumb_offset` (ms; studio is fixed at 300), `is_ai_generated="true"` (`LABEL_AI_GENERATED`), `trial_params={"graduation_strategy":"SS_PERFORMANCE"}` (only when followers ≥ 200 and the category is in `TRIAL_REEL_CATEGORIES`) | `create_media_container` |
| Poll container | `GET {creation_id}` | `fields=status,status_code`, every 10 s for up to 600 s; FINISHED / ERROR / EXPIRED | `poll_until_ready` |
| Publish | `POST {ig_id}/media_publish` | `creation_id` | `publish_container` (**returns only `id`**) |
| Carousel children | `POST {ig_id}/media` | `image_url, is_carousel_item=true` | `publish_carousel` |
| Carousel | `POST {ig_id}/media` | `media_type=CAROUSEL, children=<ids>, caption` | `publish_carousel` (no `is_ai_generated` on the container) |
| Insights | `GET {media_id}/insights` | `metric=reach,views,saved,shares,likes,comments,ig_reels_avg_watch_time,reels_skip_rate`, falling back to `reach,saved,shares,likes,comments` | `insights.collect_insights` |
| Trends | `GET {ig_id}` | `fields=business_discovery.username(x){followers_count,media.limit(30){caption,like_count,comments_count,media_type,media_product_type,timestamp,permalink}}` | `trends.collect_trends` |
| *(wip)* Token debug | `GET debug_token` | `input_token`, app token | `token_status` |
| *(wip)* Resumable upload | `POST {ig_id}/media` with `upload_type=resumable`, then `POST https://rupload.facebook.com/ig-api-upload/{ver}/{container_id}` | headers `Authorization: OAuth …`, `offset`, `file_size`; body = video bytes | `create_resumable_container`, `upload_video_bytes` |

**Never sent:** `cover_url`, `collaborators`, `audio_name`, `location_id`, `user_tags`, `poll_attachment`, `is_comment_prompt_used`, `audio_configuration`. There are no comment or message endpoints.

**Limits.** An account can create 400 containers per rolling 24 hours, and containers expire after 24 hours (https://developers.facebook.com/docs/instagram-platform/instagram-graph-api/reference/ig-user/media). Five posts a day is far below that.

### 4.3 Gaps in response handling (regression risks for new parameters)

- **All-or-nothing optional fallback.** On any `MetaAPIError` that does not contain `" 190"`, `create_media_container` retries once with every optional field removed: thumb_offset, AI label and trial params. It only logs a warning.
  - Adding `poll_attachment`, `audio_configuration` or `cover_url` to the same set means that if any one of them is rejected, the AI label and thumbnail are silently lost as well.
  - **Fix:** fall back per field. Drop the field named in the error message, or otherwise drop the newest field first. Record `dropped_fields` in `published_posts.metadata_json`.
- **Publish response discarded.** `publish_container` keeps only `id`. Since 2026, the publish response can include:
  - `config_issue` = `CAPTION_NOT_ATTACHED` or `USER_TAGGING_FAILURE`. The media publishes but the caption is dropped when it "fails an integrity check" (https://developers.facebook.com/docs/instagram-platform/changelog);
  - `caption_add_on_attachment_status` = `POLL_CREATION_FAILURE` or `PROMPT_CREATION_FAILURE` (https://developers.facebook.com/documentation/instagram-platform/content-publishing/caption-add-ons).
  - A reel published without its caption loses all its keywords and hashtags silently. **Record both fields, and show them in the weekly report and the health issue.**
- **Carousels:** the AI label is not set on the carousel container. The changelog says to set `is_ai_generated` on the container only. This is minor.

### 4.4 Graph API features added in 2025–2026 that the code does not use

All verified on primary sources on 2026-12-09. Every one is listed as "Applies to all versions", so they work on `v24.0`.

| Feature | What it does | Permission | Source |
|---|---|---|---|
| **Caption add-ons** (Sep 28, 2026) | `poll_attachment` takes `{"option_a","option_b"[, "option_c"[, "option_d"]]}`, each option 1–25 characters, serialized ≤ 200 characters. `is_poll_duration_extended` keeps the poll open past the default 3 days. `is_comment_prompt_used=true` adds a comment prompt. **At most one add-on per post. It is write-once and needs a non-empty caption: "The caption is the poll question or the prompt."** Works on feed photos, carousels (set on the container) and reels. Results: `GET /{media}/poll_attachment` (vote shares and `total_votes`) and `GET /{media}/prompt_response` (paginated; `username` only with `instagram_manage_comments`). **Facebook Login only**, which is the repo's login type. | Content publishing (already granted). No extra permission is listed for attaching. The permission for reading poll results is not stated | https://developers.facebook.com/documentation/instagram-platform/content-publishing/caption-add-ons · https://developers.facebook.com/docs/instagram-platform/changelog · https://developers.facebook.com/docs/instagram-platform/instagram-graph-api/reference/ig-user/media |
| **Audio API** (Jun 1, 2026) | `GET /ig_audio?audio_type=music\|original_sound&user_id={ig_id}[&search_query=]` returns trending audio when no query is given. `GET /{ig_audio_id}` returns metadata. Attach with `audio_configuration={"audio_id":…, "audio_volume":1–100, "video_volume":1–100}` on the REELS container. "This API returns audio that has been authorized for third party use." Reel previews with attached audio are not supported. | `instagram_basic`, `instagram_content_publish` (**already granted**). Facebook Login or Unified Login | https://developers.facebook.com/docs/instagram-platform/content-publishing/audio-api · changelog |
| **AI info label** (Jun 22, 2026) | `is_ai_generated` is now officially documented, so the repo's current use is valid. For carousels, set it on the container only | existing | changelog |
| **Trial reels** | `trial_params.graduation_strategy` = `MANUAL` or `SS_PERFORMANCE`, so the current use is valid. The repo's 200-follower gate is its own heuristic, not an API rule | existing | media reference |
| **`cover_url`** (reels) | A custom cover. It "takes precedence" over `thumb_offset` and needs a public URL | existing | media reference |
| **`collaborators`** | Up to 3 usernames (invitations) | existing | media reference |
| **Metrics** | `reels_skip_rate`, `reposts` (Dec 3, 2025), `ig_reels_video_view_total_time`, `total_interactions`, `crossposted_views`/`facebook_views`. IG Media fields `reposts_count`, `saved_count`, `shares_count` (Apr 22, 2026, Facebook Login). **Carousels support views, reach, saved, shares, likes, comments, follows and profile_visits, but not the reel watch or skip metrics** | `instagram_manage_insights` (present) | https://developers.facebook.com/docs/instagram-platform/reference/instagram-media/insights · changelog |
| **Business Discovery `view_count`** | `business_discovery.username(x){media{view_count}}`. A better outperformance signal than likes + 3×comments, which rewards "Comment X" bait | existing | changelog |
| **Hashtag Search change** (from Feb 16, 2027) | `top_media` capped at 200 results and now includes Reels. Limit of 30 unique hashtags per account per 7 days. Relevant only if trend research adds hashtags | needs the Public Content Access feature | changelog |
| **API version life** | `v24.0` is available until **Feb 18, 2028**. The latest is `v27.0` (Nov 4, 2026). No forced migration falls inside the 12-month horizon | — | https://developers.facebook.com/docs/graph-api/changelog |

This corrects the brief. "No polls / no licensed audio" is **no longer true** for this login type. Caption-add-on polls and comment prompts, and authorized music from the Audio API, can be used now with no new permission. Stickers are still not available through the API.

### 4.5 Comments, replies and private-reply DMs: endpoints, placement, degradation

**Endpoints (Facebook Login):**

| Action | Call | Permissions | Source |
|---|---|---|---|
| Read comments | `GET /{ig_media_id}/comments` (reverse chronological; fields `id,text,timestamp,username,…`) | `instagram_basic`, `instagram_manage_comments`, `pages_read_engagement` | https://developers.facebook.com/docs/instagram-platform/comment-moderation |
| Reply publicly | `POST /{ig_comment_id}/replies` with `message` | same | same |
| Seed a first comment | `POST /{ig_media_id}/comments?message=…` | same | https://developers.facebook.com/docs/instagram-platform/instagram-graph-api/reference/ig-media/comments |
| Hide, delete, disable | `POST /{comment_id}` (hide), `DELETE /{comment_id}`, `POST /{media_id}` | same | comment-moderation |
| Private reply (DM) | `POST /{IG_ID}/messages` with `{"recipient":{"comment_id":…},"message":{"text":…}}` | `instagram_manage_comments` plus "To send private replies, your app also needs `instagram_manage_messages`" | https://developers.facebook.com/docs/instagram-platform/private-replies |

**Private-reply rules:**
- It must be sent within 7 days of the comment.
- **Only one message per comment.**
- A follow-up is allowed only if the user replies, and only within 24 hours of that reply.
- The DM goes to the user's Inbox if they follow the account, and to Requests if they do not.
- Webhooks (`comments`, `live_comments`) are recommended, but Actions has no public endpoint, so the code has to poll at a low rate.
- Standard Access is enough for accounts you own or manage that are added to the app.

**Placement.** Add a new module `app/publishing/engagement.py` (or `comments.py`) that uses `InstagramMetaPublisher._request`.
- **Seeded first comment:** do it in `_tick` right after a successful `run_publish_batch`, as its own try/except. Do not do it inside `publish_due_jobs`, so publishing stays atomic.
- **Reply sweep:** add it to the ≥ 07:30 block next to `collect_insights`/`collect_trends`.
  - Use its own `daily_metrics` flag, for example `comments_checked_<HH>` to allow a few sweeps a day.
  - Time-box it to about 60 s.
  - Only look at posts from the last 7 days.
- **Idempotency:** a lazily created table, `comment_actions(comment_id TEXT PRIMARY KEY, media_id TEXT, action TEXT, status TEXT, created_at TEXT)`, created the way `trend_posts` is.
  - **Store no usernames or comment text.** The DB is force-pushed daily to the public `state` branch of a public repo.
  - Skip comments made by the account itself.

**Graceful degradation (no owner action needed today):**
1. **Probe.** If app id and secret exist, call `debug_token` (from `wip/reliability`) and check `scopes` for `instagram_manage_comments` and `instagram_manage_messages`. Otherwise, treat the first `MetaAPIError` with code 10, code 200 or "permission" as "off". `wip` already has `_permission_problem(exc)` for this.
2. **When off:** write `daily_metrics('comments_permission_missing', 1)`, skip for the rest of the day, and show "comment engine off — needs `instagram_manage_comments`" in the weekly report or inspect output. Never fail the tick.
3. **Turning on:** it activates automatically once the owner re-authorizes with the scope. No code change is needed.
4. **Works today without that scope:** caption-add-on comment prompts and polls (§4.4). Reading prompt responses works too; usernames are left out without the scope.

**Honesty:** a reply template must never promise a resource, DM or link that the pipeline does not actually deliver.

### 4.6 Media hosting

- `stage_media` copies the MP4 to `output/published/staged/reels/` and builds `PUBLIC_MEDIA_BASE_URL/reels/<slug>.mp4`. R2 is supported but optional.
- The tunnel script runs `http.server` on 127.0.0.1:8787 with a `cloudflared` quick tunnel. It waits up to 60 s, then probes 45 times at 2 s intervals.
- **Failure mode.** On Dec 8, 5 failed ticks logged `quick tunnel provisioning failed with status 429: [10000] Tunnelstore request failed`. Cloudflare says account-less quick tunnels have no uptime guarantee and are meant for experiments (https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/do-more-with-tunnels/trycloudflare/).
- `cloudflared` is installed from `releases/latest` and is **not pinned**.
- **`wip/reliability`:**
  - `MEDIA_TUNNEL_ATTEMPTS=3` and `MEDIA_TUNNEL_RETRY_SECONDS=20`;
  - `MEDIA_TUNNEL_FALLBACK=resumable` exports `INSTAGRAM_UPLOAD_MODE=resumable`, and reels then upload their bytes directly to `rupload.facebook.com`. This path is documented in the media reference.
  - Carousels refuse direct upload because they need `image_url`.
  - `cover_url` would still need a public URL.

---

## 5. Learning loop and the views-metric bug

### 5.1 What feeds what

```
post_insights ─┬─ category_weights (min 3 posts, clamp 0.6–1.6) ─► taxonomy.scaled_daily_buckets (slot counts)
               ├─ hook_weights (min 2, clamp 0.5–1.8, held = 1 − skip) ─► format_planner.pick_item
               ├─ hook_examples (top 6 / bottom 4) ─► idea_engine + library_growth prompts
               ├─ generated_share (0.25–0.85) ─► share of generated vs hand-written items
               ├─ format_weights (min 3, 0.6–1.6, + min(views/2000, 0.5)) ─┐
trend_posts ───┴─ trend_format_weights (0.75–1.5) ─────────────────────────┴► DayPlanner.set_format_weights (own² × trend)
scripts.variant + post_insights ─► experiments._scores ─► choose_variant (25% explore, ≥3 per arm, then greedy)
```

All of them share the same core score:
`(3·shares + 2·saved + likes) / reach + (1 − skip_rate/100)`, where a NULL skip rate counts as 90.

### 5.2 The views-metric bug: mechanism, evidence and fix status

**Mechanism on `main`** (`app/publishing/insights.py`):

```python
FULL_METRICS = "reach,views,saved,shares,likes,comments,ig_reels_avg_watch_time,reels_skip_rate"
CORE_METRICS = "reach,saved,shares,likes,comments"
metrics = FULL_METRICS                     # set once, before the loop
for post in posts:                         # posts_for_insights(14): newest first
    try: payload = GET {media}/insights?metric=metrics
    except MetaAPIError:
        if permission problem: skip all
        if metrics == FULL_METRICS:
            metrics = CORE_METRICS         # <-- persists for every OLDER post in this run
```

1. The Sunday roundup carousel rejects the reel-only metrics. The insights reference lists `ig_reels_avg_watch_time` and `reels_skip_rate` as REELS-only (https://developers.facebook.com/docs/instagram-platform/reference/instagram-media/insights).
2. From then on, every older post in the run is fetched with `CORE_METRICS`: no views, no watch time, no skip rate.
3. `Database.upsert_post_insights` is `INSERT OR REPLACE` of all 13 columns. It **overwrites** rows that held full metrics with `views=0`, `avg_watch_ms=0`, `skip_rate=NULL`.
4. Carousels run weekly and the window is 14 days, so every window contains at least one carousel. Only posts newer than the newest carousel keep full metrics.

**Evidence from the state DB:**
- 130 of 136 rows have `raw_json` keys `{comments, likes, reach, saved, shares}`.
- 6 rows have the full set. They are exactly the reels published after the 2026-12-06 16:34 UTC carousel.
- The REPORT.md for Dec 7 shows the same pattern: only 2 posts had views.

**Downstream damage:**
- `hook_weights`, `generated_share`, `format_weights` and `experiments._scores` all treat NULL skip as 90, so the retention term is a constant 0.1.
- `format_weights` gets no views bonus.
- So the "learning" is only engagement per reach, which is dominated by small-number noise (§5.3).

**Fix status.** `wip/reliability` commit `c23ab9d` adds:
- `METRIC_SETS`, a 4-level ladder: full → without skip → without watch → core;
- `_fetch_insights`, which falls back per post;
- `_permission_problem`;
- 58 lines of new tests.

**Still missing:**
1. **Backfill.** `posts_for_insights(14)` never re-reads older posts, so 116+ rows stay polluted. Run a one-off `collect_insights(days=60)` or add a `backfill-insights` CLI. Media insights are lifetime metrics, and the reference gives no retention limit for them.
2. **Merge upsert.** Use `ON CONFLICT(instagram_media_id) DO UPDATE SET views = COALESCE(NULLIF(excluded.views,0), post_insights.views), skip_rate = COALESCE(excluded.skip_rate, post_insights.skip_rate), …`, with `MAX()` for counters. Then a temporary fallback can never erase good values.
3. **Record** which metric set succeeded (for example `raw_json.metric_set`).
4. **Fetch more:** `reposts` and `ig_reels_video_view_total_time`, using the same ladder.
5. **Keep carousels out of reel statistics** (separate product type).

### 5.3 Other learning defects (verified on production data)

- **Small-reach inflation.**
  - Scores divide by reach. The five carousels had reach 0, 0, 1, 1, 3 but got `jobs_roundup ×1.60` and `carousel 1.60`, the maximum.
  - That pushes the mean up and pins every other category at the 0.60 floor.
  - I ran `scaled_daily_buckets(5)` with and without the learned multipliers and the slot counts are **identical** (openings_job_alert 2, application 1, interview 1, resume 1). Category learning is a no-op.
- **Slot category ≠ rendered content.**
  - `market_context` slots published chat, hack and spotlight reels. `interview_prep` slots published redline reels.
  - Category weights therefore credit the wrong thing.
  - The correct keys are `scripts.metadata_json.format` and `hook_id`.
- **The bandit learned noise.**
  - With retention constant and small reach, `choose_variant` became greedy on noise: caption_size 78 in 91 of 104 reels, music −30 dB in 85 of 104, job_tip False in 80 of 104.
  - There are no confidence bounds and 25% exploration does not unwind this.
- **No north-star metric.** Followers are never recorded. `followers_count` is read only for trial-reel gating. Media insights give `follows` only for FEED and STORY, not REELS, so the code needs a daily `GET {ig_id}?fields=followers_count` snapshot, with deltas attributed to that day's posts.
- **The objective misses the primary signals.** Watch time and completion are not in the score. Mosseri's 2025 guidance names watch time, likes per reach and sends per reach (cited in `GROWTH_PLAYBOOK.md`: https://www.socialmediatoday.com/news/instagram-shares-algorithm-insights-2025/738034/).
- **The trend ratio is biased.** `(likes + 3·comments) / median` over-rewards "Comment X for Y" DM-bait. That is why the niche outperformers in REPORT.md are mostly keyword-CTA posts. Business Discovery `view_count` exists and should drive the ratio.
- **Repeats.**
  - 21 of 137 posts reused a hook verbatim (median reach 92 vs 103 on first airing).
  - `validate_render` only compares against the last 25 scripts (about 5 days).
  - Library sizes (9 hacks, 18 chats, 20 redlines, plus 29 generated) cannot support 2–3 tip slots a day with no repeats.

### 5.4 A corrected objective

- **Per reel:**
  `score = w1·completion + w2·(1 − skip_rate) + w3·sends/reach + w4·saves/reach + w5·reposts/reach + w6·likes/reach`,
  where `completion = avg_watch_ms / duration_ms`.
- **Shrink every ratio** toward the account prior: `(x + k·prior) / (reach + k)` with `k ≈ 100`. Require reach ≥ 30 for an arm to count.
- **Key on rendered format** and `hook_id`, and **reels only**.
- **Add a daily followers delta** as the top-level KPI.
- **Re-score the bandit from scratch after the backfill**, so the noise-locked allocations are not carried forward.

---

## 6. DB schema and backward-compatible migrations

### 6.1 Tables

`app/db.py` `SCHEMA` creates these with `CREATE TABLE IF NOT EXISTS`:

| Table | Key columns and constraints |
|---|---|
| `sources` | — |
| `source_items` | `source_url` UNIQUE, `normalized_title`, `duplicate_hash`, `metadata_json`. Indexes `idx_source_items_pub` (`published_at`) and `idx_source_items_hash` |
| `extracted_claims` | — |
| `content_topics` | UNIQUE(day, slot_index) |
| `scripts` | `metadata_json`, `status` default `planned`. Index `idx_scripts_date` |
| `media_assets` | — |
| `render_jobs` | — |
| `publish_jobs` | Index `idx_publish_jobs_sched` (`scheduled_at`, `status`) |
| `published_posts` | `script_hash` UNIQUE, `metadata_json` |
| `post_insights` | `instagram_media_id` PK; `reach, views, saved, shares, likes, comments, avg_watch_ms` REAL DEFAULT 0; `skip_rate` REAL nullable; `raw_json` |
| `daily_metrics` | UNIQUE(metric_date, metric_name) |

Created lazily elsewhere:
- `trend_posts(permalink PK, username, caption, likes, comments, followers, ratio, topics, media_type, posted_at, fetched_at)` in `publishing/trends.py`. It stores third-party public captions and usernames, and these end up on the public `state` branch.
- `generated_items(id, kind, payload_json, score, created_at, active)` in `writing/library_growth.py`.

**Status machines:**
- **`scripts`:** `planned` → `rendered` | `render_failed` | `rejected` | `expired`.
- **`publish_jobs`:**
  - main path: `planned` → `ready` → `publishing` → `published`;
  - on error: back to `ready` for a retry, or `failed` after 5 or more attempts;
  - side exits: `blocked_duplicate` | `skipped` | `expired`;
  - missing media sends the job back to `planned`.

**Connections.** `Database.connect()` opens a new connection per call with `row_factory=sqlite3.Row`, `foreign_keys=ON` and WAL, and commits on exit. Turso/libSQL embedded-replica mode exists behind `USE_TURSO`; it is not used in production.

### 6.2 How the production DB reaches a run

1. `actions/cache/restore` loads the newest `content-machine-state-*`.
2. If there is no hit, the `state` branch backup is used.
3. If that is missing too, the run starts fresh.
4. Every run then calls `init-db`.
5. Save: `actions/cache/save` with key `-${run_id}-${run_attempt}` and `if: always()`, so state is kept even after a failed tick.
6. Daily backup: force-push to `state` when `plan=='true'`.

Platform rules that matter (https://docs.github.com/en/actions/reference/workflows-and-actions/dependency-caching):
- caches not accessed for **7 days** are evicted;
- the limit is 10 GB per repo;
- runs cannot restore caches from child or sibling branches, so `claude/**` preview runs cannot write production state.

**Consequence.** A schema change has to work on a DB that was created by older code and may be weeks old (restored from `state`). It also has to keep working if the code is rolled back.

### 6.3 Migration rules

1. **Add only.**
   - New tables: `CREATE TABLE IF NOT EXISTS` (works today).
   - New columns: `ALTER TABLE … ADD COLUMN … DEFAULT …`, guarded by `PRAGMA table_info(table)`. **Putting a column in `SCHEMA` alone does nothing on an existing DB.**
   - Never rename, drop or tighten a column. Never add NOT NULL without a DEFAULT.
2. **Version stamp.** Add `PRAGMA user_version` (currently 0) and an ordered list of idempotent steps run from `init_db()`, for example `ensure_column(conn, "post_insights", "metric_set", "TEXT")`. Each step must tolerate being re-run, because cache and state restores can roll the DB back.
3. **Prefer JSON for optional data.** Put new optional per-post data in the existing `metadata_json`/`raw_json` (as `published_posts.metadata_json` already does). This needs no migration.
4. **Rollback safety.** Old code must still run on a migrated DB. Additive changes guarantee this because old queries name their columns.
5. **Test against the production schema.** Add a fixture DB built from the production schema snapshot (schema only, no rows: `sqlite3 state.db .schema`). The test runs `init_db()` and then every query path. Tests currently create fresh DBs, so they would **not** catch a missing migration.
6. **Turso:** run the same steps. ALTER TABLE is supported. Keep each step a single statement.
7. **Privacy:** any new table that would hold third-party personal data (commenter usernames, comment text, DM content) must not go into the DB that is pushed to the public `state` branch. Store IDs and status only.

---

## 7. CI: triggers, budgets, caches, env and secrets, preview

### 7.1 Workflows

| Workflow | Triggers | Timeout | What it does |
|---|---|---|---|
| `automation.yml` | cron `7,22,37,52 0-4,11-23 * * *`; dispatch inputs `publish_now` (default "1"), `force` (default "true") | 30 min | The production tick (§1). Permissions `contents: write`, `issues: write`. Concurrency group, no cancel |
| `clock.yml` | dispatch, cron `41 */6 * * *` | 355 min | Self-relaying timer at `CLOCK_SLOTS`. Exits on private repos |
| `preview.yml` (`render-preview`) | push to `claude/**` touching `app/**`, `scripts/**`, `requirements.txt`, `preview.yml`; dispatch | 45 min | Dry-run render of a day (below) |
| `inspect.yml` | dispatch | — | Restores the cache and runs `scripts/inspect_db.py`. `wip` adds the token check |
| `export-posted.yml` | dispatch | — | Pushes the `posted` branch |
| `llm-check.yml` | dispatch | — | `llm-check`, `grow-preview` |

### 7.2 `automation.yml` details

**Gates:**
- `AUTOMATION_READY` requires the `INSTAGRAM_ACCESS_TOKEN` secret.
- `USE_TURSO` switches state handling.
- `needs_work.py` emits `run` and `plan`. Manual dispatch with `force != false` always runs.

**Installs**, only when `run==true`:
- setup-python 3.11 with pip cache;
- apt `ffmpeg`;
- `cloudflared` `.deb` from **latest**;
- `pip install`;
- Playwright Chromium, cached on `~/.cache/ms-playwright` with key `playwright-chromium-${os}-${hashFiles('requirements.txt')}`;
- voices, cached on `assets/voices` with key `voices-kokoro-v1.0-${PIPER_VOICE}`, via `install_kokoro.sh` and `install_piper_voice.sh`;
- idea model, cached on `assets/llm` with key `idea-model-qwen3-4b-v1`. **Gated on `env.IDEA_ENGINE=='true'`, which is never set, so it never runs.**

**Tick environment:**
- `LLM_API_KEY` (secret);
- `LLM_BASE_URL` (secret, or the Gemini OpenAI-compatible endpoint);
- `LLM_MODEL` (secret, or `gemini-2.5-flash`);
- the 4 Instagram secrets and the 2 Turso secrets;
- `TIMEZONE=America/New_York`, `POSTS_PER_DAY=5`, `BATCH_RENDER_SIZE=5`, `DRY_RUN=false`, `ENABLE_VIDEO_PROVIDER=false`;
- `PUBLISH_NOW_COUNT` = the dispatch input, otherwise 0;
- publication hours 8–22;
- `BRAND_HANDLE` from `vars`.

**Post-steps:**
1. `health_issue.py` (`always()`);
2. gh-pages jobs page (force-push);
3. **Monday `REPORT.md` commit to `main`**, using `git pull --rebase origin main && git push origin HEAD:main`. Feature branches must rebase over these commits;
4. cache save (`always()`);
5. daily `state` force-push;
6. artifact `reels-${run_id}` (3 days).

**Measured (last 60 runs):**
- median 1.1 min (most ticks exit early), p90 4.1 min, max 13.0 min;
- 9 failures, all in the tick step;
- the Dec 8 failures checked were TryCloudflare 429s.

**Headroom:** roughly 17 minutes in the worst tick today. A new heavy step (TTS model, audio search, comment sweep) must be cached and time-boxed.

### 7.3 What `render-preview` does on `claude/**` pushes

- Env: `DRY_RUN=true`, `POSTS_PER_DAY=5`, `DATABASE_PATH=output/preview.db`. No Instagram or LLM secrets. It never touches the production cache.
- Steps:
  1. ffmpeg, pip, Playwright and voice models;
  2. **installs the ~2.5 GB idea model and runs `idea-check`.** This is wasted work: `IDEA_ENGINE` is off, so it produces 0 drafts;
  3. `init-db` and a dry-run day against **live sources** (`daily-run`);
  4. `scripts/preview_report.py` → `output/preview.md`; `scripts/preview_sheets.py` → contact sheets;
  5. force-push to the `previews` branch;
  6. artifact `preview-${run_id}` (7 days).
- **It does not run pytest. No workflow runs tests.**

### 7.4 Platform risks for a 12-month unattended run

- **Schedule auto-disable.** "In a public repository, scheduled workflows are automatically disabled when no repository activity has occurred in 60 days" (https://docs.github.com/en/actions/how-tos/manage-workflow-runs/disable-and-enable-workflows).
  - The clock relay uses `workflow_dispatch` and survives this.
  - The cron safety nets do not.
  - The weekly `REPORT.md` push probably counts as activity, but GitHub does not define the term.
- **Cache eviction after 7 days without access.** The `state` branch fallback covers this, but it is up to 24 hours old. Keep it.
- **TryCloudflare** has no SLA. Use direct resumable upload for reels.

---

## 8. Tests

- **Layout:** `tests/`, with `pyproject` `testpaths=["tests"]` and `pythonpath=["."]`.
  - `conftest.py` has one autouse fixture that removes `GITHUB_TOKEN`/`GH_TOKEN` so tests stay offline.
- **Test counts on `main` (63 total):**

  | File | Tests |
  |---|---|
  | `test_automation_tick_publish_now.py` | 1 |
  | `test_config.py` | 3 |
  | `test_config_credentials.py` | 1 |
  | `test_content_quality.py` | 8 |
  | `test_end_to_end_smoke.py` | 2 |
  | `test_env_sync.py` | 3 |
  | `test_fact_guard.py` | 1 |
  | `test_formats.py` | 9 |
  | `test_idea_engine.py` | 3 |
  | `test_insights.py` | 4 |
  | `test_instagram_meta.py` | 8 |
  | `test_local_reel_builder.py` | 2 |
  | `test_pay.py` | 5 |
  | `test_planner.py` | 2 |
  | `test_posting_rules.py` | 2 |
  | `test_reel_renderer.py` | 6 |
  | `test_setup_status.py` | 3 |

  `wip/reliability` adds tests to `test_insights.py` and `test_instagram_meta.py`, plus `test_media_tunnel_script.py` and `test_token_health.py`.
- **Run:** `./.venv/bin/python -m pytest` from the repo root.
  - To avoid writing `.pytest_cache` or `__pycache__` into the repo, run from a copy with `-p no:cacheprovider`.
  - Result: **63 passed, 2 warnings, in 42 s** (a `datetime.utcnow()` deprecation in `jobs_ingest.py:91`, and Pillow `getdata` deprecation in a test).
  - The local venv is Python **3.13** but CI uses **3.11**, so keep the syntax 3.11-compatible.
- **Gaps:**
  - no test against a production-shaped (migrated) DB;
  - no test that `needs_work.py` and `automation_tick` agree;
  - no test of the publish-response fields;
  - no test of the optional-field fallback per field;
  - no test that every scene kind emitted by a builder exists in `DRAWERS`;
  - no CI job runs the suite.

---

## 9. Riskiest places and the guardrails to keep

| # | Where | Failure mode | Guardrail |
|---|---|---|---|
| 1 | `db.SCHEMA` / `init_db` | A new column is missing in the restored production DB → "no such column" only in production | `ensure_column` + `user_version` migrations; test on a production-schema fixture; additive changes only |
| 2 | `insights.collect_insights` / `upsert_post_insights` | Learning data destroyed (the current bug); a fallback overwrites good values | Per-post ladder (`wip`); merge upsert; backfill; record the metric set |
| 3 | `instagram_meta.create_media_container` | One bad new parameter silently strips the AI label, thumbnail and trial params | Per-field fallback; record `dropped_fields`; tests per parameter |
| 4 | `publish_container` | Caption or add-on silently not attached | Record `config_issue` and `caption_add_on_attachment_status`; alert in the health issue |
| 5 | Tunnel wrapper around the whole tick | Tunnel 429 kills planning, insights and publishing (Dec 8) | `wip` retries + resumable upload; ideally only the publish step needs hosting; pin `cloudflared` |
| 6 | `libraries.py` | Reordering or inserting items changes `hook_id`s → corrupts history and freshness | Append-only; a test that existing indices keep their text hash |
| 7 | `FormatScript` lines/scenes; `DRAWERS` | Misaligned visuals; unknown kind drawn as `scene_tip`; a missing spec reuses the last one | A test that every builder's scene kinds are in `DRAWERS` and that `len(lines)==len(scenes)` |
| 8 | `hook_id` = `fmt:<format>:<key>` | `pick_item` parsing breaks if the key contains `:` | Validate keys in `add_generated` |
| 9 | `render_batch.QUALITY_FLAGS` substring match | Rewording an error turns a permanent rejection into endless retries, or the reverse | Keep the strings stable or switch to exception types; add a test |
| 10 | `scripts/needs_work.py` vs `automation_tick` | Rule drift → missed slots or wasted runs | Parity tests that share constants |
| 11 | Caption frozen at plan time | New caption logic only reaches newly planned jobs (up to a day's lag) | Document it; optionally re-render the caption at publish when the job is untouched |
| 12 | `studio.CAPTION_SIZE` global; `get_settings()` `lru_cache` | State leaks between renders or tests | Keep one render per process; use `model_copy` for overrides; clear the cache in tests |
| 13 | Hard-coded "@careerstacked" in `studio.draw_shot`/`scene_cta` | Wrong handle after a rename; `BRAND_HANDLE` ignored | Read `settings.brand_handle` with that default |
| 14 | CI push to `main` every Monday | Merge conflicts on `REPORT.md` | Rebase feature branches; never edit `REPORT.md` by hand |
| 15 | Public repo + public `state` branch | Third-party personal data (commenters) published; trend captions already public | No PII in the DB; IDs only |
| 16 | Secrets | Token leakage in logs | Keep `_request`'s path-only errors; never log params; `debug_token` output shows scopes and expiry only |
| 17 | 30-minute budget | Heavier TTS or LLM calls push ticks over the limit → publish lost | Time-box each optional step (as `GROWTH_BUDGET_SECONDS` does); cache models under new keys |
| 18 | Engagement features | Fake promises ("DM me X") without delivery; spammy reply volume | Honest templates; rate limits; one private reply per comment (API rule) |

---

## 10. Recommendations (ordered for a regression-safe upgrade)

1. **Merge `wip/reliability` first** (tunnel retries, resumable fallback, per-post insights, token health). Then make resumable direct upload the **default** for reels and keep the tunnel only for carousels and covers. No new permission.
2. **Repair the insights data:**
   - merge upsert (COALESCE/MAX);
   - record the metric set;
   - one-off backfill of every published reel (`days=60`);
   - add `reposts` and `ig_reels_video_view_total_time`;
   - keep carousels out of reel statistics.
3. **Rebuild the learning objective:**
   - key on rendered `format`/`hook_id`;
   - shrink every ratio toward the prior (k≈100) and require reach ≥ 30;
   - include completion and skip rate;
   - snapshot `followers_count` daily as the north-star KPI;
   - re-score the bandit after the backfill.
4. **Harden the publisher before adding parameters:**
   - per-field optional fallback;
   - record `dropped_fields`, `config_issue` and `caption_add_on_attachment_status`;
   - set `is_ai_generated` on carousel containers.
5. **Add caption add-ons** (comment prompt or poll) on a bandit-controlled share of reels. Read the results through `poll_attachment`/`prompt_response` as new engagement signals. Remember that the caption becomes the question, so caption templates must be written for that. Works with the existing token.
6. **Audio API A/B:** attach trending, authorized music (`GET /ig_audio`, `audio_configuration`) at a low `audio_volume` under the voice, instead of the generated bed. Cache one search per day. Works with the existing token.
7. **Comment engine with graceful degradation:**
   - seeded first comment, reply sweep, and optional private reply;
   - idempotency table with no personal data;
   - it switches on by itself when the scopes appear.
   It is useless until the owner adds `instagram_manage_comments` (and `instagram_manage_messages` for DMs), but it is safe now.
8. **Migration helper** (`user_version` + `ensure_column`) and a production-schema fixture test, before any schema change.
9. **CI test gate:** a pytest job (Python 3.11, apt ffmpeg) on `claude/**` pushes. Remove the idea-model install and `idea-check` from `render-preview`.
10. **TTS upgrade path:**
    - engine registry inside `synthesize_timed_lines` with Kokoro fallback;
    - whole-script synthesis to keep prosody across lines;
    - a `voice` A/B dimension;
    - commercial-licence check and a new cache key.
11. **Fix the source dedupe collision.** `source_item_exists` matches `OR normalized_title = ?`, and titles do not include the company, so another company's posting with the same title is dropped without a trace. Scope the title match to the same company (or put the company into the title key). This only affects new inserts.
12. **Branding and covers:** honor `BRAND_HANDLE` in `studio.py`. Use a designed cover through `cover_url` when a public URL exists, falling back to `thumb_offset`. Choose `thumb_offset` from the hook frame instead of a fixed 300 ms.
13. **Freshness:** block reuse of a published hook within 60 days (compare against `published_posts`, not the last 25 scripts), and grow the libraries to match.
14. **Trends:** add Business Discovery `view_count` and use views-based outperformance. Cap the comment multiplier so comment-bait does not dominate.
15. **Operations:**
    - pin the `cloudflared` version;
    - keep commit activity at least every 60 days (the weekly report push does this);
    - add `needs_work.py` parity tests;
    - fix the `datetime.utcnow()` deprecation.

---

## 11. Open questions

1. Which scopes does the current token really hold: `instagram_manage_comments`, `instagram_manage_messages`, `instagram_manage_insights`? `scripts/check_token.py` on `wip` prints them without exposing secrets.
2. Which data-access expiry is current: 2027-01-06 (`GROWTH_PLAYBOOK.md`) or 2027-02-05 (this workflow's task list)? `debug_token` `data_access_expires_at` decides.
3. Do `poll_attachment`, `is_comment_prompt_used` and `audio_configuration` work for this account on `v24.0`? The docs say yes for all versions with Facebook Login. Which permission does reading `GET /{media}/poll_attachment` need?
4. If the caption becomes the poll question or prompt, is the whole caption (including hashtags) shown as the question? How does that interact with search-friendly captions and the 5-hashtag cap?
5. Will `wip/reliability` be merged before the rest of the upgrade? It is the base for the insights fix.
6. Do the bot's own pushes (weekly `REPORT.md`, gh-pages) count as "repository activity" for the 60-day schedule rule?
7. Is the 200-follower trial-reel gate needed? It is a repo heuristic, not an API rule.
8. Should third-party data (`trend_posts` captions and usernames) keep being published on the public `state` branch?
9. How long does one studio render take on CI (it is not logged separately)? This is needed to budget a heavier TTS model.
10. Should the Sunday carousel continue? It reached 0–3 accounts each time, against 80–120 for reels.

---

## Sources (all fetched or used 2026-12-09)

- **Meta — IG User Media** (container parameters, 400 containers per 24 h, resumable upload, `cover_url`, `trial_params`, `is_ai_generated`, `poll_attachment`, `is_comment_prompt_used`): https://developers.facebook.com/docs/instagram-platform/instagram-graph-api/reference/ig-user/media
- **Meta — IG Media Insights** (metrics per product type, permissions): https://developers.facebook.com/docs/instagram-platform/reference/instagram-media/insights
- **Meta — Instagram Platform changelog** (caption add-ons Sep 28 2026; AI label Jun 22 2026; Audio API Jun 1 2026; media engagement fields Apr 22 2026; `reels_skip_rate`/`reposts` Dec 3 2025; `config_issue`; Hashtag Search change Feb 16 2027; trial reels): https://developers.facebook.com/docs/instagram-platform/changelog
- **Meta — Caption add-ons guide:** https://developers.facebook.com/documentation/instagram-platform/content-publishing/caption-add-ons
- **Meta — Audio API guide:** https://developers.facebook.com/docs/instagram-platform/content-publishing/audio-api
- **Meta — Comment moderation:** https://developers.facebook.com/docs/instagram-platform/comment-moderation
- **Meta — IG Media comments reference:** https://developers.facebook.com/docs/instagram-platform/instagram-graph-api/reference/ig-media/comments
- **Meta — Private replies:** https://developers.facebook.com/docs/instagram-platform/private-replies
- **Meta — Graph API changelog and versions** (v24.0 until Feb 18, 2028; v27.0 latest): https://developers.facebook.com/docs/graph-api/changelog
- **Meta — Long-lived tokens:** https://developers.facebook.com/docs/facebook-login/guides/access-tokens/get-long-lived
- **Meta — Content publishing overview** (cited in FINISH_REPO.md): https://developers.facebook.com/docs/instagram-platform/content-publishing
- **Cloudflare — TryCloudflare quick tunnels:** https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/do-more-with-tunnels/trycloudflare/
- **GitHub — Disable and enable workflows** (60-day rule): https://docs.github.com/en/actions/how-tos/manage-workflow-runs/disable-and-enable-workflows
- **GitHub — Dependency caching** (7-day eviction, 10 GB, branch scope): https://docs.github.com/en/actions/reference/workflows-and-actions/dependency-caching
- **Kokoro-82M model card** (Apache-2.0): https://huggingface.co/hexgrad/Kokoro-82M
- **kokoro-onnx:** https://github.com/thewh1teagle/kokoro-onnx
- **Piper voices:** https://huggingface.co/rhasspy/piper-voices
- **Mosseri ranking signals** (via GROWTH_PLAYBOOK.md): https://www.socialmediatoday.com/news/instagram-shares-algorithm-insights-2025/738034/
- **Repository evidence (local):** `app/workflows/automation_tick.py`, `app/workflows/plan_day.py`, `app/workflows/render_batch.py`, `app/publishing/{instagram_meta,insights,publish_queue,trends}.py`, `app/planning/{format_planner,experiments,topic_mixer,taxonomy}.py`, `app/writing/{formats,libraries,library_growth}.py`, `app/media/{studio,voice,reel_renderer,video_provider,quality_check}.py`, `app/db.py`, `app/source_ingest/{dedupe,jobs_ingest}.py`, `.github/workflows/*.yml`, `scripts/*`, `REPORT.md`, `GROWTH_PLAYBOOK.md`, `FINISH_REPO.md`; state DB `a snapshot of the state DB (not kept) state.db`; Actions run history and job logs (read via `gh api`).
