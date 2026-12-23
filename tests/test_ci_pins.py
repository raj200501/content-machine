"""CI is pinned (runner image, cloudflared release) and a failed pinned download never stops a post."""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = sorted((ROOT / ".github" / "workflows").glob("*.yml"))
INSTALLER = ROOT / "scripts" / "install_cloudflared.sh"
TUNNEL = ROOT / "scripts" / "run_with_public_media_tunnel.sh"


def test_every_workflow_runs_on_the_pinned_image() -> None:
    assert WORKFLOWS
    for workflow in WORKFLOWS:
        text = workflow.read_text()
        assert "ubuntu-latest" not in text, workflow.name
        assert re.findall(r"runs-on: (\S+)", text) == ["ubuntu-26.04"] * text.count("runs-on:"), workflow.name


def test_cloudflared_comes_from_a_fixed_release_with_a_checksum() -> None:
    for name in ("automation.yml", "inspect.yml"):
        text = (ROOT / ".github" / "workflows" / name).read_text()
        assert "releases/latest" not in text and "./scripts/install_cloudflared.sh" in text
    script = INSTALLER.read_text()
    assert re.search(r'VERSION="\$\{CLOUDFLARED_VERSION:-2026\.12\.2\}"', script)
    assert re.search(r'SHA256="\$\{CLOUDFLARED_SHA256:-[0-9a-f]{64}\}"', script)
    assert "sha256sum -c" in script and "releases/latest" not in script
    assert os.access(INSTALLER, os.X_OK)


def test_every_pip_install_uses_the_constraints_and_falls_back_without_them() -> None:
    installs = 0
    for workflow in WORKFLOWS:
        for line in workflow.read_text().splitlines():
            if "pip install" not in line:
                continue
            installs += 1
            pinned, fallback = line.split("||", 1)
            assert "-c constraints.txt" in pinned, (workflow.name, line)
            assert "pip install" in fallback and "constraints.txt" not in fallback.replace("constraints.txt did", ""), line
    assert installs >= 12
    pins = [line for line in (ROOT / "constraints.txt").read_text().splitlines() if line and not line.startswith("#")]
    assert len(pins) > 50 and all(re.fullmatch(r"[A-Za-z0-9_.-]+==[A-Za-z0-9_.+!-]+", pin) for pin in pins)
    names = [pin.split("==")[0].lower().replace("_", "-") for pin in pins]
    assert len(names) == len(set(names)) and {"pip", "requests", "pytest"} <= set(names)


@pytest.mark.parametrize(("pinned_ok", "plain_ok"), [(True, True), (False, True), (False, False)])
def test_a_constraints_file_that_stops_resolving_cannot_stop_the_install(tmp_path: Path, pinned_ok, plain_ok) -> None:
    text = (ROOT / ".github" / "workflows" / "automation.yml").read_text()
    line = next(line.strip() for line in text.splitlines() if "pip install -r requirements.txt -c constraints.txt" in line)
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    log = tmp_path / "pip.log"
    (bin_dir / "pip").write_text(
        f'#!/usr/bin/env bash\necho "$*" >> "{log}"\n'
        f'case " $* " in *" -c "*) exit {0 if pinned_ok else 1};; *) exit {0 if plain_ok else 1};; esac\n'
    )
    (bin_dir / "pip").chmod(0o755)
    env = {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}"}
    # The shell GitHub Actions runs "run:" steps with.
    result = subprocess.run(["bash", "--noprofile", "--norc", "-eo", "pipefail", "-c", line], env=env,
                            capture_output=True, text=True, cwd=tmp_path, timeout=30)
    calls = log.read_text().splitlines()
    assert "-c constraints.txt" in calls[0]
    if pinned_ok:
        assert result.returncode == 0 and len(calls) == 1 and "::warning::" not in result.stdout
    else:
        assert len(calls) == 2 and "constraints.txt" not in calls[1]
        assert "::warning::constraints.txt did not resolve" in result.stdout
        assert (result.returncode == 0) is plain_ok  # a real install failure still fails the step


