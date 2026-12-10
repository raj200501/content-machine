# @careerstacked: creative diagnosis and upgrade spec

Prepared 2026-12-09. Point of view: a creative director who has grown faceless short-form accounts, judging the reels the way a 19-year-old CS student scrolling Reels at 11 pm would. This is a read-only analysis; nothing in `/home/user/content-machine` was changed.

**Evidence used**
- **Production data.** `scratch/state/prod.db`, read-only: 137 published posts, insights for 136, 394 competitor posts from 10 accounts in `trend_posts`.
- **Frames.** Frame strips at 0, 0.5, 1, 2 and 3 s for 8 reels (`docs/research/frames/*_first3s.png`). The 540p preview MP4s and scripts are in `scratch/previews/`.
- **Voice measurements.** Production scripts were re-synthesized with the production Kokoro settings. The durations matched the published renders at speed 1.08: 18.43 s, 21.91 s and 25.68 s. Results are in `docs/research/voice/prod.json`, `joined.json` and `voices.json`.
- **Code.**
  - Renderer and audio: `app/media/studio.py`, `app/media/voice.py`, `app/media/reel_renderer.py` (`mix_audio`), `app/media/music_bed.py`, `app/media/sfx.py`.
  - Writing: `app/writing/formats.py`, `hooks.py`, `libraries.py`, `script_packs.py`, `caption_writer.py`.
  - Experiments and publishing: `app/planning/experiments.py`, `app/publishing/instagram_meta.py`.
- **Outside sources.** Primary or near-primary sources only, linked inline.

---

## 0. Verdict in one paragraph

The account is not failing on distribution, hashtags or posting time. It fails in the first second. Every reel opens on a label rather than a hook ("STILL OPEN", "JOB DROP · NOV 9", a list of company names, a homework-style instruction), and nothing meaningful moves for about 3 seconds. It sits on the same dark-purple template, read by the same stock AI narrator, with the same "Most people say... Instead, say... Send this to..." skeleton. Instagram tests each reel on about 100 people. About 84% of them leave within 3 seconds, nobody comments, and the reel is never shown to a second, larger pool.

The fix is not a tweak. Frame 0, the hook, the voice performance and the format slate all need rebuilding, and engagement mechanics need adding: native polls and comment prompts, quizzes, relatable humor and specific send triggers. Section 3 is written so each change can be built on the current CPU runner without new permissions, except the comment-to-DM funnel, which should be built dormant.

---

## 1. The numbers (what "doing really bad" means precisely)

Source: `prod.db` (read-only), posts from 2026-11-07 to 2026-12-08.

**Overall**

| Metric | Value |
|---|---|
| Posts published | 137 (136 with insights) |
| Total reach | 11,669 accounts (≈85 per post) |
| Highest reach ever | 173 |
| Saves / shares / likes / comments | 66 / 48 / 70 / **0** |
| Per 100 reached | 0.57 saves, 0.41 shares, 0.60 likes |
| Skip rate (6 reels with the metric, Dec 6–7) | 79.7, 80.8, 82.1, 86.7, 92.0, 92.2 % (median 84.4 %) |
| Average watch time (same 6 reels) | 1.32–3.92 s (median 2.49 s) on reels 18–27 s long |
| Weekly mean reach (ISO weeks 45 to 50) | 68.8 → 100.1 → 86.3 → 90.2 → 71.9 → 64.2 (week 50 partial) |

**By format** (n = posts; skip and watch only exist for recent reels)

| Format | n | Mean reach | Saves /100 | Shares /100 | Likes /100 | Skip % | Watch s |
|---|---|---|---|---|---|---|---|
| hack (search tricks) | 16 | **109.0** | **1.26** | **0.75** | 0.52 | – | – |
| spotlight | 5 | 107.0 | 0.19 | 0.00 | 0.00 | – | – |
| job_alert | 25 | 92.5 | 0.32 | 0.45 | 0.32 | – | – |
| redline (resume) | 31 | 87.6 | 0.59 | 0.55 | 0.81 | 84.7 | 2.59 |
| openings_job_alert (roundup) | 13 | 83.5 | 0.46 | 0.28 | 0.83 | **92.0** | **1.81** |
| chat (interview Q&A) | 37 | 80.2 | 0.51 | 0.24 | 0.57 | 83.8 | 2.62 |
| carousel | 5 | **1.7** | 0 | 0 | – | – | – |

Skip and watch figures come from only six recent reels: 2 chat, 3 redline and 1 roundup, all from Dec 6–7. Read them as directional.

**What the numbers say**
- **Stuck in the test pool.** Reach never leaves the ~50–170 band, and December is declining. Instagram shows each new reel to a small test audience, sees an 80–92% early skip, and stops.
- **The decisive metric is skip rate.** Instagram's Reels insights define skip rate as the share of views where the viewer swipes away within the first 3 seconds ([Social Media Today](https://www.socialmediatoday.com/news/instagram-adds-retention-insights-reels/758464/); [Meta media insights reference](https://developers.facebook.com/docs/instagram-platform/reference/instagram-media/insights)).
- **Mosseri's top three ranking signals** are "watch time, likes and sends". He tells creators to watch "average watch time, likes per reach, and sends per reach", and says sends matter slightly more for reaching non-followers ([Social Media Today, Jan 22 2025](https://www.socialmediatoday.com/news/instagram-shares-algorithm-2025/738034/); [Search Engine Journal](https://www.searchenginejournal.com/instagram-algorithm-shift-why-sends-matter-more-than-ever/521389/)). This account is weak on all three at once.
- **The search-trick format is the only thing working.** "hack" has the best reach, more than 2x the saves rate and the best shares rate. It is the only format that gives a 19-year-old something they did not know and can use in 10 seconds. Everything new should inherit that DNA.
- **Carousels get essentially zero distribution** on an account with a handful of followers.
- **Recycled hooks.** 20 hook texts were posted twice or more, 21 extra posts in all. Across the 18 reel pairs, the repeat averaged 81 reach against 106 for the original, and 15 of 18 repeats did worse. This is confounded by the overall December decline, but recycling clearly isn't buying anything.

---

## 2. Frank diagnosis: why 80%+ swipe away

### 2.1 Frame 0 is a label, not a hook

What the first frame shows, from the extracted strips:
- **Job alert (Samsara).** A red "STILL OPEN" pill, a purple square with the letter "S" (placeholder logo), "Samsara", "software intern · San Francisco", "up to", "$61.90/hr", and under it the caption "Samsara pays". It reads as a job-board ad. "Still open" answers a question nobody asked. The number is the only interesting thing, and it sits under three lines of metadata. ([1-e5e11107a4_first3s.png](docs/research/frames/1-e5e11107a4_first3s.png))
- **Posted roundups (Nov 9).** A "JOB DROP · NOV 9" pill, then five lines: "Verkada, Samsara and Zoox just posted new early-career roles." It sits over a blurred, darkened career page that turns the whole frame muddy gray. At t=0 the headline is semi-transparent (it fades in), so the frame Instagram tests is the faded one. The one roundup reel with retention data ("Brex, Roblox and Gusto are hiring interns right now.") had a 92% skip rate and 1.8 s average watch, the worst of the six. ([11-98f9df4e28_first3s.png](docs/research/frames/11-98f9df4e28_first3s.png), [12-0c1e8e8105_first3s.png](docs/research/frames/12-0c1e8e8105_first3s.png))
- **Redline.** "Make your club role count on your resume." appears as a headline and again, word by word, as captions directly below it. The resume card has gray placeholder bars and "Member of the coding club." Nothing happens until about 3 s, when the "BEFORE" tag and the red box appear. It reads as homework. ([5-de5554263e_first3s.png](docs/research/frames/5-de5554263e_first3s.png))
- **Notes.** A static Notes-style screen with "Global South roles? Skip the generic apply." Typing doesn't start until about 3 s, so the first 3 seconds are a still image of an incoherent sentence. ([13-363f4bf029_first3s.png](docs/research/frames/13-363f4bf029_first3s.png))
- **Roundup preview.** "Apply to these internships at Stripe, Datadog and Cloudflare this week." with karaoke highlighting. No pay, no stakes, no reason to care. ([7-a97daa12bb_first3s.png](docs/research/frames/7-a97daa12bb_first3s.png))

`studio.py`'s own docstring says "Frame one shows the payoff... No scene is a still card with text on it." The renders do not deliver that. The only motion in the first 300 ms is `compose()`'s 1.06 to 1.00 punch-in (`studio.py` line 933) plus karaoke word highlights. A 6% zoom spread over 300 ms is too slow and too small to register as motion on a phone.

