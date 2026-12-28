# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests for the version, the About text, the tool list and the doctor."""

import contextlib
import io
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

import support
from phobos_cli import VERSION, branding, console, gpu, helpers, network, toollist


class NameAndVersion(support.PhobosTest):
    def test_version_has_the_trademark_sign(self):
        run = self.phobos_process("--version")
        self.assertEqual((run.returncode, run.stdout), (0, f"PhobOS™ {VERSION}\n"))

    def test_old_encodings_get_tm_in_brackets(self):
        terminal = io.TextIOWrapper(io.BytesIO(), encoding="ascii")
        with mock.patch.object(sys, "stdout", terminal):
            self.assertEqual(branding.display_name(), "PhobOS(TM)")

    def test_version_comes_from_the_release_file(self):
        Path(self.environment["PHOBOS_RELEASE_FILE"]).write_text('NAME="PhobOS"\nVERSION="9.8"\n')
        self.assertEqual(branding.version(), "9.8")

    def test_version_number_matches_the_repository(self):
        self.assertEqual((support.ROOT / "VERSION").read_text().strip(), VERSION)

    def test_about_has_all_notices(self):
        code, out, _ = self.phobos("about")
        self.assertEqual(code, 0)
        self.assertIn("based on Debian", out)
        self.assertIn("PhobOS™ is a trademark of Simon Mayer.", out.replace("(TM)", "™"))
        self.assertIn("GPL-3.0", out)
        self.assertNotIn("\u00ae", out)  # the sign for registered marks


class Tools(support.PhobosTest):
    def names(self, *arguments):
        _, out, _ = self.phobos("tools", "--json", *arguments)
        return [tool["name"] for tool in json.loads(out)]

    def test_lists_everything_by_category(self):
        self.assertEqual(self.names(), ["oddball", "portfinder", "Crackle"])

    def test_search_ignores_case_and_needs_every_word(self):
        self.assertEqual(self.names("CRACKLE"), ["Crackle"])
        self.assertEqual(self.names("open", "network"), ["portfinder"])
        self.assertEqual(self.names("open", "passwords"), [])

    def test_category(self):
        self.assertEqual(self.names("--category", "AI"), ["oddball"])
        code, _, err = self.phobos("tools", "--category", "cooking")
        self.assertEqual(code, console.ERROR)
        self.assertIn("ai, network, passwords", err)

    def test_nothing_found_has_its_own_exit_code(self):
        self.assertEqual(self.phobos("tools", "unicorn")[0], console.PROBLEM)

    def test_broken_list_is_explained_without_traceback(self):
        Path(self.environment["PHOBOS_TOOLS_FILE"]).write_text("[[tool")
        code, _, err = self.phobos("tools")
        self.assertEqual(code, console.ERROR)
        self.assertIn("cannot be read", err)

    def test_health_check(self):
        status = {tool["name"]: tool["status"]
                  for tool in toollist.check_tools(toollist.load_tools(), deep=True)}
        self.assertEqual(status, {"portfinder": "ok", "Crackle": "missing", "oddball": "ok"})

    def test_health_check_notices_a_failing_tool(self):
        tool = {"name": "bad", "category": "ai", "smoke": ["python3", "-c", "raise SystemExit(5)"]}
        self.assertEqual(toollist.check_tool(tool)["status"], "ok")
        self.assertEqual(toollist.check_tool(tool, deep=True)["status"], "failed")


class RunProgram(unittest.TestCase):
    def test_timeout_also_stops_children(self):
        # The child keeps the output open. Killing only the shell would hang.
        result = console.run_program(["sh", "-c", "sleep 30 & sleep 30"], timeout=0.3)
        self.assertIsNone(result.exit_code)
        self.assertIn("stopped", result.problem)


