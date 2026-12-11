import base64
import io
import struct
import wave
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import numpy as np
import pytest
import requests

from app.config import Settings
from app.media import tts_gemini

KEY = "test-key-not-real-123"
GOOGLE_URL = "https://generativelanguage.googleapis.com/v1beta/openai"  # the CI default


@pytest.fixture(autouse=True)
def _fresh_quota():
    tts_gemini._EXHAUSTED.clear()
    tts_gemini._PAUSED.clear()
    yield
    tts_gemini._EXHAUSTED.clear()
    tts_gemini._PAUSED.clear()


def _settings(tmp_path, **values) -> Settings:
    base = {
        "llm_api_key": KEY,
        "llm_base_url": GOOGLE_URL,
        "gemini_tts_enabled": True,
        "database_path": tmp_path / "state.db",
        "gemini_tts_models": "model-a,model-b,model-c",
    }
    base.update(values)
    return Settings(_env_file=None, **base)


def _tone(seconds: float = 1.5, rate: int = 24000) -> np.ndarray:
    t = np.arange(int(seconds * rate)) / rate
    return (0.4 * np.sin(2 * np.pi * 220 * t)).astype(np.float32)


def _pcm(samples: np.ndarray) -> bytes:
    return (samples * 32767).astype("<i2").tobytes()


def _wav_with_trailer(samples: np.ndarray, rate: int = 24000) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(_pcm(samples))
    junk = b"x" * 64  # newer models append a provenance chunk after the audio
    return buffer.getvalue() + b"C2PA" + struct.pack("<I", len(junk)) + junk


def _payload(data: bytes, mime: str = "audio/L16;codec=pcm;rate=24000") -> dict:
    return {"candidates": [{"content": {"parts": [{"inlineData": {"mimeType": mime, "data": base64.b64encode(data).decode()}}]}}]}


def test_decode_raw_pcm_and_wav_with_trailer() -> None:
    tone = _tone()
    raw = tts_gemini.decode_audio(_pcm(tone), "audio/L16;codec=pcm;rate=24000")
    assert raw.dtype == np.float32 and raw.size == tone.size
    assert np.allclose(raw, tone, atol=1e-3)
    wav = tts_gemini.decode_audio(_wav_with_trailer(tone), "audio/wav")
    assert wav.size == tone.size  # the trailing chunk is not read as audio
    resampled = tts_gemini.decode_audio(_pcm(_tone(rate=16000)), "audio/L16;rate=16000")
    assert abs(resampled.size - tone.size) <= 2


def test_200_returns_decoded_audio(tmp_path, monkeypatch) -> None:
    calls = []

    def fake_post(model, body, api_key, read_timeout, deadline):
        calls.append((model, body))
        return 200, _payload(_wav_with_trailer(_tone(2.0)), "audio/wav")

    monkeypatch.setattr(tts_gemini, "_post", fake_post)
    speech = tts_gemini.synthesize(["Hello there.", "Second line."], _settings(tmp_path), {"Narrator": "Puck"})
    assert speech.model == "model-a" and speech.voices == ["Puck"] and speech.requests == 1
    assert speech.samples.dtype == np.float32 and abs(speech.seconds - 2.0) < 0.01
    text = calls[0][1]["contents"][0]["parts"][0]["text"]
    style = Settings(_env_file=None).gemini_tts_style
    assert text == f"{style}\n\nHello there.\nSecond line."
    assert speech.prompt_prefix == style
    voice = calls[0][1]["generationConfig"]["speechConfig"]["voiceConfig"]["prebuiltVoiceConfig"]["voiceName"]
    assert voice == "Puck"


def test_429_marks_model_exhausted_until_la_midnight_and_skips_it(tmp_path, monkeypatch) -> None:
    calls = []

    def fake_post(model, body, api_key, read_timeout, deadline):
        calls.append(model)
        if model == "model-a":
            return 429, None
        return 200, _payload(_pcm(_tone()))

    monkeypatch.setattr(tts_gemini, "_post", fake_post)
    settings = _settings(tmp_path)
    speech = tts_gemini.synthesize(["Line."], settings, {"Narrator": "Kore"})
    assert speech.model == "model-b" and calls == ["model-a", "model-b"]  # no retry on 429

    until = tts_gemini.exhausted_until(settings, "model-a")
    local = until.astimezone(ZoneInfo("America/Los_Angeles"))
    assert (local.hour, local.minute) == (0, 0) and until > datetime.now(timezone.utc)
    # Saved in the state DB, so a new process skips it too.
    tts_gemini._EXHAUSTED.clear()
    assert tts_gemini.exhausted_until(settings, "model-a") == until
    calls.clear()
    tts_gemini.synthesize(["Line."], settings, {"Narrator": "Kore"})
    assert calls == ["model-b"]


def test_next_quota_reset_is_next_midnight_pacific() -> None:
    now = datetime(2026, 12, 9, 23, 30, tzinfo=ZoneInfo("America/Los_Angeles"))
    assert tts_gemini.next_quota_reset(now) == datetime(2026, 12, 10, 8, 0, tzinfo=timezone.utc)
    summer = datetime(2026, 7, 1, 6, 0, tzinfo=timezone.utc)  # 23:00 PDT on June 30
    assert tts_gemini.next_quota_reset(summer) == datetime(2026, 7, 1, 7, 0, tzinfo=timezone.utc)


def test_5xx_is_retried_once(tmp_path, monkeypatch) -> None:
    calls = []
    answers = iter([(503, None), (200, _payload(_pcm(_tone())))])

    def fake_post(model, body, api_key, read_timeout, deadline):
        calls.append(model)
        return next(answers)

    monkeypatch.setattr(tts_gemini, "_post", fake_post)
    speech = tts_gemini.synthesize(["Line."], _settings(tmp_path), {"Narrator": "Kore"})
    assert calls == ["model-a", "model-a"] and speech.requests == 2


