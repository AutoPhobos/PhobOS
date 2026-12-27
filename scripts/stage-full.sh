#!/bin/bash
# Adds branding, the phobos command, the lab and the tools to the live-build
# configuration folder given as $1. Runs inside the builder container.
set -euo pipefail
INC="$1/config/includes.chroot"

install -d "$INC/usr/bin" "$INC/usr/lib/phobos" "$INC/usr/share/phobos"
install -m755 /src/phobos/bin/phobos "$INC/usr/bin/phobos"
rsync -a --exclude __pycache__ /src/phobos/phobos_cli "$INC/usr/lib/phobos/"
rsync -a --exclude __pycache__ /src/lab "$INC/usr/share/phobos/"
rsync -a --exclude __pycache__ /src/tools/ "$INC/usr/share/phobos/tools-build/"
install -m644 /src/tools/tools.toml "$INC/usr/share/phobos/tools.toml"
install -m755 /src/tools/smoke.py "$INC/usr/share/phobos/smoke.py"
install -m644 /src/LICENSE "$INC/usr/share/phobos/LICENSE"

# Debian tools come from the shared tool list, so nothing is named twice.
python3 - "$1/config/package-lists/tools.list.chroot" <<'PY'
import sys, tomllib
with open("/src/tools/tools.toml", "rb") as f:
    tools = tomllib.load(f)["tool"]
packages = sorted({p for t in tools if t["source"] == "debian" for p in t["package"].split()})
with open(sys.argv[1], "w") as f:
    f.write("\n".join(packages) + "\n")
PY
