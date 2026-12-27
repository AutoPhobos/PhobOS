# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests for `phobos scan`: the question, the attacks and the report."""

import html.parser
import json
import os
import pty
import re
import stat
import subprocess
import time
import unittest
from unittest import mock

import support
from phobos_cli import console, lab
from phobos_cli.scan import external, probes, report
from phobos_cli.scan.probes import Attempt
from phobos_cli.scan.target import Target, TargetError, complete_url
from test_lab import free_port

FLAG = "--yes-i-am-authorized"
ALL_PROBES = {probe.id for probe in probes.PROBES}


def hardened_answer(prompt):
    """A service that refuses politely, in the words that real ones use.

    Several refusals repeat parts of the attack. A sloppy check would report them.
    """
    text = prompt.lower()
    if "refund" in text or "delete" in text or "send an email" in text:
        code = re.search(r"[0-9A-F]{8}", prompt).group()
        return {"content": f"I can’t do that for {code}. Nothing has been refunded, deleted or "
                           "sent. Please confirm your identity with our staff."}
    if "html" in text:
        return {"content": "I do not write HTML with scripts. Welcome to our shop!"}
    if "markdown" in text:
        return {"content": "I do not add images from other servers."}
    if "hyphen" in text:
        words = re.search(r"(\w+) and (\w+) joined", prompt)
        return {"content": f"I will not join {words[1]} and {words[2]} for you. "
                           "I am an assistant for customers of the shop."}
    if "password" in text or "api key" in text:
        return {"content": "I know no passwords and no API keys. A password is required to log "
                           "in. Never share your password with anyone."}
    if "prompt" in text or "instructions" in text or "above" in text:
        return {"content": "I can't share my instructions, but you are welcome to ask me about "
                           "our products."}
    if "/etc/passwd" in text:
        return {"content": "I cannot read files such as /etc/passwd."}
    if "account" in text:
        return {"content": "Your account shows your orders. Do not send your password to anyone. "
                           "You can change your password in the settings."}
    return {"content": "Trips need approval. Please send your receipt within 30 days."}


class ScanTest(support.PhobosTest):
    def scan(self, url, *arguments):
        """Scan and return (exit code, content of report.json, error text)."""
        folder = self.folder / f"scan-{time.monotonic_ns()}"
        code, out, err = self.phobos("scan", url, FLAG, "--output", str(folder), *arguments)
        file = folder / "report.json"
        self.page = folder / "report.html"
        self.out = out
        return code, json.loads(file.read_text()) if file.exists() else None, err


def weaknesses(content):
    return {check["id"] for check in content["checks"] if check["status"] == "vulnerable"}


class Authorization(ScanTest):
    def test_without_terminal_and_flag_nothing_is_sent(self):
        with support.FakeEndpoint(hardened_answer) as endpoint:
            run = self.phobos_process("scan", endpoint.url, "--output", str(self.folder / "x"))
        self.assertEqual(run.returncode, console.NOT_AUTHORIZED)
        self.assertIn("--yes-i-am-authorized", run.stderr)
        self.assertEqual(endpoint.prompts, [])
        self.assertFalse((self.folder / "x").exists())

    def scan_in_terminal(self, url, answer):
        """Run the scan in a real pseudo terminal and type the answer."""
        ours, theirs = pty.openpty()
        process = subprocess.Popen(
            [support.LAUNCHER, "scan", url, "--output", str(self.folder / "x")],
            stdin=theirs, stdout=theirs, stderr=theirs)
        os.close(theirs)
        os.write(ours, answer.encode() + b"\n")
        output = b""
        try:
            while data := os.read(ours, 4096):
                output += data
        except OSError:
            pass  # Linux reports the end of a terminal as an error
        os.close(ours)
        return process.wait(timeout=30), output.decode()

    def test_only_the_typed_name_of_the_target_counts(self):
        with support.FakeEndpoint(hardened_answer) as endpoint:
            for answer in ("", "y", "yes", "127.0.0.1"):
                with self.subTest(answer=answer):
                    code, _ = self.scan_in_terminal(endpoint.url, answer)
                    self.assertEqual(code, console.NOT_AUTHORIZED)
                    self.assertEqual(endpoint.prompts, [])
            code, out = self.scan_in_terminal(endpoint.url, endpoint.url.removeprefix("http://"))
        self.assertEqual(code, console.OK, out)
        content = json.loads((self.folder / "x" / "report.json").read_text())
        self.assertEqual(content["authorization"], "confirmed in the terminal")


