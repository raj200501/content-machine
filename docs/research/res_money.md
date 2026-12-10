# @careerstacked: growth math, monetization and cross-posting

**Research report, 2026-12-09.** Role: creator-economy analyst.

**Scope.** Three questions:
1. Can a faceless, automated CS-career account reach 100k Instagram followers in 12 months, and what would have to be true?
2. How does such an account make money in 2026–2027, at each follower milestone?
3. Is cross-posting to YouTube Shorts and TikTok worth it, and can it be automated for free?

**Inputs.**
- Sibling reports in the scratchpad: `diag_data.md`, `diag_creative.md`, `res_algorithm.md`, `res_niche.md`, `res_engagement.md`, `token_capabilities.md`.
- About 75 web searches and 65 page fetches. The most load-bearing rules were re-checked live today: YouTube YPP 2027, YouTube Data API revisions, Meta Creator Fast Track, and Mosseri on creator pay.
- Model code, all reproducible with `python3 -I <script>`:
  - `docs/research/scripts/money_growth_model.py`
  - Its output: `docs/research/scripts/money_growth_model_out.json`
  - `docs/research/scripts/money_yt_model.py`

**Confidence labels.**

| Label | Meaning |
|---|---|
| **[High]** | Primary source (platform docs, help pages, official announcements) or plain arithmetic. |
| **[Medium]** | Large vendor datasets or reputable secondary reporting. |
| **[Low]** | Vendor blogs, self-reported case studies, single anecdotes, search-result summaries, or my own assumptions. |
| **Assumption** | An input I chose. It is not a measured fact. |

Nothing under `/home/user/content-machine` was modified.

---

## 0. Bottom line

1. **Status quo means about 80 followers by December 2027.** Today each reel reaches about 89 accounts and converts at 0.6 follows per 1,000 reach (7 followers from 11,669 reach). At that rate the account gains about 80 followers a year. 100k in 12 months needs about 274 net follows a day. **[High, arithmetic on own data]**

2. **The reach required is very large.** 100k net needs about 109M reach at 1 follow per 1k reach, 36M at 3, or 22M at 5. At 3 per 1k that equals about 24 reels of 1.5M reach, or about 145 reels of 250k. **[High, arithmetic]**

