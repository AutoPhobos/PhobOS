#!/bin/bash
# Builds the PhobOS ISO: ./build.sh
#
# Everything runs inside a throwaway Debian 13 container, so the host only
# needs Docker. The container is privileged because live-build has to mount
# /proc and /sys inside the system it is assembling. It gets no access to
# physical disks beyond that.
#
# Optional settings (environment variables):
#   PHOBOS_MIRROR           server with /debian and /debian-security
#                           (default: https://deb.debian.org)
#   PHOBOS_STAGE            minimal | full   (default: full)
#   HTTPS_PROXY, SSL_CERT_FILE  passed on when the host is behind a proxy
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"

IMAGE="${PHOBOS_BUILDER_IMAGE:-debian:trixie-slim}"
MIRROR="${PHOBOS_MIRROR:-https://deb.debian.org}"
STAGE="${PHOBOS_STAGE:-full}"

command -v docker >/dev/null || { echo "Docker is required to build PhobOS." >&2; exit 1; }
mkdir -p out logs work

args=(--rm --privileged --network host --name "phobos-build-$$"
      -v "$PWD:/repo:ro" -v "$PWD/out:/out" -v "$PWD/logs:/logs" -v "$PWD/work:/work"
      -e "MIRROR=$MIRROR" -e "STAGE=$STAGE"
      -e "HOST_UID=$(id -u)" -e "HOST_GID=$(id -g)")

# Behind a TLS-inspecting proxy the container has to trust the same CA.
if [ -n "${HTTPS_PROXY:-}" ]; then
  args+=(-e "HTTPS_PROXY=$HTTPS_PROXY")
  if [ -n "${SSL_CERT_FILE:-}" ]; then
    args+=(-v "$SSL_CERT_FILE:/proxy-ca.crt:ro")
  fi
fi

# The build works on a snapshot, so editing files meanwhile cannot disturb it.
# shellcheck disable=SC2016  # expanded inside the container
exec docker run "${args[@]}" "$IMAGE" bash -c '
    mkdir /src &&
    tar -C /repo --exclude=./out --exclude=./work --exclude=./logs --exclude=./.git -cf - . |
        tar -C /src -xf - &&
    exec bash /src/scripts/build-in-container.sh'
