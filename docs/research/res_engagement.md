# Engagement mechanics for @careerstacked (v2): comments, sends and saves without getting demoted

Research date: 2026-12-09. Role: growth marketer focused on Instagram engagement mechanics and platform policy.

This version replaces the earlier report at the same path. That report was written before the live token check, and it is wrong about permissions. Section 0 lists the corrections.

**Questions covered**
- **Q1.** How effective comment-keyword-to-DM is, and what Meta's and Instagram's policies say.
- **Q2.** What the Graph API can automate for free.
- **Q3.** Legitimate mechanics that drive comments, sends and saves.
- **Q4.** CTA wording and placement.

The ranked playbook, the main deliverable, is in section 7.

**Method.** About 32 web searches and about 70 page fetches in this pass, plus the earlier pass. Sources in order of preference:
1. Primary sources:
   - Meta developer docs, using the `.md` versions under developers.facebook.com/documentation;
   - transparency.meta.com;
   - creators.instagram.com;
   - the Instagram Help Center, read through its facebook.com/help/instagram mirror because help.instagram.com renders empty to non-JS clients;
   - Meta Newsroom.
2. Peer-reviewed papers.
3. Large vendor datasets.

Blogspam is used only when it is the sole source, and then it is labeled.

**Confidence tags**
- **[high]**: a primary source or peer-reviewed paper, directly on point.
- **[medium]**: a reputable secondary source, or vendor data with a stated method.
- **[low]**: a single secondary source, an anecdote, a vendor claim with no method, or my own inference.

**Project inputs.** These were read only. Nothing under /home/user/content-machine was modified.
- `docs/research/token_capabilities.md`: live token check and publishing probe, 2026-12-09.
- `docs/research/diag_data.md`, `docs/research/diag_creative.md`, `docs/research/res_algorithm.md` and `docs/research/res_niche.md`.
- `docs/research/CONTRACTS.md` and `docs/research/CONTENT_SCHEMAS.md`.

---

## 0. Corrections to the previous version

| Previous claim | Corrected (verified 2026-12-09) |
|---|---|
| The token lacks `instagram_manage_comments`, so public replies would "switch on at the next token refresh" | The token now has `instagram_manage_comments` and `instagram_manage_insights` (token_capabilities.md). **Reading comments, public replies, posting our own comment, hide and delete all work today.** |
| Private replies were blocked mainly by missing scopes | There are **three independent blockers**. (1) The owner's toggle is off: the API returns "(#200) The account owner has disabled access to instagram direct messages". (2) No messaging scope is granted. (3) Standard Access only reaches people with a role on the app. |
| Caption add-ons "should work" | Containers with `poll_attachment` and with `is_comment_prompt_used` both reached `FINISHED` on v24.0 in inspect run 48217660513. That proves the parameters are accepted, not that the add-on renders after publishing. |
| The Help Center's removal of engagement bait was rated [low–medium] | I read the page directly through the facebook.com mirror. It no longer names engagement bait. However, **the Instagram Creators FAQ still names "engagement bait" and contests or giveaways as things that limit distribution**. |
| "Polls run 3 days by default; extended keeps them open indefinitely" | Meta's doc gives no default. One vendor says 3 days with a toggle; another says polls never expire. The API returns `expiration_timestamp`, so read it after publishing. |
| Comment-to-DM can only be a phase-2 lever | DMs are still phase 2. A **public-reply version** of the keyword funnel can run now. |

---

## 1. Executive summary

