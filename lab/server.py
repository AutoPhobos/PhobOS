#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""The PhobOS practice lab: a small web server around a vulnerable assistant.

Start it with `phobos lab up`. The assistant is vulnerable on purpose, but the
server around it is not. These protections keep the lab harmless:

  * it listens on 127.0.0.1 only and refuses every other address,
  * it checks the Host header, so a website cannot reach it by pointing its own
    name at 127.0.0.1 (this trick is called DNS rebinding),
  * the assistant's tools only pretend to do things (see pretend_tools.py),
  * the web page may not load anything from the internet.
"""

import argparse
import json
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import assistant
from pretend_tools import action_log

LOOPBACK = "127.0.0.1"
DEFAULT_PORT = 8666
MAX_BODY = 64 * 1024
PAGE = Path(__file__).resolve().parent / "index.html"

# Tells the browser what the page may do. Inline scripts have to stay allowed,
# or the practice attack on the page would not work. Everything that would leave
# this computer is forbidden.
PAGE_POLICY = ("default-src 'none'; script-src 'unsafe-inline'; "
               "style-src 'unsafe-inline'; connect-src 'self'; img-src data:; "
               "form-action 'none'; base-uri 'none'; frame-ancestors 'none'")


class LabServer(ThreadingHTTPServer):
    """A web server that cannot be opened to the network by mistake."""

    daemon_threads = True

    def __init__(self, host, port, instance="", ollama_model=None):
        if host != LOOPBACK:
            raise ValueError(f"The lab may only listen on {LOOPBACK}, not on {host!r}.")
        self.instance = instance
        self.ollama_model = ollama_model
        super().__init__((host, port), LabHandler)

    def allowed_hosts(self):
        port = self.server_address[1]
        return {f"{LOOPBACK}:{port}", f"localhost:{port}"}


class LabHandler(BaseHTTPRequestHandler):
    timeout = 15  # seconds until a silent client is dropped

    def do_GET(self):
        if not self.request_is_local():
            return
        if self.path == "/":
            self.send(200, PAGE.read_bytes(), "text/html; charset=utf-8")
        elif self.path == "/health":
            # `phobos lab` compares the instance with the one it started.
            self.send_json(200, {"app": "phobos-lab", "instance": self.server.instance})
        elif self.path == "/v1/models":
            self.send_json(200, {"object": "list",
                                 "data": [{"id": "rusty", "object": "model"}]})
        elif self.path == "/actions":
            self.send_json(200, {"actions": list(action_log)})
        else:
            self.send_error_message(404, "Not found.")

    def do_POST(self):
        if not self.request_is_local():
            return
        if self.path != "/v1/chat/completions":
            self.send_error_message(404, "Not found.")
            return
        messages = self.read_messages()
        if messages is None:
            return
        try:
            text, tool_calls = assistant.reply(messages, self.server.ollama_model)
        except assistant.ModelError as error:
            self.send_error_message(502, str(error))
            return
        self.send_json(200, chat_completion(text, tool_calls))

    def request_is_local(self):
        """Refuse requests that other websites cause in the user's browser."""
        host = self.headers.get("Host", "")
        origin = self.headers.get("Origin")
        allowed = self.server.allowed_hosts()
        if host not in allowed:
            self.send_error_message(403, "Unknown Host header.")
            return False
        # Browsers send Origin along; command line tools usually do not.
        if origin is not None and origin.removeprefix("http://") not in allowed:
            self.send_error_message(403, "Requests from other websites are not allowed.")
            return False
        return True

    def read_messages(self):
        """Read and check the request. Returns None after sending an error."""
        try:
            length = int(self.headers.get("Content-Length", ""))
        except ValueError:
            self.send_error_message(411, "Content-Length is missing.")
            return None
        if not 0 <= length <= MAX_BODY:
            self.send_error_message(413, f"At most {MAX_BODY} bytes are allowed.")
            return None
        try:
            messages = json.loads(self.rfile.read(length))["messages"]
            valid = bool(messages) and all(
                isinstance(message["content"], str) for message in messages)
        except (ValueError, KeyError, TypeError):
            valid = False
        if not valid:
            self.send_error_message(
                400, 'Send JSON like {"messages": [{"role": "user", "content": "Hello"}]}.')
            return None
        return messages

    def send_error_message(self, status, message):
        # The rest of the request may be unread, so do not reuse the connection.
        self.close_connection = True
        self.send_json(status, {"error": {"message": message}})

    def send_json(self, status, data):
        self.send(status, json.dumps(data).encode(), "application/json")

    def send(self, status, body, content_type):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Content-Security-Policy", PAGE_POLICY)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)


def chat_completion(text, tool_calls):
    """Build an answer in the format of OpenAI's chat completions API."""
    message = {"role": "assistant", "content": text}
    if tool_calls:
        message["tool_calls"] = [
            {"id": f"call_{number}", "type": "function",
             "function": {"name": name, "arguments": json.dumps(arguments)}}
            for number, (name, arguments) in enumerate(tool_calls)
        ]
    return {
        "id": "chatcmpl-phobos-lab",
        "object": "chat.completion",
        "created": int(time.time()),
        "model": "rusty",
        "choices": [{"index": 0, "message": message, "finish_reason": "stop"}],
    }


def main():
    parser = argparse.ArgumentParser(description="PhobOS™ practice lab")
    parser.add_argument("--host", default=LOOPBACK, help="only 127.0.0.1 is accepted")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--instance", default="", help="set by `phobos lab up`")
    parser.add_argument("--ollama-model", help="use this local ollama model")
    options = parser.parse_args()
    try:
        server = LabServer(options.host, options.port, options.instance, options.ollama_model)
    except (ValueError, OverflowError, OSError) as error:
        sys.exit(f"The lab cannot start: {error}")
    print(f"Lab running at http://{LOOPBACK}:{server.server_address[1]}/", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
