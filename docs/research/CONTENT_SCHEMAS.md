# Content library schemas (hand-written content for the new formats)

These libraries feed the new formats. Writers produce JSON files that match the schemas below; the format code consumes them. The rules:

- **Stable ids.** Every item has an `id`: a short kebab-case slug that is unique within its file and never changes. Hook ids become `fmt:<format>:<id>`, so ids must contain no `:` characters. Ids, unlike list indices, survive reordering.
- **Append-only.** Never delete or rewrite a published item. Retire it with `"retired": true` instead.
- **Spoken text** is written for the ear: short sentences, contractions, at most about 14 words per line. Write numbers the way they should be heard on screen ("$61.90/hr"). The voice layer turns them into speech.
- **No emoji** anywhere in on-screen text or poll options. The renderer has no emoji font, so icons are drawn instead.
- **On-screen text** must fit:
  - first-frame text: at most 40 characters, at most 2 lines of 16–20 characters
  - card lines: at most 40 characters
  - poll options: 1–25 characters, 2–4 of them
- **Truth rules:**
  - No fabricated statistics, quotes, testimonials or stories presented as real.
  - Skits are clearly hypothetical: prefix them with "POV:" or make the framing obvious.
  - No real company's emails, chats, offer letters or UI.
  - Opinions are framed as opinions.
  - Any factual claim (a search operator, a rule, a date) must be checkable, and gets a `source` or `verification` note.
- **Safety:**
  - Punch at situations, never at real people or groups.
  - No slurs or profanity stronger than "dang".
  - No medical, legal or financial advice beyond everyday career tips.
  - Nothing that promises a DM or a link the system cannot deliver. "Link in bio" is allowed only where the schema says so.
- **Engagement:** every item carries exactly one engagement mechanic, either a native poll (`{"type":"poll","question":...,"options":[...]}`) or a comment prompt (`{"type":"comment_prompt","prompt":...}`). It also carries one specific send line that names a recipient ("Send this to the friend who …"). Never use "comment YES" or "like if".
- **Hooks:** the spoken hook is at most 8 words and 45 characters, and speakable in at most 1.6 s. It contains at least one tension device: a number with a unit, a contrast, a challenge ("Guess", "Spot"), a negative command ("Stop", "Never"), an identity call, or a surprising negation. Banned openers: a company list, "Apply to", "Make your", "Tip:", dates, "Here are", "When they ask".

## 1. `pov_memes.json`: relatable POV skits with the mascot (format `pov_meme`, 7–14 s)

```json
{"id": "oa-link-arrived", "topic": "oa", "first_frame_text": "POV: the OA link just arrived",
 "phone_ui": {"type": "email", "title": "Online Assessment", "body": "90 minutes · 2 questions"},
 "lines": [
   {"speaker": "narrator", "text": "Ninety minutes. Two questions.", "expression": "shocked", "screen": ""},
   {"speaker": "narrator", "text": "Question one says easy.", "expression": "sweating", "screen": "'Easy'"},
   {"speaker": "narrator", "text": "Read the constraints first.", "expression": "thinking", "screen": "n ≤ 10^5 → O(n log n)"}],
 "payoff": {"title": "Before you code:", "lines": ["Read constraints", "Pick the complexity", "Then code"]},
 "engagement": {"type": "poll", "question": "How'd your last OA go?", "options": ["Passed", "Pain", "Didn't start"]},
 "send_line": "Send this to whoever has an OA this week.",
 "audio_mood": "tense"}
```

- `topic` is one of: oa, ghosting, rejection, leetcode, fomo, imposter, career_fair, recruiter_call, group_project, first_week, return_offer, networking, linkedin, behavioral, cover_letter, gpa, layoffs_ai, offer_decision, relocation, other.
- `screen` holds short on-screen text per line; it may be empty.
- At most 4 lines, plus the payoff card.

## 2. `code_puzzles.json`: "What does this print?" (format `code_puzzle`, 10–16 s)

```json
{"id": "list-aliasing-grid", "language": "python", "concept": "aliasing",
 "code": "a = [[0] * 3] * 3\na[0][0] = 1\nprint(a[1][0])",
 "question": "What does this print?",
 "options": ["0", "1", "Error"], "answer_index": 1,
 "explain": "* copies the same inner list 3 times.",
 "difficulty": "medium"}
```

- `code` is at most 6 lines of at most 34 characters each, uses only the Python 3.11 standard library, has no input/IO/network, and runs in under 1 s.
- `options` holds 2–4 options of at most 25 characters each, and the correct one equals the program's exact stdout (stripped).
- Every item is **verified by execution**. An item whose real output differs from `options[answer_index]` is rejected.
- `explain` is at most 90 characters.
- `concept` is one of: aliasing, mutable_default, float, integer_division, scope, closures, late_binding, truthiness, identity_vs_equality, string_methods, slicing, sorting, dict_order, set_ops, generators, unpacking, short_circuit, exceptions, bitwise, other.