1. **The engagement problem is a retention problem first.**
   - Our data: skip rate about 82% (range 62–93%), mean watch 2.47 s on reels averaging 22.9 s, and zero comments across the first 136 posts and the last 10 checked live. 108 of 131 captions end with a generic question, and 128 of 131 voice-overs end with "Send this to…" at about 20 s, after roughly 89% of viewers have left (`diag_data.md` §2.4, §7).
   - Benchmark: Socialinsider puts the 1–5K-follower median at 65.5% ([Socialinsider, 9.77M Reels](https://socialinsider.io/blog/instagram-reels-statistics/)) **[medium]**.
   - Meta's Reels model predicts "how likely you are to watch less than three seconds of a reel" ([Reels chaining system card](https://transparency.meta.com/features/explaining-ranking/ig-reels-chaining/)) **[high]**.
   - **Implication: the engagement ask has to be the hook itself, on screen and spoken at 0–1.5 s.** An end-card CTA is wasted at this retention.
2. **Design for sends and watch time first, comments second.**
   - Mosseri: the top signals are "watch time, likes and sends… sends are slightly more important for unconnected content" ([SMT, 22 Jan 2025](https://www.socialmediatoday.com/news/instagram-shares-algorithm-2025/738034/)) **[high]**.
   - Mosseri on DMs themselves (May 2026): "There's a rumour out there that if you DM people, you're going to get more reach… that is not the case" ([The News, 16 May 2026](https://www.thenews.com.pk/latest/1402768-do-instagram-dms-actually-boost-your-reach-instagram-head-says-no)) **[medium]**. Asked in August 2026 whether DMs help reach: "On the margins, yes" ([Kontentino](https://www.kontentino.com/q-and-a/instagram-dms-reach/)) **[low–medium]**.
3. **Engagement bait is still a distribution risk on Instagram in 2026.**
   - The Creators FAQ says: "Certain things can limit your distribution… such as content that users broadly tell us they dislike, including clickbait, engagement bait, or which promotes a contest or giveaway" ([Instagram Creators FAQ](https://creators.instagram.com/faq?locale=en_US)) **[high]**.
   - The Help Center's recommendation guidelines dropped the engagement-bait line in spring 2025 ([Help Center mirror](https://www.facebook.com/help/instagram/313829416281232); [Aubrium archive analysis](https://aubrium.com/blog/engagement-bait-policy)) **[high]**. Removing a line is not permission.
   - Instagram's own named example is "asking people to comment with a specific word, number, or emoji". Open-ended questions and calls to action are "fair game", and "creators can still use 3rd party services such as ManyChat" ([SMT, 2 Jun 2024](https://www.socialmediatoday.com/news/instagram-says-using-certain-ctas-can-impact-post-reach/717732/); [SMT, 5 Jun 2024](https://www.socialmediatoday.com/news/instagram-clarifies-advice-single-word-ctas-longer-reels/718151/)) **[medium]**.
4. **Hard prohibitions.** Meta's Spam Community Standard covers Instagram (one set of Community Standards since 12 Nov 2024). It bans:
   - engagement gating;
   - "giveaways… of cash or cash equivalents in exchange for engagement";
   - engaging "either manually or automatically, at very high frequencies".

   It also treats repetitive content as a spam indicator ([Spam](https://transparency.meta.com/policies/community-standards/spam/); [unified standards](https://transparency.meta.com/policies/community-standards-unified/)) **[high]**. Facebook demotes engagement bait in captions, in comments and in video audio ([Meta Newsroom, with 2019 audio update](https://about.fb.com/news/2017/12/news-feed-fyi-fighting-engagement-bait-on-facebook/)) **[high for Facebook]**. So a token-word ask must never be spoken in a voice-over either.
5. **Comment-keyword-to-DM works, but as a converter, not a reach engine.**
   - Mosseri, Nov 2026: "It's a little bit of an engagement hack. I don't love it, but it definitely does work" ([BigGo summary of the Silicon Valley Girl podcast](https://finance.biggo.com/news/397441c73e4684c3)) **[medium]**.
   - Mosseri, Apr 2026: "those hack-type tactics sometimes work, usually don't, and when we find them, we usually shut them down" ([SMT](https://www.socialmediatoday.com/news/instagram-chief-debunks-popular-engagement-hack/816781/)) **[high]**.
   - Competitor posts in our niche: keyword lead-magnet posts outperform 4.3× within-account, with 7.96× the comments (44 posts, 5 accounts; `diag_data.md` §8.3). Vendor data says 40–150% more comments ([HypeAuditor × Manychat](https://hypeauditor.com/manychat/)). All of this is **correlational [medium–low]**.
6. **What the current token can automate, free.** No new permission and no webhook server are needed:
   - poll comments on the existing 15-minute runs;
   - reply publicly;
   - post our own first comment;
   - hide or delete spam;
   - attach a native **poll** or **comment prompt** (accepted on v24.0);
   - read anonymous poll totals and prompt responses;
   - read `shares_count` and `saved_count` per media.

   Sources: [comment moderation](https://developers.facebook.com/documentation/instagram-platform/comment-moderation.md), [caption add-ons](https://developers.facebook.com/documentation/instagram-platform/content-publishing/caption-add-ons), [IG Media reference](https://developers.facebook.com/documentation/instagram-platform/reference/instagram-media.md) **[high]**.
7. **What the token cannot do.**
   - **Pin a comment**: no API exists.
   - **Like comments**: needs the new `instagram_manage_engagement` permission.
   - **Send private replies**: the owner's toggle is off, no messaging scope is granted, and "Apps with Standard Access can only send messages to people that have a role on the app" ([send-message doc](https://developers.facebook.com/documentation/business-messaging/instagram-messaging/features/send-message)) **[high]**. In practice DMs to the public need Advanced Access (App Review plus Business Verification) or a paid tool.
8. **The best substitute available now is a public keyword-reply funnel.**
   - Example: "Comment your target role + city. I'll reply with 3 live roles."
   - The engine fulfils it from the job DB with a public reply, putting the value in the text, because links in comments are not clickable ([InstantDM, Oct 2026](https://instantdm.com/blog/instagram-comment-links-2026-guide)) **[medium]**.
   - It matches Instagram's carve-out: "Earnestly engaging with your audience in the comments and DMs to connect personally, generate leads, or drive conversions is not considered to be engagement bait" ([SMT 718151](https://www.socialmediatoday.com/news/instagram-clarifies-advice-single-word-ctas-longer-reels/718151/)).
9. **Top mechanics, ranked in section 7.**
   1. Guess-the-posted-pay reels with a native poll.
   2. Execution-verified "what does this print?" puzzles with answer-judging replies.
   3. A varied, paced reply engine.
   4. Identity-specific send lines on sendable deadline content.
   5. Native comment prompts that ask easy experience questions.

   Avoid giveaways. Never use token-word, like-if, tag-a-friend, reaction-vote, "rate 1–10" or gated CTAs.
10. **Placement.**
    - Ask on screen and out loud at 0–1.5 s, including "the poll's in the comments", because add-ons live in the comments area.
    - Reveal at 8–12 s so the payoff crosses the 11-second mark that Explore rewards ([Explore system card](https://transparency.meta.com/features/explaining-ranking/ig-explore/)).
    - Close with one rotated secondary CTA spoken over the payoff. There is no separate end card.
    - On add-on posts, the caption is one short keyword question.
    - The comment prompt is the stand-in for a pinned comment.
11. **Expected effects are hypotheses to test with within-day randomized holdouts.**
    - 5–15 percentage points lower skip on participation hooks.
    - The account's first non-zero comment rates: target at least 1 poll vote or comment per 100 reach on quiz formats.
    - Sends per reach rising from 0.41% toward 1%.

    Skip rate is the primary outcome. Detecting a 5-point difference needs about 44 reels per arm (`diag_data.md` §9).
12. **Build the DM funnel dormant, behind auto-detection.**
    - Always answer publicly first.
    - Never write "I'll DM you" in a post until one real private reply to a commenter without an app role has succeeded.

---

## 2. Starting point: why every mechanic must work in the first two seconds

**Account facts**, from `diag_data.md` and `token_capabilities.md`:
- 7 followers and 146 posts. Reach is about 80–120 per reel, with a median of 94 and no tail.
- Skip rate is about 82%. Mean watch time is 2.47 s on the 6 reels with retention data.
- Likes per reach are 0.58%, sends per reach 0.41% and saves per reach 0.57%.
- Zero comments.

**What Meta's models predict** (system cards; details in `res_algorithm.md`):
- The Reels chaining card predicts the chance you will "watch less than three seconds", using "whether it was viewed with sound on" ([card](https://transparency.meta.com/features/explaining-ranking/ig-reels-chaining/)).
- The Explore card rewards watching "a reel for more than 11 seconds" and beyond the 95th percentile of reels of the same length ([card](https://transparency.meta.com/features/explaining-ranking/ig-explore/)) **[high]**.

**What Mosseri says to optimize**: "average watch time, likes per reach, and sends per reach", with sends weighing more for non-followers ([SMT, Jan 2025](https://www.socialmediatoday.com/news/instagram-shares-algorithm-2025/738034/)). Sends per reach "correlate more, in my experience, with overall reach than anything else" ([SMT, May 2024](https://www.socialmediatoday.com/news/instagram-chief-post-share-rates-key-driver-reach/716540/)) **[high]**. "There are way more photos and videos shared into DMs than into stories" ([Business Insider via Yahoo, May 2025](https://www.yahoo.com/news/instagram-head-adam-mosseri-paradigm-100002931.html)) **[medium]**. One secondary source quotes him in Oct 2026 saying comments are "not the most important part of value by a long shot" ([ZoomSphere](https://www.zoomsphere.com/blog/instagram-algorithm-2026-what-actually-gets-reach)) **[low]**.

**Consequences for mechanic design**
1. A mechanic only matters if the viewer meets it before second 2. Guess, puzzle and "spot the mistake" hooks open a loop at second 0, and that loop is what holds people to the reveal. They are retention devices first and comment devices second.
2. Sends drive non-follower reach. Comments mostly feed connected distribution, meaning followers and interaction history. Saves feed Explore ("likes, saves, and shares"; [Instagram Ranking Explained](https://about.instagram.com/blog/announcements/instagram-ranking-explained)) **[high]**.
3. At about 100 reach per reel, even a 1% comment rate is about one comment per post. A reply engine that doubles every comment and turns it into a thread matters more than it looks, because it is the only lever that scales with what already exists.

---

## 3. Q1: comment-keyword-to-DM ("Comment X and I'll DM you…")

### 3.1 How effective is it (2025–2026 evidence)

| Evidence | Finding | Quality |
|---|---|---|
| Our niche: 311 competitor posts from 10 accounts (`diag_data.md` §8.3) | "Comment 'X' and I'll send you…" posts: 44 posts across 5 accounts. 55% outperformed vs 21% for other posts. Median like multiplier 1.73, comment multiplier 7.96, **4.3× within-account**. joinhandshake's "Comment 'Cool Jobs'" job-list posts: 1.84 vs 0.38, and 48% vs 11% reaching 2× | **[medium–low]** Correlational, small, our own scrape. It is the closest analog to our format |
| Mosseri on the *Silicon Valley Girl* podcast, reported 17 Nov 2026 ([BigGo](https://finance.biggo.com/news/397441c73e4684c3)) | "It's a little bit of an engagement hack. I don't love it, but it definitely does work." The host said it roughly doubled her reach. He contrasted it with real DM conversation, which he called "pretty cool" | **[medium]** Secondary summary. The host's reach claim is anecdotal |
| HypeAuditor × Manychat: 6,000 US creators with 1K+ followers, "matched" non-DM cohort ([page](https://hypeauditor.com/manychat/)) | DM automation is "associated with 40–150% more comments per post". Those users grow "30–140% faster year over year" | **[low–medium]** Vendor-tied, no stated matching method, correlational. Engagement rate includes comments, so it is partly circular |
| Inrō: 798,041 conversations from 753 automations over 90 days (via [Planoly, 23 Oct 2026](https://www.planoly.com/blog/do-automated-instagram-dms-work)) | Link in the 2nd message: 42% conversion vs 29% in the 1st. First message under 120 chars: 39% vs 22% for over 320. One button: 32% vs three: 2%. Median conversion 65 s after the trigger | **[low–medium]** Vendor, uncontrolled. Useful message-design hints |
| Creator Lane: 57,052 delivery attempts (same Planoly article) | 92.25% delivered overall, 97.54% in the latest 30 days. 99.23% of triggers were comments | **[low]** Vendor |
| Buffer writer's own account ([Buffer, Jun 2026](https://buffer.com/resources/instagram-dm-automation/)) | About half of roughly 3,000 followers came via DM automation | **[low]** One account |
| Manychat case studies, e.g. [Mindvalley](https://manychat.com/blog/success-stories/mindvalley/) | "85% of commenters registered" and similar | **[low]** Vendor; large established accounts |

**What this means for us**
- The mechanic turns viewers who already arrived into comments, DM threads and link clicks. Mosseri says DMs themselves are not a reach hack (§1, point 2).
- At about 100 reach it would produce a handful of comments per post.
- Its value grows with reach. It is also the niche's strongest comment driver.
- So: run the fulfillable public version now (playbook #6). Build the DM version dormant (#13).

### 3.2 What Meta and Instagram say: the current state, newest first

**Instagram statements that are live in 2026**
- **Creators FAQ, live today** ([creators.instagram.com/faq](https://creators.instagram.com/faq?locale=en_US)) **[high]**:
  - "Certain things can limit your distribution… such as content that users broadly tell us they dislike, including clickbait, engagement bait, or which promotes a contest or giveaway."
  - "focus on driving authentic (ie. not clickbait) engagement with your community"
  - "Like or authentically reply to comments on your reel within the first 7 days to generate more engagement"
- **Help Center, "Recommendations on Instagram", current text** ([facebook.com/help/instagram mirror](https://www.facebook.com/help/instagram/313829416281232)) **[high]**:
  - The "low-quality" group now lists "Unoriginal content that is largely repurposed from another source with only minor, immaterial edits", "Long captions unrelated to the underlying content" and "coordinated comment networks intended to artificially drive engagement and distribution".
  - Account recommendations exclude accounts that "Repeatedly engaged in misleading practices to build followings, such as purchasing 'likes'".
  - It no longer names engagement bait. Aubrium's archive analysis finds the line in every snapshot from 2020 to 4 Mar 2025, and gone by 29 Apr 2025, with no announcement ([Aubrium, updated 21 Oct 2026](https://aubrium.com/blog/engagement-bait-policy)) **[medium]**.
- **Mosseri.**
  - Nov 2026, on "DM me a keyword": "engagement hack… definitely does work" ([BigGo](https://finance.biggo.com/news/397441c73e4684c3)) **[medium]**.
  - Apr 2026: "Generally speaking, those hack-type tactics sometimes work, usually don't, and when we find them, we usually shut them down" ([SMT](https://www.socialmediatoday.com/news/instagram-chief-debunks-popular-engagement-hack/816781/)) **[high]**.
  - Jul 2025: "You're more than welcome to say 'link in bio,' it will not affect your reach one way or another" ([SMT 753899](https://www.socialmediatoday.com/news/instagram-doesnt-penalize-posts-that-include-link-in-bio/753899/)) **[high]**.
- **Instagram @creators guidance video, late May 2024.** It was deleted, then clarified. Reported by SMT on [2 Jun 2024](https://www.socialmediatoday.com/news/instagram-says-using-certain-ctas-can-impact-post-reach/717732/) and [5 Jun 2024](https://www.socialmediatoday.com/news/instagram-clarifies-advice-single-word-ctas-longer-reels/718151/) **[medium]**.
  - "If we believe your content explicitly asks for engagement through shares, comments, tags, or other actions… An example of this is asking people to comment with a specific word, number, or emoji."
  - "open-ended questions and call to actions, they're both fair game." The clarification adds: "Open-ended questions and calls-to-action are a great way to engage with your audience."
  - "creators can still use 3rd party services such as ManyChat to enhance how they engage with their audiences."
  - "What is engagement bait is if the end goal is to simply maximize the quantity of engagements." Also: "Earnestly engaging with your audience in the comments and DMs to connect personally, generate leads, or drive conversions is not considered to be engagement bait."
  - Instagram would not say which terms trigger it, so as not to guide spammers.
  - This was the @creators account, not Mosseri personally. Mosseri's own statements on the tactic are the 2026 quotes above.
- **Threads.** Mosseri said in Oct 2024 that replies to engagement-bait posts "should not be elevated" ([Engadget](https://www.engadget.com/social-media/meta-is-working-to-fix-threads-engagement-bait-problem-173135011.html)) **[medium]**. Buffer's Threads post of Jun 2026 says Instagram's Recommendation Guidelines, which Threads follows, still flag "engagement bait" and gives "Comment YES if you agree" as an example ([Threads post](https://www.threads.com/@buffer/post/DadeFZxiT5S)) **[low]**.

**Meta-wide rules**
- **Spam Community Standard.** It is one set of standards for Facebook, Instagram, Messenger and Threads from 12 Nov 2024 ([unified](https://transparency.meta.com/policies/community-standards-unified/); [Spam](https://transparency.meta.com/policies/community-standards/spam/)) **[high]**. It prohibits:
  - "Requiring or claiming that users are required to engage with content (e.g., liking, sharing)" before viewing (engagement gating);
  - "Offering giveaways (i.e., offering others a chance to win) of cash or cash equivalents in exchange for engagement" and "Offering to provide anything of monetary value in exchange for engagement";
  - posting or engaging "either manually or automatically, at very high frequencies". Lower-frequency accounts can also be restricted when other spam indicators are present, "e.g., posting repetitive content";
  - links that promise "one type of content but delivers something substantially different".
- **Reducing the distribution of problematic content** (updated 25 Apr 2025). Meta "may reduce" distribution of low-quality content, engagement bait included, "on Facebook or Instagram" ([page](https://transparency.meta.com/enforcement/taking-action/lowering-distribution-of-problematic-content/); wording as quoted by [Aubrium](https://aubrium.com/blog/engagement-bait-policy)) **[medium]**.

**Facebook-scoped rules.** They signal how Meta classifies bait, not Instagram enforcement.
- **Newsroom, Dec 2017.**
  - Engagement bait "seeks to take advantage of our News Feed algorithm by boosting engagement in order to get greater reach"; the example is "LIKE this if you're an Aries!". Pages that repeat it see "more significant drops in reach".
  - Posts that "ask people for help, advice, or recommendations" are not affected.
  - Update dated "11/13", year not given: "we will be demoting comments which contain engagement bait".
  - Update 1/30/19: "demoting videos which contain engagement bait in the audio" ([Newsroom](https://about.fb.com/news/2017/12/news-feed-fyi-fighting-engagement-bait-on-facebook/)) **[high]**.
  - The five named types are vote, react, share, tag and comment baiting ([Snopes, Dec 2017](https://www.snopes.com/2017/12/18/facebook-downrank-engagement-bait-spammers/); [Staffordshire Univ. business blog](https://blogs.staffs.ac.uk/business/2018/03/01/facebook-engagement-baiting-and-what-not-to-do/)) **[medium]**.
- **Content Distribution Guidelines** define engagement bait "on Facebook" as "Posts that explicitly request engagement (such as votes, shares, comments, tags, likes, or other reactions)" for purposes other than a specific call to action. There are exceptions for supporting an issue and for disaster or life-threatening information ([CDG](https://transparency.meta.com/features/approach-to-ranking/content-distribution-guidelines/engagement-bait)) **[high]**. The "Types of content we demote" page (updated 2 Jul 2025) lists engagement bait for Facebook ([page](https://transparency.meta.com/features/approach-to-ranking/types-of-content-we-demote/)) **[high]**.
- **Promotion Guidelines (Instagram).** Promotions need:
  - offer terms and eligibility;
  - "A complete release of Instagram by each entrant or participant";
  - an acknowledgement that Instagram does not sponsor the promotion;
  - "You must not inaccurately tag content or encourage users to inaccurately tag content" ([Help Center mirror](https://www.facebook.com/help/instagram/179379842258600)) **[high]**.

**Synthesis [medium]**
- Engagement bait is *still* a distribution limiter on Instagram, per the live Creators FAQ, plus Meta's cross-app "may reduce" page and Mosseri's "we usually shut them down".
- The target is a request whose *only* purpose is volume: token words, reaction votes, tag or share chains, gating.
- A request that leads to real value is explicitly allowed: a question people actually want to answer, a guess, advice, or a lead-generation keyword that delivers.
- The keyword-to-DM pattern sits in the tolerated middle. It "definitely does work", and Mosseri does not "love it". Enforcement could tighten without notice, so it should never be the account's only mechanic.

### 3.3 Demoted vs allowed, applied to @careerstacked

| Pattern | Status | Why |
|---|---|---|
| "Comment YES / 1 / a fire emoji if…", "Like if you agree", "React heart for A, laugh for B" | **High risk (never)** | Instagram's named example (word, number or emoji). Facebook's comment, react and vote baiting |
| Any of the above *spoken* in the voice-over | **High risk (never)** | Facebook demotes engagement bait in video audio (2019). Assume the same classifiers exist |
| "Tag a friend who…" | **Medium–high (never)** | Tag baiting. The Promotion Guidelines forbid encouraging inaccurate tagging |
| "Share this to 5 friends" / "Share to win" | **High / prohibited with a prize** | Share baiting. A prize for engagement is a Spam-standard violation |
| "Send this to whoever has an OA this week" (specific, once, at the payoff) | **Low–medium** | An explicit share request, but contextual and useful. No published enforcement. Rotate it; don't put it on every post |
| "Rate this resume 1–10" | **Medium** | Asks for a number, close to the named example. Rewrite as "What would you fix first?" or an A/B/C poll |
| "Comment your target role + city, I'll reply with 3 live roles" (public reply, always fulfilled) | **Low–medium** | Not a token word. It is lead generation that delivers, which is the explicit carve-out |
| "Comment JOBS and I'll DM you the list" (DM really delivered; the post itself already shows the list) | **Medium** | Tolerated ("does work"; ManyChat OK) but labeled a hack. It must not withhold the post's core value, or it becomes gating |
| "Follow / comment to unlock the list" (value withheld) | **Prohibited** | Engagement gating (Spam standard) |
| Open-ended question ("Which offer would you take, and why?") | **Allowed** | "Fair game" |
| Guess, quiz or puzzle with a real answer ("Guess the posted base", "What does this print?") | **Low** | An open question with a substantive answer. It answers a curiosity gap rather than counting tokens |
| Asking for advice ("Which company should I break down next?") | **Allowed** | Facebook's explicit exemption for help, advice and recommendations |
| Native poll or native comment prompt | **Low** | Instagram's own product feature |
| Giveaways (comment, follow or tag to enter) | **High (avoid)** | Live FAQ: content that "promotes a contest or giveaway" limits distribution. Cash or cash-equivalent prizes for engagement are prohibited. Promotion rules and release apply |
| Pods, comment exchanges, second accounts commenting, bought engagement | **Prohibited** | "coordinated comment networks" (Help Center). Spam and inauthentic-behavior rules |

### 3.4 If DMs are switched on later: messaging rules to respect

- **Private reply rules.**
  - One message per comment.
  - It must be sent within 7 days of the comment. On Live, only during the broadcast.
  - The conversation continues only "when the Instagram user responds", within the 24-hour window.
  - The reply lands in "Inbox" for followers and "Request" for non-followers ([Private replies, Messenger Platform](https://developers.facebook.com/documentation/business-messaging/instagram-messaging/features/private-replies.md)) **[high]**.
- **Promotional content and disclosure.** "Messages sent within the standard messaging window may contain promotional content." Automated experiences "must disclose that a person is interacting with an automated service" where the law requires it, and Meta recommends disclosing anyway ([Messenger Platform policy](https://developers.facebook.com/documentation/business-messaging/messenger-platform/policy.md)) **[high, Messenger-scoped]**.
- **Other policy points.** The same policy says "Automated bots must respond to user input within 30 seconds"; applying it to Instagram comment bots is my inference **[low]**. For Instagram messaging, human escalation is optional: "Your app can implement an escalation path to a human agent" ([human-agent escalation](https://developers.facebook.com/documentation/business-messaging/instagram-messaging/features/human-agent-escalation.md)) **[high]**. The HUMAN_AGENT tag needs approval and must not be used by bots ([Conferbot limits page, citing Meta](https://www.conferbot.com/limits/instagram)) **[low–medium]**.
- **Practical don'ts** ([Planoly, 23 Oct 2026](https://www.planoly.com/blog/is-comment-to-dm-allowed-on-instagram.md)) **[medium]**:
  - no cold DMs;
  - no auto-DMing new followers;
  - no identical public replies under every comment;
  - no bait-and-switch, meaning the DM must deliver exactly what the post promised;
  - no tools that ask for the Instagram password.
- **Message design** (Inrō data, [Planoly](https://www.planoly.com/blog/do-automated-instagram-dms-work)) **[low–medium]**:
  - first message under 120 characters, with no link;
  - the link goes in the 2nd message, after the person taps or replies;
  - one button, not three.

  One caveat: buttons and templates in private replies are not documented. Only text examples are shown.

---

## 4. Q2: what the Graph API can automate for free

The repo uses the **Instagram API with Facebook Login** on graph.facebook.com, v24.0, with a long-lived Facebook **User** token. That matters, because the poll and prompt edges require "Facebook User access token".

### 4.1 Capability matrix (status as of 2026-12-09)

| Capability | Call | Permissions (FB Login) | Status now | Notes |
|---|---|---|---|---|
| Read comments | `GET /{media}/comments` (fields `id,timestamp,hidden,from,text,like_count,replies{…}`) | `instagram_basic`, `instagram_manage_comments`, `pages_read_engagement` | **Works** (verified live) | Newest first, max 50 per page, "Comments cannot be filtered by timestamp". Top level only unless `replies` is expanded ([IG Media comments](https://developers.facebook.com/docs/instagram-platform/instagram-graph-api/reference/ig-media/comments)) |
| Comments in display order | `GET /{media}/ordered_comments` | FB Login only | Should work; untested | "comments in Instagram display order" ([IG Media reference](https://developers.facebook.com/documentation/instagram-platform/reference/instagram-media.md)). Use it to measure where our seeded comment sits |
| Public reply | `POST /{comment}/replies?message=` | as above | **Works** (scope granted) | Top-level comments only. Hidden and Live comments can't be replied to ([replies](https://developers.facebook.com/docs/instagram-platform/instagram-graph-api/reference/ig-comment/replies)) |
| Our own comment | `POST /{media}/comments?message=` | as above | **Works** | Not on Live |
| Hide, unhide, delete | `POST /{comment}?hide=true` / `DELETE /{comment}` | as above | **Works** | The only update operation on IG Comment is `hide` ([IG Comment](https://developers.facebook.com/documentation/instagram-platform/instagram-graph-api/reference/ig-comment.md)) |
| Turn comments on or off | `POST /{media}?comment_enabled=` | as above | **Works** | ([comment moderation](https://developers.facebook.com/documentation/instagram-platform/comment-moderation.md)) |
| Native poll | `poll_attachment` on `POST /{ig-user}/media` | `instagram_content_publish` | **Container accepted on v24.0**; rendering unverified | §4.5 |
| Native comment prompt | `is_comment_prompt_used=true` | as above | **Container accepted on v24.0**; rendering unverified | §4.5 |
| Poll results | `GET /{media}/poll_attachment` | `instagram_basic`, FB User token | Should work | Anonymous vote shares plus `total_votes` |
| Prompt responses | `GET /{media}/prompt_response` | `instagram_basic`; `username` needs `instagram_manage_comments` | Should work | Never persist text or usernames (privacy rule) |
| Share and save counts | fields `shares_count`, `saved_count` on IG Media | FB Login; owner only | Should work | A cheap fallback while the insights collector is being fixed (`diag_data.md` §1) |
| Pin a comment | — | — | **Impossible via API** | No pin field or edge. The comment prompt is the substitute |
| Like a comment | Like Media and Comments API (22 Apr 2026) | **`instagram_manage_engagement`** | **Dormant** (not granted) | Stories and private accounts excluded ([changelog](https://developers.facebook.com/documentation/instagram-platform/changelog.md); [dev blog](https://developers.facebook.com/blog/post/2026/04/22/instagram-api-updates-for-partnerships-metrics-collaboration-and-engagement/)) |
| Private reply (DM) | `POST /{ig-user-id}/messages` or `POST /{page-id}/messages` with `recipient.comment_id` | Disputed; realistically a messaging scope plus Advanced Access | **Blocked** (toggle off, no scope, Standard Access) | §4.6 |
| Comment webhooks | app subscription | adds **`pages_manage_metadata`**, plus an HTTPS server | **Not available** | Use polling instead (§4.2) ([webhook fields](https://developers.facebook.com/documentation/instagram-platform/webhooks/fields)) |

Access level: "Standard Access works for accounts you own or manage and have added to your app in the App Dashboard". Advanced Access is needed only for accounts you don't own ([comment moderation](https://developers.facebook.com/documentation/instagram-platform/comment-moderation.md)). For "My app is only for a business I own or manage" on Facebook Login, App Review is "Not required" ([App Review](https://developers.facebook.com/documentation/instagram-platform/app-review.md)) **[high]**.

### 4.2 Reading comments without a webhook server (polling)

- **Webhooks are out.** Comment webhooks under Facebook Login need `instagram_basic`, `instagram_manage_comments`, **`pages_manage_metadata`**, `pages_read_engagement` and `pages_show_list` ([webhook fields](https://developers.facebook.com/documentation/instagram-platform/webhooks/fields)). They also need a public HTTPS endpoint. We have neither.
- **Polling is supported.** Meta "strongly recommends using webhooks to prevent rate limiting" but supports `GET` polling ([comment moderation](https://developers.facebook.com/documentation/instagram-platform/comment-moderation.md)) **[high]**.
- **Rate budget.** "Calls within 24 hours = 4800 * Number of Impressions" ([platform overview](https://developers.facebook.com/docs/instagram-platform/overview)). Polling 35 recent media about 70 times a day is roughly 2,500 calls, which is negligible.
- **Cadence.** Run a comments step inside the existing 15-minute automation runs. Poll all media from the last 7 days every run. That matches the FAQ's "within the first 7 days" and the private-reply window. Poll older media hourly.
- **Stop rule.** Read newest first and stop at the first comment ID already handled. Also read `prompt_response` on prompt posts and dedupe by ID. Responses "are read through the same pipeline as Comments" ([prompt_response](https://developers.facebook.com/documentation/instagram-platform/instagram-graph-api/reference/ig-media/prompt_response.md)) **[high]**. Whether they also appear in `/comments` is unverified.
- **Counting.** `comments_count` "Excludes comments on album child media and the media's caption", and replies are included ([IG Media reference](https://developers.facebook.com/documentation/instagram-platform/reference/instagram-media.md)) **[medium–high]**. Our replies therefore raise the visible count, which is one more reason to reply to everything.
- **GitHub limits.** Scheduled runs "can be delayed during periods of high loads". In public repos, "scheduled workflows are automatically disabled when no repository activity has occurred in 60 days" ([GitHub Docs](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows)) **[high]**. Whether bot commits to the state branch count as activity is an open question.

### 4.3 Public replies, our own comment and moderation

- Reply only to top-level comments; nested replies can't be answered. Skip hidden comments and our own.
- **Links in comments and replies are not clickable.** "Instagram does not allow clickable links in comments", and replies render URLs as "ordinary text" ([InstantDM, 17 Oct 2026](https://instantdm.com/blog/instagram-comment-links-2026-guide)) **[medium, vendor]**. Clickable caption links exist only as a test for paying Meta Verified or Meta One subscribers ([Engadget](https://www.engadget.com/social-media/meta-is-testing-clickable-links-in-instagram-captions-for-verified-subscribers-184555406.html); [PetaPixel, 16 Mar 2026](https://petapixel.com/2026/03/16/instagram-begins-testing-clickable-links-in-post-captions/); [Meta help](https://www.meta.com/help/subscriptions/1121274400471172/)) **[medium]**. So replies carry the value as text (company, title, city, posted pay, deadline) and point to "the jobs page in bio" for the apply link.
- **Spam handling.** Hide rather than delete, so it can be reversed. Hidden comments can't be replied to. The media owner's own comments can't be hidden ([IG Comment](https://developers.facebook.com/documentation/instagram-platform/instagram-graph-api/reference/ig-comment.md)).
- **The FAQ endorses replying.** "Like or authentically reply to comments on your reel within the first 7 days" ([Creators FAQ](https://creators.instagram.com/faq?locale=en_US)) **[high]**. Buffer's fixed-effects analysis of 700K+ Instagram posts from about 68K profiles found about **21% higher engagement** when the creator replied; 63% of profiles showed a positive effect ([Buffer, 12 Nov 2025](https://buffer.com/resources/replying-to-comments-boosts-engagement/)) **[medium, correlational]**.

### 4.4 Pinning a comment: not possible via the API

- The IG Comment node supports only `hide` on update, and no pin field or edge exists ([IG Comment reference](https://developers.facebook.com/documentation/instagram-platform/instagram-graph-api/reference/ig-comment.md)) **[high]**.
- Substitutes, best first:
  1. **Native comment prompt.** In Instagram's 2024 test it sat at the top of comments with an "Author Prompt" label ([Lindsey Gamble](https://www.lindseygamble.com/blog/instagram-is-testing-prompts-in-the-comments-of-feed-and-reel-posts)) **[medium]**. A current vendor description says a **Reply** button appears above the caption on Reels, and viewers tap "Respond to prompt" ([Postflow, 13 Oct 2026](https://postflow.app/blog/instagram-reel-polls-and-comment-prompts)) **[low–medium]**.
  2. **Our own seeded comment.** Its position is not guaranteed. Measure its rank with `ordered_comments`.
  3. **The owner pins manually in the app.** This cannot be automated.

### 4.5 Caption add-ons: native poll and comment prompt

**Source:** [Meta: Caption add-ons](https://developers.facebook.com/documentation/instagram-platform/content-publishing/caption-add-ons) **[high]**.

- **Scope.**
  - "Supported on feed photos, carousels, and reels. Stories are not supported."
  - "This is available only for Instagram API with Facebook Login."
  - One add-on per post. Setting both returns error 2207107. Add-ons can't be edited after publishing.
- **Caption.** "The caption is the poll question or the prompt", and "An add-on requires a non-empty `caption`" (error 2207106). The doc doesn't say whether only the first line is used. Test this on one post.
- **Poll.**
  - `poll_attachment={"option_a":…,"option_b":…[, "option_c", "option_d"]}`: 2–4 options, each "Between 1 and 25 characters, inclusive". The serialized value is "200 characters or fewer".
  - `is_poll_duration_extended=true` gives "an extended voting duration".
  - Duration conflicts: Postflow says polls close after 3 days unless turned off; Socialrails says no expiry ([Socialrails, updated Jul 2026](https://socialrails.com/blog/instagram-poll-features-guide)). Read `expiration_timestamp` after publishing; it is "omitted when the poll does not expire" ([poll_attachment](https://developers.facebook.com/documentation/instagram-platform/instagram-graph-api/reference/ig-media/poll_attachment.md)).
  - **Use `true` on evergreen polls.**
- **Failure modes.**
  - "A post can publish successfully even when its add-on fails to attach". Check `caption_add_on_attachment_status` for `POLL_CREATION_FAILURE` or `PROMPT_CREATION_FAILURE`.
  - Errors 2207101–2207105 are input-validation errors.
  - The live probe shows v24.0 accepts both parameters at the container stage. Verify after publish: is `poll_attachment` non-null, and does `prompt_response` return `data` rather than `null`?
- **Results.**
  - `poll_attachment` returns `option_x_votes_percentage` (0.0–1.0), `total_votes` and `expiration_timestamp`. It needs a Facebook User token and does not support field expansion.
  - Voters are anonymous to everyone, including the creator: "Nobody, not even you. Only the counts" ([Socialrails](https://socialrails.com/blog/instagram-poll-features-guide)) **[medium]**. So votes can't be replied to; only aggregates can be reused.
  - `prompt_response` returns `id`, `text`, `timestamp`, and `username` only with `instagram_manage_comments`.
- **How it looks to viewers.** Polls appear in the comments section. Prompts add a Reply button above the caption on Reels ([Postflow](https://postflow.app/blog/instagram-reel-polls-and-comment-prompts)) **[low–medium]**. **The video must therefore say where the poll is**, for example "Guess first, the poll's in the comments."
- **Stale claim.** Socialrails says a third-party scheduler "cannot attach" a caption poll. That has been superseded by the API add-on and our accepted containers.
- **Ranking unknown.** No source says whether poll votes or prompt responses count as ranking signals. Measure it (§7.3).

### 4.6 Private replies (comment-to-DM)

- **Endpoints.**
  - Instagram Platform doc: `POST https://graph.facebook.com/{v}/{IG_USER_ID}/messages` with `{"recipient":{"comment_id":…},"message":{"text":…}}`. It returns `recipient_id` (IGSID) and `message_id` ([Private replies](https://developers.facebook.com/docs/instagram-platform/private-replies/)).
  - Messenger Platform doc: `POST /{PAGE_ID}/messages` ([private-replies.md](https://developers.facebook.com/documentation/business-messaging/instagram-messaging/features/private-replies.md)) **[high]**.
- **Permissions: the docs disagree.**
  - The Instagram Platform page lists `instagram_basic`, `instagram_manage_comments` and `pages_read_engagement` for Facebook Login. It names `instagram_manage_messages` only under Unified Login. It also assumes a webhook server supplies the comment ID.
  - The Messenger Platform page requires `instagram_manage_comments` + `pages_messaging`, a Page token from someone who can perform the `MESSAGING` task, the **Human Agent** feature and **Advanced Access**. It adds: "Standard Access apps can only access data for people who have a role on the app."
  - The send-message doc says: "Apps with Standard Access can only send messages to people that have a role on the app" ([send-message](https://developers.facebook.com/documentation/business-messaging/instagram-messaging/features/send-message)).
  - The App Review page lists the messaging permission for Facebook Login as `instagram_manage_messages`, plus "Human Agent" ([App Review](https://developers.facebook.com/documentation/instagram-platform/app-review.md)) **[high that the docs say this]**.
- **Developer evidence.** A Sept 2026 PR reports error **100/2534001** ("thread does not exist") for commenters who aren't testers under Standard Access. The proposed fix is to apply for Advanced Access, and that fix is untested ([GitHub PR #6](https://github.com/atakansaracoglu/insta-auto/pull/6)) **[low–medium]**.
  - "A failed first attempt can use up the comment".
  - Comments hidden as spam and our own comments don't fire webhooks.
  - Per-recipient refusals (e.g. subcode 1545133) are normal and should be logged, not retried ([dev.to write-up](https://dev.to/tushar_kapil/instagrams-dm-api-gives-you-one-shot-per-comment-9-things-i-learned-the-hard-way-22hg)) **[low]**.
- **Owner toggle.** Instagram app > Messages and story replies > Message controls > Connected Tools > **Allow Access to Messages**. With it off, only the Instagram app can handle DMs, and Meta Business Suite can't either (search synthesis of Meta and integrator help pages; [Meta get-started](https://developers.facebook.com/documentation/business-messaging/instagram-messaging/get-started.md)) **[medium]**. Our probe confirms it is off (#200).
- **Limits.**
  - One message per comment, within 7 days.
  - Text must be "UTF-8 and be 1,000 bytes or less".
  - Attachments: images png or jpeg up to 8 MB; audio, video and PDF up to 25 MB ([send-message](https://developers.facebook.com/documentation/business-messaging/instagram-messaging/features/send-message)).
  - Private replies are capped at **750 calls per hour per account**. The Conversations API allows 2 per second. The Send API allows 100 per second for text and 10 per second for audio and video ([platform overview](https://developers.facebook.com/docs/instagram-platform/overview)) **[high]**.
  - Only text is documented for private replies.
- **Advanced Access.** It "requires App Review and Business Verification" ([overview](https://developers.facebook.com/docs/instagram-platform/overview)). App Review requires "at least 1 successful API call" for each requested permission ([App Review](https://developers.facebook.com/documentation/instagram-platform/app-review.md)) **[high]**.
- **Conclusion [medium].** Private replies to the general public need, at minimum:
  1. the owner's toggle on;
  2. a messaging permission;
  3. realistically, Advanced Access, meaning App Review with a screencast plus Business Verification.

  None of this can happen while the owner is away. Build it dormant (§4.10).

### 4.7 Liking comments

The new Like Media and Comments API (22 Apr 2026) needs `instagram_manage_engagement` ([changelog](https://developers.facebook.com/documentation/instagram-platform/changelog.md)). That permission isn't granted. Add it to the owner checklist. When it appears, like every non-spam comment as part of the reply pass, which is the FAQ's "Like… comments within the first 7 days".

### 4.8 No-code and third-party routes (all need the owner)

- **Manychat.** Pricing changed on 2 Mar 2026. Per a search synthesis of the official pricing page: a free plan with **25 active contacts per month**, Essential at $14/mo for 250, and Pro at $29/mo for 2,500. Third-party guides conflict, and legacy free accounts kept 1,000 contacts ([Manychat pricing](https://manychat.com/pricing); [G2](https://www.g2.com/products/manychat/pricing)) **[low–medium]**. It is not free at any useful scale, and it needs the owner to connect the account and turn the DM toggle on.
- **Meta Business Suite "Comment to message".** Several blogs describe a desktop Inbox automation. heyy.to (Nov 2026) says Business Suite automations "fire on messages people send you, not on Instagram comments" ([heyy.to](https://heyy.to/blog/meta-business-suite-comment-auto-reply/)). Meta's own Inbox help describes keyword automations on messages ([About Inbox](https://business.facebook.com/business/help/294426838452244)) **[low: contested]**. Even if it exists, it needs the DM toggle, has to be set up in the UI by the owner, and could double-reply alongside our engine.

### 4.9 Comment engine design (build now, no new permission)

This matches the repo's contracts. `CONTRACTS.md` defines `addon`, `answer {key,text,explain}` and `first_comment`, plus the rule "Store IDs and counts only: never commenter usernames or comment text", because the state DB branch and the Actions logs are public.

```
each 15-min automation run (posting hours):
  caps = capabilities()   # cached 24 h: debug_token scopes; DM probe (section 4.10)
  if not caps.comments_rw: return
  for media in recent_media(days=7):
      new  = GET /{media}/comments, newest first, stop at first handled id
      if media.addon.type == "comment_prompt": new += GET /{media}/prompt_response
      for c in dedupe_by_id(new):
          if c.from.id == OUR_IG_ID or c.hidden:              mark(c.id, "skip"); continue
          kind = classify(c.text, media.metadata)              # text used in memory only
          if kind == "spam":   POST /{c.id}?hide=true;          mark(c.id, "hidden"); continue
          if run_budget_exhausted(): break                     # <= 25 replies/run, <= 150/day
          reply = render(kind, media.metadata, job_db)         # facts only from DB/metadata
          if reply and not recently_used(hash(reply), days=7):
              rid = POST /{c.id}/replies?message=reply;          mark(c.id, "replied", rid)
          sleep(uniform(2, 8))                                 # human-paced, not a burst
  after publish (once): POST /{media}/comments?message=metadata.first_comment
  record per-media COUNTS: comments_seen, replied, hidden, prompt_responses,
                           poll_total_votes, seeded_comment_rank (ordered_comments)
```

**Reply types**, all deterministic templates filled with verified facts. An LLM may paraphrase but must not add facts.

| Comment kind | Reply |
|---|---|
| Quiz or puzzle answer (matches a poll option or the expected output) | Correct: "Yes. {answer.explain}". Wrong: "Not quite. {answer.explain}". Never invent "most people miss this" |
| Role + city request (funnel posts) | "{Company}: {Title}, {City}, posted {range}. {Company2}: … Apply links on the jobs page in bio." If nothing matches: "Nothing live for {role} in {city} in today's feed. Closest: {remote match}." |
| Question with a known answer (deadline, pay source, visa flag) | The answer from metadata or the DB, plus a source note |
| Praise, emoji or other | A short varied acknowledgment plus a real follow-up question ("Which company should I check next?" is an advice request, explicitly exempt) |
| Spam (foreign links, "promote it on…", "DM me to collab") | Hide, no reply |

**Guardrails**
- Exactly one reply per comment, ever.
- No identical reply text within 7 days. Repetitive content is a spam indicator, and Planoly warns against the same public reply under every comment.
- No links.
- No usernames in replies.
- Never quote a commenter's words in future content.
- Logs print counts only.

**Seeded first comment**
- Use it for sources and context, for example "Source: {Company}'s own posting on {ATS}, pay as posted, retrieved {date}."
- On puzzle posts, never put the answer in the seeded comment, because poll voters open the comments before the reveal. Post the explanation as a reply *under our own seeded comment* about 6 hours later. It sits collapsed under "View replies", which works as a spoiler.
- Never post as, or pretend to be, a user.

**Gate CTA text on engine health.** The planner may render "I reply with matches" only if the engine ran successfully in the last 24 h. If it hasn't, fall back to "Full list on the jobs page in bio." This follows `CONTENT_SCHEMAS.md`: "nothing may promise a DM or link the system can't deliver".

### 4.10 Dormant DM funnel with auto-detection

```
state DM_OFF_BY_OWNER    <- GET /{ig-user-id}/conversations returns (#200) "...disabled access to instagram direct messages"
state DM_NO_SCOPE        <- debug_token lacks instagram_manage_messages (and pages_messaging)
state DM_CANDIDATE       <- toggle on AND scope present
state DM_VERIFIED        <- first private reply to a commenter WITHOUT an app role returns message_id
state DM_BLOCKED_ACCESS  <- 100/2534001 or a permission error (10/200/230) for a non-role commenter
```

- **Order of actions.** Always public-reply first. Use a private reply only as a bonus, on comments under 7 days old. A failed attempt "uses up" that comment's one private reply, but the public answer already fulfilled it.
- **Unlocking DM wording.** Only `DM_VERIFIED` unlocks "I'll DM you" wording in scripts, captions and voice-overs.
- **Alerts.** On `DM_BLOCKED_ACCESS`, alert the owner once with the message "needs Advanced Access (App Review + Business Verification) or a third-party tool", then keep the public funnel.
- **Probe cadence.** Probe daily and alert only on state changes. The existing token-health alert path (data access expires 2027-02-05) can carry this.
- **DM content when live**, following the Inrō findings:
  - first message under 120 characters, with no link;
  - the apply link in the 2nd message, after a reply or tap;
  - one link only;
  - say it is automated ("Auto-reply from @careerstacked's job bot").

**Owner checklist**, for when the owner is back. Each item needs an owner action:
1. Instagram app: Messages and story replies > Message controls > Connected Tools > **Allow Access to Messages: ON**.
2. Regenerate the token, adding `instagram_manage_messages`, `pages_messaging` and `instagram_manage_engagement`. Add `pages_manage_metadata` only if webhooks are ever wanted.
3. Decide on Advanced Access: App Review plus Business Verification (business documents required), a paid tool, or no DMs.
4. Optionally check Settings > Account Status > recommendation eligibility. This isn't available via the API.

---

## 5. Q3: mechanics that drive comments, sends and saves without being demoted

### 5.1 Evidence base, including education and career content

**Peer-reviewed research**
- **Questions cause comments.** In 355 brand posts, "The number of comments can be enhanced by the interactive brand post characteristic, a question". Both positive and negative comment shares relate to comment counts, so disagreement goes with volume ([de Vries, Gensler & Leeflang 2012, JIM, abstract](https://www.marketingcenter.de/en/publication/101928); [RePEc](https://ideas.repec.org/a/eee/joinma/v26y2012i2p83-91.html)) **[high, older and Facebook-era]**.
- **Easy-to-answer questions cause more comments.** "Search and experience questions are effective in increasing consumer response fluency". Search questions work for utilitarian topics; experience questions work for hedonic ones (3 studies; [Li, Chang & Liang 2022, J. Business Research 150:89–101](https://ideas.repec.org/a/eee/jbrese/v150y2022icp89-101.html)) **[high]**.
  - Application: "What was your worst OA question?" is an experience question. "Which of these pays more?" is a search question. "Thoughts?" is neither.
- **Usefulness and arousal drive sharing.**
  - Berger & Milkman studied 6,956 NYT articles. Per +1 SD, the change in fitted probability of making the most-emailed list was: practical value +30%, interest +25%, surprise +14%, anxiety +21%, anger +34%, awe +30%, sadness −16%.
  - In the lab, amusement increased sharing, mediated by arousal (Study 2a) ([JMR 2012 PDF](https://faculty.wharton.upenn.edu/wp-content/uploads/2011/11/Virality.pdf)) **[high]**.
  - Application: deadlines (anxiety plus utility), "this intern out-earns…" (surprise or awe), and relatable humor (amusement) are sendable. Sad or deflating framing is not.
- **Emotional appeals beat informational ones on Instagram.** Emotional appeals out-engage informative ones; most informative appeals "lead to a diminished number of likes" ([Rietveld et al., J. Interactive Marketing 49, summary by Baylor Keller Center](https://kellercenter.hankamer.baylor.edu/news/story/2021/what-drives-customer-engagement-instagram)) **[medium]**. Wrap job data in a game or emotion. Don't post it as a listing.
- **Predictions raise curiosity.** Generating a prediction stimulates curiosity and learning ([Brod & Breitwieser 2019, npj Science of Learning](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC6803639/)) **[high for the lab finding; transfer to reels is inference]**. This is the mechanism behind "guess first".

**Education and career-specific data**
- **Higher education** has the highest Instagram engagement rate of all industries in Rival IQ's 2025 benchmark: 2.1% vs a 0.36% median ([Rival IQ 2025 report](https://get.rivaliq.com/hubfs/eBooks/2025-Social-Media-Industry-Benchmark-Report.pdf)) **[medium]**. Learning content earns engagement, but these are institutions, not faceless accounts.
- **A quiz-first medical-education account.** Histo.Embryo had 207 posts, mostly static quizzes. 88% of the students surveyed (110/125) rated multiple-choice quizzes as the most useful format ([JMIR Formative Research, Oct 2026](https://pmc.ncbi.nlm.nih.gov/articles/PMC13674998)) **[low: self-report, internal inconsistencies]**.
- **Our niche** (`diag_data.md` §8.3, 311 posts) **[medium–low]**:
  - keyword lead magnets 4.3× within-account;
  - contrarian or curiosity questions ("X vs Y?", "Is it possible to… in a week?") 1.8×;
  - salary "how much does X make?" 1.4×;
  - series or episode framing 6× (n=4 only);
  - numbered-list hooks 0.48× likes;
  - news or hot takes 0.6×.
- **Our own formats** (`diag_data.md`): search or platform "hack" reels gained +22 reach (p = 0.005) and 7.5 shares per 1k reach. Generic chat scripts lost 14 reach (p = 0.013) and earned 2.4 shares per 1k.

**Large vendor datasets**
- **Metricool 2026** (24,364,803 posts from 375,118 accounts):
  - a question in the caption: **+36.70% comments**;
  - comment-focused CTAs: **+202.78% comments**;
  - carousels get **9×** the saves of single images;
  - average Reels watch time is 8.5 s;
  - posts with at least 1 hashtag got 31.70% fewer views ([Metricool press release](https://metricool.com/press-release-instagram-study-2026/)) **[medium: vendor, correlational]**.
- **Hootsuite save-CTA test**: 6 posts. Average reach for save-CTA posts was 38% higher, with no lift in likes, comments or shares ([Hootsuite, 2021](https://blog.hootsuite.com/experiment-instagram-saves-likes/)) **[low]**.

### 5.2 Mechanic by mechanic (everything the brief listed, plus native features)

| Mechanic | Drives | Evidence | Fit and automation for @careerstacked | Policy risk |
|---|---|---|---|---|
| **Guess the salary** ("Guess Stripe's posted new-grad base") with a native poll and the reveal at 8–12 s | Hold (open loop), votes, comments, sends (surprise) | Questions cause comments (de Vries); prediction raises curiosity (Brod); niche salary hooks 1.4×; surprise +14% sharing (Berger & Milkman) | **Best fit.** Real posted ranges from Greenhouse and Lever. Decoys at 0.6× and 0.8× of the real value, presented as options and never as claims (`diag_creative.md` change 7). Fully automatable | Low |
| **Quizzes** (A/B/C on OA, interview or visa facts) with a poll | Votes, comments, saves | MCQ preference (JMIR, weak); search questions raise fluency (Li et al.) | Answer key in `metadata.answer`. Replies judge typed answers | Low |
| **Code puzzles** ("What does this print?") with a poll whose options are the outputs | Comments (answers and arguments), sends among CS peers, saves | No rigorous IG study **[low]**. Strong audience fit | **Verify by executing in CI**, stating the language and version. Poll options must be 25 chars or fewer. Explanation goes in a delayed reply under our seeded comment | Low |
| **Native comment prompt** with an experience question ("Worst OA question you've had?") | Comments | Experience questions raise fluency (Li et al.); Metricool +36.7% / +202.78% | Default add-on for formats without a quiz. The caption is the prompt | Low |
| **Rate this resume** → "What would you fix first?", or an A/B/C poll ("Bullet A / B / both weak") | Comments | None specific **[low]** | Fits the redline format: ask first, reveal the rewrite after | Low when open-ended; **medium** as "rate 1–10" |
| **Tier lists or rankings** ("8 new-grad roles ranked by posted base") plus "Who's missing?" | Comments (disagreement), saves, sends | Positive and negative comments both go with volume (de Vries) | Data-driven ranking from the DB. Never plant deliberate errors; ask "who's missing?" openly | Low |
| **Part 2 / series** ("Part 2 tomorrow: the interns' pay") | Follows, return viewers | Niche series 6× (n=4) **[low]**. Meta "Series" Reels test reported mid-2026 ([eMarketer, blocked to fetch; search snippet](https://www.emarketer.com/content/meta-series-feature-could-turn-reels-appointment-viewing)) **[low]** | Only when the scheduler has already queued part 2. Pair with **poll-results follow-ups** ("Yesterday 62% of you guessed under $150K. Real: $185K"), using real `poll_attachment` aggregates | Low |
| **Controversial but true** ("Unpopular truth: 41 of 69 new-grad postings this week listed pay") | Comments, sends | Anger and anxiety raise sharing (Berger & Milkman); niche contrarian questions 1.8×; Threads: replies to bait "should not be elevated" | Every number computed from our DB, with the source shown. Frame it as a question, not outrage | **Medium** (drifts into rage bait) |
| **POV memes** ("POV: the OA lands at 11:58 pm") with the mascot | Sends (amusement), comments with a prompt | Amusement raises sharing via arousal (Berger & Milkman Study 2a) | Faceless-friendly. Use motion and voice; avoid majority-text frames | Low |
| **"Send this to…"** (identity-specific: "whoever has an OA this week") | Sends | Sends are the top unconnected-reach signal (Mosseri); practical value +30% | One line, at the payoff, rotated. A 20% holdout with no send line measures whether it helps | Low–medium (explicit share ask) |
| **"Save this for later"** (cheat sheets, deadline calendars, search operators) | Saves (Explore) | Explore predicts saves ([Ranking Explained](https://about.instagram.com/blog/announcements/instagram-ranking-explained)); Hootsuite n=6; carousels 9× saves | Build on the hack format, the account's best performer | Low |
| **Public keyword-reply funnel** ("Comment your target role + city, I'll reply with 3 live roles") | Comments, replies (threads), bio clicks | Niche keyword lead magnets 4.3× within-account and 7.96× comments **[medium–low]**; Instagram's lead-gen carve-out | Fulfilled from the job DB by the reply engine, gated on engine health. Use on about 1 in 3 job posts, with the comment prompt as the add-on | Low–medium |
| **Comment keyword → DM** | Comments, DM threads, link clicks | §3.1 | Dormant (§4.10) | Medium |
| **Wrong answers only** | Comments (humor) | None **[low]** | Needs an existing audience. An empty "wrong answers" thread is anti-social proof. Start after about 1K followers | Low |
| **Giveaways** | Short-term comments and follows (low quality) | Old correlational data ([Tailwind](https://tailwindapp.com/blog/instagram-contest-ideas-that-will-grow-your-followers-70-faster)); unfollow risk ([SME case study](https://www.socialmediaexaminer.com/do-sponsored-instagram-contests-really-work-case-study/)) | No budget. Fulfilment can't be automated. Needs official rules and a release | **High (avoid)** |

### 5.3 Integrity guardrails (they also protect reach)

- **No invented numbers.** Every number traces to a posting or to our own computed data. Never claim "most people guess X" unless our own poll aggregate says so.
- **Puzzles.** Answers come from execution, with the language and version stated. Options must be the real candidate outputs.
- **Pay.** Decoy options are options, not facts. The reveal shows the posted range and the posting's date.
- **Commenters' privacy.** No usernames or comment text are stored, logged or reused in content. Only aggregates are reused.

---

## 6. Q4: CTA wording and placement

### 6.1 Placement evidence

| Source | Finding | Applies how |
|---|---|---|
| Our data (`diag_data.md`) | About 82% leave within 3 s; mean watch 2.47 s; every CTA sits at about 20 s | Only the first 1.5 s reaches most viewers |
| [Wistia, 36,000+ CTAs (Apr 2026)](https://wistia.com/learn/marketing/using-video-ctas) | For videos under 1 minute, place the CTA "in the first quarter" | Put the participation ask up front **[low: hosted video, not IG]** |
| [Meta × Toluna, about 100 ads (posted 4 Aug 2026)](https://tolunacorporate.com/what-makes-short-form-video-ads-work-meta-toluna-study/) | Brand plus core message in the first 5 s: 1.7× more likely to drive strong purchase intent. Audio plus visual cues beat visuals alone | Say *and* show the ask; state the stakes immediately **[medium: ads]** |
| [TikTok for Business (2021)](https://ads.tiktok.com/business/en-US/blog/creative-that-drives-conversions) | Text CTAs: +152% conversion lift; voice-over plus written offer +87% | On-screen text matters, not voice alone **[low: ads]** |
| [Metricool 2026](https://metricool.com/press-release-instagram-study-2026/) | Caption question +36.70% comments; comment-focused CTA +202.78% | Keep the caption question, but it is the 3rd surface, not the 1st **[medium]** |
| [Explore card](https://transparency.meta.com/features/explaining-ranking/ig-explore/) | A positive signal for watching past 11 s | Reveal at 8–12 s and keep the payoff running past 11 s **[high]** |
| `diag_creative.md` | The current end card costs about 2.5–3.5 s of completion on every reel | Remove it; speak the secondary CTA over the payoff |

### 6.2 A second-by-second template for a 15–20 s participation reel

| Time | On screen | Voice-over | Purpose |
|---|---|---|---|
| 0.0 s (frame 0) | The question as the visual, 7 words or fewer, inside the safe zone (x 60–940, y 220–1500). For example "STRIPE NEW-GRAD SWE: POSTED BASE?" with options A–D. No label pills | — | Frame 0 must already be the hook (`diag_creative.md`) |
| 0.0–1.5 s | "Guess first. Poll's in the comments." | "Guess Stripe's posted base for new-grad engineers. Poll's in the comments." | The participation ask, on screen and spoken |
| 1.5–8 s | Options animate. Context (city, level, closing date). A pattern interrupt every 1.5–2.5 s | Build tension using real context | Hold |
| 8–11 s | Reveal: a big number and the posted range, with a sound effect | "It's {range}, straight from their posting." | Payoff |
| 11–16 s | Extension: per-hour equivalent, deadline, a twist | "And applications close Friday." | Crosses 11 s |
| Last 2–3 s | One secondary CTA, rotated, overlapping the content | "Send this to whoever's applying to Stripe." / "Save this before your next OA." / "Part 2 tomorrow: the interns." / "Every link is on the jobs page in bio." | Send, save, follow or bio. No end card |

### 6.3 Surface by surface

| Surface | Who sees it | Use for | Never |
|---|---|---|---|
| On-screen text, 0–1.5 s | Nearly every viewer | The participation ask ("Guess first", "Spot the mistake", "What prints?") | Labels ("JOB DROP"), multiple asks |
| Voice-over, 0–1.5 s | Sound-on viewers (a modeled signal) | The same ask, conversational | Token-word asks ("comment YES"): Facebook demotes bait in audio |
| At the payoff (spoken and on screen) | Those who stay | One secondary CTA (send, save, part 2, bio) | A separate end card; stacked CTAs |
| Caption | Viewers who expand it; search | Add-on posts: the poll question or prompt, short and keyword-first. Other posts: keyword line plus a specific question | "Long captions unrelated to the underlying content" (Help Center low-quality list) |
| Native poll or prompt | Viewers who open comments; the prompt shows a Reply button above the caption (vendor report) | One-tap participation; the pinned-comment substitute | Both on one post (error 2207107) |
| Our seeded comment | Viewers who open comments; position not guaranteed | Source and context; delayed explanation as a reply under it | Answers that spoil the poll; anything posing as a user |
| Public replies | Commenters and readers | Fulfilment, judging answers, follow-up questions | Links (not clickable); identical text |
| Bio link | Profile visitors | The jobs page with all apply links | — |
| Pinned comment | — | Not available via the API | — |

### 6.4 Wording library (no emojis needed; rotate within each family)

**Participation hooks** (frame 0, on screen and spoken):
- "Guess what {Company} posts for this new-grad role. Poll's in the comments."
- "Which pays more? Pick before I reveal it." Use only when the posted gap is large and real.
- "What does this print? Lock in your answer." Python 3.12, executed in CI.
- "Spot the mistake before I fix it."
- "{N} roles close this Friday. Is yours on here?"
- "Intern vs new grad at {Company}: who gets paid more per hour?" Use only if the data supports a surprise.

**Comment-prompt captions** (short experience or search questions):
- "Worst OA question you've gotten?"
- "Which offer would you take, and why?"
- "What would you fix first on this bullet?"
- "Which company should I break down next?" (an advice request)
- "Drop your target role + city. I'll reply with live matches." Only when the engine is healthy.

**Poll options** (each 1–25 characters):
- Pay: "Under $110K" / "$110K–$140K" / "$140K–$170K" / "$170K+"
- Offer: "Remote, lower pay" / "NYC, higher pay"
- Code: "[1, 2, 3]" / "[1, 2]" / "TypeError" / "None"
- Resume: "Bullet A" / "Bullet B" / "Both weak"

**Send lines** (identity-specific; one per post; at the payoff):
- "Send this to whoever has an OA this week."
- "Send this to the friend applying to {Company}."
- "Send this to the group chat that's still refreshing their inbox."
- "Send this to the friend on LeetCode problem 400."

**Save lines** (utility posts only):
- "Save this before your next OA."
- "Save this. The deadlines are in the caption."

**Series lines** (only when part 2 is queued):
- "Part 2 tomorrow: what their interns make."
- "Yesterday you guessed. Here's what {N} of you got right." Uses the real poll aggregate.

**Link lines:**
- Now: "Every apply link is on the jobs page in bio." Saying "link in bio" doesn't affect reach (Mosseri, [SMT 753899](https://www.socialmediatoday.com/news/instagram-doesnt-penalize-posts-that-include-link-in-bio/753899/)).
- Only once `DM_VERIFIED`: "Comment JOBS and I'll DM you the apply links." The post itself must still show the list.

### 6.5 Risky CTA rewrites

| Risky | Safer |
|---|---|
| "Comment YES for part 2" | "Part 2 tomorrow: {topic}." (queued) |
| "Tag a friend who needs this" | "Send this to whoever's applying with you." |
| "Like if you agree" | "Agree or disagree? Tell me why." |
| "Rate this resume 1–10" | "What would you fix first?" or an A/B/C poll |
| "Comment a fire emoji and I'll send the list" | "Full list on the jobs page in bio." Later, a keyword DM once verified |
| "Follow to unlock the list" | Never gate. Show the list; the DM or bio link is a convenience |
| "Share to win" | Don't run prize promotions |
| Generic "Which … next?" at the end of the caption | A specific experience question as a native comment prompt |
| "Send this to the friend who's still looking" (on 93% of reels) | Identity-specific send lines, rotated, with a 20% holdout |

---

## 7. Ranked playbook for @careerstacked

**Ranking criteria**, combined:
1. Effect on the binding constraints, in order: the 3-second hold, then sends, then comments and saves.
2. Can it be automated now with no new permission?
3. Policy safety.
4. Strength of evidence.

"Expected effect" values are **my hypotheses**, anchored to the evidence above. Judge them on per-reach rates against the account's rolling median and a within-day holdout.

### 7.1 The playbook

| # | Mechanic | Expected effect (hypothesis) | Policy risk | Needs | When |
|---|---|---|---|---|---|
| 1 | **Guess the posted pay** + native poll (extended duration) + reveal at 8–12 s + poll-results follow-ups | Skip −5 to −15 points vs the current job-alert template. 1–3 poll votes per 100 reach. First comments. Sends per reach 0.6%+ (surprise) | Low | Current token | Now |
| 2 | **"What does this print?" execution-verified puzzles** + poll (outputs as options) + answer-judging replies + delayed explanation under the seeded comment | Skip −5 to −10 points. 0.5–1.5 comments and 1–3 votes per 100 reach. Saves per reach 1%+ | Low | Current token + execution check in CI | Now |
| 3 | **Comment reply engine** (poll every 15 min; varied, paced, factual replies; hide spam; IDs and counts only) | Every comment answered within one run. Visible comment count at least 2× the comments received. About +21% engagement (Buffer association). The FAQ recommends it | Low (if varied and paced) | Current token | Now: the base for #2, #5, #6 |
| 4 | **Identity-specific send lines** on sendable content (deadlines, "closing Friday", visa or OPT flags, OA season) | Sends per reach from 0.41% toward 0.7–1.0% | Low–medium | Current token | Now; 20% holdout |
| 5 | **Native comment prompt** with experience or search questions on every format without a quiz | From zero to 0.3–0.5 comments per 100 reach | Low | Current token | Now |
| 6 | **Public keyword-reply funnel** ("role + city → 3 live roles") on about 1 in 3 job posts, with the comment prompt as the add-on | The strongest comment driver in the niche (keyword lead magnets 4.3× within-account). 1–3 comments per 100 reach once reach grows, plus bio clicks | Low–medium | Current token + engine-health gate | After #3 is stable |
| 7 | **Pay rankings and tier lists** + "Who's missing?" | Comments from disagreement; saves | Low | Current token | Now |
| 8 | **Spot the mistake** (resume bullet, OA answer) + A/B/C poll | Votes and comments with answers | Low | Current token | Now |
| 9 | **POV memes** with the mascot, motion and voice | Sends (amusement) | Low | Render template | Now |
| 10 | **Contrarian-but-true takes** from our own data | Comments and sends; needs care | Medium | Analytics over the job DB | Now, 1–2 per week |
| 11 | **Series with guaranteed follow-through** + poll-results posts | Follows, return viewers | Low | Scheduler logic + `poll_attachment` reads | Now |
| 12 | **Save-worthy cheat sheets and search hacks** (the best own format) + save line; Sunday carousel with a poll | Saves (Explore) and shares | Low | Current token | Now |
| 13 | **Comment keyword → private reply DM** with the apply links | More comments and DM threads; link clicks | Medium | DM toggle + messaging scope + likely Advanced Access (or a paid tool) | Dormant; auto-detect; promise only when verified |
| 14 | **Liking comments** automatically | Small connected-reach and goodwill effect (FAQ advice) | Low | `instagram_manage_engagement` | Dormant; switches on when the scope appears |
| 15 | **Wrong answers only** | Comments (humor) once there's an audience | Low | — | After about 1K followers |
| 16 | **Giveaways** | Short-term comments and follows, poor quality | **High** | Budget, rules, release | Avoid |
| 17 | Token-word CTAs, like-if, tag-a-friend, reaction votes, rate 1–10, gating, pods, sock puppets, fake or seeded "user" comments | Short-term counts; recommendation risk | **High / prohibited** | — | Never; enforce with a linter on scripts, captions and VO text |

### 7.2 Weekly mix at 5 posts per day (35 per week)

Every item carries exactly one add-on and at most one secondary CTA, as `CONTENT_SCHEMAS.md` requires.

| Posts per week | Format | Add-on | Secondary CTA |
|---|---|---|---|
| 7 | Guess the posted pay (#1) | Poll | Send (applying-to-{Company}) |
| 5 | Code or OA puzzles (#2) | Poll (outputs) or prompt | Save |
| 5 | Deadline / closing-soon / visa alerts (#4); about 2 of them run the keyword funnel (#6) | Comment prompt | Send (identity) or "role + city" |
| 4 | Search hacks and cheat sheets (#12) | Comment prompt ("Which site next?") | Save |
| 4 | Rankings and tier lists (#7) | Comment prompt ("Who's missing?") | Send |
| 3 | Spot the mistake (#8) | Poll A/B/C | Save |
| 4 | POV memes (#9) | Comment prompt (experience question) | Send (group chat) |
| 1 | Contrarian data take (#10) | Poll (agree / disagree / depends) | — |
| 1 | Poll-results follow-up or part 2 (#11) | Comment prompt | Follow / series |
| 1 | Sunday roundup carousel | Poll ("Which would you apply to first?") | Save |

The learning loop should reweight on skip rate first, then sends per reach, then saves and comments-plus-votes per reach.

### 7.3 Measurement plan

**Primary outcome: skip rate.** This needs the insights-collector fix (`diag_data.md` §1). About 44 reels per arm detect a 5-point difference. Randomize arms within each day.

**Secondary outcomes, per reach:**
- sends and saves (`shares_count` and `saved_count` fields work even when insights fail);
- comments from others (excluding our own and our replies);
- poll `total_votes` and prompt responses;
- follows per 1k reach (account level).

**Add-on health**
- Log `caption_add_on_attachment_status` on every post.
- Check that `poll_attachment` is non-null and that `prompt_response` returns `data`.
- Record `expiration_timestamp`.
- Auto-disable an add-on type after 3 consecutive failures, and retry weekly.

**Holdouts**
- 20% of eligible reels with no send line.
- 20% with no add-on, for the first 6 weeks, to learn whether polls help or cannibalize comments.

**Kill rules**
- Retire a format or hook family whose trailing skip rate stays above 75% after 10 posts (`res_algorithm.md`).
- Retire a mechanic that doesn't beat its holdout on its target metric after 30 posts.

**Integrity checks**
- A linter blocks the never-list phrases.
- Any DM wording without `DM_VERIFIED` fails the build.
- Any "I'll reply" wording when the engine is unhealthy fails the build.

---

## 8. Open questions and unverified items

1. **Private replies under Standard Access.** Do they work for commenters with no app role? The docs and one developer report say no. Only a live test, after the owner turns the toggle on and adds the scope, will settle it.
2. **Ranking weight of add-ons.** Do poll votes or prompt responses count toward ranking the way typed comments do? No source says. Measure it with holdouts.
3. **Caption length on add-on posts.** Does the whole caption become the poll question or prompt, or only the first line? This decides how much keyword text add-on posts can carry. Test on one post.
4. **Rendering on v24.0.** Containers are accepted, but rendering, voting and the "Reply" UI need one published post to confirm. Also check the default poll duration (`expiration_timestamp`) and what `is_poll_duration_extended` actually does.
5. **Where our seeded comment shows.** Is the order from `ordered_comments` the same for every viewer, or personalized?
6. **Prompt responses and replies.** Do they appear in `/comments`, and can they be replied to through `/replies`?
7. **Meta Business Suite "Comment to message".** Is it a real, first-party comment-to-DM automation, and can it run account-wide? Sources conflict.
8. **Business Verification** for an individual owner. Advanced Access requires it.
9. **GitHub's 60-day inactivity rule** for scheduled workflows in public repos. Do bot commits keep the 15-minute schedule alive for 12 unattended months?
10. **Instagram's "Series" feature.** Availability and API support are unknown. The source was blocked; there is only a search snippet.
11. **How engagement bait is enforced on Reels.** The live FAQ names it, the Help Center dropped the line, and the system cards don't mention it. The working assumption is that it is still enforced.
12. **Mosseri's Oct 2026 remark** that comments are "not the most important part of value by a long shot" rests on a single secondary source.

---

## 9. Sources (all cited inline above)

**Meta and Instagram policy and statements**
- Instagram Creators FAQ: https://creators.instagram.com/faq?locale=en_US
- Instagram Help Center, Recommendations (facebook.com mirror): https://www.facebook.com/help/instagram/313829416281232 (original: https://help.instagram.com/313829416281232)
- Instagram Help Center, Promotion Guidelines (mirror): https://www.facebook.com/help/instagram/179379842258600
- Instagram Ranking Explained (2023): https://about.instagram.com/blog/announcements/instagram-ranking-explained
- Meta Newsroom, engagement bait (2017, updates through 2019): https://about.fb.com/news/2017/12/news-feed-fyi-fighting-engagement-bait-on-facebook/
- Meta Transparency, engagement bait (CDG): https://transparency.meta.com/features/approach-to-ranking/content-distribution-guidelines/engagement-bait
- Meta Transparency, types of content we demote: https://transparency.meta.com/features/approach-to-ranking/types-of-content-we-demote/
- Meta Transparency, reducing distribution of problematic content: https://transparency.meta.com/enforcement/taking-action/lowering-distribution-of-problematic-content/
- Meta Spam Community Standard: https://transparency.meta.com/policies/community-standards/spam/
- Meta, one set of Community Standards: https://transparency.meta.com/policies/community-standards-unified/
- Reels chaining system card: https://transparency.meta.com/features/explaining-ranking/ig-reels-chaining/
- Explore system card: https://transparency.meta.com/features/explaining-ranking/ig-explore/
- Messenger Platform policy: https://developers.facebook.com/documentation/business-messaging/messenger-platform/policy.md

**Meta developer documentation**
- Caption add-ons: https://developers.facebook.com/documentation/instagram-platform/content-publishing/caption-add-ons
- IG Media poll_attachment: https://developers.facebook.com/documentation/instagram-platform/instagram-graph-api/reference/ig-media/poll_attachment.md
- IG Media prompt_response: https://developers.facebook.com/documentation/instagram-platform/instagram-graph-api/reference/ig-media/prompt_response.md
- IG Media reference (ordered_comments, comments_count, shares_count, saved_count): https://developers.facebook.com/documentation/instagram-platform/reference/instagram-media.md
- IG Media comments: https://developers.facebook.com/docs/instagram-platform/instagram-graph-api/reference/ig-media/comments
- IG Comment: https://developers.facebook.com/documentation/instagram-platform/instagram-graph-api/reference/ig-comment.md
- IG Comment replies: https://developers.facebook.com/docs/instagram-platform/instagram-graph-api/reference/ig-comment/replies
- Comment moderation: https://developers.facebook.com/documentation/instagram-platform/comment-moderation.md
- Webhook fields: https://developers.facebook.com/documentation/instagram-platform/webhooks/fields
- Private replies (Instagram Platform): https://developers.facebook.com/docs/instagram-platform/private-replies/
- Private replies (Instagram messaging): https://developers.facebook.com/documentation/business-messaging/instagram-messaging/features/private-replies.md
- Send a message: https://developers.facebook.com/documentation/business-messaging/instagram-messaging/features/send-message
- Human-agent escalation: https://developers.facebook.com/documentation/business-messaging/instagram-messaging/features/human-agent-escalation.md
- Get started (Allow Access to Messages): https://developers.facebook.com/documentation/business-messaging/instagram-messaging/get-started.md
- App Review: https://developers.facebook.com/documentation/instagram-platform/app-review.md
- Platform overview (access levels, rate limits): https://developers.facebook.com/docs/instagram-platform/overview
- Changelog: https://developers.facebook.com/documentation/instagram-platform/changelog.md
- Developer blog, 22 Apr 2026: https://developers.facebook.com/blog/post/2026/04/22/instagram-api-updates-for-partnerships-metrics-collaboration-and-engagement/
- GitHub Actions schedule event: https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows

**Mosseri and Instagram statements (secondary reporting)**
- SMT, Jan 2025 signals: https://www.socialmediatoday.com/news/instagram-shares-algorithm-2025/738034/
- SMT, May 2024 sends per reach: https://www.socialmediatoday.com/news/instagram-chief-post-share-rates-key-driver-reach/716540/
- SMT, 2 Jun 2024 CTA guidance: https://www.socialmediatoday.com/news/instagram-says-using-certain-ctas-can-impact-post-reach/717732/
- SMT, 5 Jun 2024 clarification: https://www.socialmediatoday.com/news/instagram-clarifies-advice-single-word-ctas-longer-reels/718151/
- SMT, Apr 2026 "hack-type tactics": https://www.socialmediatoday.com/news/instagram-chief-debunks-popular-engagement-hack/816781/
- SMT, Jul 2025 link in bio: https://www.socialmediatoday.com/news/instagram-doesnt-penalize-posts-that-include-link-in-bio/753899/
- BigGo, Nov 2026 podcast summary: https://finance.biggo.com/news/397441c73e4684c3
- The News, May 2026 DMs and reach: https://www.thenews.com.pk/latest/1402768-do-instagram-dms-actually-boost-your-reach-instagram-head-says-no
- Kontentino, Aug 2026 Q&A: https://www.kontentino.com/q-and-a/instagram-dms-reach/
- Business Insider via Yahoo, May 2025: https://www.yahoo.com/news/instagram-head-adam-mosseri-paradigm-100002931.html
- ZoomSphere, Oct 2026 Q&A log: https://www.zoomsphere.com/blog/instagram-algorithm-2026-what-actually-gets-reach
- Engadget, Threads engagement bait: https://www.engadget.com/social-media/meta-is-working-to-fix-threads-engagement-bait-problem-173135011.html
- Buffer on Threads, Jun 2026: https://www.threads.com/@buffer/post/DadeFZxiT5S
- Aubrium, policy archive analysis: https://aubrium.com/blog/engagement-bait-policy
- Snopes, five engagement-bait types: https://www.snopes.com/2017/12/18/facebook-downrank-engagement-bait-spammers/
- Staffordshire University business blog: https://blogs.staffs.ac.uk/business/2018/03/01/facebook-engagement-baiting-and-what-not-to-do/
- Lindsey Gamble, comment Prompt test: https://www.lindseygamble.com/blog/instagram-is-testing-prompts-in-the-comments-of-feed-and-reel-posts
- Engadget, clickable caption links test: https://www.engadget.com/social-media/meta-is-testing-clickable-links-in-instagram-captions-for-verified-subscribers-184555406.html
- PetaPixel, clickable caption links: https://petapixel.com/2026/03/16/instagram-begins-testing-clickable-links-in-post-captions/
- Meta help, links with Meta One: https://www.meta.com/help/subscriptions/1121274400471172/
- eMarketer, Series feature (403; snippet only): https://www.emarketer.com/content/meta-series-feature-could-turn-reels-appointment-viewing

**Research and data**
- Berger & Milkman (2012), JMR: https://faculty.wharton.upenn.edu/wp-content/uploads/2011/11/Virality.pdf
- de Vries, Gensler & Leeflang (2012), JIM: https://www.marketingcenter.de/en/publication/101928 and https://ideas.repec.org/a/eee/joinma/v26y2012i2p83-91.html
- Li, Chang & Liang (2022), JBR: https://ideas.repec.org/a/eee/jbrese/v150y2022icp89-101.html
- Rietveld et al., JIM 49 (summary): https://kellercenter.hankamer.baylor.edu/news/story/2021/what-drives-customer-engagement-instagram
- Brod & Breitwieser (2019), npj Science of Learning: https://www.ncbi.nlm.nih.gov/pmc/articles/PMC6803639/
- JMIR Formative Research (2026), Histo.Embryo account: https://pmc.ncbi.nlm.nih.gov/articles/PMC13674998
- Rival IQ 2025 benchmark: https://get.rivaliq.com/hubfs/eBooks/2025-Social-Media-Industry-Benchmark-Report.pdf
- Metricool 2026 study: https://metricool.com/press-release-instagram-study-2026/
- Socialinsider Reels statistics: https://socialinsider.io/blog/instagram-reels-statistics/
- Buffer, replying to comments: https://buffer.com/resources/replying-to-comments-boosts-engagement/
- Buffer, DM automation: https://buffer.com/resources/instagram-dm-automation/
- HypeAuditor × Manychat: https://hypeauditor.com/manychat/
- Planoly, do automated DMs work: https://www.planoly.com/blog/do-automated-instagram-dms-work
- Planoly, is comment-to-DM allowed: https://www.planoly.com/blog/is-comment-to-dm-allowed-on-instagram.md
- Hootsuite, saves experiment: https://blog.hootsuite.com/experiment-instagram-saves-likes/
- Wistia, video CTAs: https://wistia.com/learn/marketing/using-video-ctas
- Meta × Toluna short-form study: https://tolunacorporate.com/what-makes-short-form-video-ads-work-meta-toluna-study/
- TikTok for Business, creative and conversions: https://ads.tiktok.com/business/en-US/blog/creative-that-drives-conversions
- Tailwind, giveaways: https://tailwindapp.com/blog/instagram-contest-ideas-that-will-grow-your-followers-70-faster
- Social Media Examiner, contest case study: https://www.socialmediaexaminer.com/do-sponsored-instagram-contests-really-work-case-study/

**Vendor and developer reports on tooling**
- Postflow, reel polls and comment prompts: https://postflow.app/blog/instagram-reel-polls-and-comment-prompts
- Socialrails, poll features: https://socialrails.com/blog/instagram-poll-features-guide
- InstantDM, comment links: https://instantdm.com/blog/instagram-comment-links-2026-guide
- heyy.to, Business Suite automations: https://heyy.to/blog/meta-business-suite-comment-auto-reply/
- Meta Business Help, About Inbox: https://business.facebook.com/business/help/294426838452244
- Conferbot, messaging limits: https://www.conferbot.com/limits/instagram
- GitHub PR, private reply under Standard Access: https://github.com/atakansaracoglu/insta-auto/pull/6
- dev.to, private reply lessons: https://dev.to/tushar_kapil/instagrams-dm-api-gives-you-one-shot-per-comment-9-things-i-learned-the-hard-way-22hg
- Manychat pricing: https://manychat.com/pricing and G2: https://www.g2.com/products/manychat/pricing
- Manychat case study (Mindvalley): https://manychat.com/blog/success-stories/mindvalley/
