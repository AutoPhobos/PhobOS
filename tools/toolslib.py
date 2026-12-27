#!/usr/bin/env python3
"""Helper for install-upstream.sh, update-locks.sh and the ISO build.

Reads tools.toml. Standard library only (Python 3.12 or newer). Commands:

  names SOURCE...            names of the tools with one of these sources
  shell NAME                 the fields of one tool as shell assignments (T_...)
  runtime NAME               the fields of one [runtime.NAME] table, same form
  debian-packages            every Debian package the list needs, one per line
  fetch URL SHA256 DEST      download, verify and only then create DEST
  extract FILE DIR [--strip N] [--exclude GLOB]...
  tree-sha256 DIR            checksum over the names and contents of a git tree
  link NAME ROOT             create the launchers of a tool in /usr/local/bin
  record FILE KEY=VALUE...   add one result to the JSON result file
  check                      validate tools.toml and the lock files
"""

import argparse
import fnmatch
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tarfile
import time
import tomllib
import urllib.request
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOLS = HERE / "tools.toml"
BIN_DIR = Path("/usr/local/bin")

CATEGORIES = ("recon", "web", "network", "passwords", "reversing", "forensics",
              "exploitation", "ai")
REQUIRED = {"name", "category", "summary", "source", "package", "license",
            "homepage", "smoke"}
PER_SOURCE = {
    "debian": set(),
    "pypi": {"version", "python", "bin"},
    "npm": {"version", "bin"},
    "release": {"version", "url", "sha256", "bin"},
    "git": {"version", "url", "commit", "sha256", "go_package", "keep", "bin"},
}
OPTIONAL = {"smoke_ok", "extra_packages", "with", "torch", "kernel", "strip",
            "exclude", "notice", "size_mb"}


def load():
    with TOOLS.open("rb") as f:
        return tomllib.load(f)


def find(name):
    for tool in load()["tool"]:
        if tool["name"] == name:
            return tool
    sys.exit(f"toolslib: no tool called {name!r}")


def print_shell(table):
    """Print a table as T_KEY='value' lines; lists become shell arrays."""
    for key, value in table.items():
        if isinstance(value, list):
            value = "(" + " ".join(shlex.quote(str(v)) for v in value) + ")"
        else:
            value = shlex.quote(str(value))
        print(f"T_{key}={value}")


def sha256_of(path):
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def fetch(url, want, dest):
    """Download url to dest. dest only ever exists with the right checksum."""
    if not re.fullmatch(r"[0-9a-f]{64}", want):
        sys.exit(f"toolslib: not a SHA-256 checksum: {want!r}")
    if not url.startswith("https://"):
        sys.exit(f"toolslib: refusing a download without https: {url}")
    dest = Path(dest)
    cache = os.environ.get("PHOBOS_DOWNLOADS")
    cached = Path(cache) / want if cache else None
    if cached and cached.is_file() and sha256_of(cached) == want:
        shutil.copyfile(cached, dest)
        return
    part = dest.with_name(dest.name + ".part")
    error = None
    for attempt in range(3):
        time.sleep(5 * attempt)
        digest = hashlib.sha256()
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "phobos-build"})
            with urllib.request.urlopen(request, timeout=60) as r, part.open("wb") as f:
                while chunk := r.read(1 << 20):
                    digest.update(chunk)
                    f.write(chunk)
        except OSError as e:
            error = str(e)
            continue
        if digest.hexdigest() == want:
            part.replace(dest)
            if cached:
                cached.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(dest, cached)
            return
        error = f"checksum mismatch: expected {want}, got {digest.hexdigest()}"
    part.unlink(missing_ok=True)
    sys.exit(f"toolslib: {url}: {error}")


def wanted_path(name, strip, exclude=()):
    """The path a member is extracted to, or None to leave it out."""
    parts = [p for p in name.split("/") if p not in ("", ".")]
    if ".." in parts or name.startswith("/"):
        sys.exit(f"toolslib: unsafe path in archive: {name!r}")
    path = "/".join(parts[strip:])
    if not path or any(fnmatch.fnmatch(path, g) for g in exclude):
        return None
    return path


def extract_tar(tar, dest, strip, exclude):
    for member in tar:
        path = wanted_path(member.name, strip, exclude)
        if path is None:
            continue
        if member.islnk():
            member.linkname = wanted_path(member.linkname, strip) or ""
        member.name = path
        # "data" refuses links that leave dest and devices, and drops setuid bits
        tar.extract(member, dest, filter="data")


def extract(file, dest, strip, exclude):
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    with open(file, "rb") as f:
        magic = f.read(4)
    if magic[:2] == b"PK":
        with zipfile.ZipFile(file) as z:
            for info in z.infolist():
                path = wanted_path(info.filename, strip, exclude)
                if path is None or info.is_dir():
                    continue
                target = dest / path
                target.parent.mkdir(parents=True, exist_ok=True)
                with z.open(info) as src, target.open("wb") as out:
                    shutil.copyfileobj(src, out)
                target.chmod(0o755 if (info.external_attr >> 16) & 0o111 else 0o644)
    elif magic == b"\x28\xb5\x2f\xfd":  # Python 3.13 cannot read zstd itself
        with subprocess.Popen(["zstd", "-dcq", "--", file], stdout=subprocess.PIPE) as p:
            with tarfile.open(fileobj=p.stdout, mode="r|") as tar:
                extract_tar(tar, dest, strip, exclude)
            while p.stdout.read(1 << 20):  # padding, so that zstd can finish
                pass
        if p.returncode:
            sys.exit(f"toolslib: zstd failed on {file}")
    else:
        with tarfile.open(file, "r:*") as tar:
            extract_tar(tar, dest, strip, exclude)