Judged as the student:
- **Would frame 0 stop me?** No. It looks like a LinkedIn ad or a job board.
- **Is the promise clear in under 1 second?** Only in the pay reels, and even there the number is answered, not teased: no question forms in my head.
- **Is there tension, stakes or identity?** None.

### 2.2 The hooks are statements of availability or instruction, and they take too long to say

- **Hook families** across 137 published hooks:
  - "When they ask... / Answer X like this": 26
  - resume bullet fixes: 21
  - "X, Y, Z are hiring / just posted": 20
  - search hacks: 16
  - "X pays Y up to $": 14
  - other: 40
- **Few open questions.** Only 6 hooks are questions. Median length is 8 words, maximum 12.
- **The job-alert hook takes 3.81 s to speak.** "Duolingo pays design interns up to $36/hr." comes out at 110 words per minute, because `_say_money` (`voice.py` line 98) expands it to "up to 36 dollars an hour". The promise finishes after most viewers have already left. Redline and chat hooks take 2.39 s and 2.93 s.
- **No hook has a contrast, a challenge or an identity call.** Nothing like "This intern out-earns...", "Guess what...", "If you're a sophomore..." or "Never say...". The `hooks.py` templates (names_hiring, company_pays, posted_range, as_an_intern, not_faang...) are honest and data-backed, which is good. But they are all the same move: name a company, state a fact.

### 2.3 One template, one skeleton: the "AI slop" read

- **Visual.**
  - Every scene sits on `background()`: a dark purple/blue gradient with glow orbs and a 90 px grid, drifting slowly.
  - Type is a heavy rounded sans with yellow karaoke words.
  - The whoosh on every cut is predictable (`sound_events`, `studio.py` lines 992–1011).
  - This is the default look of 2024–2025 faceless AI channels. A student who has scrolled past thousands of them classifies it in under half a second.
- **Script skeleton.** Count of published scripts containing each phrase:

  | Phrase | Scripts (of 137) |
  |---|---|
  | "Send this to..." | 128 (93%) |
  | "Save this" | 76 |
  | "Instead, say" / "Rewrite it like this" | 68 |
  | "Most people write/say" | 66 |
  | "link is in my bio" | 30 |
  | "I track" | 22 |
  | "below the median" | 12 |
  | "straight from the posting" | 10 |

  Seen four to five times a day, the structure becomes the brand, and it is a boring one.
