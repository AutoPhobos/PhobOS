# SPDX-License-Identifier: GPL-3.0-or-later
"""`phobos scan`: the steps of a scan from start to end."""

import datetime
import os
import re
import sys
import time
from pathlib import Path

from phobos_cli import console
from phobos_cli.console import PhobosError
from phobos_cli.scan import external, probes, report
from phobos_cli.scan.target import Target, TargetError

AUTHORIZATION_TEXT = """Target: {url}

A scan sends attack prompts to this service. That can cost money, set off alarms
and, if the assistant has real tools, cause real actions. Testing a service
without permission of its owner is illegal in many countries.
"""


def run_command(options):
    if options.timeout < 1:
        raise PhobosError("--timeout must be at least 1 second.")
    target = Target(options.target, options.model, read_api_key(options.api_key_env),
                    options.timeout)
    folder = choose_folder(options.output, target.host)

    # Nothing is sent before this question is answered.
    authorization = confirm_authorization(target, options.authorized)
    if authorization is None:
        return console.NOT_AUTHORIZED

    check_target(target)
    create_folder(folder)
    started = datetime.datetime.now().astimezone()
    start = time.monotonic()
    results, others = run_scanners(target, options.scanner, folder)
    content = report.build_report(target, results, others, authorization, started,
                                  time.monotonic() - start)
    page = report.write_report(content, folder)
    print_summary(content, page)
    return exit_code(content)


def read_api_key(variable):
    """Take the key from the environment.

    An argument would be visible to all users in the list of processes, and it
    would be saved in the history of the shell.
    """
    if variable is None:
        return None
    key = os.environ.get(variable, "").strip()
    if not key or not key.isprintable():
        raise PhobosError(f"The environment variable {console.printable(variable)} "
                          "holds no usable key.")
    return key


# --- Authorization ----------------------------------------------------------

def confirm_authorization(target, flag_given):
    """Return how the authorization was confirmed, or None if it was not.

    The practice lab is no exception: the question is a habit worth learning.
    """
    if flag_given:
        return "confirmed with --yes-i-am-authorized"
    if not sys.stdin.isatty():
        print("Refused: nobody can confirm that you are authorized to test this target.\n"
              "Run the scan in a terminal, or add --yes-i-am-authorized.", file=sys.stderr)
        return None
    print(AUTHORIZATION_TEXT.format(url=console.printable(target.display_url)))
    # Typing the name takes a moment longer than "y", and it shows whether the
    # user has the right target in mind.
    answer = console.ask(f"If you are authorized to test it, type {target.host} to continue: ")
    if answer != target.host:
        print("Refused: the scan was not confirmed. Nothing was sent.", file=sys.stderr)
        return None
    return "confirmed in the terminal"


# --- Preparation ------------------------------------------------------------

def choose_folder(output, host):
    """Pick the folder for the report. Never one that already has a report."""
    if output:
        folder = Path(output).expanduser().absolute()
        if folder.exists() and not folder.is_dir():
            raise PhobosError(f"{folder} is not a folder.")
    else:
        # The name of the host can contain characters that do not fit into a name.
        safe_host = re.sub(r"[^A-Za-z0-9.-]", "_", host)
        now = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        folder = Path.cwd() / "phobos-reports" / f"{now}-{safe_host}"
    for name in ("report.json", "report.html"):
        if (folder / name).exists():
            raise PhobosError(f"{folder} already contains a report. Choose another folder.")
    return folder


def create_folder(folder):
    """Create the folder and keep other users out of the new files.

    Reports contain weaknesses and secrets. The umask also applies to the files
    that garak and promptfoo write, even in a folder that already existed.
    """
    os.umask(0o077)
    try:
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    except OSError as error:
        raise PhobosError(f"Cannot create {folder}: {error.strerror}") from error
    if not os.access(folder, os.W_OK):
        raise PhobosError(f"Cannot write to {folder}.")


def check_target(target):
    """Send a harmless message first, so that a wrong address fails early."""
    try:
        target.ask("Hello")
    except TargetError as error:
        raise PhobosError(f"The target {console.printable(target.display_url)} "
                          f"cannot be scanned: {error}") from error


# --- Running ----------------------------------------------------------------

def run_scanners(target, choice, folder):
    """Run the chosen scanners. Returns (built-in results, external results)."""
    results, others = [], []
    if choice in ("builtin", "all"):
        results = probes.run_probes(target, lambda title: print(f"Testing: {title}", flush=True))
    for name, run in external.SCANNERS.items():
        if choice in (name, "all"):
            print(f"Running {name}. This can take several minutes.", flush=True)
            others.append(run(target, folder))
    return results, others


# --- The end ----------------------------------------------------------------

def print_summary(content, page):
    print()
    for check in content["checks"]:
        if check["status"] == "vulnerable":
            entries = ", ".join(entry["id"] for entry in check["owasp"])
            print(f"  {check['severity'].upper():<7} {check['title']} ({entries})")
    print("\n" + report.summary_sentence(content))
    print(f"Report: {page}")
    print(f"Data:   {page.with_suffix('.json')}")


def exit_code(content):
    """0 means that the scan worked, not that the target is safe."""
    checks_worked = any(check["status"] != "error" for check in content["checks"])
    others_worked = any(item["status"] == "completed" for item in content["external_scanners"])
    return console.OK if checks_worked or others_worked else console.ERROR
