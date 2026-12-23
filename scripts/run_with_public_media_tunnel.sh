#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
HOST="${MEDIA_PUBLIC_HOST:-127.0.0.1}"
PORT="${MEDIA_PUBLIC_PORT:-8787}"
ROOT="${MEDIA_STAGING_DIR:-output/published/staged}"

if [ "$#" -eq 0 ]; then
  echo "Usage: $0 <command> [args...]" >&2
  exit 2
fi

cd "$ROOT_DIR"

if [ -f .env ]; then
  env_public_url="$(awk -F= '/^PUBLIC_MEDIA_BASE_URL=/{print substr($0, index($0, "=") + 1)}' .env | tail -n 1)"
  env_staging_dir="$(awk -F= '/^MEDIA_STAGING_DIR=/{print substr($0, index($0, "=") + 1)}' .env | tail -n 1)"
  if [ -z "${PUBLIC_MEDIA_BASE_URL:-}" ] && [ -n "$env_public_url" ]; then
    export PUBLIC_MEDIA_BASE_URL="$env_public_url"
  fi
  if [ "${ROOT}" = "output/published/staged" ] && [ -n "$env_staging_dir" ]; then
    ROOT="$env_staging_dir"
  fi
fi

if [ -n "${PUBLIC_MEDIA_BASE_URL:-}" ]; then
  exec "$@"
fi

if ! command -v cloudflared >/dev/null 2>&1; then
  if [ "${MEDIA_TUNNEL_FALLBACK:-}" = "resumable" ]; then
    # CI goes on without cloudflared when its pinned download fails (install_cloudflared.sh).
    echo "cloudflared is not installed; uploading reels directly to Instagram instead." >&2
    export INSTAGRAM_UPLOAD_MODE=resumable
    exec "$@"
  fi
  cat >&2 <<EOF
cloudflared is not installed.

Install it for free, then rerun this command:
  brew install cloudflared

No Cloudflare account, R2 subscription, bucket, or API key is required for this local tunnel path.
EOF
  exit 1
fi

mkdir -p "${ROOT}/reels" "$ROOT_DIR/output/logs"

server_log="$(mktemp)"
tunnel_log="$(mktemp)"
server_pid=""
tunnel_pid=""

cleanup() {
  if [ -n "$tunnel_pid" ]; then
    kill "$tunnel_pid" >/dev/null 2>&1 || true
  fi
  if [ -n "$server_pid" ]; then
    kill "$server_pid" >/dev/null 2>&1 || true
  fi
  rm -f "$server_log" "$tunnel_log"
}
# An interrupt ends the run (the EXIT trap cleans up); it never falls through to the publish.
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

# Runs the command. Bash waits for it whatever signal comes, so from here on the command's own
# status ends the run (128+N when the signal reached and ended it too): a signal sent to this
# wrapper alone no longer turns a run that posted into a failed 130/143.
run_command() {
  trap ':' INT TERM  # caught, not ignored: the command still gets the default handling
  "$@"
}

python3 -m http.server "$PORT" --bind "$HOST" --directory "$ROOT" >"$server_log" 2>&1 &
server_pid=$!

# Free quick tunnels are rate limited ("status 429: Tunnelstore request failed")
# now and then, so ask for one a few times before giving up.
start_tunnel() {
  : >"$tunnel_log"
  cloudflared tunnel --url "http://${HOST}:${PORT}" >"$tunnel_log" 2>&1 &
  tunnel_pid=$!
  public_url=""
  for _ in $(seq 1 60); do
    public_url="$(grep -Eo 'https://[-a-zA-Z0-9]+\.trycloudflare\.com' "$tunnel_log" | grep -v '^https://api\.trycloudflare\.com$' | head -n 1 || true)"
    if [ -n "$public_url" ]; then
      return 0
    fi
    if ! kill -0 "$tunnel_pid" >/dev/null 2>&1; then
      echo "cloudflared exited before a public URL was ready:" >&2
      cat "$tunnel_log" >&2
      tunnel_pid=""
      return 1
    fi
    sleep 1
  done
  echo "Timed out waiting for cloudflared to provide a public media URL." >&2
  cat "$tunnel_log" >&2
  kill "$tunnel_pid" >/dev/null 2>&1 || true
  wait "$tunnel_pid" 2>/dev/null || true  # gone before the next attempt reuses its log
  tunnel_pid=""
  public_url=""
  return 1
}

attempts="${MEDIA_TUNNEL_ATTEMPTS:-3}"
retry_seconds="${MEDIA_TUNNEL_RETRY_SECONDS:-20}"
public_url=""
for attempt in $(seq 1 "$attempts"); do
  if start_tunnel; then
    break
  fi
  if [ "$attempt" -lt "$attempts" ]; then
    wait_seconds=$((attempt * retry_seconds))
    echo "Tunnel attempt $attempt of $attempts failed; trying again in ${wait_seconds}s." >&2
    sleep "$wait_seconds"
  fi
done

if [ -z "$public_url" ]; then
  if [ "${MEDIA_TUNNEL_FALLBACK:-}" = "resumable" ]; then
    # Reels can still go out: they are uploaded straight to Instagram instead of
    # being fetched from a public URL. (Carousels wait for the next run.)
    echo "No public media URL this run; uploading reels directly to Instagram instead." >&2
    export INSTAGRAM_UPLOAD_MODE=resumable
    run_command "$@"
    exit $?
  fi
  exit 1
fi

# A lookup made before the hostname exists is cached as "no such host" for 60 s
# (trycloudflare.com's negative TTL), so give cloudflared a moment to register with
# Cloudflare's edge before the first one.
for _ in $(seq 1 "${MEDIA_TUNNEL_REGISTER_WAIT:-15}"); do
  if grep -q 'Registered tunnel connection' "$tunnel_log" 2>/dev/null; then
    break
  fi
  sleep 1
done

# Quick tunnels need a few seconds before DNS and routing work. Wait until the
# URL actually answers so Meta's first fetch of the video does not fail.
ready=""
for _ in $(seq 1 "${MEDIA_TUNNEL_READY_TRIES:-45}"); do
  if curl -fsS -o /dev/null --max-time 5 "$public_url/"; then
    ready="yes"
    break
  fi
  sleep 2
done
if [ -z "$ready" ]; then
  # Meta cannot fetch a reel from a hostname that does not answer: its container then
  # fails with "Media upload has failed" (2207077), and every one of those so far came
  # from such a tunnel. Record what the tunnel said, then upload directly instead.
  echo "$public_url did not answer. cloudflared said:" >&2
  tail -n 15 "$tunnel_log" >&2 || true
  echo "Public DNS for ${public_url#https://}: $(curl -s --max-time 5 -H 'accept: application/dns-json' \
    "https://cloudflare-dns.com/dns-query?name=${public_url#https://}&type=A" 2>/dev/null | head -c 300 || true)" >&2
  if [ "${MEDIA_TUNNEL_FALLBACK:-}" = "resumable" ]; then
    echo "Uploading reels directly to Instagram instead (carousels wait for the next run)." >&2
    export INSTAGRAM_UPLOAD_MODE=resumable
    run_command "$@"
    exit $?
  fi
  echo "Warning: $public_url did not answer yet; continuing anyway." >&2
fi

export PUBLIC_MEDIA_BASE_URL="$public_url"
echo "Using temporary public media URL: $PUBLIC_MEDIA_BASE_URL"
run_command "$@"
