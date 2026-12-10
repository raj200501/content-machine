# @careerstacked: growth thesis

**Status.** Final, 2026-12-10. Supersedes draft v1 (2026-12-09). Head of Growth, for the owner, the strategy panel and the build agents.

**Built on:**
- the research reports in `docs/research/`;
- draft v1 (`GROWTH_THESIS_DRAFT.md`);
- the skeptic and policy/feasibility critiques;
- my read-only checks on Dec 10: the state DB snapshot, `source_definitions.json`, the `wip/*` branch tips, and the working branch `claude/laughing-ride-uie56u` (59f592c, 41 commits ahead of `main`, with the mascot and learning-v2 merged).

The growth model is `docs/research/growth_model.py`.

**Labels:**
- [Fact]: our data, our code, or a primary source.
- [Evidence]: an outside study or a comparable account.
- [Judgment]: my call, to be tested.

**What the API lets us do today:**
- **Token:** long-lived, with instagram_basic, instagram_content_publish, instagram_manage_comments, instagram_manage_insights, pages_read_engagement, pages_show_list and business_management. Data access expires on **2027-02-05**. After that, it lasts about 90 days from each owner login.
- **Can:**
  - post reels with one caption add-on: a native poll (extendable with `is_poll_duration_extended`) or a comment prompt;
  - add Instagram music through the Audio API;
  - set the AI label, `thumb_offset` and collaborators;
  - read polls, prompts, comments and retention;
  - reply publicly and hide comments.

  `cover_url` and trial reels work only on the tunnel URL path.
- **Cannot:**
  - send DMs. There is no messaging scope, the owner has DMs off, and Standard Access reaches only app-role users;
  - like or pin comments;
  - edit a published post.

## 0. The thesis on one page

**Why it isn't growing.** Instagram tests each reel on about 100 non-followers, and widens the audience only if they respond. Ours never widen [Fact]:
- 70% of 131 reels landed at 75–125 reach. The best ever reached 173.
- Viewers leave at once: median skip rate 82%, average watch 2.5 s on 23 s reels.
- Those who stay get nothing to vote on, send or follow for: 0 comments on 137 posts, sends at 0.41% of reach, 0.6 follows per 1k reach.
- Every ask comes at about 20 s, after about 90% of viewers have left.

Two problems inside the system made it worse. The learning loop was blind and ranked formats backwards. And December's generated items and repeats lost about half their reach.

Underneath it all: a templated, faceless, synthetic-voiced account, in a niche where people follow people and recurring characters [Evidence].

**Verdict.**
- **Status quo:** about 80 followers by December 2027.
- **With this plan** [Judgment]: 1k or more about 40%; 10k or more about 10%; 100k about 1% (0.5–2%).
- **Likeliest outcome:** a partial fix, at about 300–600 followers.

So: plan for 1–3k followers and a small newsletter-and-affiliate business. Build for 10k. Keep one funded long shot at 100k.

**The three bets.**
1. **The intern is the account.** One fictional cartoon host, with one voice and one look, running a numbered daily show ("DAY 12"). Every reel is a segment that carries something real:
   - posted pay (Higher or Lower);
   - real lines from job postings (Receipts);
   - verified hacks;
   - code that was actually run;
   - or a short POV bit.

   The bio says: "The intern is fictional. The jobs and pay are real."
2. **The data moat.** Grow the job tracker from 55 boards (6 items each) to 500 or more. Every number is real, sourced, and re-checked on the day the reel is rendered. Today the tracker first sees about 2 CS-relevant paid internships every 14 days. The show needs about 30 a week.
3. **Judge on escapes, and learn ten times faster.** A reel "escapes" when its 72 h reach is at least max(300, 3× the trailing 30-day median). None has yet. The owner has to re-authorize before Feb 5; turn that into a 60-minute unlock session whose first new unlock is YouTube Shorts. Small channels there get about 10× the views per post.

**Foundation first (Wave 0):**
- never publish a voiced reel without the AI label (today the fallback can drop it);
- model-written comment replies off, and no third-party text sent to the free Gemini tier;
- third-party captions removed from the public `state` branch;
- a run deadline, and a duplicate check before every publish;
- no runner held around the clock;
- a hold mode for when the token expires.

**What has to be true:**
- **By Jan 31:** at least 2 escapes in 14 days, and sends at 0.6% of reach or more on the best segment.
- **By Mar 31:** at least 10% of March reels escape, at least 2 reels top 5k in Q1, and follows reach 1.0 per 1k reach or more.

If not, switch to plan B (§10.4), which needs nothing from the owner.

**Owner asks:**
- **Once, in late January:** a prepared session of about 60 minutes. Re-auth with every scope, YouTube consent, profile and pins; optionally DMs and outreach.
- **About quarterly:** a 10-minute re-auth.
- **Monthly:** a 15-minute review.

### What changed from draft v1

| Draft v1 | Final | Why |
|---|---|---|
| Pay Check flagship with decoy numbers | Higher or Lower, ≤4 a week; every number a real posting | No evidence for a faceless pay game; supply is ~2 per 14 days; decoys put fake pay next to real companies |
| 12 formats, 3 worlds, 3 voices | 1 host, 1 world, 1 voice, 5 segments | Recognition is the only signal a faceless account can build |
| Odds of 70% / 25% / 2% | 40% / 10% / ~1% | The draft skipped the likeliest middle case |
| Gates and kills based on median skip | Gates on escapes; skip is a diagnostic | All our viewers are cold, and the payoff is in the tail |
| Cap at 3 a day | Every reel that passes the gates, up to 5 a day; never fill a slot | The "weak reels teach the system" penalty is a weak inference |
| Lead magnets 4.3×, series 6× | Removed as evidence | The 4.3× counted comments; the series figure was n=4 |
| 20% holdouts | One 50/50 add-on test | At ~100 reach, holdouts detect nothing |
| Direct upload; designed cover | URL path first, resumable as fallback with `share_to_feed`; `thumb_offset` cover | Resumable uploads drop covers and trial reels |
| Bed removed under Instagram music | Both mixes rendered; bed used if the music attach fails | A failed attach left reels near-silent |
| LLM-written replies; "comment a company" on 1 in 3 posts | Template replies from verified data; promises only with a 60-day reply window | Meta Platform Terms and Gemini free-tier terms; videos outlive a 7-day reply window |
| YouTube "when convenient" | First unlock in the owner session | The highest-odds lever that needs the owner |
| Keep-alive commits; self-relaying clock | Neither | GitHub's Actions terms |

## 1. Why the account is not growing

### 1.1 Root causes, ranked by reach lost

| # | Cause | Evidence [Fact unless marked] |
|---|---|---|
| 1 | The first 1.5 s loses the test pool | Median skip 82% (n=16, 62–93%), vs 65.5% for 1–5K business accounts [Evidence: Socialinsider, 9.77M reels]. Frame 0 opens on labels. Spoken hooks take 2.4–3.9 s. Each extra script word costs 0.49 reach (t = −2.4) |
| 2 | No reason to send, vote, comment or follow | Sends 0.41% and saves 0.57% of reach; 0 comments. 128 of 131 voice-overs end "Send this to…" at ~20 s, when ~10% of viewers remain. Mosseri: sends per reach weigh most for non-followers |
| 3 | A generic, faceless, AI look and sound | One template across 131 reels. One voice (Kokoro af_heart) at 178–212 wpm, pitch spread 7.1–8.2 semitones, loudness range 1.3–1.9 LU. 96 kHz audio. Faceless brands with better data still flop: median likes 8 for Levels.fyi, 20.5 for Simplify [Evidence] |
| 4 | A blind, inverted learning loop | One carousel error switched the collector to core metrics only: 130 of 136 rows lack retention data, and missing skip was imputed at 90%. So carousels ranked first, and chat (−14 reach, p=0.013) ranked above hacks (+22, p=0.005), which came third |
| 5 | December's quality debt | From Dec 3, mean reach fell from 96.9 to 55.1: generated items averaged 49.3, repeats 44.8, fresh hand-written reels 88.7. Every generated item was graded 8.0 |
| 6 | Effort where it can't pay | Carousels reached 0–3 |
| 7 | No path to a follow | No series, no reason to come back, no profile pitch, no pins |
| 8 | Fragile ops, partly non-compliant | Tunnel 429s (Dec 8: 1 of 5 slots posted). Data access ends Feb 5. The last-resort retry can drop the AI label (`_open_container`, `wip/publishing-v2:app/publishing/instagram_meta.py`), and since Dec 2, 2026 unlabeled realistic AI can't be recommended to non-followers. 394 third-party captions sit on the public `state` branch. A runner is held around the clock |

**Ruled out** [Fact]:
- posting time (p=0.92);
- category (p=0.81);
- hashtags;
- the AI label itself;
- volume alone;
- a hard penalty: fresh hand-written reels got about 89 reach in December, against about 98 in November.

Fresh reels did lose 1.1 reach a day (t = −3.2). The cause may be our skip history or template fatigue [inference].

**Headwinds** [Evidence]: Reels reach is down 35% year on year (Metricool), and December and January are exam and holiday months.

### 1.2 What works, and how thin the evidence is

- **Hacks:** +21.9 reach (p=0.005), with 7.5 shares and 12.6 saves per 1k [Fact]. Real but small: about 109 reach, and none escaped.
- **Recognizable situations:** the two lowest-skip reels (62% and 66%) opened on "When you don't know the answer in an interview" [Fact, n=2].
- **Hand-written beats generated:** 9 of the top 10 reels by engagement were hand-written. In December they reached 89, against 49 for generated items [Fact].
- **Niche radar** (311 posts from 10 accounts) [Evidence, correlational]:
  - curiosity questions 1.8×;
  - numbered lists 0.48×;
  - news 0.6×;
  - salary ~0.9–1.4×.
- **Not evidence:**
  - lead magnets: the 4.3× counted likes plus 3× comments, was mixed on likes alone, and every case was face-led;
  - series framing: n=4.

## 2. Can a fully automated faceless account reach 100k in 12 months?

**Possible, at about 1 in 100.**

**The arithmetic.**
- 100k in 12 months means about 274 net follows a day, or about 109k gross after churn.
- Followers ≈ reach × f, where f is follows per 1k reach.
- At today's f of 0.6, that takes 182M reach: 166k per reel at 3 a day, about 1,860× today's 89.
- Even at f of 1.5, good for a faceless account, it takes 73M, about 750× today.

Known f values [Evidence, low]: ours is 0.6; a Buffer trial reel got 0.86; @pov_husband, a real person, gets about 1.7.

Reach is heavy-tailed. In the breakout simulation, the 3% of reels above 100k deliver about 75% of all reach. So the plan makes many well-made attempts, and judges them on the tail.