def test_timeouts_give_up_within_the_request_budget(tmp_path, monkeypatch) -> None:
    calls = []

    def fake_post(model, body, api_key, read_timeout, deadline):
        calls.append(model)
        raise requests.Timeout("read timed out")

    monkeypatch.setattr(tts_gemini, "_post", fake_post)
    with pytest.raises(tts_gemini.GeminiTTSError):
        tts_gemini.synthesize(["Line."], _settings(tmp_path), {"Narrator": "Kore"})
    assert calls == ["model-a", "model-a", "model-b"]  # one retry, then the next model, max 3 requests


def test_after_a_timeout_the_rest_of_the_run_skips_gemini(tmp_path, monkeypatch) -> None:
    calls = []

    def fake_post(model, body, api_key, read_timeout, deadline):
        calls.append(model)
        raise requests.Timeout("read timed out")

    monkeypatch.setattr(tts_gemini, "_post", fake_post)
    settings = _settings(tmp_path)
    with pytest.raises(tts_gemini.GeminiTTSError):
        tts_gemini.synthesize(["Line."], settings, {"Narrator": "Kore"})
    calls.clear()
    with pytest.raises(tts_gemini.GeminiTTSError, match="skipped"):
        tts_gemini.synthesize(["Line."], settings, {"Narrator": "Kore"})
    assert calls == []  # the next reel goes straight to Kokoro


def test_quota_errors_alone_do_not_pause_gemini(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(tts_gemini, "_post", lambda *args: (429, None))
    with pytest.raises(tts_gemini.GeminiTTSError):
        tts_gemini.synthesize(["Line."], _settings(tmp_path), {"Narrator": "Kore"})
    assert tts_gemini._PAUSED == {}


def test_no_request_starts_after_the_deadline(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(tts_gemini, "_post", lambda *args: pytest.fail("no request should be made"))
    with pytest.raises(tts_gemini.GeminiTTSError):
        tts_gemini.synthesize(["Line."], _settings(tmp_path), {"Narrator": "Kore"}, deadline=0.0)


def test_refused_key_stops_immediately(tmp_path, monkeypatch) -> None:
    calls = []

    def fake_post(model, body, api_key, read_timeout, deadline):
        calls.append(model)
        return 403, None

    monkeypatch.setattr(tts_gemini, "_post", fake_post)
    with pytest.raises(tts_gemini.GeminiTTSError) as error:
        tts_gemini.synthesize(["Line."], _settings(tmp_path), {"Narrator": "Kore"})
    assert calls == ["model-a"] and KEY not in str(error.value)


def test_dialogue_request_formats() -> None:
    lines, speakers = ["Hi.", "Hello.", "Bye."], ["Narrator", "Interviewer", "Narrator"]
    voices = {"Narrator": "Puck", "Interviewer": "Kore"}
    body, prefix = tts_gemini.build_request("gemini-3.8-flash-tts", lines, speakers, voices, "style")
    parts = body["contents"][0]["parts"]
    assert [part["speech_metadata"]["speaker"] for part in parts] == speakers
    assert [part["text"] for part in parts] == lines and prefix == ""
    configs = body["generationConfig"]["speechConfig"]["multiSpeakerVoiceConfig"]["speakerVoiceConfigs"]
    assert [(c["speaker"], c["voiceConfig"]["prebuiltVoiceConfig"]["voiceName"]) for c in configs] == [
        ("Narrator", "Puck"), ("Interviewer", "Kore")
    ]
    body, prefix = tts_gemini.build_request("gemini-2.5-flash-preview-tts", lines, speakers, voices, "style")
    text = body["contents"][0]["parts"][0]["text"]
    assert text.startswith("TTS the following conversation between Narrator and Interviewer:")
    assert "\nInterviewer: Hello.\n" in text and prefix.startswith("TTS the following")


def test_a_key_for_another_llm_provider_is_never_sent_to_google(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(tts_gemini, "_post", lambda *args: pytest.fail("the key must not be sent"))
    other = _settings(tmp_path, llm_api_key="sk-or-v1-not-real", llm_base_url="https://openrouter.ai/api/v1")
    assert not tts_gemini.google_key(other)
    with pytest.raises(tts_gemini.GeminiTTSError, match="no Google API key"):
        tts_gemini.synthesize(["Line."], other, {"Narrator": "Kore"})
    # The tip writer's rule: a Google-style key, or any key with a Google base URL.
    assert tts_gemini.google_key(_settings(tmp_path, llm_api_key="AIza-not-real", llm_base_url=""))
    assert tts_gemini.google_key(_settings(tmp_path, llm_api_key="AQ.not-real", llm_base_url=""))
    assert tts_gemini.google_key(_settings(tmp_path))
    assert not tts_gemini.google_key(_settings(tmp_path, llm_api_key=""))


def test_key_travels_in_a_header_never_in_the_url(monkeypatch) -> None:
    seen = {}

    class Response:
        status_code = 429

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    def fake_post(url, data=None, headers=None, timeout=None, stream=None):
        seen.update(url=url, headers=headers, timeout=timeout)
        return Response()

    monkeypatch.setattr(requests, "post", fake_post)
    status, payload = tts_gemini._post("model-a", {"contents": []}, KEY, 90.0, 10**9)
    assert status == 429 and payload is None
    assert KEY not in seen["url"] and seen["headers"]["x-goog-api-key"] == KEY
    assert seen["timeout"] == (tts_gemini.CONNECT_TIMEOUT, 90.0)
