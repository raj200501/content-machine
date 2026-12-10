"""Render short voice samples with Gemini TTS so voices can be compared offline.

Read-only with respect to Instagram: this only calls the Gemini API with
LLM_API_KEY and writes WAV files to ./voice-samples (the inspect workflow uploads
them as a short-lived artifact). Prints model/voice names, durations, latency and
HTTP status codes only: never the key.

Usage: python scripts/voice_samples.py [out_dir]
"""

from __future__ import annotations

import base64
import json
import os
import sys
import time
import wave
from pathlib import Path

import requests

HOST = "https://generativelanguage.googleapis.com/v1beta"
LINES = [
    "Stop scrolling if you're a CS major applying to internships.",
    "This new grad offer pays one hundred eighty five thousand dollars a year. Guess the company.",
    "Wrong answers only: what does SWE actually stand for?",
    "Rejected after the final round? Here's what nobody tells you.",
    "Jane Street pays interns more than most senior engineers make.",
    "Your resume has one line that's costing you interviews.",
    "LeetCode, OA, system design, behavioral. Which one scares you most?",
    "Comment \"resume\" and I'll send you the template.",
    "Okay, this one is actually unfair.",
    "Ninety two percent of applicants never hear back. Here's how to be the eight.",
    "Wait for number one. It's the one recruiters hate.",
    "Send this to the friend who's still on LeetCode at 2 a.m.",
]
STYLES = {
    "creator": (
        "Read this as a fast, upbeat tech creator talking straight to one friend on Instagram: "
        "punchy, confident, a little playful, natural rhythm, never an announcer. "
        "Leave a short beat between lines."
    ),
    "plain": "",
}
DIALOGUE = [
    ("Alex", "Okay, be honest. How many internships did you apply to?"),
    ("Sam", "Like... four hundred?"),
    ("Alex", "And how many replies?"),
    ("Sam", "Two. Both were rejections."),
    ("Alex", "That's not a numbers problem. That's a resume problem. Watch."),
]
PREFERRED_MODELS = [
    "gemini-3.8-flash-tts",
    "gemini-3.8-flash-lite-tts",
    "gemini-3.1-flash-tts-preview",
    "gemini-2.5-flash-preview-tts",
]
PRIMARY_VOICES = ["Puck", "Fenrir", "Laomedeia", "Sadachbia", "Achird", "Zubenelgenubi", "Leda", "Kore", "Charon", "Aoede"]
SECONDARY_VOICES = ["Puck", "Fenrir", "Kore", "Achird"]
GAP_SECONDS = 21  # stay under small free-tier per-minute caps


def list_tts_models(key: str) -> list[str]:
    response = requests.get(f"{HOST}/models", params={"pageSize": 200}, headers={"x-goog-api-key": key}, timeout=30)
    response.raise_for_status()
    names = [str(m.get("name", "")).removeprefix("models/") for m in response.json().get("models", [])]
    available = {n for n in names if "tts" in n}
    ordered = [m for m in PREFERRED_MODELS if m in available]
    return ordered + sorted(available - set(ordered) - {n for n in available if "pro" in n})


def synthesize(key: str, model: str, text: str, speech_config: dict) -> tuple[int, bytes, float]:
    body = {
        "contents": [{"parts": [{"text": text}]}],
        "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": speech_config},
    }
    started = time.monotonic()
    try:
        response = requests.post(f"{HOST}/models/{model}:generateContent", headers={"x-goog-api-key": key}, json=body, timeout=180)
    except requests.RequestException as exc:
        print(f"  request failed: {type(exc).__name__}", flush=True)
        return 0, b"", time.monotonic() - started
    latency = time.monotonic() - started
    if response.status_code >= 400:
        try:
            message = str(response.json().get("error", {}).get("message", ""))[:240]
        except ValueError:
            message = ""
        print(f"  HTTP {response.status_code}: {message}", flush=True)
        return response.status_code, b"", latency
    parts = ((response.json().get("candidates") or [{}])[0].get("content") or {}).get("parts") or []
    audio = next((p.get("inlineData") for p in parts if p.get("inlineData")), None)
    if not audio:
        return response.status_code, b"", latency
    return response.status_code, base64.b64decode(audio.get("data", "")), latency


def write_wav(path: Path, pcm: bytes, rate: int = 24000) -> float:
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(pcm)
    return len(pcm) / 2 / rate


