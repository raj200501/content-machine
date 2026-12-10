# How Instagram distributes Reels from a brand-new, low-follower account (2025-2026), and what breaks a reel out of the first test pool

Prepared 2026-12-09 for the @careerstacked automation (repo `/home/user/content-machine`, read-only; nothing in the repo was modified).
Role: Instagram algorithm researcher. Method: ~45 web searches and ~35 page fetches, preferring Meta/Instagram primary sources (developer docs, Transparency Center "system cards", creators.instagram.com, Help Center), direct Mosseri quotes, and large-sample studies. Every claim carries a source URL.

Confidence legend:
- **[High]**: official Meta/Instagram documentation, or a direct Mosseri quote reported verbatim by a reliable outlet.
- **[Medium]**: reputable trade press relaying an official statement, or large-sample vendor data (millions of posts).
- **[Low]**: one secondary blog, a small sample, an anecdote, or my own inference. Inference is labelled as inference.

---

## 0. Bottom line

1. **For a 7-follower account, almost every view is a recommendation to a non-follower.** Instagram's documented process is: show an eligible reel to "a small audience that we think will enjoy it", and if they respond well, widen to "a slightly wider audience" in stages ([Instagram, Apr 30 2024](https://creators.instagram.com/blog/recommendations-and-originality); [Instagram, Feb 26 2025](https://creators.instagram.com/blog/helping-creators-of-all-sizes-break-through)). Instagram has never published the size of the first pool or the expansion thresholds. A plateau at 80-120 reach (max 173) is what a reel looks like when it is tested and **fails** the first stage. **[High on mechanism, inference on diagnosis]**
2. **The account fails the first stage on the earliest signal Meta models: the 3-second exit.** Its skip rate of about 80-87% (range 62-93%) compares with an average of **65.5%** for business accounts with 1-5K followers (Socialinsider, 9.77M Reels, Jan-Jun 2026) ([Socialinsider](https://socialinsider.io/blog/instagram-reels-statistics/)). Meta's Reels and Explore models explicitly predict "how likely you are to watch less than three seconds of a reel" and use "whether it was viewed with sound on" ([Reels chaining card](https://transparency.meta.com/features/explaining-ranking/ig-reels-chaining/); [Explore card](https://transparency.meta.com/features/explaining-ranking/ig-explore/)). **[High/Medium]**
3. **Mosseri's priority signals are watch time, likes per reach and sends per reach.** Sends weigh most for reaching non-followers ([SMT, Jan 22 2025](https://www.socialmediatoday.com/news/instagram-shares-algorithm-insights-2025/738034/)). In Oct-Nov 2026 he called sends per reach "probably one of the most important metrics" for new creators, and said Instagram focuses "way less on watch time than all the competition" ([Uppbeat, Nov 3 2026](https://uppbeat.io/blog/creator-news/whats-working-on-instagram-right-now-carousels-and-sends-says-adam-mosseri); [Smashnotes episode notes](https://smashnotes.com/p/the-colin-and-samir-show/e/why-instagram-changed-its-mind-on-long-form-video/s/why-does-sends-per-reach-matter-on-instagram)). Comments are modeled, but they rank below sends. The account has about 0 sends, 0 comments and about 0.5 likes per 100 reached, so it fails every primary signal.
4. **Originality rules punish reposting other people's content, not templates.** Self-made faceless reels with "unique text, creative edits, and voiceover" count as original ([Original Content Guidelines](https://creators.instagram.com/original-content-guidelines/)). The format risk is separate. Instagram says it shows fewer reels that are muted, blurry or low-resolution, have borders, logos or watermarks, or **"have the majority of the image covered by text"** ([Help Center](https://help.instagram.com/1525585517644948); [creators eligibility tips](https://creators.instagram.com/blog/instagram-recommendations-eligibility-tips-creators)). That bears directly on the purple "studio" text cards and the Notes-app typing reels. **[High]**
5. **AI voice.** Meta's Help Center lists "a reel narrated with a realistic AI-generated voiceover" as content that **requires** an AI label ([Meta Help](https://www.meta.com/en-gb/help/artificial-intelligence/1783222608822690/)). Since **Dec 2, 2026**, unlabeled realistic AI content is ineligible for recommendations, and repeat offenders can lose eligibility for the whole profile ([TechCrunch](https://techcrunch.com/2026/12/02/instagram-cracks-down-on-undisclosed-realistic-ai-generated-content/); [Engadget](https://engadget.com/2333080/meta-will-start-penalizing-accounts-that-dont-label-realistic-ai-content)). Instagram says the labels themselves "don't affect distribution". Mosseri, however, said in Oct 2026: "Do we rank AI content as well as we rank non-AI content? Probably not." ([Martin Cid, citing The Verge](https://www.martincid.com/technology-sv/tech-ai/adam-mosseri-instagram-ai-backlash-ai-content-ranking/)). The repo has set `is_ai_generated=true` since 2026-11-07 (commit `d93fd69`). Keep it, and verify that it actually sticks (section 5).
6. **"Engagement bait".** Instagram does not recommend "clickbait or engagement bait" ([guidelines, Apr 2024](https://creators.instagram.com/recommendations-and-originality)). In June 2024 it clarified that comment-and-DM engagement for leads (ManyChat-style "comment X and I'll DM you") is fine. What it treats as bait is engagement where "the end goal is to simply maximize the quantity of engagements" ([SMT, Jun 5 2024](https://www.socialmediatoday.com/news/instagram-clarifies-advice-single-word-ctas-longer-reels/718151/)). The bait that works algorithmically is **send-bait**: content a viewer wants to DM to one specific friend.
7. **Several stated constraints are out of date.** Since 2025-2026 the Graph API (Facebook Login, which this repo uses) supports the following:
   - **Caption polls and comment prompts** (Sep 28, 2026) ([docs](https://developers.facebook.com/documentation/instagram-platform/content-publishing/caption-add-ons)).
   - **Attaching Instagram audio**, meaning trending original sounds and licensed or royalty-free music, to Reels at creation (Jun 1, 2026) ([Audio API](https://developers.facebook.com/documentation/instagram-platform/content-publishing/audio-api)).
   - **`is_ai_generated`** (Jun 22, 2026), **`trial_params`** (Dec 3, 2025) and the **`reels_skip_rate`** metric ([changelog](https://developers.facebook.com/documentation/instagram-platform/changelog/)).

   All of these use the publishing permissions the account already holds. **[High]** A sibling read-only probe on 2026-12-09 (scratchpad `token_capabilities.md`) confirmed that containers with polls, comment prompts and `audio_configuration` all reached FINISHED, and that `ig_audio` returns commercial tracks for this account.
8. **Frequency.** Nothing official says that posting a lot is penalized. Mosseri's guidance is to post as much as you can while keeping quality up ([SMT, Sep 24 2026](https://www.socialmediatoday.com/news/instagram-chief-shares-algorithm-insights-and-posting-tips/831326/)). Buffer (2M+ posts, 100k accounts) found that more posts bring more follower growth and slightly higher reach per post ([Yahoo/Buffer](https://finance.yahoo.com/news/study-suggests-posting-more-often-162918616.html)). No official source says weak posts shrink future test pools. Ranking does use author-level information, so a persistent run of skipped reels plausibly lowers the starting predictions for new ones. That last point is inference. **[Low]**
9. **Trial Reels need about 200 followers** for professional accounts, per the Help Center as reported by [Buffer, Nov 26 2026](https://buffer.com/resources/instagram-trial-reels/), so they are not available yet. The API supports them. Mosseri said reposting the *same* reel repeatedly as trials "is not okay. We're going to crack down on that." ([Zoomsphere AMA log](https://www.zoomsphere.com/blog/instagram-algorithm-2026-what-actually-gets-reach)). **[Medium/Low]**
10. **Hashtags.** Five at most (Dec 18, 2025), and they bring no reach boost. Search ranks by word match plus engagement ([Search card, Dec 1 2026](https://transparency.meta.com/features/explaining-ranking/ig-search/)). **Length.** Reels must be 3 minutes or less to be recommended. Reach rate peaks at 30-60 s ([Socialinsider 2026](https://socialinsider.io/blog/instagram-reels-statistics/)), and the Explore model rewards watching past **11 s** and beyond the 95th percentile of same-length reels.
11. **Feasibility of 100k followers in 12 months.** Typical small brand accounts grow about **38%/year** ([Socialinsider 2025](https://cdn.socialinsider.io/documents/instagram_benchmarks_2025.pdf)), and Reels reach fell **35%** YoY in 2025 ([Metricool via SMT](https://www.socialmediatoday.com/press-release/20251209-instagram-reels-decline-youtube-views-increase-competition-surges-on-link)). 100k needs roughly **20-100M views** at 0.1-0.5% follow-through (my arithmetic, section 16). That is 100-500x the current views per reel, or several reels with millions of views each. It becomes plausible only once the system *repeatedly* produces reels with skip rate under about 50-55% and sends per reach above about 1%. The current format does not.

---

## 1. How a brand-new account's reel is distributed

### 1.1 Eligibility gates (before any ranking)

| Gate | What Instagram says | Source | Conf. |
|---|---|---|---|
| Public / professional | Only public accounts are recommended; Creator/Business accounts are public automatically. | [creators eligibility tips](https://creators.instagram.com/blog/instagram-recommendations-eligibility-tips-creators) | High |
| Account Status | Settings > Account > Account Status shows whether content or the account is ineligible for recommendations. If the account is ineligible, "none of your content will be recommended for a period of time." | [same](https://creators.instagram.com/blog/instagram-recommendations-eligibility-tips-creators) | High |
| Recommendation Guidelines | Not recommended: "Content that users broadly tell us they dislike, such as clickbait or engagement bait"; "Content that is associated with low-quality publishing"; "Content that promotes misleading or deceptive business models"; sensitive or low-quality health/finance content; political content. Repeat violators "may be ineligible for recommendation for a period of time." | [Recommendations & Originality (Apr 30 2024)](https://creators.instagram.com/recommendations-and-originality) | High |
| Originality | Accounts that "primarily post unoriginal reels, photos, or carousels" "may not be seen in recommendations to new audiences." Eligibility returns when "a significant percentage of your recently posted reels, photos, and carousels are considered original in a 30-day period" (rolling). Extended from Reels to photos/carousels on Apr 30, 2026. | [Original Content Guidelines](https://creators.instagram.com/original-content-guidelines/); [TechCrunch Apr 30 2026](https://techcrunch.com/2026/04/30/instagram-restricts-reach-of-content-aggregators-in-new-crackdown/) | High |
| AI disclosure | From Dec 2, 2026, unlabeled realistic AI content is ineligible for recommendations. The test: "if someone could reasonably mistake AI-generated content for a real photo, video, or audio recording, it needs a label." Repeated failures can restrict the whole profile. | [TechCrunch](https://techcrunch.com/2026/12/02/instagram-cracks-down-on-undisclosed-realistic-ai-generated-content/); [Net Influencer](https://www.netinfluencer.com/instagram-bars-unlabeled-realistic-ai-content-from-recommendations/) | High/Medium |
| Reel quality | Instagram aims to show fewer reels that are muted, blurry or low-resolution, contain borders, logos or watermarks, or have "the majority of the image ... covered by text." Recommended: "high-resolution, 9 x 16 vertical videos with no borders, where text does not cover the majority of the screen." | [Help Center](https://help.instagram.com/1525585517644948); [creators eligibility tips](https://creators.instagram.com/blog/instagram-recommendations-eligibility-tips-creators) | High |
| Length | "In order to be recommended, your content has to be 3 minutes or less." Recommendation of up to 3-minute reels started Jan 2025, superseding the June 2024 statement "we won't recommend Reels that are over 90 seconds long." | [creators eligibility tips](https://creators.instagram.com/blog/instagram-recommendations-eligibility-tips-creators); [SMT Jan 2025](https://www.socialmediatoday.com/news/instagram-will-recommend-longer-reels/737913/); [SMT Jun 2024](https://www.socialmediatoday.com/news/instagram-clarifies-advice-single-word-ctas-longer-reels/718151/) | High |

### 1.2 The test pool ("breaking content")

- **Apr 30, 2024:** Instagram added "a new input to ranking that will give smaller creators more distribution." Eligible content is first shown to "a small audience that we think will enjoy it". The best performers go to "a slightly wider audience", and the best of those go wider still ([Instagram](https://creators.instagram.com/recommendations-and-originality)). **[High]**
- **Feb 26, 2025:** for non-followers, a new reel is "shown to a small audience of people we think will enjoy it". Instagram uses "user activity like watch time, retention, shares, likes, and comments" and distributes "based on its engagement, not just the creator's follower count." Creators should watch the share of viewers who stay past 3 s ([Instagram](https://creators.instagram.com/blog/helping-creators-of-all-sizes-break-through)). **[High]**
- **Sep 9, 2026 (Mosseri ranking series):** "Beyond engagement, we also try to value originality, recency, breaking content, and we now have larger AI models to do better at ranking overall" ([Parasocial Magazine](https://www.parasocialmagazine.com/news/mosseri-names-four-instagram-ranking-principles-for-creators/); [SMT Sep 24 2026](https://www.socialmediatoday.com/news/instagram-chief-shares-algorithm-insights-and-posting-tips/831326/)). "Breaking content" means showing public posts from small creators to non-followers to see how people respond. **[Medium-High]**
- **Oct 2026 (Colin & Samir interview):** "a brand new account can get millions of views, which was impossible two years ago" ([Zoomsphere](https://www.zoomsphere.com/blog/instagram-algorithm-2026-what-actually-gets-reach); [YouTube short](https://www.youtube.com/watch?v=-_iiHLXGtM4)). Note "can", not "will". **[Medium]**
- **Not published:** the size of the first pool and the expansion thresholds. One common confusion: the Reels chaining system card says the system keeps "approximately 100 of the most relevant reels" *per viewer request*. That is candidate retrieval, not a creator's test-pool size ([Reels chaining card](https://transparency.meta.com/features/explaining-ranking/ig-reels-chaining/)). **[High that it is not a test-pool figure]**
- **Diagnosis (inference):** with 7 followers, reach of 80-120 means each reel gets its first non-follower test and is not promoted. Reels dropping to 12-60 reach in December means the first test got smaller or fewer reels passed the eligibility and candidate filters (section 2.3).

### 1.3 What the ranking models predict (Meta Transparency Center system cards)

**Instagram Reels chaining** (updated Nov 11, 2025) ([card](https://transparency.meta.com/features/explaining-ranking/ig-reels-chaining/)). The models predict:
- the likelihood you will watch **less than three seconds**. Signals include how often others watched at least 3 s, dismissals, whether the reel was **skipped within two seconds**, and **whether it was viewed with sound on**.
- the likelihood you will **comment** (signals include time spent on the reel by viewers in your country);
- the likelihood you will watch **more than 95%** of reels of the same length;
- the likelihood you will **reshare** a reel;
- the likelihood you will **share it off Instagram**;
- the likelihood you will **follow the author**. Signals include "how many followers the author gained through the reel", so follow conversion is itself an input;
- the likelihood you will click "Interested", or use the reel's audio.

Inputs also include "reel length, similarity to other reels and how well the reel matches content you tend to interact with." **[High]**

**Instagram Explore** (updated Jun 22, 2026) ([card](https://transparency.meta.com/features/explaining-ranking/ig-explore/)). Concrete thresholds named in the predictions:
- "watch less than three seconds of a reel" (negative) and "watch at least 3 seconds of a reel";
- "spend more than five seconds viewing a post";
- "watch a reel for more than **11 seconds** or watch a non-reel for more than 6 seconds";
- "watch more than 95% of a video" and "watch the full length of a reel";
- "watch more of a reel than **95% of users who watched reels of the same length**";
- "The amount of time you're predicted to spend watching a reel";
- like, comment, save, reshare, share off Instagram, follow author, "Not Interested", and "view more than x posts in media chaining where x is the 80% percentile".

Signals include reel-specific viewing behavior "such as whether the sound was on." **[High]**

**Instagram Search** (updated Dec 1, 2026) ([card](https://transparency.meta.com/features/explaining-ranking/ig-search/)). For photos, videos and reels in search results the signals are:
- engagement (saves, likes, profile visits);
- search topic;
- recently viewed or engaged posts;
- **word match** with the query.

"Suggested keywords" are ranked by click-and-action rates in your country. **[High]**

### 1.4 Mosseri's stated priorities (2024-2026)

- **Jan 22, 2025:** "The top three signals that matter most for ranking are watch time, likes and sends." "...pay close attention to average watch time, likes per reach, and sends per reach." "Likes are slightly more important for connected content, and sends are slightly more important for unconnected content." ([SMT](https://www.socialmediatoday.com/news/instagram-shares-algorithm-insights-2025/738034/)) **[High]**
- **Jun 2024:** "I would look at sends per reach. So of the people who saw it, how many of them sent it to a friend?" ([SMT](https://www.socialmediatoday.com/news/instagram-chief-shares-insights-into-its-algorithms-creator-monetization/718540/)) **[High]**
- **Oct-Nov 2026 (Colin & Samir):**
  - sends per reach is "particularly important for that unconnected reach";
  - for a new creator, the metrics to watch are "Sends per reach, likes per reach, and then watch time or average watch time";
  - "If you're a new creator, that's probably one of the most important metrics you could follow";
  - "We focus way less on watch time than all the competition does, but we do care about watch time."

  ([Uppbeat](https://uppbeat.io/blog/creator-news/whats-working-on-instagram-right-now-carousels-and-sends-says-adam-mosseri); [Smashnotes](https://smashnotes.com/p/the-colin-and-samir-show/e/why-instagram-changed-its-mind-on-long-form-video/s/why-does-sends-per-reach-matter-on-instagram); [Zoomsphere](https://www.zoomsphere.com/blog/instagram-algorithm-2026-what-actually-gets-reach)) **[Medium]**
- **Sep 2026:** engagement rate ("of all the people who saw the post, how many of them actually engaged") is more useful than absolute views or likes ([Parasocial](https://www.parasocialmagazine.com/news/mosseri-names-four-instagram-ranking-principles-for-creators/)). **[Medium]**
- **Oct 23, 2026 AMA:** comments are valued, "but it's not the most important part of value by a long shot". Instagram will "focus a lot more on finding reels and photos that you might send to a friend" ([Zoomsphere](https://www.zoomsphere.com/blog/instagram-algorithm-2026-what-actually-gets-reach)). **[Low-Medium: single secondary log of Stories AMAs]**

---

## 2. Diagnostics against @careerstacked's numbers

### 2.1 Skip rate: definition and benchmarks

- **Definition:** "skip rate is the percentage of views from people who decided to skip your reel during those first 3 seconds." It replaced "view rate" in Insights from Aug 2025. Instagram says "a high skip rate means that people didn't find the opening of your Reel engaging." ([SMT, Aug 24 2025](https://www.socialmediatoday.com/news/instagram-adds-retention-insights-reels/758464/)) **[High]**
- **API:** `reels_skip_rate` is "The percentage of views from people who skipped during the first 3 seconds of the reel" (estimated; "in development") ([Media Insights](https://developers.facebook.com/docs/instagram-platform/reference/instagram-media/insights); [changelog Dec 3 2025](https://developers.facebook.com/documentation/instagram-platform/changelog/)). The repo already pulls it (`/home/user/content-machine/app/publishing/insights.py:23`). **[High]**
- **Benchmarks (no official target exists).** Socialinsider, Jan-Jun 2026, 9,771,822 Reels from business pages ([source](https://socialinsider.io/blog/instagram-reels-statistics/)) **[Medium-High: vendor, very large sample, business accounts only]**:

| Followers | Avg skip rate |
|---|---|
| 1-5K | 65.5% |
| 5-10K | 65.3% |
| 10-50K | 63.4% |
| 50-100K | 62.6% |
| 100K-1M | 60.5% |

- **Anecdotes:** a Buffer trial reel with 7,013 views had a **30.7%** skip rate and 9 s average watch time ([Buffer](https://buffer.com/resources/instagram-trial-reels/)). Vendor posts claim reels that doubled their usual views had skip rates of 45% or lower ([search summary](https://www.virallized.com/instagram-skip-rate)). **[Low]**
- **@careerstacked:** typically 80-87%. The top reel last week ("When they ask if you have any questions for them, ask this.") had 66 views at 79% skip (`/home/user/content-machine/REPORT.md`). That is **15-20 points worse than the average small business account**. The opening is the binding constraint, ahead of voice, length or hashtags.
- **Targets (my synthesis):**
  1. Under 65% (parity with average small accounts).
  2. Under 55% (better than average).
  3. Under 45-50% (breakout-candidate territory, anecdotal).

### 2.2 Watch time and completion

- Meta's models reward:
  - getting past **3 s**;
  - getting past **11 s** (reels);
  - watching **>95%** of the video or the **full length**;
  - watching more than **95% of users who watched reels of the same length**.

  ([Explore card](https://transparency.meta.com/features/explaining-ranking/ig-explore/)) **[High]**
- **Implications:**
  - Completion is judged against **same-length** reels, so cutting length does not game the metric by itself.
  - Reels shorter than about 11 s cannot trigger the ">11 s" positive prediction, except perhaps through replays. Educational reels should run **at least 12-15 s**, with the payoff continuing past 11 s.
  - Loopable endings help with "full length".

  (inference from the card) **[Medium]**
- **Retention graph:** "you'll always see a downward slope, but the flatter the line, the more engaged your audience is" ([SMT](https://www.socialmediatoday.com/news/instagram-adds-retention-insights-reels/758464/)). **[High]**
- No official average-watch-time target exists. Mosseri says Instagram weights watch time less than competitors do (section 1.4).

### 2.3 Why reach may be falling in December (ranked hypotheses)

1. **The account's own signal history plus near-zero sends and likes.** The models use author-level features: "information about the person who posted" ([Mosseri 2021/2023](https://about.instagram.com/blog/announcements/shedding-more-light-on-how-instagram-works)) and "how many followers the author gained through the reel" ([Reels card](https://transparency.meta.com/features/explaining-ranking/ig-reels-chaining/)). A long run of 80%+ skips plausibly lowers predicted engagement for new reels, which in turn shrinks first tests. Inference. **[Low-Medium]**
2. **Text-dominant frames and similar-looking templates.** Text-covered frames are explicitly down-weighted ([Help Center](https://help.instagram.com/1525585517644948)). "Similarity to other reels" is a model input; its direction is not stated. **[Medium]**
3. **AI label side effects.** Labels are "informational and don't affect distribution" ([TechCrunch](https://techcrunch.com/2026/12/02/instagram-cracks-down-on-undisclosed-realistic-ai-generated-content/)). Mosseri, though, said AI content "probably" doesn't rank as well. The likely route is audience response, plus the "Your Algorithm" and "Not interested" controls (section 10). A separate risk: if any container was rejected and retried *without* the label (the fallback in `/home/user/content-machine/app/publishing/instagram_meta.py:242-250`), that reel would have gone out unlabeled and is now at risk under the Dec 2 rule. **[Medium/Low]**
4. **Platform-wide Reels saturation.** Metricool: Reels reach -35% YoY in 2025 ([SMT press release](https://www.socialmediatoday.com/press-release/20251209-instagram-reels-decline-youtube-views-increase-competition-surges-on-link)). Seasonality (finals and holidays) is plausible but unverified. **[Medium/Low]**
5. **Measurement timing.** Several reels in the 2026-12-07 report show 0 views. Insights may be read too early, or those reels may not have been distributed at all. Check against `views`/`reach` after 48-72 h. **[Low]**

---

## 3. Sends vs saves vs comments vs likes vs follows

| Action | Official status | Notes / sources |
|---|---|---|
| **Sends (DM shares)** | Top-3 signal and the most important for non-followers. Meta models predict "reshare" and "share off Instagram". | [SMT Jan 2025](https://www.socialmediatoday.com/news/instagram-shares-algorithm-insights-2025/738034/); [Explore card](https://transparency.meta.com/features/explaining-ranking/ig-explore/). People reshare Reels "over 4.5 billion times every day" across IG and FB ([Instagram Feb 2025](https://creators.instagram.com/blog/helping-creators-of-all-sizes-break-through)). **[High]** |
| **Likes** | Top-3 signal; "slightly more important for connected content". | [SMT Jan 2025](https://www.socialmediatoday.com/news/instagram-shares-algorithm-insights-2025/738034/) **[High]** |
| **Watch time** | Top-3 signal, though IG says it weights it less than rivals do. | Section 1.4 **[High/Medium]** |
| **Follows** | Predicted directly; "how many followers the author gained through the reel" is an input. | [Reels card](https://transparency.meta.com/features/explaining-ranking/ig-reels-chaining/) **[High]** |
| **Saves** | Predicted in Explore; an engagement input to Search ranking. Not named in Mosseri's top 3. | [Explore card](https://transparency.meta.com/features/explaining-ranking/ig-explore/); [Search card](https://transparency.meta.com/features/explaining-ranking/ig-search/) **[High]** |
| **Comments** | Predicted ("likelihood you'll comment"), but "not the most important part of value by a long shot". | [Reels card](https://transparency.meta.com/features/explaining-ranking/ig-reels-chaining/); [Zoomsphere AMA log](https://www.zoomsphere.com/blog/instagram-algorithm-2026-what-actually-gets-reach) **[High / Low-Medium]** |
| **Reposts** | Launched Aug 6, 2025: viewers repost public Reels to their followers' feeds, credited to the creator. Repost counts are exposed in the API (Dec 2025 / Apr 2026). | [PetaPixel](https://petapixel.com/2025/08/06/instagram-adds-a-reposts-tab-to-users-profiles-similar-to-tiktok/); [dev blog](https://developers.facebook.com/blog/post/2025/12/03/instragram-api-updates/) **[High]** |

**Sends-per-reach benchmarks:** none official. Marketing blogs cite 0.5-2% as "good" and 2-3%+ as "viral-track" ([search summary incl. Socialinsider share-rate table](https://creatorlanehq.com/blog/watch-time-sends-per-reach-engineering-2026)). **[Low]** Use your own trailing median instead. Shares divided by reach is computable from the API (`shares`, `reach`).

---

## 4. Originality, templated or faceless content, and AI

- **What counts as original:** "work that you wholly created or reflects your unique perspective". Examples that count include "unique text, creative edits, and voiceover", and narration or graphics that "meaningfully re-contextualizes or offers more information." Overlaid text must go beyond describing "what's happening in the photo or video." Borders, watermarks, speed changes and credit-only reposts are "low-effort edits." Screenshots of someone else's work are unoriginal even with credit ([Original Content Guidelines](https://creators.instagram.com/original-content-guidelines/)). **[High]**
- **Templates and other editing apps.** No rule targets self-made templated reels. In Oct 2026 Mosseri reportedly said: "We don't demote content for being created with other apps other than ours" ([Zoomsphere](https://www.zoomsphere.com/blog/instagram-algorithm-2026-what-actually-gets-reach)). **[Low-Medium]** Third-party **watermarks** still reduce reach ([Help Center](https://help.instagram.com/1525585517644948)). **[High]**
- **Faceless and text-heavy formats.** The real risk is the "majority of the image covered by text" down-weighting (section 1.1). Purple gradient cards, chat bubbles and Notes-app screens are text-dominant by design. **[High that the rule exists; magnitude unknown]**
- **AI labels:**
  - **What needs a label.** Realistic AI audio requires one. "A reel narrated with a realistic AI-generated voiceover" is listed as content that needs a label ([Meta Help](https://www.meta.com/en-gb/help/artificial-intelligence/1783222608822690/), via the search snippet because the page body did not render). Cartoons, animation and minor edits are exempt ([TechCrunch](https://techcrunch.com/2026/12/02/instagram-cracks-down-on-undisclosed-realistic-ai-generated-content/)). **[Medium-High]**
  - **Penalty for not labeling (Dec 2, 2026).** The post "can't be recommended to non-followers because it needs an AI label". Repeat offenders face account-level restriction ([Engadget](https://engadget.com/2333080/meta-will-start-penalizing-accounts-that-dont-label-realistic-ai-content)). Detection uses "industry-standard AI signals" in files and self-disclosure ([TechCrunch](https://techcrunch.com/2026/12/02/instagram-cracks-down-on-undisclosed-realistic-ai-generated-content/)). **[High]**
  - **Effect of the label.** Instagram says labels are "informational and don't affect distribution". Mosseri (Oct 16, 2026 AMA): "We do not throttle reach of AI content just for being AI content." Also Mosseri (Oct 28, 2026): "Do we rank AI content as well as we rank non-AI content? Probably not." ([Zoomsphere](https://www.zoomsphere.com/blog/instagram-algorithm-2026-what-actually-gets-reach); [Martin Cid/The Verge](https://www.martincid.com/technology-sv/tech-ai/adam-mosseri-instagram-ai-backlash-ai-content-ranking/)). These fit together if AI content loses ground through *audience response* rather than a direct penalty (inference). **[Medium]**
  - **API flag.** `is_ai_generated=true` on the media container applies the "AI info" label and is readable on IG Media ([changelog Jun 22 2026](https://developers.facebook.com/documentation/instagram-platform/changelog/)). Third-party docs say it cannot be changed after publishing ([Ayrshare](https://www.ayrshare.com/docs/apis/post/social-networks/instagram)). **[High/Medium]**
  - **Mosseri's year-end memo (Dec 31, 2025).** "authenticity is becoming infinitely reproducible". Rawness becomes "proof" of reality. Instagram will label AI content, surface credibility signals about who is posting, and "improve ranking for originality." The creator's test becomes whether you can make "something only you could make" ([Threads](https://www.threads.com/@mosseri/post/DS76UiklIDf/looking-forward-to-one-significant-interesting-is-that-authenticity-is-becoming)). **[High]**
- **Evidence on AI voice and audience response (weak):**
  - Robotic AI voices "quickly signaled low effort and reduced trust" (qualitative study, [arXiv PaperTok](https://arxiv.org/html/2601.18218)).
  - A vendor test found voice *quality* matters more than whether it is human or AI ([TechSmith](https://www.techsmith.com/blog/ai-voices-avatars-in-training-videos/)).
  - In Buffer's single test, the trending-audio version of a reel got 24% more views than the voiceover version ([Buffer](https://buffer.com/resources/instagram-trial-reels/)).

  **[Low]**
- **Implications for the voice.**
  - The synthetic voice costs on two fronts: quality (sound-on viewing is a modeled signal) and a mandatory AI label.
  - Options: make the voice much more natural (prosody, pacing, fewer words); and/or run **voice-free variants**. Voice-free means on-screen text plus native audio via the Audio API, with motion visuals so text does not dominate the frame.
  - Voice-free variants need no AI label. Pillow-rendered graphics are not photorealistic AI imagery, and LLM-written text is not covered by the label rule (inference from the rule's scope). **[Medium]**

---

## 5. "Engagement bait": what is penalized and what is rewarded

- **Guidelines:** Instagram tries not to recommend "Content that users broadly tell us they dislike, such as clickbait or engagement bait" ([Apr 30 2024](https://creators.instagram.com/recommendations-and-originality)). An archive analysis reports that this explicit line disappeared from the Help Center page around Apr 2025, with no announcement ([Aubrium, with Wayback links](https://aubrium.com/blog/engagement-bait-policy)). **[High for the 2024 text; Low-Medium for the removal]**
- **Clarification of Jun 5, 2024 ([SMT](https://www.socialmediatoday.com/news/instagram-clarifies-advice-single-word-ctas-longer-reels/718151/)) [High]:**
  - Original @creators example of what is not recommended: "asking people to comment with a specific word, number, or emoji."
  - Clarification: "Open-ended questions and calls-to-action are a great way to engage with your audience."
  - "Earnestly engaging with your audience in the comments and DMs to connect personally..." is fine.
  - The problem is when "the end goal is to simply maximize the quantity of engagements."
  - "creators can still use 3rd party services such as ManyChat."
- **Facebook's explicit definition:** posts that request "votes, shares, comments, tags, likes, or other reactions" are demoted, with exceptions for genuine help requests. Scope is "on Facebook" ([Meta CDG](https://transparency.meta.com/features/approach-to-ranking/content-distribution-guidelines/engagement-bait)). Meta demotes accounts that "repeatedly share engagement bait" ([Meta](https://transparency.meta.com/enforcement/taking-action/repeatedly-posting-low-quality-content/)). **[High for Facebook; relevance to IG Reels Medium]**
- **Niche evidence:** posts that offer a real resource behind a keyword are outperforming in this niche. Examples: "Comment 'TFT' and I will send you all the project file information!" at 287.5x usual engagement; "Comment 'Cool Jobs' and we'll send you a link to roles that are remote!" at 11.9x (`/home/user/content-machine/REPORT.md`, 2026-12-07). These sit inside the Jun 2024 carve-out *when a DM actually delivers value*. **[Medium]**
- **Sanctioned engagement tools now available through the API (Sep 28, 2026)** ([docs](https://developers.facebook.com/documentation/instagram-platform/content-publishing/caption-add-ons)) **[High]**:
  - **Polls:** `poll_attachment={"option_a":"…","option_b":"…"}`, with 2-4 options of 1-25 characters each.
  - **Comment prompts:** `is_comment_prompt_used=true`. The caption becomes the prompt.
  - One add-on per post. Feed, Reels and carousels only. **Instagram API with Facebook Login only.** Write-once.
  - Check `caption_add_on_attachment_status` (`POLL_CREATION_FAILURE` / `PROMPT_CREATION_FAILURE`). Publishing can succeed even if the add-on fails.
  - Reading prompt-response usernames needs `instagram_manage_comments`. The live token has it, per the sibling probe on 2026-12-09.
- **Engagement design that fits the evidence (synthesis):**
  - **Send-bait (rewarded most).** One specific recipient and one concrete use. Examples: "Send this to the friend applying to Stripe", "your roommate who keeps getting ghosted". Time-sensitive roles with pay and deadline. Company-specific question banks.
  - **Native comment prompts** on opinion or experience questions that have real answers, such as "What's the worst interview question you got this season?".
  - **Polls** on pay and offer dilemmas ("$48/hr remote vs $55/hr in-office?").
  - **Utility worth saving or following:** checklists, "Part 2 tomorrow" series.
  - **Avoid** "comment YES", "like if", "tag 3 friends", fake scarcity and inflated pay claims. Pay claims also touch the "misleading or deceptive business models" category.

---

## 6. Posting frequency: does 5/day of low performers hurt?

- **Official position: no frequency penalty, and more posting generally helps:**
  - "prioritize quality over quantity ... But in general, posting more will help" (Jan 2025 roundup, secondary). Mosseri cautioned against a sudden jump from weekly to 3-4/day because it can alienate followers ([Inman, Mar 7 2025](https://www.inman.com/2025/03/07/head-of-instagram-reveals-secrets-to-social-media-success/)). **[Medium]**
  - Sep 2026: creators "post as much as they can to increase their chances of having a hit" while managing burnout. Without ranking, feeds get "overrun with content from accounts that post the most" ([SMT](https://www.socialmediatoday.com/news/instagram-chief-shares-algorithm-insights-and-posting-tips/831326/)). **[Medium]**
  - Oct 2026 AMAs: deleting a post "is not going to affect the reach of anything else you post"; scheduling does not hurt reach; several trial reels per day is "totally fine" ([Zoomsphere](https://www.zoomsphere.com/blog/instagram-algorithm-2026-what-actually-gets-reach)). **[Low-Medium]**
- **Data:** Buffer (Aug 13, 2025; 2M+ posts; about 100k accounts; feed posts including Reels) ([Yahoo/Buffer](https://finance.yahoo.com/news/study-suggests-posting-more-often-162918616.html)) **[Medium]**:
  - 3-5 posts/week more than doubles follower growth vs 1-2/week.
  - Reach per post is +12% at 3-5/week and +24% at 10+/week.
- **Known frequency problems were Stories-only.** Heavy Story posting suppressing reach was treated as a bug and fixed in Sep 2025 ([Engadget](https://www.engadget.com/social-media/instagram-fixed-an-issue-that-caused-posting-multiple-stories-to-tank-your-reach-184714482.html)). **[Medium]**
- **Does a weak history shrink test pools?** No official statement says so. Author-level inputs exist (sections 1.3 and 2.3), so a long run of weak reels plausibly lowers starting predictions. Treat this as an informed hypothesis. **[Low]**
- **Playback quality follows views.** Instagram serves lower-quality encodes for videos that are not watched much and biases "to higher quality" for creators who drive more views ([Engadget, Oct 2024](https://www.engadget.com/social-media/mosseri-confirms-instagram-reduces-video-quality-for-posts-that-arent-raking-in-views-233033536.html)). Part of the perceived "low video quality" is therefore a *consequence* of low views. **[High]**
- **Implications:**
  - 5/day is not the cause by itself.
  - Each reel spends a test pool, though, and five near-identical text templates a day generate five weak signals a day.
  - Use the volume for **structured experiments** (distinct hooks, visual openings and audio choices) with automatic retirement of formats whose skip rate stays above 75%.
  - Alternatively, cut to about 3/day of higher quality until skip rate is under 65%. Both are defensible. The evidence does not support "more of the same".

---

## 7. Trial Reels

- **Mechanics:** shown to non-followers first. Insights arrive after about 24 h. The creator can opt in to auto-share with followers "if it performs well based on the views it receives within the first 72 hours" ([Meta, Dec 2024](https://about.fb.com/news/2024/12/trial-reels-try-content-non-followers-first/); [SMT](https://www.socialmediatoday.com/news/instagram-launches-trial-reels-audience-sampling/735136/)). **[High]**
- **Eligibility:** public, recommendation-eligible, **200 followers for Creator/Business** (1,000 for personal), per the Help Center as summarized by [Buffer (Nov 26 2026)](https://buffer.com/resources/instagram-trial-reels/) (Help Center: https://help.instagram.com/1013292530224018/). Trial reels cannot include collab partners. **[Medium]**
- **API:** `trial_params={"graduation_strategy":"MANUAL"|"SS_PERFORMANCE"}`. REELS only. No endpoint to graduate a trial or read its status. The docs state no eligibility rules ([IG User Media](https://developers.facebook.com/docs/instagram-platform/instagram-graph-api/reference/ig-user/media); [Content Publishing](https://developers.facebook.com/docs/instagram-platform/content-publishing/)). **[High]**
- **Limits and policing:**
  - Instagram has capped the number of trial reels per 30-day window; the number is unpublished ([Metricool news](https://metricool.com/instagram-news/); [Pepper roundup](https://www.pepperagency.com/blog/every-instagram-update-adam-mosseri-has-shared-in-2026---updated-october-2026)). **[Low-Medium]**
  - Mosseri (Oct 16, 2026): experimenting is fine, but reposting the same reel as trials repeatedly "is not okay. We're going to crack down on that." ([Zoomsphere](https://www.zoomsphere.com/blog/instagram-algorithm-2026-what-actually-gets-reach)). **[Low-Medium]**
- **Anecdotal performance:** many trials top out around 116-200 views ([Buffer](https://buffer.com/resources/instagram-trial-reels/)). **[Low]**
- **Repo status:** gated at at least 200 followers with `SS_PERFORMANCE` (`/home/user/content-machine/app/config.py:103-105`, `app/publishing/instagram_meta.py:210-240`). That matches the evidence.
- **Implication:** irrelevant until 200 followers. At 7 followers, every normal reel already *is* a non-follower test.

---

## 8. "Your Algorithm" and interest controls

- **Launch:** Dec 10, 2025 (US, Reels). Users see AI-inferred topics, add or remove topics, and can share them to Stories. "Using AI, you can now more easily view and personalize the topics that shape your Reels." ([Engadget](https://www.engadget.com/social-media/instagram-will-let-you-control-which-topics-its-algorithm-recommends-133002612.html); [Hypebeast](https://hypebeast.com/2025/12/instagram-launches-your-algorithm-controls-for-reels)) **[High]**
- **Later:** rolled out to English-speaking users globally. The system still weighs watching, liking and skipping ([Digital Trends](https://www.digitaltrends.com/social-media/you-can-now-choose-the-kind-of-content-you-see-on-instagram-reels/)). Reported expansion to Explore and Feed during 2026 ([Pepper](https://www.pepperagency.com/blog/every-instagram-update-adam-mosseri-has-shared-in-2026---updated-october-2026)). **[Medium / Low-Medium]**
- **Implication:**
  - Interest matching now has explicit user input. Each reel must be classifiable into a topic users opt into, such as "internships", "software engineering", "job search", "coding interviews" or "tech careers".
  - Keep the account's topic stable, and say the topic in the first spoken line, the on-screen text and the caption.

---

## 9. Search, SEO and hashtags

- **Search ranking:** word match plus engagement plus search topic (section 1.3) ([Search card](https://transparency.meta.com/features/explaining-ranking/ig-search/)). Instagram's guidance: use a handle or name related to the content, keywords in the bio, and "Put keywords and hashtags in the caption, not the comments" ([creators eligibility tips](https://creators.instagram.com/blog/instagram-recommendations-eligibility-tips-creators)). **[High]**
- **Google indexing:** public posts from professional accounts have been indexable by Google since July 2025 ([Sendible](https://www.sendible.com/insights/how-to-optimise-instagram-posts-for-google-search)). **[Medium]**
- **Hashtags:**
  - "Instagram will gradually update the number of hashtags that you can include in a caption for a reel or post to five" (Dec 18, 2025) ([SMT](https://www.socialmediatoday.com/news/instagram-implements-new-limits-on-hashtag-use/808309/)).
  - "Hashtags are no longer a primary way to increase your reach" (Apr 2025) ([SMT](https://www.socialmediatoday.com/news/instagram-chief-answers-creator-questions/744813/)).
  - The API docs still say "30 hashtags" ([IG User Media](https://developers.facebook.com/docs/instagram-platform/instagram-graph-api/reference/ig-user/media)).

  **[High]** The repo already caps at 3-4 (`app/writing/caption_writer.py:13`, `app/writing/formats.py`).
- **Implications:**
  - Hashtags and a seeded first comment will not move reach.
  - Lead captions with the phrase a student would type ("software engineering internship summer 2027 paid"), and repeat it on screen and in speech.

---

## 10. Best reel length for educational content

- **Eligibility:** up to 3 minutes ([creators eligibility tips](https://creators.instagram.com/blog/instagram-recommendations-eligibility-tips-creators)). **[High]**
- **Reach rate by length** (Socialinsider, 9.77M business Reels, Jan-Jun 2026) ([source](https://socialinsider.io/blog/instagram-reels-statistics/)) **[Medium]**:

| Length | Reach rate |
|---|---|
| <30 s | 5.2% |
| **30-60 s** | **5.6%** |
| 60-90 s | 5.3% |
| 90-120 s | 4.3% |
| >120 s | 3.5% |

- Small-sample and vendor studies conflict (15-30 s vs 45-60 s best) ([OpusClip](https://www.opus.pro/blog/ideal-instagram-reels-length)). **[Low]**
- **Synthesis:**
  - Single tip or interview line: 15-35 s (at least 12 s to cross the 11 s prediction), with a loop.
  - Lists, roundups and pay tiers: 30-60 s.
  - Avoid going over 90 s until retention proves it works.

---

## 11. Collabs

- **API:**
  - `collaborators`: up to 3 usernames (Feed image, Reels, Carousel) ([IG User Media](https://developers.facebook.com/docs/instagram-platform/instagram-graph-api/reference/ig-user/media)).
  - The invitee must accept. Since Dec 3, 2025 apps can fetch and accept collab invites ([dev blog](https://developers.facebook.com/blog/post/2025/12/03/instragram-api-updates/)).
  - Trial reels cannot include collaborators ([Buffer](https://buffer.com/resources/instagram-trial-reels/)).

  **[High/Medium]**
- **Evidence:**
  - Academic study (100 collab posts): collab reach "is not merely additive" and tracks a weighted average of each account's reach. **Only the smaller account benefits**, and the larger may be disadvantaged ([JDSMM 2026](https://ideas.repec.org/a/aza/jdsmm0/y2026v13i4p363-376.html)). **[Medium]**
  - Emplifi (520k brand posts): accepted collabs drive more shares and reposts ([Emplifi](https://emplifi.io/resources/instagram-collaborations-boost-organic-engagement/)). **[Low-Medium, vendor]**
- **Implication:**
  - Collabs could help a 7-follower account a lot, but partners have little incentive and acceptance needs a human.
  - Treat this as a later outreach item (CS clubs, student orgs, small career creators). Keep the `collaborators` parameter plumbed but off by default.

---

## 12. API capabilities that change the stated constraints (all Facebook Login; this repo calls `graph.facebook.com`)

| Capability | Date | What it enables | Requirements / caveats | Source |
|---|---|---|---|---|
| `trial_params` | Dec 3, 2025 | Trial Reels via API | REELS only. About 200 followers needed in practice. No status endpoint. | [changelog](https://developers.facebook.com/documentation/instagram-platform/changelog/) |
| `reels_skip_rate`, repost counts | Dec 3, 2025 | Skip rate and reposts in insights | Estimated / in development | [Media Insights](https://developers.facebook.com/docs/instagram-platform/reference/instagram-media/insights) |
| Collab invites fetch/accept | Dec 3, 2025 | Programmatic collab acceptance | `instagram_basic` | [dev blog](https://developers.facebook.com/blog/post/2025/12/03/instragram-api-updates/) |
| Engagement fields | Apr 22, 2026 | `reposts_count`, `saved_count`, `shares_count` | n/a | [Releasebot summary](https://releasebot.io/updates/meta/instagram-platform) |
| **Audio API** | **Jun 1, 2026** | `GET /ig_audio?audio_type=music\|original_sound[&search_query=]` returns **trending** audio by default. Attach with `audio_configuration={audio_id, audio_volume 1-100, video_volume 1-100}` on the REELS container. | `instagram_basic` + `instagram_content_publish`. Business/Creator account with a linked Page. **Not** on Instagram Login. The docs call for a User access token. Results are audio "authorized for third party use". No preview. **Verified for this account:** a sibling probe on 2026-12-09 (scratchpad `token_capabilities.md`) found the live token is a long-lived USER token. `GET ig_audio?audio_type=music` returned 25 commercial tracks, and containers with `audio_configuration` reached FINISHED. | [Audio API](https://developers.facebook.com/documentation/instagram-platform/content-publishing/audio-api) |
| `is_ai_generated` | Jun 22, 2026 | AI info label at publish; readable on IG Media | Write-once | [changelog](https://developers.facebook.com/documentation/instagram-platform/changelog/) |
| **Caption add-ons** | **Sep 28, 2026** | Polls (2-4 options) or comment prompts on Reels and feed posts | FB Login only. One per post. Write-once. Check `caption_add_on_attachment_status`. **Verified:** containers with `poll_attachment` and with `is_comment_prompt_used` reached FINISHED on 2026-12-09 (sibling probe; nothing published). Whether they render can only be confirmed after publishing, via `GET /{media}/poll_attachment` and `/prompt_response`. | [Caption add-ons](https://developers.facebook.com/documentation/instagram-platform/content-publishing/caption-add-ons) |
| Publishing limit | current | **100 API-published posts per 24 h** (carousel = 1) | The docs also mention 50 in the carousel section | [Content Publishing](https://developers.facebook.com/docs/instagram-platform/content-publishing/) |
| Still not available | n/a | `alt_text` for Reels; stickers in Reels; music on API carousels (the Audio API covers Reels only) | n/a | [Content Publishing](https://developers.facebook.com/docs/instagram-platform/content-publishing/) |

**Relevance:**
- Instagram's own advice is that "Adding audio can help posts reach more people" ([Instagram Feb 2025](https://creators.instagram.com/blog/helping-creators-of-all-sizes-break-through)). The Audio API lets the bot use library audio instead of baked-in music. Remove the baked-in bed when attaching, to avoid double music.
- Carousels with music can now appear in the Reels viewer ([Uppbeat](https://uppbeat.io/blog/creator-news/whats-working-on-instagram-right-now-carousels-and-sends-says-adam-mosseri)). API carousels cannot get library music, which is consistent with the Sunday carousels reaching about 1 account (followers-only distribution; inference).

---

## 13. Video quality and specifications

- **Reels spec (API):**
  - MP4/MOV with the moov atom at the front, no edit lists.
  - H.264/HEVC, progressive, closed GOP, 4:2:0.
  - 23-60 fps; at most 1920 px wide; 9:16 recommended.
  - VBR, 25 Mbps maximum.
  - AAC, 48 kHz maximum, 128 kbps.
  - 3 s-15 min; 300 MB maximum.
  - Covers: JPEG, sRGB, 9:16, 8 MB maximum.

  ([IG User Media](https://developers.facebook.com/docs/instagram-platform/instagram-graph-api/reference/ig-user/media)) **[High]**
- **Implications:**
  - Encode near spec: 1080x1920, 30 fps, H.264 High, about 8-15 Mbps VBR, faststart, AAC 128k/48k.
  - Use full-bleed 9:16 with no borders or letterboxing.
  - Text-safe areas should not cover most of the frame.
  - Because Instagram down-shifts quality for low-view reels (section 6), fixing retention also fixes how the video "looks" to viewers.

---

## 14. Growth rates for new accounts and what predicts a breakout

- **Benchmarks:**
  - Socialinsider 2025 (brand accounts, Jan 2023-Dec 2024) ([PDF](https://cdn.socialinsider.io/documents/instagram_benchmarks_2025.pdf)) **[Medium]**:
    - 1-5K accounts average **308 views/Reel** and grow **38% YoY**.
    - Reels view rate is 20% of followers for 1-5K accounts.
  - Socialinsider 2026: Reels reach about 9.78% of followers for 1-5K accounts, and small brand accounts post about 8 Reels/month ([source](https://socialinsider.io/blog/instagram-reels-statistics/)). **[Medium]**
  - Metricool: Reels reach -35% YoY in 2025 ([SMT](https://www.socialmediatoday.com/press-release/20251209-instagram-reels-decline-youtube-views-increase-competition-surges-on-link)). **[Medium]**
  - Blogs put 0 to 10k followers at 6-24 months for consistent posters. No independent dataset exists ([Virallized](https://www.virallized.com/how-long-does-it-take-to-grow-an-instagram-account)). **[Low]**
  - Mosseri: brand-new accounts "can" get millions of views. Instagram's example account @pov_husband went from 0 to 2M+ followers in under a year with 1.2B views ([Instagram Feb 2025](https://creators.instagram.com/blog/helping-creators-of-all-sizes-break-through)). That is an extreme outlier.
- **Breakout predictors** (from the system cards and Mosseri; thresholds where they exist):
  1. A low share of viewers leaving before 3 s (skip rate). Average for small accounts is about 65%; breakout candidates are below about 50% (anecdotal).
  2. Many viewers passing 11 s and watching more than the 95th percentile of same-length reels, or to the end.
  3. Sends per reach, the dominant non-follower signal (no official number; heuristics are 1-3%+).
  4. Follows per reach. "followers the author gained through the reel" is a direct input.
  5. Likes per reach and comments.
  6. Sound-on viewing.
  7. Passing every eligibility gate (original; labeled if AI; no watermark; not text-dominant; 3 minutes or less).

  **[High for the signals; Low for the numeric heuristics]**
- **Feasibility arithmetic (mine) [Low-Medium]:**
  - 100k followers in about 12 months is about 275 net follows per day.
  - Follow-through observed in one Buffer trial was 6 follows per 7,013 views (0.09%) ([Buffer](https://buffer.com/resources/instagram-trial-reels/)).
  - At 0.1% follow-through, 100k needs about **100M views/year**. At 0.5% (strong niche series), about **20M views/year**.
  - At 5 posts/day (about 1,825/year), that averages **about 11k-55k views per reel**, against about 100 today. Alternatively, a few reels with millions of views and strong follow-through.
- **Verdict:**
  - Not achievable with the current metric profile.
  - It becomes *possible, not likely*, if the pipeline reliably hits skip rate under 55% and sends per reach above 1%, and converts viewers with a clear follow promise (series, daily job drops).
  - Treat 100k/12 months as a stretch target and track leading indicators weekly: skip rate, 11 s pass-through, sends/reach, follows/1k views.

---

## 15. Timeline: late 2025 to Dec 2026 changes relevant to this account

| Date | Change | Source |
|---|---|---|
| Jul 2025 | Google can index public posts from professional accounts | [Sendible](https://www.sendible.com/insights/how-to-optimise-instagram-posts-for-google-search) |
| Aug 6, 2025 | Reposts, Friends tab, Map | [PetaPixel](https://petapixel.com/2025/08/06/instagram-adds-a-reposts-tab-to-users-profiles-similar-to-tiktok/) |
| Aug 2025 | Skip rate replaces view rate; retention graph | [SMT](https://www.socialmediatoday.com/news/instagram-adds-retention-insights-reels/758464/) |
| Aug-Oct 2025 | Meta AI voice translation and lip-sync for Reels; all public IG accounts, in-app (no API parameter found) | [TechCrunch](https://techcrunch.com/2025/08/19/meta-rolls-out-ai-powered-translations-to-creators-globally-starting-with-english-and-spanish/); [Instagram](https://creators.instagram.com/blog/meta-ai-translations) |
| Sep 2025 | Stories over-posting reach bug fixed | [Engadget](https://www.engadget.com/social-media/instagram-fixed-an-issue-that-caused-posting-multiple-stories-to-tank-your-reach-184714482.html) |
| Nov 11, 2025 | Reels chaining system card updated | [Meta](https://transparency.meta.com/features/explaining-ranking/ig-reels-chaining/) |
| Dec 3, 2025 | API: trial reels, `reels_skip_rate`, reposts, collab invites, delete media | [dev blog](https://developers.facebook.com/blog/post/2025/12/03/instragram-api-updates/) |
| Dec 10, 2025 | "Your Algorithm" (Reels topics) | [Engadget](https://www.engadget.com/social-media/instagram-will-let-you-control-which-topics-its-algorithm-recommends-133002612.html) |
| Dec 18, 2025 | 5-hashtag cap | [SMT](https://www.socialmediatoday.com/news/instagram-implements-new-limits-on-hashtag-use/808309/) |
| Dec 31, 2025 | Mosseri: "authenticity is becoming infinitely reproducible" | [Threads](https://www.threads.com/@mosseri/post/DS76UiklIDf/looking-forward-to-one-significant-interesting-is-that-authenticity-is-becoming) |
| Apr 30, 2026 | Originality rules extended to photos/carousels; aggregators lose recommendations | [TechCrunch](https://techcrunch.com/2026/04/30/instagram-restricts-reach-of-content-aggregators-in-new-crackdown/) |
| Jun 1, 2026 | Audio API | [Meta](https://developers.facebook.com/documentation/instagram-platform/content-publishing/audio-api) |
| Jun 22, 2026 | `is_ai_generated` API; Explore card updated | [changelog](https://developers.facebook.com/documentation/instagram-platform/changelog/) |
| Sep 2026 | Mosseri ranking series (originality, recency, breaking content, larger models) | [SMT](https://www.socialmediatoday.com/news/instagram-chief-shares-algorithm-insights-and-posting-tips/831326/) |
| Sep 28, 2026 | API caption polls and comment prompts | [Meta](https://developers.facebook.com/documentation/instagram-platform/content-publishing/caption-add-ons) |
| Oct 2026 | Mosseri AMAs and Colin & Samir interview (sends per reach; AI "probably" ranks lower) | [Zoomsphere](https://www.zoomsphere.com/blog/instagram-algorithm-2026-what-actually-gets-reach); [Uppbeat](https://uppbeat.io/blog/creator-news/whats-working-on-instagram-right-now-carousels-and-sends-says-adam-mosseri) |
| Nov 2026 | Trial-reel cap per 30 days (number unpublished) | [Metricool](https://metricool.com/instagram-news/) |
| Dec 1, 2026 | Search system card updated | [Meta](https://transparency.meta.com/features/explaining-ranking/ig-search/) |
| Dec 2, 2026 | Unlabeled realistic AI content (incl. audio) ineligible for recommendations; account-level for repeat offenders | [TechCrunch](https://techcrunch.com/2026/12/02/instagram-cracks-down-on-undisclosed-realistic-ai-generated-content/) |

---

## 16. Recommendations (prioritized; none require new permissions unless marked)

1. **Treat the first 1.5 s as the product.**
   - Add a render-time "hook gate": visible motion or change within 0.3-0.5 s; no empty or slow-typing opening frames; the payoff stated in the first spoken line *and* on screen; sound that is worth hearing from frame 1.
   - Auto-retire any format or hook family whose trailing skip rate stays above 75% after 10 posts.
   - Target under 65%, then under 55%.
   - Evidence: sections 2.1 and 1.3.
2. **Engineer send-worthiness.** Every reel names a recipient or use case ("send this to…"), carries time-sensitive specifics (company, pay, deadline, link-in-bio page) or a "steal this" artifact. Track shares/reach per format and promote formats above 1%. Evidence: sections 1.4 and 3.
3. **Use API comment prompts and polls** (FB Login, already in use). Polls go on pay and offer dilemmas, comment prompts on experience questions. One add-on per post. On `caption_add_on_attachment_status` failure, log it and continue. Evidence: section 5.
4. **A/B the Audio API.**
   - Arm A: current baked music.
   - Arm B: Instagram library audio (trending `music` or `original_sound`) at low `audio_volume` under the voice, with baked music removed.
   - Arm C: voice-free text and motion with library audio, unlabeled.
   - Degrade gracefully if `/ig_audio` refuses the Page token.
   - Evidence: section 12; [Buffer](https://buffer.com/resources/instagram-trial-reels/) anecdote (trending audio beat voiceover by 24%).
5. **Keep `is_ai_generated=true` on every synthetic-voice reel, and stop the fallback from silently dropping it.** Retry without *only* the rejected field. Periodically `GET /{media-id}?fields=is_ai_generated` and alert on `false` for voiced reels. Evidence: section 4.
6. **Reduce text dominance.** Redesign the studio cards, Notes and chat formats so the frame has a visual subject: UI-style mockups, resume visuals, code, charts, a moving cursor. Keep text to well under half the frame and add motion. Evidence: section 1.1.
7. **Upgrade the voice for naturalness, or use less of it.** Fewer words, varied prosody, emphasis on numbers, no robotic cadence. The "viewed with sound on" signal and audience trust both depend on it. Evidence: sections 1.3 and 4.
8. **Length policy.** Tips 15-35 s (at least 12 s), roundups and pay tiers 30-60 s, nothing over 90 s for now. Design loops. Evidence: sections 2.2 and 10.
9. **Search-first captions.** First line is the exact search phrase. Repeat keywords on screen and in speech. Use 3-5 specific hashtags; this already holds. Evidence: section 9.
10. **Cadence.** Keep 3-5/day only if each slot tests a *distinct* hypothesis; otherwise drop to about 3 better reels per day until skip rate is under 65%. No official penalty exists either way. Evidence: section 6.
11. **Carousels.** API carousels cannot carry library music, so they will not enter the Reels viewer. Render the Sunday roundup as a Reel, or accept followers-only reach. Evidence: section 12.
12. **Encoding at spec.** Evidence: section 13.
13. **Trial reels.** Keep them gated at 200 followers. Never re-trial an identical reel. Evidence: section 7.
14. **(Needs new permission, so build behind a flag.)** Comment-keyword to DM ("Comment INTERN and I'll DM the 40-role list") via Private Replies.
    - Needs `instagram_manage_comments` (already granted) plus `pages_messaging` / `instagram_manage_messages` (NOT granted). The owner must also turn on Messages > Connected tools > "Allow access to messages" ([Private Replies](https://developers.facebook.com/docs/instagram-platform/private-replies/); [Comment Moderation](https://developers.facebook.com/docs/instagram-platform/comment-moderation)).
    - It is within Instagram's Jun 2024 carve-out only if the DM delivers real value.
    - Probe `/me/permissions` at runtime and enable automatically once granted. Never promise a DM in a caption until the capability is live.
    - Until then, a no-new-permission variant: "Comment INTERN and I'll reply with the link". The bot replies publicly with the link-in-bio jobs page anchor via `POST /{comment-id}/replies`, which needs only the already-granted `instagram_manage_comments`.
15. **Owner manual checks when back (no API):**
    - Account Status, Recommendation eligibility.
    - Whether any reel shows "needs an AI label".
    - Optionally enable sharing Reels to Facebook in Accounts Center (the `crossposted_views` / `facebook_views` metrics exist).
    - Meta AI translations, which are in-app only.

---

## 17. Open questions (not resolvable from public sources)

- How large the first test pool is and what expansion thresholds apply. Instagram has never published either.
- Whether author-level history (persistently high skip) measurably lowers starting predictions for new reels.
- Whether the AI info label lowers distribution in practice for educational content. Official: no. Mosseri: AI content "probably" ranks lower.
- Whether Kokoro output is being *detected* as AI audio. Self-labeling makes this moot for distribution, but it matters for voice-free experiments.
- How `audio_volume` maps to loudness, and whether library audio renders as expected under a voiceover. The sibling probe settled API access: USER token, 25 tracks returned, containers FINISHED. A published test is still needed.
- Whether poll votes and comment-prompt responses feed ranking as interactions.
- How `trial_params` behaves for accounts under 200 followers (error vs silent ignore). The repo gates it anyway.
- Whether more than 5 hashtags via the API fail, are truncated, or are silently accepted. The repo already stays at 5 or fewer.
- Whether the API `shares` metric separates DM sends from Story shares and reposts.

---

## Sources (primary first)

- Meta Transparency Center system cards: [Reels chaining](https://transparency.meta.com/features/explaining-ranking/ig-reels-chaining/), [Explore](https://transparency.meta.com/features/explaining-ranking/ig-explore/), [Search](https://transparency.meta.com/features/explaining-ranking/ig-search/)
- Instagram for Creators: [Recommendations & Originality (Apr 30 2024)](https://creators.instagram.com/blog/recommendations-and-originality), [Guidelines page](https://creators.instagram.com/recommendations-and-originality), [Helping creators of all sizes break through (Feb 26 2025)](https://creators.instagram.com/blog/helping-creators-of-all-sizes-break-through), [Original Content Guidelines](https://creators.instagram.com/original-content-guidelines/), [Recommendations eligibility tips](https://creators.instagram.com/blog/instagram-recommendations-eligibility-tips-creators), [Meta AI translations](https://creators.instagram.com/blog/meta-ai-translations)
- Instagram Help Center: [Reels recommendations](https://help.instagram.com/1525585517644948), [Trial reels](https://help.instagram.com/1013292530224018/)
- Meta developer docs: [Content Publishing](https://developers.facebook.com/docs/instagram-platform/content-publishing/), [IG User Media](https://developers.facebook.com/docs/instagram-platform/instagram-graph-api/reference/ig-user/media), [Media Insights](https://developers.facebook.com/docs/instagram-platform/reference/instagram-media/insights), [Changelog](https://developers.facebook.com/documentation/instagram-platform/changelog/), [Dev blog Dec 3 2025](https://developers.facebook.com/blog/post/2025/12/03/instragram-api-updates/), [Audio API](https://developers.facebook.com/documentation/instagram-platform/content-publishing/audio-api), [Caption add-ons](https://developers.facebook.com/documentation/instagram-platform/content-publishing/caption-add-ons), [Private Replies](https://developers.facebook.com/docs/instagram-platform/private-replies/), [Comment Moderation](https://developers.facebook.com/docs/instagram-platform/comment-moderation)
- Meta policy: [Engagement bait (Facebook CDG)](https://transparency.meta.com/features/approach-to-ranking/content-distribution-guidelines/engagement-bait), [Repeatedly posting low-quality content](https://transparency.meta.com/enforcement/taking-action/repeatedly-posting-low-quality-content/), [Labeling AI content](https://transparency.meta.com/governance/tracking-impact/labeling-ai-content), [Meta Help: AI labels](https://www.meta.com/en-gb/help/artificial-intelligence/1783222608822690/), [Trial Reels launch (Dec 2024)](https://about.fb.com/news/2024/12/trial-reels-try-content-non-followers-first/), [Mosseri 2021/2023 explainer](https://about.instagram.com/blog/announcements/shedding-more-light-on-how-instagram-works)
- Mosseri statements: [Threads year-end memo](https://www.threads.com/@mosseri/post/DS76UiklIDf/looking-forward-to-one-significant-interesting-is-that-authenticity-is-becoming); [SMT Jan 22 2025](https://www.socialmediatoday.com/news/instagram-shares-algorithm-insights-2025/738034/); [SMT Jun 10 2024](https://www.socialmediatoday.com/news/instagram-chief-shares-insights-into-its-algorithms-creator-monetization/718540/); [SMT Jun 5 2024](https://www.socialmediatoday.com/news/instagram-clarifies-advice-single-word-ctas-longer-reels/718151/); [SMT Apr 8 2025](https://www.socialmediatoday.com/news/instagram-chief-answers-creator-questions/744813/); [SMT Sep 24 2026](https://www.socialmediatoday.com/news/instagram-chief-shares-algorithm-insights-and-posting-tips/831326/); [Parasocial](https://www.parasocialmagazine.com/news/mosseri-names-four-instagram-ranking-principles-for-creators/); [Uppbeat](https://uppbeat.io/blog/creator-news/whats-working-on-instagram-right-now-carousels-and-sends-says-adam-mosseri); [Smashnotes](https://smashnotes.com/p/the-colin-and-samir-show/e/why-instagram-changed-its-mind-on-long-form-video/s/why-does-sends-per-reach-matter-on-instagram); [Zoomsphere AMA log](https://www.zoomsphere.com/blog/instagram-algorithm-2026-what-actually-gets-reach); [Martin Cid/The Verge](https://www.martincid.com/technology-sv/tech-ai/adam-mosseri-instagram-ai-backlash-ai-content-ranking/); [Inman](https://www.inman.com/2025/03/07/head-of-instagram-reveals-secrets-to-social-media-success/); [Engadget video quality](https://www.engadget.com/social-media/mosseri-confirms-instagram-reduces-video-quality-for-posts-that-arent-raking-in-views-233033536.html)
- News: [TechCrunch AI Dec 2 2026](https://techcrunch.com/2026/12/02/instagram-cracks-down-on-undisclosed-realistic-ai-generated-content/), [Engadget AI Dec 2 2026](https://engadget.com/2333080/meta-will-start-penalizing-accounts-that-dont-label-realistic-ai-content), [Net Influencer](https://www.netinfluencer.com/instagram-bars-unlabeled-realistic-ai-content-from-recommendations/), [TechCrunch Apr 30 2026](https://techcrunch.com/2026/04/30/instagram-restricts-reach-of-content-aggregators-in-new-crackdown/), [Tubefilter Apr 30 2026](https://www.tubefilter.com/2026/04/30/instagram-removes-algorithm-recommendations-repost-content-aggregator/), [SMT hashtags](https://www.socialmediatoday.com/news/instagram-implements-new-limits-on-hashtag-use/808309/), [SMT skip rate](https://www.socialmediatoday.com/news/instagram-adds-retention-insights-reels/758464/), [SMT 3-min reels](https://www.socialmediatoday.com/news/instagram-will-recommend-longer-reels/737913/), [Engadget Your Algorithm](https://www.engadget.com/social-media/instagram-will-let-you-control-which-topics-its-algorithm-recommends-133002612.html), [Hypebeast](https://hypebeast.com/2025/12/instagram-launches-your-algorithm-controls-for-reels), [Digital Trends](https://www.digitaltrends.com/social-media/you-can-now-choose-the-kind-of-content-you-see-on-instagram-reels/), [PetaPixel reposts](https://petapixel.com/2025/08/06/instagram-adds-a-reposts-tab-to-users-profiles-similar-to-tiktok/), [Engadget Stories fix](https://www.engadget.com/social-media/instagram-fixed-an-issue-that-caused-posting-multiple-stories-to-tank-your-reach-184714482.html), [TechCrunch translations](https://techcrunch.com/2025/08/19/meta-rolls-out-ai-powered-translations-to-creators-globally-starting-with-english-and-spanish/)
- Data: [Socialinsider Reels 2026](https://socialinsider.io/blog/instagram-reels-statistics/), [Socialinsider 2025 PDF](https://cdn.socialinsider.io/documents/instagram_benchmarks_2025.pdf), [Metricool 2026 study via SMT](https://www.socialmediatoday.com/press-release/20251209-instagram-reels-decline-youtube-views-increase-competition-surges-on-link), [Buffer frequency via Yahoo](https://finance.yahoo.com/news/study-suggests-posting-more-often-162918616.html), [Buffer trial reels](https://buffer.com/resources/instagram-trial-reels/), [JDSMM collab study](https://ideas.repec.org/a/aza/jdsmm0/y2026v13i4p363-376.html), [Emplifi collabs](https://emplifi.io/resources/instagram-collaborations-boost-organic-engagement/), [arXiv PaperTok](https://arxiv.org/html/2601.18218), [TechSmith AI voices](https://www.techsmith.com/blog/ai-voices-avatars-in-training-videos/)
- Secondary or low-confidence (used only where flagged): [Aubrium engagement-bait archive analysis](https://aubrium.com/blog/engagement-bait-policy), [Pepper roundup](https://www.pepperagency.com/blog/every-instagram-update-adam-mosseri-has-shared-in-2026---updated-october-2026), [Metricool news](https://metricool.com/instagram-news/), [Releasebot](https://releasebot.io/updates/meta/instagram-platform), [Ayrshare docs](https://www.ayrshare.com/docs/apis/post/social-networks/instagram), [Sendible](https://www.sendible.com/insights/how-to-optimise-instagram-posts-for-google-search), [Virallized](https://www.virallized.com/how-long-does-it-take-to-grow-an-instagram-account), [OpusClip](https://www.opus.pro/blog/ideal-instagram-reels-length), [Creator Lane](https://creatorlanehq.com/blog/watch-time-sends-per-reach-engineering-2026)
