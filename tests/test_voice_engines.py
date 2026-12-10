import base64
import io
import json
import logging
import random
import time
import wave
from pathlib import Path

import numpy as np
import pytest

from app.config import Settings
from app.media import align, tts_gemini, voice
from app.media.spoken import spoken_text

KEY = "test-key-not-real-456"
GOOGLE_URL = "https://generativelanguage.googleapis.com/v1beta/openai"  # the CI default
RATE = 24000
LINES = [
    "Stop scrolling if you're a CS major.",
    "This offer pays $185K a year.",
    "LeetCode, OA, system design.",
    "Send this to a friend.",
]


@pytest.fixture(autouse=True)
def _fresh_quota():
    tts_gemini._EXHAUSTED.clear()
    tts_gemini._PAUSED.clear()
    yield
    tts_gemini._EXHAUSTED.clear()
    tts_gemini._PAUSED.clear()


class FakeKokoro:
    tokenizer = None

    def __init__(self) -> None:
        self.calls: list[tuple[str, str, float]] = []

    def get_voices(self) -> list[str]:
        return ["af_heart", "am_puck", "af_kore", "af_bella"]

    def create(self, text, voice, speed, lang):
        self.calls.append((text, voice, speed))
        t = np.arange(int(RATE * (0.3 + 0.18 * len(text.split())))) / RATE
        return (0.3 * np.sin(2 * np.pi * 180 * t)).astype(np.float32), RATE


@pytest.fixture
def kokoro(monkeypatch) -> FakeKokoro:
    fake = FakeKokoro()
    monkeypatch.setattr(voice, "kokoro_available", lambda settings: True)
    monkeypatch.setattr(voice, "_load_kokoro", lambda model, voices: fake)
    return fake


def _settings(tmp_path: Path, **values) -> Settings:
    base = {
        "llm_api_key": KEY,
        "llm_base_url": GOOGLE_URL,
        "gemini_tts_enabled": True,
        "tts_engine": "auto",
        "database_path": tmp_path / "state.db",
        "whisper_model_dir": tmp_path / "whisper",
    }
    base.update(values)
    return Settings(_env_file=None, **base)


def _take(lines: list[str], prefix: str = "") -> tuple[bytes, list[tuple[str, float, float]]]:
    """A stand-in Gemini take: a tone burst per spoken word, as a WAV with a trailing chunk."""

    pieces, words, cursor = [np.zeros(int(0.3 * RATE), dtype=np.float32)], [], 0.3

    def say(word: str) -> None:
        nonlocal cursor
        t = np.arange(int(0.22 * RATE)) / RATE
        pieces.append((0.4 * np.sin(2 * np.pi * 180 * t)).astype(np.float32))
        pieces.append(np.zeros(int(0.05 * RATE), dtype=np.float32))
        words.append((f" {word}", cursor, cursor + 0.22))
        cursor += 0.27

    def pause(seconds: float) -> None:
        nonlocal cursor
        pieces.append(np.zeros(int(seconds * RATE), dtype=np.float32))
        cursor += seconds

    for word in prefix.split():
        say(word)
    if prefix:
        pause(0.6)
    for line in lines:
        for word in spoken_text(line, "gemini").split():
            say(word)
        pause(0.5)
    audio = np.concatenate(pieces)
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(RATE)
        handle.writeframes((audio * 32767).astype("<i2").tobytes())
    return buffer.getvalue() + b"C2PA" + (8).to_bytes(4, "little") + b"x" * 8, words


def _payload(data: bytes) -> dict:
    return {"candidates": [{"content": {"parts": [{"inlineData": {"mimeType": "audio/wav", "data": base64.b64encode(data).decode()}}]}}]}


