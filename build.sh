#!/bin/bash
# Builds the PhobOS ISO: ./build.sh
#
# Everything runs inside a throwaway Debian 13 container, so the host only
# needs Docker. The container is privileged because live-build has to mount
# /proc and /sys inside the system it is assembling. It gets no access to
# physical disks beyond that.
#
# Optional settings (environment variables):
#   PHOBOS_MIRROR           Debian mirror to download from
#   PHOBOS_SECURITY_MIRROR  Debian security mirror
#   PHOBOS_STAGE            minimal | full   (default: full)
#   HTTPS_PROXY, SSL_CERT_FILE  passed on when the host is behind a proxy
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"

IMAGE="${PHOBOS_BUILDER_IMAGE:-debian:trixie-slim}"
MIRROR="${PHOBOS_MIRROR:-http://deb.debian.org/debian}"
SECURITY="${PHOBOS_SECURITY_MIRROR:-http://security.debian.org/debian-security}"
STAGE="${PHOBOS_STAGE:-full}"

command -v docker >/dev/null || { echo "Docker is required to build PhobOS." >&2; exit 1; }
mkdir -p out logs work

args=(--rm --privileged --network host --name "phobos-build-$$"
      -v "$PWD:/src:ro" -v "$PWD/out:/out" -v "$PWD/logs:/logs" -v "$PWD/work:/work"
      -e "MIRROR=$MIRROR" -e "SECURITY=$SECURITY" -e "STAGE=$STAGE"
      -e "HOST_UID=$(id -u)" -e "HOST_GID=$(id -g)")

# Behind a TLS-inspecting proxy the container has to trust the same CA.
if [ -n "${HTTPS_PROXY:-}" ]; then
  args+=(-e "HTTPS_PROXY=$HTTPS_PROXY")
  if [ -n "${SSL_CERT_FILE:-}" ]; then
    args+=(-v "$SSL_CERT_FILE:/proxy-ca.crt:ro")
  fi
fi

exec docker run "${args[@]}" "$IMAGE" bash /src/scripts/build-in-container.sh
