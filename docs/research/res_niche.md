# Who wins attention in the CS-career / tech-jobs niche (2025-2026), and which formats @careerstacked can win with, faceless and automated

Research date: 2026-12-09 (second pass; this file replaces the earlier draft). Role: competitive intelligence. Scope: Instagram first, with TikTok and YouTube Shorts used for format ideas. Builds on `diag_data.md`, `diag_creative.md`, `res_algorithm.md`, `res_engagement.md` and `token_capabilities.md` in the same folder and does not repeat their algorithm or engagement-policy analysis except where needed.

---

## 0. Method, confidence, and what changed in this pass

**Sources.** 56 web searches and 59 page-fetch attempts in this pass (several blocked), on top of the earlier draft's sources. Every URL in this file was opened, or returned by a search, during this research or the sibling reports' research (checked mechanically against the transcripts).
- Primary first: Instagram/Meta announcements and developer docs, Levels.fyi pages, SignalFire, Stanford Digital Economy Lab, NY Fed, Handshake (via university career-center summaries), creators' own revenue posts.
- Trackers: CreatorDB (snapshots dated Dec 1-2, 2026), Qoruz (Dec 2026 snapshots), vidIQ, Developer Educators. CreatorDB's 90-day and 365-day windows are often identical (a data artifact), and its FAQ prose is AI-assisted; I use only its follower counts, dated growth windows and dated posts. Qoruz figures are third-party estimates.
- **Blocked:** Social Blade, HypeAuditor, Favikon, Instagram, TikTok, X, Reddit and the Wayback Machine (proxy reset). Follower *histories* were therefore mostly unavailable. Every growth speed below says where it comes from.

**Own computations (reproducible, nothing under `/home/user/content-machine` touched).**
- Post dates decoded from Instagram shortcodes and X status IDs (both embed a timestamp).
- Summer 2027 open vs closed internship counts computed from Simplify's public READMEs at about 21:30 UTC on 2026-12-09. Script: `docs/research/scripts/parse_simplify.py`; downloaded data: `docs/research/niche_dl/`.
- Competitor post statistics from the system's own competitor radar (`trend_posts`, fetched 2026-12-08 through Business Discovery), read from the sibling DB copy `scratch/analysis/prod_copy.db`.

**Confidence labels.** High: primary/official, or several consistent sources. Medium: one reputable secondary source or a dated tracker snapshot. Low: anecdote, vendor marketing, self-report or my inference.

**What changed versus the earlier draft of this file.**
1. **New verified fast-growth case (brand-led, apparently faceless):** God of Prompt (AI prompts) reached about 100K Instagram followers in about 3 months (self-reported in an X post dated 2025-11-12), 200K (X post dated 2026-02-12) and 395,023 on 2026-12-01 (CreatorDB). Its top posts are comment-keyword DM posts.
2. **Correction:** Handshake's "109 applications per internship posting" is the *engineering* figure. *Technology* internships averaged **273 applications per posting, +69% year over year** (Handshake Internships Index 2025).
3. **Correction:** Ezsnippet (3.9M) is person-led (Neeraj Walia), not a faceless example.
4. **New live data:** 83% of the Summer 2027 software-engineering internship listings on Simplify's tracker are already closed (computed today; details in §4).
5. **Context corrections from the live token probe:** native polls, comment prompts and Instagram music (Audio API) all work on this token; public comment replies are possible now; DMs are not (permission missing and the owner has DM access switched off).
6. New 2026 data points: Interview Query's LeetCode share, NACE's $81,535 CS starting-salary projection, Levels.fyi's Dec 8 leaderboard, Stanford's Aug 2026 update, SignalFire's Jun 2026 report, 2026 layoffs.

---

## 1. Bottom line