def _fake_tools(tmp_path: Path, payload: bytes, download_ok: bool = True) -> tuple[Path, Path]:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (tmp_path / "payload").write_bytes(payload)
    sudo_log = tmp_path / "sudo.log"
    curl = (
        "#!/usr/bin/env bash\n"
        'out=""; while [ "$#" -gt 0 ]; do if [ "$1" = "-o" ]; then out="$2"; shift; fi; shift; done\n'
        + (f'cp "{tmp_path / "payload"}" "$out"\n' if download_ok else "exit 22\n")
    )
    (bin_dir / "curl").write_text(curl)
    (bin_dir / "sudo").write_text(f'#!/usr/bin/env bash\necho "$@" >> "{sudo_log}"\n')
    for tool in bin_dir.iterdir():
        tool.chmod(0o755)
    return bin_dir, sudo_log


def _install(tmp_path: Path, payload: bytes, download_ok: bool = True, **env) -> tuple[subprocess.CompletedProcess, Path]:
    bin_dir, sudo_log = _fake_tools(tmp_path, payload, download_ok)
    run_env = {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}", **env}
    result = subprocess.run(["bash", str(INSTALLER)], env=run_env, capture_output=True, text=True, timeout=60)
    return result, sudo_log


def test_a_file_that_does_not_match_the_checksum_is_never_installed(tmp_path: Path) -> None:
    result, sudo_log = _install(tmp_path, b"tampered")
    assert result.returncode == 0
    assert result.stdout.count("does not match its pinned sha256") == 2  # both sources tried
    assert "Going on without cloudflared" in result.stdout and not sudo_log.exists()


def test_a_failed_download_lets_the_run_go_on(tmp_path: Path) -> None:
    result, sudo_log = _install(tmp_path, b"", download_ok=False)
    assert result.returncode == 0 and "Going on without cloudflared" in result.stdout and not sudo_log.exists()


def test_a_matching_file_is_installed(tmp_path: Path) -> None:
    payload = b"cloudflared package bytes"
    result, sudo_log = _install(tmp_path, payload, CLOUDFLARED_SHA256=hashlib.sha256(payload).hexdigest())
    assert result.returncode == 0 and "sha256 checked" in result.stdout
    assert sudo_log.read_text().startswith("dpkg -i ")


def _no_cloudflared_path(tmp_path: Path) -> Path:
    bin_dir = tmp_path / "nocf"
    bin_dir.mkdir()
    for tool in ("dirname", "awk", "tail", "cat", "python3"):
        found = shutil.which(tool)
        if found:
            (bin_dir / tool).symlink_to(found)
    return bin_dir


def test_without_cloudflared_the_tunnel_wrapper_falls_back_to_direct_upload(tmp_path: Path) -> None:
    if (ROOT / ".env").exists() and "PUBLIC_MEDIA_BASE_URL=" in (ROOT / ".env").read_text():
        pytest.skip("a local .env sets PUBLIC_MEDIA_BASE_URL, so the tunnel is bypassed")
    env = {k: v for k, v in os.environ.items() if k not in {"PUBLIC_MEDIA_BASE_URL", "INSTAGRAM_UPLOAD_MODE"}}
    env.update(PATH=str(_no_cloudflared_path(tmp_path)), MEDIA_STAGING_DIR=str(tmp_path / "staged"),
               MEDIA_TUNNEL_FALLBACK="resumable")
    probe = "import os; print('URL=' + os.environ.get('PUBLIC_MEDIA_BASE_URL', ''), 'MODE=' + os.environ.get('INSTAGRAM_UPLOAD_MODE', ''))"
    bash = shutil.which("bash")

    result = subprocess.run([bash, str(TUNNEL), "python3", "-c", probe], env=env, capture_output=True, text=True,
                            timeout=60)
    assert result.returncode == 0, result.stderr
    assert "URL= MODE=resumable" in result.stdout and "cloudflared is not installed" in result.stderr

    del env["MEDIA_TUNNEL_FALLBACK"]  # locally, without the fallback, it still stops with the install hint
    result = subprocess.run([bash, str(TUNNEL), "python3", "-c", probe], env=env, capture_output=True, text=True,
                            timeout=60)
    assert result.returncode == 1 and "brew install cloudflared" in result.stderr and "URL=" not in result.stdout
