# Live token capabilities (measured 2026-12-09 via the inspect workflow, read-only)

- Token type: USER (long-lived; "expires: never"), valid.
- **Data access expires 2027-02-05** — after that, API calls stop working until the owner logs in again (re-auth the app). Must alert the owner ~3 weeks ahead.
- Granted permissions: business_management, instagram_basic, instagram_content_publish, **instagram_manage_comments**, **instagram_manage_insights**, pages_read_engagement, pages_show_list, public_profile.
- NOT granted: instagram_manage_messages / pages_messaging. DMs readable: no — "(#200) The account owner has disabled access to instagram direct messages" (Instagram app setting: Messages > Connected tools > Allow access to messages is OFF).
- Account: @careerstacked, 7 followers, 146 posts. Publishing quota used: 4 of 100 per 24h.
- Last 10 posts: 0 comments in total. Reading comments works.

Implications:
- CAN now: read comments on own media, reply to comments publicly (POST /{comment-id}/replies), post own comments on own media (POST /{media-id}/comments), hide/delete comments (moderation).
- CANNOT now: Private Replies / comment-to-DM. Build it gated on a capability check (needs owner to grant instagram_manage_messages and enable "Allow access to messages"), never promise a DM in a post unless the capability is live.
- Graph host: graph.facebook.com (Facebook Login). API version in use: v24.0.

## Live publishing probe (inspect run 48217660513, 2026-12-09 03:01–03:06 UTC; nothing published)

Every container reached `FINISHED` (accepted + processed), API v24.0, Facebook Login token:

| Probe | Result |
|---|---|
| direct (resumable) upload, no tunnel | FINISHED — rupload.facebook.com path works end to end |
| direct upload + `poll_attachment` | FINISHED (accepted at container creation) |
| direct upload + `is_comment_prompt_used` | FINISHED |
| URL upload + poll / + comment prompt | FINISHED / FINISHED |
| `GET ig_audio?audio_type=music` | 25 tracks (e.g. Don Toliver "VOGUE", Lana Del Rey "Calico Christmas", "December Magic"); commercial catalog is available to this account |
| direct upload + `audio_configuration` / URL + audio | FINISHED / FINISHED |
| Gemini TTS with LLM_API_KEY | models: gemini-2.5-flash-preview-tts, gemini-3.1-flash-tts-preview, gemini-3.8-flash-lite-tts, gemini-3.8-flash-tts, gemini-2.5-pro-preview-tts. gemini-2.5-flash-preview-tts returned 163,726 bytes of audio/L16 PCM 24 kHz for a short line (voice "Puck") |

Caveats:
- FINISHED proves the container accepted the parameter; whether a poll/prompt actually renders is only provable after publishing (`GET /{media}/poll_attachment`, `/prompt_response`). Add-on errors 2207101–2207107 can surface at publish, and the post still publishes without the add-on. So: verify after publish, record per-feature success, auto-disable a feature after repeated misses.
- The tunnel needed 3 attempts this run (attempts 1–2 failed) — the retry added in 4d10de5 is doing real work; direct upload is a proven fallback.
- Gemini TTS free-tier quotas are small (per-minute and per-day request caps). Batch a whole script into one request (multi-speaker for dialogue), cache, and fall back to Kokoro on any 429/5xx/quality-check failure.

## Doc pointers found by the algorithm research (res_algorithm.md §5, §12) — use these
- Caption add-ons doc: https://developers.facebook.com/documentation/instagram-platform/content-publishing/caption-add-ons
  - `poll_attachment={"option_a":"…","option_b":"…"}` (2–4 options, 1–25 chars), or `is_comment_prompt_used=true` (caption becomes the prompt). One add-on per post. Write-once. Facebook Login only.
  - Read back `caption_add_on_attachment_status` on the IG Media (`POLL_CREATION_FAILURE` / `PROMPT_CREATION_FAILURE`). Publishing can succeed even when the add-on fails, so check this field after publishing.
  - Reading prompt-response usernames needs instagram_manage_comments (granted).
- Audio API doc: https://developers.facebook.com/documentation/instagram-platform/content-publishing/audio-api
- Changelog: https://developers.facebook.com/documentation/instagram-platform/changelog/ — is_ai_generated is readable on IG Media (verify it stuck).
