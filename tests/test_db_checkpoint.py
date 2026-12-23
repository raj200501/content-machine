"""Before the state database file is saved (Actions cache, state branch), its write-ahead log is
folded into it (GROWTH_PLAN.md §13.1 #5)."""

from __future__ import annotations

import shutil
import sqlite3
from pathlib import Path

from typer.testing import CliRunner

from app.config import Settings
from app.db import Database

ROOT = Path(__file__).resolve().parents[1]


def _settings(tmp_path: Path) -> Settings:
    return Settings(database_path=tmp_path / "state.db", output_dir=tmp_path / "output", assets_dir=tmp_path / "assets",
                    turso_database_url="", turso_auth_token="")


def test_committed_writes_left_in_the_log_reach_the_file(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    db = Database(settings.database_path, settings=settings)
    db.init_db()
    # A writer that never closed (a run killed mid-way): its commits sit only in the -wal file.
    writer = sqlite3.connect(settings.database_path)
    writer.execute("PRAGMA wal_autocheckpoint=0")
    writer.execute("INSERT INTO daily_metrics(metric_date, metric_name, metric_value, notes, created_at)"
                   " VALUES ('2026-12-10', 'posts_published', 2, '', 'x')")
    writer.commit()
    wal = Path(f"{settings.database_path}-wal")
    assert wal.stat().st_size > 0
    before = tmp_path / "copy-before.db"
    shutil.copy(settings.database_path, before)  # what the cache would have saved
    with sqlite3.connect(before) as copy:
        assert copy.execute("SELECT COUNT(*) FROM daily_metrics").fetchone()[0] == 0

    result = db.checkpoint()

    assert result["busy"] == 0 and result["wal_bytes"] == 0  # folded in, and the log truncated
    after = tmp_path / "copy-after.db"
    shutil.copy(settings.database_path, after)
    with sqlite3.connect(after) as copy:
        assert copy.execute("SELECT metric_value FROM daily_metrics").fetchall() == [(2.0,)]
    writer.close()


def test_nothing_to_fold_is_fine(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    assert Database(settings.database_path, settings=settings).checkpoint() == {"skipped": "no database file"}
    turso = settings.model_copy(update={"turso_database_url": "libsql://x.turso.io", "turso_auth_token": "t"})
    assert Database(tmp_path / "other.db", settings=turso).checkpoint() == {"skipped": "turso"}


def test_the_cli_command_and_the_workflow_step(tmp_path: Path, monkeypatch) -> None:
    from app import cli

    settings = _settings(tmp_path)
    Database(settings.database_path, settings=settings).init_db()
    monkeypatch.setattr(cli, "get_settings", lambda: settings)
    result = CliRunner().invoke(cli.app, ["checkpoint-db"])
    assert result.exit_code == 0 and "busy" in result.output

    workflow = (ROOT / ".github" / "workflows" / "automation.yml").read_text()
    assert workflow.index("python -m app.cli checkpoint-db") < workflow.index("name: Save state database")
    assert workflow.index("name: Save state database") < workflow.index("name: Back up state daily")
