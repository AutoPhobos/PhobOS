# SPDX-License-Identifier: GPL-3.0-or-later
"""Where things are.

The defaults fit an installed system. In a source checkout, and in the tests,
environment variables point somewhere else:

  PHOBOS_TOOLS_FILE    the tool list
  PHOBOS_LAB_DIR       the practice lab
  PHOBOS_RELEASE_FILE  the file with the version
  PHOBOS_STATE_DIR     where `phobos lab` remembers the running lab
"""

import os
from pathlib import Path

SHARE = Path("/usr/share/phobos")
# In a checkout: <repo>/phobos/phobos_cli/paths.py, so three levels up.
CHECKOUT = Path(__file__).resolve().parent.parent.parent


def first_choice(variable, installed, in_checkout):
    """Pick the environment variable, the installed path or the checkout."""
    if os.environ.get(variable):
        return Path(os.environ[variable])
    if not installed.exists() and in_checkout.exists():
        return in_checkout
    return installed


def tools_file():
    return first_choice("PHOBOS_TOOLS_FILE", SHARE / "tools.toml",
                        CHECKOUT / "tools" / "tools.toml")


def lab_dir():
    return first_choice("PHOBOS_LAB_DIR", SHARE / "lab", CHECKOUT / "lab")


def version_files():
    """Files that can hold the version, best one first."""
    if os.environ.get("PHOBOS_RELEASE_FILE"):
        return [Path(os.environ["PHOBOS_RELEASE_FILE"])]
    return [Path("/etc/phobos-release"), SHARE / "version"]


def state_dir():
    """Return a private folder for the PID file and the log of the lab."""
    if os.environ.get("PHOBOS_STATE_DIR"):
        return Path(os.environ["PHOBOS_STATE_DIR"])
    # XDG_RUNTIME_DIR belongs to the user and is emptied at logout, which is
    # exactly right for a PID file. It is missing in some sessions, for example
    # after `su`.
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    if runtime and os.access(runtime, os.W_OK):
        return Path(runtime) / "phobos"
    return Path.home() / ".local" / "state" / "phobos"
