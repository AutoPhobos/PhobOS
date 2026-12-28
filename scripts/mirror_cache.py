#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""A small caching relay for the Debian archive, used only during the build.

    mirror_cache.py UPSTREAM CACHE-FOLDER

It listens on 127.0.0.1:3142 and fetches everything from UPSTREAM, for example
https://deb.debian.org. Packages are kept, so a second build does not download
them again. This is safe without extra checks here: apt verifies Debian's
signatures and the checksum of every package, no matter where they come from.
"""

import shutil
import sys
import threading
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

UPSTREAM = sys.argv[1].rstrip("/")
CACHE = Path(sys.argv[2])


class Relay(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        # Only finished packages never change. Indexes are always fetched anew.
        keep = self.path.endswith(".deb") and ".." not in self.path
        cached = CACHE / self.path.lstrip("/")
        if keep and cached.is_file():
            with cached.open("rb") as f:
                self.answer(200, cached.stat().st_size, f)
            return
        for attempt in (1, 2, 3):
            try:
                with urllib.request.urlopen(UPSTREAM + self.path, timeout=60) as reply:
                    data = reply.read()
                break
            except urllib.error.HTTPError as error:
                if error.code < 500 or attempt == 3:
                    self.answer(error.code, 0)
                    return
            except OSError as error:
                if attempt == 3:
                    print(f"{self.path}: {error}", file=sys.stderr, flush=True)
                    self.answer(502, 0)
                    return
        if keep:
            # Write under another name first: a stopped build must not leave
            # half a package in the cache.
            cached.parent.mkdir(parents=True, exist_ok=True)
            part = cached.with_name(f"{cached.name}.{threading.get_ident()}")
            part.write_bytes(data)
            part.replace(cached)
        self.answer(200, len(data), data)

    def answer(self, status, length, body=None):
        self.send_response(status)
        self.send_header("Content-Length", str(length))
        self.end_headers()
        if self.command == "HEAD" or body is None:
            return
        if isinstance(body, bytes):
            self.wfile.write(body)
        else:
            shutil.copyfileobj(body, self.wfile)

    def log_message(self, *_):
        pass  # one line per package would hide the real build log


ThreadingHTTPServer(("127.0.0.1", 3142), Relay).serve_forever()
