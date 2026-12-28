#!/bin/bash
# Rebuilds the files in locks/ after a version in tools.toml or in
# locks/promptfoo/package.json changed. Needs uv, npm and internet access;
# run it on a development machine and review the diff.
#
#   update-locks.sh            all tools
#   update-locks.sh NAME...    only these tools
# shellcheck disable=SC2154  # the T_ variables come from toolslib.py
set -euo pipefail

HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
cd "$HERE/locks"

compile() { # compile OUTPUT PYTHON [UV OPTION]... < requirements
    local out=$1 python=$2
    shift 2
    uv pip compile --quiet --no-config --generate-hashes --python-version "$python" \
        --python-platform x86_64-manylinux_2_40 \
        --custom-compile-command tools/update-locks.sh "$@" - -o "$out"
}

lock() {
    local options=()
    unset "${!T_@}"
    eval "$(python3 -I ../toolslib.py shell "$1")"
    case $T_source in
    pypi)
        case ${T_torch:-} in
        none) options=(--override without-torch.txt) ;;
        cpu) options=(--torch-backend cpu) ;;
        esac
        printf '%s\n' "$T_package==$T_version" "${T_with[@]:-}" |
            compile "$1.txt" "$T_python" --upgrade "${options[@]}"
        ;;
    npm)
        (cd "$1" && npm install --package-lock-only --no-audit --no-fund)
        ;;
    esac
}

if [[ $# -eq 0 ]]; then
    mapfile -t names < <(python3 -I ../toolslib.py names pypi npm)
    set -- "${names[@]}"
    # What packages without a wheel are built with
    printf 'setuptools\nwheel\n' | compile build-tools.txt 3.13 --upgrade
fi
for name in "$@"; do
    echo "$name" >&2
    lock "$name"
done
