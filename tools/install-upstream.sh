#!/bin/bash
# Installs the PhobOS tools that do not come from Debian: every entry in
# tools.toml whose source is pypi, npm, release or git.
#
# Runs as root inside the Debian 13 chroot during the ISO build, after the
# packages from `toolslib.py debian-packages` are installed. A tool that fails
# does not stop the others; the exit code is 1 if any failed.
#
#   install-upstream.sh             install everything
#   install-upstream.sh NAME...     install only these tools
#
# Environment, all optional and never written to the image:
#   HTTPS_PROXY, SSL_CERT_FILE   proxy, and the CA bundle that goes with it
#   PHOBOS_DOWNLOADS             directory that keeps verified downloads
#   PHOBOS_WORK                  parent of the temporary files, about 4 GB
# shellcheck disable=SC2154  # load() assigns the T_ variables
set -euo pipefail

HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
OPT=/opt/phobos
RESULTS=/usr/share/phobos/install-results.json

lib() { python3 -I "$HERE/toolslib.py" "$@"; }
say() { printf '[install-upstream] %s\n' "$*" >&2; }

# Loads the fields of a tool or a runtime as T_... variables.
load() {
    local fields
    fields=$(lib "$@")
    unset "${!T_@}"
    eval "$fields" # toolslib.py quotes every value
}

# Downloads a pinned runtime once per run, unpacks it and prints its directory.
runtime() {
    local dir=$WORK/runtime/${1:?}
    if [[ ! -e $dir.ok ]]; then
        load runtime "$1"
        lib fetch "$T_url" "$T_sha256" "$WORK/download"
        lib extract "$WORK/download" "$dir" --strip "$T_strip"
        touch "$dir.ok"
    fi
    printf '%s\n' "$dir"
}

install_pypi() {
    local uv venv=$OPT/venvs/${T_name:?} torch=()
    uv=$(runtime uv)/uv
    [[ ${T_torch:-} != cpu ]] || torch=(--torch-backend cpu)
    # Debian's own Python if the version fits, else one that uv downloads
    UV_PYTHON_INSTALL_DIR=$OPT/python \
        UV_PYTHON_INSTALL_MIRROR=https://github.com/astral-sh/python-build-standalone/releases/download \
        "$uv" venv --quiet --no-project --clear \
        --python-preference system --python "$T_python" "$venv"
    # uv does not check the hashes of build tools that it fetches by itself. So
    # get them here, and let packages without a wheel be built with these.
    if [[ ! -e $WORK/build-tools.ok ]]; then
        "$uv" pip install --quiet --python "$venv" --target "$WORK/build-tools" \
            --no-deps --require-hashes -r "$HERE/locks/build-tools.txt"
        touch "$WORK/build-tools.ok"
    fi
    # The lock file is complete, so nothing outside it may be pulled in.
    PYTHONPATH=$WORK/build-tools "$uv" pip install --quiet --python "$venv" \
        --no-deps --require-hashes --no-build-isolation \
        "${torch[@]}" -r "$HERE/locks/$T_name.txt"
    overlay "$venv"
    lib link "$T_name" "$venv/bin"
    if [[ -n ${T_kernel:-} ]]; then
        "$venv/bin/python" -m ipykernel install --prefix /usr/local \
            --name "phobos-$T_name" --display-name "$T_kernel"
    fi
    INSTALLED=$venv
}

install_npm() {
    local node dir=$OPT/npm/${T_name:?}
    node=$(runtime node)
    install -D -m 755 "$node/bin/node" "$OPT/node/bin/node"
    install -D -m 644 "$node/LICENSE" "$OPT/node/LICENSE"
    fresh "$dir"
    cp "$HERE/locks/$T_name/package.json" "$HERE/locks/$T_name/package-lock.json" "$dir/"
    # npm ci checks every package against the lock file. Install scripts stay off.
    (
        cd "$dir"
        PATH=$node/bin:$PATH npm ci --ignore-scripts --omit=optional \
            --no-audit --no-fund --no-update-notifier --loglevel=error
    )
    overlay "$dir"
    lib link "$T_name" "$dir"
    INSTALLED=$dir
}

install_release() {
    local dir=$OPT/tools/${T_name:?} exclude=() glob
    for glob in "${T_exclude[@]:-}"; do
        [[ -z $glob ]] || exclude+=(--exclude "$glob")
    done
    lib fetch "$T_url" "$T_sha256" "$WORK/download"
    fresh "$dir"
    lib extract "$WORK/download" "$dir" --strip "${T_strip:-0}" "${exclude[@]}"
    overlay "$dir"
    lib link "$T_name" "$dir"
    INSTALLED=$dir
}

