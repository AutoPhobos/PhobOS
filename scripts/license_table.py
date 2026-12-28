#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Write the license table in README.md from tools/tools.toml.

With --check nothing is changed; the exit code is 1 if the table is outdated.
"""

import sys
import tomllib
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
README = REPO / "README.md"
START = "<!-- tools: written by scripts/license_table.py -->\n"
END = "<!-- /tools -->"


def table():
    with open(REPO / "tools/tools.toml", "rb") as f:
        tools = tomllib.load(f)["tool"]
    lines = ["| Tool | Category | License |", "|---|---|---|"]
    for tool in tools:
        license_name = tool["license"].replace("LicenseRef-", "")
        lines.append(f"| [{tool['name']}]({tool['homepage']}) | {tool['category']} | {license_name} |")
    return "\n".join(lines) + "\n"


def main():
    old = README.read_text(encoding="utf-8")
    before, rest = old.split(START)
    after = rest.split(END, 1)[1]
    new = before + START + table() + END + after
    if "--check" in sys.argv:
        sys.exit(0 if new == old else "The license table in README.md is outdated.")
    README.write_text(new, encoding="utf-8")


if __name__ == "__main__":
    main()