def main() -> int:
    key = os.environ.get("LLM_API_KEY", "").strip()
    if not key:
        print("No LLM_API_KEY; nothing to do.")
        return 0
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "voice-samples")
    out.mkdir(parents=True, exist_ok=True)
    try:
        models = list_tts_models(key)
    except requests.RequestException as exc:
        print(f"Could not list models: {type(exc).__name__}")
        return 1
    print("TTS models:", ", ".join(models) or "none", flush=True)
    if not models:
        return 1

    jobs: list[tuple[str, str, str, str, dict]] = []
    script = "\n".join(LINES)
    primary = models[0]
    if os.environ.get("VOICE_SAMPLES_ROUND") == "2":
        jobs = round_two(models, script)
    else:
        jobs = round_one(models, script, primary)
    return run_jobs(key, jobs, out)


FAST = (
    "Read this as a fast, high-energy tech creator talking straight to one friend on Instagram: "
    "quick pace (about 190 words per minute), punchy, confident, playful, natural rhythm, never an announcer. "
    "Hit the numbers hard. Tiny pauses between lines, no long gaps."
)


def round_two(models: list[str], script: str) -> list[tuple[str, str, str, str, dict]]:
    voices = [v.strip() for v in os.environ.get("VOICE_SAMPLES_VOICES", "Puck,Fenrir,Achird").split(",") if v.strip()]
    jobs: list[tuple[str, str, str, str, dict]] = []
    for model in models[:2]:
        for voice in voices:
            jobs.append((model, voice, "fast", f"{FAST}\n\n{script}", {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}}))
    dialogue = "TTS the following conversation between Alex and Sam:\n" + "\n".join(f"{who}: {line}" for who, line in DIALOGUE)
    for model in models:
        multi = {
            "multiSpeakerVoiceConfig": {
                "speakerVoiceConfigs": [
                    {"speaker": "Alex", "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voices[0]}}},
                    {"speaker": "Sam", "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": "Kore"}}},
                ]
            }
        }
        jobs.append((model, f"{voices[0]}+Kore", "dialogue", dialogue, multi))
    return jobs


def round_one(models: list[str], script: str, primary: str) -> list[tuple[str, str, str, str, dict]]:
    jobs: list[tuple[str, str, str, str, dict]] = []
    for voice in PRIMARY_VOICES:
        jobs.append((primary, voice, "creator", f"{STYLES['creator']}\n\n{script}", {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}}))
    for voice in ("Puck", "Fenrir"):
        jobs.append((primary, voice, "plain", script, {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}}))
    pair = [("Alex", "Puck"), ("Sam", "Kore")]
    dialogue = "Read this as two friends talking fast and naturally, like an Instagram skit:\n" + "\n".join(
        f"{who}: {line}" for who, line in DIALOGUE
    )
    multi = {
        "multiSpeakerVoiceConfig": {
            "speakerVoiceConfigs": [
                {"speaker": who, "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}} for who, voice in pair
            ]
        }
    }
    jobs.append((primary, "Puck+Kore", "dialogue", dialogue, multi))
    for model in models[1:3]:
        for voice in SECONDARY_VOICES:
            jobs.append((model, voice, "creator", f"{STYLES['creator']}\n\n{script}", {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}}))
    return jobs


def run_jobs(key: str, jobs: list[tuple[str, str, str, str, dict]], out: Path) -> int:
    manifest = []
    throttled: dict[str, int] = {}
    for number, (model, voice, style, text, config) in enumerate(jobs):
        if throttled.get(model, 0) >= 2:
            manifest.append({"model": model, "voice": voice, "style": style, "status": "skipped (quota)"})
            continue
        if number:
            time.sleep(GAP_SECONDS)
        status, pcm, latency = synthesize(key, model, text, config)
        if status == 429:
            throttled[model] = throttled.get(model, 0) + 1
            time.sleep(60)
            status, pcm, latency = synthesize(key, model, text, config)
        entry = {"model": model, "voice": voice, "style": style, "status": status, "latency_s": round(latency, 1)}
        if pcm:
            name = f"{model}__{voice}__{style}.wav".replace("+", "_")
            entry["file"] = name
            entry["seconds"] = round(write_wav(out / name, pcm), 2)
            throttled[model] = 0
        elif status == 429:
            throttled[model] = throttled.get(model, 0) + 1
        manifest.append(entry)
        print(json.dumps(entry), flush=True)
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2))
    made = sum(1 for m in manifest if m.get("file"))
    print(f"Made {made} of {len(jobs)} samples.")
    return 0 if made else 1


if __name__ == "__main__":
    raise SystemExit(main())
