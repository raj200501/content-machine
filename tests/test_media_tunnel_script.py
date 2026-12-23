"""The tunnel wrapper retries rate-limited quick tunnels and can fall back to direct upload."""

from __future__ import annotations

import os
import signal
import socket
import subprocess
import time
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
    probe = env_overrides.pop("PROBE", "") or (
        "import os; print('URL=' + os.environ.get('PUBLIC_MEDIA_BASE_URL', ''), 'MODE=' + os.environ.get('INSTAGRAM_UPLOAD_MODE', ''))")
    env.update(env_overrides)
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


def test_an_interrupt_during_the_readiness_check_stops_the_run(tmp_path: Path) -> None:
    # Before, the INT/TERM trap only cleaned up and the script went on to publish with the
    # tunnel it had just killed (or in direct mode).
    if (ROOT / ".env").exists() and "PUBLIC_MEDIA_BASE_URL=" in (ROOT / ".env").read_text():
        pytest.skip("a local .env sets PUBLIC_MEDIA_BASE_URL, so the tunnel is bypassed")
    bin_dir = _fake_bin(tmp_path, 0)
    started = tmp_path / "curl-started"
    (bin_dir / "curl").write_text(f'#!/usr/bin/env bash\ntouch "{started}"\nsleep 20\nexit 6\n')
    env = {k: v for k, v in os.environ.items() if k not in {"PUBLIC_MEDIA_BASE_URL", "INSTAGRAM_UPLOAD_MODE"}}
    env.update(PATH=f"{bin_dir}:{env['PATH']}", MEDIA_PUBLIC_PORT=str(_free_port()), MEDIA_STAGING_DIR=str(tmp_path / "staged"),
               MEDIA_TUNNEL_RETRY_SECONDS="0", MEDIA_TUNNEL_READY_TRIES="3", MEDIA_TUNNEL_REGISTER_WAIT="0",
               MEDIA_TUNNEL_FALLBACK="resumable")
    process = subprocess.Popen(["bash", str(SCRIPT), "python3", "-c", "print('PUBLISHED')"], env=env,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True)
    try:
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline and not started.exists():
            time.sleep(0.05)
        assert started.exists(), "the readiness check never started"
        os.killpg(process.pid, signal.SIGINT)
        out, err = process.communicate(timeout=30)
    finally:
        if process.poll() is None:
            os.killpg(process.pid, signal.SIGKILL)
    assert process.returncode == 130, err
    assert "PUBLISHED" not in out and "directly to Instagram" not in err


@pytest.mark.parametrize("fallback", ["", "resumable"])
@pytest.mark.parametrize("sig", [signal.SIGINT, signal.SIGTERM])
def test_a_signal_to_the_wrapper_alone_keeps_the_commands_own_status(tmp_path: Path, fallback: str, sig) -> None:
    # The command finishes (bash waits for it either way), so its status ends the run: before, the
    # INT/TERM traps then exited 130/143, failing a run that had posted.
    command = f"import os, signal, time; os.kill(os.getppid(), {int(sig)}); time.sleep(0.5); print('POSTED')"
    result = _run(tmp_path, failures=5 if fallback else 0, MEDIA_TUNNEL_FALLBACK=fallback, PROBE=command)
    assert result.returncode == 0, result.stderr
    assert "POSTED" in result.stdout


@pytest.mark.parametrize("sig, status", [(signal.SIGINT, 130), (signal.SIGTERM, 143)])
def test_a_signal_that_ends_the_command_ends_the_run_with_its_status(tmp_path: Path, sig, status: int) -> None:
    command = f"import os, signal, time; os.kill(os.getpid(), {int(sig)}); time.sleep(5); print('POSTED')"
    result = _run(tmp_path, failures=0, PROBE=command)
    assert result.returncode == status, result.stderr
    assert "POSTED" not in result.stdout


def test_a_failing_command_still_fails_the_run(tmp_path: Path) -> None:
    result = _run(tmp_path, failures=0, PROBE="raise SystemExit(3)")
    assert result.returncode == 3, result.stderr