| Scenario (tier model, res_money §3; ramp over months 1–6) | Key inputs | Followers, Dec 2027 | Weight [Judgment] |
|---|---|---|---|
| Status quo | 80 reach; f 0.6 | ~80 | 20% |
| Partial fix | Test pool 100 → 200; reels at 1k+ 0.5% → 4%; f 0.6 → 1.0 | ~300 | 37% (with the next row) |
| Partial, plus one segment that travels | Pool → 250; 1k+ at 6%; a rare 100k reel; f → 1.2 | ~590 | (included above) |
| Base | Pool 150 → 400; 1k+ 3% → 15%; f 0.8 → 1.2 | ~1,500 | 28% |
| Good | Pool 200 → 600; 1k+ 8% → 30%; f 1.2 → 2.2 | ~12,400 | 10% |
| Breakout | Pool 300 → 900; 1k+ 15% → 40%; f 1.5 → 3.0 | ~32–65k | 4% |
| 100k path | Breakout reach; f 2 → 5 | ~108,000 | 1% |

**Base rates** [Evidence]:
- Virev's median 1K–10K account grew 0.19% per 30 days. The 100k path needs 40–140% a month, five months running.
- No faceless CS-career Instagram page went from 0 to 100k in 2024–2026.
- The fast growers had at least one of: a face, a DM lead magnet, breaking-news speed in a mass market, or an existing audience.

**Result:** 1k or more about 40%; 10k or more about 10%; 100k about 1% (0.5–2%).
- Two months of data after the fixes will move these weights more than any benchmark.
- A DM funnel adds at most about 0.2 points.
- YouTube adds a second audience, not Instagram followers.

**What to tell the owner.** For a fully automated faceless account, 100k in 12 months is about a 1-in-100 outcome. By June it would need:
- about 58% of reels above 1k reach;
- several 100k reels a month;
- 3–5 follows per 1k reach.

No faceless account in this niche has shown that. Plan for 1–3k followers and a small business, and build for 10k. The system stays able to compound a breakout if one comes.

## 3. The three bets

### 3.1 The intern is the account

**What it is.** The intern is already merged in `app/media/mascot.py`: a flat vector sticker in a violet #6C54FA hoodie with an intern badge, 9 expressions, lip sync, blinks and props. It replaces the 12-format slate. The account becomes one voice, one world and one numbered daily show, and every reel is a segment of that day's episode.
- **Seasons:** Season 1 runs to the intern's signing day (May 1, 2027, configurable). Season 2 opens with the Summer 2028 hiring wave, in July–August.
- **Persona:** a student on the same hunt, who has read every posting. Deadpan, never hype.

**Rules.**
- The bio says the intern is fictional.
- Fiction never involves a real company, person or school.
- Real data never gets a fictional outcome. "Waymo rejected the intern" is banned.
- Fiction carries no numbers. Every number is real and sourced.
- The intern never claims a real experience as fact.

**Why.** It answers "who do I follow?":
- Growth in this niche belongs to people and recurring characters: Computer Guy (800K+ in H1 2026 on one bit), Duolingo's owl. Faceless brands with better data flop [Evidence].
- Humor is the niche's biggest engine for reach and sends (Corporate Millennial Anxiety: ~123K average views per reel), and we have none.
- Voice-free cartoon segments need no AI label.

**Caveat.** The evidence comes from human performers and big brands. Nothing shows that a CPU-drawn character with a synthetic voice can do it. Hence the control arm and the kill rule (§4.6, §10.4).

### 3.2 The data moat

**Today** [Fact]:
- The tracker reads 55 boards (42 Greenhouse, 10 Ashby, 3 Lever), at 6 items each, and none of them is a big-tech or quant board.
- The state DB holds 154 job-board rows. 37 have pay, and about 16 of those are CS-relevant internships.
- In the 14 days to Dec 9, it first saw only 2–3 CS-relevant paid internships.
- Pay parsing is loose:
  - the unit falls back to guessing from the number's size;
  - the first range wins, even when Greenhouse lists ranges by location;
  - "posted" falls back to `updated_at`, which is an edit time.

**Build:**
- 500 or more boards, with a CS-role filter in place of the 6-item cap.
- Board discovery from apply URLs found in public lists. The lists are pointers only; the data comes from the official public job-board APIs, and nothing is copied.
- Explicit pay units, a location label on each range, and the real first-published date.
- A re-check on the day each reel is rendered.

**Target:** 30 or more CS-relevant paid postings first seen each week. Every data segment depends on this. Templated competitors don't have it, and it is our honesty guarantee.

### 3.3 Judge on escapes, and learn ten times faster

**The metric.** A reel escapes when its 72 h reach is at least max(300, 3× the trailing 30-day median). Today that threshold is 300, and 0 of 136 reels have made it [Fact].

**Scoring.** Segments are ranked on escape rate (a Beta posterior), with S (§9.2) as the tie-breaker. One escape in 10 reels beats 70% skip and no escapes.

**A faster test bed.** YouTube Shorts:
- Below 5K followers, Shorts average 15,160 views per post, against 625 for Reels [Evidence].
- Replays inflate Shorts views, but even so that is about 10× the signal.

YouTube is the first new unlock in the owner session (§11).

### 3.4 Stop, bench, freeze

- **Cut:**
  - Pay Check with decoys;
  - Quiz Cards, Data Says, Podium, Open Roles Drop and Explain It;
  - carousels and Notes;
  - the generic "Send this to" close, and end cards;
  - rotating worlds;
  - decorative interrupts as defaults.
- **Bench** (built, not scheduled):
  - hot takes (55);
  - interview A/B/C (53);
  - spot the weak resume line (55).
- **Dormant** (each switches on by itself when its permission or key appears):
  - the DM funnel;
  - comment likes;
  - Kit;
  - affiliate slots;
  - the media kit;
  - the Facebook publisher.

## 4. The show

### 4.1 House rules for every segment

- **Numbers:** only from a stored posting, or from a named source with edition and scope. Every number gets a source line ("Waymo posting, Greenhouse, as of Jan 12").
- **Pay:**
  - always the full posted range and its location;
  - "top of posted range", never "up to";
  - never a converted reveal. A conversion appears only as a labeled "if": "if 40 h a week for 12 weeks: ~$28.8k".
- **Dates:**
  - "first seen by our tracker", unless the posting's own date says otherwise;
  - "still open as of {date}" only after a re-check on render day.
- **Labels:** synthetic speech always carries the AI label.
- **Craft:**
  - the frame-0 rules (§6.2);
  - a spoken hook of at most 9 syllables, said in 1.6 s or less;
  - one add-on, and at most one secondary CTA;
  - no emoji;
  - no screenshots of other people's posts or of real company interfaces;
  - text under 45% of the frame.

### 4.2 Launch segments

**1. Higher or Lower (posted pay).** A bet you can lose:
- predicting raises curiosity (Brod & Breitwieser);
- questions draw comments (de Vries et al.);
- surprise raises sharing (Berger & Milkman) [Evidence].

No faceless pay game has been shown to work, so this is a test [Judgment].

*Frame 0:* two drawn posting cards (company, role, city, "$45/hr"), the second one's number covered. The intern sits between them with a side-eye, under "Higher or lower?" and the DAY badge.

*Script* (10–15 s, 30 words or fewer):

| Time | Voice | Screen |
|---|---|---|
| 0–1.6 s | "Higher or lower than forty-five?" (9 syllables) | Anchor card at $45; second card covered |
| From 1.5 s | – | "Poll's in the comments." |
| 3–4 s | "Sixty. Higher." | Reveal, with a stamp |
| 4–8 s | "Anduril firmware. Higher or lower than sixty?" | Final round, covered; the poll asks the same question |
| ~8 s | "Lock it in.", then a 300–500 ms beat | – |
| 9–12 s | "Forty-two to fifty. Lower." | Full posted range, location, source line |
| Last 2–3 s | One rotated CTA | The last frame matches frame 0, so the reel loops |

*Mechanic:* a native 2-option poll on the final round, with `is_poll_duration_extended=true`. The caption opens with the poll's question, and the seeded first comment carries only the source lines. Sunday variant: a "Who's next?" poll with no reply promise.

*Data rules:*
- real postings only, re-checked on render day;
- both sides in the same posted unit;
- ranges that don't overlap, at least 10% apart, with no ties;
- the full range and location shown;
- no chain repeated within 90 days;
- a posting at most once a week, and not a poll answer again within 30 days;
- company names set in our own type, with no logos.

*Supply:* the Dec 9 snapshot holds 328 valid chains [Fact]. The target is 4 a week, as supply allows.

*Example*, from postings in our tracker:
1. Robinhood enterprise security intern, Menlo Park: $45/hr.
2. Coinbase software engineer intern, San Francisco: $60/hr (higher).
3. Anduril firmware engineer intern, Costa Mesa: $42–50/hr (lower).

**2. Receipts (real posting lines).** The only humor supply that is automatable, true and specific [Judgment].

*Frame 0:* a drawn posting card with one exact line highlighted (20 words or fewer), and the intern deadpan.

*Script* (8–12 s): the quote, one deadpan line, what's normal, then the prompt "Worst one you've seen?".

*Detection*, over posting text from the public APIs:
- years-of-experience requirements in new-grad, entry-level or intern titles;
- a range whose top is 1.8× its bottom or more (Anduril business operations engineer intern: $24–45/hr);
- "unpaid" in an engineering internship;
- requirements that contradict each other.

It excludes PhD requirements in research roles, and anything ambiguous.

*Rules:*
- quote exactly, and re-check on render day;
- the joke is the pattern, and the employer is named only in the source comment;
- never mock a person;
- at most 2 a week.

