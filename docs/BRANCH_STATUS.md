# Branch status: claude/laughing-ride-uie56u

Production runs from `main`. **Nothing on this branch reaches the account until it is
merged into `main`.** The plan behind the work is in [GROWTH_PLAN.md](GROWTH_PLAN.md);
the research is in [research/](research/).

## What is on the branch

| Package | State | What it changes |
|---|---|---|
| Learning v2 | merged | Judges reels on retention (skip rate, watch time) and reach lift instead of raw likes; experiment arms are scored on what actually ran. |
| Visual v2 + mascot | merged | Frame-0 hooks, visual worlds, motion, covers, frame QA, the intern mascot. Screenshots of company pages are off by default; job cards are drawn from data. |
| Voice v2 | merged | Gemini TTS read in one take, aligned word by word for captions, re-paced, polished; Kokoro is the fallback for any failure. Voice-free reels possible. |
| Publishing v2 | merged | Polls, comment prompts, Instagram music, covers; optional fields are dropped only after Meta refuses them, and the reel still posts. |
| Comment engine | in review | Replies to comments and seeds a first comment. |
| Content libraries | in review | New libraries (hacks, playbooks, code puzzles, POV) and library growth. |
| Wave 0 "do no harm" | queued | AI label pinned, template-only comment replies, third-party captions scrubbed from the public DB, run deadline, a clock that stops after its last slot, token hold mode, 3 posts a day, no repeats within 90 days. |

Checks run on every merge: the full test suite (444 passing at the last merge), a
test that builds a database from the production schema of 2026-12-09 and runs
render, publish and learning on old rows, and a local end-to-end rehearsal on a copy
of the production database (plan, real renders, publishing with Meta faked).

## Before merging into main

Wait for the Wave 0 row above to say **merged**. It turns the riskier new behaviour off
or makes it safe by default. Then merge the branch into `main` in one go. If anything looks wrong
afterwards, reverting that merge commit restores the previous behaviour; the database
only gains tables, so the old code still runs on it.

## Owner actions

See GROWTH_PLAN.md §11. In short: one prepared session of about 60 minutes before
**Feb 5, 2027**, when the Instagram token expires. Re-authorize with every scope, give
YouTube consent, and set the profile, bio and pinned reels. Optional: set the
`BRAND_HANDLE` repository variable if the handle ever changes (the default is
`@careerstacked`).
