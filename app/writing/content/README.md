# Content libraries

Hand-written items for the reel formats: one JSON file per library, each a JSON
array of objects. `app/writing/content_library.py` loads them and
`app/writing/content_lint.py` checks them; the full rules and limits live there.

| File | One item is |
| --- | --- |
| `pov_memes.json` | A "POV:" skit: a generic phone screen (chat, email, notes or notification), 1-4 voiced lines, a payoff card. |
| `code_puzzles.json` | A short Python snippet and "What does this print?" with 2-4 options as the poll. The linter runs the code to check the answer. |
| `hot_takes.json` | An opinion in 2-4 lines (hook first, then context and reveal) with a payoff card. Always `"opinion": true`. |
| `resume_spot.json` | An example resume with 3-4 bullets, the weak one, why it's weak, and a rewrite with a number. |
| `answer_abc.json` | An interview question with answers A, B and C, the best one, why, and a short label for each trap. |
| `hacks_v2.json` | A search or site trick (before and after), why it works, and how it was checked: `verification` plus `source`. |
| `playbooks.json` | What to do in one situation (ghosted, offer deadline...): 2-4 steps and a message template. |

Every item has:

- a stable `id`: kebab-case, at most 40 characters, no `:` and never starting with `g-` (hooks are
  tracked as `fmt:<format>:<id>`; `g-` marks generated items, below);
- exactly one `engagement` mechanic, a native poll or a comment prompt, asking a real question
  (a code puzzle's `question` and `options` are its poll);
- one `send_line` that starts "Send this to" and says exactly who it's for
  ("Send this to the friend refreshing their inbox.").

## Writing rules

- No made-up statistics, quotes, testimonials or "real stories". Skits start with "POV:".
- No real company names in skits, takes, resume examples, answers or playbooks, and no real
  company's emails, chats, offer letters or screens.
- Any factual claim (hacks) says how it was checked: `"documented"` with a link to the official
  doc, or `"community"` with cautious wording ("usually", "may").
- No emoji, no links outside `source`, nothing stronger than "dang".
- No engagement bait ("comment YES", "like if", "tag a friend", "follow for part 2") and no
  promises the system can't keep (links, DMs, a part 2).

## Append-only

Posted items are referenced by id, so:

- Add new items at the end of the file.
- Never delete an item, change its id or reuse an id. Don't rewrite an item that has been posted;
  retire it and add a new one.
- To stop using an item, add `"retired": true`. The loader skips it and the counts leave it out,
  but it is still linted and its id stays taken.

## Generated items

Weekly library growth (`app/writing/library_growth.py`) adds model-written items to every
library except `hacks_v2`: search tricks must be checked by hand, so they are never generated.
Generated items live in the database (`generated_items` table), not in these files. Each must pass
the same linter plus stricter rules (no money, percentages or years, no real companies, no legal,
visa, tax or medical topics, no `source`), must not repeat any id, hook or headline here, and must
score at least 8/10 with a second model call. Their ids are `g-` plus a short hash.

Formats read a library with `content_library.items(kind, db)`: the live items from these files
first, then the active generated ones. `content_library.load(kind)` returns only these files.

## Lint before you commit

    python scripts/lint_content.py

It prints each library's counts and every problem with the item's id, and exits 1 if anything is
wrong. `tests/test_content_lint.py` runs the same check in CI, and the loader skips any item that
fails, so a bad item never reaches a reel.
