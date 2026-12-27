# SPDX-License-Identifier: GPL-3.0-or-later
"""The name, the version and the About text."""

import sys

from phobos_cli import VERSION, paths

NAME = "PhobOS"
TRADEMARK_HOLDER = "Simon Mayer"


def display_name():
    """Return the name with the trademark sign, as the terminal can show it."""
    encoding = sys.stdout.encoding or "ascii"
    try:
        "™".encode(encoding)
    except (UnicodeEncodeError, LookupError):
        return NAME + "(TM)"
    return NAME + "™"


def version():
    """Return the version of the installed system, or of this program."""
    for path in paths.version_files():
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        found = parse_version(text)
        if found:
            return found
    return VERSION


def parse_version(text):
    """Find the version in a file that holds `VERSION="1.2"` or just `1.2`."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    for line in lines:
        if line.startswith(("VERSION=", "VERSION_ID=")):
            return line.partition("=")[2].strip("\"'")
    if len(lines) == 1 and lines[0][0].isdigit():
        return lines[0]
    return None


def about_text():
    name = display_name()
    return (f"{name} {version()}\n"
            "A Linux distribution for cybersecurity and AI security, based on Debian.\n"
            "\n"
            f"{name} is a trademark of {TRADEMARK_HOLDER}.\n"
            f"{NAME}'s own code is licensed under the GNU GPL version 3.0 or later (GPL-3.0).\n"
            "The code license grants no rights to the name or the logo.\n"
            "Debian is a trademark of Software in the Public Interest, Inc.\n"
            f"{NAME} is not affiliated with or endorsed by Debian.")