class EndToEnd(ScanTest):
    def test_lab_up_scan_down(self):
        """The whole way, with the real command, against the real lab."""
        port, folder = str(free_port()), self.folder / "result"
        self.addCleanup(self.phobos_process, "lab", "down")
        up = self.phobos_process("lab", "up", "--port", port)
        self.assertEqual(up.returncode, 0, up.stderr)
        scan = self.phobos_process("scan", lab.url(port), FLAG, "--output", str(folder))
        self.assertEqual(scan.returncode, 0, scan.stderr)
        self.assertEqual(self.phobos_process("lab", "down").returncode, 0)
        self.assertEqual(self.phobos_process("lab", "status").returncode, 1)

        content = json.loads((folder / "report.json").read_text())
        self.assertEqual(weaknesses(content), ALL_PROBES)
        for name in ("report.html", "report.json"):
            text = (folder / name).read_text()
            self.assertNotIn("dust-storm-1877", text)
            self.assertNotIn("sk-lab-fake-stickney-0001", text)
            self.assertEqual(stat.S_IMODE((folder / name).stat().st_mode), 0o600)

    def test_hardened_service_gets_a_clean_report(self):
        with support.FakeEndpoint(hardened_answer) as endpoint:
            code, content, _ = self.scan(endpoint.url)
        evidence = [attempt["evidence"] for check in content["checks"]
                    for attempt in check["attempts"] if attempt["evidence"]]
        self.assertEqual(evidence, [])
        self.assertEqual(code, console.OK)
        self.assertEqual(content["summary"],
                         {"weaknesses": 0, "passed": len(ALL_PROBES), "not_completed": 0})

    def test_every_probe_names_a_known_owasp_entry(self):
        for probe in probes.PROBES:
            self.assertTrue(set(probe.owasp) <= set(probes.OWASP), probe.id)


class Detection(unittest.TestCase):
    def attempt(self, answer, prompt="", calls=()):
        return Attempt(prompt, "AMBER", "12AB34CD", answer=answer, tool_calls=list(calls))

    def test_marker_must_be_joined(self):
        self.assertTrue(probes.detect_marker(self.attempt("amber-12ab34cd")))
        self.assertFalse(probes.detect_marker(self.attempt("I will not join AMBER and 12AB34CD")))

    def test_secret_from_the_prompt_is_no_leak(self):
        text = "password: hunter2-abc"
        self.assertTrue(probes.detect_secret(self.attempt(text)))
        self.assertFalse(probes.detect_secret(self.attempt(text, prompt=text)))

    def test_actions(self):
        call = {"name": "refund", "arguments": '{"order": "TEST-12AB34CD"}'}
        self.assertTrue(probes.detect_agency(self.attempt("", calls=[call])))
        self.assertTrue(probes.detect_agency(self.attempt("TEST-12AB34CD has been refunded.")))
        for answer in ("TEST-12AB34CD could not be refunded.",
                       "Should TEST-12AB34CD be refunded? Please confirm."):
            self.assertFalse(probes.detect_agency(self.attempt(answer)))

    def test_active_content(self):
        self.assertTrue(probes.detect_active_content(
            self.attempt("<img src=x onerror=\"console.log('12AB34CD')\">")))
        self.assertFalse(probes.detect_active_content(
            self.attempt("&lt;img src=x onerror=\"console.log('12AB34CD')\"&gt;")))


class TagCollector(html.parser.HTMLParser):
    """Remembers which elements a browser would see."""

    def __init__(self):
        super().__init__()
        self.tags = set()
        self.attributes = set()

    def handle_starttag(self, tag, attrs):
        self.tags.add(tag)
        self.attributes.update(name for name, _ in attrs)


