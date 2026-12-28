# SPDX-License-Identifier: GPL-3.0-or-later
"""Helpers for the tests. Importing this file makes the source code importable."""

import contextlib
import http.server
import io
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent.parent
LAUNCHER = ROOT / "phobos" / "bin" / "phobos"
LAB = ROOT / "lab"
for folder in (ROOT / "phobos", LAB):
    sys.path.insert(0, str(folder))

from phobos_cli.main import main  # noqa: E402  (needs the path set above)

# A small tool list. "python3" exists everywhere, "no-such-program" nowhere.
TOOL_LIST = """
[[tool]]
name = "portfinder"
category = "network"
summary = "Finds open ports."
source = "debian"
package = "portfinder"
smoke = ["python3", "--version"]

[[tool]]
name = "Crackle"
category = "passwords"
summary = "Tests how strong passwords are."
source = "debian"
package = "crackle-ng"
smoke = ["no-such-program", "--version"]

[[tool]]
name = "oddball"
category = "ai"
summary = "Ends with exit code 3, also when all is well."
source = "pypi"
package = "oddball"
smoke = ["python3", "-c", "raise SystemExit(3)"]
smoke_ok = [0, 3]
"""


class PhobosTest(unittest.TestCase):
    """Gives every test its own empty folders and its own tool list."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="phobos-test-")
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        tools = self.folder / "tools.toml"
        tools.write_text(TOOL_LIST)
        self.environment = {
            "PHOBOS_TOOLS_FILE": str(tools),
            "PHOBOS_LAB_DIR": str(LAB),
            "PHOBOS_STATE_DIR": str(self.folder / "state"),
            "PHOBOS_RELEASE_FILE": str(self.folder / "no-release-file"),
            "PHOBOS_ALLOW_ROOT": "1",  # containers often have only root
        }
        patch = mock.patch.dict(os.environ, self.environment)
        patch.start()
        self.addCleanup(patch.stop)

        # A scan sets a stricter umask. Put the old one back after each test.
        old_umask = os.umask(0o022)
        os.umask(old_umask)
        self.addCleanup(os.umask, old_umask)

    def phobos(self, *arguments):
        """Run the command inside this process. Returns (exit code, out, err)."""
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = main(list(arguments))
            except SystemExit as stop:  # argparse ends the program this way
                code = stop.code
        return code, out.getvalue(), err.getvalue()

    def phobos_process(self, *arguments):
        """Run the real launcher as a program of its own, without a terminal."""
        return subprocess.run([LAUNCHER, *arguments], stdin=subprocess.DEVNULL,
                              capture_output=True, text=True, timeout=60, check=False)


class FakeEndpoint:
    """A chat service on 127.0.0.1 whose answers come from a function.

    `answer` gets the prompt and returns the message as a dictionary, or a pair
    (status, bytes) to send something unusual.
    """

    def __init__(self, answer):
        self.prompts = []
        self.headers = []
        endpoint = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                prompt = body["messages"][-1]["content"]
                endpoint.prompts.append(prompt)
                endpoint.headers.append(dict(self.headers))
                result = answer(prompt)
                if isinstance(result, dict):
                    data = json.dumps({"choices": [{"message": result}]}).encode()
                    result = (200, data)
                status, data = result
                self.send_response(status)
                if 300 <= status < 400:
                    self.send_header("Location", data.decode())
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                with contextlib.suppress(OSError):  # the scanner may hang up early
                    self.wfile.write(data)

            def log_message(self, *_arguments):
                pass

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"

    def __enter__(self):
        threading.Thread(target=self.server.serve_forever, args=(0.05,), daemon=True).start()
        return self

    def __exit__(self, *_error):
        self.server.shutdown()
        self.server.server_close()
