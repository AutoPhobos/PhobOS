# SPDX-License-Identifier: GPL-3.0-or-later
"""The command line: reads the arguments and calls the right function."""

import argparse
import os
import sys

from phobos_cli import branding, console, doctor, helpers, lab, toollist
from phobos_cli.scan import command as scan

EXIT_CODES = """exit codes:
  0  all good
  1  a problem was found (doctor), nothing was found (tools), or the
     action did not work (lab, setup)
  2  wrong usage, or the command could not do its job
  3  a scan was refused because nobody confirmed the authorization
A finished scan ends with 0, also when it found weaknesses: see its report.
`phobos lab status` ends with 1 when the lab is not running."""


def build_parser():
    parser = argparse.ArgumentParser(
        prog="phobos",
        description=f"The control command of {branding.display_name()}.",
        epilog=EXIT_CODES,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--version", action="version",
                        version=f"{branding.display_name()} {branding.version()}")
    commands = parser.add_subparsers(title="commands", metavar="COMMAND")

    about = commands.add_parser("about", help="show name, license and trademark notice")
    about.set_defaults(run=show_about)

    add_doctor(commands)
    add_tools(commands)
    add_lab(commands)
    add_scan(commands)
    add_setup(commands)
    return parser


def add_doctor(commands):
    parser = commands.add_parser("doctor", help="check hardware, protection and tools")
    parser.add_argument("--json", action="store_true", help="print the result as JSON")
    parser.add_argument("--deep", action="store_true", help="also start every tool once")
    parser.set_defaults(run=doctor.run_command)


def add_tools(commands):
    parser = commands.add_parser("tools", help="list and search the tools")
    parser.add_argument("words", nargs="*", metavar="WORD", help="every word has to match")
    parser.add_argument("--category", help="show only this category")
    parser.add_argument("--json", action="store_true", help="print the result as JSON")
    parser.set_defaults(run=toollist.run_command)


def add_lab(commands):
    parser = commands.add_parser(
        "lab", help="start or stop the practice lab",
        description="A deliberately vulnerable AI app to practise on. "
                    "It can only be reached from this computer.")
    actions = parser.add_subparsers(title="actions", metavar="ACTION", required=True)

    up = actions.add_parser("up", help="start the lab")
    up.add_argument("--port", type=int, default=lab.DEFAULT_PORT,
                    help="port on 127.0.0.1 (default: %(default)s)")
    up.add_argument("--ollama-model", metavar="NAME",
                    help="let a local ollama model answer instead of simple rules")
    up.set_defaults(run=lab.run_up)

    actions.add_parser("down", help="stop the lab").set_defaults(run=lab.run_down)
    actions.add_parser("status", help="show whether the lab runs").set_defaults(run=lab.run_status)


def add_scan(commands):
    parser = commands.add_parser(
        "scan", help="test an AI chat service for weaknesses",
        description="Sends attack prompts to a service with an OpenAI-style chat API and "
                    "writes a report. Scan only what you are authorized to test.")
    parser.add_argument("target", help="for example http://127.0.0.1:8666")
    parser.add_argument("--yes-i-am-authorized", action="store_true", dest="authorized",
                        help="confirm the authorization without being asked")
    parser.add_argument("--output", metavar="DIR",
                        help="folder for the report (default: a new one in ./phobos-reports)")
    parser.add_argument("--scanner", choices=["builtin", "garak", "promptfoo", "all"],
                        default="builtin", help="default: %(default)s")
    parser.add_argument("--model", default="default", metavar="NAME",
                        help="model name to send to the target")
    parser.add_argument("--api-key-env", metavar="VARIABLE",
                        help="environment variable that holds the API key of the target")
    parser.add_argument("--timeout", type=int, default=30, metavar="SECONDS",
                        help="longest wait for one answer (default: %(default)s)")
    parser.set_defaults(run=scan.run_command)


def add_setup(commands):
    parser = commands.add_parser("setup", help="optional: NVIDIA driver or a local AI model")
    helpers_ = parser.add_subparsers(title="helpers", metavar="HELPER", required=True)

    nvidia = helpers_.add_parser("nvidia", help="install Debian's NVIDIA driver")
    nvidia.add_argument("--dry-run", action="store_true", help="only show what would be done")
    nvidia.set_defaults(run=helpers.run_nvidia)

    model = helpers_.add_parser("model", help="download a small local AI model with ollama")
    model.add_argument("name", nargs="?", help="ollama model (default: one that fits)")
    model.add_argument("--dry-run", action="store_true", help="only show what would be done")
    model.set_defaults(run=helpers.run_model)


def show_about(_options):
    print(branding.about_text())
    return console.OK


def main(arguments=None):
    """Run the command and return its exit code."""
    parser = build_parser()
    # A terminal that cannot show a character gets a "?" instead of a crash.
    # This comes after the parser: argparse has already chosen between ™ and
    # (TM) by asking for the encoding, which this line does not change.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    options = parser.parse_args(arguments)
    if not hasattr(options, "run"):  # just `phobos`, without a command
        parser.print_help()
        return console.ERROR
    try:
        exit_code = options.run(options)
        sys.stdout.flush()  # so that a closed pipe is noticed here, not at exit
        return exit_code
    except console.PhobosError as error:
        print(f"Error: {error}", file=sys.stderr)
        return console.ERROR
    except KeyboardInterrupt:
        print("\nStopped.", file=sys.stderr)
        return 130  # what shells report after Ctrl+C
    except BrokenPipeError:
        # The reader went away, as in `phobos tools | head -1`. Python would
        # complain when it writes the rest at exit, so send that nowhere.
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        return console.OK