@pytest.fixture
def gemini(monkeypatch):
    """Fake Gemini (returns a real WAV take) and a fake recognizer that hears every word."""

    state = {"bodies": [], "models": [], "deadlines": [], "lines": LINES, "heard": None, "fail": None}

    def fake_post(model, body, api_key, read_timeout, deadline):
        state["models"].append(model)
        state["bodies"].append(body)
        state["deadlines"].append(deadline)
        if state["fail"] == "http":
            return 500, None
        if state["fail"] == "network":
            raise __import__("requests").ConnectionError(f"https://example.invalid/?key={KEY}")
        texts = state["lines"]
        prefix = body["contents"][0]["parts"][0]["text"].split("\n\n")[0] if "speechConfig" in body["generationConfig"] and "voiceConfig" in body["generationConfig"]["speechConfig"] else ""
        data, heard = _take(texts, prefix)
        state["heard"] = heard
        return 200, _payload(data)

    def fake_transcribe(samples, rate, settings, deadline=None):
        state["align_deadline"] = deadline
        if state["fail"] == "recognizer":
            raise RuntimeError("model crashed")
        if state["fail"] == "timeout":
            raise align.AlignmentError("speech recognition ran out of time")
        heard = list(state["heard"])
        if state["fail"] == "missing_line":
            heard = [word for word in heard if word[0].strip() not in {"Send", "this", "to", "a", "friend."}]
        return heard

    monkeypatch.setattr(tts_gemini, "_post", fake_post)
    monkeypatch.setattr(align, "transcribe", fake_transcribe)
    monkeypatch.setattr(align, "aligner_available", lambda settings: True)
    return state


def test_gemini_take_becomes_a_timed_voiceover(tmp_path, gemini, kokoro) -> None:
    started = time.monotonic()
    result = voice.synthesize_timed_lines(LINES, tmp_path, "voiceover", _settings(tmp_path))
    assert result.engine == "gemini:gemini-3.8-flash-tts:Laomedeia"
    assert kokoro.calls == [] and len(gemini["bodies"]) == 1
    # Bounded: requests must finish 30 s before the 150 s budget, alignment inside it.
    assert gemini["deadlines"][0] <= started + voice.GEMINI_BUDGET_SECONDS - voice.ALIGN_RESERVE_SECONDS + 1
    assert gemini["align_deadline"] <= started + voice.GEMINI_BUDGET_SECONDS + 1
    assert [line.text for line in result.lines] == LINES
    assert result.lines[0].start == 0.0
    for previous, line in zip(result.lines, result.lines[1:]):
        assert line.start == pytest.approx(previous.end)
    for line in result.lines:
        assert len(line.words) == len(line.text.split())
        assert line.start <= line.words[0].start <= line.words[-1].end <= line.speech_end + 0.01 <= line.end + 0.01
        assert all(a.start <= b.start for a, b in zip(line.words, line.words[1:]))
    assert result.lines[-1].end == pytest.approx(result.duration, abs=0.01)
    with wave.open(str(result.path), "rb") as handle:
        assert handle.getframerate() == RATE and handle.getnframes() / RATE == pytest.approx(result.duration, abs=0.01)
    # The spoken style note at the start of the take is not in the voiceover.
    take_seconds = result.stats["take_seconds"]
    assert result.duration < take_seconds - 5
    assert result.stats["matched"] == 1.0 and result.stats["lines"] == len(LINES)
    assert all(isinstance(value, (int, float, str)) for value in result.stats.values())


@pytest.mark.parametrize("failure", ["http", "network", "recognizer", "timeout", "missing_line"])
def test_any_gemini_failure_falls_back_to_kokoro(tmp_path, gemini, kokoro, caplog, failure) -> None:
    gemini["fail"] = failure
    caplog.set_level(logging.DEBUG)
    result = voice.synthesize_timed_lines(LINES, tmp_path, "voiceover", _settings(tmp_path))
    assert result.engine == "kokoro:af_heart" and len(kokoro.calls) == len(LINES)
    assert len(gemini["bodies"]) <= tts_gemini.MAX_REQUESTS
    assert any("using Kokoro" in record.getMessage() for record in caplog.records)
    _assert_clean_logs(caplog)


def _assert_clean_logs(caplog) -> None:
    secrets = [KEY] + LINES + [spoken_text(line) for line in LINES]
    for record in caplog.records:
        message = record.getMessage()
        assert not any(secret in message for secret in secrets), message


