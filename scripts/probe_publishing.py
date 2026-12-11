"""Check which publishing features this account and token support, without posting.

Creates media containers and checks that Meta accepts them, but NEVER publishes:
media_publish is not called, and unpublished containers expire after 24 hours.
Tests: direct (resumable) upload, native polls and comment prompts (caption
add-ons), trending audio from the Instagram Audio API, and (if an LLM key is
set) whether that key can produce speech with Gemini TTS.

The repository is public, so this prints yes/no, counts, status codes and public
track titles only: never a token, key or anything private.

Usage (the inspect workflow runs it): python scripts/probe_publishing.py
Uses PUBLIC_MEDIA_BASE_URL and MEDIA_STAGING_DIR when the tunnel wrapper provides them.
"""

from __future__ import annotations

import base64
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import Settings  # noqa: E402
from app.publishing.instagram_meta import InstagramMetaPublisher, MetaAPIError  # noqa: E402

RESULTS: dict[str, str] = {}


def report(name: str, outcome: str) -> None:
    RESULTS[name] = outcome
    print(f"{name}: {outcome}", flush=True)


def describe(exc: Exception) -> str:
    return str(exc)[:220] if isinstance(exc, MetaAPIError) else type(exc).__name__


def make_video(path: Path) -> None:
    subprocess.run(
        [
            "ffmpeg", "-y", "-loglevel", "error",
            "-f", "lavfi", "-i", "color=c=0x1d1b2e:s=1080x1920:d=4:r=30",
            "-f", "lavfi", "-i", "sine=frequency=330:duration=4",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-profile:v", "high",
            "-c:a", "aac", "-ar", "48000", "-b:a", "128k", "-shortest",
            "-movflags", "+faststart", str(path),
        ],
        check=True,
    )


def status_of(publisher: InstagramMetaPublisher, container_id: str, wait_seconds: int = 150) -> str:
    token, _ = publisher.publish_credentials()
    deadline = time.time() + wait_seconds
    last = "?"
    while time.time() < deadline:
        data = publisher._request("GET", container_id, params={"fields": "status_code,status", "access_token": token})
        last = str(data.get("status_code", "?"))
        if last in {"FINISHED", "ERROR", "EXPIRED"}:
            if last == "ERROR":
                last += f" ({str(data.get('status', ''))[:120]})"
            return last
        time.sleep(6)
    return f"{last} (still processing after {wait_seconds}s)"


def resumable(publisher: InstagramMetaPublisher, video: Path, caption: str, extra: dict[str, str]) -> str:
    token, ig_user_id = publisher.publish_credentials()
    data = publisher._request(
        "POST", f"{ig_user_id}/media",
        data={"media_type": "REELS", "upload_type": "resumable", "caption": caption, **extra, "access_token": token},
    )
    container_id = str(data["id"])
    uri = str(data.get("uri") or "")
    if not uri.startswith("https://rupload.facebook.com/"):
        uri = f"https://rupload.facebook.com/ig-api-upload/{publisher.settings.meta_graph_api_version}/{container_id}"
    publisher.upload_video_bytes(container_id, uri, video)
    return status_of(publisher, container_id)


def by_url(publisher: InstagramMetaPublisher, video_url: str, caption: str, extra: dict[str, str]) -> str:
    token, ig_user_id = publisher.publish_credentials()
    data = publisher._request(
        "POST", f"{ig_user_id}/media",
        data={"media_type": "REELS", "video_url": video_url, "caption": caption, **extra, "access_token": token},
    )
    return status_of(publisher, str(data["id"]))


def attempt(name: str, func, *args) -> None:
    try:
        report(name, func(*args))
    except Exception as exc:  # each probe is independent
        report(name, f"no: {describe(exc)}")


