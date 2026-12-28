#!/usr/bin/env python3
"""Runs the smoke command of every tool in tools.toml and writes a JSON report.

Run it as a normal user: python3 smoke.py --output FILE
Reads tools.toml and environment.conf from its own directory. Every command
gets an empty temporary home and must work offline, without a GPU or a display.
Exits with 1 if any tool fails. Standard library only.
"""

import argparse
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
import tomllib
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ANSI = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")


def read_environment(path):
    """KEY=value lines; # starts a comment line."""
    if not path.is_file():
        return {}
    lines = (line.strip() for line in path.read_text().splitlines())
    return dict(line.split("=", 1) for line in lines
                if "=" in line and not line.startswith("#"))


def first_line(text):
    for line in ANSI.sub("", text).splitlines():
        if line.strip():
            return line.strip()[:200]
    return ""


def run(tool, env, timeout):
    command = tool["smoke"]
    result = {"name": tool["name"], "category": tool["category"], "command": command,
              "exit_code": None, "seconds": 0.0, "output": "", "status": "fail"}
    start = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="phobos-smoke-", ignore_cleanup_errors=True) as home:
        try:
            p = subprocess.Popen(
                command, cwd=home, env=env | {"HOME": home, "TMPDIR": home},
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, errors="replace", start_new_session=True)
        except OSError as e:
            result["output"] = f"cannot start: {e.strerror}"
            return result
        try:
            out, _ = p.communicate(timeout=timeout)
            result["exit_code"] = p.returncode
            result["output"] = first_line(out)
            if p.returncode in tool.get("smoke_ok", [0]):
                result["status"] = "pass"
            else:
                result["log"] = ANSI.sub("", out)[-2000:]
        except subprocess.TimeoutExpired:
            result["output"] = f"no result after {timeout} seconds"
        finally:
            try:  # also ends children that the tool left behind
                os.killpg(p.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            p.wait()
    result["seconds"] = round(time.monotonic() - start, 2)
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--output", type=Path, default=Path("smoke.json"), help="JSON report")
    p.add_argument("--tools", type=Path, default=HERE / "tools.toml")
    p.add_argument("--timeout", type=int, default=180, help="seconds per tool")
    p.add_argument("--jobs", type=int, default=3)
    p.add_argument("--only", nargs="+", metavar="NAME", help="test only these tools")
    args = p.parse_args()
    if os.geteuid() == 0:
        sys.exit("smoke.py: run this as a normal user, not as root")

    tools = tomllib.loads(args.tools.read_text())["tool"]
    if args.only:
        if unknown := set(args.only) - {t["name"] for t in tools}:
            sys.exit(f"smoke.py: not in the list: {', '.join(sorted(unknown))}")
        tools = [t for t in tools if t["name"] in args.only]

    env = {k: v for k, v in os.environ.items() if k not in ("DISPLAY", "WAYLAND_DISPLAY")}
    env |= read_environment(args.tools.parent / "environment.conf")
    env.setdefault("TERM", "dumb")
    # Some tools live in sbin, which is not in a Debian user's PATH.
    env["PATH"] = env.get("PATH", "/usr/local/bin:/usr/bin:/bin") + ":/usr/local/sbin:/usr/sbin:/sbin"

    results = []
    with ThreadPoolExecutor(args.jobs) as pool:
        for r in pool.map(lambda t: run(t, env, args.timeout), tools):
            results.append(r)
            print(f"{r['status']:4}  {r['name']:<16} {r['seconds']:6.2f} s  {r['output']}", flush=True)

    failed = [r["name"] for r in results if r["status"] == "fail"]
    report = {"date": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "total": len(results), "passed": len(results) - len(failed),
              "failed": failed, "tools": results}
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    print(f"{report['passed']} of {report['total']} passed" +
          (f", failed: {', '.join(failed)}" if failed else ""))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