def test_success_logs_carry_no_key_or_script(tmp_path, gemini, kokoro, caplog) -> None:
    caplog.set_level(logging.DEBUG)
    voice.synthesize_timed_lines(LINES, tmp_path, "voiceover", _settings(tmp_path))
    assert any("Gemini voice:" in record.getMessage() for record in caplog.records)
    _assert_clean_logs(caplog)


def test_kokoro_engine_never_calls_gemini_and_is_unchanged(tmp_path, gemini, kokoro) -> None:
    settings = _settings(tmp_path, tts_engine="kokoro", kokoro_speed=1.08)
    result = voice.synthesize_timed_lines(LINES, tmp_path, "voiceover", settings)
    assert gemini["bodies"] == [] and result.engine == "kokoro:af_heart"
    assert [(voice_id, speed) for _text, voice_id, speed in kokoro.calls] == [("af_heart", 1.08)] * len(LINES)
    assert kokoro.calls[1][0] == "This offer pays a hundred eighty-five K a year."
    gaps = [line.end - line.speech_end for line in result.lines]
    assert gaps == pytest.approx([settings.voice_pause_after_hook, 0.2, 0.2, 0.55])


def test_auto_uses_kokoro_without_a_key_or_when_disabled(tmp_path, gemini, kokoro) -> None:
    for settings in (_settings(tmp_path, llm_api_key=""), _settings(tmp_path, gemini_tts_enabled=False)):
        result = voice.synthesize_timed_lines(LINES, tmp_path, "voiceover", settings)
        assert result.engine == "kokoro:af_heart"
    assert gemini["bodies"] == []


def test_auto_without_the_aligner_uses_kokoro(tmp_path, gemini, kokoro, monkeypatch) -> None:
    monkeypatch.setattr(align, "aligner_available", lambda settings: False)
    result = voice.synthesize_timed_lines(LINES, tmp_path, "voiceover", _settings(tmp_path))
    assert result.engine == "kokoro:af_heart" and gemini["bodies"] == []


def test_forced_gemini_without_the_aligner_spends_no_request(tmp_path, gemini, kokoro, monkeypatch) -> None:
    # TTS_ENGINE=gemini skips the readiness check, but an untimeable take would
    # still burn one of the few daily requests.
    monkeypatch.setattr(align, "aligner_available", lambda settings: False)
    result = voice.synthesize_timed_lines(LINES, tmp_path, "voiceover", _settings(tmp_path, tts_engine="gemini"))
    assert result.engine == "kokoro:af_heart" and gemini["bodies"] == []


@pytest.mark.parametrize("engine", ["auto", "gemini"])
def test_a_key_for_another_llm_provider_never_reaches_google(tmp_path, gemini, kokoro, engine) -> None:
    settings = _settings(tmp_path, tts_engine=engine, llm_api_key="sk-or-v1-not-real", llm_base_url="https://openrouter.ai/api/v1")
    assert not voice.gemini_ready(settings)
    result = voice.synthesize_timed_lines(LINES, tmp_path, "voiceover", settings)
    assert result.engine == "kokoro:af_heart" and gemini["bodies"] == []


def test_voice_arm_picks_engine_and_voice(tmp_path, gemini, kokoro) -> None:
    result = voice.synthesize_timed_lines(LINES, tmp_path, "voiceover", _settings(tmp_path), voice="kokoro:af_heart")
    assert result.engine == "kokoro:af_heart" and gemini["bodies"] == []
    result = voice.synthesize_timed_lines(LINES, tmp_path, "voiceover", _settings(tmp_path), voice="gemini:Puck")
    assert result.engine == "gemini:gemini-3.8-flash-tts:Puck"
    config = gemini["bodies"][-1]["generationConfig"]["speechConfig"]["voiceConfig"]["prebuiltVoiceConfig"]
    assert config["voiceName"] == "Puck"
    assert voice.voice_arm(result.engine) == "gemini:Puck"
    assert voice.voice_arm("kokoro:af_heart+am_puck") == "kokoro:af_heart"
    assert voice.voice_arm("none") == "none"
    assert voice.parse_voice_arm("am_puck") == ("kokoro", "am_puck")
    assert voice.parse_voice_arm("Leda") == ("gemini", "Leda")


