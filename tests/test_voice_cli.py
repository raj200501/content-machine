from typer.testing import CliRunner

from app.cli import app


def test_fetch_whisper_failure_is_reported_not_raised(monkeypatch) -> None:
    import app.media.align as align

    def offline(settings):
        raise OSError("no network")

    monkeypatch.setattr(align, "fetch_model", offline)
    result = CliRunner().invoke(app, ["fetch-whisper"])
    assert result.exit_code == 1
    assert "Kokoro" in result.output and "no network" not in result.output
