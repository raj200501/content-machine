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
