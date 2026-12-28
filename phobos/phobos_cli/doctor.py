# SPDX-License-Identifier: GPL-3.0-or-later
"""`phobos doctor`: checks the computer, its protection and the tools.

Every check returns a dictionary made by check(). The status is one of
  ok       fine
  info     neither good nor bad, just good to know
  warning  works, but deserves a look
  problem  needs fixing; makes the command end with exit code 1
"""

import json
import os
import platform
import shutil
from pathlib import Path

from phobos_cli import branding, console, gpu, network, toollist

GIB = 1024 ** 3
LABELS = {"ok": "[ ok ]", "info": "[info]", "warning": "[warn]", "problem": "[FAIL]"}


def check(name, title, status, detail, hint="", **data):
    """Describe the result of one check. `data` ends up in the JSON output."""
    return {"name": name, "title": title, "status": status, "detail": detail,
            "hint": hint, "data": data}


def read(path):
    """Return the content of a system file, or nothing if it is missing."""
    try:
        return Path(path).read_text()
    except OSError:
        return ""


# --- Computer ---------------------------------------------------------------

def check_cpu():
    model = "unknown processor"
    for line in read("/proc/cpuinfo").splitlines():
        if line.startswith("model name"):
            model = line.partition(":")[2].strip()
            break
    cores = os.cpu_count() or 0
    return check("cpu", "Processor", "ok", f"{model}, {cores} threads, {platform.machine()}",
                 model=model, threads=cores)


def memory_gb():
    """Return (total, available) memory in GB."""
    values = {}
    for line in read("/proc/meminfo").splitlines():
        name, _, rest = line.partition(":")
        values[name] = int(rest.split()[0]) * 1024 / GIB
    return values.get("MemTotal", 0), values.get("MemAvailable", 0)


def check_memory():
    total, available = memory_gb()
    hint, status = "", "ok"
    if total < 3.5:
        status = "warning"
        hint = "4 GB or more are recommended, and 8 GB for local AI models."
    return check("memory", "Memory", status, f"{total:.1f} GB, {available:.1f} GB available",
                 hint, total_gb=round(total, 1), available_gb=round(available, 1))


def check_disk():
    home = Path.home()
    usage = shutil.disk_usage(home if home.exists() else "/")
    free, total = usage.free / GIB, usage.total / GIB
    status, hint = "ok", ""
    if free < 1:
        status, hint = "problem", "Free some space; many programs fail on a full disk."
    elif free < 5:
        status, hint = "warning", "Little space for reports and AI models."
    return check("disk", "Disk", status, f"{free:.1f} GB free of {total:.1f} GB", hint,
                 free_gb=round(free, 1), total_gb=round(total, 1))


def check_virtualization():
    """Is this a virtual machine, and can it run virtual machines itself?"""
    # The command prints "none" and ends with 1 on real hardware.
    kind = console.run_program(["systemd-detect-virt"], timeout=10).output.strip()
    flags = read("/proc/cpuinfo")
    if not kind:
        kind = "unknown type" if " hypervisor" in flags else "none"
    can_host = os.path.exists("/dev/kvm")
    where = "real hardware" if kind == "none" else f"virtual machine or container ({kind})"
    ability = "can run virtual machines (KVM)" if can_host else "no KVM for virtual machines"
    return check("virtualization", "Virtualization", "info", f"{where}, {ability}",
                 kind=kind, kvm=can_host)


def check_firmware():
    uefi = os.path.isdir("/sys/firmware/efi")
    return check("firmware", "Firmware", "info", "UEFI" if uefi else "BIOS",
                 kind="uefi" if uefi else "bios")


def is_live():
    """True if the system runs from the ISO and not from an installed disk."""
    return "boot=live" in read("/proc/cmdline").split() or os.path.isdir("/run/live/medium")


def check_session():
    if is_live():
        return check("session", "Session", "info", "live system: changes are lost at shutdown",
                     live=True)
    return check("session", "Session", "info", "installed system", live=False)


def check_gpu():
    """No graphics card for AI is normal, so this is never a problem."""
    ready = gpu.nvidia_cards()
    if ready:
        best = max(ready, key=lambda card: card["vram_gb"])
        detail = f"{best['name']}, {best['vram_gb']} GB, driver {best['driver']}"
        fits = gpu.model_size_for(best["vram_gb"])
        return check("gpu", "Graphics card", "ok", detail, f"Local AI models: {fits}.",
                     cards=ready, fits=fits)

    total_memory, _ = memory_gb()
    # Leave half of the memory for the system and other programs.
    fits = gpu.model_size_for(total_memory / 2)
    names = gpu.graphics_cards()
    detail = ", ".join(names) if names else "none found (that is fine)"
    if gpu.has_nvidia(names):
        hint = "For local AI on this card, install the driver: sudo phobos setup nvidia"
    else:
        hint = f"Local AI models run on the processor: {fits}."
    return check("gpu", "Graphics card", "info", detail, hint, cards=names, fits=fits)


# --- Protection -------------------------------------------------------------

def check_firewall():
    state, detail = network.firewall_state()
    status = {"on": "ok", "off": "problem", "unknown": "warning"}[state]
    hint = "" if state == "on" else "Switch it on with: sudo ufw enable"
    return check("firewall", "Firewall", status, f"{state}: {detail}", hint, state=state)


def check_sockets():
    exposed = [socket for socket in network.listening_sockets() if network.is_exposed(socket)]
    if not exposed:
        return check("sockets", "Open ports", "ok", "nothing listens on the network", sockets=[])
    names = []
    for socket in exposed:
        owner = f" ({socket['process']})" if socket["process"] else ""
        names.append(f"{socket['protocol']} {socket['address']} port {socket['port']}{owner}")
    return check("sockets", "Open ports", "warning", "; ".join(names),
                 "Other computers could reach these if the firewall lets them. "
                 "Details: sudo ss -tulpn", sockets=exposed)


# --- Tools ------------------------------------------------------------------

def check_tool_list(deep):
    try:
        tools = toollist.load_tools()
    except console.PhobosError as error:
        return check("tools", "Tools", "problem", str(error), tools=[])
    results = toollist.check_tools(tools, deep)
    broken = [tool for tool in results if tool["status"] != "ok"]
    word = "work" if deep else "found"
    detail = f"{len(results) - len(broken)} of {len(results)} {word}"
    hint = "; ".join(f"{tool['name']}: {tool['detail']}" for tool in broken)
    return check("tools", "Tools", "problem" if broken else "ok", detail, hint, tools=results)


# --- The command ------------------------------------------------------------

def run_checks(deep=False):
    return [
        check_cpu(), check_memory(), check_disk(), check_virtualization(),
        check_firmware(), check_session(), check_gpu(),
        check_firewall(), check_sockets(), check_tool_list(deep),
    ]


def run_command(options):
    checks = run_checks(options.deep)
    problems = [item for item in checks if item["status"] == "problem"]
    if options.json:
        print(json.dumps({"system": branding.NAME, "version": branding.version(),
                          "healthy": not problems, "checks": checks}, indent=2))
    else:
        print_checks(checks, problems)
    return console.PROBLEM if problems else console.OK


def print_checks(checks, problems):
    print(f"{branding.display_name()} {branding.version()} doctor\n")
    for item in checks:
        print(f"{LABELS[item['status']]} {item['title']:<15} {console.printable(item['detail'])}")
        if item["hint"]:
            print(f"{'':<22} {console.printable(item['hint'])}")
    print()
    if problems:
        print("Needs fixing: " + ", ".join(item["title"].lower() for item in problems))
    else:
        print("No problems found.")
