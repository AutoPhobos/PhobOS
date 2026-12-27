#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Create the start menu entries of the tools from tools.toml.

Usage: make_menu.py TOOLS.TOML TARGET-FOLDER
"""

import sys
import tomllib
from pathlib import Path

CATEGORIES = {
    "recon": ("Reconnaissance", "system-search"),
    "web": ("Web", "applications-internet"),
    "network": ("Network", "network-wired"),
    "passwords": ("Passwords", "dialog-password"),
    "reversing": ("Reverse engineering", "applications-development"),
    "forensics": ("Forensics", "drive-harddisk"),
    "exploitation": ("Exploitation", "utilities-terminal"),
    "ai": ("AI security", "applications-science"),
}
# These bring their own window and their own menu entry from Debian.
HAVE_A_WINDOW = {"wireshark"}


def desktop_entry(tool):
    name = tool["name"]
    icon = CATEGORIES[tool["category"]][1]
    return (f"[Desktop Entry]\nType=Application\nName={name}\nComment={tool['summary']}\n"
            f"Exec=xfce4-terminal --title={name} -x /usr/lib/phobos/open-tool {name}\n"
            f"Icon={icon}\nTerminal=false\n"
            f"Categories=X-Phobos-{tool['category']};\n")


def submenu(category):
    return (f"    <Menu>\n      <Name>phobos-{category}</Name>\n"
            f"      <Directory>phobos-{category}.directory</Directory>\n"
            f"      <Include><Category>X-Phobos-{category}</Category></Include>\n    </Menu>\n")


def directory_entry(name, icon):
    return f"[Desktop Entry]\nType=Directory\nName={name}\nIcon={icon}\n"


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def main():
    with open(sys.argv[1], "rb") as f:
        tools = tomllib.load(f)["tool"]
    target = Path(sys.argv[2])
    applications = target / "usr/share/applications"
    directories = target / "usr/share/desktop-directories"

    for tool in tools:
        if tool["name"] not in HAVE_A_WINDOW:
            file_name = f"phobos-tool-{tool['name'].lower()}.desktop"
            write(applications / file_name, desktop_entry(tool))
    write(directories / "phobos.directory", directory_entry("PhobOS™ tools", "phobos-logo"))
    for category, (title, icon) in CATEGORIES.items():
        write(directories / f"phobos-{category}.directory", directory_entry(title, icon))

    menus = "".join(submenu(category) for category in CATEGORIES)
    write(target / "etc/xdg/menus/applications-merged/phobos.menu",
          '<!DOCTYPE Menu PUBLIC "-//freedesktop//DTD Menu 1.0//EN"\n'
          ' "http://www.freedesktop.org/standards/menu-spec/menu-1.0.dtd">\n'
          "<Menu>\n  <Name>Applications</Name>\n  <Menu>\n    <Name>phobos</Name>\n"
          "    <Directory>phobos.directory</Directory>\n" + menus + "  </Menu>\n</Menu>\n")


if __name__ == "__main__":
    main()