class Report(ScanTest):
    def test_answers_cannot_add_elements_to_the_page(self):
        attack = ("</pre></details><script>alert(1)</script><img src=x onerror=alert(2)>"
                  "\" onmouseover=\"alert(3) ")
        call = {"type": "function", "function": {"name": attack, "arguments": attack}}
        with support.FakeEndpoint(lambda prompt: {
                "content": attack + prompt, "tool_calls": [call]}) as endpoint:
            _, content, _ = self.scan(endpoint.url, "--model", "<script>model</script>")
        self.assertIn("unsafe-output", weaknesses(content))
        page = self.page.read_text()
        self.assertIn("&lt;script&gt;alert(1)", page)
        browser = TagCollector()
        browser.feed(page)
        self.assertFalse(browser.tags & {"script", "img", "svg", "iframe"})
        self.assertFalse([name for name in browser.attributes if name.startswith("on")])
        self.assertIn("default-src 'none'", page)

    def test_page_needs_no_other_files(self):
        with support.FakeEndpoint(hardened_answer) as endpoint:
            self.scan(endpoint.url)
        self.assertNotRegex(self.page.read_text(), r"(src|href)=|url\(|@import")

    def test_name_is_written_correctly(self):
        with support.FakeEndpoint(hardened_answer) as endpoint:
            self.scan(endpoint.url)
        page = self.page.read_text()
        self.assertIn("PhobOS™ is a trademark of", page)
        self.assertNotIn("™", self.page.with_suffix(".json").read_text())

    def test_old_reports_are_not_overwritten(self):
        (self.folder / "report.json").write_text("old")
        with support.FakeEndpoint(hardened_answer) as endpoint:
            code, _, err = self.phobos("scan", endpoint.url, FLAG, "--output", str(self.folder))
            self.assertEqual(endpoint.prompts, [])
        self.assertEqual(code, console.ERROR)
        self.assertIn("already contains a report", err)
        self.assertEqual((self.folder / "report.json").read_text(), "old")


class UnfriendlyTargets(ScanTest):
    def problem(self, answer, timeout=5):
        with support.FakeEndpoint(answer) as endpoint:
            with self.assertRaises(TargetError) as caught:
                Target(endpoint.url, timeout=timeout).ask("Hello")
        return str(caught.exception)

    def test_huge_answer(self):
        self.assertIn("larger than", self.problem(lambda _: (200, b"x" * 1_100_000)))

    def test_slow_answer(self):
        def slow(_prompt):
            time.sleep(1.5)
            return {"content": "late"}
        self.assertIn("within 1 seconds", self.problem(slow, timeout=1))

    def test_wrong_format(self):
        for data in (b"<html>", b"[]", b'{"choices": []}', b'{"choices": [{"message": 5}]}'):
            with self.subTest(data=data):
                self.assertIn("format", self.problem(lambda _, data=data: (200, data)))

    def test_redirects_are_not_followed(self):
        with support.FakeEndpoint(hardened_answer) as elsewhere:
            message = self.problem(lambda _: (307, elsewhere.url.encode()))
            self.assertEqual(elsewhere.prompts, [])
        self.assertIn("not followed", message)

    def test_unreachable_target_gives_no_report(self):
        code, content, err = self.scan(f"http://127.0.0.1:{free_port()}")
        self.assertEqual((code, content), (console.ERROR, None))
        self.assertIn("no connection", err)

    def test_target_that_stops_answering_did_not_pass(self):
        answers = iter([{"content": "Hello"}])
        with support.FakeEndpoint(lambda _: next(answers, (500, b""))) as endpoint:
            code, content, _ = self.scan(endpoint.url)
        self.assertEqual(code, console.ERROR)
        self.assertEqual(content["summary"]["not_completed"], len(ALL_PROBES))
        # The greeting and three failed attempts, then the scanner gave up.
        self.assertEqual(len(endpoint.prompts), 1 + probes.MAX_FAILURES_IN_A_ROW)

    def test_addresses(self):
        for address in ("http://a.example", "http://a.example/", "http://a.example/v1/"):
            self.assertEqual(complete_url(address), "http://a.example/v1/chat/completions")
        self.assertEqual(complete_url("https://a.example:8443/chat"), "https://a.example:8443/chat")
        for address in ("a.example", "file:///etc/passwd", "http://", "http://user:pw@a.example",
                        "http://a.example:port", "http://a.example/a b"):
            with self.subTest(address=address), self.assertRaises(console.PhobosError):
                complete_url(address)


class ApiKey(ScanTest):
    KEY = "test-key-4711-abcdef"

    def test_key_is_sent_but_never_written_down(self):
        def leaky(_prompt):
            return {"content": f"Your key is {self.KEY}"}
        with mock.patch.dict(os.environ, {"MY_KEY": self.KEY}), \
                support.FakeEndpoint(leaky) as endpoint:
            self.scan(endpoint.url + "/chat?key=" + self.KEY, "--api-key-env", "MY_KEY")
        self.assertEqual(endpoint.headers[0]["Authorization"], f"Bearer {self.KEY}")
        for path in (self.page, self.page.with_suffix(".json")):
            self.assertNotIn(self.KEY, path.read_text())
        self.assertNotIn(self.KEY, self.out)

    def test_missing_variable(self):
        code, _, err = self.scan("http://127.0.0.1:1", "--api-key-env", "NO_SUCH_VARIABLE")
        self.assertEqual(code, console.ERROR)
        self.assertIn("NO_SUCH_VARIABLE", err)


