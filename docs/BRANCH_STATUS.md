# Branch status: claude/laughing-ride-uie56u

Production runs from `main`. **Nothing on this branch reaches the account until it is
merged into `main`.** The plan behind the work is in [GROWTH_PLAN.md](GROWTH_PLAN.md);
the research is in [research/](research/).

## What is on the branch

| Package | State | What it changes |
|---|---|---|
| Learning v2 | merged, verified | Scores reels on retention (skip rate, watch time), engagement and reach lift instead of raw likes. Insights are read twice a day and never overwritten with blanks. Experiment arms are scored on what actually ran. |
| Visual v2 + mascot | merged, verified | Frame-0 hooks, visual worlds, motion, covers, frame QA, the intern mascot. Screenshots of company pages are off by default; job cards are drawn from data. |
| Voice v2 | merged, verified | Gemini TTS reads the script in one take, aligned word by word for captions, re-paced and polished. Kokoro takes over on any failure. Voice-free reels are possible. |
| Publishing v2 | merged, verified | Polls, comment prompts, Instagram music, covers. Optional fields are dropped only after Meta refuses them, and the reel still posts. |
| Content libraries | merged | Hacks, playbooks, code puzzles, POV skits, A/B/C answers, resume spot and hot takes, with a linter that runs every code puzzle. Weekly library growth now covers these kinds too. The planner does not use the new kinds yet. |
| Comment engine | merged, **switched off** | Replies to comments and seeds a first comment. Off by default (`COMMENT_REPLIES=false`, `COMMENT_LLM_REPLIES=false`) until item #3 below is built. |
| Segment plug-in points | merged | Groundwork for the show: a drawer registry, a segment registry and script metadata. No segments exist yet, so planning is unchanged. |

Checks run on the branch:
- the full test suite: 1029 pass, 1 skipped;
- a test that builds a database from the production schema of 2026-12-09, then runs render, publish and learning on old rows;
- an end-to-end rehearsal on a copy of the production database: plan, real renders, and publishing with Meta faked. It passed before the content and comment merges;
- CI tests and preview renders: green on every checked commit;
- a no-posting voice check in GitHub Actions with the real key on Dec 11: Gemini voiced the test reel in 8.7 s, and captions matched 98.7% of the spoken words.

Other accounts' captions (from the trend scan) are no longer stored in the public DB or printed in logs or reports; only their topic tags are kept.

## Merging into main

Merge the branch into `main` in one go when you are ready, then watch the first day of
Actions runs. If anything looks wrong, revert that merge commit to restore the previous
behaviour. The database only gains tables, so the old code still runs on it.

## Not done yet (next session)

The weekly usage limit stopped the work here. Next, in this order (details in
GROWTH_PLAN.md §13):

1. **Wave 0, "do no harm":**
   - #2 pin the AI label so it is never dropped;
   - #3 build the safe comment defaults, then switch the comment engine on;
   - #5 a run deadline, a WAL checkpoint and a quiet run;
   - #6 a clock that stops after its last slot;
   - #7 token hold mode;
   - pin the `cloudflared` download to a version and checksum.
2. **Wave 1 #10, "stop the bleeding":**
   - no repeat within 90 days;
   - 3 posts a day to start; the code default of `posts_per_day` is 20 today, and production sets 5;
   - no "hiring right now" for postings first seen more than 30 days ago. A rehearsal on the Dec 9 data planned reels saying "hiring right now" about postings first seen 211–223 days earlier, and planned the same hook twice in one day.
3. **Wave 1:**
   - #9 escapes and Thompson sampling;
   - #13 voice-free and frame-0 tests. #13 also replaces the three-voice experiment with one host voice.
4. **The show (Wave 3):**
   - segment modules in `app/writing/segments/` and drawers in `app/media/drawers/`;
   - a planner behind `SHOW_MODE`;
   - Higher or Lower, POV, the intern's hack, and Intern vs the OA.

## Owner actions

See GROWTH_PLAN.md §11. In short: one prepared session of about 60 minutes before
**Feb 5, 2027**, when the Instagram token expires:
- re-authorize with every scope;
- give YouTube consent;
- set the profile, bio and pinned reels.

Optional: set the `BRAND_HANDLE` repository variable if the handle ever changes (the default is `@careerstacked`).
