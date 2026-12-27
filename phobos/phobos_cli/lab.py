# SPDX-License-Identifier: GPL-3.0-or-later
"""`phobos lab`: starts and stops the practice lab.

The lab is a normal background process of the current user. A small file
remembers its process number (PID). A PID alone is not proof: after the lab has
ended, the system can give the same number to another program. So the file also
holds a random word that is part of the lab's command line, and nothing is
stopped unless both fit.
"""

import json
import os
import secrets
import signal
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from phobos_cli import console, paths
from phobos_cli.console import PhobosError

HOST = "127.0.0.1"  # never anything else; the server checks this again
DEFAULT_PORT = 8666
START_TIMEOUT = 10
STOP_TIMEOUT = 5


def url(port):
    return f"http://{HOST}:{port}"


def state_file():
    return paths.state_dir() / "lab.pid"


def log_file():
    return paths.state_dir() / "lab.log"


# --- The PID file -----------------------------------------------------------

def read_state():
    """Return the remembered lab, or None if there is no usable file."""
    try:
        state = json.loads(state_file().read_text())
        return {"pid": int(state["pid"]), "port": int(state["port"]),
                "instance": str(state["instance"])}
    except (OSError, ValueError, KeyError, TypeError):
        return None


def write_state(state):
    state_file().write_text(json.dumps(state))


def forget_state():
    state_file().unlink(missing_ok=True)


def is_our_lab(state):
    """Check that the process is alive and really the lab we started."""
    if state["pid"] <= 0 or not state["instance"]:
        return False
    try:
        command_line = Path("/proc", str(state["pid"]), "cmdline").read_bytes()
    except OSError:
        return False
    # The arguments are separated by zero bytes. A process that has ended but
    # is not cleaned up yet has an empty command line.
    arguments = command_line.decode(errors="replace").split("\0")
    return state["instance"] in arguments and any(
        argument.endswith("server.py") for argument in arguments)


def running_lab():
    """Return the state of the running lab, or None. Cleans up stale files."""
    state = read_state()
    if state and is_our_lab(state):
        return state
    forget_state()
    return None


# --- Start and stop ---------------------------------------------------------

def answers(port, instance):
    """Ask the server on this port whether it is our lab."""
    # An empty ProxyHandler ignores proxy settings: this must stay local.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(url(port) + "/health", timeout=2) as response:
            return json.loads(response.read(10_000)).get("instance") == instance
    except (OSError, ValueError, AttributeError):
        return False


def start(port=DEFAULT_PORT, ollama_model=None):
    """Start the lab and wait until it answers. Returns its state."""
    refuse_root()
    if not 1024 <= port <= 65535:
        raise PhobosError("Choose a port between 1024 and 65535.")
    server = paths.lab_dir() / "server.py"
    if not server.is_file():
        raise PhobosError(f"The lab is missing: {server} does not exist.")

    paths.state_dir().mkdir(mode=0o700, parents=True, exist_ok=True)
    instance = secrets.token_hex(16)
    command = [sys.executable, "-B", "-E", "-s", str(server),
               "--host", HOST, "--port", str(port), "--instance", instance]
    if ollama_model:
        command.append("--ollama-model=" + ollama_model)
    with log_file().open("wb") as log:
        process = subprocess.Popen(
            command, stdin=subprocess.DEVNULL, stdout=log, stderr=log, cwd="/",
            start_new_session=True)  # keeps running when the terminal closes

    state = {"pid": process.pid, "port": port, "instance": instance}
    write_state(state)
    deadline = time.monotonic() + START_TIMEOUT
    while time.monotonic() < deadline:
        if answers(port, instance):
            return state
        if process.poll() is not None:
            break  # it ended by itself, for example because the port is taken
        time.sleep(0.1)

    process.kill()
    process.wait()
    forget_state()
    raise PhobosError("The lab did not start. " + last_log_line())


def refuse_root():
    """The lab is a target. Targets do not run as root."""
    # The variable exists for containers, where root is often the only user.
    if os.geteuid() == 0 and os.environ.get("PHOBOS_ALLOW_ROOT") != "1":
        raise PhobosError("Start the lab as a normal user, without sudo.")


def last_log_line():
    lines = log_file().read_text(errors="replace").strip().splitlines()
    return lines[-1] if lines else f"See {log_file()}"


def stop(state):
    """Stop the lab that `state` describes. Returns False if it was gone."""
    try:
        # A pidfd keeps pointing to this one process, even if the number is
        # given to another program between the check and the signal.
        process = os.pidfd_open(state["pid"])
    except (OSError, ValueError):
        return False
    try:
        if not is_our_lab(state):
            return False
        signal.pidfd_send_signal(process, signal.SIGTERM)
        if not wait_for_end(state, STOP_TIMEOUT):
            signal.pidfd_send_signal(process, signal.SIGKILL)
            wait_for_end(state, STOP_TIMEOUT)
    except ProcessLookupError:
        pass  # it ended by itself in this moment
    finally:
        os.close(process)
    return True


def wait_for_end(state, seconds):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if not is_our_lab(state):
            return True
        time.sleep(0.05)
    return False


# --- The commands -----------------------------------------------------------

def run_up(options):
    state = running_lab()
    if state:
        print(f"The lab is already running at {url(state['port'])}/")
        return console.OK
    state = start(options.port, options.ollama_model)
    address = url(state["port"])
    print(f"The lab is running at {address}/")
    print("It is vulnerable on purpose and can only be reached from this computer.")
    print(f"  Practise by hand:  open {address}/ in the browser")
    print(f"  Scan it:           phobos scan {address}")
    print("  Stop it:           phobos lab down")
    return console.OK


def run_down(_options):
    state = read_state()
    if state is None:
        forget_state()
        print("The lab is not running.")
        return console.OK
    stopped = stop(state)
    forget_state()
    if stopped:
        print("The lab was stopped.")
    else:
        print("The lab was not running any more. Removed its old PID file, "
              "and no process was stopped.")
    return console.OK


def run_status(_options):
    state = running_lab()
    if state is None:
        print("The lab is not running.")
        return console.PROBLEM
    if not answers(state["port"], state["instance"]):
        print(f"The lab runs (process {state['pid']}) but does not answer. "
              f"Try: phobos lab down")
        return console.PROBLEM
    print(f"The lab is running at {url(state['port'])}/ (process {state['pid']}).")
    return console.OK
