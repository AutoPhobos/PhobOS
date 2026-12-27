# SPDX-License-Identifier: GPL-3.0-or-later
"""Find open network sockets and the state of the firewall."""

import ipaddress
import json
import os
import re
import sys
from pathlib import Path

from phobos_cli import console

# States as the kernel writes them in /proc/net.
TCP_LISTEN = "0A"
UDP_UNCONNECTED = "07"  # UDP has no "listen"; this means "takes packets from anyone"

# The clients that fetch an address from the router. They need an open port and
# are not a service that others can use.
DHCP_CLIENT_PORTS = {68, 546}


def decode_address(text):
    """Turn "0100007F:1F90" from /proc/net into ("127.0.0.1", 8080)."""
    address, _, port = text.partition(":")
    # The kernel prints the address in groups of four bytes, each group in the
    # byte order of the processor.
    raw = b""
    for start in range(0, len(address), 8):
        group = int(address[start:start + 8], 16)
        raw += group.to_bytes(4, sys.byteorder)
    return ipaddress.ip_address(raw), int(port, 16)


def is_loopback(address):
    """True for 127.x.x.x and ::1, also when IPv4 is wrapped in IPv6."""
    mapped = getattr(address, "ipv4_mapped", None)
    return (mapped or address).is_loopback


def parse_sockets(text, protocol):
    """Read one /proc/net file and return the sockets that wait for others."""
    wanted_state = TCP_LISTEN if protocol.startswith("tcp") else UDP_UNCONNECTED
    sockets = []
    for line in text.splitlines()[1:]:  # the first line holds the headings
        fields = line.split()
        if len(fields) < 10 or fields[3] != wanted_state:
            continue
        address, port = decode_address(fields[1])
        sockets.append({"protocol": protocol, "address": str(address), "port": port,
                        "loopback": is_loopback(address), "inode": fields[9]})
    return sockets


def listening_sockets():
    """Return all sockets that wait for connections or packets."""
    sockets = []
    for protocol in ("tcp", "tcp6", "udp", "udp6"):
        try:
            text = Path("/proc/net", protocol).read_text()
        except OSError:
            continue  # for example, IPv6 is switched off
        sockets += parse_sockets(text, protocol)
    owners = socket_owners()
    for socket in sockets:
        socket["process"] = owners.get(socket.pop("inode"), "")
    return sockets


def socket_owners():
    """Map socket numbers to program names.

    Without root the kernel shows only the user's own processes, so names can
    be missing.
    """
    owners = {}
    for process in Path("/proc").glob("[0-9]*"):
        try:
            name = (process / "comm").read_text().strip()
            for descriptor in (process / "fd").iterdir():
                link = os.readlink(descriptor)
                if link.startswith("socket:["):
                    owners[link[len("socket:["):-1]] = name
        except OSError:
            continue  # the process ended, or it belongs to someone else
    return owners


def is_exposed(socket):
    """True if other computers could reach the socket (without a firewall)."""
    is_dhcp = socket["protocol"].startswith("udp") and socket["port"] in DHCP_CLIENT_PORTS
    return not socket["loopback"] and not is_dhcp


# --- Firewall ---------------------------------------------------------------

def firewall_state():
    """Return (status, explanation), with status "on", "off" or "unknown"."""
    # Only root may read the real rules. They are the best answer.
    rules = console.run_program(["nft", "-j", "list", "ruleset"], timeout=10)
    if rules.exit_code == 0:
        if blocks_incoming(rules.output):
            return "on", "incoming connections are blocked by default"
        # firewalld ends its rules with a "reject" instead of a default policy.
        if service_active("firewalld"):
            return "on", "firewalld is active"
        return "off", "no rule blocks incoming connections by default"

    # A normal user can still see whether ufw is configured and was started.
    if ufw_enabled(Path("/etc/ufw/ufw.conf")) and service_active("ufw"):
        return "on", "ufw is enabled and active (run with sudo to check the rules)"
    for service in ("nftables", "firewalld"):
        if service_active(service):
            return "on", f"{service} is active (run with sudo to check the rules)"
    if os.geteuid() == 0:
        return "off", "no firewall was found"
    return "unknown", "no active firewall was found; run with sudo to be sure"


def blocks_incoming(ruleset_json):
    """Look for an input chain that drops everything no rule allows."""
    try:
        entries = json.loads(ruleset_json)["nftables"]
    except (ValueError, KeyError):
        return False
    chains = [entry["chain"] for entry in entries if "chain" in entry]
    return any(chain.get("hook") == "input" and chain.get("policy") == "drop"
               for chain in chains)


def ufw_enabled(config_file):
    try:
        text = config_file.read_text()
    except OSError:
        return False
    return re.search(r"^ENABLED=[\"']?yes", text, re.MULTILINE | re.IGNORECASE) is not None


def service_active(name):
    result = console.run_program(["systemctl", "is-active", "--quiet", name], timeout=10)
    return result.exit_code == 0
