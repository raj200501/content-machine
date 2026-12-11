# Upgrade contracts: the shared vocabulary between work packages

Every package reads this before coding. If a package needs a key that isn't listed here, it adds an **optional** key with a safe default and documents it in its final report. Keys are never renamed or removed. Every key is optional: old scripts and renders without them must keep rendering and publishing exactly as before.

## 1. Script-level metadata (`ScriptPackage.metadata`, stored in `scripts.metadata_json`)

Already existing: `format`, `scenes`, `hook_id`, `word_count`, `source_item_ids`, `variant`.

| Key | Type | Producer | Consumer | Meaning |
|---|---|---|---|---|
| `world` | `"paper" \| "alert" \| "phone" \| "classic"` | formats | visual kit | Default visual world for all scenes. Missing means `"classic"`, today's purple look. Existing formats get a world assigned by the visual-kit package. |
| `voice_mode` | `"tts" \| "none"` | formats / experiments | voice | `"none"` is a voice-free reel: no TTS, timing comes from reading speed, music carries the sound. Missing means `"tts"`. |
| `voices` | `{speaker_id: voice_name}` | formats | voice | Overrides for dialogue speakers. Missing means the voice package's defaults per speaker id. |
| `loop` | bool | formats | visual kit | Last frame matches frame 0 (seamless loop). |
| `cover_text` | str, ≤ 4 words | formats | visual kit | Big words on the cover image. Missing means derived from the hook. |
| `series` | str, ≤ 18 chars | formats | visual kit | Series badge on cover and frame 0, e.g. "GUESS THE PAY". |
| `addon` | `{"type":"poll","question":str,"options":[2–4 str]}` or `{"type":"comment_prompt","prompt":str}` | formats | publishing v2 | Native caption add-on. Options are 1–25 chars each. |
| `answer` | `{"key":"B","text":str,"explain":str}` | quiz/guess formats | comment engine | Lets replies judge commenters' answers. |
| `first_comment` | str | formats | comment engine | Posted once as the account's own first comment. |
| `audio_mood` | `"hype" \| "upbeat" \| "chill" \| "tense" \| "emotional" \| "neutral"` | formats | publishing v2 (IG music pick) | |
| `variant` | dict | experiments (planning), publishing v2 (adds `music_source`) | learning | Every key in it is an A/B arm that learning summarizes. |

## 2. Scene spec keys (each dict in `metadata.scenes`, one per spoken line; `len(scenes) == len(lines)`)

Already existing: `kind`, `stage`, plus per-format data keys.

| Key | Type | Consumer | Meaning |
|---|---|---|---|
| `world` | as above | visual kit | Per-scene override of the script world. |
| `starter` | `"slam" \| "counter" \| "strike" \| "react"` | visual kit | Frame-0 opening move. Only read on scene 0. |
| `headline` | str (2–6 words) | visual kit | Big tension line on frame 0 / that scene. While it is on screen, word captions are suppressed. |
| `role` | `"hook" \| "context" \| "pre_reveal" \| "reveal" \| "close"` | voice (speed map), visual kit (interrupts) | Line's dramatic role. |
| `speed` | float | voice | Explicit per-line speed; overrides the role's speed. |
| `pause_after` | float (s) | voice | Explicit pause after this line, e.g. 0.30 s beat before a reveal. |
| `speaker` | str speaker id (`"narrator"`, `"host"`, `"interviewer"`, `"candidate"`, `"recruiter"`, `"mascot"`, `"friend"`) | voice, visual kit | Who says the line. Missing means `"narrator"`. |
| `expression` | `"neutral" \| "shocked" \| "smug" \| "crying" \| "sweating" \| "side_eye" \| "happy"` | visual kit / mascot | Mascot expression for this line. |
| `interrupts` | list of `{"at": seconds_into_line, "kind": "punch" \| "flip" \| "shake"}` | visual kit | Pattern interrupts. |
| `sfx` | list of `{"at": seconds_into_line, "name": SFX_NAME}` | visual kit → audio | Extra sound events beyond the automatic ones. |

## 3. Sound effect names (`SFX_NAME`)

The visual kit emits `(time, name)` events. The audio package synthesizes every name in this list, and must render any unknown name as silence, never raise. All sounds are synthesized in code (no licensed samples) and peak about 6 dB under the voice.

`whoosh, pop, click, tick, cash, buzzer, ding, scratch, rejection, siren, stamp, thud, swoosh, notify, typing, riser, boom`

## 4. Render metadata (`RenderArtifact.metadata`, saved with the render job)

Already existing: `tts_engine`, `work_dir`, `thumb_offset_ms`, `scenes`, `style`, `variant`.

| Key | Producer | Consumer | Meaning |
|---|---|---|---|
| `cover_path` | visual kit | publishing v2 | 1080x1920 sRGB JPEG cover, < 8 MB. |
| `thumb_offset_ms` | visual kit | publishing | Points at the designed hook frame. |
| `music_source` | publishing v2 (render-time plan) | publishing, learning | `"ig_audio" \| "bed" \| "none"`. |
| `voice_mode` | voice | publishing (IG music volume: loud when `"none"`), learning | |
| `tts_engine` | voice | learning | The engine actually used, e.g. `"gemini:gemini-3.8-flash-tts:Puck"` or `"kokoro:af_heart"`. |
| `frame0_check` | visual kit | QA / previews | `{"passed": bool, "issues": [...]}` |

## 5. Experiment dimensions (`experiments.DIMENSIONS`)

Learning v2 owns the mechanics. Packages add dimensions with a one-line entry, and every value must render correctly. Planned: `voice` (voice ids/engines), `voice_mode` (`"tts"`, `"none"`), `frame0_starter`, `music_source` (written at render time by publishing v2), `length_bucket`. Old dimensions stay so history remains readable.

## 6. Rules every package keeps

- Every key optional, with backward-compatible defaults.
- `hook_id` = `fmt:<format>:<key>`, where the key contains no `:`.
- Libraries are append-only, because keys are indices.
- No fabricated statistics: every number comes from postings data (`JobRecord`/`Market`), our own corpus counts, or curated library text with a source.
- Nothing personal is persisted. The `state` branch holding the SQLite DB is PUBLIC, and so are the Actions logs. Store IDs and counts only: never commenter usernames or comment text.
- Instagram safe zone for content: x 60–940, y 220–1500. Text must cover well under half the frame, because Instagram down-ranks reels with "the majority of the image covered by text".
