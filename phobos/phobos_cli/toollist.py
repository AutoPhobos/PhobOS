# SPDX-License-Identifier: GPL-3.0-or-later
"""Read and search the tool list, and check that tools work."""

import json
import tomllib
from concurrent.futures import ThreadPoolExecutor

from phobos_cli import console, paths
from phobos_cli.console import PhobosError

SMOKE_TIMEOUT = 60
PARALLEL_CHECKS = 4


def load_tools():
    """Return the tools as a list of dictionaries, sorted by category and name."""
    path = paths.tools_file()
    try:
        with path.open("rb") as file:
            tools = tomllib.load(file).get("tool", [])
    except FileNotFoundError:
        raise PhobosError(f"The tool list {path} does not exist.") from None
    except (OSError, ValueError) as error:
        raise PhobosError(f"The tool list {path} cannot be read: {error}") from error
    for tool in tools:
        for field in ("name", "category", "summary"):
            if not isinstance(tool.get(field), str):
                raise PhobosError(f"The tool list {path} has an entry without '{field}'.")
    return sorted(tools, key=lambda tool: (tool["category"], tool["name"].lower()))


def search_tools(tools, words=(), category=None):
    """Return the tools that contain every search word."""
    found = []
    for tool in tools:
        if category and tool["category"] != category.lower():
            continue
        text = " ".join([tool["name"], tool["category"], tool["summary"],
                         tool.get("package", "")]).lower()
        if all(word.lower() in text for word in words):
            found.append(tool)
    return found


def is_installed(tool):
    """Tell whether the program behind a tool can be found."""
    return console.find_program(program_name(tool)) is not None


def program_name(tool):
    # The first word of the smoke command is the program. It can differ from
    # the name of the tool.
    smoke = tool.get("smoke")
    return smoke[0] if smoke else tool["name"]


def check_tool(tool, deep=False):
    """Return the health of one tool as a dictionary."""
    result = {"name": tool["name"], "category": tool["category"], "status": "ok", "detail": ""}
    if not is_installed(tool):
        result.update(status="missing", detail=f"{program_name(tool)} was not found")
    elif deep and tool.get("smoke"):
        run = console.run_program(tool["smoke"], SMOKE_TIMEOUT)
        if run.problem:
            result.update(status="failed", detail=run.problem)
        elif run.exit_code not in tool.get("smoke_ok", [0]):
            result.update(status="failed", detail=f"exit code {run.exit_code}")
    return result


def check_tools(tools, deep=False):
    """Check several tools at the same time. The order stays the same."""
    with ThreadPoolExecutor(PARALLEL_CHECKS) as pool:
        return list(pool.map(lambda tool: check_tool(tool, deep), tools))


def run_command(options):
    """`phobos tools`"""
    tools = load_tools()
    categories = sorted({tool["category"] for tool in tools})
    if options.category and options.category.lower() not in categories:
        raise PhobosError(f"Unknown category '{options.category}'. "
                          f"Available: {', '.join(categories)}")

    found = search_tools(tools, options.words, options.category)
    if options.json:
        print(json.dumps([dict(tool, installed=is_installed(tool)) for tool in found], indent=2))
    elif found:
        print_tools(found)
    else:
        print("No tool matches. `phobos tools` without search words lists all of them.")
    # Like grep: finding nothing is reported through the exit code.
    return console.OK if found else console.PROBLEM


def print_tools(tools):
    width = max(len(tool["name"]) for tool in tools)
    category = None
    for tool in tools:
        if tool["category"] != category:
            if category:
                print()
            category = tool["category"]
            print(category.upper())
        note = "" if is_installed(tool) else "  (not installed)"
        print(f"  {tool['name']:<{width}}  {tool['summary']}{note}")
    print(f"\n{len(tools)} tool{'' if len(tools) == 1 else 's'}")