**3. POV (the intern's day).**
- *Format:* 6–9 s, "POV:", voice-free with Instagram music by default. The voiced arm is capped at 15 words.
- *Shape:* an expression change on every beat, then a payoff card, then one specific send line.
- *Mechanic:* a poll ("Passed / Pain / Didn't start") or a prompt ("Worst OA question you got?").
- *Supply:* `pov_memes.json` (50 edited skits), plus twice-weekly batches written against this week's real context (§9.5).
- *Linter:* bans the niche's worn-out material ("circle back", "refreshing at 2 am").

**4. The intern found a hack.** Our only measured winner, though it never escaped.
- *Frame 0:* a generic search-bar or URL mock-up with the one token to change highlighted, and the intern pointing: "Change this one number."
- *Script* (15–20 s): the edit, what it does, a second tip after 11 s, then a save line.
- *Prompt:* "What should the intern search next?"
- *Supply:*
  - 9 hacks that already worked;
  - `hacks_v2.json`: 11 verified, uncommitted on `wip/content`;
  - `playbooks.json`: 40.
- *Rules:*
  - a URL check on render day;
  - no repeat within 90 days;
  - at most verified supply ÷ 13 weeks per week.

**5. Intern vs the OA.**
- *Format* (10–15 s): 4–6 lines of Python, readable by 400 ms, and "What does this print?" with the intern sweating. Then the reveal.
- *Mechanic:* a poll with the real output and the common wrong answers. About 6 h later, the explanation goes up as a reply under our own source comment.
- *Supply:* `code_puzzles.json` (58). Every output comes from running the snippet in CI.
- *Expectation:* comments and saves, probably not growth [Evidence].
- *Schedule:* 4 a week for 3 weeks, then 2 unless it escapes.

### 4.3 Bench and later segments

- **Bench:** from week 3, one bench segment at a time gets 2 slots a week, and is judged like a launch segment.
- **Just Opened:** built in Wave 6. It runs July–September, or when a priority posting is first seen within 24 h of its own date. Otherwise the line is "first seen by our tracker today".
- **Still Open:** monthly, as scoped and credited aggregates ("83% of the 2,172 Summer 2027 SWE internships on Simplify's list are closed"), each marked "as of {date}".
- **Offer Dilemma:** later, and only with reported figures that carry a source and a 6-month expiry.

### 4.4 Slot plan, Jan 4 – Feb 14

| Segment | Per week | Notes |
|---|---|---|
| Higher or Lower | ≤4 | 1 in 3 rendered without the intern (control) |
| POV | 5 | Voice-free by default |
| The intern found a hack | 4 | 1 in 3 without the intern |
| Intern vs the OA | 4, then 2 | 1 in 3 without the intern |
| Receipts | ≤2 | Supply-limited; an empty slot goes to POV, or is skipped |
| Bench trial | 2, from week 3 | One bench segment at a time |

- **Volume:** 21 slots a week at 3 a day. Go to 4–5 a day only with at least 7 days of gate-passing reels in the buffer. Never fill a slot.
- **Launch floor:** each launch segment gets at least 10 posts in its first 21 days.
- **Dates:** segments soft-launch from Dec 21. Day 1 is Monday, Jan 4, 2027.

### 4.5 Season and calendar

| When | Moment | Lean on |
|---|---|---|
| Dec | Finals; offer deadlines; summer roles 80%+ closed | Frame-0 and voice tests; a "Recruiting Season Recap" POV |
| Jan–Mar | Spring term; NY Fed by-major update; H-1B lottery | Higher or Lower, hacks, POV, Receipts |
| Apr – May 1 | Graduation; the Season 1 finale on signing day | POV arc, Higher or Lower |
| Jul–Sep | Next summer's roles open; Season 2 | Just Opened; Higher or Lower at full supply |
| Sep–Nov | Career fairs, OAs, interviews | The OA, OA POV, Receipts |

### 4.6 Kill and scale, on escapes

- **Scale:** the first segment with 3 or more escapes in its first 15 posts gets half the slots.
- **Rework or retire:**
  - 0 escapes after 15 posts, with S in the bottom third, earns one rework: a new frame 0 and a new hook family;
  - 0 escapes in the next 10 posts retires the segment.

  Never kill a segment on median skip alone.
- **The intern:** after about 60 intern reels (around Feb 7), compare the intern arm with the control on escapes, or on S if neither arm escaped. If the intern isn't better, drop the character and go to plan B (§10.4).

## 5. Engagement: bait with a payoff

### 5.1 The principle

The rules [Fact]:
- Instagram limits "clickbait, engagement bait", including asks to "comment a specific word, number, or emoji".
- Meta's spam standard bans engagement gating and high-frequency automated engagement.
- Facebook demotes bait that is spoken.
- Mosseri (Apr 2026) says such hacks "sometimes work, usually don't, and when we find them, we usually shut them down".

So every ask:
- can be answered in good faith;
- pays off inside the same post;
- is written on screen or in the add-on, never spoken as an instruction.

The strongest safe form of "serious engagement bait" gives people something to get right, top, settle or pass on.

| Mechanic | Where | Example |
|---|---|---|
| A bet you can lose | Higher or Lower; the OA (native poll) | "Higher or lower than sixty?" … "Lock it in." |
| A line to top | Receipts (comment prompt) | "Worst one you've seen?" |
| One specific friend | Any segment, one line at most | "Send this to whoever's still on question 1." |
| Choose what's next | Sunday poll; the hack prompt | "What should the intern search next?" |
| Prove you know | The OA | "What does this print?" The explanation follows later as a reply |
| A fulfilled request (later) | Promise posts only (§5.3) | "Pick one of these 5. We reply with its posted intern range." |
| Keyword → DM (dormant) | Caption or prompt, after DM_VERIFIED (§5.4) | "Comment VISA for the list." |

**Never:**
- **Bait:**
  - token asks ("comment YES", "type 1", emoji);
  - spoken asks to comment, follow or DM;
  - value gated behind a follow, comment or DM;
  - giveaways;
  - a reply or DM we can't deliver;
  - rage bait about layoffs, visas or any group.
- **Fakery:**
  - fake stats or stories presented as real;
  - numbers or real names in fiction;
  - impersonation;
  - reposting others' videos, or screenshots of others' posts or company interfaces.
- **Automation:**
  - model-written replies to strangers' comments;
  - near-identical reposts or re-trials.

### 5.2 Surfaces and wording

- **Voice:** asks the question itself. Never a token word, never "comment".
- **Caption:** on add-on posts, Instagram shows the caption as the add-on's question. So the caption opens with the question, then the search phrase (open question, §14), then 3–5 hashtags.
- **Add-on:**
  - one per post; a second fails with error 2207107;
  - polls run with `is_poll_duration_extended=true`;
  - it stands in for a pinned comment, which has no API.
- **Seeded first comment:** source lines only ("Source: Waymo posting on Greenhouse, pay as posted, seen Jan 12"). Never the answer.
- **Rotated lines** (never the same line on two posts in a row):
  - asks: "Poll's in the comments." / "Lock it in.";
  - prompts: "Worst one you've seen?" / "Worst OA question you got?";
  - poll options of 25 characters or fewer: "Higher / Lower"; "Under $45 / $45–55 / $55–65 / $65+";
  - send lines, on data segments only: "Send this to your OA group chat.";
  - save line: "Save this before your next OA.";
  - series line, only once the next episode is rendered: "Day 13 tomorrow.";
  - link line: "Every posting is on the list in bio." Mosseri says this doesn't affect reach.

### 5.3 The reply engine and reply promises

**The engine** (`wip/comments:app/publishing/comments.py`), safe version:
- **Model replies off.** `COMMENT_LLM_REPLIES=false` by default (B2), so no comment or reel text goes to a third-party model. Replies are templates, filled only with our own verified data: posting records, company lookups and puzzle answer keys. The pool holds at least 40 hand-written lines per intent. A model may write replies later, but only on the runner itself, or on a paid tier under a processing agreement.
- **What it answers:**
  - questions about a posting, with the source line;
  - company lookups, on promise posts;
  - the puzzle explanation, about 6 h after posting, under our own comment;
  - about 1 in 3 praise comments, with no repeat within 7 days.
- **What it never answers** (M4): emoji-only, generic or hostile comments, or anything about a person. Today the code answers these from 3–4 hashed templates.
- **Limits:**
  - at most 8 replies a run and 40 a day;
  - 2–8 s of jitter;
  - no identical text within 7 days;
  - no links;
  - auto-hide off.
- **Windows:**
  - normal posts: up to 7 days old, comments up to 3 days old;
  - promise posts: 60 days, found with one `GET /{ig-user-id}/media?fields=comments_count` diff, and answered first when a cap is hit.
- **Cadence:** about 3–8 runs a day. For faster replies, an optional `scripts/needs_work.py` rule runs every 60–90 minutes while a post is under 48 h old.
- **Already true:**
  - no comment text or usernames are stored;
  - intent is recorded before each POST;
  - POSTs are never retried.
- **Expectation:** Buffer's reply lift is correlational, and we have 0 comments, so the plan counts on nothing from replies.

**Reply promises.** A promise in a video has to stay true for as long as the video is up (B3).
- Promises go only on promise posts.
- The ask is a fixed list ("Pick one of these 5") until the tracker covers what students ask about. Otherwise a reply like "No posted pay for Google" reads as a broken bot.
- The wording stays true under load: "We reply to as many as we can".
- No promise CTA while the token has under 14 days left, or while the engine's 7-day success rate is under 90%.
- Promises are never spoken.
- "You voted" results reels run only at 100 or more `total_votes`, read from `poll_attachment`. Never estimated.

### 5.4 The DM funnel, built dormant

**Why dormant.** There is no messaging scope and DMs are off. Standard Access also reaches only people with a role on the app. The funnel is worth at most about 0.2 points of 100k odds.

**States:**
1. DM_OFF: today.
2. DM_CANDIDATE: the scope is granted and DMs are on.
3. DM_VERIFIED: a private reply has reached a real commenter with no app role.

Three failed private replies send it back to DM_CANDIDATE.

**Once live:**
- DM wording goes only in captions and replies, never in a video.
- Every keyword request also gets a public answer.
- The linter's flag on keyword asks (`wip/content:app/writing/content_lint.py:412`) lifts only for posts made under DM_VERIFIED.

### 5.5 Measuring the mechanics

- **Outcomes:** escapes and S (§9.2). Votes, comments, sends and saves are diagnostics.
- **Feature health:** read back `caption_add_on_attachment_status` and `config_issue` on every post. Pause a feature after 3 verified misses, and retry it weekly.
- **One test:** add-on vs none on Higher or Lower, 50/50 within the day, Jan 25 – Feb 7. Keep the add-on unless the arm without it wins on escapes (or on S, if neither arm escapes).

## 6. Production (CPU only, inside the run budget)

### 6.1 One world: the desk

**Colors:**
- paper #F6F1E7 and ink #111111;
- the intern's violet #6C54FA, the only accent;
- yellow #FFE14D, only on numbers;
- red #E5383B, only on strikes and "lower".

**Fonts** (the OFL kit on visual-v2):
- Anton for tension lines and numbers;
- Inter for context and source lines;
- Newsreader for quoted posting lines.

**Desk elements:**
- the DAY badge, top left;
- posting cards drawn from data, with names in our type and no logos;
- generic search-bar and code-editor mock-ups.

The planner pins "paper". `app/media/worlds.py` keeps classic, alert and phone only as a test fallback.

### 6.2 Frame 0

**Rules:**
1. Opaque from the first frame.
2. **The intern:** at 25% of frame height or more (at least 480 px; today it is about 420 px). Face never cropped, and clear of the buttons (x > 940) and the caption band.
3. **One tension line:**
   - 2–6 words;
   - at most 2 lines of 16 characters;
   - 120–150 px, with its top at y 300–380;
   - contrast of at least 7:1.
4. **One proof object:** a posting card, a code block or a search bar.
5. **Timing:** no labels before 1.0 s except the DAY badge, and no captions while the tension line shows.
6. **One starter motion within 200 ms.** For example, the intern's expression change at 160 ms.

**The check.** `frame0_check` fails the render on any of:
- transparency;
- contrast under 7:1;
- text outside x 60–940 or y 220–1500;
- text over 45% of the frame;
- no intern, or an intern under 25% of frame height;
- a letter avatar;
- a page capture;
- no visible change by frame 6.

A failure must raise a typed `FrameCheckError` (M8). Today the issue text "… outside the safe zone" (`frame_qa.py:314`) contains "outside the", which is in `render_batch.QUALITY_FLAGS` (`render_batch.py:18`). That text would be read as a publishing-window failure and the reel rejected for good.

A failed reel gets one re-render. If that fails too, the slot is skipped, never filled.

### 6.3 Hook, timing, motion and length

**Hook:**
- at most 9 syllables, spoken within 1.6 s;
- a hard fail at 1.8 s;
- syllables are counted, not words.

**Timeline:**
- the ask is written on screen from 1.5 s;
- "Lock it in." comes before the reveal;
- the reveal lands at 8–12 s;
- something new happens after 11 s;
- the last frame matches frame 0;
- no end cards.

**Money is spoken short:** "sixty an hour". Never "up to".

**Motion:**
- new information every 1.5–2.5 s: a number typing in at 25 or more characters a second, code running, a card flipping, or the intern reacting;
- at most one decorative effect per reel. The 1.10 → 1.00 punch-in over the first 0.20 s counts as one;
- off by default: shakes, color flips, timer rings, tick and cash-register sounds, and sirens. That's the grammar faceless quiz farms share.

**Length and spoken words, by segment:**

| Segment | Length | Spoken words |
|---|---|---|
| POV | 6–9 s | 15 or fewer |
| Receipts | 8–12 s | 25 or fewer |
| Higher or Lower | 10–15 s | 30 or fewer |
| The OA | 10–15 s | 25 or fewer |
| Hacks | 15–20 s | 45 or fewer |

### 6.4 The intern, rig v2

**Today** (`app/media/mascot.py`):
- front view only;
- text-driven lip sync with no m/b/p closures;
- studio captions at y ≈ 1370 cross the intern's legs.

**Add:**
- eye direction, with blinks timed to beats;
- head tilt and turn;
- squash-and-stretch on reactions (0.92–1.08 over about 120 ms);
- three gestures: point, facepalm and shrug;
- m/b/p closures driven by aligned words;
- poses held at least 200 ms. Deliberate limited animation reads as a style; jitter reads as cheap.

**Acceptance:**
- the silhouette reads at 128 px;
- render cost rises by 20% or less;
- the mouth closes on at least 90% of m/b/p onsets, within ±60 ms;
- no caption overlaps the character.

### 6.5 Text and sound

**Text:**
- at most 3 words or 18 characters per caption card, kept off the intern;
- text under 45% of the frame;
- overflow shrinks, then rewraps, then gets an ellipsis. It never clips;
- a source line under every number: Inter, at least 34 px, contrast at least 4.5:1.

**Sound effects:** pop, stamp, whoosh and ding, about 6 dB under the voice, and at most one per beat.

**Instagram music:**
- starting levels: `audio_volume` 12–15 with `video_volume` 100 when there's a voice, and 100/40 when there isn't. How they sound is an open question (§14);
- read back `media_audio_type` after every publish.

**Two mixes, always** (H2):
- render the bed and no-bed mixes from one video stream; the second is an `ffmpeg -c:v copy` remux;
- if the container refuses the music, publish the bed mix;
- keep the bed master for cross-posts;
- `is_paid_partnership` forces the bed.

**Master:**
- AAC at 48 kHz and 128 kbps, which fixes today's 96 kHz;
- −14 LUFS and −1.5 dBTP;
- loudness range of at least 3 LU.

**Voice chain:** high-pass at 80 Hz, 3:1 compression at −18 dB, +2.5 dB at 3.5 kHz, and a de-esser.

**Video:** 1080×1920 at 30 fps, H.264 High at 8–12 Mbps.

### 6.6 Upload, gates and the AI label

**Upload** (H1):
- the tunnel URL path is primary;
- resumable upload is the fallback, with `share_to_feed=true` added;
- skip the tunnel when nothing needs a public URL;
- the cover is frame 0, set with `thumb_offset` at 200 ms or later;
- trial reels go only through the URL path.

**Asset gates:**
- no letter avatars;
- no page captures: turn off the `page_capture` import (`studio.py:2141` on visual-v2) and drop Chromium, which saves 1–2 minutes a run;
- no logos: retire the favicon fetch in `app/media/logos.py`;
- OFL fonts only.

**Linter** (`content_lint.py`, plus render-time checks). It enforces §6.3, one mechanic per reel and at most one send line. It bans:
- token asks, and asks spoken aloud;
- DM wording outside §5.4;
- "up to";
- "just opened", unless the posting's own date is within 24 h;
- "closes soon" with no deadline in the data;
- "still open" without a re-check on render day;
- unsourced numbers;
- numbers or real names in fiction;
- first-person claims of real experience outside POV (the `EXPERIENCE` regex, M5);
- POV clichés.

**Data gates:**
- explicit pay units;
- a location label on each range;
- every posting re-checked on render day, and the slot skipped if the posting is gone or has changed.

**The AI label** (B1):
- **Pinned fields.** `is_ai_generated` is pinned whenever `tts_engine != none` or realistic AI imagery is present, and the fallback never drops a pinned field. `is_paid_partnership` and `branded_content_sponsor_ids` will be pinned later too.
- **Refusals.** If Meta refuses a container that carries only required and pinned fields, don't publish. Return the job to `ready` and raise a health issue. After 3 refusals, re-render the slot voice-free.
- **Read-back.** Check `is_ai_generated` after every publish, and alert if it is false.
- **Audit.** A one-off `scripts/audit_ai_label.py` lists the live reels without a label, for the owner to fix or archive. The label can be set only when the container is created.
- **Exemption.** Voice-free cartoon reels need no label [Judgment, medium].
- **YouTube:** set `containsSyntheticMedia=true` whenever TTS is used.

## 7. Voice: delivery requirements

A separate bake-off picks the engine and the voice. This section sets only the delivery.

**Persona:** the intern, 19–22, close-mic. Dry and deadpan; tired but sharp; amused, never excited. Never an announcer or a hype voice: excited delivery is where synthetic voices break first. One host voice for the whole account.

**Pace** (syllables per second):

| Line | Rate | Delivery | Pause after |
|---|---|---|---|
| Hook | 5.5–6.5; ≤9 syllables; ≤1.6 s | Flat and certain; slight lift on the last stressed word | 100–150 ms |
| Context | 4.5–5.5 | Matter-of-fact | 140 ms |
| Before a number | – | Silence | 300–500 ms |
| Number or reveal | 3.5–4.5 | Stress on the number; falling, final | 200 ms |
| Deadpan tag | 4.0–5.0 | Lower and dry | 250–350 ms |
| Close | 5.0–6.0 | Light and quick | 300–400 ms |

**Expressiveness:**
- **Pitch range** (p10–p90) per reel of 8–13 semitones. Today's 7.1–8.2 is flat; above 13 reads as hype.
- **Sing-song check:** a reel fails if more than half its line endings share one contour, or 3 lines in a row end the same way.
- **Timing over pitch:** vary timing more than pitch.
- **Mix loudness range** of at least 3 LU. Today it's 1.3–1.9.

**Other voices:**
- **Reactions:** at most one short non-verbal reaction per reel. Use the owner's recorded lines once they exist. A synthetic reaction must pass a listening check. The default is none.
- **Second voice:** only for an off-screen recruiter or interviewer in skits. It must be clearly a different speaker (checked with speaker verification), with 60–120 ms turn gaps.
- **No third voice** until a skit segment escapes.

**Lexicon:**
- **Acronyms:** SWE "S-W-E", OA "O-A", H-1B "H-one-B", FAANG "fang".
- **Company names:** a pronunciation table for every company the tracker holds. Anduril is "AN-dur-il".
- **Years:** "twenty twenty-seven".
- **Money:** "per hour", never "slash hour"; never "up to".

**Timing and budget:**
- **Alignment:** word onsets within ±60 ms (median), so captions, reveals and mouth closures land on the word.
- **Cost:** at most 2 CPU minutes per reel, or 1 API request per reel with at least 30% quota headroom. Cache by script hash plus settings.
- **Run time:** tick p95 of 15 minutes or less.
- **429s:** read the quota detail. A per-minute limit gets a back-off and one retry; only a daily limit marks the engine exhausted. Today any 429 does (`wip/voice-v2:app/media/tts_gemini.py`, about line 345).

**Fallbacks:**
1. The bake-off winner, with the whole script in one request.
2. The local CPU engine with the same pace map, used on any of: an error, a timeout over 45 s, exhausted quota, or failed QC (empty or clipped audio, duration off by more than 25%, weak alignment on numbers or names).
3. A voice-free render with music.

Never block a post, and never mix engines within a reel. Record `tts_engine` and `voice_mode`, and alert if fallbacks pass 30% of a week's reels. A host who suddenly sounds like someone else is worse than no voice, so segments that work voice-free (POV, the OA) skip step 2.

**Voice-free reels:** the default for POV, and tested against voice everywhere else, Dec 14–27.

**Acceptance**, on 50 lines from real scripts:
- WER of 3% or less, with zero errors on money, company names and acronyms;
- predicted MOS no worse than today's;
- pace in band on at least 90% of lines, and every hook within 1.6 s;
- pitch in band on at least 90% of reels, and the sing-song check passing;
- loudness range of at least 3 LU;
- a recruiter voice that is clearly distinct;
- a commercial-use licence;
- inside the budget.

## 8. Distribution

### 8.1 Cadence and timing

**Volume.**
- Post every reel that passes the gates, up to 5 a day.
- Start at 3. Go to 4–5 only while at least 7 days of passing reels sit in the buffer.
- Never fill a slot. December's filler lost reach because it was ungraded and repeated, not because there was too much of it [Judgment].

**Code changes:**
- `app/scheduler.py`, `CLOCK_SLOTS`, the count checks in `_tick` and `scripts/needs_work.py` change together, with a parity test (M7). Today `POSTS_PER_DAY` is 5 (`automation.yml:161`).
- The clock ends after its last slot, and cron starts it again before each slot cluster (H5). No keep-alive commits.

**Timing.** Posting time had no effect (p = 0.92), so:
- spread posts over 08:00–23:00 ET in three dayparts, randomized within each;
- send the lead segment at about 18:30 ET;
- re-test at about 1k followers.

### 8.2 YouTube Shorts: switched on in the owner session

**Why** [Evidence]:
- below 5K followers, Shorts average 15,160 views per post against 625 for Reels;
- the median for channels under 1K subscribers is 1,312;
- replays inflate those numbers, but it is still about 10× the signal, on a second audience, with less reliance on one Meta token.

**What the API allows** [Fact]:
- since Nov 2, 2026, unaudited projects can upload public videos;
- uploads have their own quota of 100 a day;
- the OAuth app must be "In production", or refresh tokens expire after 7 days.

**Plan:**
- **Uploader:** `app/publishing/youtube.py`, dormant until `YT_REFRESH_TOKEN` exists.
- **Volume:** up to 3 Shorts a day. These are the day's reels, plus pilots of new segments before they take Instagram slots. Never two near-identical videos.
- **What we upload:** the bed master. The title is the tension line plus the search phrase; the description holds the source lines.
- **Flags, all set explicitly:** `privacyStatus=public`, `selfDeclaredMadeForKids=false`, `containsSyntheticMedia` when TTS is used, and `hasPaidProductPlacement` when sponsored.
- **Scopes:** `youtube.upload` and `yt-analytics.readonly`.
- **Tracking:** read views and average view percentage daily. YouTube is never pooled with Instagram escapes.

**Money:** YPP is modeled at $0.
- The July 2026 policy makes "generic, repetitive, or template-based content" ineligible, and singles out AI personas.
- From Feb 1, 2027, Shorts need 20M views in 90 days to qualify.

YouTube is for reach.

### 8.3 Collabs and trial reels

**Collabs:**
- **Why:** a collaborator reel reaches both accounts' followers, and the smaller account gains most (JDSMM 2026) [Evidence].
- **Outreach:** in the session, the owner can email 5 CS clubs offering "a weekly reel of openings and posted pay for your members", co-authored with each club.
- **Rules:**
  - `collaborators` is set only for allowlisted partners;
  - invites are accepted through `collaboration_invites` (since Dec 2025, `instagram_basic` only, 50 calls a day), only from the owner's allowlist, and never on trial reels.

**Trial reels:**
- **When:** from about 1k followers. Until then, nearly all our reach is non-follower reach anyway.
- **How:** `trial_params` with SS_PERFORMANCE, at most 1 a day, URL path only.
- **Never** a near-identical re-trial (Mosseri: "We're going to crack down on that").

### 8.4 Profile, jobs page and search

**Profile** (set by the owner in the session):
- **Name:** "Tech Internships & Pay".
- **Bio:** "The intern is fictional. The jobs and pay are real. New episode daily. Free internship list below."
- **Link:** the jobs page.
- **Three pins, re-pinned monthly:**
  - Day 1: "I'm the intern. I read every internship posting so you don't have to. I'm fictional. The pay isn't.";
  - the best Higher or Lower, by sends;
  - the best hack, by saves.

**Jobs page:**
- **Anchors:** one per episode or date, valid for at least 30 days.
- **Sections:**
  - "First seen this week";
  - "Still open, re-checked {date}", by track;
  - the Higher or Lower archive, with sources;
  - postings that say they may sponsor visas (M1). Matching is negation-aware and positive-only. The quoted sentence is shown as "posting says it may sponsor", and anything ambiguous is excluded.
- **Built dormant:** a Kit form, affiliate slots and a media kit.
- **No trackers.** Monetized pages move off GitHub Pages.

**Search:**
- the search phrase ("software engineering internship summer 2027 paid") goes right after the question in the caption, and inside the add-on question;
- 3–5 hashtags.

### 8.5 Other platforms

- **Threads:** an optional consent in the session. A daily text post of verified pay facts, with source lines.
- **TikTok:** frozen. Unaudited apps can only post privately [Fact].
- **Facebook:** frozen. Keep Instagram→Facebook reel sharing off, because Creator Fast Track excludes creators with 6 or more Facebook reels in 180 days. Revisit at 15–20k followers.

## 9. The learning loop

### 9.1 Data repair

**Status:** learning-v2 is merged into the working branch (9d0592b), but not into `main`. The 60-day backfill hasn't run.

**What learning-v2 does:**
- requests metrics by product type, with `reels_skip_rate`, `ig_reels_avg_watch_time`, shares, saves and reposts for reels, and feed metrics only for carousels;
- falls back per post, not per run, and logs raw errors;
- never overwrites a value with NULL;
- takes snapshots at 24 h, 72 h and 7 days;
- records daily `followers_count`, and reach by follow type and by product type;
- leaves carousels out of scoring.

**Still to add (#9):**
- the escape metric;
- read-backs after every publish: add-on status, `config_issue`, `media_audio_type`, `is_ai_generated`, poll totals, prompt counts, shares and saves.

### 9.2 The objective

**Primary: escapes.** A reel escapes when its 72 h reach ≥ max(300, 3 × the trailing 30-day median reel reach). Reach is read from the 72 h snapshot, or the first one taken between 72 and 96 h.

**Tie-breaker and diagnostic: S.**

S = 0.45·z(1 − skip) + 0.20·z(watch ÷ duration) + 0.25·z(sends/reach, shrunk) + 0.10·z(saves/reach)

- S is computed only for reels with at least 30 reach and real retention data. Nothing is imputed.
- Shrinkage: rate = (x + k·prior)/(reach + k), with k ≈ 100.
- z-scores are taken over the trailing 60 days.
- Comments and votes join S, taking 0.10 from the first term, once 30% of reels have any.

**North star:** follows per 1k non-follower reach.

**Learning keys:** segment, intern on/off, hook family and hook_id, starter, voice_mode, tts_engine, music source, add-on and length. Never slot or category.

### 9.3 Explore and exploit

**Thompson sampling** over segments, on escape rate:
- prior Beta(0.25, 4.75), a 5% mean worth 5 reels;
- ties broken by S;
- the old bandit is reset, since 85 of its 90 skip values were imputed.

**Floors:**
- each launch segment gets at least 10 posts in its first 21 days;
- each live segment keeps at least 1 a week;
- from week 3, one bench segment gets 2 slots a week.

**Within a segment:**
- hook families compete;
- a family is retired after 6 uses with no escapes and a skip rate at least 5 points worse;
- only one variant dimension is tested at a time, randomized within the day.

**Competitor radar:** Business Discovery view counts, keeping only topic and hook-pattern labels after tagging (H7).

### 9.4 Experiments

| Window | Test | Design | Decision |
|---|---|---|---|
| Dec 14–27 | Voice vs voice-free; new frame 0 vs old | 50/50 within the day | Voice-free wherever it isn't worse on escapes (or S); new frame 0 unless worse |
| Dec 21 – Jan 3 | Soft launch | – | Fix bugs only |
| Jan 4 – Feb 7 | Intern on vs off | 1 in 3 data reels without the intern | §4.6 |
| Jan 25 – Feb 7 | Add-on vs none (Higher or Lower) | 50/50 within the day | §5.5 |
| Feb 8 – Mar 7 | Instagram music vs rendered bed (voice-free POV) | 50/50 within the day | Keep the winner |
| Mar | Length (10 vs 14 s); hook families | Within the day | Tune |

**Power, honestly.** At about 100 reach a reel, only large effects will show, roughly 2–3 escapes against 0 over about 20 reels per arm. Otherwise S decides, but only on a clear difference. If a test is inconclusive, the policy-safer arm wins: voice-free, no decoration.

### 9.5 Content governance and the writing pipeline

**Governance:**
- **Dedupe:** over 90 days, by content hash plus 0.86 or more similarity.
- **Generated items:**
  - at most 30% of slots, until a batch reaches the segment's median S;
  - a batch below the segment's p25 is retired.
- **Grading:** a pairwise grader replaces the constant 8.0. Fix the `generated_share` prefix mismatch (`gen:` vs `fmt:<fmt>:g<id>`).
- **Stats:** each carries source, edition, scope and expiry, and the scope is shown on screen (M12).
- **No third-party text in any prompt (B2):**
  - `app/writing/library_growth.py` gets only topic tags, hook-pattern labels and our own hooks;
  - after tagging, `trend_posts` captions are cleared and usernames hashed (H7).
- **Fiction:** POV items carry a fiction flag. The `EXPERIENCE` regex runs on everything else.

**The writing pipeline:**
- **When:** twice a week, in the quiet run (02:00–06:00), within 7 minutes.
- **Candidates:** about 50 per active segment, built from bit structures that worked (our escapes first, then hand-written references).
- **Inputs:** only our tracker's facts, the recruiting calendar and this week's context. Never Instagram captions, comments or usernames.
- **Selection:** a pairwise judge, calibrated on our escapes, keeps the top 10–15 per segment.
- **Not generated:** Higher or Lower and Receipts, which are real data chosen by rules. Only the intern's line is written.

### 9.6 The Monday scorecard

An automated weekly report, built on learning-v2's:
- **Gates:** status of each gate (§10.1).
- **Escapes:** by segment, and intern vs control.
- **Distributions:** S, skip, watch, sends and saves.
- **Followers:** follows per 1k non-follower reach.
- **Reach tiers:** share of reels at 300+, 1k+, 5k+ and 10k+.
- **Frame 0:** the best and worst 5, as thumbnails.
- **Health:**
  - read-back health;
  - voice fallback share;
  - slots posted vs planned;
  - deadline hits;
  - token days left.
- **Supply:** paid CS postings first seen this week.
- **Replies and DMs:** reply-engine and DM state.
- **YouTube:** views per Short, once it is on.

## 10. Gates and decisions

### 10.1 Gates

| Gate | Date | Pass (all must hold) | If it fails |
|---|---|---|---|
| G1 | Jan 31 | ≥2 escapes in the last 14 days; sends ≥0.6% of reach on the best segment; ≥95% of slots posted; owner session done or set before Feb 5 | Amber, not a pivot: rework frame 0 and hook families; check Account Status |
| G2 | Feb 28 | ≥5% of February reels escape; at least one reel ≥1k reach; ≥30 CS-relevant paid postings first seen a week | Retire the weakest segment and give its slots to the best; read YouTube's ranking |
| G3 | Mar 31 | ≥10% of March reels escape; ≥2 reels above 5k in Q1; follows ≥1.0 per 1k reach | Plan B (§10.4) |
| G4 | Jun 30 | Followers set the path: <300 partial; 300–1,500 base; 1,500–8,000 good; >8,000 breakout | Re-forecast and re-scope |

**Standing red gate:** under 14 days of token left without a re-auth. At expiry the system holds (#7).

### 10.2 Follower checkpoints by scenario

From `model.py`; month 1 is January 2027, starting from 7 followers.

| Scenario | Mar 31 | Jun 30 | Sep 30 | Dec 31 | Reels ≥1k reach, June |
|---|---|---|---|---|---|
| Status quo | 26 | 45 | 63 | 81 | ~0% |
| Partial | 38 | 115 | 209 | 298 | 4% |
| Partial + one segment travels | 53 | 195 | 391 | 587 | 7% |
| Base | 120 | 479 | 983 | 1,491 | 17% |
| Good | 512 | 2,945 | 7,386 | 12,431 | 38% |
| Breakout | 1,959 | 15,156 | 39,639 | 64,749 | 58% |
| 100k path | 2,749 | 22,446 | 64,210 | 108,139 | 58% |

### 10.3 Decision rules

- **Segments:** scale, rework or retire them on escapes (§4.6).
- **The intern:** decide around Feb 7, on escapes vs the control.
- **Volume:** 4–5 posts a day only with a 7-day buffer.
- **Generated items:** at most 30% of slots until a batch proves itself.

### 10.4 Plan B (needs no owner) and plan B+

**Plan B:**
1. Drop the character if it lost in February. Drop the show format if G3 fails.
2. Go utility-first: hacks, Higher or Lower and puzzles, voice-free where that won, under the same honesty rules.
3. Move format discovery to YouTube.
4. Re-scope to a newsletter and affiliate business at 1–3k followers, built on the tracker and the jobs page.
5. Let volume follow the supply of reels that pass the gates.

**Plan B+** (the owner's choice, at a monthly review):
- recorded reactions or voice from the owner or a consenting friend, playing the intern;
- a host who shows their face;
- a clean-slate second account for the show [Judgment]. Fresh reels lost 1.1 reach a day; if the account is learning from our history, a new account fixes that and posting less doesn't. At 7 followers it costs almost nothing;
- Threads.

## 11. Owner asks

### 11.1 The 60-minute unlock session

**When:** the last two weeks of January, before Feb 5.

**Prepared as:** `docs/OWNER_SESSION.md`, with `scripts/check_owner_unlocks.py` confirming each step.

| Step | Time | What | Unlocks |
|---|---|---|---|
| 1 | 10 min | Meta re-auth in one consent screen: today's seven scopes, plus `instagram_manage_engagement` (comment likes, dormant) and, only if DMs are wanted, `instagram_manage_messages`. Paste the token into the secret | Everything keeps running past Feb 5 |
| 2 | 15 min | YouTube: pick the channel; set the OAuth app to "In production"; consent to `youtube.upload` and `yt-analytics.readonly`; save `YT_REFRESH_TOKEN` | Shorts upload and analytics |
| 3 | 10 min | Profile and pins (§8.4); check Account Status; fix or archive the reels the label audit lists | Profile conversion; no unlabeled reels |
| 4 | 5 min | DMs: keep them off (the default), or turn them on and start Business Verification | The DM funnel, eventually |
| 5 | 20 min, optional | Record about 15 minutes of reaction lines; email 5 CS clubs; Threads consent; a second account | Human reactions; collabs; Threads; plan B+ |

**Standing ask:** keep Instagram→Facebook reel sharing off.

### 11.2 Recurring and later

**Recurring:**
- **Re-auth:** 10 minutes, about once a quarter, within 14 days of the expiry alert. If it lapses, the system holds: no rendering or publishing, ingestion and the jobs page keep running, and one alert goes out a day.
- **Monthly review:** 15 minutes.

**Later, at milestones:**
- **About 1k followers:**
  - a Kit API key;
  - affiliate sign-ups: Aced, Educative, DesignGurus, Coursera, Jobscan and Huntr.
- **About 10k:** brand-deal replies.
- **15–20k:** Fast Track, then `pages_manage_posts`.
- **If GitHub Actions becomes a problem:** an external free trigger (cron-job.org calling `workflow_dispatch`), or an always-free VM.

## 12. Money

**What pays in this niche** [Evidence]:
- **Brand deals dominate.** Salary Transparent Street reports $1.2M in revenue: about 97% from brands, $0 from Instagram.
- **Sponsored reels:**
  - $100–500 at 10k followers;
  - $300–1,500 at 50k;
  - $500–2,500 at 100k.
- **Facebook Creator Fast Track:** $100–450 a month for 3 months at 20k–99,999 followers. It requires 20k followers on Instagram, TikTok or YouTube, plus 30k video views in 60 days, and excludes creators with 6 or more Facebook reels in 180 days.
- **Affiliates:**
  - Aced, Educative, DesignGurus: 20%;
  - Coursera: 15–45%;
  - Jobscan: 15%;
  - Huntr: 30% for 3 months.
- **YPP:** $0.

| Milestone | Switch on | Revenue a month |
|---|---|---|
| 0–1k | Jobs page; Kit form, dormant | $0–25 |
| 1k | Affiliate slots; weekly digest | $25–150 |
| 10k | Media kit; first brand deals | $300–1,500 |
| 20k | Fast Track, if Facebook is clean; a sponsor slot | $500–3,000 |
| 50k–100k | Sponsored segment; multi-month packages | $1,000–12,000+ |

**Year one** [Judgment]:

| Path | Revenue |
|---|---|
| Status quo or partial | $0–100 |
| Base | under $500 |
| Good | $1–5k |
| Breakout | $5–25k |

**Rules:**
- **Volume:** sponsored posts make up at most 10% of output. In this niche they ran at 0.1–0.3× normal reach.
- **Disclosure:**
  - set the paid-partnership label through the pinned `is_paid_partnership` and `branded_content_sponsor_ids` fields (available since Apr 22, 2026);
  - set `hasPaidProductPlacement` on YouTube;
  - disclose affiliate links.
- **Never sponsored:** interview-cheating copilots, auto-apply bots or guaranteed-job schemes.
- **Integrity:** a sponsor never changes a number.

## 13. Implementation backlog, in order

**How to read it:**
- **Effort:** S is up to a day, M is 2–5 days, L is over a week.
- **Status:** as of the branch tips on 2026-12-10.
- **Order:** items ship in number order within each wave. The numbers are fixed, because other plans cite them.
- **Permission:** only #27, #29, #35, #36 and #37 need new permission from the owner. Each one switches itself on once the permission exists. Until then it does nothing, and nothing fails.

### 13.1 Wave 0: do no harm (Dec 10–16)

**#1. Merge the working branch to `main`.** S · Permission: no · Ready (59f592c, 41 commits ahead).
- **Goal:** production gets the fixes that already exist:
  - tunnel retries, falling back to resumable upload;
  - the per-post insights fallback;
  - the token-expiry warning;
  - pytest in CI;
  - learning-v2 and the mascot.
- **Files:**
  - the merge itself;
  - pin `cloudflared` to a version and checksum instead of `releases/latest` (`.github/workflows/automation.yml:96–100`, `inspect.yml:63`).
- **Acceptance:**
  - CI green on `main`;
  - a render preview on a `claude/**` branch;
  - at least 95% of slots posted, 3 days running.
- **Risk:** many packages land at once. CI, the preview and the schema fixture test (#12) guard it. Roll back with a revert.

**#2. The AI label: pinned, read back, audited (B1).** S · Permission: no · Open on `main` and on publishing-v2.
- **Goal:** no voiced reel is ever published without `is_ai_generated`, and we know which live reels lack it.
- **Files:**
  - `app/publishing/instagram_meta.py` (`_open_container`, around line 401 on `wip/publishing-v2`):
    - retries may drop optional fields, but never pinned ones;
    - a refusal that carries only required and pinned fields sends the job back to `ready`.
  - `publish_queue.py` and `app/workflows/render_batch.py`: after 3 refusals, re-render voice-free.
  - New `scripts/audit_ai_label.py`.
  - `ai_label_sent` and `ai_label_read` in `metadata_json`.
  - Flip `tests/test_publish_fallback.py:207, 265, 289`, which currently assert that the label is dropped.
- **Acceptance:**
  - tests show every refusal path either sends the label or doesn't publish;
  - the read-back alerts when the label is false;
  - the audit lists all ~146 live posts;
  - no voiced reel goes out unlabeled.
- **Risk:** if Meta refuses the field itself, slots get skipped. The voice-free re-render covers them.

**#3. Comment engine with safe defaults (B2, M4).** S · Permission: no · Open (`comment_llm_replies: bool = True`).
- **Goal:** no stranger's comment and no competitor caption reaches the free Gemini tier, and no reply looks like spam. Then merge `wip/comments`.
- **Files:**
  - `wip/comments:app/config.py:126` and `.env.example:81`: default the setting to false.
  - `app/publishing/comments.py`:
    - drop the emoji-only and generic templates;
    - use a pool of at least 40 lines per intent;
    - no repeated reply text within 7 days;
    - cap replies at 8 a run and 40 a day.
  - `app/writing/library_growth.py:360`: send tags, not captions.
  - In the merge, keep both sides of the conflicts in `.env.example`, `app/config.py`, `app/db.py` and `automation_tick.py`.
- **Acceptance:**
  - with the defaults, nothing calls `generativelanguage.googleapis.com` from the comment path (test);
  - a sentinel caption in `trend_posts` never reaches a prompt (test);
  - no reply to emoji-only comments.
- **Risk:** fewer replies. Acceptable.

**#4. Scrub `trend_posts` (H7).** S · Permission: no · Open (394 captions from 10 accounts).
- **Goal:** no third-party captions or usernames on the public `state` branch.
- **Files:**
  - `app/publishing/trends.py`: clear the caption and hash the username once a post is tagged;
  - a one-off `UPDATE` in `app/db.py`.

  The state push (`automation.yml:241`) force-pushes a single commit, so history is replaced.
- **Acceptance:**
  - after the next push, there are no captions or plain usernames;
  - the trend-weight tests pass on the stored tags.
- **Risk:** the raw captions are gone. Business Discovery can re-fetch them if ever needed.

**#5. Run deadline, duplicate check, WAL checkpoint, quiet run (H4).** M · Permission: no · Open.
- **Goal:** a slow day can't kill a run mid-publish, or make it publish twice.
- **Files:**
  - `app/workflows/automation_tick.py` (`_tick`, line 72):
    - `TICK_DEADLINE_MIN=22`, checked before every optional step;
    - no tunnel when nothing needs one;
    - container polling limited to the time left.
  - `app/publishing/publish_queue.py`: before publishing, call `GET /{ig-user-id}/media?fields=caption,timestamp&limit=10`, and skip if the caption's hash went live in the last 48 h.
  - `app/db.py`: `PRAGMA wal_checkpoint(TRUNCATE)` before the cache save.
  - `scripts/needs_work.py`: a quiet run (02:00–06:00) for growth batches and the backfill.
- **Acceptance:**
  - a simulated bad day (a 5-minute tunnel, TTS timeouts, 10 minutes of polling) ends within 25 minutes, with the post out;
  - a lost `published_posts` row causes no second publish (test);
  - the parity test passes.
- **Risk:** one extra API call per publish.

**#6. A clock that ends after its last slot (H5).** S · Permission: no · Open (`timeout-minutes: 355`, relays itself).
- **Goal:** stop holding a runner around the clock.
- **Files:**
  - `scripts/clock.py`: exit after the last slot;
  - `.github/workflows/clock.yml`: cron about 20 minutes before each slot cluster, with no relay;
  - `scripts/needs_work.py`.

  No keep-alive commits.
- **Acceptance:**
  - at most 3 h of clock runner time a day;
  - every slot fires within 60 minutes of its time, and the anchor slot within 15.
- **Risk:** cron delays. Timing had no effect (p = 0.92).

**#7. Token hold mode (M11).** S · Permission: no · Open; the expiry warning already exists.
- **Goal:** when the token lapses (error 190), the system holds instead of failing every run.
- **Files:** `app/publishing/token_health.py`, `automation_tick.py`, `scripts/check_token.py`, `scripts/health_issue.py`, `scripts/needs_work.py`.
- **Acceptance:**
  - with a mocked 190, rendering and publishing stop, while ingestion and the jobs page keep running;
  - one alert goes out a day;
  - a new token, checked through `data_access_expires_at`, clears the hold.
- **Risk:** a false hold on some other OAuth error. Match code 190 and its subcodes exactly.

### 13.2 Wave 1: measure, and stop the bleeding (Dec 14–27)

**#8. Learning-v2 in production: backfill and reset.** S · Permission: no · Merged into the working branch (9d0592b); backfill not yet run.
- **Goal:** real retention data for the last 60 days of reels, and a clean planner.
- **Files:**
  - run the backfill in chunks in the quiet run (merged: `insights.py`, `app/insight/performance.py`, `account_insights.py`, `weekly_report.py`);
  - reset the old bandit.
- **Acceptance:**
  - at least 95% of reels have a measured skip rate and watch time;
  - no NULL overwrites;
  - 24 h, 72 h and 7-day snapshots recorded.
- **Risk:** rate limits. Process in chunks, and resume where it stopped.

**#9. Escapes, Thompson sampling, scorecard, read-backs.** M · Permission: no · Not started.
- **Goal:** build §9.2, §9.3, §9.6 and §10.1, plus a read-back after every publish (§9.1).
- **Files:**
  - `app/insight/performance.py`: the escape flag, the trailing median, and S with shrinkage;
  - `app/planning/format_planner.py` and `experiments.py`: Beta(0.25, 4.75), with ties broken by S;
  - `weekly_report.py`;
  - `publish_queue.py`: the read-backs.
- **Acceptance:**
  - on synthetic data, the threshold is max(300, 3 × median);
  - 1 escape in 10 outranks 0 escapes with a lower skip rate;
  - the scorecard shows every §9.6 field.
- **Risk:** if nothing escapes early on, ranking falls back to S. That is intended.

**#10. Stop the bleeding.** S · Permission: no · Open.
- **Goal:**
  - no repeats within 90 days;
  - generated items graded, and at most 30% of slots;
  - empty slots skipped;
  - no carousels or Notes;
  - 3 posts a day to start.
- **Files:**
  - `app/planning/freshness.py`: hash plus similarity ≥0.86;
  - `format_planner.py` and `app/workflows/plan_day.py`;
  - `library_growth.py`: a pairwise grader, and the `generated_share` prefix fix;
  - `POSTS_PER_DAY` from 5 to 3 in `automation.yml:161` and `scripts/needs_work.py:21`, together with `app/scheduler.py` and `CLOCK_SLOTS` (M7).
- **Acceptance:**
  - a 4-week planning simulation meets every goal above;
  - the slot parity test passes.
- **Risk:** fewer posts while supply is thin. That is intended.

**#11. Finish publishing-v2 (H1, H2).** M · Permission: no · Branch at 7193de9.
- **Goal:** add-ons, Instagram music and the label land as intended, with both audio mixes, extended polls, and `share_to_feed` on resumable uploads.
- **Files:**
  - `instagram_meta.py`: `share_to_feed=true` as an optional field in the resumable payload (lines 445 and 747);
  - `app/publishing/ig_audio.py`: both mixes, and the bed mix when an attach fails;
  - `addons.py`: `is_poll_duration_extended=true`;
  - `feature_health.py`;
  - a 48 kHz master.
- **Acceptance:**
  - one live post each with an extended poll, a prompt and Instagram music;
  - read-backs confirm the add-on status and `media_audio_type`;
  - a forced attach failure publishes the bed mix (test);
  - the first resumable reel shows on the grid.
- **Risk:** Meta behaves differently from its docs. The live posts are the test (§14).

**#12. Merge voice-v2 and visual-v2 (H3).** M · Permission: no · voice-v2 at 96d2a4b, visual-v2 at 9686a96; the `studio.py` conflict is unresolved.
- **Goal:** both packages land without losing the voice changes.
- **Files:**
  - `app/media/studio.py`, resolved by hand. Re-apply:
    - the `voice_arm` import;
    - `synthesize_timed_lines(..., scenes=, voice=, voices=, voice_mode=)`;
    - crediting the voice that actually ran;
    - the `voice_mode` metadata.
  - Voice modules: `voice.py`, `align.py`, `pacing.py`, `sfx.py`, `audio_post.py`, and `tts_gemini.py` (read the 429 quota detail).
  - Visual-v2 modules: `frame_qa.py`, `worlds.py`, `motion.py`, `asset_gates.py`.
- **Acceptance:**
  - an integration render with `voice_mode="none"`, and one with a dialogue speaker;
  - the DRAWERS contract test;
  - a production-schema fixture test;
  - previews of every format;
  - render time no more than 20% slower.
- **Risk:** a ~2,000-line rewrite can hide regressions. Previews come first, and a revert rolls it back.

**#13. Voice-free and frame-0 tests.** S · Permission: no · Needs #11 and #12.
- **Goal:** by Dec 27, decide where voice earns its label, and whether the new frame 0 wins (§9.4).
- **Files:** `experiments.py` (`voice_mode` and `frame0` arms, 50/50 within the day), `plan_day.py`, the voice-free path in `studio.py`.
- **Acceptance:**
  - at least 20 reels per arm;
  - balanced within each day;
  - the decision recorded.
- **Risk:** low statistical power. An inconclusive result means voice-free.

### 13.3 Wave 2: the data moat (Dec 16 – Jan 10)

**#14. Tracker scale-up.** L · Permission: no · Not started (55 boards, 6 items each).
- **Goal:**
  - at least 500 boards;
  - by G2, at least 30 CS-relevant paid postings first seen each week;
  - clean pay data.
- **Files:**
  - New `app/source_ingest/board_discovery.py`. Board tokens come from apply URLs in public lists, used only as pointers. Data is read only from the documented public APIs:
    - Greenhouse: `boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true`;
    - Lever: `api.lever.co/v0/postings/{site}?mode=json`;
    - Ashby: `api.ashbyhq.com/posting-api/job-board/{name}?includeCompensation=true`.
  - `jobs_ingest.py`:
    - no item cap;
    - a CS-role classifier;
    - the first-published date, never `updated_at` (line 157).
  - `pay.py`: explicit units only, with no magnitude fallback (line 78), and a location label per range.
  - `source_definitions.json` and `app/config.py:65`.
- **Acceptance:**
  - at least 500 boards;
  - ingest takes at most 6 minutes;
  - classifier precision of at least 90% on 100 labelled postings;
  - a unit and a location on every posting used in a game.
- **Risk:**
  - off-season supply. Higher or Lower also uses live postings, not just new ones.
  - board terms (M3). Use documented APIs only, at most 1 request a second per host, cache responses, and never copy list sites' tables.

**#15. Render-day re-check.** S · Permission: no · Not started.
- **Goal:** every posting shown is live and unchanged on the day the reel is rendered.
- **Files:** new `app/source_ingest/recheck.py`, called from `render_batch.py` and every segment builder.
- **Acceptance:**
  - a changed or closed posting skips the slot (test);
  - each data reel records its re-check.
- **Risk:** one request per posting. Negligible.

### 13.4 Wave 3: the show (Dec 21 – Jan 20)

**#16. One world, frame 0 and motion.** M · Permission: no · Checks exist on visual-v2, but they only record.
- **Goal:** §6.1–§6.3 and the asset gates in §6.6.
- **Files:**
  - `worlds.py`: pin "paper".
  - `frame_qa.py`:
    - check the intern's height;
    - raise `FrameCheckError` instead of returning the issue text at line 314.
  - `render_batch.py`: handle that error separately from `QUALITY_FLAGS` (line 18), with one re-render and then a skip.
  - `motion.py`.
  - `studio.py`: switch off the `page_capture` import (line 2141); add the drawn posting card.
  - `app/media/logos.py`: retire it.
  - `automation.yml:112–117`: drop Chromium.
- **Acceptance:**
  - at least 90% of first renders pass;
  - a forced failure is never logged as a window failure;
  - runs are 1–2 minutes shorter;
  - a contact sheet of frame 0s for every segment has been reviewed.
- **Risk:** more skipped slots at first. That is intended.

**#17. The intern, rig v2.** M · Permission: no · v1 merged.
- **Goal:** build §6.4, with the intern at 25% or more of the frame height.
- **Files:** `app/media/mascot.py`, `align.py`, `studio.py`, `scripts/mascot_sheet.py`.
- **Acceptance:** the criteria in §6.4.
- **Risk:** the intern still reads as cheap. The intern on/off test decides (§4.6).

**#18. Show wrapper, segment registry and planner v2, behind `SHOW_MODE`.** M · Permission: no · Not started.
- **Goal:** every reel becomes a numbered segment of the day's episode:
  - slots as in §4.4;
  - Thompson sampling on escapes;
  - 1 in 3 data reels run without the intern.
- **Files:**
  - new `app/planning/segments.py`: each segment's layout, length, mechanic, data source, supply check and fiction flag;
  - `format_planner.py` and `plan_day.py`;
  - `studio.py`: the DAY badge;
  - `app/config.py`: `SHOW_MODE`, `SHOW_DAY1=2027-01-04`, `SEASON_FINALE=2027-05-01`;
  - `app/scheduler.py`, `CLOCK_SLOTS` and `needs_work.py`, changed together.
- **Acceptance:**
  - a 6-week simulation reproduces §4.4: at least 10 posts per launch segment in its first 21 days, the 1-in-3 control, and no filled slots;
  - with the flag off, nothing changes.
- **Risk:** scheduling drift. The parity test catches it.

**#19. Higher or Lower.** M · Permission: no · Not started.
- **Goal:** the segment as specified in §4.2.
- **Files:**
  - new `app/writing/segments/higher_lower.py`, the chain builder enforcing every data rule in §4.2;
  - `studio.py`: cards and reveal;
  - `addons.py`: the extended poll;
  - `comments.py`: the source comment.
- **Acceptance:**
  - at least 100 valid chains from the Dec 9 snapshot (328 exist);
  - every reveal shows the full range, the location and the source;
  - one test per rule.
- **Risk:** thin off-season supply. The segment runs only as supply allows.

**#20. Receipts.** M · Permission: no · Not started.
- **Goal:** the detector and the segment in §4.2.
- **Files:** new `app/source_ingest/receipts.py` and `app/writing/segments/receipts.py`; `studio.py` (the quote card); `addons.py`.
- **Acceptance:**
  - at least 90% precision on 50 hand-labelled detections;
  - quotes unchanged on render day;
  - the employer named only in the source comment.
- **Risk:** it could read as punching at an employer. The joke is the pattern, at most 2 a week.

**#21. POV and the cliché linter.** S · Permission: no · 50 skits on `wip/content` (905700f).
- **Goal:** POV as in §4.2, voice-free with Instagram music by default.
- **Files:**
  - `pov_memes.json`;
  - `content_lint.py`: the cliché list and the fiction rules;
  - `mascot.py`: an expression per beat;
  - `ig_audio.py`.
- **Acceptance:**
  - every skit that ships passes the linter;
  - renders run 6–9 s;
  - music attaches, or the bed fallback works.
- **Risk:** the linter rejects too much. #23 refills the pool.

**#22. The intern found a hack, and Intern vs the OA.** M · Permission: no · Libraries on `wip/content`.
- **Goal:** both segments as in §4.2.
- **Files:**
  - commit `hacks_v2.json` (11 verified hacks, untracked today);
  - `playbooks.json` and `code_puzzles.json` (58);
  - `scripts/lint_content.py`, which runs every puzzle in CI;
  - `comments.py`: the explanation reply about 6 h later;
  - a URL check on render day.
- **Acceptance:**
  - hacks run at most at verified supply ÷ 13 weeks;
  - every puzzle's stated output matches what running it prints;
  - the explanation is posted once.
- **Risk:** hacks run dry. The cap prevents filler.

**#23. The writing pipeline.** M · Permission: no · Not started.
- **Goal:** build §9.5.
- **Files:** `library_growth.py` (twice-weekly batches, a pairwise judge, our own data only); `content_lint.py`; a quiet-run rule in `needs_work.py`.
- **Acceptance:**
  - batches finish within 7 minutes;
  - sentinel tests find no third-party text in any prompt;
  - generated items stay at 30% of slots or less until a batch proves itself.
- **Risk:** free-tier limits change. Batches are optional.

### 13.5 Wave 4: engagement (January)

**#24. Add-ons, and the one 50/50 test.** S · Permission: no · After #11.
- **Goal:** one add-on on every eligible reel, and the test in §5.5.
- **Files:** `addons.py`, `experiments.py`, `format_planner.py`.
- **Acceptance:**
  - at least 95% attach success, confirmed by read-back;
  - the test balanced within each day;
  - the decision recorded.
- **Risk:** caption handling differs from the docs. The first week's posts will tell.

**#25. Data replies and reply promises.** M · Permission: no · After #3.
- **Goal:** build §5.3.
- **Files:**
  - `comments.py`:
    - a 60-day window for promise posts, found from `comments_count` diffs;
    - promise posts first in line;
    - the promise gate (14 days of token left, 90% success);
  - `app/writing/caption_writer.py`: the promise CTA, only when the gate passes.
- **Acceptance:**
  - a comment on day 50 gets answered (test);
  - no promise CTA with under 14 days of token left;
  - replies only from the fixed list.
- **Risk:** a viral post outruns 40 replies a day. The wording stays true even then.

**#26. Results reels only at 100 votes.** S · Permission: no · Not started.
- **Goal:** "You voted" reels only with real numbers.
- **Files:** new `app/publishing/poll_results.py` (`GET /{media}/poll_attachment`); `format_planner.py`.
- **Acceptance:** planned only at 100 or more `total_votes`; at 99, nothing is planned (test).
- **Risk:** the field may not behave as documented. Check it in week 1.

### 13.6 Wave 5: owner unlocks, built to switch on (Jan 4–18)

**#27. YouTube uploader and analytics.** M · **Permission: yes** (YouTube OAuth) · Not started.
- **Goal:** §8.2, switching on by itself once `YT_REFRESH_TOKEN` exists.
- **Files:**
  - new `app/publishing/youtube.py` and `youtube_analytics.py`;
  - `app/workflows/publish_batch.py`;
  - `app/config.py` and `.env.example`;
  - the secret in `automation.yml`.
- **Acceptance:**
  - with no token, nothing runs and nothing fails;
  - on recorded responses, uploads set every flag explicitly, use the bed master, and stay at 3 a day or fewer;
  - views and average view percentage are stored for each Short.
- **Risk:** enforcement against templates or AI personas. Use distinct concepts and the synthetic-media flag.

**#28. Owner session kit.** S · Permission: no (it prepares the asks) · Not started.
- **Goal:** §11.1 as a checklist that checks itself.
- **Files:**
  - new `docs/OWNER_SESSION.md`;
  - new `scripts/check_owner_unlocks.py`, which checks token scopes, `data_access_expires_at`, and a dry-run `channels.list`;
  - the audit list from #2;
  - the CS-club email.
- **Acceptance:**
  - a pass or fail for each step;
  - steps 1–4 take 40 minutes or less.
- **Risk:** the session is missed. Hold mode (#7) protects the data.

**#29. DM state machine.** M · **Permission: yes** (`instagram_manage_messages`, DMs on, probably Advanced Access) · Not started.
- **Goal:** §5.4.
- **Files:** new `app/publishing/dm_funnel.py`; the private-reply path in `comments.py`; `content_lint.py`.
- **Acceptance:**
  - without the scope, the funnel stays in DM_OFF;
  - verification requires a delivered private reply to a commenter with no app role;
  - 3 failures send it back to DM_CANDIDATE;
  - DM wording never appears in a video.
- **Risk:** Meta's access rules are ambiguous. The circuit breaker limits the damage.

**#30. Jobs page v2.** M · Permission: no · A page exists; v2 not started.
- **Goal:** §8.4.
- **Files:** `app/workflows/jobs_page.py`; new `app/source_ingest/sponsorship.py`; the Pages push (`automation.yml:196–201`).
- **Acceptance:**
  - anchors stay valid for at least 30 days;
  - the sponsorship matcher is at least 95% precise on 60 labelled sentences, including "unable to sponsor";
  - no trackers.
- **Risk:** a misleading claim about immigration. Matching is positive-only, and the page shows the quoted sentence.

**#31. Collaborators and invites.** S · Permission: no (`instagram_basic` is enough) · Not started.
- **Goal:** §8.3.
- **Files:** the `collaborators` field in `instagram_meta.py`; new `app/publishing/collabs.py`; `COLLAB_ALLOWLIST`.
- **Acceptance:**
  - no invite is accepted from outside the allowlist;
  - never on trial reels.
- **Risk:** a partner goes off-brand. The owner controls the allowlist.

### 13.7 Wave 6: later

| # | Goal | Permission | Files | Acceptance | Risk |
|---|---|---|---|---|---|
| 32 | Just Opened fast path (Jul–Sep, or when a priority posting is first seen within 24 h of its own date) | No | `automation_tick.py`; `jobs_ingest.py`; new `segments/just_opened.py` | "First seen by our tracker" unless the posting's own date is within 24 h; out within 2 h | A false "just opened"; the date rule |
| 33 | Still Open, monthly | No | New `segments/still_open.py`; `app/insight/job_stats.py` | Scoped, credited, "as of {date}" | The scope is misread; it's shown on screen |
| 34 | Trial reels at about 1k followers | No | `instagram_meta.py` (`trial_params`, URL path) | At most 1 a day; never near-identical | Crackdown on re-trials |
| 35 | Monetization, dormant | **Yes** (Kit key, affiliate accounts) | `jobs_page.py`; new `app/publishing/kit.py`; pinned partnership fields | Nothing renders without keys; sponsored posts force the label | A disclosure miss; the 10% cap |
| 36 | Threads | **Yes** (Threads consent) | New `app/publishing/threads.py` | Dormant without a token | Low |
| 37 | Facebook publisher | **Yes** (`pages_manage_posts`) | None now | Sharing stays off until 15–20k | Losing Fast Track eligibility by posting early |

### 13.8 Merge order and timeline

**Merge order:**
1. The working branch, with #2 and #4–#7.
2. publishing-v2, with #2 and #11.
3. comments, with #3.
4. voice-v2, with the engine chosen by the bake-off.
5. visual-v2, with `studio.py` resolved by hand and the #12 tests.
6. content.
7. The show (#16–#23), behind `SHOW_MODE`.

Before every merge:
- CI passes;
- a render preview is built on a `claude/**` branch;
- the production-schema fixture test passes;
- #5 is in place.

**Timeline:**

| Window | Ship | Gate or decision |
|---|---|---|
| Dec 10–16 | Wave 0 | Audit list ready; no unlabeled voiced reels |
| Dec 14–27 | Wave 1 | Dec 27: the voice-free and frame-0 decisions |
| Dec 16 – Jan 10 | Wave 2 | 500 boards |
| Dec 21 – Jan 20 | Wave 3; Day 1 on Jan 4 | 10 posts per segment within 21 days |
| Jan | Waves 4–5; the owner session | G1 on Jan 31 |
| Feb–Mar | Scale or retire; the intern decision; the music test | G2 on Feb 28; G3 on Mar 31 |
| Apr–Jun | Season 1 finale; collabs; trial reels | G4 on Jun 30 |
| Jul–Dec | Season 2; Just Opened; brand deals at 10k | Re-forecast |

## 14. Risks and open questions

| Risk | Likelihood | Mitigation |
|---|---|---|
| Data access expires Feb 5 | Certain, without the session | Expiry alerts; hold mode (#7); the session in late January |
| The intern reads as cheap | Medium–high | Rig v2; the control arm; plan B |
| A wrong number costs trust | Medium | Stored postings, explicit units, a re-check on render day, source lines |
| Engagement-bait enforcement tightens | Medium | Payoff-first mechanics; written asks only; no token bait |
| Thin supply, or a job board's terms | Medium | 500+ boards on documented APIs; polite request rates; supply-gated segments |
| Template fatigue | High by spring | Rotation; retirement rules; a Season 2 reset |
| GitHub Actions terms | Low–medium, high impact | The clock ends after its last slot; no keep-alive commits |
| TTS quota or YouTube enforcement | Medium | CPU fallback, then voice-free; YPP modeled at $0 |

**Open questions** (one test post or API call each, in weeks 1–3):
1. Does Instagram use the whole caption, or only its first line, as the add-on's question?
2. Do prompt responses appear in `/comments`?
3. How does `audio_volume` sound under a voice?
4. Does a resumable reel with `share_to_feed` appear on the grid?
5. Does `poll_attachment` return its documented fields for extended polls?
6. Do Shorts get retention curves in YouTube Analytics?
7. Can a private reply reach a commenter with no app role?
8. Is there a free public media host whose terms allow this use?

## Sources

- **Meta:**
  - Reels, Explore and Search system cards;
  - creators.instagram.com: recommendations, original content, Creators FAQ;
  - the Spam community standard;
  - Platform Terms §5.a.i;
  - Instagram Graph API v24.0 docs: caption add-ons, `poll_attachment`, the Audio API, media, insights, comments, private replies, collaboration invites;
  - the Messaging overview;
  - the Apr 22, 2026 partnerships update.
- **Mosseri:** Social Media Today; TechCrunch (Dec 2, 2026).
- **Google:**
  - Gemini API terms, unpaid tier;
  - YouTube Data API revision history;
  - inauthentic content (Jul 2026);
  - the YouTube Partner Program.
- **GitHub:** Actions terms.
- **Studies:** Socialinsider; Virev; Metricool; Buffer; Berger & Milkman (2012); Brod & Breitwieser (2019); de Vries et al. (2012); JDSMM (2026).
- **Niche and money:** CreatorDB; Simplify; Levels.fyi; SignalFire; NY Fed; NACE; Creator Fast Track terms; Salary Transparent Street; Kit.
- **Repository:** the files and lines cited above, at the branch tips of 2026-12-10, and the state DB snapshot in `a snapshot of the state DB (not kept) `.