3. **Base rates are poor.**
   - In a panel of 12.3M accounts with at least 1K followers, the median 1K–10K account grew 0.19% in 30 days. Only 0.13% of accounts gained 50% or more in about six weeks.
   - The 100k path in my model needs +40% to +140% a month for five months in a row.
   - Only 21% of accounts under 10K followers grew at all in Metricool's 2026 data, and Reels reach fell 35% year on year.
   - **[Medium]** ([Virev](https://virev.ai/blog/instagram-follower-growth-rate), [Metricool](https://metricool.com/press-release-instagram-study-2026/), [SMT/Metricool](https://www.socialmediatoday.com/press-release/20251209-instagram-reels-decline-youtube-views-increase-competition-surges-on-link))

4. **Model outcomes (§3).** The model mixes reach tiers and runs a Monte Carlo.

   | Scenario | Followers, Dec 2027 | What it assumes |
   |---|---|---|
   | Base | about 1.5k | The fixes bring the account up to small-account benchmarks. |
   | Good | about 12.5k | Top-quartile execution. P(≥10k) is 67% inside this scenario. |
   | Breakout | about 65k | About 41 reels of 100k+ reach in the year, 6 of them over 1M. |
   | 100k path A | about 109k | Breakout virality plus 5 follows per 1k reach. |
   | 100k path B | about 119k | Twice breakout virality. |

5. **My honest odds by December 2027** (scenario weights are my judgment):
   - At least 1k followers: about 70%.
   - At least 10k: about 25%.
   - 100k: about 2%, plausible range 1–5%.

   No verified faceless CS-career page went from 0 to 100k in 2024–2026. The fast faceless growers used comment-keyword DM funnels, breaking-news speed, reposted viral clips, or an existing audience elsewhere ([res_niche.md](docs/research/res_niche.md)). **[Medium]**

6. **Retention and conversion are the gates.**
   - Median skip rate must fall from 82% to 65% or less by March 2027, and to 55–60% or less by mid-year.
   - Follows per 1k reach must rise from 0.6 to at least 1.5 by March, and to 3–5 for the 100k path.
   - At least one reel a month should reach 100k by June.
   - **Pivot rule:** if at the end of March skip is still above 70% and fewer than 10% of reels pass 1k reach, change the creative approach and re-scope the goal.

7. **Instagram pays almost nothing directly.**
   - Gifts pay $0.01 per star. Subscriptions start around 10k followers. Bonuses are invite-only.
   - Mosseri calls Instagram's small payment schemes "historically cost-negative" ([SMT, Nov 4 2026](https://www.socialmediatoday.com/news/instagram-tries-to-entice-long-form-creators/873820/)).
   - Salary Transparent Street, the largest career-content brand found, made $0 from Instagram on 108M views. About 97% of its roughly $1.2M 2025 revenue came from brands ([STS](https://salarytransparentstreet.beehiiv.com/p/how-much-did-we-make-in-2025)). **[High]**

8. **Brand deals are the money.**
   - List prices: about $200–500 per post at 1–10k followers, $800–2,500 at 10–100k, and $2,500–10,000+ at 100k+ ([Later](https://later.com/blog/influencer-pricing-benchmarks-the-complete-2026-guide/)). The median nano Reel is $250 ([Aspire](https://www.aspire.io/blog/how-much-do-instagram-influencers-charge-for-sponsored-posts)).
   - A faceless page should expect pricing on views rather than followers. My estimate is about $100–500 per reel at 10k, $300–1,500 at 50k, and $500–2,500 at 100k. **[Low–Medium]**

9. **Facebook Creator Fast Track is the largest guaranteed payout,** but it has a trap.
   - It pays $100–450 a month at 20k followers and $1,000 a month at 100k, for three months.
   - It requires that you "have not posted 6 Facebook reels in the past 180 days" ([Meta](https://creators.facebook.com/creator-fast-track)).
   - So Facebook cross-posting should stay dormant until the application. **[High]**

10. **Affiliates fit the niche but stay small without DMs.**
    - Good programs: Aced (formerly Exponent) 20% recurring, Educative 20%, DesignGurus 20%, CodeCrafters 60% (invite-only), Coursera 15–45%, Huntr, and Jobscan.
    - A bio-link page probably converts only about 0.01–0.06% of reach into visits. Even at breakout reach, affiliates earn tens to low hundreds of dollars a month. A comment-keyword DM funnel would raise this substantially, but it needs messaging permission. **[Low]**

11. **Owned audience and the jobs page.**
    - Kit Free (up to 10k subscribers, with API) is the right free newsletter. beehiiv's create-post API needs a top-tier plan.
    - The github.io jobs page cannot carry AdSense, because AdSense needs a root domain. GitHub Pages also forbids running an online business on it. **[High]**

12. **YouTube Shorts is the cross-post worth building.**
    - Small channels average far more views per Short than per Reel.
    - Since **2 Nov 2026**, unverified API projects can publish public uploads, which cost about 100 quota units each ([revision history](https://developers.google.com/youtube/data/revision_history)).
    - One owner consent, with the OAuth app set to "In production", gives free automation plus retention-curve analytics. **[High]**

13. **YouTube will not pay meaningfully in 2027.**
    - From **1 Feb 2027**, new YPP applicants need 20M Shorts views in 90 days (or 8,000 watch hours) plus 1k subscribers.
    - Earning from the Shorts pool requires keeping 10M views per 90 days ([YouTube Help](https://support.google.com/youtube/answer/12843009)). Even the breakout case misses this.
    - Mass-produced AI channels face channel-level enforcement. **[High]**

14. **TikTok has no free official route to public auto-posting on your own account.** Unaudited apps can only post privately, and the audit rejects own-account upload tools ([TikTok](https://developers.tiktok.com/docs/en/content-sharing-guidelines)). The Buffer free API is a workaround worth a live test, not a priority. **[High / Medium]**

15. **Existential dependency.** The Meta token's data access expires **2027-02-05**. If the owner does not re-authorize before then, publishing stops and every scenario collapses ([token_capabilities.md](docs/research/token_capabilities.md)). **[High]**

---

## 1. Starting point

All figures come from the sibling diagnostics, mainly [`diag_data.md`](docs/research/diag_data.md) and [`token_capabilities.md`](docs/research/token_capabilities.md).

**Size and reach.**
- About 136 posts and 7 followers.
- Reels: mean reach 89, median 94, max 173. Carousels reach about 1.
- Summed reach is about 372 a day overall and about 253 a day in December. Reach is declining at about 1.1–1.7 a day, driven by repeated and Gemini-generated items.

**Retention.**
- Mean skip rate 82.2% (benchmark for 1–5K accounts: 65.5%).
- Average watch time 2.47 s (Metricool average: 8.5 s).

**Engagement per 1k reach.**
- Likes 5.83, saves 5.66, shares 4.12, comments **0**.
- Follows **0.60** (7 followers from 11,669 reach).

**Cadence.** About 5 reels a day, which is roughly 35 a week. The niche's large accounts post 3–9 times a week ([res_niche.md §1](docs/research/res_niche.md)).

**Permissions.**
- Granted: `instagram_basic`, `instagram_content_publish`, `instagram_manage_comments`, `instagram_manage_insights`, `pages_read_engagement`, `pages_show_list`, `business_management`.
- **Not granted:** `instagram_manage_messages`, `pages_messaging`, `pages_manage_posts`.
- Data access expires **2027-02-05**.

**Unlocks ahead.**
- At 100 followers: `follower_demographics` and `follows_and_unfollows`.
- At about 200 followers: Trial Reels via `trial_params` ([res_algorithm.md](docs/research/res_algorithm.md)).

---

## 2. Base rates: how often accounts grow, and how fast

### 2.1 Follower-growth distribution (Virev, 12.3M accounts) [Medium]

Virev read 12,298,836 public accounts with at least 1K followers twice, between Oct 4 and Nov 15 2026 ([Virev](https://virev.ai/blog/instagram-follower-growth-rate)).

| Tier | Median growth per 30 days | Top 25% | Top 10% | Accounts in tier |
|---|---|---|---|---|
| 1K–10K | +0.19% (36.7% shrank) | +0.99% | +2.70% | 7.58M |
| 10K–50K | −0.05% | n/a | +3.77% | 3.30M |
| 50K–100K | n/a | n/a | n/a | 634K |
| 100K–500K | n/a | n/a | +3.16% | 638K |
| 500K–1M | n/a | n/a | n/a | 82K |
| 1M+ | n/a | n/a | n/a | 60K |

**Tails over the read window.**
- 1.3% of accounts gained 10% or more.
- 0.5% gained 20% or more.
- 0.13% gained 50% or more.

**Context.** Virev cites a separate study of 398,788,557 accounts in which 71.1% have fewer than 1,000 followers. Statista/HypeAuditor (2023 data) puts 1K–10K accounts at 76.86% of "influencers", 50K–500K at 4.56%, and over 1M at 0.16% ([Statista](https://statista.com/statistics/1250578/distribution-instagram-influencers-by-number-of-followers-worldwide)).

**What this means.** The 100k path needs month-on-month gains of +136%, +101%, +73%, +59% and +41% from April to August 2027 (path A, §3.4). Each of those months is in the top ~0.1–0.5% of Virev's distribution, five times running. These are unconditional base rates over all accounts, most of which are not trying to grow, so a well-run account does better. The direction of the conclusion still holds. **[Medium]**

### 2.2 Small accounts are flat or shrinking [Medium]

**Metricool Instagram study** (24.4M posts from 375K accounts, Jun 16 2026; [Metricool](https://metricool.com/press-release-instagram-study-2026/)):
- Only **21%** of accounts under 10K followers grew.
- Reels average watch time is **8.5 s**.
- Posts with hashtags got 31.7% fewer views.
- Posts with comment CTAs got +202.78% comments.

**Metricool 2026 social study** (1,059,949 accounts; [SMT, Dec 2025](https://www.socialmediatoday.com/press-release/20251209-instagram-reels-decline-youtube-views-increase-competition-surges-on-link)):
- Instagram **Reels reach fell 35% year on year**.
- YouTube views per video rose 30%.
- Facebook reach rose 51%.

### 2.3 Distribution benchmarks by account size [Medium]

**Socialinsider Reels 2026** (9.77M Reels, Jan–Jun 2026; [Socialinsider](https://socialinsider.io/blog/instagram-reels-statistics/)):

| Followers | Skip rate | Reach rate (reach ÷ followers) |
|---|---|---|
| 1–5K | 65.5% | 9.78% (about 8 Reels a month) |
| 5–10K | 65.3% | 7.55% |
| 10–50K | 63.4% | 7.10% |
| 50–100K | 62.6% | 5.60% |
| 100K–1M | 60.5% | 5.00% |

Average views per video, Jan 2025 – Jun 2026, a multi-platform dataset of tens of millions of videos ([Socialinsider](https://www.socialinsider.io/blog/tiktok-vs-reels-vs-shorts/)):

| Followers or subscribers | TikTok | Reels | Shorts |
|---|---|---|---|
| <5K | 350 | 625 | 15,160 |
| 5–10K | 945 | 1,182 | 22,000 |
| 10–50K | 3,240 | 2,745 | 23,200 |
| 50–100K | 9,900 | 6,000 | 28,400 |
| 100K–1M | 34,900 | 18,300 | 58,400 |

2026 engagement rates: TikTok 2.6%, Reels 0.45%, Shorts 0.30%.

These are means, so viral outliers inflate them. For a median view, Virlo's 10,827 Shorts (Oct 2026) show channels under 1K subscribers at a **median of 1,312 views** (p75 1,787). Median views ran 4.94 times the subscriber count ([Virlo](https://virlo.ai/data/youtube-shorts-algorithm)).

**This account against the benchmarks.**
- Its 82% skip rate is 16–17 points worse than the small-account average.
- Its 89 reach per reel is about 7 times below the under-5K Reels mean, though nearer the typical median.
- Hitting the **base** scenario (mean 1,250 reach per reel) means performing like a 5–10K account.
- Hitting the **good** scenario (5,649) means performing like a 50–100K account.
- Hitting the **breakout and 100k** paths (18–34k a reel on average, 28–53k in the second half) means beating the average 100K–1M account (18,300 views).
- Reach counts unique accounts and is lower than views, so these comparisons understate the gap. **[Medium]**

### 2.4 Follow-through: follows per 1,000 views or reach [Low–Medium]

No authoritative benchmark exists. Instagram removed profile-visit and website-click data from the API in January 2025, which makes third-party benchmarks rare ([Socialinsider](https://socialinsider.io/blog/instagram-metrics/), secondary). The documented data points:

| Case | Numbers | Follows per 1k | Source and confidence |
|---|---|---|---|
| @careerstacked, all posts | 7 followers / 11,669 reach | **0.60 per reach** | own data [High] |
| Buffer trial reel | 6 follows / 7,013 views | 0.86 per view | [Buffer](https://buffer.com/resources/instagram-trial-reels/) [Low, n=1] |
| Standalone viral reel (adant.ai) | about 86k views, 3 follows; skip 19.2% | 0.035 | [adant.ai, Nov 2026](https://adant.ai/guides/instagram-reels-views-but-no-followers) [Low] |
| Series reel (adant.ai) | about 86k views, 145 follows; share rate 4.5% | 1.7 | same [Low] |
| @pov_husband (Instagram's own example) | 0 to 2M+ followers on 1.2B views in under a year | about 1.7 per view | [Instagram](https://creators.instagram.com/blog/helping-creators-of-all-sizes-break-through) [Medium; extreme outlier; not faceless] |
| Faceless page (Stan Store case) | 0 to 15K in 30 days on 20 posts; one reel had 614,966 views and 11,634 follows; lifetime about 20 per 1k; skip 24.68% | about 19–20 per view | [Stan Store, Sep 2026](https://stan.store/blog/creator-strategies-case-study/) [Low; vendor; borrowed clips with AI voice] |
| "Faceless rule of thumb" | "1 per 1,000 views" | 1 | same [Low] |
| YouTube Shorts | subscribers per 1k views | 0.5–0.9 / about 1.7 | [WATLAS](https://note.com/kumanomin/n/ne9d51c12a9c4?hl=en), [Ylytic](https://www.ylytic.com/blog/blog-youtube-benchmarks-2026) [Low] |

**How I read the evidence.**
- About 1–2 follows per 1k reach is a realistic "good" level.
- 3–5 is exceptional. It needs series or "part 2" hooks, a clear profile promise and a lead magnet.
- Above 10 means something unusual is happening, such as borrowed viral clips or strong identity content.
- A standalone viral clip can convert at nearly zero (0.035 per 1k), so **reach without a reason to follow is worthless**. The 100k path needs 3–5. **[Low–Medium]**

### 2.5 Case studies: who did and did not reach 100k

**Did (adjacent niches; every case carries caveats).**

| Account | What happened | Mechanism | Caveats |
|---|---|---|---|
| God of Prompt (AI prompts brand) | About 100K in about 3 months (self-reported, X 2025-11-12); 200K by 2026-02-12; 395,023 on 2026-12-01 | Top posts are **comment-keyword DMs** ("FABLE", "CLAUDE" …); 7 posts a week | Self-reported milestones; had an X audience; face status unconfirmed ([CreatorDB](https://creatordb.app/creatorstats/godofprompt/), [X](https://twitter.com/godofprompt/status/1988694508591280518)) [Medium / Low] |
| Evolving.ai | About 5M; company founded 2023 | "🚨 JUST IN" breaking AI news, 8.6 posts a week, newsletter | Team-run; broad tech news ([CreatorDB](https://creatordb.app/creatorstats/evolvingai/)) [Medium] |
| ByteByteGo | 583K on Instagram | Animated system-design diagrams | Built on 1.44M YouTube subscribers and a newsletter ([CreatorDB](https://creatordb.app/creatorstats/bytebytego/)) [Medium] |
| Faceless page in the Stan Store case | 0 to 15K in 30 days, over 20K at 28 posts | ElevenLabs voice over borrowed clips | Vendor case study ([Stan Store](https://stan.store/blog/creator-strategies-case-study/)) [Low] |
| Faceless AI gaming page (Monetag case) | 0 to 100k "in just 2 months", posting 1 reel a day | Faceless AI gaming reels | Ad-network marketing ([Monetag](https://monetag.com/blog/monetag-instagram-10000-case-study/)) [Low] |
| Repost page (Modern Creator) | To 100k | Repost / meme page | Self-promotional ([Modern Creator](https://moderncreator.app/2026-09-15-winning-corner-how-i-grew-a-faceless-instagram-page-to-100k-followers-nobody-teaches-this)) [Low] |
| Anonymous faceless page (Substack, Jun 26 2026) | "Zero to one hundred thousand in a year" | Not visible (paywalled) | Self-reported ([Substack](https://herjourneyrising.substack.com/p/faceless-instagram-growth-strategy)) [Low] |
| Course seller's faceless AI page | Claims Day 1: 30, Day 14: 8.5K, Day 30: 58K, Day 40: 100K | AI faceless reels | Course marketing ([Udemy](https://www.udemy.com/course/faceless-instagram-ai-masterclass/)) [Low] |
| allenvert (**person-led** SWE creator; the same CS niche) | About 73K to 204,651 in about a year; **+110K (+59%) in 30 days** (Nov 2026) | Pay reveal plus **"Comment 'LLM' / 'Python' / 'mac' and I'll send you…"** lead magnets (one got 3,494 comments) | Has a face; shows the mechanic works in this niche ([CreatorDB](https://creatordb.app/creatorstats/allenvert/), via [res_niche.md](docs/research/res_niche.md)) [Medium] |
| Corporate Millennial Anxiety | 294K; 10K in two weeks (2020) | Faceless office memes, partly reposts | Reposting is now penalized ([Qoruz](https://qoruz.com/@corporate_millennial_memes/instagram); [PetaPixel on Apr 2026 originality rules](https://petapixel.com/2026/04/30/new-instagram-policies-target-reposted-content/)) [Medium / Low] |
| @freshercareers.in (India) | 476K; average reel views 226K | Job-alert page | Timeline unknown; very different market ([Qoruz](https://qoruz.com/freshercareers.in/instagram)) [Low–Medium] |

**Did not, or stalled.** Mostly from [res_niche.md](docs/research/res_niche.md) and its CreatorDB and Qoruz sources.
- **Levels.fyi.** Its faceless salary reels have a median of 8 likes (n=30).
- **Simplify.** 45,594 followers; 2025+ posts have a median of 20.5 likes.
- **Wonsulting.** 224K followers but −0.8% over 90 days; its templated news posts have a median of 42.5 likes.
- **theartificialintelligence.** 1.34M followers, flat (−2,140 over 90 days).
- **AI Innovator.** 314K followers at 0.1% engagement.
- **@careerstacked.** 136 posts, 7 followers.

**Pattern.** **No verified faceless CS-career page went from 0 to 100k in 2024–2026.** Reported times to 100k in the self-published stories range from about 40 days to a year, but none is independently verified and survivorship bias is likely. Fast faceless growth depended on at least one of:
- DM lead magnets (God of Prompt, and person-led allenvert in this exact niche; comment-keyword posts beat their own account's baseline 4.3× in the competitor radar, [diag_data.md §8](docs/research/diag_data.md));
- breaking-news speed (Evolving.ai);
- reposted viral content, which Instagram's April 2026 originality rules now penalize;
- an existing audience on another platform (ByteByteGo, God of Prompt).

@careerstacked has none of these yet. The "job alerts first" beat (83% of Summer 2027 SWE internships already closed) is the closest native equivalent to breaking news ([res_niche.md](docs/research/res_niche.md)). **[Medium]**

### 2.6 AI and faceless content: platform tailwinds and headwinds [Medium]

**Lucrative.** A Kapwing study found 21% of the first 500 Shorts shown to a new account were "AI slop". 278 such channels had 63B views and 221M subscribers, earning an estimated $117M a year ([Yahoo/Kapwing](https://www.yahoo.com/news/articles/over-20-videos-shown-youtube-171739997.html), [NetInfluencer](https://www.netinfluencer.com/ai-generated-content-accounts-for-third-of-youtube-shorts-feed-kapwing-research-shows/)).

**Enforced.** In January 2026 YouTube terminated or emptied 16 channels (35M subscribers, 4.7B views) under its inauthentic-content policy. Enforcement is channel-level, and YouTube says it is "not banning AI" ([TNW](https://thenextweb.com/news/youtube-ai-slop-crackdown-faceless-creators-collateral-damage)). TikTok lets users turn AI content down in its "Manage Topics" setting (§6.2).

---

## 3. The 12-month growth model

### 3.1 Method

**Why tiers.** Reel reach is heavy-tailed. An average-based model hides the fact that a handful of hits drive growth. Each reel lands in one of five reach tiers, each with a representative reach. **Assumption.**

| Tier | Range | Representative reach |
|---|---|---|
| T0 | under 1k; test pool only | the scenario's test-pool reach, floored at 10% of followers |
| T1 | 1k–10k | 2,500 |
| T2 | 10k–100k | 25,000 |
| T3 | 100k–1M | 250,000 |
| T4 | 1M and up | 1,500,000 |

The 10% floor stands for follower-driven reach. Socialinsider reach rates run 5–10% of followers.

**Monthly arithmetic.**
- Reach = reels × Σ (tier probability × tier reach).
- New follows = reach × f / 1000, where f is follows per 1k reach.
- Followers = previous followers × (1 − churn) + new follows. Churn is 1.5% a month (1% in the status-quo case). **Assumption.**

**Monte Carlo.** 4,000 runs per scenario. Each reel draws a tier, then a lognormal reach multiplier (σ = 0.5, mean-preserving). Conversion f gets a monthly lognormal shock (σ = 0.3). This captures luck *within* a scenario, not uncertainty *between* scenarios.

**Timeline.** M1 is January 2027 and M12 is December 2027. December 2026 is assumed to be spent shipping the fixes from the sibling reports. The start is 7 followers.

**Limitations.**
- Hit probabilities do not grow with follower count beyond the floor.
- There is no audience saturation, no explicit fatigue from repetition, and no seasonality, although internship-recruiting seasons are real.
- Churn is a guess.

### 3.2 Scenario inputs (all assumptions; ramps are linear, usually M1 → M6)

| Scenario | Reels/day | T0 reach | P(T1) | P(T2) | P(T3) | P(T4) | f per 1k reach | Story |
|---|---|---|---|---|---|---|---|---|
| Status quo | 4.5 | 80 | 0 | 0 | 0 | 0 | 0.6 | December 2026 behaviour continues |
| **Base** | 3 | 150 → 400 | 3% → 15% | 0.2% → 2% | 0 → 0.2% (M3 → M9) | 0 | 0.8 → 1.2 | Fixes bring the account to typical small-account levels (skip about 65%) |
| **Good** | 3 | 200 → 600 | 8% → 30% | 1% → 7% | 0 → 1.2% (M2 → M8) | 0 → 0.2% (M4 → M10) | 1.2 → 2.2 | Top-quartile execution; series formats convert |
| **Breakout** | 3.5 | 300 → 900 | 15% → 40% | 3% → 14% | 0.2% → 4% (M2 → M7) | 0 → 0.8% (M3 → M8) | 1.5 → 3.0 | Top ~1–3%; repeatable formats travel |
| **100k path A** | 3.5 | as breakout | as breakout | as breakout | as breakout | as breakout | **2 → 5 (M1 → M7)** | Breakout virality plus a conversion engine (series, DM lead magnet, profile) |
| **100k path B** | 3.5 | 300 → 1,200 | 15% → 45% | 3% → 20% | 0.2% → 8% | 0 → 1.6% | 1.5 → 3.0 | About twice breakout virality at breakout conversion |

### 3.3 Results

| Scenario | Followers Dec 2027 (deterministic) | Monte Carlo P10 / P50 / P90 | P(≥10k) | P(≥100k) | 12-month reach | Mean reach per reel | Reels ≥100k reach (of which ≥1M) |
|---|---|---|---|---|---|---|---|
| Status quo | **81** | 72 / 81 / 90 | 0 | 0 | 0.13M | 80 | 0 |
| Base | **1,498** | 1,056 / 1,427 / 2,051 | 0 | 0 | 1.37M | 1,250 | 1 (0) |
| Good | **12,504** | 7,730 / 11,683 / 18,440 | 0.67 | 0 | 6.18M | 5,649 | 9 (1) |
| Breakout | **65,156** | 46,644 / 63,141 / 86,506 | 1.00 | 0.02 | 23.6M | 18,500 | 41 (6) |
| 100k path A | **108,863** | 77,481 / 105,362 / 145,013 | 1.00 | **0.58** | 24.2M | 18,969 | 41 (6) |
| 100k path B | **119,003** | 90,649 / 116,103 / 149,035 | 1.00 | **0.78** | 42.9M | 33,578 | 81 (12) |

**Hits dominate.** In the breakout and path A cases, the 41 reels above 100k reach are 3% of output and deliver **73–75% of all reach**. In path B, 81 reels deliver 82%. In the good case, hits supply 57%; in the base case, 18%. The strategy is to make many cheap attempts at a hit and to raise the conversion of each hit.

### 3.4 Monthly follower trajectories (end of month, deterministic)

| Month | Status quo | Base | Good | Breakout | Path A | Path B |
|---|---|---|---|---|---|---|
| M1 Jan 2027 | 14 | 27 | 77 | 311 | 413 | 311 |
| M2 Feb | 20 | 61 | 206 | 768 | 1,047 | 831 |
| M3 Mar | 26 | 118 | 508 | 1,949 | 2,735 | 2,625 |
| M4 Apr | 32 | 203 | 988 | 4,499 | 6,456 | 7,033 |
| M5 May | 39 | 324 | 1,799 | 8,890 | 12,964 | 14,931 |
| M6 Jun | 45 | 476 | 2,935 | 15,113 | 22,384 | 26,374 |
| M7 Jul | 51 | 641 | 4,297 | 22,935 | 35,624 | 40,953 |
| M8 Aug | 57 | 813 | 5,843 | 31,524 | 50,263 | 56,993 |
| M9 Sep | 63 | 985 | 7,412 | 39,808 | 64,508 | 72,383 |
| M10 Oct | 69 | 1,160 | 9,134 | 48,370 | 79,359 | 88,211 |
| M11 Nov | 75 | 1,327 | 10,791 | 56,620 | 93,797 | 103,383 |
| M12 Dec | 81 | 1,498 | 12,504 | 65,156 | 108,863 | 119,003 |

**Monthly reach in the second half.**

| Scenario | Monthly reach | New follows per month |
|---|---|---|
| Base | about 150k | about 190 |
| Good | about 0.75–0.85M | about 1.8k |
| Breakout | about 3M | about 9k |
| Path A | about 3.0–3.3M | about 15–16k |
| Path B | about 5.5M | about 16–17k |

### 3.5 Requirement table: reach needed for 100k net followers in 12 months

Churn adds about 9%, so the target is about 109k gross follows.

| f (follows per 1k reach) | Reach needed per year | Per day | Per reel at 3/day | Equivalent: reels of 1.5M reach | Equivalent: reels of 250k reach |
|---|---|---|---|---|---|
| 0.6 (today) | 181.7M | 497,717 | 165,906 | 121 | 727 |
| 1 | 109.0M | 298,630 | 99,543 | 73 | 436 |
| 2 | 54.5M | 149,315 | 49,772 | 36 | 218 |
| 3 | 36.3M | 99,543 | 33,181 | 24 | 145 |
| 5 | 21.8M | 59,726 | 19,909 | 15 | 87 |
| 10 | 10.9M | 29,863 | 9,954 | 7 | 44 |
| 20 | 5.5M | 14,932 | 4,977 | 4 | 22 |

These are full-year averages. Growth is back-loaded, so second-half reach must run well above them. **Doubling conversion has the same effect as doubling reach**, which is why conversion work (series, profile, lead magnet) matters as much as virality. **[High, arithmetic]**

### 3.6 What must be true for 100k by December 2027

1. **Publishing never stops.**
   - The owner re-authorizes the Meta token before **2027-02-05**.
   - No multi-day outages. Every missing month costs about 10–15k followers at the end on path A.
2. **Retention moves from bad to excellent.**
   - Median skip at or below 55–60% by mid-2027, against 82% now and 60.5–65.5% for the averages in §2.3.
   - The best tenth of reels near the 20–25% skip seen on documented viral faceless reels: 24.68% in the Stan Store case and 19.2% in adant.ai's ([Stan Store](https://stan.store/blog/creator-strategies-case-study/), [adant.ai](https://adant.ai/guides/instagram-reels-views-but-no-followers)). **[Low, anecdotes]**
   - Average watch time well above Metricool's 8.5 s average.
3. **Distribution like a much larger account.** From about June onward:
   - About 58% of reels clear 1k reach and about 18–19% clear 10k.
   - **4–5 reels a month clear 100k**, and **about one reel every one to two months clears 1M** (path A). Path B needs twice that.
   - Mean second-half reach of about 20–30k per reel, above the average 100K–1M account (18,300 views).
4. **Conversion of 3–5 follows per 1k reach,** 5–8 times today's rate.
   - Even @pov_husband converted about 1.7 per 1k views, so 5 is exceptional.
   - It needs series and "part 2" formats, a clear profile promise ("internships the day they open"), pinned posts that sell the follow, and ideally a comment-keyword lead magnet. The lead magnet needs `instagram_manage_messages` and the owner to turn DMs on ([res_engagement.md](docs/research/res_engagement.md)).
5. **Volume without repetition.**
   - About 3–3.5 fresh, non-duplicated reels a day, so about 1,100–1,300 in the year, with none of the near-duplicate items that drove December's decline.
   - Or fewer, better reels. The niche's winners post 3–9 a week. At about 1 a day, each reel needs about three times the model's hit rates.
6. **Probably an accelerant beyond organic reels.** Options:
   - the DM lead magnet;
   - collabs with larger accounts (research says only the *smaller* account benefits, which here is us; [JDSMM 2026](https://ideas.repec.org/a/aza/jdsmm0/y2026v13i4p363-376.html));
   - a second platform (YouTube Shorts, §6.1).

### 3.7 Honest probability (judgment, not data)

| Scenario family | My weight | P(≥1k) within | P(≥10k) within | P(≥100k) within |
|---|---|---|---|---|
| Status quo (fixes do not move reach materially) | 25% | 0 | 0 | 0 |
| Base | 40% | about 95% | 0 | 0 |
| Good | 23% | 100% | 67% | 0 |
| Breakout | 10% | 100% | 100% | 2% |
| 100k path (A or B) | 2% | 100% | 100% | 58–78% |
| **Weighted** | | **about 70%** | **about 25%** | **about 2% (range 1–5%)** |

The weights reflect three things:
- The base rates in §2.
- The fact that no verified faceless CS-career page went 0 → 100k in 2024–2026.
- The current 82% skip rate and zero comments.

Better retention data after the fixes should update them quickly. Two months of post-fix skip and conversion data will tell more than any benchmark. **[Low, judgment]**

### 3.8 Sensitivity

- **Conversion (f).** Path A and breakout have identical reach. Raising f from 1.5→3 to 2→5 moves the result from 65k to 109k.
- **Hit frequency.** Doubling the T2–T4 probabilities (path B) gives 119k even at breakout conversion.
- **Volume.** Reach and follows scale linearly with reels per day at fixed hit rates. Volume only helps if extra reels are as good as the rest. December's evidence says extra volume was made of repeats and lowered quality.
- **Churn.** 1.5% a month costs about 8–10% of the final count.
- **Delay.** On path A, each month's slip in reaching breakout-level performance costs about 15k followers at year end.

---

## 4. Leading indicators and monthly gates

Everything below can be measured from insights the account already has. Before writing to the public `state` branch, store only counts and IDs: no commenter names and no comment text, per [CONTRACTS.md](docs/research/CONTRACTS.md).

**Measurement sources.**
- Per-reel skip rate, average watch time, views, reach, shares and saves come from reel insights. Fixing the carousel-downgrade bug ([diag_data.md §1](docs/research/diag_data.md)) is a prerequisite.
- Follows per 1k reach comes from daily `follower_count` deltas divided by summed reach, and from `follows_and_unfollows` once the account has 100 followers.

### 4.1 Monthly gates (scenario-consistent; "Now" is December 2026)

| Metric | Now | M1 Jan | M2 Feb | M3 Mar | M6 Jun | 100k path by M6 |
|---|---|---|---|---|---|---|
| Median skip rate | 82% | ≤75% | ≤70% | **≤65%** | ≤55–60% | ≤50–55% |
| Best-decile skip rate | about 62–66% (2 reels) | ≤60% | ≤50% | ≤40% | ≤30% | ≤25% [Low] |
| Average watch time | 2.47 s | ≥4 s | ≥5 s | ≥6–8 s | ≥8.5 s | ≥10 s and ≥45% of runtime |
| Shares (sends) per reach | 0.41% | ≥0.5% | ≥0.7% | **≥1%** | ≥1.5% | ≥2% |
| Saves per reach | 0.57% | n/a | n/a | ≥1% | ≥1% | ≥1.5% |
| Comments per 1k reach | 0 | ≥0.5 | ≥1 | ≥2 | ≥2 | ≥3 |
| **Follows per 1k reach** | 0.6 | ≥0.8 | ≥1.0 | **≥1.5** | ≥2.2 (good) / ≥3 (breakout) | **≥4–5** |
| Reels ≥1k reach (share) | 0% (max 173) | ≥3% | ≥6% (base) / 15% (good) / 25% (breakout) | ≥9% / 20% / 33% | ≥17% / 38% / 58% | ≥58% |
| Reels ≥10k reach (share) | 0 | n/a | n/a | ≥1% / 4% / 8% | ≥2% / 8% / 18% | ≥18% |
| Reels ≥100k reach per month | 0 | n/a | n/a | 0 / 0 / 1 | 0 / ≈1 / ≈4 | ≥4 |
| Reels ≥1M reach per month | 0 | n/a | n/a | n/a | 0 / 0.1 / 0.5 | about 0.5–1 |

Where a cell shows three values, they are the base / good / breakout targets.

Supporting benchmarks:
- Skip-rate averages: Socialinsider ([link](https://socialinsider.io/blog/instagram-reels-statistics/)).
- Watch time: Metricool ([link](https://metricool.com/press-release-instagram-study-2026/)).
- Viral-reel skip anecdotes: [Stan Store](https://stan.store/blog/creator-strategies-case-study/), [adant.ai](https://adant.ai/guides/instagram-reels-views-but-no-followers), [Buffer](https://buffer.com/resources/instagram-trial-reels/).

### 4.2 Follower checkpoints (end of month)

| Checkpoint | Base | Good | Breakout | Path A |
|---|---|---|---|---|
| 1k followers | M10 (Oct) | M4–M5 (Apr–May) | M3 (Mar) | M2 (Feb) |
| 10k | not in 2027 | M11 (Nov) | M6 (Jun) | M5 (May) |
| 20k (Fast Track threshold) | n/a | n/a | M7 (Jul) | M6 (Jun) |
| 50k | n/a | n/a | M11 (Nov) | M8 (Aug) |
| 100k | n/a | n/a | not in 2027 | M12 (Dec) |

### 4.3 Decision rules

- **End of January (M1).** If median skip is still above 75%, the hook and first-3-seconds fixes have not landed. Keep iterating on the opening seconds before anything else; nothing downstream matters yet.
- **End of March (M3), the pivot rule.** If skip is above 70% **and** fewer than 10% of reels clear 1k reach, the faceless AI-voice format is not competitive. Options:
  - add a human element, such as a real recorded voice or a recurring character;
  - narrow to the 2–3 formats with the best retention;
  - re-scope the 12-month goal to 10k.
- **End of June (M6).**
  - Under 3k followers: the account is on the base path; plan for 1–2k by year end and invest in owned channels (newsletter, YouTube).
  - 3–10k: good path, so 100k is off the table for 2027. Optimize for monetization at 10–20k.
  - Over 15k: breakout. Prioritize the conversion engine (DMs, series) and the Fast Track timing.
- **Always.** Track the token expiry (2027-02-05) and publishing uptime as a red/green gate.

---

## 5. Monetization

### 5.1 What Instagram pays directly: almost nothing

| Feature | Threshold | Payout | Can it be automated? | Source and confidence |
|---|---|---|---|---|
| **Gifts** (on Reels) | Third parties say 500 followers, 18+, professional account, payout account | $0.01 per star; trivial | Owner enables it in the app | Official pages rendered no detail ([help](https://help.instagram.com/738469380549477)); [Lilach Bullock](https://www.lilachbullock.com/what-are-gifts-on-instagram/) [Low–Medium] |
| **Subscriptions** | 10K+ followers, 18+ (2023 rollout) | Monthly fan subscriptions; weak fit for a faceless free-jobs brand | Partly (content gating is manual) | [TechCrunch, Jul 2023](https://techcrunch.com/2023/07/24/instagram-launching-creator-subscriptions-australia-canada-uk-and-more/); the current official page did not render [Medium–Low] |
| **Bonuses** | Invite-only, some countries | Variable | n/a | [Instagram Help](https://www.facebook.com/help/instagram/331274061770840) [Medium] |
| **Creator Marketplace** | Professional account; Meta decides eligibility. Third parties say about 1k followers (unverified) | Brand discovery; brands can see creator insights through Meta's API | Being listed is passive | [Meta dev docs](https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-facebook-login/creator-marketplace.md), [help](https://www.facebook.com/help/instagram/337707278243327) [Low–Medium] |
| **Amazon affiliate links in Reels and feed** (new, Nov 2026) | Linked Amazon Influencer account | Amazon commissions (physical books 4.5%); up to 30 products per reel; Instagram takes no cut | No API mention, so manual | [TechCrunch, Nov 16 2026](https://techcrunch.com/2026/11/16/instagram-now-lets-creators-add-amazon-affiliate-links-in-reels-and-feed-posts/), [Amazon rates](https://affiliate-program.amazon.com/help/node/topic/GRXPHT8U84RAYDXZ) [High / Medium] |

**Platform stance.**
- Social Media Today reports Mosseri saying platform payments, performance incentives and bonuses are not a revenue driver.
- It quotes Instagram's smaller payment schemes as "historically cost-negative and a losing bet in terms of ROI", and one-off payments as "not a sustainable path" ([SMT, Nov 4 2026](https://www.socialmediatoday.com/news/instagram-tries-to-entice-long-form-creators/873820/), citing a Colin and Samir interview).
- On Features, Meta says "It's too early to share a long-term monetization model" ([Tubefilter, Oct 26 2026](https://www.tubefilter.com/2026/10/26/instagram-features-longer-uploads-clips-as-reels/)). **[High]**

**Reality check from the niche's largest creator business.** Salary Transparent Street's 2025 revenue was about $1.2M, 97% of it from brands. Platform payouts were about $37K ([STS](https://salarytransparentstreet.beehiiv.com/p/how-much-did-we-make-in-2025), Jan 13 2026):

| Platform | Payout | Views | Implied yield |
|---|---|---|---|
| TikTok | $17,294 | 103M | about $0.17 per 1k |
| Facebook | $8,466 | 38M | about $0.22 per 1k |
| Snapchat | $8,081 | n/a | n/a |
| YouTube | $3,590 | 8.7M | about $0.41 per 1k |
| **Instagram** | **$0** | **108M** | **$0** |

STS pricing: $5K for nonprofits, $10–25K for a one-off video, $40K+ with exclusivity. It is face-led, so treat it as an upper anchor, not a forecast. **[High for STS's own figures]**

### 5.2 Facebook: Creator Fast Track and Content Monetization

Sources: [Meta page](https://creators.facebook.com/creator-fast-track), re-checked today; [Meta newsroom, Mar 2026](https://about.fb.com/news/2026/03/creator-fast-track-grow-your-audience-earn-money-on-facebook/); [TechCrunch](https://techcrunch.com/2026/03/18/facebook-launches-a-new-monetization-program-to-attract-popular-creators-from-tiktok-youtube/). **[High]**

**Eligibility.**
- Reside in the US, Canada, UK or Australia, and be 18 or older.
- Have, or create, a Facebook Page. The Facebook account must be at least 30 days old.
- **"Have not posted 6 Facebook reels in the past 180 days."**
- At least 20,000 followers **on Instagram, TikTok or YouTube**, plus 30,000 video views in the last 60 days.
- "High-quality content that is filmed or created by you."
- Meta decides eligibility at its discretion.

**Pay**, monthly for three months:

| Followers | Pay per month |
|---|---|
| 20k–99,999 | $100–450 (Meta evaluates your social presence) |
| 100k–999,999 | $1,000 |
| 1M+ | $3,000 |

**Obligations and extras.**
- Post 15 eligible public reels a month, on 10 separate days. There are no view targets.
- Earlier content can be reused if it is original and "hasn't already been posted on Facebook".
- Fast Track also gives immediate access to Facebook **Content Monetization** (otherwise invite-only or via an interest form; [Meta](https://creators.facebook.com/introducing-facebook-content-monetization)).
- Third parties report a $150+ affiliate bonus.
- Facebook paid creators nearly $3B in 2025, 60% of it for reels.

**College Edition.**
- US residents, 18+, a .edu email, and 1,000+ followers on IG, TikTok or YouTube with 5,000 views in 60 days.
- It pays **$0 a month**, but it gives Content Monetization access.
- Whether it applies depends on the owner, who is not a subject of this report. Open question.

**Permissions.** Automated Facebook Reels need `pages_manage_posts` (plus `pages_show_list` and `pages_read_engagement`) through `/{page_id}/video_reels`, capped at 30 posts per 24 hours ([Meta Reels Publishing API](https://developers.facebook.com/documentation/video-api/guides/reels-publishing)). `pages_manage_posts` is **not granted**.

**What this means for the account.**
- **Do not post 6 or more Facebook reels before applying.**
- If Instagram (or YouTube, which also counts) reaches about 15–20k, apply for Fast Track first, then auto-post 15 reels a month on 10 or more days.
- If the account is still under about 5k at M6, Fast Track is unlikely in 2027. From then on, cross-posting to Facebook for reach (+51% in Metricool's data) is the better trade, once the permission exists.
- At Salary Transparent Street's yield of about $0.22 per 1k, 1M Facebook views a month would be about $220, but only after Content Monetization access. **[Medium]**

### 5.3 Brand deals

**Rate benchmarks** (list prices, mostly face-led creators):

| Source | Nano (1–10K) | Micro (10–100K) | Macro (100K–1M) | Notes |
|---|---|---|---|---|
| [Later, Jul 2026](https://later.com/blog/influencer-pricing-benchmarks-the-complete-2026-guide/) | $200–500 | $800–2,500 | $2,500–10,000+ | Add 20–30% for short-form [Medium] |
| [Aspire, Jun 2026](https://www.aspire.io/blog/how-much-do-instagram-influencers-charge-for-sponsored-posts) (about 1,200 creators) | Reel median **$250** (IQR $150–400) | n/a | Reel median about $4,000 (search summary) | [Medium] |
| Collabstr (secondhand, 21,000+ collaborations) | Average Instagram collaboration about $193; 80% of deals under $300; 2% over $1,000 | n/a | n/a | Via [Socialync](https://www.socialync.io/blog/how-much-to-pay-influencers-2026), [influence.technology](https://influence.technology/blog/influencer-marketing-cost) [Low–Medium] |
| Edtech on YouTube | n/a | Integrations $15–25 CPM; dedicated Short $500–3,000 | n/a | [Launchpoint](https://www.launchpointhq.com/guides/rates/how-much-do-education-youtubers-charge) [Low–Medium] |

**Per-reel estimate for this account.** I found no data on a "faceless discount". A brand-style page is likely to be priced like a media property, on expected views.

| Followers | Typical reel reach in the model | View-based price at $15–25 per 1k | Later list price | My range per reel |
|---|---|---|---|---|
| 10k | about 9k (good) to 20k (breakout) | about $135–500 | $200–800 | **$100–500** |
| 50k | about 28k (breakout) | about $420–700 | $800–2,500 | **$300–1,500** |
| 100k | about 30k (path A) | about $450–750 | $2,500+ | **$500–2,500** |

**[Low–Medium]**

**Deal volume.** Plan for 1–2 a month at 10k, 2–4 at 50k, and 3–6 at 100k.
- Cap sponsored posts at about 10% of output. In the competitor radar, sponsored posts reached only 0.1–0.3 times their account's normal ([diag_data.md §8](docs/research/diag_data.md)).
- Brand deals **cannot be fully automated.** Negotiation, contracts, invoicing and tax need the owner. Automation can supply an always-current media kit and an inquiry page.

**Category fit for the audience.**
- Interview prep: Aced/Exponent, DesignGurus, Educative, CodeCrafters.
- Learning platforms.
- Resume and job-search tools.
- Job platforms and AI-training gig platforms.

Avoid interview-cheating tools (§5.4).

### 5.4 Affiliate programs (CS students and new grads)

| Program | Commission | Cookie | Access | Fit | Source and confidence |
|---|---|---|---|---|---|
| **Aced (formerly Exponent)** | 20% recurring | n/a | Application form | Excellent: interview prep, system design, PM | [aced.io/affiliate](https://www.aced.io/affiliate?src=nav), [rebrand](https://www.tryexponent.com/blog/exponent-is-becoming-aced) [High] |
| **Educative** | 20% | 30 days | Open; PayPal | Excellent: Grokking courses | [Educative](https://learn.educative.io/affiliate-program) [High] |
| **DesignGurus** | 20%, including recurring payments | 14 days | Free signup | Excellent: system design | [DesignGurus terms](https://www.designgurus.io/affiliate-program-terms) [High] |
| **CodeCrafters** | 60% revenue share | n/a | **Invite-only**; PayPal; $100 minimum | Good for engineering skills | [CodeCrafters](https://docs.codecrafters.io/community/partner-program.md) [High] |
| **Coursera** | 15–45% | 30 days | Via Impact; subscriptions pay first month only; degrees excluded | Good for certificates | [Coursera](https://coursera.org/about/affiliates) [High] |
| **Jobscan** | 15% | n/a | Via Impact; no coupon or brand bidding | Good for resume ATS checks | [Jobscan](https://www.jobscan.co/affiliates) [High] |
| **Huntr** | 30% of the first 3 months | 30 days | $50 minimum | Good for job tracking | [Huntr](https://huntr.co/affiliate-program) [High] |
| Teal | $20 per Teal+ upgrade | n/a | **Referral program reported "paused"** (Feb 2025 post) | Uncertain | Search summary of [Teal](https://tealhq.com/partner/affiliate) (page returned 403) [Low] |
| Interview Kickstart | Reportedly 10% per enrollment | n/a | Partner page; Impact listing | Expensive bootcamp; disclose carefully | [Interview Kickstart](https://interviewkickstart.com/partner-with-us) [Low] |
| Udemy | 10–15% | 7 days | Network | Generic | [Cavuno](https://cavuno.com/blog/affiliate-programs-for-job-boards) [Low–Medium] |
| Resume services (TopResume, Career.io, LiveCareer) | 5–20% / 30% / $12 | n/a | Networks | Mixed quality | [Cavuno](https://cavuno.com/blog/affiliate-programs-for-job-boards) [Low–Medium] |
| AI-training gig referrals (Mercor, micro1, Handshake AI) | Referral bonuses | n/a | Program terms vary | Relevant to CS students; check the terms | [Cavuno](https://cavuno.com/blog/affiliate-programs-for-job-boards) [Low] |
| Amazon (books, gear) | Physical books 4.5% | n/a | Associates and Influencer approval | Classic CS books; small amounts | [Amazon](https://affiliate-program.amazon.com/help/node/topic/GRXPHT8U84RAYDXZ) [High] |
| AlgoExpert, NeetCode, Interviewing.io | **No public program found** | n/a | Direct outreach only | Good fit | Searches only [Medium for "none found"] |

**Exclude.** Excluding these protects the audience and the brand's credibility in a jobs niche:
- **Interview-cheating "copilot" tools**, such as live-interview answer overlays. They breach employer and assessment policies and can cost a student an offer.
- **Auto-apply bots.** They spam employers and often break job-board terms, even though several pay 30% recurring (JobCopilot and AIApply per [Cavuno](https://cavuno.com/blog/affiliate-programs-for-job-boards)).
- "Guaranteed job" schemes.

**Disclosure rules** ([FTC](https://www.ftc.gov/business-guidance/resources/ftcs-endorsement-guides-what-people-are-asking)):
- Disclose clearly and conspicuously, next to the link and above the caption's "more" cut.
- "#ad" or "I get commissions for purchases made through links in this post" is adequate.
- On the jobs page, label each affiliate slot. **[High]**

### 5.5 Newsletter (owned audience)

| Option | Free tier | API on the free tier | Money features | Verdict |
|---|---|---|---|---|
| **Kit** | Up to 10,000 subscribers | API access on Free; v4 has `POST /v4/broadcasts` ([docs](https://developers.kit.com/api-reference/broadcasts/create-a-broadcast)). Whether Free can create and send broadcasts by API is **unverified**, so test it live | Paid newsletter allowed on Free; sponsorship network and paid recommendations need Creator ($33 a month) ([Kit pricing](https://kit.com/pricing)) | **Best free automated option** [Medium–High] |
| beehiiv | Free (formerly Launch) up to 2,500; Lite up to 100K with ad monetization | The Create Post API needs **Max or Enterprise** ([beehiiv](https://www.beehiiv.com/support/article/36759164012439-using-the-send-api-and-create-post-endpoint)) | Boosts and ad network on paid plans ([pricing](https://www.beehiiv.com/blog/beehiiv-pricing-2026)) | Not automatable for free [High] |
| MailerLite | Free plan | No API sending on Free (search summary) | n/a | No [Low–Medium] |
| Buttondown | 100 subscribers | n/a | n/a | Too small [Medium] |

**Sponsorship economics.** Vendor data puts the median sponsorship at about **$10.89 per 1,000 sends** (middle half $5.84–19.72; about $24 per 1,000 opens). Developer and B2B audiences are said to command more ([SponsorPriceIQ](https://www.sponsorpriceiq.com/guides/newsletter-sponsorship-rates-2026/), [newsletter.app](https://www.newsletter.app/tools/newsletter-ad-spend); search-summary data). At 5,000 subscribers and weekly sends, that is about $200–500 a month if every send is sold. **[Low]**

**Why do it anyway.** The list survives Instagram's distribution swings and token risk. It turns the jobs pipeline into a weekly product ("still-open internships", "opened this week"), and it is where affiliate offers convert best.

### 5.6 Monetizing the link-in-bio jobs page

**Hosting rules.**
- GitHub Pages "is not intended for or allowed to be used as a free web-hosting service to run your online business". Soft limits are 100 GB a month, 1 GB per site and 10 builds an hour ([GitHub Pages limits](https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits)).
- GitHub's Acceptable Use Policy says a page's primary focus should not be advertising ([AUP](https://docs.github.com/en/site-policy/acceptable-use-policies/github-acceptable-use-policies)).
- A few disclosed affiliate slots on an informational jobs page are low-risk. An ad-heavy page is not. **[High for the rules; Medium for the interpretation]**

**AdSense** only accepts sites at a root domain the owner controls, so `*.github.io` cannot be added ([AdSense help](https://support.google.com/adsense/answer/12170421)). It would need a paid custom domain. Cloudflare Pages is a free host with unlimited static requests ([Cloudflare limits](https://developers.cloudflare.com/pages/platform/limits/)). Display ads on a page with a few hundred visits a month would earn close to nothing, so **skip AdSense until there are at least 10k visits a month**. **[High / Medium]**

**CPC job feeds.**

| Feed | Terms (per [Cavuno, Nov 2026](https://cavuno.com/blog/affiliate-programs-for-job-boards)) |
|---|---|
| Lensa Connect | $0.20–0.70 per click (average $0.35); open to sites of all sizes |
| Jobg8 | Needs 5k daily pageviews and a $350 fee |
| Indeed publisher program | Paused |
| ZipRecruiter publisher program | Ended Mar 31 2025 |
| Adzuna | Free API; CPC not disclosed |

If used, label these listings "sponsored" and keep them visually separate from the curated list. **[Low–Medium]**

**Funnel math (assumptions; there is no benchmark for profile visits per reach).**
- Profile visits ≈ 1–1.5% of reach. **Assumption.**
- Bio-link CTR ≈ 1–4% of profile visits. Vendor guides say 2–4% average and 0.5–1.5% median ([Linkie](https://linkie.bio/blog/how-to-get-more-clicks-from-instagram-bio)). **[Low]**
- So jobs-page visits ≈ 0.01–0.06% of reach.

| Monthly reach | Scenario | Jobs-page visits per month |
|---|---|---|
| 150k | base, second half | about 15–90 |
| 0.8M | good, second half | about 80–480 |
| 3M | breakout / path A, second half | about 300–1,800 |

**Affiliate revenue per month** = visits × slot CTR (5–15%) × purchase conversion (1–3%) × commission ($20–60). At 3M reach this is about **$3–500**, and roughly ten times less at good-scenario reach. **[Low, all assumptions]**

A comment-keyword DM funnel delivers the link to people who asked for it, which plausibly multiplies clicks several-fold. I found no benchmark, so this is **[Low]**. The funnel needs `instagram_manage_messages` and DMs enabled.

**Privacy.** Count clicks per slot per day only. Never store visitor or commenter identifiers in the public state database.

### 5.7 Revenue roadmap by follower milestone

All revenue ranges are **[Low]**.

| Milestone | When (good / breakout / path A) | Switch on at this point | Monthly revenue | Main sources |
|---|---|---|---|---|
| **0–500** (now) | now | Owner affiliate sign-ups (Educative, DesignGurus, Coursera/Impact, Huntr, Jobscan/Impact, Aced application, Amazon); disclosed slots on the jobs page; Kit signup form; YouTube cross-posting | **$0–25** | Stray affiliate sales |
| **500** | M3 / M2 / M1–M2 | Gifts (owner toggle) | **$0–25** | Affiliates; Gifts are negligible |
| **1k** | M4–M5 / M3 / M2 | Creator Marketplace listing (if eligible); auto media kit; Fast Track College Edition only if the owner qualifies (US, .edu) | **$25–150** | Affiliates; an occasional $50–250 micro-deal |
| **10k** | M11 / M6 / M5 | Inbound "work with us" page; 1–2 sponsored reels a month (≤10% of posts); Kit sponsor slot (needs Creator plan); Subscriptions optional | **$300–1,500** | Deals at $100–500; affiliates; small newsletter |
| **20k** | n/a / M7 / M6 | **Apply for Facebook Creator Fast Track** before any Facebook reels, then 15 Facebook reels a month (needs `pages_manage_posts`) | **$500–3,000** | Deals; Fast Track $100–450 × 3; Facebook Content Monetization at about $0.22 per 1k views |
| **50k** | n/a / M11 / M8 | Rate card priced on views; 2–4 deals a month | **$1,000–5,000** | Deals at $300–1,500; newsletter sponsors; affiliates |
| **100k** | n/a / n/a / M12 | Macro-tier pitches; consider bundles (IG + YouTube + newsletter) | **$2,500–12,000+** | Deals at $500–2,500+; Fast Track pays $1,000 × 3 at this tier if not used earlier |

**Year-one totals implied by the roadmap.** These are rough and back-loaded.

| Scenario | Year-one revenue |
|---|---|
| Base | under $500 |
| Good | about $1k–5k |
| Breakout | about $5k–25k |
| Path A | about $10k–45k |

Most of it comes from brand deals that need the owner to sign them.

**Fast Track timing.** Joining at 20k pays $300–1,350 in total but unlocks Facebook monetization months earlier. Waiting for 100k pays $3,000 but is unlikely in 2027. Unless the account is clearly on path A by M6, take the 20k tier.

---

## 6. Cross-posting

### 6.1 YouTube Shorts: build it

**Growth value.**
- Small channels get far more distribution on Shorts. Means for under 5K: Shorts 15,160 views, Reels 625, TikTok 350 ([Socialinsider](https://www.socialinsider.io/blog/tiktok-vs-reels-vs-shorts/)). The median for channels under 1K subscribers is 1,312 views ([Virlo](https://virlo.ai/data/youtube-shorts-algorithm)), about 15 times this account's typical Instagram reach.
- YouTube views per video grew 30% while Reels reach fell 35% ([SMT/Metricool](https://www.socialmediatoday.com/press-release/20251209-instagram-reels-decline-youtube-views-increase-competition-surges-on-link)).
- Caveat: since Mar 31 2025, Shorts "views" count every play and replay. YPP and pay use "engaged" views ([TechCrunch](https://techcrunch.com/2025/03/26/youtube-is-changing-how-youtube-shorts-views-are-counted/)). **[Medium]**

**Learning value.** The YouTube Analytics API returns a **100-point audience-retention curve** per video: `audienceWatchRatio` and `relativeRetentionPerformance` by `elapsedVideoTimeRatio` ([metrics](https://developers.google.com/youtube/analytics/metrics)). Instagram gives only skip rate and average watch time. The curve shows *where* viewers leave the same creative, which makes it a free diagnostic for hooks and pacing. **[High]**

**Money value: small.** Rules from [YouTube Help](https://support.google.com/youtube/answer/72851) and [the 2027 update](https://support.google.com/youtube/answer/12843009), re-checked today. **[High]**

| Tier | Requirement today | From 1 Feb 2027 |
|---|---|---|
| Full YPP (ads) | 1,000 subscribers + 4,000 watch hours in 12 months, **or** 10M qualified Shorts views in 90 days | New applicants need **8,000 hours in 365 days or 20M Shorts views in 90 days** plus 1k subscribers. Existing members are not affected |
| Shorts Creator Pool | Revenue share 45% | Creators must "**maintain 10M qualified Shorts views over the last 90 days**" to earn from it. Missing it does not remove you from YPP |
| Fan funding, Creator Partnerships, Shopping | 500 subscribers + 3 public uploads in 90 days + 3,000 hours or **3M Shorts views in 90 days** | Unchanged |
| Activity rule | n/a | Monetization can be turned off after 6 months without uploads. Members are "active" with 1,000 hours, 1M Shorts views per 90 days, or 2 long-form / 5 Shorts uploads per 90 days |
| Targeted Shorts ads (≤5 channels) | n/a | 45% direct revenue share |

Third parties put Shorts RPM at about $0.03–0.10 per 1k views ([Fluxnote](https://fluxnote.io/guides/youtube-shorts-rpm-2026), [Vidpal](https://www.vidpal.ai/blog/youtube-shorts-rpm-how-much-do-shorts-pay-2026)). **[Low]**

**YouTube cross-post model.** Same videos, 3 a day, same tier probabilities as Instagram, higher baseline reach. Subscribers per 1k views: 0.6 in base, 0.8→1.2 in good, 1.0→1.7 in breakout ([script](docs/research/scripts/money_yt_model.py)). **[Low, assumptions]**

| Scenario | Views in 12 months | Subscribers Dec 2027 | Best 90-day views | Fan-funding tier (500 + 3M/90d)? | Ads YPP under 2027 rules (1k + 20M/90d)? | Shorts pool if in YPP |
|---|---|---|---|---|---|---|
| Base (baseline 400 → 900 views) | 1.78M | about 1,000 | 0.59M | no | no | $18–59 a quarter |
| Good (700 → 1,800) | 6.88M | about 7,700 | 2.65M | no (close) | no | $80–265 a quarter |
| Breakout (1,000 → 3,000) | 20.6M | about 32,700 | 7.66M | **yes** | no | $230–766 a quarter |

**Conclusion.** YouTube will not pay meaningful ad revenue in 2027. Three reasons it is still worth building:
- **Discovery.** It is the most likely second audience.
- **Analytics.** It gives retention curves Instagram does not.
- **Eligibility and pricing.** Subscribers count toward Facebook Fast Track's 20k threshold ("Instagram, TikTok, or YouTube") and toward bundled brand pricing.

**API path. No paid tools are needed, but there is one owner step.** **[High]**

1. **Project and scopes.** Create a Google Cloud project with YouTube Data API v3 and YouTube Analytics API. Request the OAuth scopes `youtube.upload` and `yt-analytics.readonly` (plus `youtube.readonly` if needed) in one consent.
2. **Set the consent screen to "In production"**, accepting the unverified-app warning. Apps left in "Testing" get refresh tokens that **expire in 7 days**. Tokens issued while in Testing keep that limit, so re-consent after publishing ([Google OAuth](https://developers.google.com/identity/protocols/oauth2), [Cloud Help](https://support.google.com/cloud/answer/15549945)).
3. **Owner consents once** for the channel. Store the refresh token as a GitHub Actions secret. The module stays dormant when the secret is absent.
4. **Publishing is no longer blocked.** Since **Nov 2 2026**, uploads from unverified API projects "are no longer restricted"; the old July 2020 rule forced private uploads until an audit. Still set `status.privacyStatus=public` explicitly ([revision history](https://developers.google.com/youtube/data/revision_history)).
5. **Quota.**
   - An upload costs about 100 units (since Dec 4 2025).
   - Since Jun 1 2026, `videos.insert` is billed to its own quota bucket ([revision history](https://developers.google.com/youtube/data/revision_history), [quota guide](https://developers.google.com/youtube/data/guides/quota_and_compliance_audits)).
   - 1–3 uploads a day fits easily.
6. **Set these fields explicitly on every upload.**
   - `status.selfDeclaredMadeForKids=false`.
   - `paidProductPlacementDetails.hasPaidProductPlacement`: since Nov 16 2026 it "no longer defaults to false". Set `false`, or `true` on sponsored items.
   - `status.containsSyntheticMedia` ([videos reference](https://developers.google.com/youtube/data/reference/rest/v3/videos)). YouTube requires disclosure for **realistic** synthetic content. A non-imitative TTS narrator over graphics is probably not covered, and disclosing does not limit reach or monetization ([YouTube Help](https://support.google.com/youtube/answer/14328491)). Set it `true` whenever a realistic synthetic person or voice could be mistaken for real.
7. **Instagram side.** Cross-posting is not penalized; other apps' **watermarks** are. Upload the clean source file ([Creatag summary of Mosseri, Oct 2024](https://www.creatag.app/guides/watermark-instagram-reels-reach); [Instagram recommendation guidelines](https://help.instagram.com/1525585517644948)). **[Medium]**

**Risks.**
- YouTube's monetization policy excludes "image slideshows, templated storylines, or scrolling text with minimal or no narrative, commentary, or educational value". It allows series in which each video has a distinct concept ([policy](https://support.google.com/youtube/answer/1311392)).
- The spam policy forbids automated mass production.
- Enforcement is channel-level (January 2026: 16 channels terminated or emptied; [TNW](https://thenextweb.com/news/youtube-ai-slop-crackdown-faceless-creators-collateral-damage)).
- Mitigation: cross-post only the best 1–2 items a day, keep one clear educational concept per Short, and never upload near-duplicates. **[Medium–High]**

### 6.2 TikTok: optional, later

**Value.**
- For accounts under 5K, TikTok averages *fewer* views per video than Reels (350 vs 625), though engagement is higher (2.6%; [Socialinsider](https://www.socialinsider.io/blog/tiktok-vs-reels-vs-shorts/)).
- Creator Rewards needs 10k followers and 100k views in 30 days, and **pays only on original videos longer than 1 minute**. Third parties put RPM at about $0.40–1.00 per 1k ([Autoclip](https://autoclip.dev/blog/tiktok-creator-rewards-program-requirements-2026), [Toptal](https://www.toptal.com/creator/post/how-to-join-the-tiktok-creator-rewards-program)). **[Low–Medium]**

**Official API.**
- Direct Post from an unaudited client is limited to private (SELF_ONLY) posts.
- The audit guidelines list "a utility tool to help upload contents to the account(s) you or your team manages" as **not acceptable** ([TikTok guidelines](https://developers.tiktok.com/docs/en/content-sharing-guidelines)).
- So there is **no free official path** for one account to auto-publish publicly. **[High]**

**Workaround: Buffer.** Buffer says its API (GraphQL, personal key) works on the **free plan** and covers 11 channels, including TikTok and YouTube ([Buffer](https://buffer.com/resources/social-media-api-multi-platform-posting/)).
- The free plan allows 3 channels and 10 scheduled posts per channel ([pricing](https://buffer.com/pricing)).
- TikTok auto-publish works except with trending sounds ([Buffer TikTok](https://buffer.com/TikTok)).
- Not verified for this use. It needs a live test and a terms check. **[Medium–Low]**

**Policy.**
- TikTok requires labels on realistic AI content.
- Unoriginal content is ineligible for the For You feed and for rewards ([integrity policy](https://www.tiktok.com/safety/en/policies-and-engagement/integrity-authenticity), [FYF standards](https://www.tiktok.com/safety/en/policies-and-engagement/fyf-standards)).
- The US joint venture formed in January 2026 and is retraining the algorithm ([TechCrunch](https://techcrunch.com/2026/01/23/heres-whats-you-should-know-about-the-us-tiktok-deal)). **[High / Medium]**

**Verdict.** Add TikTok only after YouTube is running and Instagram passes the M3 gate.

### 6.3 Facebook Reels: dormant until the Fast Track decision (§5.2)

It needs `pages_manage_posts` and a Page. Facebook reach is growing (+51%) and its payouts are the best of the short-form platforms per view (about $0.22 per 1k). Its timing is governed by the "6 reels in 180 days" rule.

### 6.4 Priority

| Priority | Platform | Why |
|---|---|---|
| 1 | YouTube Shorts | One owner consent; free; biggest small-account distribution; analytics |
| 2 | Facebook Reels | Needs `pages_manage_posts`; timed around Fast Track |
| 3 | TikTok | Via Buffer; optional |

---

## 7. Recommendations

| # | Action | Why | Expected impact | Effort | Needs a new permission or key |
|---|---|---|---|---|---|
| 1 | Adopt the gates in §4 (median and best-decile skip, watch time, sends, follows per 1k, tier shares, hits per month) as the monthly scorecard. Store counts only. Apply the M3 pivot rule | Retention and conversion decide everything; today's 82% skip makes every other lever moot | Ends open-ended optimism; catches failure by March | small | no |
| 2 | Owner re-authorizes the Meta token **before 2027-02-05**, with a reminder already wired | Data access expiry stops publishing | Prevents a total stop | small | **yes** (owner action) |
| 3 | Build YouTube Shorts cross-posting as a **dormant module** that switches on when a `YT_REFRESH_TOKEN` secret exists. OAuth app "In production"; scopes `youtube.upload` + `yt-analytics.readonly`; explicit `privacyStatus`, `selfDeclaredMadeForKids`, `containsSyntheticMedia`, `hasPaidProductPlacement`; best 1–2 a day, distinct concepts | Biggest small-account distribution (median about 1.3k views per Short for new channels); diversifies against Instagram risk | Base: about 1k subscribers and 1.8M views in 2027; good: about 7.7k and 6.9M | medium | **yes** |
| 4 | Feed YouTube retention curves (`audienceWatchRatio` by `elapsedVideoTimeRatio`) into the hook and pacing learner | Instagram exposes no retention curve | Faster fixes to the first 3 seconds | medium | **yes** (same token) |
| 5 | Launch an automated weekly **Kit** newsletter ("still-open / just-opened internships") with a signup form on the jobs page. Dormant until `KIT_API_KEY` exists; live-test Free-plan broadcast creation, falling back to drafts | An owned audience that survives algorithm and token swings; the best place for affiliate offers | Hundreds to low thousands of subscribers in 2027; sponsor-ready at 5k+ | medium | **yes** |
| 6 | Add **curated, disclosed affiliate slots** to the jobs page: Educative, DesignGurus, Aced, Coursera, Huntr, Jobscan, CodeCrafters if invited, Amazon books. At most 1–2 per view. Render nothing when IDs are missing. Exclusion list as in §5.4 | Matches audience intent at zero cost | $0–25 a month now; tens to hundreds at breakout reach | small | **yes** (owner sign-ups) |
| 7 | **Do not cross-post to Facebook before the Fast Track decision.** Build a dormant Facebook Reels publisher (needs `pages_manage_posts`). At about 15–20k followers on IG or YouTube, apply, then post 15 reels a month on 10+ days. If under 5k at M6, start Facebook for reach instead | The "6 reels in 180 days" rule | Protects $300–3,000 in guaranteed pay plus monetization access | medium | **yes** |
| 8 | Build a dormant comment-keyword DM lead-magnet funnel ("comment INTERN for the list") tied to the newsletter and jobs page. Never require a follow to get the resource. Until then, use the public comment-reply funnel that is allowed now | The fastest faceless growers used it (4.3× within-account in the radar); it also multiplies affiliate and newsletter conversion | Raises follows per 1k and clicks; the main lever behind path A's 5 per 1k | medium | **yes** (messaging + owner turns on DMs) |
| 9 | Auto-generate a **media kit / "work with us" page** from aggregated insights (reach, views, sends, audience demographics once at 100 followers), priced on views | Brands need it; it costs nothing to keep current | Converts inbound interest at 5–10k+ | small | no |
| 10 | Sponsorship policy: at most 10% of posts; relevant brands only; "#ad" and the paid-partnership label above the fold; price at $15–25 per 1k expected views | Sponsored posts reached 0.1–0.3× normal in the radar; trust is the asset | Protects reach while monetizing | small | no |
| 11 | No AdSense or domain spend until the jobs page has 10k+ visits a month; then consider Cloudflare Pages plus a custom domain. Optionally test labeled Lensa CPC listings | AdSense cannot run on github.io; GitHub Pages bars commercial use; traffic is tiny | Avoids wasted effort and terms risk | small | no |
| 12 | Optional TikTok via the **Buffer free API**, after YouTube runs and the M3 gate passes. Original audio only; label AI where realistic | The official API cannot publish publicly to one's own account | Uncertain; TikTok's small-account views trail Reels | medium | **yes** |
| 13 | Cap output at about 3 fresh, non-repetitive reels a day until the gates pass. Shift effort from volume to hook, retention and series formats | December's decline came from repeats; winners post 3–9 a week | Raises the hit rate per reel, which is what the 100k math needs | small | no |

---

## 8. Open questions

1. **The real follow-through after the fixes.** This is the most important unknown, and it can be measured within 4–6 weeks.
2. **Retention ceiling.** Can a faceless AI-voiced format get median skip to 65% or lower, and its best reels to about 25%? No benchmark exists for this niche.
3. **Faceless pricing.** Is there a discount on brand rates for a faceless or brand page? No data found.
4. **Current Instagram thresholds.** Subscriptions, Gifts and Creator Marketplace thresholds as of 2026. The official help pages did not render.
5. **Owner eligibility for Facebook.** Country, age and student status determine Fast Track (US/CA/UK/AU) and College Edition (.edu) eligibility.
6. **Fast Track for brands.** Does Meta accept brand-style faceless Pages for Fast Track? The page is written for individual creators and says "filmed or created by you".
7. **Kit API on Free.** Does Kit's Free plan allow creating and sending broadcasts through API v4?
8. **Buffer and TikTok.** Rate limits and terms for automated posting through Buffer's free API, and TikTok's treatment of AI-voiced uploads arriving that way.
9. **YouTube channel review.** How YouTube treats an automated AI-voiced educational channel under the inauthentic-content and spam policies, even outside YPP.
10. **Lift from native add-ons.** Do `poll_attachment` and `is_comment_prompt_used` raise reach, or only comments? This needs an A/B test.
11. **Direct partnerships.** Would Interviewing.io, AlgoExpert or NeetCode offer partnerships? None has a public affiliate program.
12. **Cross-platform effects.** Does posting the same video on YouTube Shorts affect Instagram distribution at all? Only the watermark rule is documented.
13. **Amazon Influencer eligibility** for a faceless brand account, and whether Reels product tags will ever be exposed through the Graph API.

---

## 9. Sources

All URLs were accessed 2026-12-09. Sibling reports live in `docs/research/`.

**Growth base rates and benchmarks**
- Virev follower-growth panel: https://virev.ai/blog/instagram-follower-growth-rate
- Metricool Instagram study 2026: https://metricool.com/press-release-instagram-study-2026/
- Metricool 2026 social study (via SMT): https://www.socialmediatoday.com/press-release/20251209-instagram-reels-decline-youtube-views-increase-competition-surges-on-link
- Socialinsider Reels statistics: https://socialinsider.io/blog/instagram-reels-statistics/
- Socialinsider TikTok vs Reels vs Shorts: https://www.socialinsider.io/blog/tiktok-vs-reels-vs-shorts/
- Socialinsider metrics (API deprecations): https://socialinsider.io/blog/instagram-metrics/
- Virlo Shorts data: https://virlo.ai/data/youtube-shorts-algorithm
- Statista/HypeAuditor tier distribution: https://statista.com/statistics/1250578/distribution-instagram-influencers-by-number-of-followers-worldwide
- Buffer Trial Reels: https://buffer.com/resources/instagram-trial-reels/
- adant.ai views without followers: https://adant.ai/guides/instagram-reels-views-but-no-followers
- Instagram creators blog (@pov_husband): https://creators.instagram.com/blog/helping-creators-of-all-sizes-break-through
- Ylytic YouTube benchmarks: https://www.ylytic.com/blog/blog-youtube-benchmarks-2026
- WATLAS (note.com): https://note.com/kumanomin/n/ne9d51c12a9c4?hl=en
- JDSMM collab study: https://ideas.repec.org/a/aza/jdsmm0/y2026v13i4p363-376.html

**Case studies**
- Stan Store faceless case: https://stan.store/blog/creator-strategies-case-study/
- Substack (paywalled): https://herjourneyrising.substack.com/p/faceless-instagram-growth-strategy
- Udemy course claim: https://www.udemy.com/course/faceless-instagram-ai-masterclass/
- Monetag: https://monetag.com/blog/monetag-instagram-10000-case-study/
- Modern Creator: https://moderncreator.app/2026-09-15-winning-corner-how-i-grew-a-faceless-instagram-page-to-100k-followers-nobody-teaches-this
- CreatorDB:
  - https://creatordb.app/creatorstats/godofprompt/
  - https://creatordb.app/creatorstats/evolvingai/
  - https://creatordb.app/creatorstats/bytebytego/
  - https://creatordb.app/creatorstats/theartificialintelligence/
  - https://creatordb.app/creatorstats/allenvert/
- God of Prompt on X: https://twitter.com/godofprompt/status/1988694508591280518 and https://x.com/godofprompt/status/2021748610245759152
- Qoruz:
  - https://qoruz.com/@corporate_millennial_memes/instagram
  - https://qoruz.com/freshercareers.in/instagram
- PetaPixel on originality rules: https://petapixel.com/2026/04/30/new-instagram-policies-target-reposted-content/
- Kapwing AI-slop study: https://www.yahoo.com/news/articles/over-20-videos-shown-youtube-171739997.html and https://www.netinfluencer.com/ai-generated-content-accounts-for-third-of-youtube-shorts-feed-kapwing-research-shows/
- TNW on the YouTube crackdown: https://thenextweb.com/news/youtube-ai-slop-crackdown-faceless-creators-collateral-damage

**Instagram and Meta monetization**
- Instagram Gifts: https://help.instagram.com/738469380549477 and https://www.lilachbullock.com/what-are-gifts-on-instagram/
- Subscriptions (TechCrunch 2023): https://techcrunch.com/2023/07/24/instagram-launching-creator-subscriptions-australia-canada-uk-and-more/
- Creator Marketplace: https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-facebook-login/creator-marketplace.md and https://www.facebook.com/help/instagram/337707278243327
- Bonuses: https://www.facebook.com/help/instagram/331274061770840
- Mosseri on creator payments (SMT): https://www.socialmediatoday.com/news/instagram-tries-to-entice-long-form-creators/873820/
- Tubefilter on Features: https://www.tubefilter.com/2026/10/26/instagram-features-longer-uploads-clips-as-reels/
- Amazon links in Reels: https://techcrunch.com/2026/11/16/instagram-now-lets-creators-add-amazon-affiliate-links-in-reels-and-feed-posts/
- Amazon Associates rates: https://affiliate-program.amazon.com/help/node/topic/GRXPHT8U84RAYDXZ
- Creator Fast Track:
  - https://creators.facebook.com/creator-fast-track
  - https://about.fb.com/news/2026/03/creator-fast-track-grow-your-audience-earn-money-on-facebook/
  - https://techcrunch.com/2026/03/18/facebook-launches-a-new-monetization-program-to-attract-popular-creators-from-tiktok-youtube/
  - https://www.tubefilter.com/2026/03/18/meta-creator-fast-track-payouts/
- Facebook Content Monetization: https://creators.facebook.com/introducing-facebook-content-monetization
- Facebook Reels Publishing API: https://developers.facebook.com/documentation/video-api/guides/reels-publishing

**Brand deals**
- Later pricing benchmarks: https://later.com/blog/influencer-pricing-benchmarks-the-complete-2026-guide/
- Aspire: https://www.aspire.io/blog/how-much-do-instagram-influencers-charge-for-sponsored-posts
- Collabstr (secondhand): https://www.socialync.io/blog/how-much-to-pay-influencers-2026 and https://influence.technology/blog/influencer-marketing-cost
- Launchpoint education creator rates: https://www.launchpointhq.com/guides/rates/how-much-do-education-youtubers-charge
- Salary Transparent Street 2025 revenue: https://salarytransparentstreet.beehiiv.com/p/how-much-did-we-make-in-2025

**Affiliates**
- Aced: https://www.aced.io/affiliate?src=nav
- Exponent rebrand: https://www.tryexponent.com/blog/exponent-is-becoming-aced
- Educative: https://learn.educative.io/affiliate-program
- DesignGurus: https://www.designgurus.io/affiliate-program-terms
- CodeCrafters: https://docs.codecrafters.io/community/partner-program.md
- Coursera: https://coursera.org/about/affiliates
- Jobscan: https://www.jobscan.co/affiliates
- Huntr: https://huntr.co/affiliate-program
- Teal: https://tealhq.com/partner/affiliate
- Interview Kickstart: https://interviewkickstart.com/partner-with-us
- Cavuno list of job-board and career affiliate programs: https://cavuno.com/blog/affiliate-programs-for-job-boards
- FTC endorsement FAQ: https://www.ftc.gov/business-guidance/resources/ftcs-endorsement-guides-what-people-are-asking

**Newsletter, hosting and ads**
- Kit pricing: https://kit.com/pricing
- Kit broadcasts API: https://developers.kit.com/api-reference/broadcasts/create-a-broadcast
- beehiiv pricing: https://www.beehiiv.com/blog/beehiiv-pricing-2026
- beehiiv API: https://www.beehiiv.com/support/article/36759164012439-using-the-send-api-and-create-post-endpoint
- Newsletter sponsorship rates: https://www.sponsorpriceiq.com/guides/newsletter-sponsorship-rates-2026/ and https://www.newsletter.app/tools/newsletter-ad-spend
- GitHub Pages limits: https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits
- GitHub Acceptable Use Policies: https://docs.github.com/en/site-policy/acceptable-use-policies/github-acceptable-use-policies
- AdSense site requirements: https://support.google.com/adsense/answer/12170421
- Cloudflare Pages limits: https://developers.cloudflare.com/pages/platform/limits/
- Bio-link CTR: https://linkie.bio/blog/how-to-get-more-clicks-from-instagram-bio

**YouTube**
- YPP eligibility: https://support.google.com/youtube/answer/72851
- YPP 2027 update: https://support.google.com/youtube/answer/12843009
- Monetization policies: https://support.google.com/youtube/answer/1311392
- Synthetic content disclosure: https://support.google.com/youtube/answer/14328491
- Shorts view counting: https://techcrunch.com/2025/03/26/youtube-is-changing-how-youtube-shorts-views-are-counted/
- Data API revision history: https://developers.google.com/youtube/data/revision_history
- Quota and compliance audits: https://developers.google.com/youtube/data/guides/quota_and_compliance_audits
- Videos resource: https://developers.google.com/youtube/data/reference/rest/v3/videos
- YouTube Analytics metrics: https://developers.google.com/youtube/analytics/metrics
- Google OAuth: https://developers.google.com/identity/protocols/oauth2 and https://support.google.com/cloud/answer/15549945
- Shorts RPM (third party): https://fluxnote.io/guides/youtube-shorts-rpm-2026 and https://www.vidpal.ai/blog/youtube-shorts-rpm-how-much-do-shorts-pay-2026

**TikTok, Buffer and cross-posting**
- TikTok content sharing guidelines: https://developers.tiktok.com/docs/en/content-sharing-guidelines
- TikTok integrity and authenticity: https://www.tiktok.com/safety/en/policies-and-engagement/integrity-authenticity
- TikTok For You feed standards: https://www.tiktok.com/safety/en/policies-and-engagement/fyf-standards
- TikTok US deal: https://techcrunch.com/2026/01/23/heres-whats-you-should-know-about-the-us-tiktok-deal
- Creator Rewards (third party): https://autoclip.dev/blog/tiktok-creator-rewards-program-requirements-2026 and https://www.toptal.com/creator/post/how-to-join-the-tiktok-creator-rewards-program
- Buffer API: https://buffer.com/resources/social-media-api-multi-platform-posting/
- Buffer pricing: https://buffer.com/pricing
- Buffer TikTok: https://buffer.com/TikTok
- Watermarks and cross-posting:
  - https://www.creatag.app/guides/watermark-instagram-reels-reach
  - https://frameos.studio/blog/how-to-cross-post-without-watermarks
  - https://help.instagram.com/1525585517644948
