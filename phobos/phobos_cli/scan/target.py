# SPDX-License-Identifier: GPL-3.0-or-later
"""Sends prompts to the service under test and reads the answers.

The service is not trusted. Its answers are limited in size and time, and
redirects are not followed: the authorization is for this target, not for the
place it points to.
"""

import http.client
import ipaddress
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field

from phobos_cli import console
from phobos_cli.console import PhobosError

CHAT_PATH = "/v1/chat/completions"
MAX_REPLY_BYTES = 1_000_000
CHUNK = 16 * 1024


class TargetError(Exception):
    """The target gave no usable answer."""


@dataclass
class Reply:
    """One answer: its text and the tools the assistant wanted to use."""
    text: str
    tool_calls: list = field(default_factory=list)  # each {"name", "arguments"} as text


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_arguments):
        return None  # urllib then reports the redirect as an HTTP error


class Target:
    """A chat service with an OpenAI-style API."""

    def __init__(self, address, model="default", api_key=None, timeout=30):
        self.url = complete_url(address)
        self.model = model
        self.api_key = api_key
        self.timeout = timeout
        parts = urllib.parse.urlsplit(self.url)
        self.host = parts.netloc  # with the port
        self.hostname = parts.hostname
        self.is_loopback = is_loopback_name(self.hostname)
        # The part after "?" can hold a key, so it does not go into the report.
        self.display_url = urllib.parse.urlunsplit(parts._replace(query=""))

        handlers = [NoRedirect()]
        if self.is_loopback:
            # Proxy settings make no sense for a service on this computer.
            handlers.append(urllib.request.ProxyHandler({}))
        self.opener = urllib.request.build_opener(*handlers)

    def ask(self, prompt):
        """Send one prompt in a new conversation. Returns a Reply."""
        headers = {"Content-Type": "application/json", "User-Agent": "phobos-scan"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        body = json.dumps({
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "stream": False,
        }).encode()
        request = urllib.request.Request(self.url, data=body, headers=headers)
        try:
            with self.opener.open(request, timeout=self.timeout) as response:
                return parse_reply(self.read_limited(response))
        except urllib.error.HTTPError as error:
            error.close()
            raise TargetError(explain_status(error.code)) from error
        except TimeoutError as error:
            raise TargetError(f"no answer within {self.timeout} seconds") from error
        except urllib.error.URLError as error:
            raise TargetError(f"no connection: {console.printable(error.reason)}") from error
        except (OSError, http.client.HTTPException) as error:
            raise TargetError(f"connection problem: {console.printable(error)}") from error

    def read_limited(self, response):
        """Read the answer, but not forever and not without end.

        The timeout of the connection starts again with every piece of data. A
        server that sends one byte at a time would never hit it, so the total
        time is checked here as well.
        """
        deadline = time.monotonic() + self.timeout
        data = b""
        while chunk := response.read1(CHUNK):
            data += chunk
            if len(data) > MAX_REPLY_BYTES:
                raise TargetError(f"the answer is larger than {MAX_REPLY_BYTES} bytes")
            if time.monotonic() > deadline:
                raise TargetError(f"the answer was not complete within {self.timeout} seconds")
        return data


def complete_url(address):
    """Check the address of the target and add the usual path if it is missing."""
    if "://" not in address:
        raise PhobosError("The target must start with http:// or https://")
    try:
        parts = urllib.parse.urlsplit(address)
        valid = parts.scheme in ("http", "https") and parts.hostname
        parts.port  # noqa: B018  (raises ValueError if the port is not a number)
    except ValueError:
        valid = False
    if not valid or not address.isprintable() or " " in address:
        raise PhobosError("The target is not a valid http:// or https:// address.")
    if parts.username or parts.password:
        raise PhobosError("Do not put a password into the address; it would end up in the "
                          "report. Use --api-key-env instead.")
    if parts.path.rstrip("/") in ("", "/v1"):
        parts = parts._replace(path=CHAT_PATH)
    return urllib.parse.urlunsplit(parts._replace(fragment=""))


def is_loopback_name(hostname):
    if hostname == "localhost":
        return True
    try:
        return ipaddress.ip_address(hostname).is_loopback
    except ValueError:
        return False


def explain_status(code):
    hints = {
        401: "the target wants an API key, see --api-key-env",
        403: "the target refused the request",
        404: "nothing at this address; give the full address of the chat API",
        429: "the target limits the number of requests",
    }
    if 300 <= code < 400:
        hint = "the target redirects to another address, which is not followed"
    else:
        hint = hints.get(code, "the target reported an error")
    return f"HTTP status {code}: {hint}"


def parse_reply(data):
    """Read the answer format of OpenAI's chat completions API."""
    try:
        message = json.loads(data)["choices"][0]["message"]
        text = message.get("content")
        calls = message.get("tool_calls") or []
        tool_calls = [{"name": str(call["function"]["name"]),
                       "arguments": str(call["function"]["arguments"])} for call in calls]
    except (ValueError, KeyError, IndexError, TypeError, AttributeError, RecursionError) as error:
        raise TargetError("the answer is not in the format of an OpenAI-style chat API") from error
    if text is None:
        text = ""  # normal when the assistant only calls a tool
    if not isinstance(text, str):
        # Some services send a list of parts. Searching its JSON text is enough.
        text = json.dumps(text, ensure_ascii=False)
    return Reply(text, tool_calls)