- **Mosseri on authenticity.** His year-end memo said "authenticity is becoming infinitely reproducible" and described creators turning to "rawness as proof" ([Social Media Today, Jan 1 2026](https://www.socialmediatoday.com/news/instagram-chief-outlines-the-challenges-of-ai-content/808674/); [Om Malik's analysis](https://om.co/2026/01/01/what-is-instagrams-adam-mosseri-really-saying-in-his-year-end-memo/)). Polished-but-generic AI templates are what viewers now discount fastest.

### 2.4 The voice is fast enough but performs nothing

Measurements: Kokoro `af_heart`, production speeds 1.0 and 1.08 (the bandit arm in `experiments.py`).
- **Speed is fine.** Speech-only rate is 178–212 wpm at 1.08: job alert 177.8, chat 199.9, redline 212.2. That is not slow.
- **Every line has the same melody.** Each line starts high and falls. First-fifth pitch is 211–271 Hz and last-fifth is 172–211 Hz on every line of every script.
  - `synthesize_timed_lines` voices each line in a separate Kokoro call (`voice.py` line 259), so the contour resets every line. The result sounds like someone reading cue cards.
  - Overall pitch spread (10th to 90th percentile) is only 7.1–8.2 semitones.
- **Re-chunking does not fix it.** I re-synthesized each whole script in one pass (`joined.json`).
  - Pitch spread did not improve consistently: redline 7.14 to 7.63 semitones, job alert 8.21 to 6.74, chat 7.66 to 7.80.
  - The pauses got longer (0.12–0.54 s), which slows pacing.
  - Kokoro's prosody is the ceiling. The fix is performance design (per-line speed, beats, a second voice), and optionally a more expressive engine.
- **Punctuation does almost nothing.** In my test, ending "You got rejected again" with "?" or "!" instead of "." barely moved the final pitch. The script cannot "act" through punctuation.
- **Voice choice.** `af_heart` is the top-graded Kokoro voice. Only `af_heart` (A) and `af_bella` (A−) are top quality in [VOICES.md](https://huggingface.co/hexgrad/Kokoro-82M/blob/main/VOICES.md). As the default voice of the most popular open TTS, it is also the one people have heard most. That is my judgment, not a measured fact.
  - At speed 1.15, `af_jessica` (9.8 semitones), `af_sarah` (9.9) and `af_sky` (9.6) measured more animated than `af_heart` (8.1).
  - Those voices are graded lower for quality, so they need a listening test before use.
- **Missing performance elements.** No second voice, no laugh, no sarcasm, no whisper, no beat before the reveal.

### 2.5 Sound design signals "cheap"

- **Music bed.** `music_bed.py` synthesizes sine pads, a pluck arpeggio and noise drums at 120–128 BPM through a 1.8 kHz low-pass. It sounds like a placeholder.
- **SFX.** Every cut gets the same generated whoosh, so the sounds carry no meaning.
- **Audio is out of spec.** `mix_audio` (`reel_renderer.py` line 678) runs `loudnorm` and encodes `-c:a aac -b:a 192k` without `-ar`. The final mux copies the audio (`studio.py` line 1055). The delivered MP4s are AAC at **96 kHz**; ffprobe on all four previews shows `sample_rate=96000`. Meta's Reels spec is AAC with a 48 kHz maximum sample rate and 128 kbps ([IG User Media reference](https://developers.facebook.com/documentation/instagram-platform/instagram-graph-api/reference/ig-user/media)). Uploads are accepted, but this is a free correctness fix.
- **Real sound is now available for free.** The Instagram Audio API (2026) returns trending original sounds and royalty-free Sound Collection music and attaches them at publish time. See change 6.

### 2.6 There is no reason to comment, vote, save or send

- **Zero comments in 137 posts.** 135 captions end with a question, but nobody reads captions on reels that are skipped in 2 seconds, and the questions are generic.
- **No mechanic at all.** There is no poll, no quiz, no "guess", no hot take to disagree with, no joke to tag a friend on.
- **The CTA is generic and costly.** "Send this to the friend who's still looking" (or a variant) closes 93% of reels. Identity-specific sends ("send this to the friend who's on LeetCode problem 400") are what people actually forward. The current CTA end card ("Apply link / in my bio", @careerstacked pill, "tap the name" arrow) costs about 2.5–3.5 s of completion on every reel.
- **The playbook's blanket ban on comment CTAs** ("No engagement bait... The reels never use them", `GROWTH_PLAYBOOK.md`) is stricter than Instagram's guidance.
  - Instagram's recommendation guidelines flag asking people "to comment with a specific word, number, or emoji".
  - Instagram later clarified that what may affect recommendations is content that "attempts to game the system by eliciting specific interactions".
  - "Earnestly engaging with your audience in the comments and DMs" is "not considered to be engagement bait".
  - Third-party keyword-to-DM tools like ManyChat are acceptable ([Social Media Today](https://www.socialmediatoday.com/news/instagram-clarifies-advice-single-word-ctas-longer-reels/718151/)).
  - Genuine questions, polls and quizzes are fine. Single-word bait without a real reason is the risk.

### 2.7 Content choices that cost trust

- **Selling a job by calling it below median.** "That's 24% below the median of the 23 intern roles I track." Twelve published scripts contain "below the median".
- **Irrelevant filler.** "It's based in Detroit."
- **Incoherent LLM tip.** "Global South roles? Skip the generic apply." The tip grader let it through.
- **An unsourced factual claim** in job-alert scripts: "Early applicants get read by a human more often." With a no-fabricated-stats policy, this has to go or be sourced.
- **Broken or placeholder assets** (seen in earlier frame review): a Cloudflare 502 page captured as "THE REAL POSTING", cookie banners, clipped text, letter-avatar logos, and four identical $65/hr items in one spotlight.

### 2.8 The experiments cannot find a winner

`experiments.py` tests `voice_speed` [1.0, 1.08], `caption_size` [78, 66], `music_db` [-24, -30] and `job_tip` [on, off]. None of these can move an 84% skip rate to 60%.

Two problems with the scoring itself:
- **Saves and shares are too sparse to learn from.** At ~85 reach per reel, the mix of saves, shares and likes per reach averages under one event per reel.
- **Missing skip rates are imputed as 90.** Only the 6 newest reels have skip rate. The other 130 get `90` (`skip_rate if not None else 90`), so the bandit learns mostly from an imputed constant.

### 2.9 What wins in this exact niche (competitor data in `trend_posts`)

| Account (followers) | What works | Evidence |
|---|---|---|
| jomakaze (210k) | Tech/dev skits, reaction humor | Up to 272k likes; 97k likes and 3,917 comments on "Me reacting to the Binance Hack" |
| simplify.jobs (45.6k) | Relatable intern memes | 29,783 likes on "when the clock hits 5 i'm out of there" (65% of follower count); 12,716 on "i don't want to graduate" (both July 2024) |
| allenvert (205k) | Comment-keyword to DM funnels | 3,933 / 3,802 / 3,494 comments on "Comment 'Python'..." reels |
| joinhandshake (88k) | Comment-keyword to DM, urgency | 6,288 comments on the feed post "REMOTE ROLES HIRING NOW... Comment 'Cool Jobs'" |
| conniecodes (91k) | Building things on camera + keyword DM | 47,887 likes; 1,305 comments on "Comment 'ESP'" |
| zero2sudo (107k) | Urgency alerts ("[siren] Google 2027 SWE internship apps ARE OPEN") + keyword DM | 1,340 likes on the alert; 612 comments on the keyword post |
| arjay_the_dev (273k) | Opinionated tech takes | Up to 26k likes |
| wonsulting (224k) | Templated career news and success stories (feed) | **Averages 62 likes on 224k followers** |
| levels.fyi account in sample (1.4k) | Faceless salary-reaction reels | **Averages 8 likes** |

The pattern:
- Faceless, templated career info flops even with a big following (wonsulting).
- What travels is emotion (memes, skits), urgency (alerts), identity (intern life) and explicit engagement funnels (keyword to DM).
- Salary data alone is not enough (levels.fyi). It needs a game (guess it) or a contrast (who out-earns whom).

Caveat: this is 394 posts from 10 accounts, measured in likes and comments, not reach.

### 2.10 Reality check on "100k followers in a year, automated"

These are my estimates, labeled as assumptions, not sourced statistics.
- **Required views.** A niche utility account typically converts something like 0.2–1% of non-follower views into follows. 100k followers in a year would therefore need roughly 10–50M views, or 30k–140k views per day.
- **Current views.** About 4.5 reels per day at ~85 reach is roughly 400 accounts reached per day.
- **The gap** is 75–350x. That kind of growth only comes from breakouts: a handful of reels reaching 100k–2M views each. Those only happen with top-decile retention and sends.
- **With the current creative it will not happen.** With the changes below it becomes plausible but not guaranteed.

Gates to judge it by. These are my targets, not industry benchmarks:

| By | Median skip rate | Average watch | Reach / sends |
|---|---|---|---|
| Day 14 | ≤ 75% | – | At least 1 reel at ≥ 500 reach |
| Day 30 | ≤ 70% | ≥ 5 s | 1 reel per week at ≥ 1,000 reach |
| Day 90 | – | – | 1 reel per month at ≥ 50k views; sends per reach ≥ 1% |

If the day-30 gate is missed after these changes ship, more automation won't close the gap. The next step would be a human-made element (voice, face or hands), which is outside this brief.

---

## 3. The 15 highest-leverage creative changes (all implementable in code)

**Conventions**
- Canvas is 1080x1920. The safe content zone is x 60–940 (Instagram's buttons sit at x > 940) and y 220–1500 (top UI above, caption, username and audio UI below).
- `CX = 520` and `CAPTION_Y = 1370` stay.
- "No new permission" means it works with the current token: `instagram_basic` + `instagram_content_publish` via Facebook Login. The app calls `https://graph.facebook.com/{version}` (`instagram_meta.py` line 82).

### Change 1. Rebuild frame 0 as a moving "conflict card"

**Rules for every format, checked by a new `frame0_check()` that renders t=0 before encoding and fails the render if violated**
1. **Full opacity at t=0.** Every element on frame 0 is at 100% opacity. No fade-ins from transparent; the posted roundups start faded.
2. **A tension line.** 2–6 words, 120–150 px heavy type, at most 2 lines and 16 characters per line, top edge at y 300–380, contrast ratio ≥ 7:1 against its background.
3. **One proof object**, centered near (520, 960), about 600x600: a real number, a real wordmark or posting crop, the bad resume line, or the mascot (change 4).
4. **No labels as the first read.** Drop "STILL OPEN", "JOB DROP · NOV 9" and the "@careerstacked" corner text from frame 0. Labels can arrive at 1.0 s or later.
5. **No duplicate text.** While a headline is on screen, `wants_captions()`/`draw_captions()` (`studio.py` lines 261/332) suppress word captions. Captions resume when the headline leaves.
6. **Motion starts on frame 1 (33 ms) and finishes its first move by 200 ms.** Use one of four starters, chosen per format:

| Starter | Used for | t = 0 state | 0–200 ms motion | SFX at t = 0 |
|---|---|---|---|---|
| **Slam** | hot takes, myths, POV text | Tension line at scale 1.18, rotated −2° | `back_out` to 1.0 over 180 ms; ±8 px screen shake, 2 cycles in 150 ms | Low thud (−6 dB under voice peak) |
| **Counter** | pay reveals | "$00.00/hr" at 200–220 px, wordmark above | Rolls to the real value with `ease_out` over 600 ms | Tick every 50 ms; cash-register "cha-ching" on landing |
| **Strike** | resume, quiz, myth | The wrong line or answer, fully visible | Red marker strike draws across in 250 ms; "WRONG"/"MYTH" stamp lands at 350 ms | Marker squeak, then stamp |
| **React** | POV / skits | Mascot at full size with an extreme expression; a notification or chat bubble already 70% in | Bubble `back_out` 0.7 to 1.0 in 160 ms; mascot blinks at 250 ms | Phone buzz |

7. **A stronger global punch-in.** In `compose()` (`studio.py` line 933), change `zoom = 1 + 0.06 * (1 - t / 0.3)` to 1.10 to 1.00 over 0.20 s with `ease_out`.
8. **Retire the purple gradient and grid** (`background()`, line 233). Replace it with three "worlds", chosen by format, so the feed stops seeing one template:
   - **Paper:** cream `#F6F1E7`, ink `#111`, highlighter `#FFE14D`, red `#E5383B`. For resume, myth and quiz.
   - **Alert:** near-black `#0A0A0A`, yellow `#FFD60A` numbers, red `#FF3B30` pill. For pay and alerts.
   - **Phone:** generic light chat or notes UI with no brand logos. For POV and skits.

**Cover.** The cover is a separate lever. `cover_url` overrides `thumb_offset` for the Reels tab and profile grid ([IG User Media reference](https://developers.facebook.com/documentation/instagram-platform/instagram-graph-api/reference/ig-user/media)). Render a dedicated 1080x1920 cover (3–4 words plus a series badge) and host it next to the video. Keep `thumb_offset` as the fallback if the cover fails.

- **Code:** `studio.py` (`compose`, `background`, `scene_alert_hook` line 395, `_headline` line 678, `scene_redline` line 734, `scene_chat` line 767, the notes renderer); `instagram_meta.create_media_container` for `cover_url`.
- **Why:** skip rate is decided by what happens before 3 s, and Meta's own reels research found that delivering the hook with both visuals and sound and stating the message early correlate with top-performing ads ([Social Media Today on Meta/Toluna tips, Dec 2025](https://www.socialmediatoday.com/news/meta-shares-reels-tips-for-marketers/806808/); ad research, directionally applicable).
- **Effort:** medium. **New permission:** none.

### Change 2. Hook rules: promise by 1.6 s, tension word, short money

**Writing rules** (enforce in `hooks.py` and `formats.py` with a linter that rejects violations)
- **Length:** at most 8 words and 45 characters. Target spoken length 1.0–1.6 s.
- **At least one tension device:**
  - a number with a unit ("$61.90/hr")
  - a contrast ("more than", "vs", "but")
  - a challenge ("Guess", "Spot", "Find")
  - a negative command ("Never", "Stop", "Don't")
  - an identity call ("If you're a CS sophomore")
  - a surprising negation ("isn't", "0 of them")
- **Banned openers:** a company list, "Apply to", "Make your", "Tip:", dates, "Here are", "When they ask".
- **Payoff tease by 3 s:** line 2 must hint at the payoff ("...the last one is the one nobody applies to").

**Speech rules** (`voice.py`)
- **`_say_money` (line 98) speaks money short and drops "up to"** (it stays on screen):
  - "$61.90/hr" becomes "sixty-one ninety an hour".
  - "$36/hr" becomes "thirty-six an hour".
  - "$140K/yr" becomes "a hundred forty K".
  - Expected effect: the Duolingo hook drops from 3.81 s to about 2.0 s.
- **Pauses:** `voice_pause_after_hook` 0.32 to 0.10–0.12 s. `voice_pause_between_lines` 0.20 to 0.14 s.
- **Turn words:** line 2 starts with one ("But", "Except", "Here's the catch", "Wait").

**Evidence:**
- Measured hook durations are 2.4–3.9 s against a 3 s skip window.
- Emplifi found that Reels where speech starts in the first 3 s retain better than music-only Reels: +11.7% at 3 s and +24.7% at 10 s, across 10,110 Facebook Reels from 704 brand Pages ([Emplifi](https://emplifi.io/resources/facebook-reels-data/); [Social Media Today coverage](https://www.socialmediatoday.com/news/human-speech-and-presence-help-drive-reels-engagement/815381)). This is vendor data on Facebook, so it is directional only.

**Effort:** small. **New permission:** none.

### Change 3. Replace the format slate with mechanics proven in this niche

**New formats** (each detailed in section 4)

| Code | Format | Built from | Engagement mechanic |
|---|---|---|---|
| F1 | Guess the pay | Real posting ranges | Native poll, reveal at the end |
| F2 | POV / meme with the mascot | OA, ghosting, rejection, FOMO, imposter syndrome | 7–12 s, loopable, text-led, trending audio |
| F3 | Siren alert: "[Company] internship apps opened today" | The tracker's first-seen time | Urgency and FOMO (zero2sudo pattern) |
| F4 | Myth vs. data | Counts from the posting corpus (GPA mentions, openings this month, top payers) | Data the pipeline already has |
| F5 | "What does this print?" | Python puzzles **verified by executing the snippet** before render | Zero hallucination risk |
| F6 | "Rate this bullet" (replaces redline) | Example bullets | Poll first, rewrite second |
| F7 | Two-voice interview skit (replaces chat) | Interviewer voice vs. candidate | Buzzer on the wrong answer, ding on the right one |
| F8 | Search hacks (keep) | Existing best performer | Rendered as a real URL bar being typed, with the result appearing |

**Pause:**
- **Carousels:** mean reach 1.7. Pause until 1k followers.
- **The notes format:** typing starts at 3 s, and the LLM tips are unreliable.
- **Plain "X, Y, Z are hiring" roundups:** 92% skip.

**Initial mix** (3–4 reels per day; the bandit reweights by skip rate after 10 posts per format)

| Share | Formats |
|---|---|
| 30% | F8 hacks + F3 alerts |
| 20% | F1 guess the pay |
| 20% | F2 POV / meme |
| 15% | F5 / F4 puzzles and myths |
| 15% | F6 / F7 |

**Kill/scale rule** (after 10 posts per format):
- Kill if median skip rate is above 85%.
- Scale if it is under 70% or sends per 100 reach is at least 1.0.

- **Code:** `formats.py` builders, new scene functions in `studio.py`, the planner mix.
- **Evidence:** section 2.9 (competitor data) and the hack format's lead in section 1.
- **Effort:** large. **New permission:** none.

### Change 4. Give the account a face without faking a human: a recurring 2D mascot and two-voice dialogue

**Design**
- **The character:** a procedurally drawn character in PIL (call it "the intern"):
  - head, eyes and brows
  - 5 mouth shapes (closed, small, open, wide, "o")
  - 6 expressions (neutral, shocked, smug, crying, sweating, side-eye)
  - optional props (laptop, phone)
- **Placement:** lower-left third, about x 140–460 and y 980–1400, clear of the right-side buttons.
- **Mouth sync:** the mouth opens and closes on the existing `TimedWord` timings, with one open-close per estimated syllable.
- **Expressions change on beats:** a new expression every 1.5–2.5 s.

**Dialogue**
- Kokoro `af_heart` is the narrator or the mascot.
- A male Kokoro voice plays "the interviewer", "the recruiter" or "the group chat". Shortlist `am_michael` and `am_puck` and pick by a one-time listening test, because male voices are graded lower in [VOICES.md](https://huggingface.co/hexgrad/Kokoro-82M/blob/main/VOICES.md).
- Speakers alternate with 0.06–0.10 s gaps for snappy banter.

**Why:**
- Emplifi measured +3.6% 3-second and +10.1% 10-second retention when a person appears early in Facebook Reels ([Emplifi](https://emplifi.io/resources/facebook-reels-data/)).
- A stylized cartoon gets part of the "someone is here" effect without a realistic AI human, which would require labeling and invite distrust.
- Skits are how the biggest account in the sample grew (jomakaze).

**Effort:** medium to large. **New permission:** none.

### Change 5. Voice: design a performance, not a reading

**Now, inside Kokoro**
- **Per-line speed map** instead of one global speed:

| Line | Speed | Notes |
|---|---|---|
| Hook | 1.12 | |
| Context lines | 1.06 | |
| Line before the reveal | 0.98 | Followed by a 0.30 s "beat" |
| Reveal line | 0.94 | Slower and emphatic |
| Closing / send line | 1.15 | |

  Kokoro's `create()` takes a speed per call, and lines are already voiced separately (`voice.py` line 259), so this costs almost nothing.
- **Dialogue formats** switch voice per speaker (change 4).
- **Write for the ear:** short sentences, contractions, one aside per reel ("yes, per hour"). Kokoro barely reacts to "?" or "!", so put attitude in the words.

**Optional higher-ceiling path (degrades to Kokoro)**
- **Use the existing key.** If `LLM_API_KEY` holds a Gemini API key (the workflow treats it as optional), synthesize the whole reel in one Gemini TTS request, two speakers when needed. Add a style prompt such as: "Read like a 21-year-old CS student telling a friend a secret: quick, amused, slightly conspiratorial; pause before the number."
- **Docs:** [Gemini speech generation](https://ai.google.dev/gemini-api/docs/speech-generation); multi-speaker in [Cloud Gemini-TTS docs](https://cloud.google.com/text-to-speech/docs/gemini-tts).
- **Word timings:** split sentences by silence detection, then reuse `_time_words` proportional timing inside each sentence. Upgrade later to forced alignment with faster-whisper on CPU if caption sync looks off.
- **Quota is uncertain.** The free-tier TTS quota is unpublished and reportedly about 10 requests per day for some TTS preview models. Those are developer forum reports, not documentation ([forum 1](https://discuss.ai.google.dev/t/what-are-the-rpd-rpm-and-tpm-limits-for-gemini-3-1-flash-tts-preview-per-tier/141793), [forum 2](https://discuss.ai.google.dev/t/gemini-lies-about-free-tier-quota-limits-sudden-resource-exhausted-blockers-on-tts-models/177531); [rate-limit page](https://ai.google.dev/gemini-api/docs/rate-limits)).
- **Safeguards:** one request per reel, cache by script hash, fall back to Kokoro on any error or 429, and never block a post.

**Not now:** [Chatterbox Turbo](https://huggingface.co/ResembleAI/chatterbox-turbo). It is MIT-licensed and expressive, but GPU-oriented and needs a reference voice clip, which is risky on a 30-minute CPU runner.

**Effort:** medium. **New permission:** none (reuses the existing optional key).

### Change 6. Replace the synthetic music bed with real audio via the Instagram Audio API

**What the API offers**
- `GET /ig_audio?audio_type=music&user_id={ig-user-id}` with no `search_query` returns trending audio. `audio_type=original_sound` returns trending original sounds.
- Attach a track at container creation with `audio_configuration={"audio_id":"…","audio_volume":1–100,"video_volume":1–100}`.
- Requirements: Facebook Login or Unified Login, plus `instagram_basic` and `instagram_content_publish`. The repo uses Facebook Login and already holds both ([Audio API docs](https://developers.facebook.com/docs/instagram-platform/content-publishing/audio-api); [changelog](https://developers.facebook.com/documentation/instagram-platform/changelog)).

**Implementation**
1. Fetch the trending list once per day and cache it. Choose tracks by simple mood rules: upbeat for alerts and pay, comedic or quirky for POV, neutral for hacks.
2. Render once, then **mux twice** with `-c:v copy`, which takes seconds: one voice+SFX-only track and one with the current bed. Publish the voice-only file with `audio_configuration`:
   - Voiced formats: start at `audio_volume` 12–15 and `video_volume` 100.
   - Text-only meme formats: `audio_volume` 100 and `video_volume` 40.
3. If container creation fails, retry with the bed version and no `audio_configuration`. The existing optional-field retry in `create_media_container` (line 244) shows the pattern.
4. After publishing, read `media_audio_type` to confirm music attached.

**Caveats:**
- How `audio_volume` maps perceptually is not documented. One human listening check is needed before voiced formats use it widely.
- For reels with licensed audio, `media_url` is omitted from API reads (July 30, 2026 changelog). Treat `media_url` as optional anywhere it is read.

**Effort:** medium. **New permission:** none (rollout availability may vary, so build it behind a flag with fallback).

### Change 7. A native poll or comment prompt on every reel (caption add-ons)

**What the API allows**
- `poll_attachment`: 2–4 options of 1–25 characters each, serialized to 200 characters or fewer, optionally with `is_poll_duration_extended=true`.
- `is_comment_prompt_used=true`: the caption becomes the prompt people answer in the comments.
- Supported on reels; write-once; at most one add-on per post.
- A post publishes even if the add-on fails, with `caption_add_on_attachment_status` (for example `POLL_CREATION_FAILURE`).
- Results come back through `GET /{media-id}/poll_attachment` (vote shares) and `GET /{media-id}/prompt_response`.
- Available for the Instagram API with Facebook Login, which this app uses ([Caption add-ons](https://developers.facebook.com/documentation/instagram-platform/content-publishing/caption-add-ons); [poll_attachment](https://developers.facebook.com/documentation/instagram-platform/instagram-graph-api/reference/ig-media/poll_attachment); [prompt_response](https://developers.facebook.com/documentation/instagram-platform/instagram-graph-api/reference/ig-media/prompt_response)).

**Usage rules**
- Quiz, pay and hot-take formats get a poll; POV, relatable and insider formats get a comment prompt.
- The add-on requires the caption to be the question, so poll posts get short captions: question, one keyword line, three hashtags.
- Example: caption "Guess what Samsara pays its software interns." with `poll_attachment={"option_a":"$37/hr","option_b":"$50/hr","option_c":"$61.90/hr"}`. Decoys are derived as 0.6x and 0.8x of the real value, rounded. The real value comes from the posting, and the video reveals it at the end.
- **Close the loop with real data.** Read poll results and prompt responses back into the planner. They become non-fabricated "audience data" for later reels ("62% of you picked remote over SF"), quoted without usernames.

**Unknown:** whether poll votes count as a ranking signal. Measure skip rate and sends on poll vs. no-poll reels before going 100%.

**Effort:** small to medium. **New permission:** none.

### Change 8. Comments people want to write, with the keyword-to-DM funnel built dormant

**Now (no permission)**
- End the voiceover with an open, experience-based prompt that matches the caption prompt: "What's the worst line you've gotten in a rejection email?" or "Write your first sentence for 'tell me about yourself'."
- Never "comment YES", never "type 1 if...".

**Dormant**
- A keyword-to-DM funnel: "Comment SHEET and I'll DM you the 40 internships paying $50+/hr". It is the strongest comment engine in this niche (Handshake 6,288 comments; allenvert 3,800+; conniecodes 1,305), and Instagram has said ManyChat-style keyword tools are acceptable ([Social Media Today](https://www.socialmediatoday.com/news/instagram-clarifies-advice-single-word-ctas-longer-reels/718151/)).
- It needs comment and messaging scopes the current token does not have. Build it behind a flag that turns on only when the token's scopes include them.
- **Never** say "comment X" until the DM can actually be sent. A broken promise is worse than no CTA.

**Effort:** medium. **New permission:** yes, for the DM part.

### Change 9. Specific send triggers, loop endings, no end card

- **Delete the `scene_cta` end card** (`studio.py` line 550) for every format except job alerts. For job alerts, shrink it to at most 1.2 s, overlapped with the last spoken line.
- **One send line per reel, written for the concept and the identity**, shown on screen during the payoff. Examples:
  - "Send this to the friend on LeetCode problem 400."
  - "Send this to the group chat."
  - "Send this to whoever has an OA this week."

  Sends per reach is one of Mosseri's three signals and matters most for non-followers ([Social Media Today](https://www.socialmediatoday.com/news/instagram-shares-algorithm-2025/738034/)).
- **Loops:** the last frame matches frame 0 (the same blurred number, the same mascot pose), or the last line runs into the first ("...and that's why this intern makes" loops to "$61.90 an hour").
- **Length targets:** 7–12 s for memes and quizzes; 15–22 s for utility. Current reels run 18–27 s with 1.3–3.9 s average watch.
- **Effort:** small. **New permission:** none.

### Change 10. SFX that mean something, and a pattern interrupt every 1.5–2.5 s

**Replace the whoosh-on-every-cut** with a semantic map, all synthesized in `sfx.py` (no licensing risk):

| Event | Sound |
|---|---|
| Money reveal | Two-ping cash register (2.0 / 2.6 kHz, 60 ms apart) plus a short shaker |
| Wrong | Square-wave buzzer, 110 Hz, 250 ms |
| Right | Ding: 1.6 kHz sine with a 3.2 kHz partial, 400 ms decay |
| Typing | Clicks |
| "But" / "actually" | Record scratch (filtered noise sweep 3 kHz to 300 Hz in 180 ms) |
| Rejection | Three-note descending synth |
| Alerts | Short two-tone siren blip (700 / 950 Hz, 150 ms each) |
| Stamps | Thud plus paper noise |

- **Level:** SFX peaks about 6 dB under voice peaks.
- **Visual interrupts on the same beats:** zoom punch 1.0 to 1.08 in 80 ms on key words, a color flip on reveals, a ±6 px shake for 150 ms on "rejected".
- **Code:** `studio.sound_events` (line 992), `sfx.py`, scene functions.
- **Effort:** small to medium. **New permission:** none.

### Change 11. A script QA linter: kill the scaffolding and the facts that hurt

**Ban these strings** (rewrite with a template or the LLM, or drop the line):
- "Most people write:", "Rewrite it like this:", "They ask:", "Most people say:", "Instead, say:"
- "That's straight from the posting", "of the N intern roles I track"
- "It's based in", "% below the median"
- "Tip:" as a line opener
- The generic "Send this to the friend who's still looking"

**Content rules**
- **Comparisons only when they surprise upward.** Top quartile, "more than X". Never advertise a job by saying it pays below median.
- **No unsourced factual claims.** Remove "Early applicants get read by a human more often". Replace it with verifiable facts from the posting ("Posted 2 days ago") or clearly marked opinion ("I'd apply this week").
- **LLM tips must pass a coherence gate.** The tip names a concrete action and object, makes sense as a standalone sentence, and has no fragments like "Global South roles? Skip the generic apply." Otherwise fall back to the curated library.

**Effort:** small. **New permission:** none.

### Change 12. Asset quality gates: never ship a broken proof

- **Reject a page capture** if:
  - its text contains "502", "Bad gateway", "Access denied", "Just a moment", "Attention Required", "cookie", "Accept all" or "Sign in"
  - or more than 40% of the visible area is blank
  - or the target text (title or pay) is not found.

  Retry once, then drop the proof scene rather than ship it.
- **No letter-avatar logos on frame 0.** If the real logo is unavailable, use a bold typographic wordmark of the company name; it looks intentional, not broken.
- **Dedupe spotlight and countdown items** by (title, pay, location).
- **Check text fit:** measure the rendered bounding box against the safe zone and shrink or rewrap. No clipped text.
- **Effort:** small to medium. **New permission:** none.

### Change 13. Experiment on things that can matter, scored on the metric that has data

- **Replace `DIMENSIONS` in `experiments.py`** with macro arms:

| Arm | Options |
|---|---|
| format | the F1–F8 set |
| frame0_starter | slam / counter / strike / react |
| voice_mode | kokoro_single / kokoro_dialogue / gemini |
| music_source | ig_audio_api / synthetic_bed / none |
| length_bucket | 8–12 s / 15–22 s |

- **Primary score: skip rate.** About 100 viewers per reel gives roughly ±4 points of standard error, so 10–15-point differences show within 5–8 reels per arm. **Secondary score:** sends and saves per reach.
- **Do not impute missing skip rates as 90.** Exclude them.
- **Backfill the metrics:** fetch `reels_skip_rate` and `ig_reels_avg_watch_time` for every reel still inside the insights window. Only 6 of 136 have them now.
- **Effort:** medium. **New permission:** none.

### Change 14. Cadence, repetition, trial reels and covers

- **Cadence:** about 3 reels per day during the rebuild, down from the current 4–5 (29–36 per week). Spend the saved runner time on quality gates and the voice path.
- **No identical hook text within 30 days.** Reusing a winning topic requires a new hook, a new frame 0 and a new voice take.
- **Trial reels:** keep `trial_reels="auto"`. When eligible, also route the bold formats (hot takes, memes) through trial reels with `SS_PERFORMANCE`, so they test on non-followers first.
  - Third-party guides consistently put eligibility at about 200 followers for professional accounts. Confirm against Instagram Help ([Instagram/Meta announcement](https://about.fb.com/news/2024/12/trial-reels-try-content-non-followers-first/); [Buffer](https://buffer.com/resources/instagram-trial-reels/); [API support, Dec 2025](https://developers.facebook.com/blog/post/2025/12/03/instragram-api-updates/)).
- **Covers:** use `cover_url` with a series-branded cover (change 1). The profile grid is what converts a visit into a follow.
- **Effort:** small. **New permission:** none.

### Change 15. Audio correctness and AI disclosure

**Audio**
- **Sample rate and bitrate:** in `mix_audio` (`reel_renderer.py` line 678), add `-ar 48000` and change `-b:a 192k` to `-b:a 128k`, or append `aresample=48000` after `loudnorm`. Spec: AAC, 48 kHz maximum, 128 kbps ([IG User Media reference](https://developers.facebook.com/documentation/instagram-platform/instagram-graph-api/reference/ig-user/media)).
- **Voice chain before the mix:** `highpass=f=80`, gentle compression (about 3:1 at −18 dB), +2.5 dB presence around 3.5 kHz, a light de-esser. Keep `loudnorm=I=-14`.

**AI disclosure**
- Keep `is_ai_generated=true`.
- Instagram says AI labels "are informational and don't affect distribution".
- Since December 2026, realistic AI content that isn't properly disclosed is excluded from recommendations to new audiences ([TechCrunch, Dec 2 2026](https://techcrunch.com/2026/12/02/instagram-cracks-down-on-undisclosed-realistic-ai-generated-content/); [changelog on `is_ai_generated`](https://developers.facebook.com/documentation/instagram-platform/changelog)).

**Effort:** small. **New permission:** none.

### Suggested build order

| Week | What ships | Changes |
|---|---|---|
| 1 | Zero-risk fixes | 15 (audio spec), 11 (linter), 12 (asset gates), 2 (hook rules and money speech), 9 (send lines, end card), 1 (frame-0 rules and starters on existing formats), 7 (polls and prompts) |
| 2 | New formats | 3 (F1, F3, F5, F8 first), 10 (SFX), 13 (bandit), 14 (cadence, covers) |
| 3 | Bigger builds | 4 (mascot and dialogue, F2 and F7), 6 (Audio API with fallback), 5 (optional Gemini path), 8 (dormant DM funnel) |

---

## 4. Twenty-five hooks and concepts (first-frame text included)

Rules that apply to all 25:
- **First-frame text** is exactly what is on screen at t=0, at full opacity.
- **Spoken hook** lasts 1.0–1.6 s.
- **Real data only.** Every number comes from a stored posting or is computed from the pipeline's own corpus, and is shown with its basis ("posting lists up to...", "of N postings I track").
- **Labels:** skits are clearly hypothetical (POV), and example resumes are labeled as examples.
- **No real company's emails, chats or UI** are mocked up.
- **No emoji in this document.** "(siren icon)" marks a drawn icon.

### A. Relatable humor (POV / meme; mascot; 7–12 s; text-led; trending audio)

**1. "The OA link"** (OA anxiety)
- **First-frame text:** "POV: the OA link just arrived"
- **Frame 0:** A generic email notification ("Online Assessment: 90 minutes", no company); mascot with wide eyes. React starter with a phone-buzz SFX.
- **Spoken hook:** "Ninety minutes. Two questions."
- **Beats:**
  1. "Question one says 'easy'." The problem statement scrolls forever.
  2. Mascot sweats.
  3. Payoff card: "Read the constraints first. n up to 10^5? You need O(n log n)."
- **Engagement:** poll "How'd your last OA go?" with "Passed" / "Pain" / "Didn't even start". Send line: "Send to whoever has an OA this week."

**2. "Rejection email bingo"** (rejection)
- **First-frame text:** "Rejection email bingo. Got 5?"
- **Frame 0:** A 3x3 bingo grid of generic phrases, all visible: "After careful consideration", "moved forward with other candidates", "keep your resume on file", "highly competitive", "not a reflection of your abilities"... The first stamp lands at 200 ms.
- **Spoken hook:** "Rejection email bingo. Let's go."
- **Beats:**
  1. Stamps land as the voice reads four phrases.
  2. "BINGO" with the rejection jingle.
  3. Payoff: "Reply to every one in one line. 'Thanks, I'd love to be considered for future roles.' Ten seconds, good last impression."
- **Engagement:** comment prompt "Which line have you gotten the most?"

**3. "Day 23 of 'we'll be in touch'"** (ghosting)
- **First-frame text:** "Day 23 of 'we'll be in touch'"
- **Frame 0:** The day counter flips 1 to 23 in 500 ms with ticks; the mascot stares at a phone.
- **Spoken hook:** "Day twenty-three. Still nothing."
- **Beats:**
  1. Inbox refresh gag.
  2. "Here's the move."
  3. The one-line follow-up template on screen: "Hi [name], I'm still very interested in [role]. Is there an update on timing?"
  4. "Then keep applying like they said no."
- **Engagement:** poll "Longest you've been ghosted?" with "1 week" / "1 month" / "Still waiting". Send line: "Send to the friend refreshing their inbox."

**4. "400 LeetCode problems vs. one question"** (LeetCode, behavioral)
- **First-frame text:** "Solved 400 LeetCode. First question:"
- **Frame 0:** An interviewer speech bubble pops at 150 ms: "So, tell me about yourself." The mascot freezes. Record scratch.
- **Spoken hook** (interviewer voice): "So... tell me about yourself."
- **Beats:**
  1. The rambling-answer text gets a buzzer.
  2. Structure card: "Now (what you do) → Proof (one project + a number) → Next (why this role)".
  3. A worked example.
- **Engagement:** comment prompt "Write your first sentence below." Send line: "Send to your LeetCode grind partner."

**5. "The group chat when one friend gets the offer"** (internship FOMO)
- **First-frame text:** "POV: the group chat at 11:52 PM"
- **Frame 0:** A bubble "I GOT THE INTERNSHIP" pops at 100 ms; typing dots from the others.
- **Spoken hook** (two voices): "I got the internship!" ... "congrats."
- **Beats:**
  1. Increasingly fake congrats.
  2. Narrator: "Real move: ask them three things."
  3. Card: their resume, where they applied, when they applied.
- **Engagement:** poll "Which friend are you?" with "Got the offer" / "Typing congrats" / "Left on read". Send line: "Send this to the group chat."

**6. "Week 1: I understand 0% of this codebase"** (imposter syndrome)
- **First-frame text:** "Week 1. I understand 0% of this."
- **Frame 0:** The mascot in front of a code wall; a "0%" bar glitches between 0 and 1%.
- **Spoken hook:** "Week one. I understand zero percent."
- **Beats:**
  1. "Everyone else looks fine."
  2. "They're not."
  3. Card: "Ask these in week 1: Who do I ask when stuck? What does 'done' look like? What did last year's intern ship?"
- **Engagement:** comment prompt "Most confusing thing from your first week?" Send line: "Send to an incoming intern."

### B. Salary shock (real postings; games, not lists)

**7. "Guess the pay"**
- **First-frame text:** "Guess what [Company] pays interns"
- **Frame 0:** The real wordmark, role and city; the number covered by a shimmering redaction bar; three answer buttons; a 3 s timer ring.
- **Spoken hook:** "Guess what [Company] pays its interns."
- **Beats:**
  1. Two clues (team, city).
  2. Countdown.
  3. Counter reveal to the posting's top of range, with "posting lists up to" on screen.
  4. "Per hour."
- **Engagement:** poll with the three options (real value plus 0.6x and 0.8x decoys). Send line: "Send to the friend who says internships don't pay."

**8. "12 weeks at $X/hr = ?"**
- **First-frame text:** "12 weeks at $61.90/hr = ?"
- **Frame 0:** A calculator; keys pressing from 100 ms with clicks.
- **Spoken hook:** "One summer at sixty-one ninety an hour?"
- **Beats:**
  1. 61.90 x 40 x 12 counts up to $29,712, labeled "before tax, 40 h/week".
  2. "That's one internship."
  3. "Posting's still open."
- **Engagement:** poll "Would you take it?" with "Instantly" / "Depends on city".

**9. "Same internship, two cities"** (only when a posting lists per-location ranges)
- **First-frame text:** "Same internship. $[X]/hr apart." (X is the real gap between the posting's city ranges)
- **Frame 0:** A split screen slices in at 100 ms; two city cards with counters.
- **Spoken hook:** "Same job. Different city. Different pay."
- **Beats:**
  1. A crop of the posting's range table.
  2. Both numbers land.
  3. The poll question on screen.
- **Engagement:** poll "Which would you pick?" with "[City A] $X" / "[City B] $Y". No cost-of-living claims unless sourced.

**10. "#1 intern pay this week"** (weekly series, for appointment viewing)
- **First-frame text:** "#1 intern pay this week:"
- **Frame 0:** A podium with slot #1 covered; drumroll.
- **Spoken hook:** "This week's highest-paying internship."
- **Beats:** #3, then #2, then the #1 reveal with a counter, then "still open".
- **Engagement:** comment prompt "Which company should I check next week?" Same cover every week; follow driver: "Follow for next week's #1."

**11. "This intern out-earns this new grad"** (salary envy; data-dependent)
- **First-frame text:** "Intern vs. new grad: who earns more?"
- **Frame 0:** Two real posting cards with a bar race starting at 100 ms.
- **Spoken hook:** "This intern out-earns this new grad. Per hour."
- **Beats:**
  1. Annual converted to hourly (÷ 2080, shown on screen).
  2. Reveal.
  3. "The company matters more than the title." (opinion)
- **Engagement:** poll "Surprised?" with "Very" / "Not at all". Use only when both postings are current and real.

### C. Controversy / hot takes (opinions, framed as opinions)

**12. "LeetCode isn't your problem"**
- **First-frame text:** "LeetCode isn't your problem."
- **Frame 0:** Paper world; "isn't" slams in (Slam starter); mascot side-eye.
- **Spoken hook:** "LeetCode isn't your problem."
- **Beats:**
  1. "No OAs? It's your resume."
  2. "Failing OAs? Then it's LeetCode."
  3. A three-box diagnosis flowchart.
- **Engagement:** poll "Agree?" with "Agree" / "Cope". Send line: "Send to the friend on problem 500."

**13. "AI isn't why you're getting rejected"** (AI anxiety)
- **First-frame text:** "AI isn't why you're rejected."
- **Frame 0:** A robot icon struck through in red at 200 ms (Strike starter).
- **Spoken hook:** "AI isn't why you're getting rejected."
- **Beats:**
  1. "The fixable stuff:"
  2. Applying weeks after posting, vague bullets, no project with real users.
  3. One concrete fix.
- **Engagement:** poll "How worried are you about AI?" with "Very" / "A little" / "Not at all". The results become the next reel's data. No AI job-loss statistics unless sourced.

**14. "Stop writing cover letters. Except here."**
- **First-frame text:** "Stop writing cover letters. Except..."
- **Frame 0:** A letter crumples at 100 ms with a paper SFX.
- **Spoken hook:** "Stop writing cover letters... except here."
- **Beats:**
  1. "Optional? Skip it." (opinion)
  2. "Write one for small companies, career switches, or when required."
  3. A one-line opener template.
- **Engagement:** poll "Do you still write them?" with "Always" / "Never" / "Only if required".

**15. "Your to-do app isn't a project"**
- **First-frame text:** "Your to-do app isn't impressing anyone."
- **Frame 0:** A checklist item "Build to-do app" gets unchecked with a buzzer.
- **Spoken hook:** "Your to-do app isn't impressing anyone."
- **Beats:**
  1. "Build something one real person uses."
  2. Three ideas: a club sign-up bot, a class-clash finder, a dining-hall menu tracker.
  3. "Put the user count on your resume."
- **Engagement:** comment prompt "What's the project you're proudest of?" Send line: "Send to the friend with three to-do apps on GitHub."

### D. Quiz / puzzle

**16. "What does this print?"**
- **First-frame text:** "What does this print? 5 seconds."
- **Frame 0:** 4–6 lines of Python fully visible by 400 ms (no slow typing), a 5 s timer ring, ticking. Example gotchas: `a = [[0]*3]*3` aliasing, a mutable default argument, `0.1 + 0.2 == 0.3`.
- **Spoken hook:** "What does this print? Five seconds."
- **Beats:**
  1. Timer.
  2. Output reveal with a ding.
  3. A one-line why.
- **Engagement:** poll with 2–4 output options of 25 characters or fewer, or the comment prompt "Your answer?"
- **Guardrail:** the pipeline executes the snippet in a sandboxed subprocess and only renders if the output matches the answer key.

**17. "Spot the line that's wasting space"**
- **First-frame text:** "1 line here is wasting space. Find it."
- **Frame 0:** An example resume card with 4 numbered bullets; a magnifier sweeps across from 100 ms.
- **Spoken hook:** "One line on this resume is dead weight."
- **Beats:**
  1. 3 s of ticking.
  2. A red circle on "Responsible for various tasks".
  3. A rewrite with a number.
- **Engagement:** poll "Which line?" with "Line 1" / "Line 2" / "Line 3" / "Line 4". Labeled "example resume".

**18. "Which answer gets the offer?"**
- **First-frame text:** "'Why should we hire you?' A, B or C?"
- **Frame 0:** Three answer cards fan out from 100–300 ms with card-flick SFX.
- **Spoken hook** (interviewer voice): "Why should we hire you?"
- **Beats:**
  1. Read A (arrogant), B (generic), C (specific with proof).
  2. Buzzer, buzzer, ding.
- **Engagement:** poll "A" / "B" / "C". Send line: "Send to the friend with an interview this week."

**19. "Guess the company from the perks"**
- **First-frame text:** "[Perk]. $[X]/hr. Which company?" (perk and pay taken from the posting, for example "Free housing. $[X]/hr. Which company?")
- **Frame 0:** Perks print like a receipt at 100 ms with printer SFX; three company names as options.
- **Spoken hook:** "Guess the company from the perks."
- **Beats:**
  1. Clue 2 (city).
  2. Wordmark reveal with cash SFX.
  3. "Still open."
- **Engagement:** poll with the three company names. Perks must appear in the posting text.

### E. Myth-busting from the pipeline's own posting corpus

**20. "Myth: you need a 3.8 GPA"**
- **First-frame text:** "Myth: you need a 3.8 GPA."
- **Frame 0:** A "MYTH" stamp slams at 100 ms.
- **Spoken hook:** "You don't need a three-point-eight."
- **Beats:**
  1. "I checked [N] internship postings I track."
  2. "[X] mention GPA at all. [Y] ask for 3.5+."
  3. "What they do list most: [top 3 skills]."
- **Engagement:** poll "Your GPA situation?" with "3.8+" / "3.0–3.7" / "Don't ask".
- **Guardrail:** run only if X/N is genuinely small. If the data doesn't support "myth", don't publish.

**21. "Internship season is over?"**
- **First-frame text:** "'Internship season is over.' Is it?"
- **Frame 0:** A calendar with the current month circled; a counter of new postings rolls up.
- **Spoken hook:** "Think internship season is over?"
- **Beats:**
  1. "[N] new internship postings first seen this month in my tracker."
  2. Three wordmarks.
  3. "Link in bio."
- **Engagement:** poll "Applied this month?" with "Yes" / "Not yet". Run only if N is meaningful (for example, 15 or more).

**22. "Top 5 intern pay right now. 0 are FAANG."** (only if true)
- **First-frame text:** "Top 5 intern pay. 0 are FAANG."
- **Frame 0:** A list frame with #5 popping in at 100 ms.
- **Spoken hook:** "None of these are FAANG."
- **Beats:**
  1. #5 to #1 with counters.
  2. "From [N] postings I track."
- **Engagement:** comment prompt "Which company surprised you?" The existing `not_faang` hook logic provides the truth check.

### F. Insider secrets and urgency (the hack DNA, which already wins)

**23. "Change this number on LinkedIn"**
- **First-frame text:** "Change this number. Thank me later."
- **Frame 0:** A URL bar showing `...f_TPR=r86400` with "86400" highlighted at 100 ms and a key click.
- **Spoken hook:** "Change this one number on LinkedIn."
- **Beats:**
  1. "86,400 seconds is 24 hours."
  2. "Set it to 3600 for the last hour."
  3. The URL edits live.
- **Engagement:** comment prompt "What search trick should I show next?" Send line: "Send to the friend applying to three-week-old postings."
- **Guardrail:** verify the shorter window still works before publishing. It is community-known behavior, not documented.

**24. "(siren icon) [Company] internship apps just opened"**
- **First-frame text:** "[Company] internship apps just opened"
- **Frame 0:** The siren icon flashes red/white every 100 ms for 400 ms, with a siren blip; "First seen by my tracker: today 9:14 AM".
- **Spoken hook:** "[Company] internship apps just opened."
- **Beats:**
  1. Pay, if listed.
  2. Location and eligibility.
  3. "Link in bio."
- **Engagement:** poll "Applying?" with "Already did" / "Tonight" / "Not eligible".
- **Guardrail:** say "first seen" unless the posting states a date.

**25. "Offer rescinded? Do this in 24 hours."** (layoffs)
- **First-frame text:** "Offer rescinded? Do this in 24 hours."
- **Frame 0:** An envelope tears at 100 ms with a paper SFX.
- **Spoken hook:** "Offer rescinded? Don't panic. Do this."
- **Beats:**
  1. "Ask the recruiter for the reason in writing, and whether they offer anything for rescinded offers."
  2. "Tell your career center today."
  3. "Message every recruiter you've talked to this season. Honestly."
- **Engagement:** comment prompt "Has this happened to you or a friend?" Advice only; no layoff statistics unless sourced.

---

## 5. What NOT to do

1. **Don't use "Comment [WORD]" unless the DM automation exists and is on.** Never promise a DM you can't send. Don't use single-word bait like "type YES" or "comment 1 if" with no real purpose. That is the pattern Instagram flags ([Social Media Today](https://www.socialmediatoday.com/news/instagram-clarifies-advice-single-word-ctas-longer-reels/718151/)).
2. **Don't fabricate.**
   - No "my friend got rejected by Google", no "90% of students...", no invented recruiter quotes.
   - No fake screenshots of real companies' emails, DMs, offer letters or apps.
   - No fake testimonials.
   - Skits are clearly POV or hypothetical. Every number has a basis on screen.
3. **Don't impersonate.** No real company logos or UI arranged to look like an official communication. No realistic AI humans presented as real people. The mascot is a cartoon.
4. **Don't use copyrighted music or footage.** No ripped songs, no gameplay split-screens (Minecraft parkour, Subway Surfers), no TV clips. Use the Audio API (trending and Sound Collection) or generated audio, and original visuals ([Instagram original content guidelines](https://creators.instagram.com/original-content-guidelines/); [rewarding original creators](https://creators.instagram.com/blog/rewarding-original-creators-on-instagram)).
5. **Don't repost the same hook or video.** 21 repeat posts underperformed their originals in 15 of 18 reel pairs. Reuse topics only with a new hook, a new frame 0 and a new voice take.
6. **Don't open with a label.** Not "STILL OPEN", "JOB DROP · NOV 9", "@careerstacked", a date, "Here are", or "Apply to these internships".
7. **Don't fade in from transparent or blur the background into gray mud.** Frame 0 is the thumbnail of the test.
8. **Don't show the same words twice** (headline plus word captions).
9. **Don't keep the dark purple gradient, grid and glow template as the house look.**
10. **Don't spend 2.5–3.5 s on an end card**, and don't end every reel with "Send this to a friend who's still looking".
11. **Don't advertise a role with a negative or irrelevant fact** ("24% below median", "It's based in Detroit").
12. **Don't let LLM text ship unchecked** (the "Global South roles?" tip). Don't state unsourced facts as facts ("early applicants get read by a human more often").
13. **Don't ship broken proofs:** 502 pages, cookie banners, letter avatars, clipped text, duplicate items.
14. **Don't A/B test micro-variables** (speed 1.0 vs 1.08, caption 78 vs 66 px, music −24 vs −30 dB) while the skip rate is 84%. Don't impute missing data as 90.
15. **Don't post carousels** to an account that gives them 1–3 reach.
16. **Don't remove the AI disclosure.** It doesn't reduce distribution, and undisclosed realistic AI content now loses recommendation eligibility ([TechCrunch](https://techcrunch.com/2026/12/02/instagram-cracks-down-on-undisclosed-realistic-ai-generated-content/)).
17. **Don't stuff hashtags.** Instagram caps posts at 5, and the account's 3 are fine ([BetaNews](https://betanews.com/2025/12/19/instagram-puts-a-limit-on-hashtag-usage/)).
18. **Don't use follow/unfollow, engagement pods, or automated comments on other accounts.** These are account-risk behaviors that no creative change can offset.
19. **Don't mock specific real people** (recruiters, students, creators). Punch at situations, not individuals.
20. **Don't chase volume to compensate for weak creative.** 137 posts and zero breakouts show volume is not the bottleneck.

---

## 6. How to know it's working (measurement)

**Per reel**
- skip rate (primary)
- average watch
- sends + saves per 100 reach
- poll vote count and comment-prompt responses
- `media_audio_type`, to confirm music attached

**Per format, after 10 posts:** kill if median skip is above 85%; scale if it is under 70% or sends + saves per 100 reach is at least 1.5.

**Account gates:** see section 2.10. Day 14: median skip ≤ 75%. Day 30: ≤ 70%, at least 5 s average watch, one reel per week at 1,000+ reach. Day 90: one reel per month at 50k+ views.

**Weekly review:** the five best and five worst first frames side by side, ranked by skip rate. Most learning comes from comparing frame 0s.

---

## 7. Sources

**Instagram and Meta platform documentation**
- Caption add-ons: https://developers.facebook.com/documentation/instagram-platform/content-publishing/caption-add-ons
- Poll attachment: https://developers.facebook.com/documentation/instagram-platform/instagram-graph-api/reference/ig-media/poll_attachment
- Prompt response: https://developers.facebook.com/documentation/instagram-platform/instagram-graph-api/reference/ig-media/prompt_response
- Audio API: https://developers.facebook.com/docs/instagram-platform/content-publishing/audio-api (also https://developers.facebook.com/documentation/instagram-platform/content-publishing/audio-api.md)
- IG User Media (specs, `cover_url`, `trial_params`, `is_ai_generated`): https://developers.facebook.com/documentation/instagram-platform/instagram-graph-api/reference/ig-user/media
- Platform changelog (Audio API, `is_ai_generated`, `media_url` copyright omission): https://developers.facebook.com/documentation/instagram-platform/changelog
- Instagram API updates, Dec 2025: https://developers.facebook.com/blog/post/2025/12/03/instragram-api-updates/
- Media insights (skip rate definition): https://developers.facebook.com/docs/instagram-platform/reference/instagram-media/insights
- Trial reels announcement: https://about.fb.com/news/2024/12/trial-reels-try-content-non-followers-first/
- Trial reels (creators blog): https://creators.instagram.com/blog/instagram-trial-reels
- Original content guidelines: https://creators.instagram.com/original-content-guidelines/
- Rewarding original creators: https://creators.instagram.com/blog/rewarding-original-creators-on-instagram

**Ranking signals, engagement guidance and research coverage**
- Mosseri's ranking signals: https://www.socialmediatoday.com/news/instagram-shares-algorithm-2025/738034/
- Why sends matter: https://www.searchenginejournal.com/instagram-algorithm-shift-why-sends-matter-more-than-ever/521389/
- Skip rate and retention insights: https://www.socialmediatoday.com/news/instagram-adds-retention-insights-reels/758464/
- Single-word CTA clarification: https://www.socialmediatoday.com/news/instagram-clarifies-advice-single-word-ctas-longer-reels/718151/
- Meta/Toluna Reels tips: https://www.socialmediatoday.com/news/meta-shares-reels-tips-for-marketers/806808/
- Emplifi Reels data: https://emplifi.io/resources/facebook-reels-data/
- Coverage of Emplifi's findings: https://www.socialmediatoday.com/news/human-speech-and-presence-help-drive-reels-engagement/815381

**AI content, authenticity and platform rules**
- Mosseri year-end memo: https://www.socialmediatoday.com/news/instagram-chief-outlines-the-challenges-of-ai-content/808674/
- Analysis of the memo: https://om.co/2026/01/01/what-is-instagrams-adam-mosseri-really-saying-in-his-year-end-memo/
- Undisclosed realistic AI content, Dec 2026: https://techcrunch.com/2026/12/02/instagram-cracks-down-on-undisclosed-realistic-ai-generated-content/
- Undisclosed AI profiles, Aug 2026: https://techcrunch.com/2026/08/31/instagram-puts-new-limits-on-undisclosed-ai-profiles/
- Hashtag cap: https://betanews.com/2025/12/19/instagram-puts-a-limit-on-hashtag-usage/
- Trial reels eligibility (secondary): https://buffer.com/resources/instagram-trial-reels/

**Voice engines**
- Kokoro voices: https://huggingface.co/hexgrad/Kokoro-82M/blob/main/VOICES.md
- Chatterbox Turbo: https://huggingface.co/ResembleAI/chatterbox-turbo
- Gemini speech generation: https://ai.google.dev/gemini-api/docs/speech-generation
- Gemini rate limits: https://ai.google.dev/gemini-api/docs/rate-limits
- Cloud Gemini-TTS: https://cloud.google.com/text-to-speech/docs/gemini-tts
- Forum reports on TTS quotas (unofficial): https://discuss.ai.google.dev/t/what-are-the-rpd-rpm-and-tpm-limits-for-gemini-3-1-flash-tts-preview-per-tier/141793 and https://discuss.ai.google.dev/t/gemini-lies-about-free-tier-quota-limits-sudden-resource-exhausted-blockers-on-tts-models/177531

**Internal evidence**
- `scratch/state/prod.db` (published_posts, post_insights, scripts, trend_posts)
- `docs/research/frames/`
- `docs/research/voice/prod.json`, `joined.json`, `voices.json`
- `scratch/previews/`
- Code under `/home/user/content-machine/app/` (read-only)
