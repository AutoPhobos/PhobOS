#!/bin/bash
# Checks everything that would be pushed: spelling of the name, no private
# data, no large files, valid shell scripts. Run it before every push.
set -uo pipefail
cd "$(dirname "$(readlink -f "$0")")/.." || exit 1
bad=0
fail() { echo "FAIL: $1"; bad=1; }

# Tracked files plus new ones that are not ignored.
mapfile -d '' files < <(git ls-files -z --cached --others --exclude-standard)
self=scripts/check-repo.sh
search() { printf '%s\0' "${files[@]}" | grep -zvx "$self" | xargs -0 grep -InE "$@" 2>/dev/null; }

# The name. Lowercase `phobos` is right for machines; any other mix is not.
search -o 'Phobos-?OS|PHOBOS OS|Phob0S|PhobOs|PHobOS|phobOS' && fail "wrong spelling of the name"
search '®|registered trademark' && fail "claims a registered mark"

# No trademark sign in identifiers and file names.
search '^(ID|ID_LIKE|NAME|VERSION_ID|HOME_URL|componentName)[=:].*™' && fail "trademark sign in an ID field"
printf '%s\n' "${files[@]}" | grep '™' && fail "trademark sign in a file name"

# Private data. Only GitHub's no-reply address may appear.
search -o '[A-Za-z0-9._%+-]+@(gmail|gmx|web|outlook|hotmail|icloud|yahoo|proton)[A-Za-z.]*\.[a-z]+' && fail "personal email address"
git log --format='%ae%n%ce' HEAD --not --remotes | sort -u | grep -v '@users\.noreply\.github\.com$' &&
    fail "a new commit has an address that is not GitHub's no-reply one"
search 'gh[pousr]_[A-Za-z0-9]{30,}|github_pat_|sk-[A-Za-z0-9_-]{32,}|AKIA[0-9A-Z]{16}|-----BEGIN [A-Z ]*PRIVATE KEY' && fail "possible secret"
search '/home/user|/root/\.ccr|/tmp/claude' && fail "path of the build machine"

# Large or generated files.
for f in "${files[@]}"; do
    [ -f "$f" ] || continue
    [ "$(stat -c %s "$f")" -gt 5000000 ] && fail "larger than 5 MB: $f"
    case "$f" in
        *.iso|*.qcow2|*.gguf|*.safetensors|*.squashfs|*.log) fail "must not be committed: $f" ;;
    esac
done

# Only two Markdown files are allowed.
extra=$(printf '%s\n' "${files[@]}" | grep -i '\.md$' | grep -vxE 'README\.md|STATUS\.md')
[ -n "$extra" ] && fail "extra Markdown files: $extra"

python3 scripts/license_table.py --check || fail "license table"

if command -v shellcheck >/dev/null; then
    for f in "${files[@]}"; do
        case "$f" in *.sh|*.hook.chroot) shellcheck -x "$f" || fail "shellcheck: $f" ;; esac
    done
fi

[ "$bad" = 0 ] && echo "Repo check passed (${#files[@]} files)."
exit "$bad"