## 3. `hot_takes.json`: opinions that spark polls (format `hot_take`, 12–20 s)

```json
{"id": "leetcode-isnt-the-problem", "first_frame_text": "LeetCode isn't your problem.",
 "lines": [
   {"text": "LeetCode isn't your problem.", "role": "hook"},
   {"text": "No OAs at all? That's your resume.", "role": "context"},
   {"text": "Failing the OAs? Then it's LeetCode.", "role": "reveal"}],
 "payoff": {"title": "Find your bottleneck", "lines": ["No OAs → resume", "No interviews → OAs", "No offers → interviews"]},
 "engagement": {"type": "poll", "question": "Agree?", "options": ["Agree", "Cope"]},
 "send_line": "Send this to the friend on problem 500.",
 "opinion": true}
```

## 4. `resume_spot.json`: "Spot the line that's wasting space" (format `resume_spot`, 12–18 s)

```json
{"id": "responsible-for-tasks", "role_context": "SWE intern resume (example)",
 "bullets": ["Built a React dashboard used by 40 TAs", "Responsible for various tasks",
             "Cut API latency 35% with Redis caching", "Led 4-person team to ship a club app"],
 "weak_index": 1, "why_weak": "No action, no result, no number.",
 "rewrite": "Automated grading for 300 students, saving TAs 6 hrs/week",
 "engagement": {"type": "poll", "question": "Which line wastes space?", "options": ["Line 1", "Line 2", "Line 3", "Line 4"]},
 "send_line": "Send this to the friend fixing their resume tonight."}
```

The resume is labeled "example resume". Bullets are at most 60 characters; the rewrite is at most 70 characters and contains a number.

## 5. `answer_abc.json`: "Which answer gets the offer?" (format `answer_abc`, two voices, 14–22 s)

```json
{"id": "why-should-we-hire-you", "question": "Why should we hire you?",
 "answers": {"A": "Honestly, I'm the best candidate you'll see.", "B": "I'm hardworking and a fast learner.",
             "C": "I shipped a scheduling app 300 students use. I'd bring that here."},
 "best": "C", "why": "Specific proof beats adjectives.",
 "traps": {"A": "arrogant", "B": "generic"},
 "engagement": {"type": "poll", "question": "Which gets the offer?", "options": ["A", "B", "C"]},
 "send_line": "Send this to the friend with an interview this week."}
```

Each answer is at most 90 characters. The "interviewer" speaker reads the question and the "candidate" speaker reads the answers.

## 6. `hacks_v2.json`: search tricks shown in a URL or search bar (format `hack`, extends the existing library)

```json
{"id": "google-site-greenhouse", "site": "Google", "hook": "Find jobs before they hit LinkedIn.",
 "before": "software engineer intern", "after": "site:boards.greenhouse.io \"software engineer intern\"",
 "explain": "This searches company job boards directly.", "why": "Many roles land here first.",
 "engagement": {"type": "comment_prompt", "prompt": "What search trick should I show next?"},
 "send_line": "Send this to the friend applying to three-week-old postings.",
 "verification": "documented", "source": "https://support.google.com/websearch/answer/2466433"}
```

- `verification` is "documented" (an official doc link in `source`) or "community" (widely reported behaviour: say so in `source`, and phrase `explain` cautiously).
- Hacks that need login, violate terms of service, or scrape are excluded.

## 7. `playbooks.json`: crisis and moment playbooks (format `playbook`, 15–25 s)

```json
{"id": "ghosted-follow-up", "situation": "ghosted", "first_frame_text": "Day 23 of 'we'll be in touch'",
 "hook": "Day twenty-three. Still nothing.",
 "steps": ["Send one follow-up on day 7–10", "Keep it to two sentences", "Then keep applying"],
 "template": "Hi [name], I'm still very interested in [role]. Any update on timing?",
 "engagement": {"type": "poll", "question": "Longest you've been ghosted?", "options": ["1 week", "1 month", "Still waiting"]},
 "send_line": "Send this to the friend refreshing their inbox."}
```

## Data-driven formats (code, not libraries)

These are built from the posting corpus at plan time. The format code owns them, and they never run out:
- `guess_pay`: real wordmark, role and city; decoys at 0.6x and 0.8x of the real value
- `pay_math`: "12 weeks at $X/hr = ?"
- `pay_podium`: "#1 intern pay this week", a weekly series
- `two_cities`: only for postings that list per-location ranges
- `siren_alert`: "first seen today"
- `myth_data`: run only when the corpus supports the claim