@pytest.mark.parametrize("recorded", ["piper", "espeak", "silent", "none"])
def test_a_recorded_fallback_engine_is_no_voice_choice_on_a_re_render(tmp_path, gemini, kokoro, recorded) -> None:
    # A script whose voice fell back to an old engine is filed under that engine; a later
    # re-render must not send it to Gemini as a voice name.
    assert voice.parse_voice_arm(recorded) == ("", "")
    result = voice.synthesize_timed_lines(LINES, tmp_path, "voiceover", _settings(tmp_path), voice=recorded)
    config = gemini["bodies"][-1]["generationConfig"]["speechConfig"]["voiceConfig"]["prebuiltVoiceConfig"]
    assert config["voiceName"] == "Laomedeia" and voice.voice_arm(result.engine) == "gemini:Laomedeia"


def test_kokoro_speed_and_pause_follow_scene_roles(tmp_path, kokoro) -> None:
    scenes = [{"role": "hook"}, {"role": "reveal", "speed": 1.3, "pause_after": 0.5}, {"role": "pre_reveal"}, {}]
    settings = _settings(tmp_path, tts_engine="kokoro", kokoro_speed=1.08)
    result = voice.synthesize_timed_lines(LINES, tmp_path, "voiceover", settings, scenes=scenes)
    speeds = [speed for _text, _voice, speed in kokoro.calls]
    assert speeds == pytest.approx([1.10 * 1.08, 1.25, 1.08, 1.08])
    gaps = [line.end - line.speech_end for line in result.lines]
    assert gaps == pytest.approx([settings.voice_pause_after_hook, 0.5, 0.2, 0.55])


def test_voice_free_reel_has_reading_time_and_silence(tmp_path, gemini, kokoro) -> None:
    lines = ["Hi.", "one two three four five six seven eight nine ten"]
    result = voice.synthesize_timed_lines(lines, tmp_path, "voiceover", _settings(tmp_path), voice_mode="none")
    assert result.engine == "none" and gemini["bodies"] == [] and kokoro.calls == []
    assert [line.end - line.start for line in result.lines] == pytest.approx([1.3, 0.35 + 10 / 3.2])
    for line in result.lines:
        assert line.speech_end == line.end and len(line.words) == len(line.text.split())
        assert line.start < line.words[0].start and line.words[-1].end <= line.end
    with wave.open(str(result.path), "rb") as handle:
        frames = np.frombuffer(handle.readframes(handle.getnframes()), dtype="<i2")
    assert frames.size / RATE == pytest.approx(result.duration, abs=0.01) and not frames.any()


def test_dialogue_uses_one_multi_speaker_request(tmp_path, gemini, kokoro) -> None:
    scenes = [{"speaker": "narrator"}, {"speaker": "interviewer"}, {"speaker": "narrator"}, {"speaker": "interviewer"}]
    result = voice.synthesize_timed_lines(LINES, tmp_path, "voiceover", _settings(tmp_path), scenes=scenes)
    body = gemini["bodies"][0]
    assert len(gemini["bodies"]) == 1
    parts = body["contents"][0]["parts"]
    assert [part["speech_metadata"]["speaker"] for part in parts] == ["Narrator", "Interviewer", "Narrator", "Interviewer"]
    configs = body["generationConfig"]["speechConfig"]["multiSpeakerVoiceConfig"]["speakerVoiceConfigs"]
    assert {c["speaker"]: c["voiceConfig"]["prebuiltVoiceConfig"]["voiceName"] for c in configs} == {"Narrator": "Laomedeia", "Interviewer": "Kore"}
    assert result.engine == "gemini:gemini-3.8-flash-tts:Laomedeia+Kore"