def tree_sha256(root):
    """Hash of all tracked file names and contents, independent of git's SHA-1."""
    out = subprocess.run(["git", "-C", root, "ls-files", "-z"], check=True,
                         stdout=subprocess.PIPE).stdout
    total = hashlib.sha256()
    for raw in sorted(n for n in out.split(b"\0") if n):
        path = os.path.join(os.fsencode(root), raw)
        if os.path.islink(path):
            content = hashlib.sha256(os.readlink(path)).hexdigest()
        else:
            content = sha256_of(path)
        total.update(content.encode() + b"  " + raw + b"\n")
    return total.hexdigest()


def link(name, root):
    """bin entries are "command" or "command:path inside root"."""
    for entry in find(name)["bin"]:
        command, _, target = entry.partition(":")
        target = Path(root) / (target or command)
        if not os.access(target, os.X_OK):
            sys.exit(f"toolslib: {name}: {target} is missing or not executable")
        launcher = BIN_DIR / command
        launcher.unlink(missing_ok=True)
        if target.name == "python":
            # Python finds its environment through its own path, so no symlink
            launcher.write_text(f'#!/bin/sh\nexec {target} "$@"\n')
            launcher.chmod(0o755)
        else:
            launcher.symlink_to(target)


def record(file, pairs):
    file = Path(file)
    data = json.loads(file.read_text()) if file.exists() else {"tools": []}
    entry = dict(p.split("=", 1) for p in pairs)
    for key in ("seconds", "size_mb"):
        if key in entry:
            entry[key] = int(entry[key])
    data["tools"] = [t for t in data["tools"] if t["name"] != entry["name"]] + [entry]
    data["failed"] = [t["name"] for t in data["tools"] if t["status"] != "ok"]
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(json.dumps(data, indent=2) + "\n")


def debian_packages():
    data = load()
    names = set(data["build"]["debian"])
    for tool in data["tool"]:
        if tool["source"] == "debian":
            names.add(tool["package"])
        names.update(tool.get("extra_packages", []))
    return sorted(names)


def check():
    data, errors, seen, commands = load(), [], set(), {}
    for t in data["tool"]:
        n, source = t.get("name", "?"), t.get("source")
        if source not in PER_SOURCE:
            errors.append(f"{n}: unknown source {source!r}")
            continue
        need = REQUIRED | PER_SOURCE[source]
        errors += [f"{n}: missing {k}" for k in sorted(need - t.keys())]
        errors += [f"{n}: unknown field {k}" for k in sorted(t.keys() - need - OPTIONAL)]
        if n in seen:
            errors.append(f"{n}: listed twice")
        seen.add(n)
        if t.get("category") not in CATEGORIES:
            errors.append(f"{n}: unknown category {t.get('category')!r}")
        if not isinstance(t.get("smoke"), list):
            errors.append(f"{n}: smoke must be a list")
        for entry in t.get("bin", []):
            command = entry.partition(":")[0]
            if command in commands:
                errors.append(f"{n}: {command} already belongs to {commands[command]}")
            commands[command] = n
        if source == "pypi":
            lock = HERE / "locks" / f"{n}.txt"
            pin = f"{t.get('package')}=={t.get('version')} "
            if not lock.is_file() or pin not in lock.read_text():
                errors.append(f"{n}: lock file missing or outdated, run update-locks.sh")
        if source == "npm":
            lock = HERE / "locks" / n / "package-lock.json"
            entry = f"node_modules/{t.get('package')}"
            if (not lock.is_file() or json.loads(lock.read_text())["packages"]
                    .get(entry, {}).get("version") != t.get("version")):
                errors.append(f"{n}: lock file missing or outdated, run update-locks.sh")
    if errors:
        sys.exit("\n".join(errors))
    print(f"{len(seen)} tools, no errors")


def main():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    s = p.add_subparsers(dest="cmd", required=True)
    s.add_parser("names").add_argument("source", nargs="+")
    s.add_parser("shell").add_argument("name")
    s.add_parser("runtime").add_argument("name")
    s.add_parser("debian-packages")
    c = s.add_parser("fetch")
    for a in ("url", "sha256", "dest"):
        c.add_argument(a)
    c = s.add_parser("extract")
    c.add_argument("file")
    c.add_argument("dir")
    c.add_argument("--strip", type=int, default=0)
    c.add_argument("--exclude", action="append", default=[])
    s.add_parser("tree-sha256").add_argument("dir")
    c = s.add_parser("link")
    c.add_argument("name")
    c.add_argument("root")
    c = s.add_parser("record")
    c.add_argument("file")
    c.add_argument("pairs", nargs="+")
    s.add_parser("check")
    a = p.parse_args()

    if a.cmd == "names":
        print("\n".join(t["name"] for t in load()["tool"] if t["source"] in a.source))
    elif a.cmd == "shell":
        print_shell(find(a.name))
    elif a.cmd == "runtime":
        print_shell(load()["runtime"][a.name])
    elif a.cmd == "debian-packages":
        print("\n".join(debian_packages()))
    elif a.cmd == "fetch":
        fetch(a.url, a.sha256, a.dest)
    elif a.cmd == "extract":
        extract(a.file, a.dir, a.strip, a.exclude)
    elif a.cmd == "tree-sha256":
        print(tree_sha256(a.dir))
    elif a.cmd == "link":
        link(a.name, a.root)
    elif a.cmd == "record":
        record(a.file, a.pairs)
    elif a.cmd == "check":
        check()


if __name__ == "__main__":
    main()
