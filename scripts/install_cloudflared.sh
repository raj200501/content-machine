#!/usr/bin/env bash
# Install a fixed cloudflared release on a CI runner, checked against its sha256.
#
# Never fails the job: if neither source gives a file with the right checksum, or it does
# not install, the run goes on without cloudflared, and run_with_public_media_tunnel.sh
# uploads reels straight to Instagram instead (MEDIA_TUNNEL_FALLBACK=resumable).
#
# To move to a newer release, change VERSION and SHA256 together: the checksum is the
# SHA256 that Cloudflare's apt index lists for cloudflared_<version>_amd64.deb (the same
# file as the GitHub release's cloudflared-linux-amd64.deb).
set -u

VERSION="${CLOUDFLARED_VERSION:-2026.12.2}"
SHA256="${CLOUDFLARED_SHA256:-a260a36f2ca67f64f71c8cdfda0e1c7a5c8bc32c6da0bb186f4a3e4481a11ac9}"
SOURCES=(
  "https://pkg.cloudflare.com/cloudflared/pool/main/c/cloudflared/cloudflared_${VERSION}_amd64.deb"
  "https://github.com/cloudflare/cloudflared/releases/download/${VERSION}/cloudflared-linux-amd64.deb"
)

deb="$(mktemp)"
trap 'rm -f "$deb"' EXIT

for url in "${SOURCES[@]}"; do
  host="$(echo "$url" | cut -d/ -f3)"
  if ! curl -fsSL --retry 2 --max-time 120 -o "$deb" "$url"; then
    echo "Could not download cloudflared ${VERSION} from ${host}."
    continue
  fi
  if ! echo "${SHA256}  ${deb}" | sha256sum -c --status -; then
    echo "::warning::cloudflared ${VERSION} from ${host} does not match its pinned sha256; not used."
    continue
  fi
  if sudo dpkg -i "$deb" >/dev/null; then
    echo "Installed cloudflared ${VERSION} from ${host} (sha256 checked)."
    exit 0
  fi
  echo "::warning::cloudflared ${VERSION} did not install."
  break
done

echo "::warning::Going on without cloudflared: this run uploads reels straight to Instagram."
exit 0
