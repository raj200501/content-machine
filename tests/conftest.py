import pytest


@pytest.fixture(autouse=True)
def _no_network_models(monkeypatch):
    # Keep tests offline: the idea engine only runs with a GitHub token.
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    monkeypatch.delenv("GH_TOKEN", raising=False)


# Voice v2: never call Gemini TTS from tests, even if a developer's .env holds a
# key and the speech aligner model is downloaded. Tests that exercise Gemini pass
# gemini_tts_enabled=True explicitly and replace the network call with a fake.
@pytest.fixture(autouse=True)
def _no_gemini_voice(monkeypatch):
    monkeypatch.setenv("GEMINI_TTS_ENABLED", "false")


def _reels_spec_problems(path) -> list[str]:
    """What in a rendered MP4 breaks Instagram's Reels spec ([] when nothing): audio above 48 kHz,
    B-frames (open GOPs and a start offset), edit lists, or moov after mdat."""

    import json
    import subprocess

    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,sample_rate,has_b_frames", "-of", "json", str(path)],
        capture_output=True, text=True, check=True,
    )
    problems = []
    for stream in json.loads(probe.stdout)["streams"]:
        if stream["codec_type"] == "audio" and int(stream["sample_rate"]) > 48000:
            problems.append(f"audio at {stream['sample_rate']} Hz")
        if stream["codec_type"] == "video" and int(stream.get("has_b_frames") or 0):
            problems.append("B-frames")
    data, offset, top = path.read_bytes(), 0, {}
    while offset + 8 <= len(data):
        size, kind = int.from_bytes(data[offset:offset + 4], "big"), data[offset + 4:offset + 8].decode("latin1")
        size = int.from_bytes(data[offset + 8:offset + 16], "big") if size == 1 else (size or len(data) - offset)
        top.setdefault(kind, (offset, offset + size))
        offset += size
    if "moov" not in top or "mdat" not in top or top["moov"][0] > top["mdat"][0]:
        problems.append("moov is not before mdat")
    elif b"edts" in data[slice(*top["moov"])]:
        problems.append("edit lists")
    return problems


@pytest.fixture
def reels_spec_problems():
    return _reels_spec_problems