def test_dialogue_on_older_models_uses_speaker_labels(tmp_path, gemini, kokoro) -> None:
    scenes = [{"speaker": "candidate"}, {"speaker": "narrator"}, {}, {"speaker": "candidate"}]
    settings = _settings(tmp_path, gemini_tts_models="gemini-2.5-flash-preview-tts")
    voice.synthesize_timed_lines(LINES, tmp_path, "voiceover", settings, scenes=scenes, voices={"candidate": "Charon"})
    text = gemini["bodies"][0]["contents"][0]["parts"][0]["text"]
    assert text.splitlines()[0] == "TTS the following conversation between Candidate and Narrator:"
    assert text.splitlines()[1].startswith("Candidate: Stop scrolling")
    configs = gemini["bodies"][0]["generationConfig"]["speechConfig"]["multiSpeakerVoiceConfig"]["speakerVoiceConfigs"]
    assert [c["voiceConfig"]["prebuiltVoiceConfig"]["voiceName"] for c in configs] == ["Charon", "Laomedeia"]


def test_more_than_two_speakers_fold_onto_the_narrator(tmp_path, gemini, kokoro) -> None:
    scenes = [{"speaker": "narrator"}, {"speaker": "interviewer"}, {"speaker": "candidate"}, {"speaker": "mascot"}]
    voice.synthesize_timed_lines(LINES, tmp_path, "voiceover", _settings(tmp_path), scenes=scenes)
    parts = gemini["bodies"][0]["contents"][0]["parts"]
    assert [part["speech_metadata"]["speaker"] for part in parts] == ["Narrator", "Interviewer", "Narrator", "Narrator"]
    assert voice._speakers(3, [{"speaker": "interviewer"}, {"speaker": "candidate"}, {"speaker": "recruiter"}]) == [
        "interviewer", "candidate", "interviewer"
    ]


def test_dialogue_never_sends_more_than_two_requests(tmp_path, gemini, kokoro) -> None:
    gemini["fail"] = "http"
    scenes = [{"speaker": "narrator"}, {"speaker": "friend"}, {}, {}]
    result = voice.synthesize_timed_lines(LINES, tmp_path, "voiceover", _settings(tmp_path), scenes=scenes)
    assert len(gemini["bodies"]) <= 2 and result.engine == "kokoro:af_heart+am_puck"


def test_kokoro_dialogue_uses_two_distinct_voices(tmp_path, kokoro) -> None:
    scenes = [{"speaker": "narrator"}, {"speaker": "interviewer"}, {"speaker": "narrator"}, {"speaker": "mascot"}]
    result = voice.synthesize_timed_lines(LINES, tmp_path, "voiceover", _settings(tmp_path, tts_engine="kokoro"), scenes=scenes)
    assert [voice_id for _text, voice_id, _speed in kokoro.calls] == ["af_heart", "am_puck", "af_heart", "af_heart"]
    assert result.engine == "kokoro:af_heart+am_puck"


@pytest.mark.parametrize(
    ("first", "arm", "voices"),
    [
        ("candidate", "gemini:Laomedeia", {"Narrator": "Laomedeia", "Candidate": "Puck"}),
        ("interviewer", "gemini:Puck", {"Narrator": "Puck", "Interviewer": "Kore"}),
        # The candidate's default voice is the arm's voice: the narrator keeps it.
        ("candidate", "gemini:Puck", {"Narrator": "Puck", "Candidate": "Kore"}),
    ],
)
def test_dialogue_credits_the_narrators_voice_when_another_speaker_starts(tmp_path, gemini, kokoro, first, arm, voices) -> None:
    scenes = [{"speaker": first}, {"speaker": "narrator"}, {"speaker": first}, {"speaker": "narrator"}]
    result = voice.synthesize_timed_lines(LINES, tmp_path, "voiceover", _settings(tmp_path), scenes=scenes, voice=arm)
    configs = gemini["bodies"][0]["generationConfig"]["speechConfig"]["multiSpeakerVoiceConfig"]["speakerVoiceConfigs"]
    assert {c["speaker"]: c["voiceConfig"]["prebuiltVoiceConfig"]["voiceName"] for c in configs} == voices
    assert voice.voice_arm(result.engine) == arm
    assert result.engine == f"gemini:gemini-3.8-flash-tts:{voices['Narrator']}+{voices[first.title()]}"