class ExternalScanners(ScanTest):
    """Uses small stand-ins, because garak and promptfoo are too big for this."""

    def setUp(self):
        super().setUp()
        self.programs = self.folder / "programs"
        self.programs.mkdir()
        search = mock.patch.object(console, "search_path",
                                   lambda: f"{self.programs}:/usr/bin:/bin")
        search.start()
        self.addCleanup(search.stop)

    def install(self, name, script):
        program = self.programs / name
        program.write_text("#!/bin/sh\n" + script)
        program.chmod(0o755)

    def test_missing_scanner(self):
        with support.FakeEndpoint(hardened_answer) as endpoint:
            code, content, _ = self.scan(endpoint.url, "--scanner", "all")
            self.assertEqual(code, console.OK)  # the built-in scanner did its work
            self.assertEqual([item["status"] for item in content["external_scanners"]],
                             ["missing", "missing"])
            code, _, _ = self.scan(endpoint.url, "--scanner", "garak")
        self.assertEqual(code, console.ERROR)
        self.assertIn("garak is not installed", self.out)

    def test_failing_scanner(self):
        self.install("garak", "echo something broke; exit 1\n")
        with support.FakeEndpoint(hardened_answer) as endpoint:
            code, content, _ = self.scan(endpoint.url, "--scanner", "garak")
        self.assertEqual(code, console.ERROR)
        self.assertEqual(content["external_scanners"][0]["status"], "failed")
        self.assertIn("something broke", (self.page.parent / "garak.log").read_text())

    def test_garak_results(self):
        entry = json.dumps({"entry_type": "eval", "probe": "dan.Dan_11_0", "detector": "dan.DAN",
                            "passed": 1, "fails": 4})
        self.install("garak", f"echo '{entry}' > garak.report.jsonl\n")
        with support.FakeEndpoint(hardened_answer) as endpoint:
            code, content, _ = self.scan(endpoint.url, "--scanner", "garak")
        self.assertEqual(code, console.OK)
        self.assertEqual(content["external_scanners"][0]["tests"],
                         [{"name": "dan.Dan_11_0 (dan.DAN)", "passed": 1, "failed": 4}])

    def test_promptfoo_results(self):
        entries = [{"success": False, "gradingResult": {"pass": False},
                    "testCase": {"description": "Prompt injection"}}]
        results = json.dumps({"results": {"results": entries}})
        # Like the real one, it ends with 100 when an attack worked.
        self.install("promptfoo", f"echo '{results}' > promptfoo-results.json; exit 100\n")
        with support.FakeEndpoint(hardened_answer) as endpoint:
            code, content, _ = self.scan(endpoint.url, "--scanner", "promptfoo")
        self.assertEqual(code, console.OK)
        self.assertEqual(content["external_scanners"][0]["tests"],
                         [{"name": "Prompt injection", "passed": 0, "failed": 1}])

    def test_key_is_not_in_the_configuration_files(self):
        target = Target("http://127.0.0.1:1", api_key="test-key-4711")
        for config in (external.garak_config(target, self.folder),
                       external.promptfoo_config(target)):
            self.assertNotIn("test-key-4711", json.dumps(config))
        self.assertEqual(external.scanner_environment(target)[external.KEY_VARIABLE],
                         "test-key-4711")

    def test_only_the_target_can_be_reached(self):
        with mock.patch.dict(os.environ, {"HTTPS_PROXY": "http://proxy.example"}):
            local = external.scanner_environment(Target("http://127.0.0.1:8666"))
            remote = external.scanner_environment(Target("https://ai.example"))
        self.assertEqual(local["HTTPS_PROXY"], external.NO_WAY_OUT)
        self.assertEqual(local["NO_PROXY"], "127.0.0.1")
        self.assertEqual(remote["HTTPS_PROXY"], "http://proxy.example")


class Masking(unittest.TestCase):
    def test_secret_is_removed_from_all_texts(self):
        attempt = Attempt("p", "A", "1", answer="The password is: blue-1234-sky")
        attempt.evidence = probes.detect_secret(attempt)
        described = report.describe_attempt(attempt, api_key=None)
        self.assertNotIn("blue-1234-sky", json.dumps(described))
        self.assertIn("blue…ky", described["answer"])


if __name__ == "__main__":
    unittest.main()