# For projects that publish no binary: a Go build from a pinned commit.
install_git() {
    local go src=$WORK/tmp/src dir=$OPT/tools/${T_name:?} got item
    git -c advice.detachedHead=false clone --quiet --depth 1 \
        --branch "$T_version" "$T_url" "$src"
    got=$(git -C "$src" rev-parse HEAD)
    [[ $got == "$T_commit" ]] || { say "$T_name: commit is $got, not $T_commit"; exit 1; }
    got=$(lib tree-sha256 "$src")
    [[ $got == "$T_sha256" ]] || { say "$T_name: tree is $got, not $T_sha256"; exit 1; }
    go=$(runtime go)
    chmod -R a+x "$go/bin" "$go/pkg/tool" # Go's module archives carry no modes
    fresh "$dir"
    # go.sum in the pinned tree fixes the checksum of every module.
    (
        cd "$src"
        GOPATH=$WORK/tmp/go GOCACHE=$WORK/tmp/gocache GOTOOLCHAIN=local GOENV=off \
            GOFLAGS='-mod=readonly -modcacherw' CGO_ENABLED=0 "$go/bin/go" build \
            -trimpath -buildvcs=false -ldflags '-s -w' -o "$dir/bin/$T_name" "$T_go_package"
    )
    for item in "${T_keep[@]}"; do
        mkdir -p "$dir/$(dirname "$item")"
        cp -r "$src/$item" "$dir/$item"
    done
    overlay "$dir"
    lib link "$T_name" "$dir"
    INSTALLED=$dir
}

# Makes an empty directory below /opt/phobos.
fresh() {
    rm -rf "/opt/phobos/${1#/opt/phobos/}"
    mkdir -p "$1"
}

# Adds our own files for a tool, such as a start script, if there are any.
overlay() {
    if [[ -d $HERE/overlay/$T_name ]]; then
        cp -r "$HERE/overlay/$T_name/." "$1/"
    fi
}

# Each tool runs in a process of its own, so that `set -e` really stops at the
# first error: bash ignores it inside functions called from an `if`.
if [[ ${1:-} == --one ]]; then
    load shell "$2"
    "install_$T_source"
    chmod -R u+w,go=u-w "$INSTALLED"
    du -sm "$INSTALLED" | cut -f1 >"$WORK/size"
    exit 0
fi

[[ $EUID -eq 0 ]] || { say "must run as root"; exit 2; }
lib check >&2

WORK=$(mktemp -d "${PHOBOS_WORK:-/var/tmp}/phobos-install.XXXXXX")
trap 'rm -rf "${WORK:?}"' EXIT
mkdir -p "$WORK/runtime" "$OPT" /usr/local/bin
export WORK HOME=$WORK/tmp/home TMPDIR=$WORK/tmp
export UV_CACHE_DIR=$WORK/uv UV_NO_CONFIG=1 UV_NO_PROGRESS=1
export npm_config_cache=$WORK/npm npm_config_userconfig=$WORK/npmrc
if [[ -n ${SSL_CERT_FILE:-} ]]; then
    export NODE_EXTRA_CA_CERTS=$SSL_CERT_FILE GIT_SSL_CAINFO=$SSL_CERT_FILE
fi
umask 022

if [[ $# -gt 0 ]]; then
    names=("$@")
else
    mapfile -t names < <(lib names pypi npm release git)
fi

failed=()
for name in "${names[@]}"; do
    say "$name ..."
    start=$SECONDS
    load shell "$name"
    mkdir -p "$WORK/tmp/home"
    if bash "${BASH_SOURCE[0]}" --one "$name" >"$WORK/log" 2>&1; then
        size=$(cat "$WORK/size")
        say "$name: ok, $((SECONDS - start)) s, $size MB"
        lib record "$RESULTS" "name=$name" "source=$T_source" "version=$T_version" \
            "status=ok" "seconds=$((SECONDS - start))" "size_mb=$size"
    else
        failed+=("$name")
        say "$name: FAILED, end of its log:"
        tail -n 40 "$WORK/log" >&2
        lib record "$RESULTS" "name=$name" "source=$T_source" "version=$T_version" \
            "status=failed" "seconds=$((SECONDS - start))" \
            "error=$(tail -n 3 "$WORK/log" | cut -c1-300)"
    fi
    rm -rf "${WORK:?}/tmp"
done

if [[ ${#failed[@]} -gt 0 ]]; then
    say "${#failed[@]} of ${#names[@]} failed: ${failed[*]}"
    exit 1
fi
say "all ${#names[@]} tools installed, results in $RESULTS"
