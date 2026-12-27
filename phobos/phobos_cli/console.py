# SPDX-License-Identifier: GPL-3.0-or-later
"""Small helpers to talk to the user and to run other programs."""

import os
import shutil
import signal
import subprocess
import sys
from dataclasses import dataclass

# Exit codes that all commands share.
OK = 0
PROBLEM = 1
ERROR = 2
NOT_AUTHORIZED = 3

# Some tools live in sbin folders, which Debian leaves out of a normal user's
# PATH.
EXTRA_PATH = "/usr/local/sbin:/usr/sbin:/sbin"


class PhobosError(Exception):
    """A problem that is explained to the user without a Python traceback."""


@dataclass
class Result:
    """What came out of a program."""
    exit_code: int | None  # None: it did not start or was stopped
    output: str
    problem: str = ""  # empty when the program ran to its end


def printable(text):
    """Remove control characters from text of unknown origin.

    A malicious server could otherwise send codes that change the terminal,
    for example to hide lines.
    """
    return "".join(char if char.isprintable() else " " for char in str(text))


def ask(question):
    """Ask on the terminal. Returns None if nobody can answer."""
    if not sys.stdin.isatty():
        return None
    try:
        return input(question).strip()
    except (EOFError, KeyboardInterrupt):
        print()
        return None


def search_path():
    return os.environ.get("PATH", os.defpath) + ":" + EXTRA_PATH


def find_program(name):
    """Return the full path of a program, or None."""
    return shutil.which(name, path=search_path())


def run_program(command, timeout, env=None, cwd=None):
    """Run a program without a shell and return its Result.

    Error output is mixed into the normal output. If time runs out, the program
    is stopped together with everything it started.
    """
    program = find_program(command[0])
    if program is None:
        return Result(None, "", f"{command[0]} was not found")
    if env is None:
        env = dict(os.environ, PATH=search_path())
    try:
        process = subprocess.Popen(
            [program, *command[1:]],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            env=env, cwd=cwd,
            start_new_session=True,  # a process group of its own, see stop_group()
        )
    except OSError as error:
        return Result(None, "", f"{command[0]} did not start: {error.strerror}")
    try:
        output, _ = process.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        stop_group(process)
        return Result(None, "", f"{command[0]} was stopped after {timeout} seconds")
    except KeyboardInterrupt:
        stop_group(process)
        raise
    return Result(process.returncode, output.decode("utf-8", errors="replace"))


def stop_group(process):
    """Kill a program and its children, then collect what is left of it."""
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    process.stdout.close()
    process.wait()
