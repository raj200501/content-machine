"""The tunnel wrapper retries rate-limited quick tunnels and can fall back to direct upload."""

from __future__ import annotations

import os
import socket
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "run_with_public_media_tunnel.sh"


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _fake_bin(tmp_path: Path, failures: int, curl_exit: int = 0) -> Path:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    counter = tmp_path / "calls"
    (bin_dir / "cloudflared").write_text(
        "#!/usr/bin/env bash\n"
        f'n=$(cat "{counter}" 2>/dev/null || echo 0); n=$((n+1)); echo "$n" > "{counter}"\n'
        f'if [ "$n" -le {failures} ]; then echo "quick tunnel provisioning failed with status 429"; exit 1; fi\n'
        'echo "INF |  https://fake-tunnel-abc.trycloudflare.com  |"\n'
        "sleep 30\n"
    )
    (bin_dir / "curl").write_text(f"#!/usr/bin/env bash\nexit {curl_exit}\n")  # 6: could not resolve host
    for tool in bin_dir.iterdir():
        tool.chmod(0o755)
    return bin_dir


def _run(tmp_path: Path, failures: int, curl_exit: int = 0, **env_overrides: str) -> subprocess.CompletedProcess:
    if (ROOT / ".env").exists() and "PUBLIC_MEDIA_BASE_URL=" in (ROOT / ".env").read_text():
        pytest.skip("a local .env sets PUBLIC_MEDIA_BASE_URL, so the tunnel is bypassed")
    bin_dir = _fake_bin(tmp_path, failures, curl_exit)
    env = {k: v for k, v in os.environ.items() if k not in {"PUBLIC_MEDIA_BASE_URL", "INSTAGRAM_UPLOAD_MODE"}}
    env.update(
        PATH=f"{bin_dir}:{env['PATH']}",
        MEDIA_PUBLIC_PORT=str(_free_port()),
        MEDIA_STAGING_DIR=str(tmp_path / "staged"),
        MEDIA_TUNNEL_RETRY_SECONDS="0",
        MEDIA_TUNNEL_READY_TRIES="1",
        MEDIA_TUNNEL_REGISTER_WAIT="0",
    )
    env.update(env_overrides)
    probe = "import os; print('URL=' + os.environ.get('PUBLIC_MEDIA_BASE_URL', ''), 'MODE=' + os.environ.get('INSTAGRAM_UPLOAD_MODE', ''))"
    return subprocess.run(
        ["bash", str(SCRIPT), "python3", "-c", probe],
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )


def test_rate_limited_tunnel_is_retried(tmp_path: Path) -> None:
    result = _run(tmp_path, failures=2)
    assert result.returncode == 0, result.stderr
    assert "URL=https://fake-tunnel-abc.trycloudflare.com MODE=" in result.stdout
    assert "attempt 1 of 3 failed" in result.stderr and "attempt 2 of 3 failed" in result.stderr


def test_no_tunnel_falls_back_to_direct_upload(tmp_path: Path) -> None:
    result = _run(tmp_path, failures=5, MEDIA_TUNNEL_FALLBACK="resumable")
    assert result.returncode == 0, result.stderr
    assert "URL= MODE=resumable" in result.stdout


def test_no_tunnel_without_fallback_still_fails(tmp_path: Path) -> None:
    result = _run(tmp_path, failures=5)
    assert result.returncode == 1
    assert "URL=" not in result.stdout


def test_a_tunnel_that_never_answers_falls_back_to_direct_upload(tmp_path: Path) -> None:
    # The cause of Meta's 2207077: a quick-tunnel hostname not yet in DNS. Reels go direct instead.
    result = _run(tmp_path, failures=0, curl_exit=6, MEDIA_TUNNEL_FALLBACK="resumable")
    assert result.returncode == 0, result.stderr
    assert "URL= MODE=resumable" in result.stdout
    assert "did not answer" in result.stderr and "directly to Instagram" in result.stderr


def test_a_tunnel_that_never_answers_without_fallback_keeps_the_url(tmp_path: Path) -> None:
    result = _run(tmp_path, failures=0, curl_exit=6)
    assert result.returncode == 0, result.stderr
    assert "URL=https://fake-tunnel-abc.trycloudflare.com MODE=" in result.stdout
    assert "continuing anyway" in result.stderr


def test_the_first_lookup_waits_for_cloudflared_to_register(tmp_path: Path) -> None:
    script = SCRIPT.read_text()
    assert "Registered tunnel connection" in script and "MEDIA_TUNNEL_REGISTER_WAIT" in script