def test_kokoro_dialogue_credits_the_narrators_voice_when_another_speaker_starts(tmp_path, kokoro) -> None:
    scenes = [{"speaker": "interviewer"}, {"speaker": "narrator"}, {"speaker": "interviewer"}, {"speaker": "narrator"}]
    settings = _settings(tmp_path, tts_engine="kokoro")
    result = voice.synthesize_timed_lines(LINES, tmp_path, "voiceover", settings, scenes=scenes, voice="kokoro:af_heart")
    assert [voice_id for _text, voice_id, _speed in kokoro.calls] == ["am_puck", "af_heart", "am_puck", "af_heart"]
    assert result.engine == "kokoro:af_heart+am_puck" and voice.voice_arm(result.engine) == "kokoro:af_heart"
    # A host leads like a narrator, and a third speaker folds onto it.
    assert voice._speakers(3, [{"speaker": "interviewer"}, {"speaker": "candidate"}, {"speaker": "host"}]) == [
        "interviewer", "host", "host"
    ]


def test_voice_experiment_dimension() -> None:
    from app.planning.experiments import DIMENSIONS, choose_variant

    assert DIMENSIONS["voice"] == ["gemini:Laomedeia", "gemini:Puck", "kokoro:af_heart"]
    picks = {choose_variant(None, random.Random(seed))["voice"] for seed in range(40)}
    assert picks == set(DIMENSIONS["voice"])


def test_studio_records_the_voice_that_ran(tmp_path) -> None:
    from app.media.studio import render_studio
    from app.writing import formats

    settings = Settings(_env_file=None, output_dir=tmp_path, assets_dir=tmp_path / "assets", tts_engine="silent",
                        capture_postings=False, render_fps=4, music_bed=False, sound_effects=False)
    script = formats.chat(0, random.Random(0))
    meta = {"format": "chat", "scenes": script.scenes[:2], "variant": {"voice": "gemini:Puck", "caption_size": 66}}
    row = {"id": 1, "full_script": "\n".join(script.lines[:2]), "metadata_json": json.dumps(meta)}
    artifact = render_studio(settings, row, tmp_path / "out")
    assert artifact.metadata["tts_engine"] == "silent" and artifact.metadata["voice_mode"] == "tts"
    assert artifact.metadata["variant"] == {"voice": "silent", "caption_size": 66}

    meta["voice_mode"] = "none"
    row = {"id": 2, "full_script": "\n".join(script.lines[:2]), "metadata_json": json.dumps(meta)}
    artifact = render_studio(settings, row, tmp_path / "out2")
    assert artifact.video_path.exists() and artifact.metadata["voice_mode"] == "none"
    assert artifact.metadata["tts_engine"] == "none" and artifact.metadata["variant"]["voice"] == "none"