1. **Faces and personalities own the top of this niche.** Jerry Lee 1,467,607 IG; Salary Transparent Street 1,009,989 IG / 1.5M TikTok; arjay_the_dev 273,479; allenvert 204,651 (up from about 73K a year ago); Corporate Bro (Ross Pomerantz, office comedy) 1.48-1.73M IG with +282K in 90 days. **[High/Medium]** ([CreatorDB](https://creatordb.app/creatorstats/jerryjhlee/), [CreatorDB](https://creatordb.app/creatorstats/salarytransparentstreet/), [CreatorDB](https://creatordb.app/creatorstats/allenvert/), [CreatorDB](https://creatordb.app/creatorstats/corporate.bro), radar).
2. **Faceless career-brand content flops on Instagram unless it carries a mechanic.** Within-account evidence from the radar:
   - Simplify's two July 2024 relatable intern memes got 29,783 and 12,716 likes; its 2025+ posts have a **median of 20.5 likes** (n=12) on 45,594 followers, including meme-style posts ("'we regret to inform you' NO YOU DONT": 25 likes).
   - Levels.fyi's faceless salary reels: **median 8 likes** (n=30).
   - Wonsulting's templated career-news feed posts: **median 42.5 likes** (n=38) on 224K followers.
   - Handshake's job-list carousels with "Comment 'Cool Jobs'": a median of 523 likes and 191 comments across 21 posts (best: **6,872 likes and 6,288 comments**), against a median of 191 likes for its posts without a comment CTA.

   Utility alone does not travel, and brand humor is no rescue on its own (Simplify's 2026 memes flopped like its tips). What beats each account's own baseline is a mechanic: a game, urgency, or a real resource behind the CTA. **[Medium-High]**
3. **The niche's strongest mechanic is still the comment-keyword lead magnet** ("Comment X and I'll send you…"): 4.3× within-account across 5 accounts in the radar (sibling `diag_data.md` §8.3), and the core of God of Prompt's 0-to-395K run. **@careerstacked cannot fulfil it now** (no messaging permission; owner has DMs off). Build it dormant. The legitimate substitute available *today* is **comment → public reply with the actual answer** (for example "Comment a company, we reply with its posted intern pay"), plus native polls and comment prompts.
4. **Salary is the most durable topic, but plain salary posts are baseline content** (about 1.0-1.4× within-account). It breaks out with a game (guess, rank, choose), a contrast ($81K median start vs $400K quant), or identity ("I'm 24 and make…", which a faceless page cannot do). **Guess the Pay is the #1 format for this account.**
5. **Speed and scarcity win attention:** Evolving.ai's "🚨 JUST IN" at 8.6 posts a week on 5M followers; zero2sudo's "🚨 Google 2027 SWE Internship apps ARE OPEN"; a CS student (Ouckah) who built a following by posting openings first. Today's live fact: **83% of Summer 2027 SWE internship listings on Simplify's tracker are already closed** (1,803 of 2,172). The pipeline already ingests job boards, so "just opened" and "still open" are its natural beat.
6. **2025-2026's storyline is "CS is cooked",** and the mainstream press carries it (Semafor: "The Class of 2026 is cooked"; grads posting minimum-wage jobs on TikTok, Nov 2026). Real numbers make it debatable rather than doom: SignalFire (new-grad hiring at Big Tech down about 65% vs 2019), Stanford (22-25-year-olds in AI-exposed jobs about 19% below trend, explicitly *not* causal), NY Fed (CS 7.0% unemployment, 2024 data), NACE (CS starting salary projected at $81,535, up about 7%), Interview Query (LeetCode-style questions still in 30.5% of interview reports). **Question framing outperforms headline framing in this niche** (1.8× vs 0.6× within-account), and **debunks travel too** (a fake "5.8% Stanford CS placement" stat was publicly debunked in Apr 2026).
7. **Humor is the biggest raw like engine in dev and career content:** jomakaze's "Cannot Reproduce. Closing tickets" got 192,124 likes (Jul 2026); "Computer Guy" reached 800K+ followers in H1 2026 with one recurring bit; Corporate Millennial Anxiety, a faceless office-meme page, has about 294K followers and about 123K average reel views. @careerstacked has no humor at all today.
8. **Faceless 100K+ in 2024-2026:** I could **not** verify any faceless *CS-career / job-search* Instagram page that went from 0 to 100K in 2024-2026. In adjacent niches I can show real cases: God of Prompt (about 3 months to about 100K in 2025, self-reported), Evolving.ai (company founded 2023, now about 5M), ByteByteGo (583K), job-alert pages in India and Indonesia (476K and 1.2M). Each relied on something @careerstacked does not have yet: DM lead magnets, breaking-news speed at scale, or an audience on another platform (§8).
9. **The winners post 3-9 times a week on Instagram, not 35.** Wonsulting 3, Salary Transparent Street 3.3, Corporate Bro 4.7, allenvert 4.9, God of Prompt 7, Evolving.ai 8.6. Per-post quality and mechanics, not volume, separate them.
10. **Money comes from brand deals, not Instagram.** Salary Transparent Street made about $1.2M in 2025 (97% brand partnerships) and **$0 from Instagram** on 108M IG views.

---

## 2. Platform rules that shape what "engagement bait" is allowed (short; details in the sibling reports)

| Rule | What it means here | Source | Conf. |
|---|---|---|---|
| Originality crackdown (Apr 30, 2026) | Accounts that repost others' work, now including photos and carousels, are excluded from recommendations. Meme templates count as original only with added "humor, social commentary, cultural references, or a relatable take"; a screenshot with the username "for credit doesn't qualify". So: no Reddit/X/LinkedIn screenshots, no reposted clips; original writing on own templates only | [TechCrunch](https://techcrunch.com/2026/04/30/instagram-restricts-reach-of-content-aggregators-in-new-crackdown/) | High |
| Engagement-bait guidance (Jun 2024) | "Comment a specific word, number, or emoji" is cited as not recommendable; open-ended questions are "a great way to engage"; ManyChat-style follow-up is fine *when it delivers* | [Social Media Today](https://www.socialmediatoday.com/news/instagram-clarifies-advice-single-word-ctas-longer-reels/718151/) | High |
| Native caption add-ons | `poll_attachment` (2-4 options, 1-25 chars) or `is_comment_prompt_used`; one per post; Facebook Login only. **Verified on this token** (containers reached FINISHED) | [Meta docs](https://developers.facebook.com/documentation/instagram-platform/content-publishing/caption-add-ons), `token_capabilities.md` | High |
| Instagram music via API | `audio_configuration` accepted; `ig_audio` returns commercial tracks for this account. **Verified on this token** | [Audio API](https://developers.facebook.com/documentation/instagram-platform/content-publishing/audio-api), `token_capabilities.md` | High |
| Comments | Read and reply publicly: possible now (`instagram_manage_comments` granted). Private replies (DM): not possible (`instagram_manage_messages` not granted; owner has "Allow access to messages" off) | `token_capabilities.md`, [private replies docs](https://developers.facebook.com/docs/instagram-platform/private-replies/) | High |
| Sends matter most for new creators | Mosseri: sends per reach is "probably one of the most important metrics" for new creators | [Uppbeat, Nov 2026](https://uppbeat.io/blog/creator-news/whats-working-on-instagram-right-now-carousels-and-sends-says-adam-mosseri) | High |
| AI labels (Dec 2, 2026) | Unlabeled realistic AI content (including a realistic AI voiceover) loses recommendations; labels themselves are described as informational | [TechCrunch](https://techcrunch.com/2026/12/02/instagram-cracks-down-on-undisclosed-realistic-ai-generated-content/) | High |

---

## 3. The landscape: who wins attention and how

Notation: "radar" = the system's own competitor tracker (`trend_posts`, Business Discovery, fetched 2026-12-08, 394 posts, 10 accounts). "Ratio" = (likes + 3×comments) / the account's median (the ×3 inflates comment-gated posts; see `diag_data.md` §8). Post dates are exact from the radar.

### 3.1 Face-led creators and brands at the top of the niche

| Account | Size and growth (dated) | Format | Hook pattern | CTA pattern | IG cadence | Why it gets shared | Representative posts (radar unless noted) |
|---|---|---|---|---|---|---|---|
| **Jerry Lee** (@jerryjhlee, Wonsulting co-founder) | IG **1,467,607**; TikTok 751,600; YT 20K; IG engagement 4.4% (CreatorDB, Dec 1 2026) | Talking-head and green-screen lists: jobs, tools, resume formats | List promises ("jobs/tools that…") | Product funnels via Wonsulting (not re-verified post by post this pass) | n/a | Practical lists; first-gen identity | n/a this pass ([CreatorDB](https://creatordb.app/creatorstats/jerryjhlee/)) |
| **Wonsulting** (brand) | IG **224,138** (−0.8% / 90 d); TikTok 883,500 (CreatorDB, Dec 1 2026) | Branded reels on AI job tools; feed posts of templated career news and success stories | "8 minutes for 1 application", "Do jobs like this actually exist? Yes!" | **"Comment #QUEUE…" (49K), "Comment AUTOAPPLY and I'll send the tool…" (34K), "Share this with someone to claim this energy…" (46K)** (CreatorDB, metric unlabeled) | 3/wk | Tool giveaways; manifestation share-bait | Feed news posts: top 355 likes; **2025+ median 42.5 likes** (n=38) |
| **Salary Transparent Street** | IG **1,009,989** (−0.7% / 90 d); TikTok 1.5M; YT 221K (CreatorDB, Dec 1 2026) | Street interviews; strangers are the faces | **"How much does a [job] make?"**, "how much is your bank account?" (327K) | "👉 Follow salarytransparentstreet for more episodes" (in 42 of 45 radar captions); brand partners | 3.3/wk | Taboo plus self-benchmarking | "how much does a circus school owner make?" 13,825 likes (Oct 24 2026, 16.2×); 2025+ median 800 likes |
| **allenvert** (SWE creator) | IG **186,960 → 204,651** (Dec 1 → Dec 8 2026); **+110K (+59%) in 30 d**; chart axis 73K a year earlier; TikTok 152,200 | Reels: pay, lifestyle, career journey, resources, a reading series | **"Here's how much I make as a software engineer living in the bay area! I'm 24…" (233K)**; "Why I chose computer science" | **"Comment 'LLM'/'Python'/'mac' and I'll send you…"** | 4.9/wk | Pay reveal + identity, then a resource lead magnet | "Trust the process" 34,499 likes (Nov 18 2026); "Why I chose computer science" 27,655 (Oct 2 2026, 10.8×); "Comment 'mac'…" 16,060 likes / **3,494 comments** (Dec 2 2026) |
| **arjay_the_dev** (ex-Amazon SWE) | IG 273,479 (radar) | Fast takes and explainers | **Contrarian questions**: "Lean 4 vs $12 server?"; "If AI has solved coding, why was Microsoft down yesterday?"; "Should you scale your DB up or out?" | Few CTAs | n/a | Debate and curiosity | "Lean 4 vs $12 server?" 26,439 likes (Oct 30 2026, 14.9×); "70% of the internet is about to get hacked." 17,929 (8.5×); the Microsoft question 7,603 likes / 721 comments (8.9×) |
| **conniecodes** | IG 91,274 (radar) | Projects, system design, episodic series | "Is it possible to study for a system design interview… in a week?" | **"Comment 'TFT' and I will send you all the project file information!"** | n/a | Resource drops + series | "Comment 'TFT'…" 47,887 likes (Nov 24 2026, 289×); system-design question 28,261 (Aug 28 2026, 168×) |
| **zero2sudo** | IG 107,378 (radar) | Urgency alerts + interview prep | **"🚨 Google 2027 SWE Internship apps ARE OPEN"**, "apps close in 3 days" | "Comment 'AI Software Engineer'…" | n/a | Being first; deadlines | Alert 1,340 likes (Jul 20 2026); keyword post 3,358 likes / 612 comments (Nov 22 2026); 2025+ median 620 |
| **Handshake** (@joinhandshake, brand) | IG 88,282 (radar) | Job-list carousels (feed) | **"🚨REMOTE ROLES HIRING NOW🚨"** | **"Comment 'Cool Jobs' below and we'll send you the link!"** | n/a | Lists people want, gated behind a DM | 6,872 likes / **6,288 comments** (Oct 8 2026, 45×); 2025+ median 344 likes (n=42) |
| **jomakaze** (Joma, dev comedy) | IG 210,558 (radar) | Dev-life skits and reactions | Relatable dev pain | none | n/a | Inside jokes developers forward | **"I play: 'Cannot Reproduce. Closing tickets' 🤡" 192,124 likes** (Jul 3 2026); "Me reacting to the Binance Hack" 97,400 / 3,917 comments (Nov 1 2026) |
| **Corporate Bro** (Ross Pomerantz) | IG **1,483,676-1,725,871** (two figures on the page); **+282K (+16.3%) in 90 d**; TikTok ~414-425K (CreatorDB, Dec 1 2026). 508K in Aug 2022 ([WorkLife](https://www.worklife.news/?p=30447)) | Office/sales comedy skits | Situational one-liners ("The quarter was almost over. He left me no other choice.") | none | 4.7/wk | Workplace grievance humor | 1.5M and 1.2M (metric unlabeled) in the last week of Nov 2026 ([CreatorDB](https://creatordb.app/creatorstats/corporate.bro)) |
| **Computer Guy** (Julius Mondragon) | **800K+ combined TikTok + IG in H1 2026** | One recurring bit: "Computer, make this guy…", "programming" people on the street | Catchphrase | none | n/a | A remixable character bit | ([KYM, Jun 2026](https://knowyourmeme.com/editorials/interviews/interview-the-computer-guy-julius-mondragon-on-his-viral-programming-bit-favorite-reactions-inspirations-and-more); [Business Insider via DNYUZ](https://dnyuz.com/?p=194008); [Westfield](https://goodfest.westfield.com/2026/06/i-spent-a-day-with-the-computah-guy-whos-going-viral-on-tiktok/)) |
| **Ouckah** (Aidan Ouckama, Stevens CS '26) | TikTok "established channel"; later found by CNN through TikTok | Candid job-market videos + a GitHub internship list | Timeliness and honesty (rejections, interviews) | Repo link | n/a | Real-time utility | ([Stevens](https://www.stevens.edu/news/built-from-scratch)) |

**What this says (Medium):** trust in career advice comes from faces and credentials; personal identity (age, city, pay) is a hook a faceless page cannot use. A faceless page has to earn attention with verifiable data, speed, games and humor.

### 3.2 Faceless or brand-led pages in tech-adjacent niches (the proof that no-face can scale)

| Account | Size and growth (dated) | Format | Hook / CTA | IG cadence | What to take from it | Conf. |
|---|---|---|---|---|---|---|
| **Evolving.ai** (AI and tech news; team-run brand) | IG **4,965,852** (Dec 2 2026); **+81K / 30 d**, +176K / 90 d; follower-chart axis runs from about 3.5M a year earlier to about 5.1M; company founded 2023 (LinkedIn) | Breaking-news clips and carousels | **"🚨 JUST IN: …"**; top recent posts 4.7M (NVIDIA DGX Station), 2.7M (GTA 6), 2.6M (Jensen Huang ovation), metric unlabeled; newsletter funnel | 8.6/wk | Speed + broad tech news + a newsletter. It has drifted into gaming and celebrity-CEO news because that travels | Medium ([CreatorDB](https://creatordb.app/creatorstats/evolvingai/), [LinkedIn](https://linkedin.com/company/evolving-ai)) |
| **God of Prompt** (AI prompt library brand) | IG **395,023** (Dec 1 2026); **+53K / 30 d**, +20K / 7 d. Self-reported milestones: "nearly 100K in 3 months" (X post dated **2025-11-12**), "200K" (X post dated **2026-02-12**) | Prompt and tool posts | **Top 5 recent posts are all comment-keyword DMs: "FABLE" (37K), "HIGGSFIELD" (18K), "CLAUDE" (14K), "GEMINI" (10K), "AI" (9K)** | 7/wk | The fastest verified brand-led growth I found in 2025-2026, and it runs on the one mechanic @careerstacked lacks (DMs). It also had an X audience to cross-promote from. Face status not confirmed | Medium (count) / Low (milestones) ([CreatorDB](https://creatordb.app/creatorstats/godofprompt/), [Blockchain.News Nov 2025](https://blockchainnews.azurewebsites.net/ainews/ai-content-surges-on-instagram-god-of-prompt-nears-100k-followers-in-3-months), [Blockchain.News Feb 2026](https://blockchainnews.azurewebsites.net/ainews/instagram-creator-growth-playbook-for-ai-brands-5-data-backed-tactics-to-scale-to-200k-followers), [X 2025-11-12](https://twitter.com/godofprompt/status/1988694508591280518), [X 2026-02-12](https://x.com/godofprompt/status/2021748610245759152)) |
| **ByteByteGo** (system-design diagrams) | IG **582,745**; +43K / 90 d; YT 1.44M; TikTok 90,100 (Dec 1 2026). Top IG posts **73K likes (Jul 31 2024)** and **33K (Apr 26 2024)**, dates decoded from post IDs; last IG upload about 2 months before the snapshot | Animated architecture diagrams and cheat-sheet carousels | "REST APIs Explained in 30 secs", "Netflix Tech Stack" | low lately | **The strongest faceless proof in CS content.** Diagrams are saved and sent; the back catalog keeps growing the account even while posting slows | Medium ([CreatorDB](https://creatordb.app/creatorstats/bytebytego/)) |
| **AI Innovator** (@ai.innovator) | IG **314,333**; +26K / 30 d; engagement **0.1%** (Dec 1 2026); described as faceless | AI gadget and innovation clips | "Follow @ai.innovator for more content. …" | n/a | Faceless pages can grow followers on curiosity clips while engagement stays near zero: weak for monetization | Medium ([CreatorDB](https://creatordb.app/creatorstats/ai.innovator)) |
| **theartificialintelligence** | IG **1,337,299**; **−2,140 / 90 d** (flat) | AI and tech news | Similar to Evolving | 8.9/wk | The same format can stall: news pages need a differentiator | Medium ([CreatorDB](https://creatordb.app/creatorstats/theartificialintelligence/)) |
| **Fireship** (YouTube) | **4.33M** subscribers (Nov 13 2026) | 100-second explainers with a human voiceover over meme-dense graphics; creator not on camera | "X in 100 Seconds", "The Code Report" | n/a | The gold standard of faceless dev video, and its voice is a real person's | High (size) ([vidIQ](https://vidiq.com/youtube-stats/channel/@fireship/)) |
| **Bro Code** (YouTube) | ~3.3M subscribers; 1,002 videos; 208.8M views (Jul 2026) | Screen-recorded tutorials with voice | Topic titles | n/a | Volume of genuinely useful lessons, no persona needed on YouTube | Medium ([Developer Educators](https://developereducators.com/channel/brocodez/), [SponsorRadar](https://sponsorradar.com/channels/brocodez)) |
| **NeetCode** | YouTube ~1.1M; IG ~79.7K (Oct 2026) | Whiteboard LeetCode walk-throughs with voice | Problem names | n/a | Utility library; the YouTube format does not carry over to IG at the same scale | Medium ([CreatorDB](https://creatordb.app/creatorstats/neetcodeio/), [Developer Educators](https://developereducators.com/channel/neetcode/)) |
| **@coding** (repost aggregator) | IG 148,556; **dormant since ~2022**, flat | Reposted desk setups and humor | n/a | 0 | **Cautionary:** repost aggregators stall, and since Apr 2026 they are excluded from recommendations | Medium ([CreatorDB](https://creatordb.app/creatorstats/coding/)) |

### 3.3 Faceless career pages: job alerts and office humor

| Account | Size (dated) | What it is | Why it matters | Conf. |
|---|---|---|---|---|
| **@freshercareers.in** (India) | **476.2K** (Dec 2026); avg reel views **226.4K**; avg comments 282; engagement 0.18% | Job-alert page ("Apply to all Jobs 👇") | Job alerts *can* reach hundreds of thousands of followers on Instagram where demand for listings is intense. Growth timeline unknown | Low-Medium ([Qoruz](https://qoruz.com/freshercareers.in/instagram)) |
| **@instalowongan** (Indonesia) | **1.2M** (Jul 2026) | Job-alert page | Same pattern at larger scale | Low-Medium (Qoruz, via search) ([Qoruz](https://qoruz.com/instalowongan/instagram)) |
| **@jobs.for.engineers** (India) | 316.2K (Dec 2026); engagement **0.03%**; bio now about fashion | Former job-update page | **Warning sign:** job-alert followings can be hollow, and accounts get repurposed or sold | Low ([Qoruz](https://qoruz.com/jobs.for.engineers/instagram)) |
| **Corporate Millennial Anxiety** (@corporate_millennial_memes) | **294.2K** (Dec 2026); avg reel views **123.1K**; first meme Dec 14 2020 and **10K followers within two weeks** (creator interview) | Faceless office-life memes; mixes screenshotted tweets; bio says "DM for credit/removal" | Faceless career humor reaches 100K+ reel views, but this page leans on reposts that the Apr 2026 rules now penalize | Medium (count) / Low (early growth) ([Qoruz](https://qoruz.com/@corporate_millennial_memes/instagram), [Bored Panda Jun 2026](https://2.boredpanda.com/funny-corporate-millennial-anxiety-memes), [Bored Panda](https://boredpanda.com/funny-corporate-millennial-jokes), [AOL](https://www.aol.com/lifestyle/75-spot-memes-accurately-sum-061302778.html)) |
| **The Aussie Corporate** | ~58K (Nov 2022) | Themed office memes, started during COVID | Smaller precedent; no timeline | Low ([Bored Panda](https://2.boredpanda.com/the-aussie-corporate-instagram)) |
| Indian faceless-style coding pages (@codewith_random, @coding_.master) | 657K and 261.9K followers, but only **25.8K and 7.5K average reel views** (Dec 2026) | Code snippets, tools, project previews | **Legacy followings:** large follower counts from the 2020-2022 boom, little current reach. Follower counts are not proof of a working format | Low-Medium ([Qoruz](https://qoruz.com/codewith_random/instagram), [Qoruz](https://qoruz.com/coding_.master/instagram-statistics-analytics-contact-details)) |
| US "CS major problems" or Reddit-story career pages on Instagram | **Not found** with verifiable size | — | Demand exists (r/csMajors ~471K members; r/cscareerquestions ~2.4M, per [Hive Index](https://thehiveindex.com/communities/r-csmajors/) and [Hive Index](https://thehiveindex.com/communities/r-cscareerquestions/)), but I found no sizable faceless IG page serving it: a gap, or a sign the format doesn't hold | Low |

### 3.4 Within-account contrasts that matter most for a faceless brand (radar)

| Account | What flopped | What worked | Lesson |
|---|---|---|---|
| simplify.jobs (45,594) | 2025-26 posts, both platform tips ("Best job search platform??": 94 likes) and meme-style captions ("'humbled and honored' like shut up bro": 19): **median 20.5 likes** (n=12) | Jul 2024 relatable intern memes: **"when the clock hits 5 i'm out of there" 29,783 likes**, "i don't want to graduate" 12,716 (on-screen talent not verified) | Its 2024 memes went viral; its 2026 memes flopped like its tips. Humor helps, but a brand account whose reach has collapsed doesn't recover by changing topic alone |
| levels.fyi (1,434) | Faceless salary-reaction reels ("You won't believe what a Google employee makes 😧"): **median 8 likes** | — | A salary number with no game, no conflict and no face does not travel |
| wonsulting (224,306) | Templated news and success stories: **median 42.5 likes** (n=38) | Comment-keyword tool posts (34-49K, CreatorDB) | Brand voice plus templates is a handicap; a real resource behind a CTA overcomes it |
| joinhandshake (88,282) | Posts without a comment CTA: median 191 likes (n=19) | 21 "Comment 'Cool Jobs'" job lists: median 523 likes and 191 comments; best 6,872 likes / 6,288 comments | **The closest analog to @careerstacked**, and its wins are DM-gated |

### 3.5 TikTok and YouTube Shorts: format references and what transfers to a faceless IG account

| Archetype | Example and evidence | Transfers to @careerstacked? |
|---|---|---|
| Street pay interviews | Salary Transparent Street (1.5M TikTok) | No (needs people). Transfer the *question* to posted-pay data: "Guess the Pay" |
| "Unemployed day in the life" / "grads working minimum wage" | Gen Z unemployment DITL videos went viral in 2025 ([Fast Company](https://fastcompany.co.za/work-life/2025-07-11-gen-zers-are-posting-what-it-is-like-to-be-unemployed-on-tiktok), [Ypulse](https://www.ypulse.com/newsfeed/2025/07/14/gen-z-is-going-viral-for-their-unemployment-era-on-tiktok/)); CS and AI-exposed grads showcasing minimum-wage jobs (Nov 19 2026, [Yahoo/The Cool Down](https://finance.yahoo.com/technology/ai/articles/us-college-grads-sadly-showcase-203700793.html)) | Only as a POV meme or a data question. Never as a fabricated first-person story |
| Character bit with a catchphrase | Computer Guy (800K+ in H1 2026) | Yes, through a **mascot** with a recurring line |
| Mascot or avatar persona | Duolingo's owl ("Can we make it weirder?", reported ~7M TikTok followers, [HubSpot](https://blog.hubspot.com/marketing/duolingo-unhinged-content); [Fast Company](https://www.fastcompany.com/91313082/duolingo-dead-duo-owl-social-media-campaign)); avatar-led YouTube dev channels (Code Bullet ~3.5M YT, [CreatorDB](https://creatordb.app/creatorstats/codebullet/)) | Yes: the sibling creative spec's 2D "intern" mascot is the faceless answer to "who is talking" |
| 100-second explainer, human voice | Fireship 4.33M | Partly: format yes, but its human voice is part of the brand |
| Animated diagram explainer | ByteByteGo 1.44M YT / 583K IG | Yes, renderable with Pillow/ffmpeg |
| Breaking news "🚨 JUST IN" | Evolving.ai | Yes, as "just opened" job alerts |
| Reddit post narration over gameplay | Common faceless genre ([vendor guide](https://fluxnote.io/guides/reddit-story-narration-youtube-channel-guide)) | **No**: reuses others' posts (originality, copyright) and YouTube's 2025 "inauthentic content" rule targets mass-produced narration |
| TikTok career content as a whole | A SIGCSE 2026 study of 100 TikTok computing-career videos found content on daily job life, landing internships and industry guidance, with biases that shape expectations ([SIGCSE 2026](https://sigcse2026.sigcse.org/details/sigcse-ts-2026-Papers/57/Navigating-Computing-Careers-TikTok-s-Potential-Role-as-an-Informal-Resource)) | Confirms the demand; job listings and aggregators are a recurring topic |

### 3.6 Mechanics that beat each account's own median (radar, 311 posts, 2025+)

From `diag_data.md` §8.3, not re-derived here:
- Comment-keyword lead magnet: **4.3×** within-account (44 posts, 5 accounts).
- Series or episode framing: 6.0× median (n=4, too small to trust).
- Contrarian or curiosity question: **1.8×** (49 posts, 4 accounts).
- Salary "how much does X make?": 1.4× (57 posts).
- Numbered-list hook: 0.48× likes. News or hot take: **0.6×**.
- Sponsored posts: 0.1-0.3×.

### 3.7 Cadence on Instagram (CreatorDB, Dec 2026)

Wonsulting 3/wk · Salary Transparent Street 3.3 · Corporate Bro 4.7 · allenvert 4.9 · God of Prompt 7 · Ezsnippet 7.5 (person-led, 3.9M, [CreatorDB](https://creatordb.app/creatorstats/ezsnippet/)) · Evolving.ai 8.6 · theartificialintelligence 8.9. **No large account in this niche posts 5 a day.** @careerstacked posts about 35 a week.

---

## 4. What the audience is living through (2025-2026), with numbers that are safe to use

Every number here can be shown on screen with its source. Caveats are part of the claim.

| Topic | Verified number | Caveat to keep | Source |
|---|---|---|---|
| Internship competition | Tech internships: **273 applications per posting, +69% YoY**; financial services 192 (+92%); engineering 109 (+76%) | Handshake Internships Index 2025 (Jan 2023-Jan 2025 data) | [educations.com, Mar 2026](https://www.educations.com/higher-education-news/internship-trend-statistics-you-should-know) |
| Full-time competition | Class of 2026 sent **23 applications per full-time job**, up 8% | Handshake via university career centers | [Wesleyan](https://careercenter.wesleyan.edu/blog/2026/05/01/ai-and-the-workforce-ahead-handshake-network-trends/), [CWU](https://careerservices.cwu.edu/blog/2026/02/06/what-2025-taught-us-about-the-labor-market/) |
| CS-major mood | 70% of CS majors at least somewhat pessimistic; 14% optimistic | Secondary summaries of Handshake's Class of 2026 CS spotlight; verify before use | [CWU](https://careerservices.cwu.edu/blog/2026/02/06/what-2025-taught-us-about-the-labor-market/), [Handshake index](https://joinhandshake.com/network-trends) |
| AI postings | AI-titled internship postings get **nearly 5×** the applications | Handshake "Class of What's Next" | [Inside Higher Ed](https://www.insidehighered.com/node/217246) |
| Big Tech new-grad hiring | **Down ~65% vs 2019** at the "Tech Majors"; ~76% at early-stage startups. Engineering hiring overall only −11% vs −25% for all functions: "the AI Code Apocalypse" has not materialized | Proprietary data; Jun 22 2026 | [SignalFire 2026](https://www.signalfire.com/blog/signalfire-state-of-talent-report-2026) |
| AI and young workers | 22-25-year-olds in highly AI-exposed occupations: **~19% below trend** (15% a year earlier) | The authors call the patterns "descriptive … not causal"; the gap persists **excluding tech firms and computer occupations**, so it is not a software-developer figure | [Stanford DEL, Aug 12 2026](https://digitaleconomy.stanford.edu/news/canariesaug26/) |
| Unemployment by major | Computer engineering **7.8%** (2nd highest), computer science **7.0%** (5th); underemployment below 20% for both | 2024 Census data, NY Fed release of Feb 4 2026 | [NY Fed](https://www.newyorkfed.org/research/college-labor-market), [VnExpress CE](https://e.vnexpress.net/news/tech/tech-news/us-s-computer-engineering-grads-post-second-highest-unemployment-rate-5048192.html), [VnExpress CS](https://e.vnexpress.net/news/tech/tech-news/us-s-computer-science-grads-face-5th-highest-unemployment-rate-5048578.html) |
| Starting pay (the counter-narrative) | NACE projects **$81,535** for CS bachelor's grads, up ~7% | Survey of 150 employers | [Fortune, Feb 26 2026](https://fortune.com/2026/02/26/computer-science-class-of-2026-graduates-job-prospects-high-salaries-gen-z-career-advice-new-report/) |
| Top-end pay | Entry-level SWE median total comp: **Hudson River Trading $400,000; Optiver $393,750; D.E. Shaw $375,000**; Amazon L4 $180,453; Microsoft 59 $163,648; LinkedIn IC1 $146,773; SF entry-level median **$196,700** | Self-reported; leaderboard view is "All Levels" (Dec 8 2026) | [Levels.fyi leaderboard](https://www.levels.fyi/leaderboard/Software-Engineer/Entry-Level-Engineer/country/United-States/), [SF](https://www.levels.fyi/t/software-engineer/levels/entry-level/locations/san-francisco-usa) |
| Intern pay | Median hourly (≥3 US reports): **Optiver $175, Jump $150.24, HRT $145, Jane Street $144.23, Citadel $138.75**. Single latest reports reach $200/hr (Radix, Summer 2026) | Self-reported; mixes seasons | [Levels.fyi internships](https://www.levels.fyi/internships/) |
| US entry-level median | **$155,000** total comp (2025 end-of-year report) | The 2026 edition was not out as of Dec 9 | [Levels.fyi 2025](https://www.levels.fyi/2025/) |
| Internships closing | **Summer 2027, as of 2026-12-09: 83.0% of SWE listings closed** (1,803 of 2,172); **85.1% of FAANG+ SWE listings closed** (239 of 281; 42 still open); DS/AI/ML 77.9%; quant **89.7%** (338 of 377); all categories 80.5% of 6,433 | My computation from Simplify's public lists. "Closed" = moved to its inactive list. Counts change hourly. No license file in the repo, so compute aggregates, link and credit; don't copy the tables | [active](https://raw.githubusercontent.com/SimplifyJobs/Summer2027-Internships/dev/README.md), [inactive](https://raw.githubusercontent.com/SimplifyJobs/Summer2027-Internships/dev/README-Inactive.md) |
| New-grad listings | SWE new-grad: 1,521 listed, 1,197 closed (78.7%) | Here "closed" = marked 🔒 in the list itself; otherwise the same caveats | [New-grad list](https://raw.githubusercontent.com/SimplifyJobs/New-Grad-Positions/dev/README.md) |
| Interviews | LeetCode/algorithm questions in **30.2% of technical-interview reports (Q1 2025) vs 30.5% (Q3 2026)**; AI-assisted coding rounds in **1.1%** (Q3 2026). One Anthropic team dropped coding interviews (Oct 2026) | Vendor, self-reported candidate data; the Anthropic case is one team | [Interview Query](https://www.interviewquery.com/p/ai-in-technical-interviews-2026-data) (search summary; page rate-limited), [TechSpot](https://techspot.com/news/114391-anthropic-manager-drops-coding-interviews-after-realizing-claude) |
| Hiring screens | Under half of recruiters screen by GPA (about three quarters in 2019); 70% use skills-based hiring for entry level; 35% of entry-level jobs require some AI proficiency | NACE, via Hechinger | [Hechinger, Jun 9 2026](https://hechingerreport.org/what-its-like-to-enter-the-job-market-in-the-middle-of-an-ai-revolution/) |
| Layoffs | layoffs.fyi: **128,536 at 299 companies** Jan 1-Sep 10 2026, already above 2025's total; TrueUp: 196,349 by Oct 23; Meta cut ~10% (~8,000) in April | Trackers differ; name the tracker | [Futurism](https://futurism.com/future-society/2026-tech-layoffs-surpass-2025), [TechRepublic](https://www.techrepublic.com/article/news-tech-layoffs-2026-companies-cutting-jobs/), [NerdWallet](https://nerdwallet.com/finance/learn/tech-layoffs) |
| "Cooked" narrative | Semafor: "The Class of 2026 is cooked" (May 15 2026): AI doom spread "from TikTok and Reddit to commencement stages"; IBM tripling entry-level hiring | Press framing | [Yahoo/Semafor](https://finance.yahoo.com/sectors/technology/articles/class-2026-cooked-084504218.html) |
| Viral misinformation | A "5.8% Stanford CS placement rate" stat went viral on X and was called fabricated ("That stat doesn't exist") | The debunk rests on a widely shared X post, not a Stanford statement | [American Bazaar, Apr 10 2026](https://americanbazaaronline.com/2026/04/10/viral-5-8-placement-claim-at-stanford-university-debunked-478704/) |
| Visa | The $100K H-1B fee generally does not apply to F-1 → H-1B change of status inside the US; a wage-weighted lottery is planned from FY2027 | Legal status moves; check before posting | [Yale OISS](https://oiss.yale.edu/node/8018), [Penn Wharton Budget Model, Aug 2026](https://budgetmodel.wharton.upenn.edu/p/2026-08-03-effects-of-the-new-100000-fee-and-wage-weighted-lottery-on-the-h-1b-visa/) |
| Advice distrust | 94% of Gen Z say they followed viral career advice that was misleading or hurt them; Instagram is used by 73% for career advice | Vendor survey (Zety, n=919) | [Zety 2026](https://zety.com/blog/gen-z-misinfluence-report) |

---

## 5. Proven viral formats in this niche, and whether a faceless automated account can do them honestly

| Format | Evidence it travels | Faceless + automated? | Credible without fabricating? | Verdict |
|---|---|---|---|---|
| **Salary reveal / "what X earns"** | STS (1M IG / 1.5M TikTok); allenvert's pay reveal (233K); but plain "how much does X make?" only ~1.0-1.4× within-account, and Levels.fyi's faceless salary reels get a median of 8 likes | Yes, from posted ranges and cited aggregates | Yes, with the range type on screen ("posted range", "self-reported median") | **Core topic, but only as a game, ranking or contrast** |
| **Comment-keyword resource drop** | 4.3× within-account; Handshake 6,288 comments; conniecodes 289×; God of Prompt's whole top 5 | **DM version: no** (dormant until permission and DM access). **Public-reply version: yes, now** | Yes, if the reply contains the real answer | **Build both; switch DM on automatically later** |
| **Contrarian / curiosity question** | 1.8× within-account; arjay 8.9-14.9× | Yes (original writing + data) | Yes, framed as a question, with sources | **High** |
| **Breaking openings ("🚨 apps are open")** | zero2sudo, Evolving's JUST IN, Ouckah | Yes: the pipeline already ingests boards | Yes: a dated fact with a link | **High, if fast and limited to marquee programs** |
| **Closing-soon FOMO** | Internship season (Aug-Jan); 83% closed today | Yes (computed) | Yes | **High in season** |
| **Market drama / layoffs / "CS is cooked"** | Mainstream press; but plain news posts run 0.6× among creators | Yes | Yes, with caveats on screen | **As a question with a "what to do" line, never as doom headlines** |
| **AI-taking-jobs takes** | arjay's AI questions (6.7-8.9×); constant press | Yes | Yes, but Stanford's figure is not dev-specific | **High debate value; strict caveats** |
| **LeetCode / CS-life memes** | jomakaze 192K likes; Simplify 29.8K; Computer Guy; Corporate Millennial Anxiety (123K avg reel views) | Yes: original text on own mascot or templates | Yes ("POV:" framing reads as fiction) | **High-send; missing from the mix today** |
| **Rejection humor / application counts** | Real reported stories: a CS grad's 5,762 applications, 13 interviews and no offer, and another whose only interview call came from Chipotle (NYT, Aug 2025; [Boston.com reprint](https://www.boston.com/news/national-news/2025/08/11/goodbye-165000-tech-jobs-student-coders-seek-work-at-chipotle/)) | Yes, as POV memes or attributed retells | Only if real stories are attributed and fiction is labeled | **Medium-high** |
| **Resume roasts / redlines** | No verified viral roast series; the account's own redline is a mid performer | Yes, with labeled sample resumes | Yes if never presented as a real person's | **Medium; make it a poll** |
| **Interview horror stories** | Anecdotal (Blind, Reddit, TikTok storytime) | Only by retelling others' posts | High fabrication and originality risk | **Avoid as automated stories** |
| **Day in the life / street interviews** | TechTok's historic biggest genres | No (needs people) | — | **Skip** |
| **Reddit-story narration** | Big on TikTok/YouTube | Technically | No (others' content; inauthentic-content policies) | **Skip** |
| **"Only 1% know this"** | Ubiquitous hook genre; no hard numbers | Yes | Only if literally true | **Use the specific claim, not the hyperbole** |
| **Tier lists** | Blind tier threads are famous for arguments | Yes (tiers from a stated metric) | Yes | **High comments; layout and logo work** |
| **Code-output quizzes** | clcoding's daily series has passed Day 1274 ([Telegram](https://t.me/s/pythonclcoding?after=4450)) | Yes, verified by executing the code | Yes | **Comment and save engine, modest reach** |
| **Diagram explainers** | ByteByteGo (583K IG; 73K-like posts) | Yes | Yes | **Medium-high, slower to build** |
| **Myth vs data / fact-checks** | The Stanford 5.8% debunk spread on X; 94% say they were misled by viral career advice | Yes | Yes, it *is* the credibility play | **High fit for a faceless data brand** |
| **Share-to-claim manifestation** ("Share this to claim this energy") | Wonsulting 46K | Yes | It is explicit share-bait | **Avoid** (recommendation risk for an account that lives on recommendations) |

---

## 6. The top 12 formats for @careerstacked, ranked by virality × feasibility

**Scoring.**
- **V (1-5), expected virality:** niche evidence from §3-5, plus the mechanism (sends, comments, retention through a reveal).
- **F (1-5), feasibility:** faceless; automated; built from public data or original writing; no fabrication; renderable on a CPU runner well inside 30 minutes; no new permission; a sustainable supply of fresh items (the hack library ran dry in December).
- **Own data** (from `diag_data.md`): hack reels +22 reach (p=0.005) and 7.5 shares per 1k; redline mid; chat −14 reach; job alerts mid (92.5 reach), and the ones that got shares named a high or odd pay number; one "names hiring" roundup reel hit 92% skip (n=1); `$` hooks get above-average reach (92.5) but the lowest engagement (10.8 per 1k); carousels reach ≈1. Used to break ties.

**Production rules for all twelve** (consistent with `diag_creative.md`):
- Frame 0 is a conflict card, not a label.
- Hooks aim at ≤8 words.
- Every number is pulled live or from a cited source at render time, with the source line on screen.
- Instagram music through the Audio API by default; voice only where it carries meaning.
- A native poll **or** comment prompt on each post (one per post).
- No emoji in on-screen text (render icons instead).
- SWE / AI / data / quant only; no off-niche roles.

| Rank | Format | V | F | V×F | Own data | Engagement mechanic (allowed now) | Data or content source |
|---|---|---|---|---|---|---|---|
| 1 | **Guess the Pay** | 5 | 5 | **25** | untested; plain `$` hooks get reach but the lowest engagement (`diag_data.md` §11), the gap the poll and reveal are meant to close | Native **poll** (4 price options), reveal at the end; comment → public reply ("Comment a company, we reply with its posted range") | Posted ranges (Greenhouse/Lever/Ashby), Levels.fyi medians |
| 2 | **POV memes with the mascot** | 5 | 4 | **20** | none yet | Poll ("How'd your OA go?") or comment prompt | Original writing, curated library (`pov_memes.json`) |
| 3 | **Contrarian question + data** | 5 | 4 | **20** | none yet | Poll (answers) or comment prompt | §4 sources |
| 4 | **Pay countdown** ("#1 isn't Big Tech") | 4 | 5 | **20** | none yet | Comment prompt ("Who did we miss?") | Same as #1 |
| 5 | **Offer dilemma** ("Which offer would you take?") | 4 | 5 | **20** | none yet | Native poll; part-2 post reveals the result | Levels.fyi medians, posted ranges, original framing |
| 6 | **Search hacks** (URL bar typed live) | 4 | 4 | **16** | **best format** (+22 reach) | Comment prompt ("What should we search next?") | Hack library (grow it) |
| 7 | **Just-opened alert** (marquee programs only) | 4 | 4 | **16** | job alerts mid (92.5 reach); shares came from high or odd pay numbers; one roundup reel 92% skip (n=1) | Implicit send ("for whoever is applying to quant") | Own ingestion first-seen time + Simplify 🔥 flag |
| 8 | **Still-open / closing tracker** | 4 | 4 | **16** | untested | Implicit send; series ("Still Open, week 3") | Simplify active vs inactive lists + own ingestion |
| 9 | **Myth vs Data** (fact-checks) | 4 | 4 | **16** | none | Poll ("Myth or fact?") before the reveal | §4 sources, public debunks |
| 10 | **"What does this print?"** puzzle | 3 | 5 | **15** | none | Comment prompt (answers in comments), reveal at end | Snippets **verified by executing them** in CI |
| 11 | **Spot the weak resume line** | 3 | 5 | **15** | redline mid | Poll (line A/B/C), rewrite revealed | Labeled sample resumes |
| 12 | **Diagram explainers** (ByteByteGo-style) | 4 | 3 | **12** | none | Comment prompt ("What should we draw next?") | Original diagrams |
| — | *Just below the cut:* two-voice interview skit (3×4; own chat data negative), data tier list (4×3; logos and layout), take-home pay explainer (3×4), attributed real-story retell (4×3; risky) | | | | | | |
| Dormant | **Comment-keyword → DM resource** | 5 | 1 now (4 later) | 5 → 20 | — | Real private reply, auto-enabled when the permission and the owner's DM toggle appear | Jobs page sections, checklists |

### 6.1 Guess the Pay (V5 × F5)

- **Why it should win:** the niche's most durable topic turned into a game. The reveal holds viewers to the end (retention); guesses are natural comments; the number is send-worthy; the poll lets people play with one tap. Salary is also what this pipeline has that most competitors don't: posted pay on fresh postings.
- **Evidence:** STS's whole franchise; allenvert's pay reveal (233K) during a +110K month; Levels.fyi's faceless reels show the *opposite* (median 8 likes) when there is no game.
- **Spec:** 8-14 s. Frame 0: company name + role + "per hour?" + four options. A 2-3 s suspense beat, then the reveal with the source line ("posted range, Greenhouse, Dec 2026" or "Levels.fyi median, ≥3 reports"). Music, no voice by default. Series name: **"Pay Check #N"**. Follow-up post using the poll results ("61% of you guessed too low") only if the poll data says so.
- **Example hooks:**
  - "Guess what an Optiver intern makes." [Levels.fyi median $175/hr]
  - "Higher or lower than $150 an hour?" [Jump $150.24 median]
  - "New grad at HRT. Guess the total." [$400,000 median, Dec 8 2026, all-levels view]
  - "This posting lists pay. Guess the top." [live posted range]
  - "Same degree: $81K or $400K?" [NACE projection vs HRT median]

### 6.2 POV memes with the mascot (V5 × F4)

- **Why:** relatability is the cheapest route to sends, and humor is the biggest like engine in dev and career content (jomakaze 192K likes; Simplify's 2024 memes 29.8K; Corporate Millennial Anxiety's 123K average reel views). Caveat: Simplify's 2026 meme-style posts got about 20 likes each, so jokes need real craft and a recurring character, not a caption on a template. A recurring mascot gives a faceless account a "who" (Computer Guy and Duolingo show that a recurring character is what people follow).
- **Rules:**
  - Original text on own templates or the mascot only (Apr 2026 originality rules); no screenshots of others' posts.
  - "POV:" framing; punch at situations, never at people or companies' employees.
  - Hand-curated library with a strict rejection rubric. LLM humor is usually weak; generated items already underperformed in December (`diag_data.md` §11).
  - Timely beats: offer deadlines, finals plus OAs, "Recruiting Season Wrapped" in December (career centers use the Wrapped frame too: [JHU](https://imagine.jhu.edu/blog/2025/12/16/hopkins-recruiting-wrapped-your-year-in-hiring-2025/)).
- **Example hooks:**
  - "POV: the OA said 'medium'."
  - "POV: 273 applicants. You're #274." [Handshake: 273 per tech internship posting]
  - "POV: recruiter says 'let's circle back'."
  - "Me refreshing the internship list at 2am."
  - "Recruiting Season Wrapped is here."

### 6.3 Contrarian question + data (V5 × F4)

- **Why:** the 2026 storyline is fear ("cooked"), and question framing beats headline framing in this niche (1.8× vs 0.6×). A question gives people something to answer; the data makes it credible; one "what to do" line makes it useful.
- **Example hooks:**
  - "Is LeetCode dead? The data says no." [Interview Query: 30.5% of reports, Q3 2026]
  - "If CS is dead, why $175/hr interns?" [Levels.fyi]
  - "Big Tech hires 65% fewer new grads. Why?" [SignalFire vs 2019]
  - "Did AI take junior jobs? Read the fine print." [Stanford: descriptive, not causal]
  - "CS grads: 7% unemployed. Bad or normal?" [NY Fed, 2024 data]
- **Guardrail:** never "AI cut dev jobs 19%". Stanford's figure covers AI-exposed occupations broadly and persists outside tech.

### 6.4 Pay countdown, "#1 isn't Big Tech" (V4 × F5)

- **Why:** countdowns hold to the end; the twist (quant beats FAANG) creates "wait, what?" sends; omissions provoke comments.
- **Example hooks:**
  - "#1 pays interns $175/hr. Not Google." [Optiver median]
  - "Top 5 intern pay. #1 isn't FAANG."
  - "Ranking new grad pay. #1: $400K." [HRT median]
  - "These interns out-earn most new grads." [annualized; say so on screen]
  - "Big Tech intern pay, lowest to highest." [live]

### 6.5 Offer dilemma (V4 × F5)

- **Why:** a forced choice is the most natural use of the native poll, and money dilemmas start arguments ("depends on WLB"). Part 2 ("Here's how you voted") is free follow-up content.
- **Example hooks:**
  - "$400K quant or $180K Amazon?" [HRT median vs Amazon L4 median]
  - "Remote at $48/hr or office at $55?" [live posted ranges]
  - "Startup equity or Big Tech stock?"
  - "Return offer now, or keep interviewing?"
  - "SF at $197K or remote at less?" [SF median $196,700; the other side must come from live data]

### 6.6 Search hacks, rendered as a real search bar (V4 × F4)

- **Why:** the account's only format with positive evidence on its own data (+22 reach, p=0.005; 7.5 shares per 1k; 88% earned an action). Limited by supply: the 9-item library ran dry on Dec 1.
- **Rule:** every hack must work when tested (automated check of the search URL where possible).
- **Example hooks:**
  - "Type this to see posted pay first."
  - "One search for sponsor-friendly internships."
  - "Find roles before they hit LinkedIn."
  - "This search filters out ghost jobs." [only if the operator really does]
  - "Recruiters search like this. Copy it."

### 6.7 Just-opened alerts for marquee programs (V4 × F4)

- **Why:** speed and scarcity, the Evolving.ai/zero2sudo engine applied to the pipeline's own data. Simplify's own FAQ says "Many SWE internships only stay open for a few days". Supply is steady even in December: on Dec 9 Simplify's active Summer 2027 SWE list had 33 listings posted within the last day and 90 within the last week.
- **Rules:** only FAANG+, top quant, AI labs and famous startups; post within hours of first-seen (needs a fast path); include posted pay; never claim "closes soon" without evidence. One program per reel; the one multi-company roundup reel hit 92% skip (n=1, so weak evidence, but consistent with how roundups bury the hook).
- **Example hooks (all live):**
  - "Just opened: [Company] 2027 SWE intern."
  - "Opened 2 hours ago. Posted pay: $X/hr."
  - "Apps are open. Many close in days."
  - "New today: [Company] new grad SWE."
  - "[Company] just posted. You're early."

### 6.8 Still-open / closing tracker (V4 × F4)

- **Why:** credible FOMO, because it is computed. Peaks Aug-Jan for summer internships, which is right now.
- **Today's numbers (2026-12-09):** 83% of SWE listings closed; 42 FAANG+ SWE listings still open; quant 90% closed.
- **Example hooks:**
  - "83% of 2027 SWE internships: closed." [computed today]
  - "42 'FAANG+' internships still open." [live; on Dec 9 led by NVIDIA 9, Amazon 6, Tesla 5. Simplify's 🔥 label also covers firms like Tinder and Notion, so don't call them all Big Tech]
  - "Quant internships: 9 in 10 already closed." [live]
  - "Haven't applied yet? These are still live."
  - "Still Open, week 3: what's left." [series]

### 6.9 Myth vs Data (V4 × F4)

- **Why:** the faceless brand's natural identity is "the account that checks the numbers". Viral career advice is widely distrusted (Zety: 94% say they were misled), and fake stats get debunked loudly (Stanford 5.8%).
- **Example hooks:**
  - "That '5.8% placement' stat? Fabricated." [American Bazaar, Apr 2026]
  - "GPA cutoffs? Most recruiters dropped them." [NACE via Hechinger: under half]
  - "No, AI didn't cut 19% of dev jobs." [Stanford fine print]
  - "CS grads start at $81K. Not $200K." [NACE projection]
  - "'LeetCode is dead.' 30% of interviews disagree." [Interview Query]

### 6.10 "What does this print?" (V3 × F5)

- **Why:** answers are comments, arguments are more comments, and CS students send puzzles to friends. Zero hallucination risk if every snippet is executed in CI and the language version is stated. Modest reach evidence, so it is a comment and save engine, not a growth engine.
- **Example hooks:**
  - "Python: what's the output?"
  - "One line. Three possible answers."
  - "Guess the output in 5 seconds."
  - "Interviewers love this one. Output?"
  - "This prints something weird. What?"
- Avoid "most people get this wrong" unless the comment or poll data shows it.

### 6.11 Spot the weak resume line (V3 × F5)

- **Why:** an interactive version of the account's resume content; the poll is the hook and the rewrite is the payoff. Samples only; never "this got 0 callbacks".
- **Example hooks:**
  - "One bullet here sinks this resume."
  - "A, B or C: which line gets skipped?"
  - "Find the weak bullet in 10 seconds."
  - "Recruiters skip this line. Spot it."
  - "Fix this bullet. Then check ours."

### 6.12 Diagram explainers (V4 × F3)

- **Why:** the strongest faceless proof in CS content (ByteByteGo, 583K IG). Diagrams are saved and sent and are directly interview-relevant. Lower feasibility because correct, legible animation takes real work on a CPU renderer, and text must not cover most of the frame.
- **Example hooks:**
  - "REST vs GraphQL in 20 seconds."
  - "What happens when you type google.com?"
  - "Load balancers, explained in 15 seconds."
  - "The caching answer interviewers want."
  - "Queue vs pub/sub: the interview trap."

### 6.13 Dormant: comment-keyword → DM (V5 × F1 now)

- **What to build:** a keyword-to-resource registry (jobs-page sections, checklists on GitHub Pages) and a private-reply worker (one DM per comment, within 7 days, varied wording).
- **Switch-on:** only when the token shows `instagram_manage_messages` **and** a test private reply succeeds (the owner must also turn on "Allow access to messages"; Advanced Access may be required, per `res_engagement.md` §3.4).
- **Until then:** never say "I'll send you". Use the public-reply version.
- **Example hooks (for later):** "Comment LIST for 40 open internships." · "Comment OA for the 12 repeat patterns."

---

## 7. "Serious engagement bait" that stays inside the rules

The owner asked for serious engagement bait. In this niche the bait that works and survives Instagram's rules is **bait with a real payoff**:

**Use now (no new permission):**
1. **Guess, then reveal** (pay, offer, code output). Comments are guesses; pair with a native poll.
2. **Forced choice** as a native poll ("$400K quant or $180K Amazon?").
3. **Ranking with an omission** ("We left one company off. Which?").
4. **Contrarian question with real data** ("If CS is dead, why $175/hr interns?").
5. **Comment → public reply with the answer** (the fulfillable cousin of the niche's top CTA): "Comment a company, we reply with its posted intern pay" or "Comment your role + city, we reply with 3 open roles". Replies must contain the actual information, be varied, and be paced (Meta's [spam standard](https://transparency.meta.com/policies/community-standards/spam/) lists engaging "at very high frequencies" and repetitive content as spam signals). Replying to comments is associated with about 21% higher engagement in Buffer's fixed-effects study of 700K+ Instagram posts (correlational; [Buffer](https://buffer.com/resources/replying-to-comments-boosts-engagement/)).
6. **Count-sharing** ("What's your application count this season?"), an open-ended question Instagram explicitly endorses.
7. **Series cliffhangers**, only when part 2 is already scheduled ("Still Open, week 3").
8. **Implicit sends** ("for whoever is applying to quant this week"). Keep explicit "send this to…" lines in an A/B holdout, because Instagram's 2024 wording covers explicit share asks.

**Build now, switch on later:** comment-keyword → DM (§6.13).

**Never:** "comment YES", "tag 3 friends", "like if", "share to claim this energy", fake scarcity, inflated or estimated pay presented as posted pay, invented first-person stories, reposted screenshots, giveaways.

---

## 8. Did any faceless career or coding page grow to 100k+ on Instagram in 2024-2026, and how fast?

**Direct answer: in the CS-career / job-search niche itself, I could not verify one.** I found no faceless English-language career or job-search Instagram page with a documented 0-to-100K run inside 2024-2026. Trackers that would show follower histories (Social Blade, HypeAuditor, Favikon, the Wayback Machine) were blocked.

**Verified or partly verified cases in adjacent niches:**

| Page | Niche | What is verified | Growth speed | Engine | Conf. |
|---|---|---|---|---|---|
| **God of Prompt** | AI prompts (brand-led; face status not confirmed) | 395,023 IG on Dec 1 2026; +53K in 30 days | **~100K in ~3 months** (X post dated 2025-11-12), **200K by 2026-02-12** (X post), ~395K by Dec 2026: roughly 0 → 100K in a quarter, then +100K per quarter | Comment-keyword DMs on every top post; an existing X audience; daily posting | Medium-Low (milestones self-reported) |
| **Evolving.ai** | AI/tech news, team-run, faceless | 4,965,852 IG (Dec 2 2026); +81K / 30 d; company founded 2023 | Founded 2023 to about 5M by late 2026; tracker chart suggests about +1.4M in the last year (axis only) | Breaking-news speed, 8.6 posts a week, broad tech/gaming news, newsletter | Medium-Low (curve) |
| **ByteByteGo** | System-design diagrams, faceless | 582,745 IG; posts with 73K and 33K likes in 2024 | Launch date and curve unknown; +43K in the last 90 days with little new posting | Saveable diagrams from a brand with a 1M+ newsletter and 1.44M YouTube | Medium (size) |
| **AI Innovator** | AI gadget clips, faceless | 314,333 IG; +26K / 30 d | Unknown before 2026 | Curiosity clips; engagement 0.1% | Medium |
| **@freshercareers.in / @instalowongan** | Job alerts (India / Indonesia) | 476.2K (Dec 2026) and 1.2M (Jul 2026) | Unknown | Job-listing demand in large markets | Low-Medium |
| **Corporate Millennial Anxiety** | Office memes, faceless, partly reposts | 294.2K (Dec 2026); 123.1K average reel views | 10K in two weeks after starting Dec 2020 (creator interview); outside the window | Relatable humor; reposts | Medium / Low |

**Face-led, for comparison:** allenvert went from about 73K to 205K on Instagram in about a year, +110K in 30 days (Nov 2026), on a pay reveal plus comment-keyword resource posts. Computer Guy reached 800K+ across TikTok and Instagram in H1 2026 with one bit.

**Unverified vendor claims (do not plan on them):** courses promising "100K in 40 days" ([Udemy](https://www.udemy.com/course/faceless-instagram-ai-masterclass/)) and repost-page case studies ([Modern Creator](https://moderncreator.app/2026-09-15-winning-corner-how-i-grew-a-faceless-instagram-page-to-100k-followers-nobody-teaches-this)).

**What this means for @careerstacked (inference):** 100K in 12 months is *possible* for a faceless page in 2025-2026; God of Prompt shows a quarter-to-100K pace. But the fast cases ran on DM lead magnets, breaking-news speed at high volume, or an audience imported from another platform, and none started as a 7-follower automated account with a synthetic voice. The realistic path is a **"data + games + humor" faceless brand**: Levels.fyi-grade numbers presented as games and rankings, Evolving-grade speed on openings, a mascot-led meme line, the public-reply funnel now, and the DM funnel the day it can be switched on.

---

## 9. Monetization reality in this niche

- **Platform payouts are tiny.** Salary Transparent Street, 2025, from its own report (Jan 13 2026):
  - About $1.2M from brand partnerships, roughly 97% of revenue.
  - Platform payouts about $37K in total: TikTok $17,294, Facebook $8,466, Snapchat $8,081, YouTube $3,590. **Instagram, LinkedIn and Threads: $0**, on 108M Instagram views.
  - Pricing: $5K for small nonprofit collaborations, **$10K-25K per one-off branded video**, more than $40K with exclusivity and usage rights. **[High]** ([beehiiv](https://salarytransparentstreet.beehiiv.com/p/how-much-did-we-make-in-2025))
- **Sponsored posts underperform organically** in the radar (median ratio 0.1-0.3 across 29 sponsored posts), so pace sponsorships.
- **How faceless or brand-led pages monetize:** God of Prompt offers paid comment-to-DM "Lead-Gen Collab" campaigns to other brands ([Collabstr listing](https://collabstr.com/godofprompt), seen in search results; the page itself was blocked); Evolving.ai runs a newsletter and sponsored posts (e.g. #higgsfieldpartner); Wonsulting's top posts send viewers to its own AI job tools ("Comment AUTOAPPLY and I'll send the tool…").
- **Fit for @careerstacked:**
  - Grow an owned audience from day one: the jobs page plus a newsletter (free tiers).
  - Approach career-tool and interview-prep sponsors after roughly 10K engaged followers.
  - Brand trust is the asset; never compromise data accuracy for a sponsor.

---

## 10. Seasonal calendar (niche beats the planner can schedule)

| When | Beat | Formats |
|---|---|---|
| **Dec (now)** | Offer deadlines, finals, rejections; **Levels.fyi end-of-year report** (expected in December; not out as of Dec 9); "Wrapped" season; summer internships 80%+ closed | Recruiting Wrapped memes; pay countdowns from the new report; Still-Open tracker; Myth vs Data |
| Jan | Last summer pushes; spring and off-season roles | Still-Open tracker; just-opened alerts |
| Feb | NY Fed by-major update (Feb 4 in 2026); NACE winter salary survey | Contrarian questions; Myth vs Data |
| Mar-May | H-1B lottery season; graduation; "class of" reports (Handshake); "cooked" press | Data questions; offer dilemmas |
| Jun | SignalFire State of Talent (Jun 22 in 2026) | Contrarian question + data |
| Jul-Sep | **Next summer's internships open** (Google 2027 SWE apps opened by Jul 20 2026, per zero2sudo); Simplify lists reset; Stanford Canaries update (Aug 12 in 2026) | Just-opened alerts at maximum frequency; Guess the Pay |
| Sep-Nov | Career fairs, OAs, interviews; layoff news | OA memes; code puzzles; interview polls |

---

## 11. Recommendations for the repo (in order)

1. **Make Guess the Pay the flagship daily series**, with a native poll, a reveal at the end, the source line on screen, and the public-reply funnel in comments.
2. **Add the closing tracker and the marquee just-opened fast path.** Compute open and closed shares from Simplify's active and inactive lists (credit and link; no table copying; there is no license file) and from own ingestion. Post marquee openings within hours of first-seen. One program per reel.
3. **Add the humor line:** mascot POV memes from a curated library, Instagram music via the Audio API, no voice. About 1 in 4 posts.
4. **Add the "Data Says" lines:** contrarian questions and Myth vs Data, with a poll and the citation in the caption's first lines. Keep a caveat field mandatory in the content schema.
5. **Keep and grow search hacks**, the account's only proven format; gate each hack on an automated check.
6. **Cap volume at the number of genuinely fresh, high-quality items per day** (likely 2-3) until a format clears the skip-rate gate in `diag_creative.md` §2.10. No large account in the niche posts 5 a day, and the account's own data shows repeats and generated fillers lose reach. This is a judgment call; A/B it.
7. **Build the DM funnel dormant** with an auto-enable check (scope present, test private reply succeeds). Never promise a DM before that.
8. **Name the series** ("Pay Check #N", "Still Open: week N", "Myth or Data #N", "OA of the Week"). Recurring identity is how faceless pages become followable.
9. **Stay on niche:** SWE, AI, data and quant only. Drop design or unrelated internships, which muddy the topic classifier.
10. **Monetization prep:** newsletter capture on the jobs page; sponsor kit at about 10K followers.

---

## 12. Open questions

- Does the public-reply funnel ("comment a company, we reply with its pay") lift comments without triggering spam or engagement-bait treatment? It needs a paced live test.
- Do native polls or comment prompts lift non-follower reach, or only engagement? No public data; the feature is about three months old.
- Will the owner grant `instagram_manage_messages` and switch DM access on? That decides whether the niche's top mechanic becomes available, and Advanced Access may also be required.
- What licence governs Simplify's lists? There is no license file in the repo; computing and citing aggregates seems safe, but this is not legal advice.
- Could not verify: the size of TikTok's @swe_jobs; the launch dates and growth curves of ByteByteGo's and Evolving.ai's Instagram accounts; whether God of Prompt and Simplify's 2024 memes show faces; the exact Handshake CS-pessimism figures from the primary report; Interview Query's page (rate-limited, numbers taken from a search summary).
- Is there an unserved gap for a US faceless "CS major problems" page, or did such pages fail? I found none with verifiable size.

---

## 13. Sources (all cited inline above)

**Platform and policy**
- https://techcrunch.com/2026/04/30/instagram-restricts-reach-of-content-aggregators-in-new-crackdown/
- https://www.socialmediatoday.com/news/instagram-clarifies-advice-single-word-ctas-longer-reels/718151/
- https://developers.facebook.com/documentation/instagram-platform/content-publishing/caption-add-ons
- https://developers.facebook.com/documentation/instagram-platform/content-publishing/audio-api
- https://developers.facebook.com/docs/instagram-platform/private-replies/
- https://uppbeat.io/blog/creator-news/whats-working-on-instagram-right-now-carousels-and-sends-says-adam-mosseri
- https://techcrunch.com/2026/12/02/instagram-cracks-down-on-undisclosed-realistic-ai-generated-content/
- https://buffer.com/resources/replying-to-comments-boosts-engagement/
- https://transparency.meta.com/policies/community-standards/spam/

**Accounts and trackers**
- https://creatordb.app/creatorstats/jerryjhlee/
- https://creatordb.app/creatorstats/wonsulting/
- https://creatordb.app/creatorstats/salarytransparentstreet/
- https://creatordb.app/creatorstats/allenvert/
- https://creatordb.app/creatorstats/corporate.bro
- https://www.worklife.news/?p=30447
- https://creatordb.app/creatorstats/evolvingai/
- https://linkedin.com/company/evolving-ai
- https://creatordb.app/creatorstats/godofprompt/
- https://blockchainnews.azurewebsites.net/ainews/ai-content-surges-on-instagram-god-of-prompt-nears-100k-followers-in-3-months
- https://blockchainnews.azurewebsites.net/ainews/instagram-creator-growth-playbook-for-ai-brands-5-data-backed-tactics-to-scale-to-200k-followers
- https://twitter.com/godofprompt/status/1988694508591280518
- https://x.com/godofprompt/status/2021748610245759152
- https://collabstr.com/godofprompt (search result only; the page was blocked)
- https://creatordb.app/creatorstats/bytebytego/
- https://creatordb.app/creatorstats/ai.innovator
- https://creatordb.app/creatorstats/theartificialintelligence/
- https://creatordb.app/creatorstats/ezsnippet/
- https://creatordb.app/creatorstats/coding/
- https://creatordb.app/creatorstats/codebullet/
- https://creatordb.app/creatorstats/neetcodeio/
- https://vidiq.com/youtube-stats/channel/@fireship/
- https://developereducators.com/channel/brocodez/
- https://sponsorradar.com/channels/brocodez
- https://developereducators.com/channel/neetcode/
- https://qoruz.com/freshercareers.in/instagram
- https://qoruz.com/instalowongan/instagram
- https://qoruz.com/jobs.for.engineers/instagram
- https://qoruz.com/@corporate_millennial_memes/instagram
- https://qoruz.com/codewith_random/instagram
- https://qoruz.com/coding_.master/instagram-statistics-analytics-contact-details
- https://2.boredpanda.com/funny-corporate-millennial-anxiety-memes
- https://boredpanda.com/funny-corporate-millennial-jokes
- https://www.aol.com/lifestyle/75-spot-memes-accurately-sum-061302778.html
- https://2.boredpanda.com/the-aussie-corporate-instagram
- https://knowyourmeme.com/editorials/interviews/interview-the-computer-guy-julius-mondragon-on-his-viral-programming-bit-favorite-reactions-inspirations-and-more
- https://dnyuz.com/?p=194008
- https://goodfest.westfield.com/2026/06/i-spent-a-day-with-the-computah-guy-whos-going-viral-on-tiktok/
- https://www.stevens.edu/news/built-from-scratch
- https://blog.hubspot.com/marketing/duolingo-unhinged-content
- https://www.fastcompany.com/91313082/duolingo-dead-duo-owl-social-media-campaign
- https://thehiveindex.com/communities/r-csmajors/
- https://thehiveindex.com/communities/r-cscareerquestions/
- https://t.me/s/pythonclcoding?after=4450
- https://fluxnote.io/guides/reddit-story-narration-youtube-channel-guide
- https://sigcse2026.sigcse.org/details/sigcse-ts-2026-Papers/57/Navigating-Computing-Careers-TikTok-s-Potential-Role-as-an-Informal-Resource

**Trends and press**
- https://finance.yahoo.com/technology/ai/articles/us-college-grads-sadly-showcase-203700793.html
- https://www.boston.com/news/national-news/2025/08/11/goodbye-165000-tech-jobs-student-coders-seek-work-at-chipotle/
- https://fastcompany.co.za/work-life/2025-07-11-gen-zers-are-posting-what-it-is-like-to-be-unemployed-on-tiktok
- https://www.ypulse.com/newsfeed/2025/07/14/gen-z-is-going-viral-for-their-unemployment-era-on-tiktok/
- https://finance.yahoo.com/sectors/technology/articles/class-2026-cooked-084504218.html
- https://americanbazaaronline.com/2026/04/10/viral-5-8-placement-claim-at-stanford-university-debunked-478704/
- https://zety.com/blog/gen-z-misinfluence-report
- https://imagine.jhu.edu/blog/2025/12/16/hopkins-recruiting-wrapped-your-year-in-hiring-2025/

**Data for content**
- https://www.levels.fyi/internships/
- https://www.levels.fyi/leaderboard/Software-Engineer/Entry-Level-Engineer/country/United-States/
- https://www.levels.fyi/t/software-engineer/levels/entry-level/locations/san-francisco-usa
- https://www.levels.fyi/2025/
- https://www.signalfire.com/blog/signalfire-state-of-talent-report-2026
- https://digitaleconomy.stanford.edu/news/canariesaug26/
- https://www.newyorkfed.org/research/college-labor-market
- https://e.vnexpress.net/news/tech/tech-news/us-s-computer-engineering-grads-post-second-highest-unemployment-rate-5048192.html
- https://e.vnexpress.net/news/tech/tech-news/us-s-computer-science-grads-face-5th-highest-unemployment-rate-5048578.html
- https://fortune.com/2026/02/26/computer-science-class-of-2026-graduates-job-prospects-high-salaries-gen-z-career-advice-new-report/
- https://hechingerreport.org/what-its-like-to-enter-the-job-market-in-the-middle-of-an-ai-revolution/
- https://www.educations.com/higher-education-news/internship-trend-statistics-you-should-know
- https://careercenter.wesleyan.edu/blog/2026/05/01/ai-and-the-workforce-ahead-handshake-network-trends/
- https://careerservices.cwu.edu/blog/2026/02/06/what-2025-taught-us-about-the-labor-market/
- https://www.insidehighered.com/node/217246
- https://joinhandshake.com/network-trends
- https://www.interviewquery.com/p/ai-in-technical-interviews-2026-data
- https://techspot.com/news/114391-anthropic-manager-drops-coding-interviews-after-realizing-claude
- https://futurism.com/future-society/2026-tech-layoffs-surpass-2025
- https://www.techrepublic.com/article/news-tech-layoffs-2026-companies-cutting-jobs/
- https://nerdwallet.com/finance/learn/tech-layoffs
- https://oiss.yale.edu/node/8018
- https://budgetmodel.wharton.upenn.edu/p/2026-08-03-effects-of-the-new-100000-fee-and-wage-weighted-lottery-on-the-h-1b-visa/
- https://raw.githubusercontent.com/SimplifyJobs/Summer2027-Internships/dev/README.md
- https://raw.githubusercontent.com/SimplifyJobs/Summer2027-Internships/dev/README-Inactive.md
- https://raw.githubusercontent.com/SimplifyJobs/New-Grad-Positions/dev/README.md

**Monetization**
- https://salarytransparentstreet.beehiiv.com/p/how-much-did-we-make-in-2025

**Vendor claims (unverified)**
- https://www.udemy.com/course/faceless-instagram-ai-masterclass/
- https://moderncreator.app/2026-09-15-winning-corner-how-i-grew-a-faceless-instagram-page-to-100k-followers-nobody-teaches-this

**Internal**
- `docs/research/diag_data.md` (§8 competitor radar, §11 conclusions)
- `docs/research/diag_creative.md`
- `docs/research/res_algorithm.md`
- `docs/research/res_engagement.md`
- `docs/research/token_capabilities.md`
- `scratch/analysis/prod_copy.db` (`trend_posts`, read-only)