class Doctor(support.PhobosTest):
    def test_json_and_exit_code_agree(self):
        code, out, _ = self.phobos("doctor", "--json")
        report = json.loads(out)
        problems = [check["name"] for check in report["checks"] if check["status"] == "problem"]
        self.assertIn("tools", problems)  # one tool of the test list is missing
        self.assertEqual((code, report["healthy"]), (console.PROBLEM, False))
        self.assertEqual(
            {check["name"] for check in report["checks"]},
            {"cpu", "memory", "disk", "virtualization", "firmware", "session", "gpu",
             "firewall", "sockets", "tools"})

    def test_missing_graphics_card_is_no_problem(self):
        nothing = console.Result(None, "", "not found")
        with mock.patch.object(console, "run_program", return_value=nothing):
            report = json.loads(self.phobos("doctor", "--json")[1])
        card = next(check for check in report["checks"] if check["name"] == "gpu")
        self.assertEqual(card["status"], "info")

    def test_graphics_card_output(self):
        lspci = ("00:02.0 VGA compatible controller: Intel Corporation UHD Graphics 630\n"
                 "00:1f.3 Audio device: Intel Corporation Cannon Lake\n"
                 "01:00.0 3D controller: NVIDIA Corporation TU117M (rev a1)\n")
        names = gpu.parse_lspci(lspci)
        self.assertEqual(len(names), 2)
        self.assertTrue(gpu.has_nvidia(names))
        cards = gpu.parse_nvidia_smi("NVIDIA GeForce GTX 1650, 4096, 550.163.01\n")
        self.assertEqual(cards[0]["vram_gb"], 4.0)
        self.assertIn("4 billion", gpu.model_size_for(4.0))
        self.assertEqual(helpers.suggest_model(3.9), helpers.GPU_MODEL)
        self.assertEqual(helpers.suggest_model(0), helpers.CPU_MODEL)

    @unittest.skipUnless(sys.byteorder == "little", "the sample is from a little-endian processor")
    def test_finds_sockets_that_others_can_reach(self):
        heading = "  sl  local_address rem_address   st tx_queue rx_queue tr\n"
        rest = "00000000:00000000 00:00000000 00000000  1000        0 4242 1\n"
        text = heading + "".join([
            f"0: 0100007F:21DA 00000000:0000 0A {rest}",  # listens on 127.0.0.1
            f"1: 00000000:0016 00000000:0000 0A {rest}",  # listens on 0.0.0.0
            f"2: 0100000A:C350 0200000A:01BB 01 {rest}",  # an open connection
        ])
        sockets = network.parse_sockets(text, "tcp")
        self.assertEqual([(s["address"], s["port"]) for s in sockets],
                         [("127.0.0.1", 8666), ("0.0.0.0", 22)])
        self.assertEqual([network.is_exposed(s) for s in sockets], [False, True])

    @unittest.skipUnless(sys.byteorder == "little", "the sample is from a little-endian processor")
    def test_ipv6_loopback(self):
        for text, loopback in [("0" * 24 + "01000000:0050", True),
                               ("0" * 32 + ":0050", False),
                               ("0000000000000000FFFF00000100007F:0050", True)]:
            address, port = network.decode_address(text)
            self.assertEqual((network.is_loopback(address), port), (loopback, 80))

    def test_firewall_rules(self):
        def rules(policy):
            return json.dumps({"nftables": [{"metainfo": {}}, {"chain": {
                "name": "INPUT", "hook": "input", "policy": policy}}]})
        self.assertTrue(network.blocks_incoming(rules("drop")))
        self.assertFalse(network.blocks_incoming(rules("accept")))
        self.assertFalse(network.blocks_incoming("no json"))


class Setup(support.PhobosTest):
    def test_dry_run_changes_nothing(self):
        with mock.patch("subprocess.run", side_effect=AssertionError("started a program")):
            for helper in ("nvidia", "model"):
                code, out, _ = self.phobos("setup", helper, "--dry-run")
                self.assertEqual(code, console.OK)
                self.assertIn("Dry run", out)

    def test_model_states_its_size(self):
        self.assertIn("Download: about", self.phobos("setup", "model", "--dry-run")[1])

    def test_model_name_cannot_be_an_option(self):
        code, _, _ = self.phobos("setup", "model", "--dry-run", "--", "--insecure")
        self.assertEqual(code, console.ERROR)

    def test_without_a_typed_yes_nothing_happens(self):
        for answer in ("y", "", None):  # None: there is no terminal
            with mock.patch.object(console, "ask", return_value=answer), \
                    contextlib.redirect_stdout(io.StringIO()):
                self.assertFalse(helpers.confirmed("Sure?"))


if __name__ == "__main__":
    unittest.main()