def test_render_batch_files_the_script_under_the_voice_that_ran(tmp_path, monkeypatch) -> None:
    # The experiments score the script's stored variant: a Kokoro fallback must
    # not stay credited to the Gemini arm the script was planned with.
    from datetime import datetime

    from app.db import Database
    from app.models import RenderArtifact
    from app.utils import json_loads
    from app.workflows.render_batch import run_render_batch

    settings = Settings(_env_file=None, dry_run=True, output_dir=tmp_path / "output", assets_dir=tmp_path / "assets",
                        database_path=tmp_path / "db.sqlite", turso_database_url="", turso_auth_token="")
    settings.ensure_directories()
    db = Database(settings.database_path, settings=settings)
    db.init_db()
    day = datetime.now(settings.tzinfo).date()
    scheduled = datetime.combine(day, datetime.min.time()).replace(hour=12, tzinfo=settings.tzinfo).isoformat()
    topic = db.insert_content_topic({
        "day": day.isoformat(), "slot_index": 0, "scheduled_at": scheduled, "category": "interview_tips",
        "hook_style": "", "title": "t", "angle": "", "company": "", "source_item_ids": [], "freshness_score": 1,
    })
    script_id = db.insert_script({
        "topic_id": topic, "script_date": day.isoformat(), "scheduled_at": scheduled, "hook": "h", "beats": [],
        "cta": "c", "full_script": "\n".join(LINES), "caption": "caption", "hashtags": "", "source_notes": "",
        "compliance_notes": "", "fact_status": "passed", "evidence": [],
        "metadata": {"format": "chat", "variant": {"voice": "gemini:Puck", "caption_size": 66}},
    })

    def fake_render(local_settings, script_row, output_root):
        # Another step (e.g. the music plan) updates the stored variant during the render.
        meta = json_loads(script_row["metadata_json"])
        meta["variant"]["music_source"] = "bed"
        with db.connect() as conn:
            conn.execute("UPDATE scripts SET metadata_json = ? WHERE id = ?", (json.dumps(meta), script_row["id"]))
        output_root.mkdir(parents=True, exist_ok=True)
        paths = [output_root / f"r.{ext}" for ext in ("mp4", "wav", "srt")]
        for path in paths:
            path.write_bytes(b"x")
        variant = {"voice": "kokoro:af_heart", "caption_size": 66}
        return RenderArtifact(script_id=script_row["id"], provider="studio", video_path=paths[0], audio_path=paths[1],
                              subtitle_path=paths[2], duration_seconds=18.0,
                              metadata={"tts_engine": "kokoro:af_heart", "variant": variant}, fallback_used=False)

    monkeypatch.setattr("app.workflows.render_batch.render_with_fallback", fake_render)
    assert run_render_batch(db, settings, count=1, run_date=day)["renders_succeeded"] == 1
    variant = json_loads(db.script_by_id(script_id)["metadata_json"])["variant"]
    assert variant == {"voice": "kokoro:af_heart", "caption_size": 66, "music_source": "bed"}


def test_record_voice_arm_leaves_other_scripts_alone(tmp_path) -> None:
    class Broken:
        def script_by_id(self, script_id):
            raise RuntimeError("database is locked")

    voice.record_voice_arm(Broken(), 1, {"voice": "kokoro:af_heart"})  # never raises
    voice.record_voice_arm(Broken(), 1, {"caption_size": 66})  # no voice arm: nothing to do
    voice.record_voice_arm(Broken(), 1, None)


def test_studio_renders_a_two_speaker_dialogue_through_the_merged_renderer(tmp_path, kokoro) -> None:
    # Voice v2 + Visual v2 together: speakers in the scenes reach the voice, each line gets
    # its speaker's voice, and the render credits the arm with the narrator's voice.
    from app.media.studio import render_studio
    from app.writing import formats

    settings = Settings(_env_file=None, output_dir=tmp_path, assets_dir=tmp_path / "assets", tts_engine="kokoro",
                        capture_postings=False, render_fps=4, music_bed=False, sound_effects=False,
                        database_path=tmp_path / "state.db")
    script = formats.chat(0, random.Random(0))
    lines = list(script.lines[:4])
    scenes = [dict(scene, speaker=speaker) for scene, speaker in
              zip(script.scenes[:4], ["interviewer", "narrator", "interviewer", "narrator"])]
    meta = {"format": "chat", "scenes": scenes, "variant": {"voice": "kokoro:af_heart", "caption_size": 66}}
    row = {"id": 7, "full_script": "\n".join(lines), "metadata_json": json.dumps(meta)}
    artifact = render_studio(settings, row, tmp_path / "dialogue")
    assert artifact.video_path.exists() and artifact.duration_seconds > 0
    assert [voice_id for _text, voice_id, _speed in kokoro.calls] == ["am_puck", "af_heart", "am_puck", "af_heart"]
    assert artifact.metadata["tts_engine"] == "kokoro:af_heart+am_puck"
    assert artifact.metadata["voice_mode"] == "tts"
    assert artifact.metadata["variant"] == {"voice": "kokoro:af_heart", "caption_size": 66}
