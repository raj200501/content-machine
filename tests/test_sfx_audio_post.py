import shutil
import subprocess
import wave
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from app.config import Settings
from app.media import audio_post, sfx


def _old_render(events, duration, seed=0):
    """The effects track exactly as it was rendered before semantic sounds existed."""

    rng = np.random.default_rng(seed)
    track = np.zeros(int((duration + 0.5) * sfx.RATE), dtype=np.float32)
    for start, name in events:
        sound = sfx.SOUNDS.get(name)
        if sound is None or start < 0:
            continue
        clip = sound(rng)
        begin = int(start * sfx.RATE)
        end = min(begin + clip.size, track.size)
        if begin < track.size:
            track[begin:end] += clip[: end - begin]
    return track[: int(duration * sfx.RATE)]


def test_todays_events_render_exactly_as_before() -> None:
    events = [(0.0, "whoosh"), (0.05, "pop"), (1.2, "whoosh"), (1.35, "click"), (-1.0, "pop"), (2.5, "pop"), (3.9, "whoosh")]
    assert np.array_equal(sfx.render_events(events, 4.0, seed=17), _old_render(events, 4.0, seed=17))


def test_every_named_sound_exists_and_is_short() -> None:
    assert len(sfx.SOUND_NAMES) == 17
    for name in sfx.SOUND_NAMES:
        track = sfx.render_events([(0.1, name)], 2.0)
        assert np.abs(track).max() > 0.01, name
        if name not in sfx.SOUNDS:
            clip = sfx.semantic_sound(name)
            assert clip.size <= (1.6 if name == "riser" else 1.2) * sfx.RATE, name
            assert np.abs(clip).max() <= sfx.PEAK + 1e-6


def test_unknown_or_broken_events_are_silence() -> None:
    track = sfx.render_events([(0.2, "kazoo"), (float("nan"), "ding"), ("soon", "pop"), (None,), (0.5, None)], 1.0)
    assert track.size == sfx.RATE and not track.any()


def test_render_sfx_track_writes_the_same_wav(tmp_path) -> None:
    path = sfx.render_sfx_track([(0.1, "cash"), (0.4, "whoosh")], 1.5, tmp_path / "sfx.wav", seed=3)
    with wave.open(str(path), "rb") as handle:
        assert handle.getframerate() == sfx.RATE and handle.getnframes() == int(1.5 * sfx.RATE)


def test_voice_chain_needs_its_filters() -> None:
    full = frozenset({"highpass", "acompressor", "equalizer", "deesser", "highshelf"})
    assert audio_post.voice_chain(full).endswith(audio_post.DEESSER)
    assert audio_post.voice_chain(full - {"deesser"}).endswith(audio_post.DEESS_FALLBACK)
    assert audio_post.voice_chain(full - {"acompressor"}) is None
    assert audio_post.voice_chain(frozenset()) is None


def _voice_wav(path: Path, seconds: float = 1.0) -> Path:
    t = np.arange(int(24000 * seconds)) / 24000
    samples = (0.5 * np.sin(2 * np.pi * 300 * t) * (1 + np.sin(2 * np.pi * 3 * t)) / 2).astype(np.float32)
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(24000)
        handle.writeframes((samples * 32767).astype("<i2").tobytes())
    return path


def test_polish_falls_back_to_the_original_voice(tmp_path) -> None:
    original = _voice_wav(tmp_path / "voice.wav")
    broken = Settings(_env_file=None, ffmpeg_binary=str(tmp_path / "no-ffmpeg"))
    assert audio_post.polish_voice(broken, SimpleNamespace(path=original, engine="kokoro:af_heart"), tmp_path) == original
    quiet = SimpleNamespace(path=original, engine="none")
    assert audio_post.polish_voice(Settings(_env_file=None), quiet, tmp_path) == original
    switched_off = Settings(_env_file=None, voice_polish=False)
    assert audio_post.polish_voice(switched_off, SimpleNamespace(path=original, engine="kokoro:af_heart"), tmp_path) == original


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")
def test_polish_keeps_the_voice_length(tmp_path) -> None:
    original = _voice_wav(tmp_path / "voice.wav", 2.0)
    polished = audio_post.polish_voice(Settings(_env_file=None), SimpleNamespace(path=original, engine="kokoro:af_heart"), tmp_path)
    assert polished != original and polished.exists()
    decoded = subprocess.run(["ffmpeg", "-v", "error", "-i", str(polished), "-f", "f32le", "-"], capture_output=True, check=True).stdout
    with wave.open(str(original), "rb") as handle:
        assert len(decoded) // 4 == handle.getnframes()  # no delay or padding: word timings still hold


def test_final_mix_leaves_true_peak_headroom_for_the_aac_encode(tmp_path, monkeypatch) -> None:
    # loudnorm at TP=-1.5 came out at up to -1.4 dBTP after the AAC encode on voiced
    # mixes with effects; aiming at -2.0 came out at -1.8 to -2.1 (spec: <= -1.5 dBTP).
    from app.media import reel_renderer

    graphs = []
    monkeypatch.setattr(reel_renderer, "run_command", lambda command: graphs.append(command[command.index("-filter_complex") + 1]))
    monkeypatch.setattr(audio_post, "polish_voice", lambda settings, voice, work_dir: Path(voice.path))
    voice = SimpleNamespace(path=_voice_wav(tmp_path / "voice.wav"), duration=1.0, engine="kokoro:af_heart")
    for music_bed in (True, False):
        reel_renderer.mix_audio(Settings(_env_file=None, music_bed=music_bed), voice, tmp_path, seed=1)
        reel_renderer.mix_audio(Settings(_env_file=None, music_bed=music_bed, voice_polish=False), voice, tmp_path, seed=1)
    assert [graph.count("loudnorm=I=-14:TP=-2.0:LRA=11") for graph in graphs] == [1, 0, 1, 0]
    assert [graph.count("loudnorm=I=-14:TP=-1.5:LRA=11") for graph in graphs] == [0, 1, 0, 1]  # VOICE_POLISH=false: as before


def test_the_mix_comes_out_at_48_khz_with_contiguous_timestamps(tmp_path, monkeypatch) -> None:
    # loudnorm runs at 192 kHz; without a resample the AAC encode kept 96 kHz (Instagram: 48 at most),
    # and loudnorm's last frame jumped ahead in time unless the samples were renumbered first.
    from app.media import reel_renderer

    commands = []
    monkeypatch.setattr(reel_renderer, "run_command", lambda command: commands.append(command))
    monkeypatch.setattr(audio_post, "polish_voice", lambda settings, voice, work_dir: Path(voice.path))
    voice = SimpleNamespace(path=_voice_wav(tmp_path / "voice.wav"), duration=1.0, engine="kokoro:af_heart")
    for music_bed in (True, False):
        for polish in (True, False):
            reel_renderer.mix_audio(Settings(_env_file=None, music_bed=music_bed, voice_polish=polish), voice, tmp_path, seed=1)
    assert len(commands) == 4
    for command in commands:
        assert command[command.index("-filter_complex") + 1].endswith(",asetpts=N/SR/TB,aresample=48000[out]")
        assert (command[command.index("-ar") + 1], command[command.index("-b:a") + 1]) == ("48000", "128k")
