# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests windows/PhobOS-USB.cmd. Runs on Windows only.

    python tests/windows/test_usb_helper.py

The helper is copied to a temporary folder, with a small made-up image from a
local web server in place of the real one. Rufus is the real one.
"""

import hashlib
import os
import subprocess
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HELPER = Path(__file__).resolve().parents[2] / "windows/PhobOS-USB.cmd"
IMAGE = os.urandom(3_000_000)
ISO = "phobos-os-0.1.0-amd64.iso"
RUFUS = "rufus-4.16p.exe"


class Web(BaseHTTPRequestHandler):
    """Serves the image. Like GitHub, it can continue a download."""
    content = IMAGE
    ranges = []

    def do_GET(self):
        wanted = self.headers.get("Range")
        start = int(wanted.split("=")[1].split("-")[0]) if wanted else 0
        Web.ranges.append(start)
        if self.path != "/image":
            self.send_error(404)
            return
        body = Web.content[start:]
        self.send_response(206 if wanted else 200)
        if wanted:
            self.send_header("Content-Range", f"bytes {start}-{len(Web.content) - 1}/{len(Web.content)}")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def set_value(text, name, value):
    """Replace one `set "NAME=..."` line of the helper."""
    lines = text.split("\r\n")
    hits = [i for i, line in enumerate(lines) if line.startswith(f'set "{name}=')]
    assert len(hits) == 1, name
    lines[hits[0]] = f'set "{name}={value}"'
    return "\r\n".join(lines)


class HelperTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Web)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()

    def setUp(self):
        Web.content = IMAGE
        Web.ranges = []
        temporary = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(temporary.cleanup)
        self.addCleanup(self.close_rufus)
        # People have folders with such names.
        self.here = Path(temporary.name) / "My files (new) & more! 100% ä"
        self.here.mkdir()
        self.folder = self.here / "PhobOS"
        self.path = "/image"

    @staticmethod
    def close_rufus():
        subprocess.run(["taskkill", "/f", "/im", RUFUS], capture_output=True)

    def run_helper(self):
        text = HELPER.read_bytes().decode("ascii")
        text = set_value(text, "ISO_URL", f"http://127.0.0.1:{self.server.server_port}{self.path}")
        text = set_value(text, "ISO_SIZE", len(IMAGE))
        text = set_value(text, "ISO_SUM", hashlib.sha256(IMAGE).hexdigest())
        helper = self.here / HELPER.name
        helper.write_bytes(text.encode("ascii"))
        # An empty input answers every "press any key". Output goes to a file,
        # because Rufus stays open and would keep a pipe open too.
        with open(self.here / "output.txt", "wb") as output:
            code = subprocess.run(f'cmd /d /s /c ""{helper}""', stdin=subprocess.DEVNULL,
                                  stdout=output, stderr=output, timeout=180).returncode
        self.output = (self.here / "output.txt").read_text("ascii", "replace")
        return code

    def assert_ready(self, code, image):
        self.assertEqual(code, 0, self.output)
        self.assertEqual(image.read_bytes(), IMAGE)
        self.assertTrue((self.folder / RUFUS).exists(), self.output)
        self.assertEqual(list(self.folder.glob("*.download")), [])
        query = f"(Get-CimInstance Win32_Process -Filter \"Name='{RUFUS}'\").CommandLine"
        for _ in range(20):
            shown = subprocess.run(["powershell", "-NoProfile", "-Command", query],
                                   capture_output=True).stdout.decode("oem", "replace")
            if shown.strip():
                break
            time.sleep(1)
        self.assertIn("-i", shown)
        self.assertIn(ISO, shown)

    def test_downloads_everything(self):
        self.assert_ready(self.run_helper(), self.folder / ISO)
        # A second start downloads nothing again.
        self.close_rufus()
        Web.ranges = []
        self.assert_ready(self.run_helper(), self.folder / ISO)
        self.assertEqual(Web.ranges, [])

    def test_continues_a_download(self):
        self.folder.mkdir()
        (self.folder / f"{ISO}.download").write_bytes(IMAGE[:1_000_000])
        self.assert_ready(self.run_helper(), self.folder / ISO)
        self.assertEqual(Web.ranges, [1_000_000])

    def test_joins_the_parts(self):
        size = len(IMAGE) // 6
        for number in range(6):
            (self.here / f"phobos.part{number + 1}").write_bytes(IMAGE[number * size:(number + 1) * size])
        self.assert_ready(self.run_helper(), self.folder / ISO)
        self.assertEqual(Web.ranges, [])

    def test_uses_an_image_next_to_it(self):
        (self.here / ISO).write_bytes(IMAGE)
        self.assert_ready(self.run_helper(), self.here / ISO)
        self.assertEqual(Web.ranges, [])

    def test_refuses_a_changed_image(self):
        Web.content = IMAGE[:-1] + b"?" if IMAGE[-1:] != b"?" else IMAGE[:-1] + b"!"
        self.assertEqual(self.run_helper(), 1)
        self.assertIn("damaged", self.output)
        self.assertEqual(list(self.folder.iterdir()), [])

    def test_says_when_there_is_no_download(self):
        self.path = "/missing"
        self.assertEqual(self.run_helper(), 1)
        self.assertIn("did not work", self.output)


if __name__ == "__main__":
    unittest.main(verbosity=2)