def probe_gemini_tts(key: str) -> None:
    host = "https://generativelanguage.googleapis.com/v1beta"
    try:
        listing = requests.get(f"{host}/models", params={"key": key, "pageSize": 200}, timeout=30)
    except requests.RequestException as exc:
        report("gemini_tts", f"no: {type(exc).__name__}")
        return
    if listing.status_code >= 400:
        report("gemini_tts", f"no: model list HTTP {listing.status_code} (not an AI Studio key?)")
        return
    names = [str(m.get("name", "")).removeprefix("models/") for m in listing.json().get("models", [])]
    tts = sorted((n for n in names if "tts" in n), key=lambda n: ("pro" in n, n))
    report("gemini_tts_models", ", ".join(tts) or "none")
    for model in tts[:3]:
        body = {
            "contents": [{"parts": [{"text": "Say it like a friend sharing a secret: this internship pays sixty dollars an hour."}]}],
            "generationConfig": {
                "responseModalities": ["AUDIO"],
                "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": "Puck"}}},
            },
        }
        try:
            response = requests.post(f"{host}/models/{model}:generateContent", params={"key": key}, json=body, timeout=90)
        except requests.RequestException as exc:
            report(f"gemini_tts[{model}]", f"no: {type(exc).__name__}")
            continue
        if response.status_code >= 400:
            report(f"gemini_tts[{model}]", f"no: HTTP {response.status_code}")
            continue
        parts = ((response.json().get("candidates") or [{}])[0].get("content") or {}).get("parts") or []
        audio = next((p.get("inlineData") for p in parts if p.get("inlineData")), None)
        if audio:
            raw = base64.b64decode(audio.get("data", ""))
            report(f"gemini_tts[{model}]", f"yes: {len(raw)} bytes, {audio.get('mimeType', '?')}")
            return
        report(f"gemini_tts[{model}]", "no: reply had no audio")


def main() -> int:
    settings = Settings()
    if not settings.instagram_access_token:
        print("No INSTAGRAM_ACCESS_TOKEN; nothing to probe.")
        return 0
    publisher = InstagramMetaPublisher(settings)
    work = Path(os.environ.get("MEDIA_STAGING_DIR", "output/published/staged"))
    (work / "reels").mkdir(parents=True, exist_ok=True)
    video = work / "reels" / "probe-not-published.mp4"
    make_video(video)
    print("Nothing is published by this probe; test containers expire on their own.\n", flush=True)

    caption = "Probe container, never published."
    poll = {"poll_attachment": json.dumps({"option_a": "Yes", "option_b": "No"}), "caption": "Would you take this offer?"}
    prompt = {"is_comment_prompt_used": "true", "caption": "Worst interview question you've had?"}

    attempt("direct_upload", resumable, publisher, video, caption, {})
    attempt("direct_upload+poll", resumable, publisher, video, poll["caption"], {"poll_attachment": poll["poll_attachment"]})
    attempt("direct_upload+comment_prompt", resumable, publisher, video, prompt["caption"], {"is_comment_prompt_used": "true"})

    base = os.environ.get("PUBLIC_MEDIA_BASE_URL", "").rstrip("/")
    video_url = f"{base}/reels/{video.name}" if base else ""
    if video_url:
        attempt("url+poll", by_url, publisher, video_url, poll["caption"], {"poll_attachment": poll["poll_attachment"]})
        attempt("url+comment_prompt", by_url, publisher, video_url, prompt["caption"], {"is_comment_prompt_used": "true"})
    else:
        report("url_path", "skipped (no public URL this run)")

    token, ig_user_id = publisher.publish_credentials()
    track = None
    try:
        listing = publisher._request("GET", "ig_audio", params={"audio_type": "music", "user_id": ig_user_id, "access_token": token})
        tracks = listing.get("audio") or listing.get("data") or []
        report("trending_audio", f"yes: {len(tracks)} tracks")
        for item in tracks[:5]:
            print(f"   - {item.get('title', '?')} / {item.get('display_artist', '?')} ({int(item.get('duration_in_ms') or 0) // 1000}s)")
        track = tracks[0] if tracks else None
    except Exception as exc:
        report("trending_audio", f"no: {describe(exc)}")
    if track:
        audio = {"audio_configuration": json.dumps({"audio_id": str(track.get("audio_id")), "audio_volume": 15, "video_volume": 100})}
        attempt("direct_upload+audio", resumable, publisher, video, caption, audio)
        if video_url:
            attempt("url+audio", by_url, publisher, video_url, caption, audio)

    if settings.llm_api_key:
        probe_gemini_tts(settings.llm_api_key)
    else:
        report("gemini_tts", "skipped (no LLM_API_KEY)")

    print("\nSummary: " + json.dumps(RESULTS))
    shutil.rmtree(work / "reels", ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
